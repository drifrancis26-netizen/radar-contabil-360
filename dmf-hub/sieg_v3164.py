"""v3.0.164 — Buscar no SIEG os XML das notas recebidas (API SIEG para Clientes SIEG, modo direto).

Contrato conferido na documentação oficial (integracoes.sieg.com › API SIEG para Clientes SIEG), em 18/11/2026:
  * POST https://api.sieg.com/api/v1/create-jwt com o cabeçalho X-Access-Mode: direct → JWT que vale 24 h;
  * POST https://api.sieg.com/api/v1/baixar-xmls com Authorization: Bearer {JWT} e X-API-Key: {chave};
    corpo: TipoXml (1 NF-e, 2 CT-e, 3 NFS-e), Take (máx. 50), Skip, DataEmissaoInicio/Fim (AAAA-MM-DD), CnpjDest, CnpjTom,
    BaixarEventos; limite de 2 requisições por minuto por chave (HTTP 429 ao exceder).
A chave é criada pelo administrador da conta SIEG em Minha Conta › Integrações API SIEG e só aparece uma vez.

Regras:
  * a chave fica só nesta máquina (pasta de dados, fora do Git), nunca volta para a tela (só os 4 últimos caracteres);
  * a busca só roda quando o usuário pede, para uma empresa e um mês; as notas entram pelo MESMO caminho da importação
    de XML (provisao_xml_v356.gravar_pacote): só as em que a empresa é tomadora, sem duplicar. Nada é lançado.
"""
import base64
import hashlib
import io
import json
import os
import re
import threading
import time
import zipfile
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Request

import hub_api

router = APIRouter(prefix='/api/v3164/sieg')
BASE = 'https://api.sieg.com/api/v1'
INTERVALO = 31.0            # 2 requisições por minuto por chave
TAKE = 50
MAX_REQ = 200               # trava de segurança por busca (6.000 XML)
TIPOS = ((1, 'NF-e', 'CnpjDest'), (3, 'NFS-e', 'CnpjDest'), (2, 'CT-e', 'CnpjTom'))
ALTERNATIVO = {3: 'CnpjTom'}   # v3.0.172: NFS-e vem pelo destinatário; o tomador só é tentado se não vier nada
# v3.0.169: NFS-e recebida é buscada pelo TOMADOR e pelo DESTINATÁRIO (o SIEG usa um ou outro conforme o padrão da
#   prefeitura); arquivo repetido entre as duas buscas é descartado
EMITIDAS = ((1, 'NF-e'), (3, 'NFS-e'), (4, 'NFC-e'))
_JWT = {'token': '', 'ate': 0.0}
_JOBS = {}                  # company_id → andamento
_VAZIO = ['']               # última resposta do SIEG (status/mensagem), para o diagnóstico
_TRAVA = threading.Lock()   # uma chamada ao SIEG por vez (o limite é por chave)
_ULTIMA = [0.0]


class SiegErro(Exception):
    pass


class SiegAcesso(SiegErro):
    """Token ou chave recusados."""


# ------------------------------------------------------------------ chave (só nesta máquina)
def _pasta():
    return hub_api.STORE / 'sieg'


def _arq(eid=''):
    """v3.0.165: cada escritório pode ter a própria chave (cada um tem a sua conta no SIEG); sem ela, vale a chave geral."""
    eid = re.sub(r'[^A-Za-z0-9_]', '', eid or '')
    return _pasta() / (f'chave_{eid}' if eid else 'chave')


def _ler(a):
    try:
        return a.read_text(encoding='utf-8').strip()
    except Exception:
        return ''


def _chave(eid=''):
    """v3.0.168: empresa de um escritório usa SÓ a chave daquele escritório (a conta SIEG de um escritório não serve às
    empresas de outro). A chave geral vale só para empresa sem escritório."""
    if eid:
        return _ler(_arq(eid))
    if os.environ.get('DMF_SIEG_API_KEY'):
        return os.environ['DMF_SIEG_API_KEY'].strip()
    return _ler(_arq())


