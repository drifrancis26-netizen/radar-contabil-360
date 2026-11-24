"""v3.0.143 — Pasta de entrada: o Saldovera importa sozinho os relatórios do sistema contábil salvos numa pasta.

Uso: no sistema contábil (inclusive pela Área de Trabalho Remota, com o disco do computador compartilhado), salve o PDF do
relatório na pasta de entrada (padrão: a pasta "entrada" ao lado da instalação; ou a variável DMF_PASTA_ENTRADA).
A cada 15 segundos o Saldovera olha a pasta e, quando o arquivo terminou de ser gravado:
  - reconhece o relatório pelo conteúdo (não pelo nome): "Centros de Custos", "Razão" (com ou sem quebra por centro de
    custo), "Balancete" ou "Comparativo de Movimento" (v3.0.157) do sistema contábil;
  - acha a empresa pelo CNPJ impresso (empresa já cadastrada no Saldovera);
  - importa pelo MESMO caminho da importação manual, com as mesmas conferências (Razão só entra se cada conta fechar com
    o saldo impresso; Balancete só se o CNPJ bater; cadastro só se a contagem bater);
  - move o arquivo para entrada/importados/AAAA-MM-DD/ ou entrada/recusados/ (com um .txt dizendo o motivo).
Nada é lançado, baixado ou pago: só leitura de relatório. O original fica guardado como na importação manual.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Request

from texto_pt import plur

ROOT = Path(__file__).resolve().parent
INTERVALO = 15
EXTS = {'.pdf', '.xlsx', '.xls', '.xml', '.zip'}   # v3.0.162: XML de notas (avulso ou em zip)
ORDEM = {'cadastro': 0, 'balancete': 1, 'razao': 2, 'comparativo': 3}      # o cadastro de centros entra antes do Razão do mesmo lote
router = APIRouter(prefix='/api/v21')
_EVENTOS: deque = deque(maxlen=60)
_LOCK = threading.Lock()
_ESTADO = {'ligado': False, 'ultima_varredura': '', 'processando': ''}


def pasta() -> Path:
    p = os.environ.get('DMF_PASTA_ENTRADA')
    return Path(p) if p else ROOT.parent / 'entrada'


def _agora():
    return datetime.now().isoformat(timespec='seconds')


def _evento(arquivo, ok, mensagem, empresa='', tipo=''):
    e = {'em': _agora(), 'arquivo': arquivo, 'ok': ok, 'mensagem': mensagem, 'empresa': empresa, 'tipo': tipo}
    _EVENTOS.appendleft(e)
    try:
        with open(pasta() / 'registro.txt', 'a', encoding='utf-8') as f:
            f.write(f"{e['em']}  {'OK ' if ok else 'NÃO'}  {arquivo}  {tipo}  {empresa}  {mensagem}\n")
    except OSError:
        pass
    return e


def _texto_inicio(raw: bytes) -> str:
    """Texto da 1ª página (PDF) ou das primeiras linhas (planilha), para reconhecer o relatório e o CNPJ."""
    if raw[:5] == b'%PDF-':
        import io
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            return (pdf.pages[0].extract_text() or '') if pdf.pages else ''
    try:
        import io
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return '\n'.join(' '.join(str(c) for c in r if c is not None) for _, r in zip(range(15), ws.iter_rows(values_only=True)))
    except Exception:
        return ''


def tipo_do_relatorio(texto: str) -> str:
    """Pelo título do relatório (uma linha só com o título), não por palavra solta: "Razão social" não é Razão."""
    linhas = [re.sub(r'\s+', ' ', l).strip().upper() for l in (texto or '').splitlines()]
    if any(l == 'CENTROS DE CUSTOS' for l in linhas) and any('DEPARTAMENTO' in l for l in linhas):
        return 'cadastro'
    if any(l == 'COMPARATIVO DE MOVIMENTO' for l in linhas):          # v3.0.157
        return 'comparativo'
    if any(re.fullmatch(r'RAZ[ÃA]O( ANAL[ÍI]TICO)?', l) for l in linhas):
        return 'razao'
    if any(re.match(r'^BALANCETE\b', l) or re.search(r'\bBALANCETE (DE VERIFICA|MENSAL|ANAL)', l) for l in linhas):
        return 'balancete'
    return ''


def cnpj_do_texto(texto: str) -> str:
    m = re.search(r'\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}', texto or '')
    return re.sub(r'\D', '', m.group()) if m else ''


def empresa_do_cnpj(db, cnpj: str):
    """company_id da empresa cadastrada com esse CNPJ (None se nenhuma ou mais de uma)."""
    if not cnpj:
        return None, 'o relatório não traz CNPJ'
    from visoes_v3196 import ids_de_visoes      # v3.0.197: a pasta de entrada importa na visão principal da empresa
    visoes = ids_de_visoes(db)
    achadas = [cid for cid, c in db.execute('SELECT company_id,cnpj FROM companies') if re.sub(r'\D', '', c or '') == cnpj and cid not in visoes]
    if not achadas:
        return None, f'nenhuma empresa cadastrada no Saldovera com o CNPJ {cnpj}'
    if len(achadas) > 1:
        return None, f'mais de uma empresa cadastrada com o CNPJ {cnpj}'
    return achadas[0], ''


def _nome_empresa(db, cid):
    r = db.execute('SELECT name FROM companies WHERE company_id=?', (cid,)).fetchone()
    return (r[0] if r else cid) or cid


def _detalhe(e):
    d = getattr(e, 'detail', None)
    if isinstance(d, dict):
        return d.get('mensagem') or json.dumps(d, ensure_ascii=False)[:300]
    return str(d or e)


# ---------------------------------------------------------------- importação de cada tipo (mesmos caminhos do manual)

def importar_cadastro(cid, raw, nome):
    import dre_cc_v3114 as DCC
    from hub_api import _db
    cad = DCC.ler_cadastro(raw)
    with _db() as db:
        n = DCC.gravar_cadastro(db, cid, cad)
    return f'cadastro de centros de custos: {n} centros'


def importar_razao(cid, raw, nome):
    import razao_v14 as RZ
    ext = 'pdf' if raw[:5] == b'%PDF-' else ('xlsx' if nome.lower().endswith('.xlsx') else 'xls')
    r = RZ._processar(cid, raw, ext, nome, ext != 'pdf')
    msg = f"Razão: {len(r['contas'])} contas, {sum(c['lancamentos'] for c in r['contas'])} lançamentos"
    cc = r.get('centro_custo')
    if cc:
        msg += (f"; centros de custo NÃO foram para a Controladoria ({cc['erro']})" if cc.get('erro')
                else f"; {cc['linhas']} lançamentos de resultado em {cc['centros']} centros de custo")
    return msg


def importar_balancete(cid, raw, nome):
    """Balancete do sistema contábil (PDF ou Excel): mesma leitura e conferências do Radar 360 › Balancete (sem o SoulMV)."""
    import secrets
    from datetime import timezone
    import hub_api
    from hub_api import _db
    from hub_setup import company_record
    from hub_v08 import ensure_plan, ratios_from_complete_balancete
    from hub_imports import process
    from radar_v1 import balance_pdf, analyze, dashboard
    import hub_v1
    digest = hashlib.sha256(raw).hexdigest()
    version = ensure_plan(cid)['version_id']
    with _db() as db:
        tax, _ = company_record(db, cid)
        plan = [dict(zip(('code', 'class_code', 'description', 'analytical'), x)) for x in db.execute(
            'SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, version))]
    data = balance_pdf(raw, plan) if raw[:5] == b'%PDF-' else process(raw, nome, 'balancete')
    if re.sub(r'\D', '', data['metadata'].get('cnpj', '')) != re.sub(r'\D', '', tax or ''):
        raise ValueError('CNPJ do balancete diferente da empresa')
    data['alerts'] = analyze(data['rows'], plan)
    completo = data['metadata'].get('complete', True) and not any(x['rule'] == 'CONTA_FORA_PLANO' for x in data['alerts'])
    data['ratios'] = ratios_from_complete_balancete(data['rows'], completo)
    if not completo:
        data['ratios'] = {'status': 'INCOMPLETO', 'reason': 'Índices suspensos até revisar: linhas rejeitadas ou contas fora do Plano de Contas ativo.'}
    data['dashboard'] = dashboard(data['rows'], completo)
    uid, now = secrets.token_urlsafe(16), datetime.now(timezone.utc).isoformat()
    data.update(company_id=cid, plan_version=version, sha256=digest, filename=Path(nome).name, saved_at=now)
    folder = hub_api.STORE / 'analysis_files' / cid
    folder.mkdir(parents=True, exist_ok=True)
    with _db() as db:
        hub_v1.tables(db)
        if db.execute('SELECT 1 FROM analysis_v1 WHERE company_id=? AND kind=? AND sha256=? AND plan_version=?',
                      (cid, 'balancete', digest, version)).fetchone():
            return 'Balancete já importado antes (mesmo arquivo)'
        alvo = folder / (digest + '.bin')
        if not alvo.exists():
            alvo.write_bytes(raw)
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)',
                   (uid, cid, 'balancete', digest, version, Path(nome).name, json.dumps(data, ensure_ascii=False, default=str), now))
    m = data['metadata']
    return f"Balancete {m.get('start', '')} a {m.get('end', '')}: {len(data['rows'])} contas" + ('' if completo else ' (incompleto: revisar no Radar 360)')


def importar_comparativo(cid, raw, nome):
    """v3.0.157: Comparativo de Movimento do sistema contábil (PDF): mesma leitura e conferências da tela de importação."""
    if raw[:5] != b'%PDF-':
        raise ValueError('o Comparativo de Movimento entra em PDF nativo do sistema contábil')
    from hub_v08 import gravar_comparativo
    r = gravar_comparativo(cid, raw, Path(nome).name)
    ini, fim = r.get('start', ''), r.get('end', '')
    return f"Comparativo de Movimento {ini} a {fim}: {r.get('account_count', 0)} contas"


IMPORTADORES = {'cadastro': importar_cadastro, 'razao': importar_razao, 'balancete': importar_balancete,
                'comparativo': importar_comparativo}


# ---------------------------------------------------------------- varredura

def _mover(p: Path, sub: str, motivo: str = '') -> Path:
    destino = pasta() / sub
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / f'{datetime.now():%H%M%S}_{p.name}'
    shutil.move(str(p), str(alvo))
    if motivo:
        alvo.with_name(alvo.name + '.motivo.txt').write_text(motivo + '\n', encoding='utf-8')
    return alvo


def importar_xmls(raw: bytes, nome: str):
    """v3.0.162: XML de notas (NF-e, NFS-e, CT-e), avulso ou em zip, vai para as Provisões (XML) da empresa TOMADORA.
    A empresa sai do CNPJ do tomador de cada nota (completo; se não houver, a raiz de 8 dígitos, desde que só uma empresa
    tenha essa raiz). Um zip com notas de várias empresas é dividido. Mesmo caminho e mesmas conferências da tela
    (provisao_xml_v356.gravar_pacote). Devolve (ok, mensagem, empresas)."""
    from hub_api import _db
    import provisao_xml_v356 as PX
    notas, erros = PX.ler_pacote(raw, nome)
    eventos = list(PX.ler_pacote.eventos)
    if not notas and not eventos:
        return False, 'nenhum XML de nota fiscal no arquivo' + (f' ({str(erros[0].get("erro", ""))[:120]})' if erros else ''), []
    with _db() as db:
        completo, raiz = {}, {}
        from visoes_v3196 import ids_de_visoes
        visoes = ids_de_visoes(db)
        for cid, c in db.execute('SELECT company_id,cnpj FROM companies'):
            if cid in visoes:
                continue
            c = re.sub(r'\D', '', c or '')
            if len(c) == 14:
                completo.setdefault(c, []).append(cid)
                raiz.setdefault(c[:8], []).append(cid)

        def dona(n):
            t = re.sub(r'\D', '', n.get('tomador') or '')
            if not t:
                return None
            if len(completo.get(t, [])) == 1:
                return completo[t][0]
            r = raiz.get(t[:8], [])
            return r[0] if len(r) == 1 else ''
        grupos, sem_empresa, sem_tomador = {}, [], []
        for n in notas:
            d = dona(n)
            (sem_tomador if d is None else sem_empresa if d == '' else grupos.setdefault(d, [])).append(n)
        if sem_tomador and len(grupos) == 1:      # nota sem tomador (MEI) num pacote de uma empresa só: entra a revisar nela
            next(iter(grupos.values())).extend(sem_tomador)
            sem_tomador = []
        if not grupos:
            t = sorted({re.sub(r'\D', '', n.get('tomador') or '') for n in sem_empresa} - {''})
            return False, ('nenhuma empresa cadastrada no Saldovera é tomadora destas notas'
                           + (f' (tomador {", ".join(t[:3])})' if t else ' (os XML não trazem o tomador)')), []
        partes, nomes = [], []
        for cid, ns in grupos.items():
            chaves = {n['chave'] for n in ns}
            evs = eventos if len(grupos) == 1 else [e for e in eventos if e.get('chave_nota') in chaves]
            r = PX.gravar_pacote(db, cid, ns, evs, [], nome)
            nm = _nome_empresa(db, cid)
            nomes.append(nm)
            partes.append(f'{nm}: {plur(r["novas"], "nota nova", "notas novas")}'
                          + (f', {r["repetidas"]} já existiam' if r['repetidas'] else '')
                          + (f', {r["atualizadas"]} atualizadas' if r['atualizadas'] else '')
                          + (f', {r["nao_tomadora"]} de outra empresa' if r['nao_tomadora'] else ''))
    if sem_empresa:
        partes.append(f'{plur(len(sem_empresa), "nota ficou", "notas ficaram")} de fora: tomador sem empresa cadastrada')
    if sem_tomador:
        partes.append(f'{plur(len(sem_tomador), "nota sem tomador ficou", "notas sem tomador ficaram")} de fora (pacote com várias empresas)')
    if erros:
        partes.append(plur(len(erros), 'arquivo não lido', 'arquivos não lidos'))
    return True, '; '.join(partes) + '. Classifique em Provisões › XML.', nomes


def processar_arquivo(p: Path):
    """Reconhece, acha a empresa, importa e move. Devolve o evento."""
    from hub_api import _db
    nome = p.name
    try:
        raw = p.read_bytes()
    except OSError as e:
        return _evento(nome, False, f'não deu para ler o arquivo ({e})')
    if p.suffix.lower() in ('.xml', '.zip'):           # v3.0.162: notas fiscais em XML
        _ESTADO['processando'] = nome
        try:
            ok, msg, nomes = importar_xmls(raw, nome)
        except Exception as e:
            ok, msg, nomes = False, _detalhe(e), []
        finally:
            _ESTADO['processando'] = ''
        if not ok:
            _mover(p, 'recusados', f'XML recusado: {msg}. Nada foi gravado.')
            return _evento(nome, False, msg, tipo='xml')
        _mover(p, f'importados/{datetime.now():%Y-%m-%d}')
        return _evento(nome, True, msg, ', '.join(nomes), 'xml')
    try:
        texto = _texto_inicio(raw)
    except Exception:
        texto = ''
    tipo = tipo_do_relatorio(texto)
    if not tipo:
        _mover(p, 'recusados', 'Relatório não reconhecido. A pasta de entrada aceita do sistema contábil: Razão (com ou sem quebra por '
                               'centro de custo), Balancete, Comparativo de Movimento e Centros de Custos, em PDF; e XML de '
                               'notas fiscais (avulso ou em .zip).')
        return _evento(nome, False, 'relatório não reconhecido')
    with _db() as db:
        cid, erro = empresa_do_cnpj(db, cnpj_do_texto(texto))
        emp = _nome_empresa(db, cid) if cid else ''
    if not cid:
        _mover(p, 'recusados', f'Empresa não encontrada: {erro}. Cadastre a empresa no Saldovera e salve o arquivo de novo na pasta.')
        return _evento(nome, False, erro, tipo=tipo)
    _ESTADO['processando'] = nome
    try:
        msg = IMPORTADORES[tipo](cid, raw, nome)
    except Exception as e:
        motivo = _detalhe(e)
        _mover(p, 'recusados', f'{tipo.capitalize()} recusado: {motivo}. Nada foi gravado.')
        return _evento(nome, False, motivo, emp, tipo)
    finally:
        _ESTADO['processando'] = ''
    _mover(p, f'importados/{datetime.now():%Y-%m-%d}')
    return _evento(nome, True, msg, emp, tipo)


def varrer(tamanhos: dict | None = None):
    """Uma varredura. `tamanhos` guarda o tamanho visto na varredura anterior: só entra o arquivo que parou de crescer."""
    base = pasta()
    base.mkdir(parents=True, exist_ok=True)
    tamanhos = {} if tamanhos is None else tamanhos
    prontos = []
    vistos = set()
    for p in base.iterdir():
        if not p.is_file() or p.suffix.lower() not in EXTS or p.name.startswith(('~', '.')):
            continue
        vistos.add(p.name)
        try:
            t = p.stat().st_size
        except OSError:
            continue
        if t and tamanhos.get(p.name) == t:
            prontos.append(p)
        tamanhos[p.name] = t
    for k in list(tamanhos):
        if k not in vistos:
            tamanhos.pop(k)
    if not prontos:
        return []

    def ordem(p):
        if p.suffix.lower() in ('.xml', '.zip'):
            return 8
        try:
            return ORDEM.get(tipo_do_relatorio(_texto_inicio(p.read_bytes())), 9)
        except Exception:
            return 9
    out = []
    for p in sorted(prontos, key=lambda p: (ordem(p), p.stat().st_mtime)):
        with _LOCK:
            out.append(processar_arquivo(p))
        tamanhos.pop(p.name, None)
    return out


def _laco():
    tamanhos = {}
    while True:
        try:
            varrer(tamanhos)
            _ESTADO['ultima_varredura'] = _agora()
        except Exception as e:                     # a pasta pode sumir (disco desconectado): tenta de novo depois
            _ESTADO['erro'] = str(e)[:200]
        time.sleep(INTERVALO)


def iniciar():
    if _ESTADO['ligado'] or os.environ.get('DMF_SEM_PASTA_ENTRADA'):
        return
    _ESTADO['ligado'] = True
    threading.Thread(target=_laco, daemon=True, name='pasta-entrada').start()


@router.get('/entrada')
def status(req: Request):
    from hub_api import _local
    _local(req, False)
    return {'pasta': str(pasta()), 'ligado': _ESTADO['ligado'], 'ultima_varredura': _ESTADO['ultima_varredura'],
            'processando': _ESTADO['processando'], 'erro': _ESTADO.get('erro', ''), 'eventos': list(_EVENTOS)[:30],
            'intervalo_s': INTERVALO}
