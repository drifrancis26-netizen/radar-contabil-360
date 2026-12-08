"""v3.0.53 — Notas de entrada do SoulMV (Relatório de Nota de Entrada) viram lançamentos de provisão no sistema contábil.

Fluxo: o relatório do MV (uma nota por página) é lido inteiro e conferido; a conta contábil do MV é IGNORADA e a
classificação é feita no Saldovera, por fornecedor (débito e conta do fornecedor), com exceção por nota. O setor do
rateio vai como centro de custo. Retenções (ISS, IRRF, CSRF, PIS, COFINS, INSS) ficam em contas a recolher, uma por
imposto. Saída: a planilha de importação de lançamentos do sistema contábil (modelo do escritório).

Provas por nota (qualquer falha marca a nota "revisar" e ela não vai para o arquivo):
  - Vl. Total = Vl. Original + Acréscimo − Desconto;
  - Vl. Total Líquido + impostos retidos = Vl. Total;
  - soma das parcelas = Vl. Total Líquido;
  - rateio = Vl. Total (o MV às vezes repete a linha do rateio: vale a soma das linhas, ou a das linhas distintas, ou,
    se todas as linhas são do mesmo setor, o setor inteiro).
Nota de DEVOLUÇÃO entra invertida (débito no fornecedor, crédito na conta).
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response

router = APIRouter(prefix='/api/v22')
Z = Decimal('0')
MONEY = r'\d{1,3}(?:\.\d{3})*,\d{2}'
D = r'\d{2}/\d{2}/\d{4}'


def _m(s):
    return Decimal(str(s).replace('.', '').replace(',', '.')) if s not in (None, '') else Z


def _iso(s):
    return f'{s[6:10]}-{s[3:5]}-{s[:2]}' if s and re.fullmatch(D, s) else ''


def _br(v):
    s = f'{Decimal(v):,.2f}'
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')


def eh_relatorio(texto):
    t = texto or ''
    return 'SOULMV' in t.upper() and 'Relatório de Nota de Entrada' in t and 'Nº Lançamento:' in t


def _imposto(nome):
    n = nome.upper()
    for k, rx in (('ISS', r'\bISS\b'), ('IRRF', r'\bIRRF\b|\bIR\b'), ('CSRF', r'CSRF|PIS/COFINS/CSLL|CSLL'), ('PIS', r'\bPIS\b'),
                  ('COFINS', r'COFINS'), ('INSS', r'INSS')):
        if re.search(rx, n):
            return k
    return 'OUTROS'


# PIS e COFINS retidos sobre serviço (Lei 10.833/2003, art. 30) são a mesma retenção da CSRF (PIS/COFINS/CSLL, 4,65%):
# na contabilidade ficam na mesma conta a recolher. Na Domínio só se informam quatro contas: CSRF, IRRF, ISS e INSS.
CONTA_DO_IMPOSTO = {'PIS': 'CSRF', 'COFINS': 'CSRF', 'CSRF': 'CSRF', 'IRRF': 'IRRF', 'ISS': 'ISS', 'INSS': 'INSS', 'OUTROS': 'OUTROS'}
CAMPOS_IMPOSTO = ('CSRF', 'IRRF', 'ISS', 'INSS')


_CAMPO = re.compile(r'(?<=[^\d])\s?(?=\d{1,4}-[A-ZÀ-Ü(])')


def _setor(resto):
    """O MV junta Conta Contábil, Conta de Custo e Setor (cada um cortado) na mesma linha, às vezes sem espaço:
    "51-ESTOQUE MATERI18-MATERIAIS DE HIG13-ALMOXARIFADO". O setor é o último campo "número-NOME"."""
    campos = [c.strip() for c in _CAMPO.split(resto or '') if c.strip()]
    return campos[-1] if len(campos) >= 3 else ('?' + campos[-1] if len(campos) == 2 else '')


def _conta_custo(resto):
    """v3.0.63: Conta Contábil do MV (o estoque/despesa para onde a parte vai) e Conta de Custo da linha do rateio:
    "40-ESTOQUE DE MED1-MEDICAMENTOS14-CAF..." → ('40', 'ESTOQUE DE MED', '1', 'MEDICAMENTOS'). Só com os 3 campos lidos."""
    campos = [c.strip() for c in _CAMPO.split(resto or '') if c.strip()]
    if len(campos) < 3:
        return '', '', '', ''
    par = lambda c: (lambda m: (m[1], m[2].strip()) if m else ('', c))(re.match(r'^(\d+)\s*-\s*(.*)$', c))
    (cc, cn), (kc, kn) = par(campos[0]), par(campos[1])
    return cc, cn, kc, kn


def _nota(texto, pn):
    g = lambda rx, d='': (re.search(rx, texto, re.M) or [None, d])[1]
    forn = re.search(r'^Fornecedor:\s*(\d+)\s+(.+)$', texto, re.M)
    n = {'lancamento': g(r'Nº Lançamento:\s*(\d+)'), 'natureza_mv': g(r'^Natureza Contábil:[ \t]*(.*)$').strip(),
         'fornecedor_cod': forn[1] if forn else '', 'fornecedor': (forn[2].strip() if forn else ''),
         'tipo': g(r'^Tp Doc\.:\s*(.+?)\s+Vl\. Total Líquido').strip(), 'liquido': _m(g(r'Vl\. Total Líquido:\s*(' + MONEY + ')')),
         'emissao': _iso(g(r'Dt\. Emissão:\s*(' + D + ')')), 'numero': g(r'Nº Doc\.:\s*(\S+)'),
         'original': _m(g(r'Vl\. Original:\s*(' + MONEY + ')')), 'acrescimo': _m(g(r'Vl\. Acrescimo:\s*(' + MONEY + ')')),
         'desconto': _m(g(r'Vl\. Desconto:\s*(' + MONEY + ')')), 'total': _m(g(r'Vl\. Total:\s*(' + MONEY + ')')),
         'descricao': g(r'^Descrição:[ \t]*(.*)$').strip(), 'observacoes': g(r'^Observações:[ \t]*(.*)$').strip(), 'pagina': pn,
         'impostos': [], 'parcelas': [], 'rateio': [], 'problemas': []}
    n['devolucao'] = 'DEVOLU' in n['tipo'].upper()
    bloco = re.search(r'Impostos Concedidos:\n(.*?)\nTotal:', texto, re.S)
    for l in (bloco[1].splitlines() if bloco else []):
        m = re.match(r'^(.*?)\s+(?:([\d.,]+)%\s+)?(' + MONEY + r')$', l.strip())
        if m:
            n['impostos'].append({'nome': m[1].strip(), 'tipo': _imposto(m[1]), 'valor': _m(m[3])})
    for m in re.finditer(r'^\d+\s+(' + MONEY + r')\s+(' + D + ')', texto, re.M):
        n['parcelas'].append({'valor': _m(m[1]), 'vencimento': _iso(m[2])})
    linhas = re.findall(r'^([\d,]+)%\s+(' + MONEY + r')\s+(.*)$', texto, re.M)
    rat = []
    for perc, val, resto in linhas:
        setor = _setor(resto); duvida = setor.startswith('?'); setor = setor.lstrip('?')
        sm = re.match(r'^(\d+)\s*-\s*(.*)$', setor)
        cc, cn, kc, kn = _conta_custo(resto)
        rat.append({'perc': perc, 'valor': _m(val), 'setor': sm[1] if sm else '', 'setor_nome': (sm[2].strip() if sm else setor), 'duvida': duvida,
                    'conta_mv': cc, 'conta_mv_nome': cn, 'custo': kc, 'custo_nome': kn})
    # prova do rateio
    soma = sum((r['valor'] for r in rat), Z)
    uni = list({(r['perc'], r['valor'], r['setor'], r.get('conta_mv'), r.get('custo')): r for r in rat}.values())
    if rat and soma == n['total']:
        n['rateio'] = rat
    elif uni and sum((r['valor'] for r in uni), Z) == n['total']:
        n['rateio'] = uni
    elif rat and len({r['setor'] for r in rat}) == 1:
        n['rateio'] = [{**rat[0], 'perc': '100', 'valor': n['total']}]
        n['avisos'] = ['Rateio do MV não soma o total; todas as linhas são do mesmo setor: o setor leva o total.']
    else:
        n['problemas'].append(f'Rateio ({_br(soma)}) não fecha com o total da nota ({_br(n["total"])})')
    # agrupa o rateio por setor + estoque do MV (o MV repete linhas iguais; estoques diferentes no mesmo setor ficam separados)
    porset = {}
    for r in n['rateio']:
        k = (r['setor'], r.get('conta_mv', ''), r.get('custo', ''))
        if k in porset:
            porset[k]['valor'] += r['valor']
        else:
            porset[k] = dict(r)
    n['rateio'] = list(porset.values())
    imp = sum((i['valor'] for i in n['impostos']), Z)
    if n['original'] + n['acrescimo'] - n['desconto'] != n['total']:
        n['problemas'].append('Valor original + acréscimo − desconto ≠ total')
    if n['liquido'] + imp != n['total']:
        n['problemas'].append(f'Líquido ({_br(n["liquido"])}) + retenções ({_br(imp)}) ≠ total ({_br(n["total"])})')
    if n['parcelas'] and sum((p['valor'] for p in n['parcelas']), Z) != n['liquido']:
        n.setdefault('avisos', []).append('No MV, a soma das parcelas difere do líquido da nota: o lançamento usa o total e o líquido da nota.')
    if not (n['lancamento'] and n['fornecedor'] and n['emissao'] and n['total'] > 0):
        n['problemas'].append('Nota sem lançamento, fornecedor, emissão ou valor')
    n['chave'] = f'{n["fornecedor_cod"]}|{n["numero"]}|{n["tipo"]}|{n["emissao"]}|{n["total"]}'
    return n


def ler(raw: bytes) -> dict:
    import pdfplumber
    notas = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        primeira = pdf.pages[0].extract_text() or ''
        if not eh_relatorio(primeira):
            raise ValueError('Não é o Relatório de Nota de Entrada do SoulMV')
        empresa = primeira.splitlines()[0].split(' Página:')[0].strip()
        for pn, page in enumerate(pdf.pages, 1):
            texto = page.extract_text() or ''
            partes = [m.start() for m in re.finditer(r'Nº Lançamento:', texto)]
            if len(partes) > 1:
                raise ValueError(f'Página {pn} com mais de uma nota: exporte o relatório com uma nota por página')
            if partes:
                notas.append(_nota(texto, pn))
    if not notas:
        raise ValueError('Nenhuma nota no relatório')
    # linha de rateio com só dois campos: o último é setor se esse setor aparece completo em outra nota do relatório
    conhecidos = {(r['setor'], r['setor_nome']) for n in notas for r in n['rateio'] if r['setor'] and not r.get('duvida')}
    for n in notas:
        for r in n['rateio']:
            if r.pop('duvida', False):
                if (r['setor'], r['setor_nome']) not in conhecidos:
                    r['setor'], r['setor_nome'] = '', ''
                    n.setdefault('avisos', []).append('Rateio sem setor no MV: vai sem centro de custo.')
    vistos = {}
    for n in notas:
        if n['chave'] in vistos:
            n['problemas'].append(f'Repetida no relatório (mesma nota na página {vistos[n["chave"]]})')
        vistos.setdefault(n['chave'], n['pagina'])
    ds = sorted(n['emissao'] for n in notas if n['emissao'])
    return {'empresa': empresa, 'notas': notas, 'inicio': ds[0] if ds else '', 'fim': ds[-1] if ds else '',
            'hash': hashlib.sha256(raw).hexdigest()}


# ------------------------------------------------------------------ lançamentos

VIA_XML = 'Vai pela provisão do XML (mesma nota no XML; empresa provisiona só as notas do MV pelo XML)'


def historico(n):
    """v3.0.72: histórico padrão e curto das provisões: "VALOR REF. NF 954 - J. OLIVEIRA COMERCIO LTDA"
    (NFS-e, CT-e e devolução no mesmo formato). A descrição do serviço fica na tela para classificar, fora do histórico."""
    doc = {'NFS-e': 'NFS-e', 'CT-e': 'CT-e'}.get(n.get('modelo'), 'NF')
    num = str(n.get('numero') or '').strip()
    forn = re.sub(r'\s+', ' ', str(n.get('fornecedor') or '')).strip()
    return f'{"DEVOLUÇÃO" if n.get("devolucao") else "VALOR"} REF. {doc} {num} - {forn}'[:120]


def lancamentos(n, regra, impostos_cfg):
    """Linhas da planilha do sistema contábil para uma nota, ou (None, motivo)."""
    if n.get('via_xml'):
        return None, VIA_XML
    if n['problemas']:
        return None, n['problemas'][0]
    deb, cred = (regra or {}).get('debito', ''), (regra or {}).get('credito', '')
    split_mv = n.get('debitos_mv') if not (regra or {}).get('_excecao') else None
    if split_mv:        # v3.0.63: estoque do MV → conta da Domínio, linha a linha do rateio
        falta = sum((l['valor'] for l in split_mv if not l['conta']), Z)
        if falta and not deb:
            return None, f'Falta a conta de débito das linhas do rateio sem conta do MV definida (R$ {_br(falta)})'
        if not cred:
            return None, 'Falta a conta do fornecedor'
        hist = historico(n)
        linhas = [{'lado': 'D', 'conta': l['conta'] or deb, 'valor': l['valor'], 'cc': (regra or {}).get('setor') or l['cc'], 'hist': hist} for l in split_mv]
        return _fechar(n, linhas, cred, impostos_cfg, hist)
    # v3.0.63: NF-e classificada por NCM (provisao_xml_v356._aplicar_ncm): débito dividido por conta; o débito só desta nota vence
    split = n.get('debitos_ncm') if not (regra or {}).get('_excecao') else None
    resto = n.get('debito_resto', Z) if split else Z
    if not deb and (not split or resto):
        return None, 'Falta a conta de débito (classificação)' + (f' dos itens sem NCM classificado (R$ {_br(resto)})' if split else '')
    if not cred:
        return None, 'Falta a conta do fornecedor'
    hist = historico(n)
    linhas = []
    rateio = [{'setor': regra['setor'], 'valor': n['total']}] if (regra or {}).get('setor') else n['rateio']   # setor escolhido: a nota inteira
    if split:
        cc = (regra or {}).get('setor') or (n['rateio'][0]['setor'] if len(n['rateio']) == 1 else '')
        for s in split + ([{'conta': deb, 'valor': resto}] if resto else []):
            linhas.append({'lado': 'D', 'conta': s['conta'], 'valor': s['valor'], 'cc': cc, 'hist': hist})
        rateio = []
    for r in rateio:
        linhas.append({'lado': 'D', 'conta': deb, 'valor': r['valor'], 'cc': r['setor'], 'hist': hist})
    return _fechar(n, linhas, cred, impostos_cfg, hist)


def _fechar(n, linhas, cred, impostos_cfg, hist):
    """Crédito do fornecedor (líquido) + retenções; devolução inverte; débito tem de fechar com crédito."""
    linhas.append({'lado': 'C', 'conta': cred, 'valor': n['liquido'], 'cc': '', 'hist': hist})
    for i in n['impostos']:
        k = CONTA_DO_IMPOSTO.get(i['tipo'], 'OUTROS')
        c = (impostos_cfg or {}).get(k, '')
        if not c:
            return None, f'Falta a conta de {k} a recolher' + (f' ({i["tipo"]} entra na CSRF)' if k != i['tipo'] else '')
        linhas.append({'lado': 'C', 'conta': c, 'valor': i['valor'], 'cc': '', 'hist': (f'{i["nome"]}' + ('' if 'RETID' in i['nome'].upper() else ' RETIDO')
                                                                                + ' ' + re.sub(r'^(VALOR|DEVOLUÇÃO) ', '', hist))[:120]})
    if n['devolucao']:
        for l in linhas:
            l['lado'] = 'C' if l['lado'] == 'D' else 'D'
    assert sum(l['valor'] for l in linhas if l['lado'] == 'D') == sum(l['valor'] for l in linhas if l['lado'] == 'C')
    return [l for l in linhas if l['valor']], ''


def arquivo_dominio(notas_linhas):
    """Leiaute 11758 do sistema contábil ("Excel (3.1) — Lançamentos Contábeis em Lote com Filial e Centro de Custos"):
    texto, campos separados por ";", decimal ",", sem separador de milhar e sem delimitador de texto, nesta ordem:
    Data (DD/MM/AAAA); Débito; Crédito; Valor; Cód. Histórico; Complemento; Início de Lote ("1"); Matriz/Filial; CC Débito;
    CC Crédito. Sem cabeçalho. Codificação Windows (ANSI)."""
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(planilha(notas_linhas))).active
    linhas = []
    limpa = lambda t: re.sub(r'[;\r\n\t]+', ' ', str(t or '')).strip()
    for row in ws.iter_rows(min_row=2, values_only=True):
        dt, deb, cre, val, ch, hist, lote, mf, ccd, ccc = row
        linhas.append(';'.join([dt.strftime('%d/%m/%Y'), str(deb or ''), str(cre or ''), f'{Decimal(str(val)):.2f}'.replace('.', ','),
                                str(ch or ''), limpa(hist), str(lote or ''), str(mf or ''), str(ccd or ''), str(ccc or '')]))
    arquivo_dominio.linhas = len(linhas)
    return ('\r\n'.join(linhas) + '\r\n').encode('cp1252', errors='replace')


def planilha_csv(notas_linhas):
    """Mesmas linhas da planilha, em CSV separado por vírgula (para importar no sistema contábil). Valor com vírgula decimal
    entre aspas ("17831,00"), data dd/mm/aaaa, codificação Windows (ANSI) com cabeçalho do modelo."""
    import csv
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(planilha(notas_linhas))).active
    out = io.StringIO()
    w = csv.writer(out, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator='\r\n')
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            w.writerow(row); continue
        dt, deb, cre, val, ch, hist, lote, mf, ccd, ccc = row
        w.writerow([dt.strftime('%d/%m/%Y'), deb or '', cre or '', f'{Decimal(str(val)):.2f}'.replace('.', ','), ch or '',
                    re.sub(r'[\r\n]+', ' ', hist or ''), lote or '', mf or '', ccd or '', ccc or ''])
    return out.getvalue().encode('cp1252', errors='replace')


def planilha(notas_linhas):
    """Modelo do sistema contábil: Data | Cód. Conta Debito | Cód. Conta Credito | Valor | Cód. Histórico | Complemento Histórico |
    Inicia Lote | Código Matriz/Filial | Centro de Custo Débito | Centro de Custo Crédito. Uma partida simples vai numa linha;
    a partida múltipla (rateio, retenção) abre o lote na primeira linha (Inicia Lote = "1", fixo, como pede o leiaute do sistema contábil)."""
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = 'Planilha1'
    ws.append(['Data', 'Cód. Conta Debito', 'Cód. Conta Credito', 'Valor', 'Cód. Histórico', 'Complemento Histórico', 'Inicia Lote',
               'Código Matriz/Filial', 'Centro de Custo Débito', 'Centro de Custo Crédito'])
    num = lambda c: int(c) if str(c).isdigit() else c
    # v3.0.220 (M-11): o valor vai como Decimal, não como float — float() introduzia erro de arredondamento
    # binário na planilha (ex.: 3511.68). O openpyxl grava Decimal como número; o formato é #,##0.00.
    val = lambda v: Decimal(str(v)).quantize(Decimal('0.01'))
    for n, ls in notas_linhas:
        dt = datetime.strptime(n['emissao'], '%Y-%m-%d')
        d = [l for l in ls if l['lado'] == 'D']; c = [l for l in ls if l['lado'] == 'C']
        if len(d) == 1 and len(c) == 1:
            ws.append([dt, num(d[0]['conta']), num(c[0]['conta']), val(d[0]['valor']), None, d[0]['hist'], 1, None,
                       num(d[0]['cc']) if d[0]['cc'] else None, num(c[0]['cc']) if c[0]['cc'] else None])
            continue
        for i, l in enumerate(c + d if not n['devolucao'] else d + c):
            dc = l['lado'] == 'D'
            ws.append([dt, num(l['conta']) if dc else None, None if dc else num(l['conta']), val(l['valor']), None, l['hist'],
                       1 if i == 0 else None, None,
                       (num(l['cc']) if l['cc'] else None) if dc else None, None if dc else (num(l['cc']) if l['cc'] else None)])
    for row in ws.iter_rows(min_row=2):
        row[0].number_format = 'DD/MM/YYYY'; row[3].number_format = '#,##0.00'
    for col, w in zip('ABCDEFGHIJ', (12, 16, 16, 14, 12, 70, 11, 18, 20, 20)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO(); wb.save(buf); planilha.linhas = ws.max_row - 1; return buf.getvalue()


# ------------------------------------------------------------------ guardar e rotas

def _tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_arquivos_v353 (company_id TEXT, sha TEXT, nome TEXT, inicio TEXT, fim TEXT, '
               'notas INTEGER, dados TEXT, em TEXT, PRIMARY KEY(company_id, sha))')
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_regras_v353 (company_id TEXT, fornecedor_cod TEXT, debito TEXT, credito TEXT, '
               'em TEXT, PRIMARY KEY(company_id, fornecedor_cod))')
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_excecoes_v353 (company_id TEXT, chave TEXT, debito TEXT, em TEXT, PRIMARY KEY(company_id, chave))')
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_cfg_v353 (company_id TEXT PRIMARY KEY, impostos TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_setor_v355 (company_id TEXT, escopo TEXT, chave TEXT, setor TEXT, em TEXT, '
               'PRIMARY KEY(company_id, escopo, chave))')   # escopo 'forn' (todas as notas do fornecedor) ou 'nota'
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_exportados_v353 (company_id TEXT, chave TEXT, em TEXT, PRIMARY KEY(company_id, chave))')
    db.execute('CREATE TABLE IF NOT EXISTS notas_cc_cfg_v363 (company_id TEXT PRIMARY KEY, modo TEXT, em TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS notas_mv_contas_v363 (company_id TEXT, chave TEXT, debito TEXT, em TEXT, '
               'PRIMARY KEY(company_id, chave))')     # v3.0.63: estoque/conta do MV → conta de débito da Domínio


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _ser(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, dict):
        return {k: _ser(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_ser(x) for x in v]
    return v


def _des(n):
    for k in ('liquido', 'original', 'acrescimo', 'desconto', 'total'):
        n[k] = Decimal(n[k])
    for lst in ('impostos', 'parcelas', 'rateio'):
        for x in n[lst]:
            x['valor'] = Decimal(x['valor'])
    return n


def _estado(db, cid, sha):
    row = db.execute('SELECT dados,nome FROM notas_mv_arquivos_v353 WHERE company_id=? AND sha=?', (cid, sha)).fetchone()
    if not row:
        raise HTTPException(404, 'Relatório não encontrado nesta empresa')
    lido = json.loads(row[0]); notas = [_des(n) for n in lido['notas']]
    regras = {f: {'debito': d, 'credito': c} for f, d, c in db.execute(
        'SELECT fornecedor_cod,debito,credito FROM notas_mv_regras_v353 WHERE company_id=?', (cid,))}
    exc = dict(db.execute('SELECT chave,debito FROM notas_mv_excecoes_v353 WHERE company_id=?', (cid,)))
    for esc_, ch, st in db.execute('SELECT escopo,chave,setor FROM notas_mv_setor_v355 WHERE company_id=?', (cid,)):
        if esc_ == 'forn':
            regras.setdefault(ch, {'debito': '', 'credito': ''})['setor'] = st
        else:
            exc['setor:' + ch] = st
    cfg = db.execute('SELECT impostos FROM notas_mv_cfg_v353 WHERE company_id=?', (cid,)).fetchone()
    imp = json.loads(cfg[0]) if cfg else {}
    exp = dict(db.execute('SELECT chave,em FROM notas_mv_exportados_v353 WHERE company_id=?', (cid,)))
    cmv = contas_mv(db, cid)
    for n in notas:
        _aplicar_contas_mv(n, cmv)
    if str(imp.get('_so_mv') or '') == '1':
        marcar_via_xml(notas, indice_xml(db, cid))
    return lido, notas, regras, exc, imp, exp, row[1]


def _palavra1(nome):
    # v3.0.220 (M-7): vale com qualquer tamanho — antes, 1ª palavra com < 3 letras virava '' e colidia com as demais.
    import unicodedata
    t = ''.join(c for c in unicodedata.normalize('NFD', str(nome or '').upper()) if not unicodedata.combining(c))
    return (re.findall(r'[A-Z0-9]+', t) or [''])[0]


def _num1(v):
    return re.sub(r'\D', '', str(v or '')).lstrip('0')


def indice_xml(db, cid):
    """v3.0.218: (número, 1ª palavra), (número, total) e (número, CNPJ) das notas XML guardadas da empresa —
    mesma regra de provisao_xml_v356.par_no_mv, no sentido inverso (CNPJ incluído na v3.0.220, M-7)."""
    idx = set()
    try:
        rows = db.execute('SELECT dados FROM notas_xml_v356 WHERE company_id=?', (cid,)).fetchall()
    except Exception:
        return idx
    for (blob,) in rows:
        n = json.loads(blob)
        num = _num1(n.get('numero'))
        if not num:
            continue
        idx.add(('N', num, _palavra1(n.get('fornecedor'))))
        cnpj = re.sub(r'\D', '', str(n.get('fornecedor_cod') or ''))
        if cnpj:
            idx.add(('C', num, cnpj))
        try:
            idx.add(('V', num, str(Decimal(str(n.get('total'))).quantize(Decimal('0.01')))))
        except Exception:
            pass
    return idx


def marcar_via_xml(notas, idx):
    """Com "só as notas do MV" ligado, a nota do MV que tem XML é provisionada pelo XML (itens e NCM): aqui ela não
    vai para o TXT e não conta como pendência. A nota do MV sem XML segue o fluxo normal do MV."""
    for n in notas:
        num = _num1(n.get('numero'))
        tot = str(Decimal(str(n['total'])).quantize(Decimal('0.01')))
        cnpj = re.sub(r'\D', '', str(n.get('fornecedor_cod') or ''))
        n['via_xml'] = bool(num) and (('N', num, _palavra1(n.get('fornecedor'))) in idx or ('V', num, tot) in idx
                                      or (bool(cnpj) and ('C', num, cnpj) in idx))
    return notas


def contas_mv(db, cid):
    """Regras "conta do MV → conta do sistema contábil". Chave 'C:40' = toda a conta 40 do MV; 'K:40-3' = só a conta de custo 3 dentro
    dela (mais específica, vence a 'C:')."""
    return dict(db.execute('SELECT chave,debito FROM notas_mv_contas_v363 WHERE company_id=?', (cid,)))


def _conta_da_linha(r, cmv):
    k = f"K:{r.get('conta_mv')}-{r.get('custo')}" if r.get('conta_mv') and r.get('custo') else ''
    if k and cmv.get(k):
        return cmv[k], k
    c = f"C:{r.get('conta_mv')}" if r.get('conta_mv') else ''
    return (cmv[c], c) if c and cmv.get(c) else ('', '')


def _aplicar_contas_mv(n, cmv):
    """v3.0.63: cada linha do rateio vai para a conta do sistema contábil do seu estoque no MV, com o seu setor. Linha sem regra usa a
    conta do fornecedor. Só entra em vigor quando ao menos uma linha da nota tem regra."""
    if not cmv:
        return
    linhas = []
    for r in n['rateio']:
        conta, origem = _conta_da_linha(r, cmv)
        r['conta_dominio'], r['regra_mv'] = conta, origem
        linhas.append({'conta': conta, 'valor': r['valor'], 'cc': r['setor']})
    if any(l['conta'] for l in linhas):
        n['debitos_mv'] = linhas


def _regra_da_nota(n, regras, exc):
    r = dict(regras.get(n['fornecedor_cod']) or {})
    if exc.get(n['chave']):
        r['debito'] = exc[n['chave']]
        r['_excecao'] = True          # v3.0.63: o débito só desta nota vence a classificação por NCM
    if exc.get('setor:' + n['chave']):
        r['setor'] = exc['setor:' + n['chave']]          # setor só desta nota vence o do fornecedor
    return r


def resumo(lido, notas, regras, exc, imp, exp, plano):
    analitica = lambda c: bool(c) and (not plano or (c in plano and plano[c].get('analytical')))
    forn = {}
    for n in notas:
        f = forn.setdefault(n['fornecedor_cod'], {'cod': n['fornecedor_cod'], 'nome': n['fornecedor'], 'notas': 0, 'total': Z,
                                                  'revisar': 0, 'regra': regras.get(n['fornecedor_cod']) or {}, 'tipos': set()})
        f['notas'] += 1; f['total'] += n['total'] * (-1 if n['devolucao'] else 1); f['tipos'].add(n['tipo'])
        ls, motivo = lancamentos(n, _regra_da_nota(n, regras, exc), imp)
        if ls:
            ruins = [l['conta'] for l in ls if not analitica(l['conta'])]
            if ruins:
                ls, motivo = None, f'Conta {ruins[0]} não é analítica no plano da empresa'
        n['_ok'], n['_motivo'] = bool(ls), motivo
        if not ls and not n.get('via_xml'):
            f['revisar'] += 1
    usados = {CONTA_DO_IMPOSTO.get(i['tipo'], 'OUTROS') for n in notas for i in n['impostos']}
    tipos_imp = list(CAMPOS_IMPOSTO) + (['OUTROS'] if 'OUTROS' in usados else [])
    lista = sorted(forn.values(), key=lambda f: (-(f['revisar'] > 0), -f['total']))
    for f in lista:
        f['total'] = _br(f['total']); f['tipos'] = sorted(f['tipos'])
    prontas = [n for n in notas if n['_ok']]
    via_xml = sum(1 for n in notas if n.get('via_xml'))
    return {'empresa': lido['empresa'], 'inicio': lido['inicio'], 'fim': lido['fim'], 'notas': len(notas), 'via_xml': via_xml,
            'prontas': len(prontas), 'revisar': len(notas) - len(prontas) - via_xml, 'exportadas': sum(1 for n in notas if n['chave'] in exp),
            'total': _br(sum((n['total'] * (-1 if n['devolucao'] else 1) for n in notas), Z)),
            'fornecedores': lista, 'impostos_tipos': tipos_imp, 'impostos': imp,
            'meses': sorted({n['emissao'][:7] for n in notas if n['emissao']})}


def _nota_json(n, exp, regras, exc, imp):
    ls, motivo = lancamentos(n, _regra_da_nota(n, regras, exc), imp)
    return {'chave': n['chave'], 'lancamento': n['lancamento'], 'numero': n['numero'], 'tipo': n['tipo'], 'emissao': n['emissao'],
            'total': _br(n['total']), 'liquido': _br(n['liquido']), 'descricao': n['descricao'], 'devolucao': n['devolucao'],
            'impostos': [{'nome': i['nome'], 'tipo': i['tipo'], 'valor': _br(i['valor'])} for i in n['impostos']],
            'rateio': [{'setor': r['setor'], 'setor_nome': r['setor_nome'], 'valor': _br(r['valor']), 'perc': r.get('perc', ''),
                        'conta_mv': r.get('conta_mv', ''), 'conta_mv_nome': r.get('conta_mv_nome', ''), 'custo': r.get('custo', ''),
                        'custo_nome': r.get('custo_nome', ''), 'conta_dominio': r.get('conta_dominio', '')} for r in n['rateio']],
            'excecao': exc.get(n['chave'], ''), 'setor_escolhido': exc.get('setor:' + n['chave'], ''), 'problemas': n['problemas'], 'avisos': n.get('avisos', []),
            'motivo': motivo, 'exportada': exp.get(n['chave'], ''), 'pagina': n['pagina'],
            'linhas': [{'lado': l['lado'], 'conta': l['conta'], 'valor': _br(l['valor']), 'cc': l['cc'], 'hist': l['hist']} for l in (ls or [])]}


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


def aceita_cc(plano, conta):
    """v3.0.63: o sistema contábil recusa centro de custo em conta patrimonial ("A conta 38 não permite rateio de centro de custo"):
    estoque, imobilizado, fornecedores, impostos a recolher. Centro de custo só em conta de resultado — classificação que
    não começa por 1 (ativo) nem 2 (passivo). Conta sem classificação conhecida: mantém o centro de custo."""
    cls = str((plano.get(conta) or {}).get('class_code') or '').strip()
    return not cls or cls.split('.')[0] not in ('1', '2')


MODOS_CC = {'nao': 'não enviar', 'resultado': 'só em contas de resultado', 'todas': 'em todas as contas'}


def modo_cc(db, cid, pedido=''):
    """Centro de custo no TXT do sistema contábil, por empresa: 'nao' | 'resultado' (padrão) | 'todas'. Depende de como as contas
    estão cadastradas no sistema contábil (conta sem centro de custo habilitado recusa o lote). O pedido grava a escolha."""
    _tabelas(db)
    if pedido:
        if pedido not in MODOS_CC:
            raise HTTPException(422, 'Centro de custo: use nao, resultado ou todas')
        db.execute('INSERT OR REPLACE INTO notas_cc_cfg_v363 VALUES (?,?,?)', (cid, pedido, _agora()))
        return pedido
    r = db.execute('SELECT modo FROM notas_cc_cfg_v363 WHERE company_id=?', (cid,)).fetchone()
    return r[0] if r and r[0] in MODOS_CC else 'resultado'


def contas_sem_cc(db, cid, pedido=None):
    """v3.0.97: contas que NÃO aceitam centro de custo no sistema contábil (cadastradas lá sem "permite rateio"), por empresa.
    Ex.: conta de despesa criada pelo TXT de Contas novas. pedido (texto "1196, 1201") grava a lista."""
    db.execute('CREATE TABLE IF NOT EXISTS notas_sem_cc_v3097 (company_id TEXT PRIMARY KEY, contas TEXT, em TEXT)')
    if pedido is not None:
        contas = sorted({c for c in re.findall(r'\d{1,12}', str(pedido))}, key=int)
        db.execute('INSERT OR REPLACE INTO notas_sem_cc_v3097 VALUES (?,?,?)', (cid, ','.join(contas), _agora()))
        return set(contas)
    r = db.execute('SELECT contas FROM notas_sem_cc_v3097 WHERE company_id=?', (cid,)).fetchone()
    return {c for c in (r[0] if r else '').split(',') if c}


def tirar_cc_patrimonial(ls, plano, modo='resultado', sem=frozenset()):
    """Remove o centro de custo das linhas que o sistema contábil recusaria ('nao' = todas; 'resultado' = contas de ativo/passivo;
    'todas' = nenhuma; e sempre as contas da lista 'sem centro de custo' da empresa); devolve quantas linhas mudaram."""
    n = 0
    for l in ls or []:
        if l.get('cc') and (modo == 'nao' or str(l['conta']) in sem or (modo == 'resultado' and not aceita_cc(plano, l['conta']))):
            l['cc'] = ''; n += 1
    return n


def _plano(db, cid):
    from hub_motor_v109 import _plan
    try:
        return _plan(db, cid)
    except Exception:
        return {}


@router.post('/company/{company_id}/notas-mv/ler')
async def rota_ler(company_id: str, req: Request, file: UploadFile, so_nfe: int = 0):
    """so_nfe=1 (v3.0.57): guarda só as notas de mercadoria (NOTA FISCAL e devolução); as de serviço vêm pelo XML."""
    cid, _db = _ctx(req, company_id, True)
    raw = await file.read(60 * 1024 * 1024 + 1)
    if len(raw) > 60 * 1024 * 1024:
        raise HTTPException(413, 'Relatório acima de 60 MB')
    from starlette.concurrency import run_in_threadpool
    try:
        lido = await run_in_threadpool(ler, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    fora = 0
    if so_nfe:
        todas = lido['notas']
        lido['notas'] = [n for n in todas if not eh_servico(n)]
        fora = len(todas) - len(lido['notas'])
        if not lido['notas']:
            raise HTTPException(422, f'O relatório não tem nota de mercadoria ({fora} de serviço ficaram fora).')
        ds = sorted(n['emissao'] for n in lido['notas'] if n['emissao'])
        lido['inicio'], lido['fim'] = (ds[0], ds[-1]) if ds else (lido['inicio'], lido['fim'])
        lido['hash'] = lido['hash'][:60] + 'nfe0'
    with _db() as db:
        _tabelas(db)
        db.execute('INSERT OR REPLACE INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)',
                   (cid, lido['hash'], (file.filename or 'notas.pdf')[:200], lido['inicio'], lido['fim'], len(lido['notas']),
                    json.dumps(_ser(lido), ensure_ascii=False), _agora()))
    return {'sha': lido['hash'], 'notas': len(lido['notas']), 'revisar': sum(1 for n in lido['notas'] if n['problemas']), 'servico_fora': fora}


def eh_servico(n):
    return 'SERVI' in (n.get('tipo') or '').upper()


def _filtro(notas, so_nfe=0, mes=''):
    """v3.0.63: o que a tela mostra e o TXT gera — só mercadoria (as notas de serviço vêm pelo XML) e/ou um mês de emissão.
    Filtra a visão; o relatório guardado continua inteiro (sem reimportar)."""
    if mes and not re.fullmatch(r'\d{4}-\d{2}', mes):
        raise HTTPException(422, 'Mês inválido (use AAAA-MM)')
    return [n for n in notas if not (so_nfe and eh_servico(n)) and not (mes and (n['emissao'] or '')[:7] != mes)]


@router.get('/company/{company_id}/notas-mv/contas')
def rota_contas_mv(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        rs = contas_mv(db, cid)
    return {'regras': [{'chave': k, 'conta_mv': k[2:].split('-')[0], 'custo': (k[2:].split('-') + [''])[1] if k.startswith('K:') else '',
                        'debito': v} for k, v in sorted(rs.items())]}


@router.get('/company/{company_id}/notas-mv')
def rota_lista(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        return {'cc': modo_cc(db, cid), 'sem_cc': ', '.join(sorted(contas_sem_cc(db, cid), key=int)), 'arquivos': [dict(zip(('sha', 'nome', 'inicio', 'fim', 'notas', 'em'), r)) for r in db.execute(
            'SELECT sha,nome,inicio,fim,notas,em FROM notas_mv_arquivos_v353 WHERE company_id=? ORDER BY em DESC', (cid,))]}


@router.delete('/company/{company_id}/notas-mv/{sha}')
def rota_excluir(company_id: str, sha: str, req: Request):
    """v3.0.60: exclui um relatório importado (regras, setores, retenções e o controle do que já foi para o sistema contábil ficam)."""
    cid, _db = _ctx(req, company_id, True)
    with _db() as db:
        _tabelas(db)
        n = db.execute('DELETE FROM notas_mv_arquivos_v353 WHERE company_id=? AND sha=?', (cid, sha)).rowcount
    if not n:
        raise HTTPException(404, 'Relatório não encontrado')
    return {'excluido': True}


@router.get('/company/{company_id}/notas-mv/{sha}')
def rota_resumo(company_id: str, sha: str, req: Request, so_nfe: int = 0, mes: str = ''):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        lido, todas, regras, exc, imp, exp, _ = _estado(db, cid, sha)
        notas = _filtro(todas, so_nfe, mes)
        r = resumo(lido, notas, regras, exc, imp, exp, _plano(db, cid))
        r['contas_mv'] = len(contas_mv(db, cid))
    meses = sorted({n['emissao'][:7] for n in todas if n['emissao'] and not (so_nfe and eh_servico(n))})
    r.update(meses_todos=meses, filtro={'so_nfe': bool(so_nfe), 'mes': mes}, ocultas=len(todas) - len(notas),
             servico_ocultas=sum(1 for n in todas if so_nfe and eh_servico(n) and not (mes and (n['emissao'] or '')[:7] != mes)))
    if mes:                      # período do cabeçalho = o mês filtrado
        ds = sorted(n['emissao'] for n in notas if n['emissao'])
        r['inicio'], r['fim'] = (ds[0], ds[-1]) if ds else (mes + '-01', mes + '-01')
    return r


@router.get('/company/{company_id}/notas-mv/{sha}/fornecedor/{cod}')
def rota_fornecedor(company_id: str, sha: str, cod: str, req: Request, so_nfe: int = 0, mes: str = ''):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        lido, notas, regras, exc, imp, exp, _ = _estado(db, cid, sha)
    ns = sorted((n for n in _filtro(notas, so_nfe, mes) if n['fornecedor_cod'] == cod), key=lambda n: n['emissao'])
    if not ns:
        raise HTTPException(404, 'Fornecedor não está neste relatório')
    # o código da natureza do MV costuma ser o mesmo código reduzido da conta do fornecedor na Domínio: vira só SUGESTÃO
    with _db() as db:
        plano = _plano(db, cid)
        setores = mais_setores(db, cid, _setores(notas))      # v3.0.63: dentro do with — a conexão fecha ao sair (antes: erro 500, painel em branco)
    sug = []
    for nat in sorted({n['natureza_mv'] for n in ns}):
        m = re.match(r'(\d+)\s+(.*)', nat)
        if m and m[1] in plano and plano[m[1]].get('analytical') and plano[m[1]]['description'][:12].upper() == m[2][:12].upper():
            sug.append({'code': m[1], 'description': plano[m[1]]['description']})
    with _db() as db:
        cmv = contas_mv(db, cid)
    return {'cod': cod, 'nome': ns[0]['fornecedor'], 'regra': regras.get(cod) or {}, 'natureza_mv': sorted({n['natureza_mv'] for n in ns}),
            'estoques': _estoques(ns, cmv, plano),
            'sugestao_credito': sug[0] if len(sug) == 1 else None, 'setores': setores,
            'notas': [_nota_json(n, exp, regras, exc, imp) for n in ns]}


def _estoques(ns, cmv, plano):
    """v3.0.63: para onde o MV mandou as notas deste fornecedor (conta contábil + conta de custo do rateio), com o total,
    a conta do sistema contábil já definida e a SUGESTÃO quando o código do MV existe no plano com o mesmo começo de nome
    (o MV costuma usar o código reduzido do sistema contábil). Nada é gravado sem o usuário."""
    agg = {}
    for n in ns:
        for r in n['rateio']:
            if not r.get('conta_mv'):
                continue
            k = (r['conta_mv'], r.get('custo', ''))
            a = agg.setdefault(k, {'conta_mv': r['conta_mv'], 'conta_mv_nome': r.get('conta_mv_nome', ''), 'custo': r.get('custo', ''),
                                   'custo_nome': r.get('custo_nome', ''), 'valor': Z, 'notas': set()})
            a['valor'] += r['valor']; a['notas'].add(n['chave'])
    out = []
    for (c, k), a in sorted(agg.items(), key=lambda x: -x[1]['valor']):
        conta, origem = _conta_da_linha(a, cmv)
        p = plano.get(c) or {}
        sug = c if (not conta and p.get('analytical') and a['conta_mv_nome'][:6].upper() == (p.get('description') or '')[:6].upper()) else ''
        out.append({**{x: a[x] for x in ('conta_mv', 'conta_mv_nome', 'custo', 'custo_nome')}, 'valor': _br(a['valor']), 'notas': len(a['notas']),
                    'conta_dominio': conta, 'regra': origem, 'sugestao': sug, 'sugestao_nome': (p.get('description') or '') if sug else ''})
    return out


def _setores(notas):
    """Setores que aparecem no relatório (código → nome mais completo), para escolher outro setor."""
    out = {}
    for n in notas:
        for r in n['rateio']:
            if r['setor'] and len(r['setor_nome']) > len(out.get(r['setor'], '')):
                out[r['setor']] = r['setor_nome']
    return [{'code': k, 'nome': v} for k, v in sorted(out.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0)]


def mais_setores(db, cid, lst):
    """v3.0.59: junta os setores incluídos pelo usuário (centro de custo que não aparece no relatório)."""
    db.execute('CREATE TABLE IF NOT EXISTS notas_setores_v359 (company_id TEXT, code TEXT, nome TEXT, em TEXT, PRIMARY KEY(company_id, code))')
    todos = {x['code']: x for x in lst}
    for c, nm in db.execute('SELECT code,nome FROM notas_setores_v359 WHERE company_id=?', (cid,)):
        todos.setdefault(c, {'code': c, 'nome': nm, 'incluido': True})
    return sorted(todos.values(), key=lambda x: int(x['code']) if x['code'].isdigit() else 0)


@router.post('/company/{company_id}/notas-setores')
async def rota_setor_novo(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    code = _setor_ok(o.get('code'))
    nome = re.sub(r'\s+', ' ', str(o.get('nome') or '')).strip().upper()[:60]
    if not code or not nome:
        raise HTTPException(422, 'Informe o código do centro de custo (como no sistema contábil) e o nome')
    with _db() as db:
        mais_setores(db, cid, [])
        db.execute('INSERT OR REPLACE INTO notas_setores_v359 VALUES (?,?,?,?)', (cid, code, nome, _agora()))
    return {'saved': True, 'setor': {'code': code, 'nome': nome}}


def _setor_ok(v):
    v = str(v or '').strip()
    if v and not re.fullmatch(r'\d{1,9}', v):
        raise HTTPException(422, 'Setor: informe o código numérico do centro de custo')
    return v


def _conta_ok(db, cid, c):
    c = str(c or '').strip()
    if not c:
        return ''
    if not re.fullmatch(r'\d{1,12}', c):
        raise HTTPException(422, f'Conta "{c}": use o código reduzido do sistema contábil (só números)')
    plano = _plano(db, cid)
    if plano and not (c in plano and plano[c].get('analytical')):
        raise HTTPException(409, f'Conta {c} não é analítica no plano de contas da empresa')
    return c


@router.post('/company/{company_id}/notas-mv/contas')
async def rota_conta_mv(company_id: str, req: Request):
    """v3.0.63: conta do sistema contábil para um estoque do MV — toda a conta contábil do MV ('C:40') ou só uma conta de custo dentro
    dela ('K:40-3'). Vale para todas as notas do MV, de qualquer fornecedor. Débito vazio apaga."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    conta_mv, custo = re.sub(r'\D', '', str(o.get('conta_mv') or '')), re.sub(r'\D', '', str(o.get('custo') or ''))
    if not conta_mv or len(conta_mv) > 9 or len(custo) > 9:
        raise HTTPException(422, 'Conta do MV inválida')
    chave = f'K:{conta_mv}-{custo}' if custo else f'C:{conta_mv}'
    with _db() as db:
        _tabelas(db)
        deb = _conta_ok(db, cid, o.get('debito'))
        if deb:
            db.execute('INSERT OR REPLACE INTO notas_mv_contas_v363 VALUES (?,?,?,?)', (cid, chave, deb, _agora()))
        else:
            db.execute('DELETE FROM notas_mv_contas_v363 WHERE company_id=? AND chave=?', (cid, chave))
    return {'saved': True, 'chave': chave, 'debito': deb}