def config_publica(eid=''):
    k = _chave(eid)
    propria = bool(eid and k)
    geral = _ler(_arq()) or os.environ.get('DMF_SIEG_API_KEY', '')
    return {'configurada': bool(k), 'final': ('…' + k[-4:]) if len(k) >= 8 else '',
            'do_ambiente': not eid and bool(os.environ.get('DMF_SIEG_API_KEY')) and not _ler(_arq()),
            'escritorio': eid, 'propria_do_escritorio': propria,
            'geral_disponivel': bool(eid and not k and _ler(_arq())), 'final_geral': ('…' + geral[-4:]) if eid and len(geral) >= 8 else ''}


def mover_geral_para(eid):
    """A chave geral (salva antes de existir o escritório) passa a ser a deste escritório, e deixa de ser geral."""
    k = _ler(_arq())
    if not eid or not k:
        raise HTTPException(422, 'Não há chave geral para mover.')
    salvar_chave(k, eid)
    _arq().unlink(missing_ok=True)
    return config_publica(eid)


def salvar_chave(chave: str, eid=''):
    chave = (chave or '').strip()
    arq = _arq(eid)
    if chave == 'APAGAR':
        arq.unlink(missing_ok=True)
        _JWT.update(token='', ate=0.0)
        return config_publica(eid)
    if len(chave) < 16 or len(chave) > 400 or re.search(r'\s', chave):
        raise HTTPException(422, 'Chave inválida: cole a Chave API do SIEG inteira, sem espaços.')
    _pasta().mkdir(parents=True, exist_ok=True)
    arq.write_text(chave, encoding='utf-8')
    try:
        os.chmod(arq, 0o600)
    except Exception:
        pass
    return config_publica(eid)


def apagar_chave_escritorio(eid):
    if eid:
        _arq(eid).unlink(missing_ok=True)


# ------------------------------------------------------------------ transporte (trocável nos testes)
def _http(url, headers, corpo=None):
    """Devolve (status, bytes, content_type)."""
    import httpx
    r = httpx.post(url, headers=headers, json=corpo, timeout=120)
    return r.status_code, r.content, r.headers.get('content-type', '')


def _esperar():
    falta = INTERVALO - (time.monotonic() - _ULTIMA[0])
    if _ULTIMA[0] and falta > 0:
        time.sleep(falta)
    _ULTIMA[0] = time.monotonic()


def _msg_erro(status, corpo):
    try:
        o = json.loads(corpo.decode('utf-8', 'replace'))
        t = o if isinstance(o, str) else (o.get('message') or o.get('Message') or o.get('mensagem') or o.get('error') or o.get('detail') or '')
    except Exception:
        t = corpo[:200].decode('utf-8', 'replace')
    return f'SIEG respondeu {status}' + (f': {str(t)[:200]}' if t else '')


