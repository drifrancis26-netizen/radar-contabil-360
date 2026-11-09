"""v3.0.56 — Provisão de notas de entrada a partir dos XML (NF-e, NFS-e Nacional, NFS-e ABRASF e CT-e).

Mesma lógica das notas do MV (notas_mv_v353): classificação por fornecedor (aqui pelo CNPJ), exceção por nota, setor
(centro de custo) por fornecedor ou por nota, retenções em quatro contas (CSRF, IRRF, ISS, INSS), período escolhido e
nota já exportada não vai de novo. A nota é identificada pela CHAVE do XML: importar o mesmo XML de novo (em outro zip,
outro mês) não duplica.

Só entra nota em que a empresa é a TOMADORA (NFS-e), a DESTINATÁRIA (NF-e) ou a tomadora do frete (CT-e, toma3/toma4).
Provas: NFS-e  vServ − desconto incondicionado − retenções = líquido;  CT-e  vRec = vTPrest (ou aviso);  NF-e  vNF > 0.
Setor: o XML não traz; vem do fornecedor/nota e, se houver relatório do MV importado, sugerido pela mesma nota no MV.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response

import notas_mv_v353 as MV

router = APIRouter(prefix='/api/v22')
Z = Decimal('0')
MAX_XML = 2 * 1024 * 1024
MAX_ARQ = 5000


def _l(tag):
    return tag.rsplit('}', 1)[-1]


def _no(raiz, caminho):
    """Primeiro nó pelo caminho de nomes locais ('a/b/c'); ignora namespaces."""
    atual = [raiz]
    for parte in caminho.split('/'):
        prox = []
        for n in atual:
            prox.extend(c for c in n if _l(c.tag) == parte)
        if not prox:
            return None
        atual = prox
    return atual[0]


def _ou(n, alt):
    return n if n is not None else alt()


def _t(raiz, *caminhos):
    for c in caminhos:
        n = _no(raiz, c)
        if n is not None and (n.text or '').strip():
            return n.text.strip()
    return ''


def _d(v):
    try:
        return Decimal(str(v).strip().replace(',', '.')) if str(v or '').strip() else Z
    except InvalidOperation:
        return Z


def _data(v):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', str(v or ''))
    return f'{m[1]}-{m[2]}-{m[3]}' if m else ''


def _dig(v):
    return re.sub(r'\D', '', str(v or ''))


def _nota_base(**kw):
    n = {'lancamento': '', 'natureza_mv': '', 'fornecedor_cod': '', 'fornecedor': '', 'tipo': '', 'liquido': Z, 'emissao': '',
         'competencia': '', 'numero': '', 'original': Z, 'acrescimo': Z, 'desconto': Z, 'total': Z, 'descricao': '', 'observacoes': '',
         'pagina': 0, 'impostos': [], 'parcelas': [], 'rateio': [], 'problemas': [], 'avisos': [], 'devolucao': False,
         'tomador': '', 'modelo': '', 'chave': ''}
    n.update(kw)
    return n


def _imp(lst, nome, tipo, v):
    if v and v > 0:
        lst.append({'nome': nome, 'tipo': tipo, 'valor': v.quantize(Decimal('0.01'))})


def _nfse_nacional(r):
    inf = _no(r, 'infNFSe')
    dps = _no(inf, 'DPS/infDPS')
    if dps is None:
        raise ValueError('NFS-e sem DPS')
    serv = _d(_t(dps, 'valores/vServPrest/vServ'))
    desc = _d(_t(dps, 'valores/vDescCondIncond/vDescIncond'))
    liq = _d(_t(inf, 'valores/vLiq'))
    tot_ret = _d(_t(inf, 'valores/vTotalRet'))
    iss_ret = _t(dps, 'valores/trib/tribMun/tpRetISSQN') == '2'
    iss = _d(_t(inf, 'valores/vISSQN')) if iss_ret else Z
    irrf, inss = _d(_t(dps, 'valores/trib/tribFed/vRetIRRF')), _d(_t(dps, 'valores/trib/tribFed/vRetCP'))
    csll = _d(_t(dps, 'valores/trib/tribFed/vRetCSLL'))
    imps = []
    _imp(imps, 'ISS RETIDO', 'ISS', iss); _imp(imps, 'IRRF RETIDO', 'IRRF', irrf); _imp(imps, 'INSS RETIDO', 'INSS', inss)
    # v3.0.61: a CSRF (PIS/COFINS/CSLL, 4,65%) vem toda em vRetCSLL. vPis/vCofins são o débito próprio do prestador e o
    # vTotalRet nem sempre fecha (há emissor que soma o débito próprio ou deixa o INSS de fora): não entram na conta.
    csrf = csll
    _imp(imps, 'CSRF RETIDA (PIS/COFINS/CSLL)', 'CSRF', csrf)
    n = _nota_base(modelo='NFS-e', tipo='NOTA FISCAL DE SERVICO (NFS-e Nacional)', chave=(inf.get('Id') or '').strip() or _t(inf, 'nNFSe'),
                   numero=_t(inf, 'nNFSe'), emissao=_data(_t(dps, 'dhEmi')), competencia=_data(_t(dps, 'dCompet')),
                   fornecedor_cod=_dig(_t(inf, 'emit/CNPJ', 'emit/CPF') or _t(dps, 'prest/CNPJ', 'prest/CPF')),
                   fornecedor=_t(inf, 'emit/xNome') or _t(dps, 'prest/xNome'), tomador=_dig(_t(dps, 'toma/CNPJ', 'toma/CPF')),
                   original=serv, desconto=desc, total=serv - desc, liquido=liq, impostos=imps,
                   descricao=re.sub(r'\s+', ' ', _t(dps, 'serv/cServ/xDescServ'))[:300])
    _inferir(n, serv - desc, liq, _d(_t(dps, 'valores/vDedRed/vDR')), _t(dps, 'serv/cServ/xDescServ') + ' ' + _t(inf, 'xInfComp', 'infAdic'))
    st = _t(inf, 'cStat')
    if st and st not in ('100', '101', '102', '103', '107'):
        n['problemas'].append(f'Situação da NFS-e no XML: {st}')
    return n


def _nfse_abrasf(r):
    inf = _ou(_no(r, 'Nfse/InfNfse'), lambda: _no(r, 'InfNfse'))
    if inf is None:
        raise ValueError('NFS-e ABRASF sem InfNfse')
    v = _ou(_no(inf, 'Servico/Valores'), lambda: _no(inf, 'DeclaracaoPrestacaoServico/InfDeclaracaoPrestacaoServico/Servico/Valores'))
    g = lambda c: _d(_t(v, c)) if v is not None else Z
    serv, desc = g('ValorServicos'), g('DescontoIncondicionado')
    iss_ret = (_t(v, 'IssRetido') if v is not None else '') == '1'
    imps = []
    _imp(imps, 'ISS RETIDO', 'ISS', (g('ValorIssRetido') or g('ValorIss')) if iss_ret else Z)
    _imp(imps, 'IRRF RETIDO', 'IRRF', g('ValorIr')); _imp(imps, 'INSS RETIDO', 'INSS', g('ValorInss'))
    _imp(imps, 'CSRF RETIDA (PIS/COFINS/CSLL)', 'CSRF', g('ValorPis') + g('ValorCofins') + g('ValorCsll'))
    liq = _d(_t(inf, 'ValoresNfse/ValorLiquidoNfse') or (_t(v, 'ValorLiquidoNfse') if v is not None else ''))
    prest = _ou(_no(inf, 'PrestadorServico'), lambda: _no(inf, 'DeclaracaoPrestacaoServico/InfDeclaracaoPrestacaoServico/Prestador'))
    toma = _ou(_no(inf, 'TomadorServico'), lambda: _no(inf, 'DeclaracaoPrestacaoServico/InfDeclaracaoPrestacaoServico/Tomador'))
    cnpj_p = _dig(_t(prest, 'IdentificacaoPrestador/Cnpj', 'IdentificacaoPrestador/CpfCnpj/Cnpj', 'CpfCnpj/Cnpj', 'Cnpj')) if prest is not None else ''
    numero = _t(inf, 'Numero')
    n = _nota_base(modelo='NFS-e', tipo='NOTA FISCAL DE SERVICO (NFS-e municipal)', numero=numero,
                   chave=f'ABRASF-{cnpj_p}-{numero}-{_t(inf, "CodigoVerificacao")}', emissao=_data(_t(inf, 'DataEmissao')),
                   competencia=_data(_t(inf, 'Competencia')), fornecedor_cod=cnpj_p,
                   fornecedor=_t(prest, 'RazaoSocial') if prest is not None else '',
                   tomador=_dig(_t(toma, 'IdentificacaoTomador/CpfCnpj/Cnpj', 'IdentificacaoTomador/Cnpj', 'CpfCnpj/Cnpj')) if toma is not None else '',
                   original=serv, desconto=desc, total=serv - desc, liquido=liq or (serv - desc - sum((i['valor'] for i in imps), Z)), impostos=imps,
                   descricao=re.sub(r'\s+', ' ', _t(inf, 'Servico/Discriminacao', 'DeclaracaoPrestacaoServico/InfDeclaracaoPrestacaoServico/Servico/Discriminacao'))[:300])
    if liq:
        _inferir(n, serv - desc, liq, g('ValorDeducoes'))
    return n


def _inferir(n, bruto, liq, deducoes=Z, texto=''):
    """O líquido do XML às vezes já desconta retenção que o XML não detalha (INSS 11%, IRRF 1,5%, CSRF 4,65%). Só aceita
    quando a diferença bate centavo a centavo com uma combinação das alíquotas legais; senão a nota fica para revisar."""
    q = lambda v: v.quantize(Decimal('0.01'))
    listadas = sum((i['valor'] for i in n['impostos']), Z)
    falta = q(bruto - liq - listadas)
    if bruto <= 0:
        n['zero'] = True; return
    if falta == 0:
        return
    if falta < 0:
        certo = q(bruto - listadas)
        valores = {_d(v.replace('.', '').replace(',', '.')) for v in re.findall(r'\d{1,3}(?:\.\d{3})*,\d{2}', texto or '')}
        valores |= {_d(v) for v in re.findall(r'\b\d+\.\d{2}\b', texto or '')}
        if certo in valores:      # a descrição (duplicata, "valor líquido") confirma o líquido já descontado
            n['liquido'] = certo
            n['avisos'].append(f'O líquido do XML não desconta as retenções; a descrição da nota traz {MV._br(certo)} (bruto menos retenções), que foi usado.')
            return
        n['problemas'].append(f'O XML informa retenções de {MV._br(listadas)}, mas o líquido ({MV._br(liq)}) não foi reduzido: confira com o fornecedor')
        n['ajustavel'] = 'negativo'
        return
    if _casar(n, bruto, falta, bruto - (deducoes or Z)):
        return
    if _da_descricao(n, falta, texto):
        return
    n['problemas'].append(f'O líquido do XML desconta {MV._br(falta)} que o XML não diz de qual imposto: confira a nota')
    n['ajustavel'] = 'falta'; n['falta'] = falta


_NA_DESC = re.compile(r'\b(INSS|IRRF|IR|CSRF|PIS/COFINS/CSLL)\b[^0-9]{0,40}?R?\$?\s*(\d{1,3}(?:\.\d{3})*,\d{2})', re.I)


def _da_descricao(n, falta, texto):
    """v3.0.61: o prestador às vezes escreve a retenção só na descrição (ex.: INSS sobre 35% de mão de obra,
    "VALOR DO INSS: R$ 1.428,61"). Aceita quando a soma do que está escrito bate com a diferença do líquido."""
    tipo = {'INSS': 'INSS', 'IRRF': 'IRRF', 'IR': 'IRRF', 'CSRF': 'CSRF', 'PIS/COFINS/CSLL': 'CSRF'}
    achados = {}
    for nome, v in _NA_DESC.findall(texto or ''):
        achados.setdefault(tipo[nome.upper()], _d(v.replace('.', '').replace(',', '.')))
    if not achados or abs(sum(achados.values()) - falta) > Decimal('0.01'):
        return False
    nomes = {'INSS': 'INSS RETIDO', 'IRRF': 'IRRF RETIDO', 'CSRF': 'CSRF RETIDA (PIS/COFINS/CSLL)'}
    for t, v in achados.items():
        _imp(n['impostos'], nomes[t], t, v)
    n['avisos'].append('Retenção tirada da descrição da nota (o XML não detalha): ' + ', '.join(f'{t} {MV._br(v)}' for t, v in achados.items()) + '.')
    return True


def _casar(n, bruto, falta, base_inss):
    """Diferença do líquido = combinação exata das alíquotas legais? INSS 11% (Lei 8.212/91, art. 31), INSS 3,5% (empresa
    na desoneração/CPRB, Lei 12.546/2011, art. 7º, §6º), IRRF 1,5%/1% e CSRF 4,65%. Tolerância de 2 centavos."""
    q = lambda v: v.quantize(Decimal('0.01'))
    P = Decimal
    opcoes = [[('INSS', base_inss * P('0.11'))], [('INSS', bruto * P('0.11'))],
              [('INSS', base_inss * P('0.035'))], [('INSS', bruto * P('0.035'))],
              [('IRRF', bruto * P('0.015')), ('CSRF', bruto * P('0.0465'))], [('CSRF', bruto * P('0.0465'))],
              [('IRRF', bruto * P('0.015'))], [('IRRF', bruto * P('0.01'))],
              [('IRRF', bruto * P('0.01')), ('CSRF', bruto * P('0.0465'))], [('INSS', base_inss * P('0.11')), ('IRRF', bruto * P('0.015'))],
              [('INSS', base_inss * P('0.035')), ('IRRF', bruto * P('0.015'))]]
    for op in opcoes:
        vals = [(t, q(v)) for t, v in op]
        if abs(sum(v for _, v in vals) - falta) <= P('0.02'):
            vals[-1] = (vals[-1][0], vals[-1][1] + falta - sum(v for _, v in vals))      # centavo de arredondamento na última
            nomes = {'INSS': 'INSS RETIDO', 'IRRF': 'IRRF RETIDO', 'CSRF': 'CSRF RETIDA (PIS/COFINS/CSLL)'}
            for t, v in vals:
                _imp(n['impostos'], nomes[t], t, v)
            n['avisos'].append('Retenção deduzida do líquido do XML (o XML não detalha): ' + ', '.join(f'{t} {MV._br(v)}' for t, v in vals) + '. Confira.')
            return True
    return False


_TOMA = {'0': 'rem', '1': 'exped', '2': 'receb', '3': 'dest'}


def _cte(r):
    inf = _no(r, 'CTe/infCte')
    inf = inf if inf is not None else _no(r, 'infCte')
    ide = _no(inf, 'ide')
    t3 = _t(ide, 'toma3/toma', 'toma03/toma')
    if t3 in _TOMA:
        tomador = _dig(_t(inf, _TOMA[t3] + '/CNPJ', _TOMA[t3] + '/CPF'))
    else:
        tomador = _dig(_t(ide, 'toma4/CNPJ', 'toma4/CPF'))
    tot, rec = _d(_t(inf, 'vPrest/vTPrest')), _d(_t(inf, 'vPrest/vRec'))
    numero = _t(ide, 'nCT')
    n = _nota_base(modelo='CT-e', tipo='CONHECIMENTO DE TRANSPORTE (CT-e)', numero=numero, chave=(inf.get('Id') or '').replace('CTe', ''),
                   emissao=_data(_t(ide, 'dhEmi')), fornecedor_cod=_dig(_t(inf, 'emit/CNPJ', 'emit/CPF')), fornecedor=_t(inf, 'emit/xNome'),
                   tomador=tomador, original=tot, total=tot, liquido=rec or tot,
                   descricao=f'FRETE {_t(ide, "xMunIni")}/{_t(ide, "UFIni")} A {_t(ide, "xMunFim")}/{_t(ide, "UFFim")}')
    if rec and rec != tot:
        n['problemas'].append(f'Valor a receber ({MV._br(rec)}) diferente do total do frete ({MV._br(tot)})')
    st = _t(r, 'protCTe/infProt/cStat')
    if st and st != '100':
        n['problemas'].append(f'CT-e não autorizado (situação {st})')
    return n


def _nfe(r):
    inf = _no(r, 'NFe/infNFe')
    inf = inf if inf is not None else _no(r, 'infNFe')
    ide = _no(inf, 'ide')
    tot = _d(_t(inf, 'total/ICMSTot/vNF'))
    n = _nota_base(modelo='NF-e', tipo='NOTA FISCAL (NF-e)', numero=_t(ide, 'nNF'), chave=(inf.get('Id') or '').replace('NFe', ''),
                   emissao=_data(_t(ide, 'dhEmi', 'dEmi')), fornecedor_cod=_dig(_t(inf, 'emit/CNPJ', 'emit/CPF')), fornecedor=_t(inf, 'emit/xNome'),
                   tomador=_dig(_t(inf, 'dest/CNPJ', 'dest/CPF')), original=tot, total=tot, liquido=tot,
                   devolucao=_t(ide, 'finNFe') == '4', descricao=(_t(inf, 'det/prod/xProd') or '')[:120])
    st = _t(r, 'protNFe/infProt/cStat')
    if st and st not in ('100', '150'):
        n['problemas'].append(f'NF-e não autorizada (situação {st})')
    return n


_CANCEL = {'e101101': 'Cancelamento', 'e105102': 'Cancelamento por substituição'}


def _evento(r, raiz):
    """v3.0.59: evento de cancelamento (NFS-e Nacional e101101/e105102; NF-e/CT-e tpEvento 110111) → {'evento': ...}."""
    if raiz in ('evento', 'procEventoNFSe') or _no(r, 'infEvento/pedRegEvento') is not None:
        inf = _ou(_no(r, 'infEvento'), lambda: _no(r, 'evento/infEvento'))
        ped = _no(inf, 'pedRegEvento/infPedReg') if inf is not None else None
        if ped is None:
            return {'evento': 'outro'}
        for tag, nome in _CANCEL.items():
            e = _no(ped, tag)
            if e is not None:
                return {'evento': 'cancelamento', 'chave_nota': _dig(_t(ped, 'chNFSe')), 'tipo': nome,
                        'motivo': _t(e, 'xMotivo'), 'substituta': _dig(_t(e, 'chSubstituta')), 'data': _data(_t(ped, 'dhEvento'))}
        return {'evento': 'outro'}
    if raiz in ('procEventoNFe', 'procEventoCTe', 'eventoCTe', 'evento') or _no(r, 'evento/infEvento') is not None or _no(r, 'eventoCTe/infEvento') is not None:
        inf = _ou(_no(r, 'evento/infEvento'), lambda: _ou(_no(r, 'eventoCTe/infEvento'), lambda: _no(r, 'infEvento')))
        if inf is None:
            return {'evento': 'outro'}
        if _t(inf, 'tpEvento') == '110111':
            return {'evento': 'cancelamento', 'chave_nota': _dig(_t(inf, 'chNFe', 'chCTe')), 'tipo': 'Cancelamento',
                    'motivo': _t(inf, 'detEvento/xJust'), 'substituta': '', 'data': _data(_t(inf, 'dhEvento'))}
        return {'evento': 'outro'}
    return None


def ler_xml(raw: bytes, nome: str = ''):
    if len(raw) > MAX_XML:
        raise ValueError('XML acima de 2 MB')
    if re.search(rb'<!(DOCTYPE|ENTITY)', raw[:4096], re.I):
        raise ValueError('XML com DOCTYPE/ENTITY não é aceito')
    r = ET.fromstring(raw)
    raiz = _l(r.tag)
    ev = _evento(r, raiz)
    if ev:
        ev['arquivo'] = nome[-120:]
        return ev
    if raiz in ('NFSe',) or _no(r, 'infNFSe') is not None:
        n = _nfse_nacional(r)
    elif raiz in ('CompNfse', 'Nfse', 'ConsultarNfseResposta') or _no(r, 'Nfse/InfNfse') is not None:
        n = _nfse_abrasf(r)
    elif raiz in ('cteProc', 'CTe'):
        n = _cte(r)
    elif raiz in ('nfeProc', 'NFe'):
        n = _nfe(r)
    else:
        raise ValueError(f'XML não reconhecido ({raiz})')
    if not n['chave']:
        n['chave'] = hashlib.sha256(raw).hexdigest()[:44]
    n['arquivo'] = nome[-120:]
    if not (n['fornecedor_cod'] and n['emissao'] and (n['total'] > 0 or n.get('zero'))):
        n['problemas'].append('Nota sem emitente, data ou valor')
    n['rateio'] = [{'perc': '100', 'valor': n['total'], 'setor': '', 'setor_nome': ''}]
    n['lancamento'] = ''
    return n


def ler_pacote(raw: bytes, nome: str):
    """Zip (ou um XML) → (notas, erros)."""
    itens = []
    if raw[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos = [i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith('.xml')]
            if len(infos) > MAX_ARQ:
                raise ValueError(f'Zip com mais de {MAX_ARQ} XMLs')
            for i in infos:
                if i.file_size > MAX_XML:
                    itens.append((i.filename, None)); continue
                itens.append((i.filename, z.read(i)))
    else:
        itens.append((nome, raw))
    notas, erros, eventos = [], [], []
    for fn, b in itens:
        if b is None:
            erros.append({'arquivo': fn, 'erro': 'XML acima de 2 MB'}); continue
        try:
            x = ler_xml(b, fn)
            if 'evento' in x:
                if x['evento'] == 'cancelamento' and x['chave_nota']:
                    eventos.append(x)
                continue
            notas.append(x)
        except Exception as e:  # XML de evento, resumo ou corrompido: listado, não interrompe o pacote
            erros.append({'arquivo': fn[-80:], 'erro': str(e)[:160]})
    ler_pacote.eventos = eventos
    return notas, erros


# ------------------------------------------------------------------ guardar

def _tabelas(db):
    MV._tabelas(db)
    db.execute('CREATE TABLE IF NOT EXISTS notas_xml_cancel_v359 (company_id TEXT, chave TEXT, tipo TEXT, motivo TEXT, substituta TEXT, '
               'data TEXT, em TEXT, PRIMARY KEY(company_id, chave))')
    db.execute('CREATE TABLE IF NOT EXISTS notas_xml_ajuste_v356 (company_id TEXT, chave TEXT, ajuste TEXT, em TEXT, PRIMARY KEY(company_id, chave))')
    db.execute('CREATE TABLE IF NOT EXISTS notas_xml_v356 (company_id TEXT, chave TEXT, modelo TEXT, emissao TEXT, fornecedor_cod TEXT, '
               'dados TEXT, arquivo TEXT, em TEXT, PRIMARY KEY(company_id, chave))')


def _palavra(nome):
    """1ª palavra do fornecedor sem acento (SÓLIDES = SOLIDES), para casar a nota do XML com a do MV."""
    import unicodedata
    t = ''.join(c for c in unicodedata.normalize('NFD', str(nome or '').upper()) if not unicodedata.combining(c))
    return (re.findall(r'[A-Z0-9]{3,}', t) or [''])[0]


def _mesma(n):
    """Identidade da nota fora da chave: a mesma NFS-e pode vir no padrão municipal (ABRASF) e no Nacional."""
    return (n['modelo'], n['fornecedor_cod'], str(n['numero']).lstrip('0'), str(n['total']))


def _setor_do_mv(db, cid):
    """(numero sem zeros, 1ª palavra do fornecedor) → (setor, nome), dos relatórios do MV importados (só sugestão)."""
    idx = {}
    try:
        for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
            for n in json.loads(blob)['notas']:
                rs = [r for r in n.get('rateio') or [] if r.get('setor')]
                if len({r['setor'] for r in rs}) == 1:
                    k = (str(n.get('numero') or '').lstrip('0'), _palavra(n.get('fornecedor')))
                    idx[k] = (rs[0]['setor'], rs[0].get('setor_nome', ''))
    except Exception:
        pass
    return idx


def _no_mv(db, cid):
    """(numero sem zeros, 1ª palavra do fornecedor) das NOTAS FISCAIS (mercadoria) do MV → já foi para a Domínio?"""
    exp = {k for (k,) in db.execute('SELECT chave FROM notas_mv_exportados_v353 WHERE company_id=?', (cid,))}
    idx = {}
    for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
        for n in json.loads(blob)['notas']:
            if MV.eh_servico(n):
                continue
            k = (str(n.get('numero') or '').lstrip('0'), _palavra(n.get('fornecedor')))
            idx[k] = idx.get(k, False) or n.get('chave') in exp
    return idx


def _cfg_data(imp):
    return (imp or {}).get('_data', 'emissao')


def _notas(db, cid):
    _tabelas(db)
    sug = _setor_do_mv(db, cid)
    mv = _no_mv(db, cid)
    ajustes = dict(db.execute('SELECT chave,ajuste FROM notas_xml_ajuste_v356 WHERE company_id=?', (cid,)))
    canc = {r[0]: r[1:] for r in db.execute('SELECT chave,tipo,motivo,substituta,data FROM notas_xml_cancel_v359 WHERE company_id=?', (cid,))}
    exp = {k for (k,) in db.execute('SELECT chave FROM notas_mv_exportados_v353 WHERE company_id=?', (cid,))}
    vistas = set()
    out = []
    for (blob,) in db.execute("SELECT dados FROM notas_xml_v356 WHERE company_id=? ORDER BY emissao, chave LIKE 'ABRASF%'", (cid,)):
        n = MV._des(json.loads(blob))
        k = (str(n['numero']).lstrip('0'), _palavra(n['fornecedor']))
        if k in sug and not n['rateio'][0]['setor']:
            n['rateio'][0]['setor'], n['rateio'][0]['setor_nome'] = sug[k]
            n['avisos'] = list(n.get('avisos') or []) + [f'Setor {sug[k][0]} sugerido pela mesma nota no relatório do MV.']
        aj = ajustes.get(n['chave'])
        # v3.0.57: notas guardadas antes passam pelas regras novas (INSS 3,5%); valor zero fica fora sozinha
        if n['total'] <= 0:
            n['problemas'] = [p for p in n['problemas'] if p not in ('Nota com valor zero', 'Nota sem emitente, data ou valor')]
            n['zero'] = True
        if n.get('ajustavel') == 'falta' and not aj and _casar(n, n['total'], Decimal(str(n['falta'])), n['total']):
            n['problemas'] = [p for p in n['problemas'] if 'não diz de qual imposto' not in p]; n['ajustavel'] = ''
        if n.get('zero') and aj != 'incluir':
            n['ignorada'] = True; n['motivo_fora'] = 'Nota com valor zero: nada a provisionar'
        if _mesma(n) in vistas:
            n['ignorada'] = True; n['motivo_fora'] = 'Mesma nota em outro XML (padrão municipal e Nacional): entra uma vez só'
            n['ajuste'] = ''; out.append(n); continue
        vistas.add(_mesma(n))
        c = canc.get(_dig(n['chave']))
        if c:
            tipo, mot, subst, dt = c
            n['cancelada'] = True; n['ignorada'] = True; aj = None
            n['motivo_fora'] = (f'{tipo} em {MV._br_d(dt) if dt else "—"}' + (f' ({mot})' if mot else '')
                                + (' · substituída por outra nota' if subst else '')
                                + (' · JÁ FOI PARA A DOMÍNIO: estorne o lançamento' if n['chave'] in exp else ''))
            n['ajuste'] = ''; out.append(n); continue
        if n['modelo'] == 'NF-e' and k in mv and aj != 'incluir':
            if mv[k]:
                n['ignorada'] = True; n['motivo_fora'] = 'Já foi para a Domínio pelo relatório do MV'
            else:
                n['avisos'].append('Esta nota também está no relatório do MV: gere a provisão por um só dos dois.')
        if aj == 'ignorar':
            n['ignorada'] = True
        elif aj in ('CSRF', 'IRRF', 'ISS', 'INSS') and n.get('ajustavel') == 'falta':
            nomes = {'INSS': 'INSS RETIDO', 'IRRF': 'IRRF RETIDO', 'CSRF': 'CSRF RETIDA (PIS/COFINS/CSLL)', 'ISS': 'ISS RETIDO'}
            _imp(n['impostos'], nomes[aj], aj, Decimal(str(n['falta'])))
            n['problemas'] = [p for p in n['problemas'] if 'não diz de qual imposto' not in p]
            n['avisos'].append(f'Diferença do líquido lançada como {aj} retido (escolha sua).')
        elif aj == 'sem_retencao' and n.get('ajustavel') == 'negativo':
            n['impostos'] = []
            n['problemas'] = [p for p in n['problemas'] if 'não foi reduzido' not in p]
            n['avisos'].append('Retenções do XML desconsideradas: o fornecedor recebe o líquido do XML (escolha sua).')
        elif aj == 'manter_retencao' and n.get('ajustavel') == 'negativo':
            n['liquido'] = n['total'] - sum((i['valor'] for i in n['impostos']), Z)
            n['problemas'] = [p for p in n['problemas'] if 'não foi reduzido' not in p]
            n['avisos'].append(f'Retenções do XML mantidas: o fornecedor fica com {MV._br(n["liquido"])} (bruto menos retenções; escolha sua).')
        n['ajuste'] = aj or ''
        out.append(n)
    return out


def _estado(db, cid):
    todas = _notas(db, cid)
    notas = [n for n in todas if not n.get('ignorada')]
    _estado.ignoradas = [n for n in todas if n.get('ignorada')]
    _, _, regras, exc, imp, exp, _ = _fake_estado(db, cid)
    usa = _cfg_data(imp)
    for n in notas:
        n['emissao_xml'] = n['emissao']
        if usa == 'competencia' and n.get('competencia'):
            n['emissao'] = n['competencia']
    ds = sorted(n['emissao'] for n in notas if n['emissao'])
    from hub_setup import company_record
    lido = {'empresa': company_record(db, cid)[1], 'inicio': ds[0] if ds else '', 'fim': ds[-1] if ds else '', 'notas': notas}
    return lido, notas, regras, exc, imp, exp


def _fake_estado(db, cid):
    """Regras, exceções, impostos e exportados (mesmas tabelas das notas do MV; aqui o fornecedor é o CNPJ)."""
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
    return None, None, regras, exc, imp, exp, None


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


@router.post('/company/{company_id}/notas-xml/ler')
async def rota_ler(company_id: str, req: Request, file: UploadFile):
    cid, _db = _ctx(req, company_id, True)
    raw = await file.read(200 * 1024 * 1024 + 1)
    if len(raw) > 200 * 1024 * 1024:
        raise HTTPException(413, 'Arquivo acima de 200 MB')
    from starlette.concurrency import run_in_threadpool
    try:
        notas, erros = await run_in_threadpool(ler_pacote, raw, file.filename or 'xmls.zip')
        eventos = list(ler_pacote.eventos)
    except (ValueError, zipfile.BadZipFile) as e:
        raise HTTPException(422, str(e))
    from hub_setup import company_record
    with _db() as db:
        _tabelas(db)
        cnpj = _dig(company_record(db, cid)[0])
        novas = repetidas = fora = 0
        ignoradas = []
        for n in notas:
            if not n['tomador'] or n['tomador'][:8] != cnpj[:8]:
                fora += 1
                ignoradas.append({'arquivo': n.get('arquivo', ''), 'erro': f'{n["modelo"]} {n["numero"]} de {n["fornecedor"][:40]}: a empresa não é a tomadora'
                                  + (f' (tomador {n["tomador"]})' if n['tomador'] else ' (sem tomador no XML)')})
                continue
            if n['tomador'] != cnpj:
                n['avisos'].append(f'Tomador é a filial {n["tomador"]}.')
            existe = db.execute('SELECT 1 FROM notas_xml_v356 WHERE company_id=? AND chave=?', (cid, n['chave'])).fetchone()
            if not existe:   # v3.0.59: mesma nota em outro padrão (municipal × Nacional) não entra duas vezes
                ja = {_mesma(MV._des(json.loads(b))) for (b,) in db.execute(
                    'SELECT dados FROM notas_xml_v356 WHERE company_id=? AND fornecedor_cod=?', (cid, n['fornecedor_cod']))}
                existe = _mesma(n) in ja
            if existe:
                repetidas += 1; continue
            db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (cid, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
                       json.dumps(MV._ser(n), ensure_ascii=False), (file.filename or '')[:200], datetime.now(timezone.utc).isoformat(timespec='seconds')))
            novas += 1
        for e in eventos:
            db.execute('INSERT OR REPLACE INTO notas_xml_cancel_v359 VALUES (?,?,?,?,?,?,?)', (cid, e['chave_nota'], e['tipo'], e['motivo'][:200],
                       e['substituta'], e['data'], datetime.now(timezone.utc).isoformat(timespec='seconds')))
    return {'lidas': len(notas), 'novas': novas, 'repetidas': repetidas, 'nao_tomadora': fora, 'erros': erros + ignoradas,
            'cancelamentos': len(eventos)}


@router.get('/company/{company_id}/notas-xml')
def rota_resumo(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        lido, notas, regras, exc, imp, exp = _estado(db, cid)
        if not notas:
            return {'notas': 0, 'ignoradas': len(_estado.ignoradas)}
        r = MV.resumo(lido, notas, regras, exc, imp, exp, MV._plano(db, cid))
    r['ignoradas'] = len(_estado.ignoradas)
    r['canceladas'] = sum(1 for n in _estado.ignoradas if n.get('cancelada'))
    r['modelos'] = {m: sum(1 for n in notas if n['modelo'] == m) for m in sorted({n['modelo'] for n in notas})}
    r['data'] = _cfg_data(imp)
    r['sem_setor'] = sum(1 for n in notas if not MV._regra_da_nota(n, regras, exc).get('setor') and not n['rateio'][0]['setor'])
    return r


@router.get('/company/{company_id}/notas-xml/fornecedor/{cod}')
def rota_fornecedor(company_id: str, cod: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        lido, notas, regras, exc, imp, exp = _estado(db, cid)
        plano = MV._plano(db, cid)
        setores = MV._setores([MV._des(n) for (b,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,))
                               for n in json.loads(b)['notas']]) if db.execute('SELECT 1 FROM notas_mv_arquivos_v353 WHERE company_id=? LIMIT 1', (cid,)).fetchone() else []
    ns = [n for n in notas + _estado.ignoradas if n['fornecedor_cod'] == cod]
    if not ns:
        raise HTTPException(404, 'Fornecedor sem notas')
    extra = MV._setores(ns)
    with _db() as db:
        setores = MV.mais_setores(db, cid, setores)
    todos = {s['code']: s for s in setores + extra}
    return {'cod': cod, 'nome': ns[0]['fornecedor'], 'regra': regras.get(cod) or {}, 'natureza_mv': [f'CNPJ {cod}'],
            'sugestao_credito': None, 'setores': sorted(todos.values(), key=lambda s: int(s['code']) if s['code'].isdigit() else 0),
            'notas': [dict(MV._nota_json(n, exp, regras, exc, imp), lancamento=n['modelo'], descricao=n['descricao'], ajustavel=n.get('ajustavel', ''),
                           ajuste=n.get('ajuste', ''), ignorada=bool(n.get('ignorada')), cancelada=bool(n.get('cancelada')), competencia=n.get('competencia', ''),
                           motivo=(n.get('motivo_fora') or 'Fora da provisão (escolha sua)') if n.get('ignorada') else MV._nota_json(n, exp, regras, exc, imp)['motivo'])
                      for n in sorted(ns, key=lambda n: n['emissao'])]}


@router.post('/company/{company_id}/notas-xml/data')
async def rota_data(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    v = 'competencia' if o.get('data') == 'competencia' else 'emissao'
    with _db() as db:
        _tabelas(db)
        cfg = db.execute('SELECT impostos FROM notas_mv_cfg_v353 WHERE company_id=?', (cid,)).fetchone()
        imp = json.loads(cfg[0]) if cfg else {}
        imp['_data'] = v
        db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (cid, json.dumps(imp)))
    return {'saved': True, 'data': v}


@router.post('/company/{company_id}/notas-xml/ajuste')
async def rota_ajuste(company_id: str, req: Request):
    """Ajuste de uma nota: 'ignorar' (fora da provisão), 'CSRF'/'IRRF'/'ISS'/'INSS' (de qual imposto é a diferença do
    líquido que o XML não detalha), 'sem_retencao' (retenções informadas mas líquido não reduzido) ou '' (desfaz)."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    ch, aj = str(o.get('chave') or ''), str(o.get('ajuste') or '')
    if aj not in ('', 'ignorar', 'CSRF', 'IRRF', 'ISS', 'INSS', 'sem_retencao', 'manter_retencao', 'incluir'):
        raise HTTPException(422, 'Ajuste inválido')
    with _db() as db:
        _tabelas(db)
        if aj:
            db.execute('INSERT OR REPLACE INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (cid, ch, aj, datetime.now(timezone.utc).isoformat(timespec='seconds')))
        else:
            db.execute('DELETE FROM notas_xml_ajuste_v356 WHERE company_id=? AND chave=?', (cid, ch))
    return {'saved': True}


@router.post('/company/{company_id}/notas-xml/excluir')
async def rota_excluir(company_id: str, req: Request):
    """v3.0.60: exclui as notas importadas de um mês (pela data de emissão) ou todas, para importar de novo.
    Fica guardado: classificação dos fornecedores, setores, contas das retenções, escolhas por nota e o controle do que
    já foi para a Domínio (a nota reimportada que já foi não sai de novo no TXT sem "gerar de novo")."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    mes = str(o.get('mes') or '')
    if mes != 'tudo' and not re.fullmatch(r'\d{4}-\d{2}', mes):
        raise HTTPException(422, 'Escolha o mês (AAAA-MM) ou tudo')
    with _db() as db:
        _tabelas(db)
        onde, arg = ('', (cid,)) if mes == 'tudo' else (' AND substr(emissao,1,7)=?', (cid, mes))
        chaves = [_dig(c) for (c,) in db.execute('SELECT chave FROM notas_xml_v356 WHERE company_id=?' + onde, arg)]
        n = db.execute('DELETE FROM notas_xml_v356 WHERE company_id=?' + onde, arg).rowcount
        db.executemany('DELETE FROM notas_xml_cancel_v359 WHERE company_id=? AND chave=?', [(cid, c) for c in chaves])
        if mes == 'tudo':
            db.execute('DELETE FROM notas_xml_cancel_v359 WHERE company_id=?', (cid,))
    return {'excluidas': n}


@router.delete('/company/{company_id}/notas-xml/{chave}')
def rota_apagar(company_id: str, chave: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    with _db() as db:
        _tabelas(db)
        n = db.execute('DELETE FROM notas_xml_v356 WHERE company_id=? AND chave=?', (cid, chave)).rowcount
    return {'deleted': bool(n)}


@router.get('/company/{company_id}/notas-xml/dominio.txt')
def rota_txt(company_id: str, req: Request, inicio: str = '', fim: str = '', repetir: int = 0):
    cid, _db = _ctx(req, company_id)
    if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', inicio) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim)) or fim < inicio:
        raise HTTPException(422, 'Informe o período (data inicial e final)')
    with _db() as db:
        lido, notas, regras, exc, imp, exp = _estado(db, cid)
        plano = MV._plano(db, cid)
    analitica = lambda c: not plano or (c in plano and plano[c].get('analytical'))
    sel, pend, ja = [], [], 0
    for n in sorted((n for n in notas if inicio <= n['emissao'] <= fim), key=lambda n: (n['emissao'], n['numero'])):
        if n['chave'] in exp and not repetir:
            ja += 1; continue
        ls, motivo = MV.lancamentos(n, MV._regra_da_nota(n, regras, exc), imp)
        if ls and not all(analitica(l['conta']) for l in ls):
            ls, motivo = None, 'conta fora do plano'
        (sel.append((n, ls)) if ls else pend.append((n, motivo)))
    if pend:
        n, mot = pend[0]
        raise HTTPException(409, f'{len(pend)} nota{"s" if len(pend) > 1 else ""} do período ainda sem lançamento completo. '
                                 f'Ex.: {n["modelo"]} {n["numero"]} {n["fornecedor"]}: {mot}.')
    if not sel:
        raise HTTPException(409, f'Nenhuma nota de {MV._br_d(inicio)} a {MV._br_d(fim)}' + (f' que ainda não tenha ido para a Domínio ({ja} já foram; '
                                 'marque "gerar de novo" se excluiu a importação).' if ja else '.'))
    body = MV.arquivo_dominio(sel)
    with _db() as db:
        db.executemany('INSERT OR REPLACE INTO notas_mv_exportados_v353 VALUES (?,?,?)',
                       [(cid, n['chave'], datetime.now(timezone.utc).isoformat(timespec='seconds')) for n, _ in sel])
    m1, m2 = inicio[:7], fim[:7]
    arq = f'PROVISAO_XML_{m1[5:]}-{m1[:4]}' + ('' if m1 == m2 else f'_a_{m2[5:]}-{m2[:4]}')
    return Response(body, media_type='text/plain; charset=windows-1252',
                    headers={'Content-Disposition': f'attachment; filename="{arq}.txt"', 'X-DMF-Notas': str(len(sel)),
                             'X-DMF-Ja-Exportados': str(ja), 'X-DMF-Linhas': str(MV.arquivo_dominio.linhas)})