@router.post('/company/{company_id}/notas-mv/regra')
async def rota_regra(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    cod = str(o.get('fornecedor_cod') or '').strip()
    if not cod:
        raise HTTPException(422, 'Fornecedor não informado')
    with _db() as db:
        _tabelas(db)
        deb, cre = _conta_ok(db, cid, o.get('debito')), _conta_ok(db, cid, o.get('credito'))
        if 'setor' in o:
            st = _setor_ok(o.get('setor'))
            if st:
                db.execute('INSERT OR REPLACE INTO notas_mv_setor_v355 VALUES (?,?,?,?,?)', (cid, 'forn', cod, st, _agora()))
            else:
                db.execute("DELETE FROM notas_mv_setor_v355 WHERE company_id=? AND escopo='forn' AND chave=?", (cid, cod))
        if not deb and not cre:
            db.execute('DELETE FROM notas_mv_regras_v353 WHERE company_id=? AND fornecedor_cod=?', (cid, cod))
        else:
            db.execute('INSERT OR REPLACE INTO notas_mv_regras_v353 VALUES (?,?,?,?,?)', (cid, cod, deb, cre, _agora()))
    return {'saved': True}


@router.post('/company/{company_id}/notas-mv/excecao')
async def rota_excecao(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    ch = str(o.get('chave') or '')
    with _db() as db:
        _tabelas(db)
        if 'setor' in o:
            st = _setor_ok(o.get('setor'))
            if st:
                db.execute('INSERT OR REPLACE INTO notas_mv_setor_v355 VALUES (?,?,?,?,?)', (cid, 'nota', ch, st, _agora()))
            else:
                db.execute("DELETE FROM notas_mv_setor_v355 WHERE company_id=? AND escopo='nota' AND chave=?", (cid, ch))
            if 'debito' not in o:
                return {'saved': True}
        deb = _conta_ok(db, cid, o.get('debito'))
        if deb:
            db.execute('INSERT OR REPLACE INTO notas_mv_excecoes_v353 VALUES (?,?,?,?)', (cid, ch, deb, _agora()))
        else:
            db.execute('DELETE FROM notas_mv_excecoes_v353 WHERE company_id=? AND chave=?', (cid, ch))
    return {'saved': True}


@router.post('/company/{company_id}/notas-mv/impostos')
async def rota_impostos(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    with _db() as db:
        _tabelas(db)
        imp = {k: _conta_ok(db, cid, v) for k, v in (o.get('impostos') or {}).items() if k in CAMPOS_IMPOSTO + ('OUTROS',)}
        db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (cid, json.dumps({k: v for k, v in imp.items() if v})))
    return {'saved': True}


@router.get('/company/{company_id}/notas-mv/{sha}/dominio.csv')
def rota_csv(company_id: str, sha: str, req: Request, inicio: str = '', fim: str = '', repetir: int = 0, so_nfe: int = 0, cc: str = '', sem_cc: str | None = None):
    return rota_planilha(company_id, sha, req, inicio, fim, repetir, 'csv', so_nfe, cc, sem_cc)


@router.get('/company/{company_id}/notas-mv/{sha}/dominio.xlsx')
def rota_planilha(company_id: str, sha: str, req: Request, inicio: str = '', fim: str = '', repetir: int = 0, formato: str = 'xlsx', so_nfe: int = 0, cc: str = '', sem_cc: str | None = None):
    cid, _db = _ctx(req, company_id, True)      # v3.0.158: marca as notas como exportadas: exige o token da tela (CSRF)
    if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', inicio) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim)) or fim < inicio:
        raise HTTPException(422, 'Informe o período (data inicial e final)')
    with _db() as db:
        _tabelas(db)
        lido, notas, regras, exc, imp, exp, nome = _estado(db, cid, sha)
        plano = _plano(db, cid)
        modo = modo_cc(db, cid, cc)
        sem = contas_sem_cc(db, cid, sem_cc)
    analitica = lambda c: not plano or (c in plano and plano[c].get('analytical'))
    no_per = [n for n in _filtro(notas, so_nfe) if inicio <= n['emissao'] <= fim]     # so_nfe: as de serviço vêm pelo XML
    sel, pend, ja, pelo_xml = [], [], 0, 0
    for n in sorted(no_per, key=lambda n: (n['emissao'], int(n['lancamento'] or 0))):
        if n['chave'] in exp and not repetir:
            ja += 1; continue
        if n.get('via_xml'):          # v3.0.218: provisionada pelo XML; não entra aqui nem bloqueia o arquivo
            pelo_xml += 1; continue
        ls, motivo = lancamentos(n, _regra_da_nota(n, regras, exc), imp)
        if ls and not all(analitica(l['conta']) for l in ls):
            ls, motivo = None, 'conta fora do plano'
        tirar_cc_patrimonial(ls, plano, modo, sem)
        (sel.append((n, ls)) if ls else pend.append((n, motivo)))
    if pend:
        n, mot = pend[0]
        raise HTTPException(409, f'{len(pend)} nota{"s" if len(pend) > 1 else ""} do período ainda sem lançamento completo. '
                                 f'Ex.: NF {n["numero"]} {n["fornecedor"]}: {mot}.')
    if not sel:
        raise HTTPException(409, f'Nenhuma nota de {_br_d(inicio)} a {_br_d(fim)}' + (f' que ainda não tenha ido para o sistema contábil ({ja} já foram; '
                                 'marque "gerar de novo" se excluiu a importação).' if ja else '.')
                            + (f' {pelo_xml} vão pela provisão do XML.' if pelo_xml else ''))
    body = arquivo_dominio(sel) if formato == 'csv' else planilha(sel)
    with _db() as db:
        db.executemany('INSERT OR REPLACE INTO notas_mv_exportados_v353 VALUES (?,?,?)', [(cid, n['chave'], _agora()) for n, _ in sel])
    m1, m2 = inicio[:7], fim[:7]
    arq = f'NOTAS_ENTRADA_MV_{m1[5:]}-{m1[:4]}' + ('' if m1 == m2 else f'_a_{m2[5:]}-{m2[:4]}')
    return Response(body, media_type='text/plain; charset=windows-1252' if formato == 'csv' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{arq}.{"txt" if formato == "csv" else "xlsx"}"', 'X-DMF-Notas': str(len(sel)),
                             'X-DMF-Ja-Exportados': str(ja), 'X-DMF-Pelo-Xml': str(pelo_xml), 'X-DMF-Linhas': str(arquivo_dominio.linhas if formato == 'csv' else planilha.linhas)})


def _br_d(iso):
    return '/'.join(reversed(iso.split('-')))