def _jwt():
    if _JWT['token'] and time.time() < _JWT['ate']:
        return _JWT['token']
    st, corpo, _ct = _http(f'{BASE}/create-jwt', {'X-Access-Mode': 'direct', 'Accept': 'application/json'})
    if st >= 400:
        raise SiegAcesso('Não foi possível gerar o token no SIEG. ' + _msg_erro(st, corpo))
    txt = corpo.decode('utf-8', 'replace').strip()
    tok = ''
    try:
        o = json.loads(txt)
        if isinstance(o, str):
            tok = o
        elif isinstance(o, dict):
            alvo = o.get('data') if isinstance(o.get('data'), dict) else o
            tok = next((str(alvo[k]) for k in ('token', 'jwt', 'Token', 'Jwt', 'accessToken', 'access_token', 'jwtToken') if alvo.get(k)), '')
            if not tok and isinstance(o.get('data'), str):
                tok = o['data']
    except ValueError:
        tok = txt
    if not re.fullmatch(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', tok or ''):
        raise SiegAcesso('O SIEG não devolveu um token no formato esperado.')
    _JWT.update(token=tok, ate=time.time() + 23 * 3600)
    return tok


def _b64(s):
    try:
        return base64.b64decode(s, validate=False)
    except Exception:
        return b''


def _xmls_do_zip(raw):
    out = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for i in z.infolist():
            if not i.is_dir() and i.filename.lower().endswith('.xml') and i.file_size <= 5_000_000:
                out.append(z.read(i))
    return out


def xmls_da_resposta(corpo: bytes, ct: str = ''):
    """A documentação descreve 'XML compactado em ZIP (Base64)' e também 'o retorno padrão da API antiga' (lista de XML em
    Base64). Aceita os dois, e o zip binário."""
    if corpo[:2] == b'PK':
        return _xmls_do_zip(corpo)
    txt = corpo.decode('utf-8', 'replace').strip()
    if not txt:
        return []
    try:
        o = json.loads(txt)
    except ValueError:
        o = txt
    if isinstance(o, dict):
        o = next((o[k] for k in ('xmls', 'Xmls', 'data', 'Data', 'zip', 'Zip', 'arquivo', 'file', 'result') if o.get(k)), [])
    itens = o if isinstance(o, list) else [o]
    out = []
    for it in itens:
        if isinstance(it, dict):
            it = next((it[k] for k in ('xml', 'Xml', 'XML', 'conteudo', 'content') if it.get(k)), '')
        if not isinstance(it, str) or not it.strip():
            continue
        if it.lstrip().startswith('<'):
            out.append(it.encode('utf-8'))
            continue
        raw = _b64(it)
        if raw[:2] == b'PK':
            out.extend(_xmls_do_zip(raw))
        elif raw.lstrip()[:1] == b'<':
            out.append(raw)
    return out


def baixar(cnpj: str, tipo: int, campo: str, inicio: str, fim: str, skip: int, eid: str = '', eventos: bool = True):
    """Uma página (até 50 XML + eventos). Respeita o limite de 2/min e tenta de novo uma vez se vier 429."""
    chave = _chave(eid)
    if not chave:
        raise SiegErro('A Chave API do SIEG ainda não foi informada.')
    corpo = {'TipoXml': tipo, 'Take': TAKE, 'Skip': skip, 'DataEmissaoInicio': inicio, 'DataEmissaoFim': fim, campo: cnpj,
             'BaixarEventos': bool(eventos)}
    for tentativa in (1, 2, 3):
        with _TRAVA:
            _esperar()
            st, resp, ct = _http(f'{BASE}/baixar-xmls', {'Authorization': f'Bearer {_jwt()}', 'X-API-Key': chave,
                                                        'Accept': 'application/json', 'Content-Type': 'application/json'}, corpo)
        if st == 429 and tentativa < 3:
            time.sleep(INTERVALO * tentativa)
            continue
        if st == 401 and tentativa == 1:
            _JWT.update(token='', ate=0.0)       # token vencido ou recusado: gera outro uma vez
            continue
        if st == 404 or (st == 400 and re.search(r'(?i)nenhum|n[aã]o (foram )?encontrad', (resp or b'').decode('utf-8', 'replace'))):
            _VAZIO[0] = _msg_erro(st, resp)          # v3.0.169: guardado para o diagnóstico (o que o SIEG disse ao vir vazio)
            return []
        _VAZIO[0] = f'SIEG respondeu {st}'
        if st in (401, 403):
            raise SiegAcesso('O SIEG recusou a chave (confira se ela está ativa, não venceu e tem nível de leitura). ' + _msg_erro(st, resp))
        if st >= 400:
            raise SiegErro(_msg_erro(st, resp))
        return xmls_da_resposta(resp, ct)
    raise SiegErro('O SIEG pediu para aguardar (limite de 2 requisições por minuto). Tente de novo em alguns minutos.')


# ------------------------------------------------------------------ busca do mês (em segundo plano)
def _mes_limites(mes):
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', mes or ''):
        raise HTTPException(422, 'Informe o mês (AAAA-MM)')
    a, m = int(mes[:4]), int(mes[5:])
    ult = (date(a + (m == 12), m % 12 + 1, 1) - date.resolution).day
    return f'{mes}-01', f'{mes}-{ult:02d}'


def _periodo(o):
    """v3.0.168: período livre (de/até, por dia); 'mes' continua aceito. Até 1 ano por busca."""
    ini, fim = str(o.get('inicio') or ''), str(o.get('fim') or '')
    if not ini and not fim:
        return _mes_limites(str(o.get('mes') or ''))
    try:
        a, b = date.fromisoformat(ini), date.fromisoformat(fim)
    except ValueError:
        raise HTTPException(422, 'Informe as datas de início e fim (AAAA-MM-DD).')
    if a > b:
        raise HTTPException(422, 'A data inicial é depois da final.')
    if (b - a).days > 366:
        raise HTTPException(422, 'Busque no máximo 1 ano por vez.')
    return a.isoformat(), b.isoformat()


def _classe(raw):
    """Para a conferência: 'nota', 'evento' ou 'outro' (sem abrir o XML inteiro)."""
    c = raw[:6000]
    if re.search(rb'<(\w+:)?(procEvento|evento[\s>]|infEvento|pedRegEvento|infPedReg|retEvento)', c):
        return 'evento'
    if re.search(rb'<(\w+:)?(nfeProc|NFe|cteProc|CTe|NFSe|CompNfse|Nfse|ListaNfse|infNFSe|CFe)\b', c):
        return 'nota'
    return 'outro'


def _paginar(cnpj, tipo, campo, inicio, fim, eid, job, rotulo, acum, reqs, vistos=None, eventos=False):
    """Baixa todas as páginas de um tipo; devolve quantos arquivos NOVOS vieram (repetidos entre buscas saem)."""
    skip, antes, pags, rep = 0, len(acum), 0, 0
    d = {'busca': rotulo, 'filtro': campo, 'paginas': 0, 'arquivos': 0, 'notas': 0, 'eventos': 0, 'outros': 0, 'repetidos': 0, 'sieg': '', 'com_eventos': eventos}
    while reqs[0] < MAX_REQ:
        job.update(etapa=f'{rotulo}: baixando do SIEG ({job.get("base", 0) + len(acum)} arquivos até agora)')
        _VAZIO[0] = ''
        pag = baixar(cnpj, tipo, campo, inicio, fim, skip, eid, eventos)
        reqs[0] += 1
        d['paginas'] += 1
        d['sieg'] = _VAZIO[0]
        notas_pag = 0
        for x in pag:
            notas_pag += _classe(x) != 'evento'          # o Skip conta as notas da página, repetidas ou não
            h = hashlib.sha1(x).digest()
            if vistos is not None and h in vistos:
                d['repetidos'] += 1
                continue
            if vistos is not None:
                vistos.add(h)
            acum.append(x)
            k = _classe(x)
            d[{'nota': 'notas', 'evento': 'eventos'}.get(k, 'outros')] += 1
        d.setdefault('por_pagina', []).append(notas_pag)
        job['baixados'] = job.get('base', 0) + len(acum)
        # v3.0.172: página com menos de 50 notas é a última (a "página curta" da v3.0.170 era efeito do filtro de eventos);
        #   poupa um pedido de 30 s por passada
        if notas_pag < TAKE:
            break
        skip += notas_pag
    else:
        job['aviso'] = f'Parou em {MAX_REQ * TAKE} arquivos por segurança: divida o período e busque de novo.'
    d['arquivos'] = len(acum) - antes
    job.setdefault('diag', []).append(d)
    return d['arquivos']


def _tudo(cnpj, tipo, campo, inicio, fim, eid, job, rotulo, acum, reqs, vistos):
    """v3.0.171: com BaixarEventos ligado o SIEG só devolve as notas QUE TÊM evento (conferido com o portal: 114 de 140
    NF-e, 13 de 99 NFS-e). Por isso são duas passadas: as notas (sem eventos) e depois os eventos (cancelamentos)."""
    n = _paginar(cnpj, tipo, campo, inicio, fim, eid, job, rotulo, acum, reqs, vistos, False)
    if n:
        n += _paginar(cnpj, tipo, campo, inicio, fim, eid, job, rotulo + ' (eventos)', acum, reqs, vistos, True)
    return n


def buscar_mes(cid: str, cnpj: str, mes, job: dict, eid: str = '', emitidas: bool = False):
    import provisao_xml_v356 as PX
    inicio, fim = mes if isinstance(mes, tuple) else _mes_limites(mes)
    rot = f'{inicio[8:]}/{inicio[5:7]}/{inicio[:4]} a {fim[8:]}/{fim[5:7]}/{fim[:4]}'
    xmls, reqs = [], [0]
    contagem, vistos = {}, set()
    job['diag'] = []
    for tipo, nome, campo in TIPOS:
        n = _tudo(cnpj, tipo, campo, inicio, fim, eid, job, f'Recebidas {nome}', xmls, reqs, vistos)
        if not n and tipo in ALTERNATIVO:
            n = _tudo(cnpj, tipo, ALTERNATIVO[tipo], inicio, fim, eid, job, f'Recebidas {nome}', xmls, reqs, vistos)
        contagem[f'Recebidas {nome}'] = contagem.get(f'Recebidas {nome}', 0) + n
    res = {'baixados': len(xmls), 'novas': 0, 'repetidas': 0, 'atualizadas': 0, 'nao_tomadora': 0, 'erros': 0,
           'periodo': [inicio, fim], 'contagem': contagem}
    if xmls:
        job.update(etapa='Lendo e conferindo as notas recebidas')
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
            for k, x in enumerate(xmls):
                z.writestr(f'sieg_{k:05d}.xml', x)
        notas, erros = PX.ler_pacote(b.getvalue(), f'SIEG {rot}.zip')
        eventos = list(PX.ler_pacote.eventos)
        with hub_api._db() as db:
            r = PX.gravar_pacote(db, cid, notas, eventos, erros, f'SIEG {rot} (API)')
        res.update(novas=r['novas'], repetidas=r['repetidas'], atualizadas=r.get('atualizadas', 0),
                   nao_tomadora=r['nao_tomadora'], erros=len(erros), lidas=r.get('lidas', len(notas)),
                   eventos=sum(d['eventos'] for d in job['diag']), cancelamentos=r.get('cancelamentos', 0),
                   problemas=[e.get('erro', '')[:160] for e in (erros or [])][:10])
    if emitidas:
        job['base'] = len(xmls)
        emi = []
        for tipo, nome in EMITIDAS:
            contagem[f'Emitidas {nome}'] = _tudo(cnpj, tipo, 'CnpjEmit', inicio, fim, eid, job, f'Emitidas {nome}', emi, reqs, vistos)
        res['baixados'] += len(emi)
        job.update(etapa='Guardando as notas emitidas')
        import notas_emitidas_v3168 as NE
        with hub_api._db() as db:
            res['emitidas'] = NE.gravar(db, cid, cnpj, emi)
    if job.get('aviso'):
        res['aviso'] = job['aviso']
    res['diagnostico'] = job.get('diag', [])
    _gravar_diag(cid, res)
    return res


def _gravar_diag(cid, res):
    """v3.0.169: resumo da última busca na pasta de diagnóstico (só contagens e respostas do SIEG; sem XML nem chave)."""
    try:
        p = hub_api.STORE / 'diagnostico'
        p.mkdir(parents=True, exist_ok=True)
        (p / 'sieg_ultima_busca.json').write_text(json.dumps({'empresa': cid, 'em': datetime.now().isoformat(timespec='seconds'), **res},
                                                            ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    except Exception:
        pass


def _rodar(cid, cnpj, mes, eid='', emitidas=False):
    job = _JOBS[cid]
    try:
        job['resultado'] = buscar_mes(cid, cnpj, mes, job, eid, emitidas)
        job.update(situacao='pronto', etapa='')
    except SiegErro as e:
        job.update(situacao='erro', erro=str(e), etapa='')
    except HTTPException as e:
        job.update(situacao='erro', erro=str(e.detail), etapa='')
    except Exception as e:
        job.update(situacao='erro', erro=f'Falha ao buscar no SIEG ({type(e).__name__}: {str(e)[:160]}). Nada foi perdido.', etapa='')
    job['fim'] = datetime.now().isoformat(timespec='seconds')


# ------------------------------------------------------------------ rotas
def _admin(req):
    import usuarios_v210 as SV
    if not SV.servidor():
        import server
        server._session(req, req.method not in ('GET', 'HEAD'))
        return
    SV.exige(req, admin=req.method not in ('GET', 'HEAD'))


def _eid(e):
    e = str(e or '')
    if e and not re.fullmatch(r'esc_[a-f0-9]{10}', e):
        raise HTTPException(422, 'Escritório inválido.')
    return e


@router.get('/config')
def r_config(req: Request, escritorio: str = ''):
    _admin(req)
    return config_publica(_eid(escritorio))


@router.post('/config')
async def r_salvar(req: Request):
    _admin(req)
    o = await req.json()
    return salvar_chave(str(o.get('chave') or ''), _eid(o.get('escritorio')))


@router.post('/testar')
async def r_testar(req: Request):
    """Gera o token e pede uma página mínima: confirma que a chave é aceita. Conta como 1 requisição no limite do SIEG."""
    _admin(req)
    try:
        o = await req.json()
    except Exception:
        o = {}
    eid = _eid((o or {}).get('escritorio'))
    if not _chave(eid):
        raise HTTPException(422, 'Informe a Chave API do SIEG primeiro.')
    hoje = date.today().isoformat()
    try:
        from starlette.concurrency import run_in_threadpool
        await run_in_threadpool(baixar, '00000000000000', 1, 'CnpjDest', hoje, hoje, 0, eid)
    except SiegAcesso as e:
        raise HTTPException(502, str(e))
    except SiegErro:
        pass                    # passou pela autenticação; o filtro de teste (CNPJ zerado) pode ser recusado
    except Exception as e:
        raise HTTPException(502, f'Não foi possível falar com o SIEG ({type(e).__name__}). Confira a internet desta máquina.')
    return {'ok': True, 'mensagem': 'O SIEG aceitou a chave.'}


@router.post('/mover-geral')
async def r_mover(req: Request):
    _admin(req)
    o = await req.json()
    return mover_geral_para(_eid(o.get('escritorio')))


@router.get('/company/{company_id}/config')
def r_config_empresa(company_id: str, req: Request):
    """Qual chave vale para esta empresa (a do escritório dela ou a geral). Só leitura; não devolve a chave."""
    from provisao_xml_v356 import _ctx
    import escritorios_v3165 as ES
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        eid = ES.escritorio_da_empresa(db, cid)
        nome = ES.nome(db, eid) if eid else ''
    return {**config_publica(eid), 'escritorio_nome': nome}


@router.post('/company/{company_id}/buscar')
async def r_buscar(company_id: str, req: Request):
    from provisao_xml_v356 import _ctx
    from hub_setup import company_record
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    per = _periodo(o)
    emitidas = bool(o.get('emitidas'))
    import escritorios_v3165 as ES
    with _db() as db:
        cnpj = re.sub(r'\D', '', company_record(db, cid)[0] or '')
        eid = ES.escritorio_da_empresa(db, cid)
    if len(cnpj) != 14:
        raise HTTPException(422, 'A empresa precisa ter o CNPJ cadastrado para buscar no SIEG.')
    if not _chave(eid):
        raise HTTPException(422, 'A Chave API do SIEG ainda não foi informada para o escritório desta empresa (Provisões › XML › Buscar no SIEG).')
    if (_JOBS.get(cid) or {}).get('situacao') == 'rodando':
        raise HTTPException(409, 'Já há uma busca no SIEG em andamento para esta empresa.')
    _JOBS[cid] = {'situacao': 'rodando', 'mes': per[0][:7], 'inicio_per': per[0], 'fim_per': per[1], 'emitidas': emitidas, 'etapa': 'Começando', 'baixados': 0,
                  'inicio': datetime.now().isoformat(timespec='seconds')}
    threading.Thread(target=_rodar, args=(cid, cnpj, per, eid, emitidas), daemon=True).start()
    return _JOBS[cid]


@router.get('/company/{company_id}/status')
def r_status(company_id: str, req: Request):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id)
    return _JOBS.get(cid) or {'situacao': 'parado'}
