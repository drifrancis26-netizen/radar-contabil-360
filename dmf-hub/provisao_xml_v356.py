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
import notas_natureza_v363 as NAT
import rtc_v3154 as RTC

router = APIRouter(prefix='/api/v22')
Z = Decimal('0')
MAX_XML = 2 * 1024 * 1024
MAX_ARQ = 5000
VERSAO_LEITURA = 373      # v3.0.63: nota guardada por versão anterior é atualizada ao importar o XML de novo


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
    # v3.0.93: ISS NÃO retido (tpRetISSQN 1: o prestador recolhe). Há emissor que mesmo assim tira esse ISS do vLiq
    iss_proprio = Z if iss_ret else _d(_t(inf, 'valores/vISSQN'))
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
                   descricao=re.sub(r'\s+', ' ', _t(dps, 'serv/cServ/xDescServ'))[:1000])     # v3.0.63: 300 cortava 1 em 4
    n['iss_proprio'] = iss_proprio
    n['desc_cond'] = _d(_t(dps, 'valores/vDescCondIncond/vDescCond'))      # v3.0.173
    _inferir(n, serv - desc, liq, _d(_t(dps, 'valores/vDedRed/vDR')), _t(dps, 'serv/cServ/xDescServ') + ' ' + _t(inf, 'xInfComp', 'infAdic'))
    n['servico'] = NAT.servico(_t(dps, 'serv/cServ/cTribNac'), _t(dps, 'serv/cServ/cTribMun'), _t(inf, 'xTribNac'))     # v3.0.63
    n['regime'] = NAT.REGIME_SN.get(_t(dps, 'prest/regTrib/opSimpNac'), '')
    _aviso_inss(n)
    st = _t(inf, 'cStat')
    if st and st not in ('100', '101', '102', '103', '107'):
        n['problemas'].append(f'Situação da NFS-e no XML: {st}')
    return n


def _nfse_abrasf(r):
    # v3.0.72: ConsultarNfseResposta/ListaNfse/CompNfse/Nfse/InfNfse (Salvador e outras) além de CompNfse/Nfse e Nfse
    inf = _ou(_no(r, 'Nfse/InfNfse'), lambda: _ou(_no(r, 'InfNfse'), lambda: _ou(_no(r, 'ListaNfse/CompNfse/Nfse/InfNfse'),
                                                                               lambda: _no(r, 'CompNfse/Nfse/InfNfse'))))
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
                   descricao=re.sub(r'\s+', ' ', _t(inf, 'Servico/Discriminacao', 'DeclaracaoPrestacaoServico/InfDeclaracaoPrestacaoServico/Servico/Discriminacao'))[:1000])
    if liq:
        _inferir(n, serv - desc, liq, g('ValorDeducoes'))
    sv = _ou(_no(inf, 'Servico'), lambda: _no(inf, 'DeclaracaoPrestacaoServico/InfDeclaracaoPrestacaoServico/Servico'))   # v3.0.63
    n['servico'] = NAT.servico(_t(sv, 'ItemListaServico'), _t(sv, 'CodigoTributacaoMunicipio')) if sv is not None else {}
    _aviso_inss(n)
    return n


def _sem_tomador(n):
    """v3.0.63: NFS-e sem tomador no XML (comum em nota de MEI) não some da importação: entra a revisar até o usuário
    confirmar que a nota é da empresa (ou deixá-la fora)."""
    if not n['tomador'] and not any(p.startswith('O XML não identifica o tomador') for p in n['problemas']):
        n['problemas'].append('O XML não identifica o tomador: confirme que a nota é desta empresa')
        n['ajustavel'] = 'tomador'


def _separar_descricao(n):
    """v3.0.63: descrição sem os dados de pagamento (vão para n['pagamento'], fora do histórico do lançamento) e sem as
    quebras de linha escritas como texto; n['desc_generica'] quando ela não diz o serviço. Idempotente: vale também
    para notas guardadas por versões anteriores."""
    if n.get('modelo') != 'NFS-e' or 'pagamento' in n:
        return
    d = NAT.limpar_descricao(n.get('descricao'))
    n['descricao'], n['pagamento'], n['desc_generica'] = d['servico'][:1000], d['pagamento'][:400], d['generica']


def _aviso_inss(n):
    """v3.0.63: serviço de cessão de mão de obra/empreitada sem INSS retido no XML → aviso (não bloqueia)."""
    sv = n.get('servico') or {}
    if n.get('regime') == 'MEI':     # MEI não sofre a retenção de 11%; em obra/manutenção a contratante recolhe a CPP
        if sv.get('item') in NAT.ITENS_CPP_MEI and n['total'] > 0:
            n['avisos'].append(f'Prestador MEI em serviço {sv["item"]}: não há retenção de INSS, mas em alvenaria, hidráulica, elétrica, '
                               'pintura, carpintaria ou manutenção a empresa recolhe 20% de contribuição patronal sobre o valor '
                               '(LC 123/2006, art. 18-B): confira na folha/DCTFWeb.')
        return
    if sv.get('inss') and n['total'] > 0 and not any(i['tipo'] == 'INSS' for i in n['impostos']):
        n['avisos'].append(f'Serviço {sv["item"]} ({sv["inss"]}) costuma ter retenção de INSS (11%, ou 3,5% na CPRB) quando há cessão de '
                           'mão de obra ou empreitada, e o XML não traz INSS retido: confira com o contrato.')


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
    iss_p = n.get('iss_proprio') or Z
    if iss_p and falta == q(Decimal(str(iss_p))):
        # v3.0.93: o vLiq tirou o ISS do próprio prestador (não retido pelo tomador): o fornecedor recebe o valor cheio
        n['liquido'] = q(bruto - listadas)
        n['avisos'].append(f'O líquido do XML desconta {MV._br(falta)} de ISS que o XML diz NÃO ser retido pelo tomador (o prestador recolhe): '
                           f'o fornecedor fica com {MV._br(n["liquido"])}.')
        return
    if _casar(n, bruto, falta, bruto - (deducoes or Z)):
        return
    if _da_descricao(n, falta, texto):
        return
    dica = ' (o XML traz esse valor como desconto condicionado: escolha se é desconto ou retenção contratual)' if falta == q(n.get('desc_cond') or Z) else ''
    n['problemas'].append(f'O líquido do XML desconta {MV._br(falta)} que o XML não diz de qual imposto{dica}: confira a nota')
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
    _natureza_nfe(n, inf, ide)
    return n


MAX_ITENS = 400


def _itens_nfe(inf):
    """Itens da NF-e: CFOP, NCM, produto, quantidade, valor unitário e valor do item (produto − desconto + frete + seguro +
    outras + IPI + ST + FCP-ST + IPI devolvido), que é o que compõe o vNF."""
    itens = []
    for det in (c for c in inf if _l(c.tag) == 'det'):
        p = _no(det, 'prod')
        if p is None:
            continue
        imp = _no(det, 'imposto')
        grupo = _no(imp, 'ICMS') if imp is not None else None
        icms = next(iter(list(grupo)), None) if grupo is not None else None
        g = lambda no, c: _d(_t(no, c)) if no is not None else Z
        v = (g(p, 'vProd') - g(p, 'vDesc') + g(p, 'vFrete') + g(p, 'vSeg') + g(p, 'vOutro') + g(imp, 'IPI/IPITrib/vIPI')
             + g(icms, 'vICMSST') + g(icms, 'vFCPST') + g(det, 'impostoDevol/IPI/vIPIDevol'))
        itens.append({'n': det.get('nItem') or str(len(itens) + 1), 'cfop': _t(p, 'CFOP'), 'ncm': _t(p, 'NCM'),
                      'produto': re.sub(r'\s+', ' ', _t(p, 'xProd'))[:120], 'quantidade': _d(_t(p, 'qCom')), 'unidade': _t(p, 'uCom')[:6],
                      'unitario': _d(_t(p, 'vUnCom')).quantize(Decimal('0.01')), 'valor': v.quantize(Decimal('0.01'))})
        if len(itens) >= MAX_ITENS:
            break
    return itens


def _natureza_nfe(n, inf, ide):
    """v3.0.63: CFOP do fornecedor diz SE há o que pagar; NCM e valor unitário sinalizam possível imobilizado."""
    itens = _itens_nfe(inf)
    n['itens'] = itens
    n['natureza_op'] = _t(ide, 'natOp')[:60]
    op = NAT.operacao(itens)
    n['operacao'] = op
    if op['tipo'] == 'mista':
        sem = sorted({NAT.nome_cfop(i['cfop']) for i in itens if NAT.tipo_cfop(i['cfop']) in ('remessa', 'transferencia')})
        n['problemas'].append(f'Parte dos itens não é compra ({", ".join(sem)}): confira quanto há a pagar antes de provisionar a nota inteira')
        n['ajustavel'] = 'mista'
    elif op['tipo'] == 'outras':
        n['problemas'].append(f'CFOP {op["texto"]}: o XML não diz se há o que pagar; escolha se a nota entra na provisão')
        n['ajustavel'] = 'outras'
    elif op['tipo'] == 'devolucao' and not n['devolucao']:
        n['avisos'].append(f'CFOP de devolução ({op["texto"]}) numa nota que não está marcada como devolução: confira.')
    elif op['tipo'] == 'desconhecido' and op['cfops']:
        n['avisos'].append(f'CFOP {op["texto"]} sem regra no Saldovera: confira se há o que pagar.')
    imob = [i for i in itens if NAT.possivel_imobilizado(i)]
    if imob:
        i = max(imob, key=lambda x: x['unitario'])
        n['avisos'].append(f'Possível imobilizado: {i["produto"][:50]} (NCM {NAT.fmt_ncm(i["ncm"])}, R$ {MV._br(i["unitario"])} a unidade)'
                           + (f' e mais {len(imob) - 1} {"item" if len(imob) == 2 else "itens"}' if len(imob) > 1 else '')
                           + '. Bem acima de R$ 1.200 com vida útil maior que um ano vai para o ativo (RIR/2018, art. 313).')
    fat = _d(_t(inf, 'cobr/fat/vLiq'))
    if fat and n['total'] > 0 and abs(fat - n['total']) > Decimal('0.01'):
        n['avisos'].append(f'A fatura da nota cobra R$ {MV._br(fat)} (o total da nota é R$ {MV._br(n["total"])}): confira desconto ou adiantamento.')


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
    try:                              # v3.0.154: grupo IBS/CBS (Reforma Tributária) para a conferência com a tabela oficial
        _g = RTC.extrair(r, n['modelo'])
        if _g:
            n['rtc'] = RTC.para_json(_g)
    except Exception:
        pass
    n['rateio'] = [{'perc': '100', 'valor': n['total'], 'setor': '', 'setor_nome': ''}]
    _separar_descricao(n)
    n['lancamento'] = ''
    n['v'] = VERSAO_LEITURA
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
    # v3.0.72: um XML de consulta da prefeitura pode trazer várias notas (ListaNfse com vários CompNfse): uma por vez
    separados = []
    for fn, b in itens:
        if b is not None and b.count(b'CompNfse>') > 2 and b'ListaNfse' in b[:4000]:
            try:
                r = ET.fromstring(b)
                lista = [c for c in r.iter() if _l(c.tag) == 'CompNfse']
                if len(lista) > 1:
                    separados += [(f'{fn}#{k + 1}', ET.tostring(c)) for k, c in enumerate(lista)]
                    continue
            except ET.ParseError:
                pass
        separados.append((fn, b))
    itens = separados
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
    db.execute('CREATE TABLE IF NOT EXISTS notas_xml_ncm_v363 (company_id TEXT, prefixo TEXT, debito TEXT, destino TEXT, em TEXT, '
               'PRIMARY KEY(company_id, prefixo))')     # v3.0.63: conta de débito por NCM (vale para qualquer fornecedor)
    db.execute('CREATE TABLE IF NOT EXISTS notas_xml_item_v3723 (company_id TEXT, chave TEXT, item TEXT, debito TEXT, em TEXT, '
               'PRIMARY KEY(company_id, chave, item))')     # v3.0.72.3: conta de um item só nesta nota
    db.execute('CREATE TABLE IF NOT EXISTS notas_xml_produto_v3725 (company_id TEXT, fornecedor TEXT, produto TEXT, debito TEXT, em TEXT, '
               'PRIMARY KEY(company_id, fornecedor, produto))')     # v3.0.72.5: conta lembrada por produto do fornecedor


DESTINOS = {'estoque': 'Estoque', 'consumo': 'Material de consumo', 'imobilizado': 'Imobilizado', 'despesa': 'Despesa'}


def regras_ncm(db, cid):
    _tabelas(db)
    return {p: {'debito': d, 'destino': t or ''} for p, d, t in db.execute(
        'SELECT prefixo,debito,destino FROM notas_xml_ncm_v363 WHERE company_id=?', (cid,))}


def _aplicar_ncm(n, regras, por_item=None, por_prod=None):
    """v3.0.63: rateia o total da NF-e pelos itens e leva cada item à conta do seu NCM (prefixo mais longo). O que não
    tem regra de NCM fica com a conta do fornecedor (n['debito_resto']). Se os itens não fecham com a nota (> 1%),
    a classificação por NCM não é usada (nada é presumido).
    v3.0.72.3 — ordem de decisão de cada item: (1) conta escolhida para o item SÓ NESTA NOTA; (2) imobilizado (bem durável
    acima de R$ 1.200); (3) software/licença pela descrição: a licença OEM/COA que vem na mesma nota de um equipamento
    imobilizado segue a conta do equipamento (CPC 04, item 4), as demais vão para a conta do grupo Software; (4) NCM."""
    itens = n.get('itens') or []
    por_item = por_item or {}
    por_prod = por_prod or {}
    if not itens or not (regras or por_item or por_prod) or n['total'] <= 0:
        return
    vals = [i['valor'] for i in itens]
    soma = sum(vals, Z)
    if abs(soma - n['total']) > max(n['total'] * Decimal('0.01'), Decimal('0.05')):
        n['avisos'].append(f'Os itens do XML somam R$ {MV._br(soma)} e a nota R$ {MV._br(n["total"])}: a classificação por NCM não foi '
                           'usada nesta nota; vale a conta do fornecedor.')
        return
    regras = regras or {}
    partes = NAT.ratear(n['total'], vals)
    def conta_imob(i):            # v3.0.72.4: conta do TIPO de imobilizado; sem ela, a conta geral do Imobilizado
        sg = NAT.subgrupo_imob(i)
        if sg and sg in regras:
            return sg, regras[sg]
        if NAT.IMOBILIZADO in regras and NAT.possivel_imobilizado(i):
            return NAT.IMOBILIZADO, regras[NAT.IMOBILIZADO]
        return None, None
    _eq = sorted((i for i in itens if conta_imob(i)[1]), key=lambda i: (NAT.subgrupo_imob(i) != 'IMOB:INFO', -i['valor']))
    imob = conta_imob(_eq[0])[1] if _eq else None      # a licença OEM segue o computador da nota (ou o maior equipamento)
    equip = bool(imob)
    grupos, resto = {}, Z
    for i, parte in zip(itens, partes):
        i['parte'] = parte
        pref, rg = NAT.regra_ncm(regras, i['ncm'])
        if NAT.eh_software(i):
            pref, rg = (NAT.SOFTWARE, regras[NAT.SOFTWARE]) if NAT.SOFTWARE in regras else (None, None)
            if NAT.eh_oem(i) and NAT.OEM in regras:          # conta própria escolhida para licença OEM
                pref, rg = NAT.OEM, regras[NAT.OEM]
            elif equip and NAT.eh_oem(i):                     # padrão: integra o custo do equipamento da nota
                pref, rg = 'OEM_EQUIP', imob
        _p, _r = conta_imob(i)                        # v3.0.72: bem durável acima de R$ 1.200 a unidade
        if _r:
            pref, rg = _p, _r
        lembrada = por_prod.get((n.get('fornecedor_cod'), NAT.chave_produto(i.get('produto'))))
        if lembrada:                                  # v3.0.72.5: conta que o operador já escolheu para este produto do fornecedor
            pref, rg = 'PROD', {'debito': lembrada}
        manual = por_item.get(str(i.get('n')))
        if manual:
            pref, rg = 'ITEM', {'debito': manual}
        if rg:
            i['conta'], i['regra_ncm'] = rg['debito'], pref
            grupos[rg['debito']] = grupos.get(rg['debito'], Z) + parte
        else:
            i.pop('conta', None); i.pop('regra_ncm', None)
            resto += parte
    if grupos:
        n['debitos_ncm'] = [{'conta': c, 'valor': v} for c, v in grupos.items()]
        n['debito_resto'] = resto


def contas_por_item(db, cid):
    """v3.0.72.3: {chave da nota: {nº do item: conta}} — conta escolhida para um item só nesta nota."""
    _tabelas(db)
    out = {}
    for ch, it, deb in db.execute('SELECT chave,item,debito FROM notas_xml_item_v3723 WHERE company_id=?', (cid,)):
        out.setdefault(ch, {})[str(it)] = deb
    return out


def _palavra(nome):
    """1ª palavra do fornecedor sem acento (SÓLIDES = SOLIDES), para casar a nota do XML com a do MV.
    v3.0.220 (M-7): a palavra vale com qualquer tamanho — antes, 1ª palavra com < 3 letras virava '' e colidia
    com todos os outros fornecedores nessa situação (ex.: "4 BIO" virava '')."""
    import unicodedata
    t = ''.join(c for c in unicodedata.normalize('NFD', str(nome or '').upper()) if not unicodedata.combining(c))
    return (re.findall(r'[A-Z0-9]+', t) or [''])[0]


# v3.0.220 (M-5/M-7): erros de leitura do MV e colisões de pareamento do último _notas()/indice_mv().
# _notas() zera a lista no início; a tela de provisões mostra o aviso quando ela não está vazia.
_MV_ERROS = []
_COLISOES_MV = []


def _mesma(n):
    """Identidade da nota fora da chave: a mesma NFS-e pode vir no padrão municipal (ABRASF) e no Nacional."""
    # v3.0.156: o valor entra pelo número, não pelo texto. O XML Nacional traz "18400" e o municipal "18400.00": como texto
    # eram notas diferentes e a mesma NFS-e ia duas vezes para a Domínio (Rede Longevus, DMF 8534/8588/8607 e Alutec 483).
    try:
        total = Decimal(str(n['total'])).quantize(Decimal('0.01'))
    except Exception:
        total = str(n['total'])
    return (n['modelo'], _dig(n['fornecedor_cod']), _dig(n['numero']).lstrip('0'), total)


def _setor_do_mv(db, cid):
    """(numero sem zeros, 1ª palavra do fornecedor) → (setor, nome), dos relatórios do MV importados (só sugestão).
    v3.0.220 (M-5): relatório ilegível é registrado em _MV_ERROS e ignorado, em vez de abortar a provisão."""
    idx = {}
    for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
        try:
            notas_mv = json.loads(blob)['notas']
        except Exception as e:
            _MV_ERROS.append(f'Relatório do MV ilegível (_setor_do_mv): {e}')
            continue
        for n in notas_mv:
            rs = [r for r in n.get('rateio') or [] if r.get('setor')]
            if len({r['setor'] for r in rs}) == 1:
                k = (str(n.get('numero') or '').lstrip('0'), _palavra(n.get('fornecedor')))
                idx[k] = (rs[0]['setor'], rs[0].get('setor_nome', ''))
    return idx


def _no_mv(db, cid):
    """(numero sem zeros, 1ª palavra do fornecedor) das NOTAS FISCAIS (mercadoria) do MV → já foi para o sistema contábil?
    v3.0.220 (M-5): relatório ilegível é registrado em _MV_ERROS e ignorado."""
    exp = {k for (k,) in db.execute('SELECT chave FROM notas_mv_exportados_v353 WHERE company_id=?', (cid,))}
    idx = {}
    for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
        try:
            notas_mv = json.loads(blob)['notas']
        except Exception as e:
            _MV_ERROS.append(f'Relatório do MV ilegível (_no_mv): {e}')
            continue
        for n in notas_mv:
            if MV.eh_servico(n):
                continue
            k = (str(n.get('numero') or '').lstrip('0'), _palavra(n.get('fornecedor')))
            idx[k] = idx.get(k, False) or n.get('chave') in exp
    return idx


def _no_mv_todas(db, cid):
    """v3.0.72: (numero sem zeros, 1ª palavra do fornecedor) de TODAS as notas do MV (mercadoria e serviço).
    v3.0.220 (M-5): relatório ilegível é registrado em _MV_ERROS e ignorado."""
    idx = set()
    for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
        try:
            notas_mv = json.loads(blob)['notas']
        except Exception as e:
            _MV_ERROS.append(f'Relatório do MV ilegível (_no_mv_todas): {e}')
            continue
        for n in notas_mv:
            idx.add((str(n.get('numero') or '').lstrip('0'), _palavra(n.get('fornecedor'))))
    return idx


def _num(v):
    """Número da nota sem zeros à esquerda e só com dígitos ("000123" e "123/1" → "123", "1231")."""
    return _dig(v).lstrip('0')


def _cent(v):
    try:
        return str(Decimal(str(v)).quantize(Decimal('0.01')))
    except Exception:
        return ''


def indice_mv(db, cid):
    """v3.0.218: notas dos relatórios do MV, para encontrar a mesma nota no XML. Três chaves por nota:
    (número, 1ª palavra do fornecedor) — o nome no MV e a razão social do XML costumam começar igual —,
    (número, valor total) — para quando o nome não bate (ex.: "4 BIO" no MV × "4BIO" no XML) — e
    (número, CNPJ do fornecedor) — v3.0.220 (M-7), quando o CNPJ está nos dois lados.
    Devolve {chave: dados da nota no MV} (lançamento, fornecedor, total, setor único, exportada).
    Colisões (mesma chave, notas diferentes) são registradas em indice_mv.colisoes em vez de sobrescritas
    em silêncio; falha de leitura do MV é registrada em _MV_ERROS (falha restritiva, v3.0.220 M-5)."""
    global _COLISOES_MV
    _COLISOES_MV = []
    indice_mv.colisoes = _COLISOES_MV
    exp = {k for (k,) in db.execute('SELECT chave FROM notas_mv_exportados_v353 WHERE company_id=?', (cid,))}
    idx = {}
    try:
        linhas = db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=? ORDER BY em', (cid,)).fetchall()
    except Exception as e:
        _MV_ERROS.append(f'Não foi possível ler os relatórios do MV (indice_mv): {e}')
        return idx
    for (blob,) in linhas:
        try:
            notas_mv = json.loads(blob)['notas']
        except Exception as e:
            _MV_ERROS.append(f'Relatório do MV ilegível (indice_mv): {e}')
            continue
        for n in notas_mv:
            num = _num(n.get('numero'))
            if not num:
                continue
            rs = [r for r in n.get('rateio') or [] if r.get('setor')]
            info = {'lancamento': str(n.get('lancamento') or ''), 'fornecedor': n.get('fornecedor') or '', 'fornecedor_cod': n.get('fornecedor_cod') or '',
                    'total': _cent(n.get('total')), 'emissao': n.get('emissao') or '', 'tipo': n.get('tipo') or '',
                    'setor': rs[0]['setor'] if len({r['setor'] for r in rs}) == 1 else '',
                    'setor_nome': rs[0].get('setor_nome', '') if len({r['setor'] for r in rs}) == 1 else '',
                    'exportada': n.get('chave') in exp, 'chave_mv': n.get('chave') or ''}
            chaves = [('N', num, _palavra(n.get('fornecedor'))), ('V', num, info['total'])]
            cnpj = _dig(n.get('fornecedor_cod'))
            if cnpj:
                chaves.append(('C', num, cnpj))
            for chave in chaves:
                anterior = idx.get(chave)
                if anterior is not None and anterior.get('chave_mv') != info['chave_mv']:
                    _COLISOES_MV.append({'chave': chave, 'anterior': anterior.get('chave_mv'), 'nova': info['chave_mv']})
                idx[chave] = info
    return idx


indice_mv.colisoes = []


def par_no_mv(n, idx):
    """A mesma nota do XML no MV (ou None): número + CNPJ do fornecedor (v3.0.220, M-7); senão número + 1ª palavra
    do fornecedor; senão número + valor total."""
    num = _num(n.get('numero'))
    if not num or not idx:
        return None
    cnpj = _dig(n.get('fornecedor_cod'))
    if cnpj:
        par = idx.get(('C', num, cnpj))
        if par:
            return par
    return idx.get(('N', num, _palavra(n.get('fornecedor')))) or idx.get(('V', num, _cent(n.get('total'))))


def so_mv(imp):
    """v3.0.218: a empresa provisiona pelo XML só as notas que também estão no relatório do MV (as demais ficam fora)."""
    return str((imp or {}).get('_so_mv') or '') == '1'


def meses_servico_mv(db, cid):
    """v3.0.219: meses (AAAA-MM) em que algum relatório do MV traz nota de SERVIÇO. Relatório do MV tirado só com
    NOTA FISCAL (mercadoria) não prova que a NFS-e está fora do MV: nesses meses a NFS-e/CT-e não sai por falta de par.
    v3.0.220 (M-5): se o MV não puder ser lido, registra o erro em _MV_ERROS em vez de devolver um conjunto vazio
    em silêncio — _notas() trata esse caso como falha restritiva (a nota fica fora, com aviso)."""
    meses = set()
    try:
        for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
            for n in json.loads(blob)['notas']:
                if MV.eh_servico(n) and n.get('emissao'):
                    meses.add(str(n['emissao'])[:7])
    except Exception as e:
        _MV_ERROS.append(f'Não foi possível ler os relatórios do MV (meses_servico_mv): {e}')
    return meses


def _cfg_data(imp):
    return (imp or {}).get('_data', 'emissao')


def _notas(db, cid):
    _tabelas(db)
    _MV_ERROS.clear()
    sug = _setor_do_mv(db, cid)
    mv = _no_mv(db, cid)
    mv_todas = _no_mv_todas(db, cid)
    idx_mv = indice_mv(db, cid)
    mv_serv = meses_servico_mv(db, cid)
    mv_erro = bool(_MV_ERROS)   # v3.0.220 (M-5): leitura do MV falhou — falha restritiva (ver abaixo)
    _cfg = db.execute('SELECT impostos FROM notas_mv_cfg_v353 WHERE company_id=?', (cid,)).fetchone()
    exige_mv = so_mv(json.loads(_cfg[0]) if _cfg else {})
    ajustes = dict(db.execute('SELECT chave,ajuste FROM notas_xml_ajuste_v356 WHERE company_id=?', (cid,)))
    canc = {r[0]: r[1:] for r in db.execute('SELECT chave,tipo,motivo,substituta,data FROM notas_xml_cancel_v359 WHERE company_id=?', (cid,))}
    exp = {k for (k,) in db.execute('SELECT chave FROM notas_mv_exportados_v353 WHERE company_id=?', (cid,))}
    vistas = set()
    out = []
    for (blob,) in db.execute("SELECT dados FROM notas_xml_v356 WHERE company_id=? ORDER BY emissao, chave LIKE 'ABRASF%'", (cid,)):
        n = MV._des(json.loads(blob))
        for i in n.get('itens') or []:
            for c in ('valor', 'unitario', 'quantidade'):
                i[c] = Decimal(str(i.get(c) or '0'))
        _separar_descricao(n)
        if n.get('modelo') == 'NF-e' and n.get('itens'):      # v3.0.72: natureza pelo CFOP sempre com as regras atuais
            n['operacao'] = NAT.operacao(n['itens'])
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
        if (n.get('operacao') or {}).get('tipo') == 'remessa' and aj != 'incluir':      # v3.0.63: CFOP sem pagamento
            n['ignorada'] = True
            n['motivo_fora'] = f'Nada a pagar pelo CFOP do fornecedor ({n["operacao"]["texto"]}): fora da provisão. Inclua se houver cobrança.'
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
        # v3.0.72: a mesma nota no relatório do MV e no XML conta uma vez só nos números da Controladoria (vale a do MV,
        # que traz o rateio por setor); na tela de provisões continua o aviso para gerar por um só dos dois
        par = par_no_mv(n, idx_mv)          # v3.0.218: também por número + valor
        n['mv'] = ({x: par[x] for x in ('lancamento', 'fornecedor', 'total', 'emissao', 'setor', 'setor_nome', 'exportada')} if par else None)
        n['tambem_no_mv'] = (k in mv_todas or bool(par)) and aj != 'incluir'
        if exige_mv and aj != 'incluir':
            # v3.0.218: só as notas que também estão no MV entram; a provisão sai pelo XML (itens, NCM e retenções),
            # com o setor do MV. A nota do MV fica fora do TXT do MV (notas_mv_v353: "vai pelo XML").
            # v3.0.220 (M-5): se o MV não pôde ser lido, não dá para provar o par — a nota fica FORA, com aviso,
            # em vez de entrar pelo XML como se o mês não tivesse notas de serviço.
            if mv_erro and not par:
                n['ignorada'] = True
                n['motivo_fora'] = ('Não foi possível ler o relatório do MV para conferir esta nota: ' +
                                    '; '.join(_MV_ERROS[:2]) + ' Corrija o relatório do MV e revise a nota.')
                n['avisos'] = list(n.get('avisos') or []) + ['Leitura do MV falhou: nota fora da provisão por segurança.']
            elif not par and n.get('modelo') in ('NFS-e', 'CT-e') and (n.get('emissao') or '')[:7] not in mv_serv:
                # v3.0.219: o relatório do MV deste mês não tem notas de serviço: a NFS-e segue pelo XML (não dá para provar que está fora do MV)
                n['avisos'] = list(n.get('avisos') or []) + ['O relatório do MV deste mês não traz notas de serviço: esta nota entra pelo XML. Importe o relatório do MV com as notas de serviço para conferir.']
            elif not par:
                n['ignorada'] = True
                n['motivo_fora'] = 'Sem a mesma nota no relatório do MV: fora da provisão (a empresa provisiona só as notas do MV). Inclua se precisar.'
            elif par['exportada']:
                n['ignorada'] = True; n['motivo_fora'] = f'Já foi para o sistema contábil pelo relatório do MV (lanç. {par["lancamento"]})'
            else:
                if par['setor'] and not n['rateio'][0]['setor']:
                    n['rateio'][0]['setor'], n['rateio'][0]['setor_nome'] = par['setor'], par['setor_nome']
                n['avisos'] = list(n.get('avisos') or []) + [f'Mesma nota no MV (lanç. {par["lancamento"]}): a provisão sai por aqui, com os itens do XML.']
        elif n['modelo'] == 'NF-e' and k in mv and aj != 'incluir':
            if mv[k]:
                n['ignorada'] = True; n['motivo_fora'] = 'Já foi para o sistema contábil pelo relatório do MV'
            else:
                n['avisos'].append('Esta nota também está no relatório do MV: gere a provisão por um só dos dois.')
        if aj == 'ignorar':
            n['ignorada'] = True
        elif aj == 'incluir' and n.get('ajustavel') in ('mista', 'outras'):
            n['problemas'] = [p for p in n['problemas'] if not (p.startswith('Parte dos itens') or p.startswith('CFOP '))]
            n['avisos'].append('Nota inteira na provisão (escolha sua).')
        elif aj == 'incluir' and n.get('ajustavel') == 'tomador':
            n['problemas'] = [p for p in n['problemas'] if not p.startswith('O XML não identifica o tomador')]
            n['avisos'].append('Nota confirmada como desta empresa (o XML não traz o tomador).')
        elif aj in ('CSRF', 'IRRF', 'ISS', 'INSS') and n.get('ajustavel') == 'falta':
            nomes = {'INSS': 'INSS RETIDO', 'IRRF': 'IRRF RETIDO', 'CSRF': 'CSRF RETIDA (PIS/COFINS/CSLL)', 'ISS': 'ISS RETIDO'}
            _imp(n['impostos'], nomes[aj], aj, Decimal(str(n['falta'])))
            n['problemas'] = [p for p in n['problemas'] if 'não diz de qual imposto' not in p]
            n['avisos'].append(f'Diferença do líquido lançada como {aj} retido (escolha sua).')
        elif aj == 'valor_cheio' and n.get('ajustavel') == 'falta':
            # v3.0.93: não há retenção pelo tomador (o prestador recolhe): o fornecedor recebe o bruto
            n['liquido'] = n['total'] - sum((i['valor'] for i in n['impostos']), Z)
            n['problemas'] = [p for p in n['problemas'] if 'não diz de qual imposto' not in p]
            n['avisos'].append(f'Sem retenção pelo tomador: o fornecedor fica com {MV._br(n["liquido"])} (valor cheio; escolha sua).')
        elif aj == 'caucao' and n.get('ajustavel') == 'falta':
            # v3.0.92: a diferença é retenção contratual (caução de obra), não imposto: continua devida ao fornecedor
            # (paga no fim do contrato), então fica no crédito do próprio fornecedor
            n['liquido'] = n['liquido'] + Decimal(str(n['falta']))
            n['problemas'] = [p for p in n['problemas'] if 'não diz de qual imposto' not in p]
            n['avisos'].append(f'Diferença de {MV._br(Decimal(str(n["falta"])))} é retenção contratual (caução): fica no crédito do fornecedor (escolha sua).')
        elif aj == 'desconto' and n.get('ajustavel') == 'falta':
            # v3.0.173: a diferença é desconto do fornecedor (ex.: desconto condicionado da NFS-e): não é imposto e não fica
            # devido. O valor da nota cai (despesa pelo que de fato se paga); retenções e líquido do XML ficam como estão.
            _f = Decimal(str(n['falta']))
            n['total'] = n['total'] - _f
            n['desconto'] = (n.get('desconto') or Z) + _f
            if len(n.get('rateio') or []) == 1:
                n['rateio'][0]['valor'] = n['total']
            n['problemas'] = [p for p in n['problemas'] if 'não diz de qual imposto' not in p]
            n['avisos'].append(f'Diferença de {MV._br(_f)} é desconto do fornecedor: a nota entra por {MV._br(n["total"])} (escolha sua).')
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
    ncm = regras_ncm(db, cid)
    pit = contas_por_item(db, cid)
    ppr = {(f, p): d for f, p, d in db.execute('SELECT fornecedor,produto,debito FROM notas_xml_produto_v3725 WHERE company_id=?', (cid,))}
    for n in notas:
        _aplicar_ncm(n, ncm, pit.get(n['chave']), ppr)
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
    with _db() as db:
        return gravar_pacote(db, cid, notas, eventos, erros, file.filename or '')


def gravar_pacote(db, cid, notas, eventos, erros, nome_arquivo=''):
    """Grava as notas lidas de um pacote na empresa (mesmas conferências de sempre: tomador, repetidas, outra versão de
    leitura). v3.0.162: separado da rota para a pasta de entrada usar o MESMO caminho."""
    from hub_setup import company_record
    _tabelas(db)
    cnpj = _dig(company_record(db, cid)[0])
    novas = repetidas = fora = atualizadas = 0
    ignoradas = []
    _ja = {}
    for n in notas:
        _sem_tomador(n)
        if n['tomador'] and n['tomador'][:8] != cnpj[:8]:
            fora += 1
            ignoradas.append({'arquivo': n.get('arquivo', ''), 'erro': f'{n["modelo"]} {n["numero"]} de {n["fornecedor"][:40]}: a empresa não é a tomadora'
                              + (f' (tomador {n["tomador"]})' if n['tomador'] else ' (sem tomador no XML)')})
            continue
        if n['tomador'] and n['tomador'] != cnpj:
            n['avisos'].append(f'Tomador é a filial {n["tomador"]}.')
        existe = db.execute('SELECT dados FROM notas_xml_v356 WHERE company_id=? AND chave=?', (cid, n['chave'])).fetchone()
        if existe and json.loads(existe[0]).get('v', 0) < VERSAO_LEITURA:     # v3.0.63: atualiza com CFOP, NCM e serviço
            db.execute('UPDATE notas_xml_v356 SET dados=? WHERE company_id=? AND chave=?', (json.dumps(MV._ser(n), ensure_ascii=False), cid, n['chave']))
            atualizadas += 1; continue
        if not existe:   # v3.0.59: mesma nota em outro padrão (municipal × Nacional) não entra duas vezes
            ja = _ja.get(n['fornecedor_cod'])
            if ja is None:   # v3.0.155: lido uma vez por fornecedor no pacote (antes, uma leitura por nota: importação ficava lenta com o histórico)
                ja = _ja[n['fornecedor_cod']] = {_mesma(MV._des(json.loads(b))) for (b,) in db.execute(
                    'SELECT dados FROM notas_xml_v356 WHERE company_id=? AND fornecedor_cod=?', (cid, n['fornecedor_cod']))}
            existe = _mesma(n) in ja
        if existe:
            repetidas += 1; continue
        _ja.setdefault(n['fornecedor_cod'], set()).add(_mesma(n))      # duas cópias da mesma nota no MESMO pacote também não duplicam
        db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (cid, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
                   json.dumps(MV._ser(n), ensure_ascii=False), (nome_arquivo or '')[:200], datetime.now(timezone.utc).isoformat(timespec='seconds')))
        novas += 1
    for e in eventos:
        db.execute('INSERT OR REPLACE INTO notas_xml_cancel_v359 VALUES (?,?,?,?,?,?,?)', (cid, e['chave_nota'], e['tipo'], e['motivo'][:200],
                   e['substituta'], e['data'], datetime.now(timezone.utc).isoformat(timespec='seconds')))
    return {'lidas': len(notas), 'novas': novas, 'repetidas': repetidas, 'atualizadas': atualizadas, 'nao_tomadora': fora, 'erros': erros + ignoradas,
        'cancelamentos': len(eventos)}


TIPOS = {'mercadoria': 'NF-e', 'servico': 'NFS-e', 'frete': 'CT-e'}


def _filtrar(ns, mes='', tipo=''):
    """v3.0.72: só um mês (pela data em uso: emissão ou competência) e/ou um tipo (mercadoria, serviço, frete)."""
    return [n for n in ns if (not mes or (n.get('emissao') or '')[:7] == mes) and (not tipo or n.get('modelo') == TIPOS.get(tipo))]


def _totais(ns):
    """Quantidade e valor por mês e tipo: o mesmo número do painel do SIEG, separado do que entra na provisão."""
    t = {}
    for n in ns:
        k = ((n.get('emissao') or '')[:7], n['modelo'])
        q, v, liq, d = t.get(k, (0, Z, Z, Z))
        bruto = n.get('original') or n['total']
        t[k] = (q + 1, v + bruto, liq + (-n['total'] if n.get('devolucao') else n['total']), d + (n['total'] if n.get('devolucao') else Z))
    # valor = valor bruto de cada XML, somado como no SIEG; liquido = o que a provisão movimenta (menos desconto
    # incondicionado, devolução negativa)
    return [{'mes': m, 'modelo': mo, 'notas': q, 'valor': MV._br(v), 'devolucoes': MV._br(d), 'liquido': MV._br(liq)}
            for (m, mo), (q, v, liq, d) in sorted(t.items())]


def _motivos(ns):
    """Notas fora da provisão agrupadas pelo motivo (CFOP de remessa, comodato, valor zero, repetida…), com valor."""
    g = {}
    for n in ns:
        m = re.sub(r'\s*\(.*$', '', n.get('motivo_fora') or 'Fora da provisão (escolha sua)')
        op = (n.get('operacao') or {}).get('texto')
        if m.startswith('Nada a pagar pelo CFOP') and op:
            m = f'CFOP {op}: nada a pagar'
        q, v = g.get(m, (0, Z))
        g[m] = (q + 1, v + n['total'])
    return [{'motivo': m, 'notas': q, 'valor': MV._br(v)} for m, (q, v) in sorted(g.items(), key=lambda x: -x[1][1])]



def situacao_mes(db, cid, mes):
    """v3.0.162: andamento das notas XML do mês para o roteiro de fechamento (só leitura). None = a empresa não usa XML."""
    _tabelas(db)
    if not db.execute('SELECT 1 FROM notas_xml_v356 WHERE company_id=? LIMIT 1', (cid,)).fetchone():
        return None
    lido, todas, regras, exc, imp, exp = _estado(db, cid)
    notas = _filtrar(todas, mes, '')
    if not notas:
        return {'notas': 0, 'prontas': 0, 'revisar': 0, 'exportadas': 0}
    r = MV.resumo({**lido, 'inicio': mes + '-01', 'fim': max(n['emissao'] for n in notas)}, notas, regras, exc, imp, exp, MV._plano(db, cid))
    return {'notas': len(notas), 'prontas': r['prontas'], 'revisar': r['revisar'], 'exportadas': r['exportadas']}

@router.get('/company/{company_id}/notas-xml')
def rota_resumo(company_id: str, req: Request, mes: str = '', tipo: str = ''):
    cid, _db = _ctx(req, company_id)
    mes = mes if re.fullmatch(r'\d{4}-\d{2}', mes or '') else ''
    tipo = tipo if tipo in TIPOS else ''
    with _db() as db:
        lido, todas, regras, exc, imp, exp = _estado(db, cid)
        ign_todas = _estado.ignoradas
        notas, ign = _filtrar(todas, mes, tipo), _filtrar(ign_todas, mes, tipo)
        meses = sorted({(n.get('emissao') or '')[:7] for n in todas + ign_todas if n.get('emissao')})
        base = {'meses_todos': meses, 'filtro': {'mes': mes, 'tipo': tipo}, 'tipos': TIPOS, 'so_mv': so_mv(imp),
                'totais': _totais(todas), 'totais_fora': _totais([n for n in ign_todas if not n.get('cancelada')]),
                'totais_canceladas': _totais([n for n in ign_todas if n.get('cancelada')]),
                'fora_motivos': _motivos([n for n in _filtrar(ign_todas, mes, tipo) if not n.get('cancelada')])}
        if not notas:
            return {'notas': 0, 'ignoradas': len(ign), **base}
        if mes:
            lido = {**lido, 'inicio': mes + '-01', 'fim': max(n['emissao'] for n in notas)}
        r = MV.resumo(lido, notas, regras, exc, imp, exp, MV._plano(db, cid))
        r['ncm_regras'] = len(regras_ncm(db, cid))
    r.update(base)
    r['ignoradas'] = len(ign)
    r['canceladas'] = sum(1 for n in ign if n.get('cancelada'))
    r['devolucoes'] = sum(1 for n in notas if n.get('devolucao'))
    r['modelos'] = {m: sum(1 for n in notas if n['modelo'] == m) for m in sorted({n['modelo'] for n in notas})}
    r['data'] = _cfg_data(imp)
    r['so_mv'] = so_mv(imp)
    r['com_mv'] = sum(1 for n in notas if n.get('mv'))
    r['sem_setor'] = sum(1 for n in notas if not MV._regra_da_nota(n, regras, exc).get('setor') and not n['rateio'][0]['setor'])
    por = {}
    for n in notas:
        por.setdefault(n['fornecedor_cod'], []).append(n)
    for f in r['fornecedores']:
        f['natureza'] = _natureza_rotulo(por.get(f['cod'], []))
    return r



@router.get('/company/{company_id}/notas-xml/rtc')
def rota_rtc(company_id: str, req: Request, mes: str = ''):
    """v3.0.154: conferência do IBS/CBS das notas recebidas no mês com a tabela oficial da Receita (rtc_v3154).
    Pontos de revisão, não prova de erro. Nada é lançado."""
    cid, _db = _ctx(req, company_id)
    mes = mes if re.fullmatch(r'\d{4}-\d{2}', mes or '') else ''
    with _db() as db:
        _l, todas, *_ = _estado(db, cid)
        ign = [n for n in _estado.ignoradas if not n.get('cancelada')]
    notas = [n for n in _filtrar(todas + ign, mes, '') if n.get('modelo') in ('NF-e', 'NFC-e', 'CT-e', 'NFS-e')]
    return conferencia_rtc(notas, mes)


def conferencia_rtc(notas, mes=''):
    from collections import Counter
    Zd = Decimal('0')
    t = RTC.tabelas()
    res = {'mes': mes, 'base': {'versao': t['versao'], 'data': t['data'], 'fonte': t['fonte']}, 'notas': len(notas),
           'com_grupo': 0, 'sem_grupo': 0, 'sem_leitura': 0, 'municipais': 0,
           'valores': {'base': Zd, 'cbs': Zd, 'ibs': Zd, 'cbs_credito': Zd, 'ibs_credito': Zd},
           'por_cclass': [], 'pontos': [], 'sem_grupo_fornecedores': []}
    cc, semf = Counter(), Counter()
    for n in notas:
        if 'rtc' not in n:
            if n.get('modelo') == 'NFS-e' and n.get('v', 0) >= 373:
                res['municipais'] += 1          # NFS-e municipal (ABRASF): leiaute sem o grupo
            else:
                res['sem_leitura'] += 1         # importada antes da v3.0.154: importar o XML de novo para conferir
            continue
        g = RTC.de_json(n['rtc'])
        if not g.get('tem'):
            res['sem_grupo'] += 1
            semf[n.get('fornecedor') or n.get('fornecedor_cod') or '?'] += 1
            continue
        res['com_grupo'] += 1
        for it in g['itens']:
            if it.get('cc'):
                cc[(it.get('cst') or '', it['cc'])] += 1
            res['valores']['base'] += it.get('vbc') or Zd
        cr = RTC.credito(g, n.get('emissao'))
        res['valores']['cbs'] += cr['cbs']; res['valores']['ibs'] += cr['ibs']
        res['valores']['cbs_credito'] += cr['cbs_cred']; res['valores']['ibs_credito'] += cr['ibs_cred']
        for p in RTC.conferir(g, n.get('emissao')):
            if p['nivel'] == 'atencao':
                res['pontos'].append({'chave': n['chave'], 'modelo': n['modelo'], 'numero': n.get('numero', ''), 'emissao': n.get('emissao', ''),
                                      'fornecedor': n.get('fornecedor', ''), 'total': str(n.get('total', '')), **p})
    for (cst, cd), q in cc.most_common():
        c = RTC.cclass(cd, '', cst)
        res['por_cclass'].append({'cst': cst, 'cclass': cd, 'descricao': c['d'] if c else '(fora da tabela oficial)', 'itens': q})
    res['sem_grupo_fornecedores'] = [{'fornecedor': f, 'notas': q} for f, q in semf.most_common(30)]
    res['valores'] = {k: str(v.quantize(Decimal('0.01'))) for k, v in res['valores'].items()}
    return res

def _natureza_rotulo(ns):
    """v3.0.63: o que o fornecedor fornece, para a lista: grupo do serviço (LC 116), 'Mercadorias' ou 'Frete'."""
    from collections import Counter
    c = Counter()
    for n in ns:
        sv = n.get('servico') or {}
        c[sv['grupo'] if sv.get('grupo') else {'NF-e': 'Mercadorias', 'CT-e': 'Frete', 'NFS-e': 'Serviço'}.get(n['modelo'], n['modelo'])] += 1
    return c.most_common(1)[0][0] if c else ''


_SEM_PESO = {'LTDA', 'EIRELI', 'EPP', 'COMERCIO', 'SERVICOS', 'SERVICO', 'INDUSTRIA', 'DISTRIBUIDORA', 'COMERCIAL', 'EMPRESA', 'GRUPO',
             'BRASIL', 'NORDESTE', 'BAHIA', 'DOS', 'DAS', 'DE', 'DO', 'DA', 'E', 'CIA', 'S/A', 'SA', 'ME', 'MEI'}


def _tokens(nome):
    import unicodedata
    t = ''.join(c for c in unicodedata.normalize('NFD', str(nome or '').upper()) if not unicodedata.combining(c))
    return [w for w in re.findall(r'[A-Z0-9]{3,}', t) if w not in _SEM_PESO]


def _chaves(ns):
    """Identidade do que o fornecedor fornece: item da LC 116, NCM de 4 dígitos dos itens, frete."""
    k = set()
    for n in ns:
        sv = n.get('servico') or {}
        if sv.get('item') and not sv.get('generico'):      # 99.01 (sem incidência de ISS) não diz o que é: não agrupa
            k.add('S:' + sv['item'])
        for i in n.get('itens') or []:
            d = _dig(i.get('ncm'))
            if len(d) >= 4:
                k.add('N:' + d[:4])
        if n['modelo'] == 'CT-e':
            k.add('CTE')
    return k


def _rotulo_chave(k):
    if k == 'CTE':
        return 'frete (CT-e)'
    if k.startswith('S:'):
        return f'serviço {k[2:]} ({NAT.GRUPOS_LC116.get(k[2:4], "")})'
    return f'NCM {k[2:]}'


def _sugestoes(cod, todas, regras, plano):
    """Sugestões para o fornecedor (nada é gravado): débito usado por outros fornecedores do mesmo serviço/NCM, conta do
    fornecedor pelo nome no plano (ou a conta de fornecedores mais usada) e os fornecedores ainda sem classificação que
    fornecem a mesma coisa (para aplicar as mesmas contas de uma vez)."""
    from collections import Counter
    por = {}
    for n in todas:
        por.setdefault(n['fornecedor_cod'], []).append(n)
    meu = _chaves(por.get(cod, []))
    rg = regras.get(cod) or {}
    out = {'sugestao_debito': None, 'sugestao_credito': None, 'semelhantes': []}
    if meu and not rg.get('debito'):
        votos, origem = Counter(), {}
        for c, ns in por.items():
            r = regras.get(c) or {}
            comum = meu & _chaves(ns)
            if c != cod and r.get('debito') and comum:
                votos[r['debito']] += 1
                origem.setdefault(r['debito'], (ns[0]['fornecedor'], sorted(comum)[0]))
        if votos:
            conta, q = votos.most_common(1)[0]
            nome, k = origem[conta]
            out['sugestao_debito'] = {'code': conta, 'description': (plano.get(conta) or {}).get('description', ''),
                                      'motivo': f'Mesma conta de {nome[:40]}' + (f' e mais {q - 1}' if q > 1 else '') + f' ({_rotulo_chave(k)}).'}
    if not rg.get('credito'):
        tk = _tokens(por.get(cod, [{}])[0].get('fornecedor', '')) if por.get(cod) else []
        if tk:
            for c, p in plano.items():
                if p.get('analytical') and tk[0] in _tokens(p.get('description')) and (len(tk) < 2 or tk[1] in _tokens(p.get('description'))):
                    out['sugestao_credito'] = {'code': c, 'description': p.get('description', ''), 'motivo': 'Conta do plano com o nome do fornecedor.'}
                    break
        if not out['sugestao_credito']:
            cs = Counter(r['credito'] for r in regras.values() if r.get('credito'))
            if cs and cs.most_common(1)[0][1] >= 3:
                c, q = cs.most_common(1)[0]
                out['sugestao_credito'] = {'code': c, 'description': (plano.get(c) or {}).get('description', ''),
                                           'motivo': f'Conta de fornecedores usada em {q} fornecedores já classificados.'}
    if meu:
        for c, ns in por.items():
            r = regras.get(c) or {}
            comum = meu & _chaves(ns)
            if c != cod and comum and not (r.get('debito') and r.get('credito')):
                out['semelhantes'].append({'cod': c, 'nome': ns[0]['fornecedor'], 'notas': len(ns), 'por': _rotulo_chave(sorted(comum)[0]),
                                           'total': MV._br(sum((n['total'] for n in ns), Z))})
        out['semelhantes'].sort(key=lambda x: x['nome'])
    return out


@router.post('/company/{company_id}/notas-xml/item')
async def rota_item(company_id: str, req: Request):
    """v3.0.72.3: {chave, item, debito} — conta de UM item SÓ NESTA NOTA (vale acima das regras de NCM e de grupo).
    Débito vazio apaga e o item volta para a regra."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    ch, it = str(o.get('chave') or '').strip(), str(o.get('item') or '').strip()
    if not ch or not it:
        raise HTTPException(422, 'Informe a nota e o item')
    with _db() as db:
        _tabelas(db)
        row = db.execute('SELECT dados FROM notas_xml_v356 WHERE company_id=? AND chave=?', (cid, ch)).fetchone()
        if not row:
            raise HTTPException(404, 'Nota não encontrada')
        deb = MV._conta_ok(db, cid, o.get('debito')) if str(o.get('debito') or '').strip() else ''
        if o.get('sempre'):        # v3.0.72.5: vale para este produto deste fornecedor nas próximas notas (vazio esquece)
            nota = json.loads(row[0])
            prod = next((NAT.chave_produto(i.get('produto')) for i in nota.get('itens') or [] if str(i.get('n')) == it), '')
            if prod and deb:
                db.execute('INSERT OR REPLACE INTO notas_xml_produto_v3725 VALUES (?,?,?,?,?)',
                           (cid, nota.get('fornecedor_cod'), prod, deb, datetime.now(timezone.utc).isoformat(timespec='seconds')))
            elif prod:
                db.execute('DELETE FROM notas_xml_produto_v3725 WHERE company_id=? AND fornecedor=? AND produto=?', (cid, nota.get('fornecedor_cod'), prod))
            db.execute('DELETE FROM notas_xml_item_v3723 WHERE company_id=? AND chave=? AND item=?', (cid, ch, it))
            return {'saved': True, 'chave': ch, 'item': it, 'debito': deb, 'sempre': True}
        if deb:
            db.execute('INSERT OR REPLACE INTO notas_xml_item_v3723 VALUES (?,?,?,?,?)',
                       (cid, ch, it, deb, datetime.now(timezone.utc).isoformat(timespec='seconds')))
        else:
            db.execute('DELETE FROM notas_xml_item_v3723 WHERE company_id=? AND chave=? AND item=?', (cid, ch, it))
    return {'saved': True, 'chave': ch, 'item': it, 'debito': deb}


def _qtd(q):
    """Quantidade no padrão brasileiro, sem notação científica (50, 12,5, 0,375)."""
    q = Decimal(str(q or '0')).normalize()
    t = f'{q:f}'
    inteiro, _, dec = t.partition('.')
    return f'{int(inteiro):,}'.replace(',', '.') + (',' + dec if dec else '')


def _itens_json(n):  # v3.0.72: + grupo do item
    return [dict(x, grupo=NOMES_GRUPO.get(grupo_do_item(i), '')) for x, i in zip(_itens_json_base(n), n.get('itens') or [])]


def _itens_json_base(n):
    return [{'n': i['n'], 'cfop': NAT.fmt_cfop(i['cfop']), 'cfop_nome': NAT.NOMES.get(NAT.d3(i['cfop']), ''), 'cfop_tipo': NAT.tipo_cfop(i['cfop']),
             'ncm': i['ncm'], 'ncm_fmt': NAT.fmt_ncm(i['ncm']), 'capitulo': NAT.capitulo(i['ncm']), 'produto': i['produto'],
             'quantidade': _qtd(i['quantidade']),
             'unidade': i['unidade'], 'unitario': MV._br(i['unitario']), 'valor': MV._br(i.get('parte', i['valor'])),
             'conta': i.get('conta', ''), 'regra_ncm': i.get('regra_ncm', ''), 'imobilizado': NAT.possivel_imobilizado(i),
             'software': NAT.eh_software(i), 'oem': NAT.eh_oem(i),
             'consumo_peca': NAT.eh_consumo_ou_peca(i) and _dig(i['ncm'])[:2] in NAT._CAPITULOS_ATIVO and i['unitario'] > NAT.LIMITE_IMOBILIZADO}
            for i in n.get('itens') or []]


@router.get('/company/{company_id}/notas-xml/fora')
def rota_fora(company_id: str, req: Request, mes: str = '', tipo: str = ''):
    """v3.0.219: as notas que ficaram fora da provisão (com o motivo e o ajuste do usuário, com data), para revisar e incluir."""
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _estado(db, cid)
        ign = _estado.ignoradas
        quando = dict(db.execute('SELECT chave,em FROM notas_xml_ajuste_v356 WHERE company_id=?', (cid,)))
    tipo = tipo if tipo in TIPOS else ''
    ns = _filtrar(ign, mes if re.fullmatch(r'\d{4}-\d{2}', mes or '') else '', tipo)
    return {'notas': [{'chave': n['chave'], 'fornecedor_cod': n['fornecedor_cod'], 'fornecedor': n['fornecedor'], 'modelo': n['modelo'],
                       'numero': n['numero'], 'emissao': n['emissao'], 'competencia': n.get('competencia', ''), 'total': MV._br(n['total']),
                       'liquido': MV._br(n['liquido']), 'cancelada': bool(n.get('cancelada')), 'motivo': n.get('motivo_fora') or 'Fora da provisão (escolha sua)',
                       'ajuste': n.get('ajuste', ''), 'ajuste_em': quando.get(n['chave'], ''), 'descricao': (n.get('descricao') or '')[:200]}
                      for n in sorted(ns, key=lambda n: (n['emissao'], n['fornecedor']))]}


@router.get('/company/{company_id}/notas-xml/fornecedor/{cod}')
def rota_fornecedor(company_id: str, cod: str, req: Request, mes: str = '', tipo: str = ''):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        lido, notas, regras, exc, imp, exp = _estado(db, cid)
        plano = MV._plano(db, cid)
        setores = MV._setores([MV._des(n) for (b,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,))
                               for n in json.loads(b)['notas']]) if db.execute('SELECT 1 FROM notas_mv_arquivos_v353 WHERE company_id=? LIMIT 1', (cid,)).fetchone() else []
    tipo = tipo if tipo in TIPOS else ''
    ns = _filtrar([n for n in notas + _estado.ignoradas if n['fornecedor_cod'] == cod], mes if re.fullmatch(r'\d{4}-\d{2}', mes or '') else '', tipo)
    if not ns:
        raise HTTPException(404, 'Fornecedor sem notas')
    sug = _sugestoes(cod, notas + _estado.ignoradas, regras, plano)
    extra = MV._setores(ns)
    with _db() as db:
        setores = MV.mais_setores(db, cid, setores)
    todos = {s['code']: s for s in setores + extra}
    return {'cod': cod, 'nome': ns[0]['fornecedor'], 'regra': regras.get(cod) or {}, 'natureza_mv': [f'CNPJ {cod}'],
            'natureza': _natureza_rotulo(ns), **sug, 'setores': sorted(todos.values(), key=lambda s: int(s['code']) if s['code'].isdigit() else 0),
            'notas': [dict(MV._nota_json(n, exp, regras, exc, imp), lancamento=n['modelo'], descricao=n['descricao'], ajustavel=n.get('ajustavel', ''),
                           servico=n.get('servico') or {}, regime=n.get('regime', ''), pagamento=n.get('pagamento', ''),
                           desc_generica=bool(n.get('desc_generica')), operacao=n.get('operacao') or {}, natureza_op=n.get('natureza_op', ''), itens=_itens_json(n),
                           ajuste=n.get('ajuste', ''), mv=n.get('mv'), ignorada=bool(n.get('ignorada')), cancelada=bool(n.get('cancelada')), competencia=n.get('competencia', ''),
                           motivo=(n.get('motivo_fora') or 'Fora da provisão (escolha sua)') if n.get('ignorada') else MV._nota_json(n, exp, regras, exc, imp)['motivo'])
                      for n in sorted(ns, key=lambda n: n['emissao'])]}


@router.get('/company/{company_id}/notas-xml/ncm')
def rota_ncm_lista(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        rs = regras_ncm(db, cid)
    return {'regras': [{'prefixo': p, 'ncm_fmt': NAT.fmt_ncm(p), 'debito': r['debito'], 'destino': r['destino'],
                        'destino_nome': DESTINOS.get(r['destino'], '')} for p, r in sorted(rs.items())], 'destinos': DESTINOS}


@router.post('/company/{company_id}/notas-xml/ncm')
async def rota_ncm(company_id: str, req: Request):
    """v3.0.63: conta de débito por NCM (8 dígitos = só este NCM; 4 = a posição inteira; 2 = o capítulo). Vale para os
    itens com esse NCM em todas as NF-e, de qualquer fornecedor. Débito vazio apaga a regra."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    pref = _dig(o.get('prefixo'))
    if len(pref) not in (2, 4, 6, 8):
        raise HTTPException(422, 'NCM: informe 8 dígitos (só este NCM), 6, 4 (a posição) ou 2 (o capítulo)')
    destino = str(o.get('destino') or '')
    if destino and destino not in DESTINOS:
        raise HTTPException(422, 'Destino inválido')
    with _db() as db:
        _tabelas(db)
        deb = MV._conta_ok(db, cid, o.get('debito'))
        if deb:
            db.execute('INSERT OR REPLACE INTO notas_xml_ncm_v363 VALUES (?,?,?,?,?)', (cid, pref, deb, destino, datetime.now(timezone.utc).isoformat(timespec='seconds')))
        else:
            db.execute('DELETE FROM notas_xml_ncm_v363 WHERE company_id=? AND prefixo=?', (cid, pref))
    return {'saved': True, 'prefixo': pref, 'debito': deb}


@router.post('/company/{company_id}/notas-xml/regra-lote')
async def rota_regra_lote(company_id: str, req: Request):
    """v3.0.63: as mesmas contas para vários fornecedores escolhidos pelo usuário (ex.: todos do mesmo serviço). Campo vazio
    mantém o que o fornecedor já tinha."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    cods = sorted({_dig(c) for c in (o.get('fornecedores') or []) if _dig(c)})
    if not cods:
        raise HTTPException(422, 'Escolha os fornecedores')
    if len(cods) > 500:
        raise HTTPException(422, 'No máximo 500 fornecedores por vez')
    with _db() as db:
        _tabelas(db)
        deb, cre = MV._conta_ok(db, cid, o.get('debito')), MV._conta_ok(db, cid, o.get('credito'))
        if not deb and not cre:
            raise HTTPException(422, 'Informe a conta de débito ou a do fornecedor')
        agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
        for c in cods:
            atual = db.execute('SELECT debito,credito FROM notas_mv_regras_v353 WHERE company_id=? AND fornecedor_cod=?', (cid, c)).fetchone() or ('', '')
            db.execute('INSERT OR REPLACE INTO notas_mv_regras_v353 VALUES (?,?,?,?,?)', (cid, c, deb or atual[0], cre or atual[1], agora))
    return {'saved': True, 'fornecedores': len(cods)}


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


@router.post('/company/{company_id}/notas-xml/so-mv')
async def rota_so_mv(company_id: str, req: Request):
    """v3.0.218: {"ativo": true} = provisionar pelo XML só as notas que também estão no relatório do MV (por empresa)."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    with _db() as db:
        _tabelas(db)
        cfg = db.execute('SELECT impostos FROM notas_mv_cfg_v353 WHERE company_id=?', (cid,)).fetchone()
        imp = json.loads(cfg[0]) if cfg else {}
        if o.get('ativo'):
            imp['_so_mv'] = '1'
        else:
            imp.pop('_so_mv', None)
        db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (cid, json.dumps(imp)))
    return {'saved': True, 'so_mv': so_mv(imp)}


@router.post('/company/{company_id}/notas-xml/ajuste')
async def rota_ajuste(company_id: str, req: Request):
    """Ajuste de uma nota: 'ignorar' (fora da provisão), 'CSRF'/'IRRF'/'ISS'/'INSS' (de qual imposto é a diferença do
    líquido que o XML não detalha), 'sem_retencao' (retenções informadas mas líquido não reduzido) ou '' (desfaz)."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    ch, aj = str(o.get('chave') or ''), str(o.get('ajuste') or '')
    if aj not in ('', 'ignorar', 'CSRF', 'IRRF', 'ISS', 'INSS', 'caucao', 'desconto', 'valor_cheio', 'sem_retencao', 'manter_retencao', 'incluir'):
        raise HTTPException(422, 'Ajuste inválido')
    with _db() as db:
        _tabelas(db)
        if aj and not db.execute('SELECT 1 FROM notas_xml_v356 WHERE company_id=? AND chave=?', (cid, ch)).fetchone():
            raise HTTPException(404, 'Nota não encontrada nesta empresa')      # v3.0.155: antes gravava ajuste de chave inexistente
        if aj:
            db.execute('INSERT OR REPLACE INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (cid, ch, aj, datetime.now(timezone.utc).isoformat(timespec='seconds')))
        else:
            db.execute('DELETE FROM notas_xml_ajuste_v356 WHERE company_id=? AND chave=?', (cid, ch))
    return {'saved': True}


@router.post('/company/{company_id}/notas-xml/excluir')
async def rota_excluir(company_id: str, req: Request):
    """v3.0.60: exclui as notas importadas de um mês (pela data de emissão) ou todas, para importar de novo.
    Fica guardado: classificação dos fornecedores, setores, contas das retenções, escolhas por nota e o controle do que
    já foi para o sistema contábil (a nota reimportada que já foi não sai de novo no TXT sem "gerar de novo")."""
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
def rota_txt(company_id: str, req: Request, inicio: str = '', fim: str = '', repetir: int = 0, cc: str = '', tipo: str = '', sem_cc: str | None = None):
    cid, _db = _ctx(req, company_id, True)      # v3.0.158: marca as notas como exportadas: exige o token da tela (CSRF)
    if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', inicio) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim)) or fim < inicio:
        raise HTTPException(422, 'Informe o período (data inicial e final)')
    with _db() as db:
        lido, notas, regras, exc, imp, exp = _estado(db, cid)
        plano = MV._plano(db, cid)
        modo = MV.modo_cc(db, cid, cc)
        sem = MV.contas_sem_cc(db, cid, sem_cc)     # v3.0.97: contas sem centro de custo na Domínio
    analitica = lambda c: not plano or (c in plano and plano[c].get('analytical'))
    sel, pend, ja = [], [], 0
    notas = _filtrar(notas, '', tipo if tipo in TIPOS else '')      # v3.0.72: só o tipo filtrado na tela
    for n in sorted((n for n in notas if inicio <= n['emissao'] <= fim), key=lambda n: (n['emissao'], n['numero'])):
        if n['chave'] in exp and not repetir:
            ja += 1; continue
        ls, motivo = MV.lancamentos(n, MV._regra_da_nota(n, regras, exc), imp)
        if ls and not all(analitica(l['conta']) for l in ls):
            ls, motivo = None, 'conta fora do plano'
        MV.tirar_cc_patrimonial(ls, plano, modo, sem)  # v3.0.63: a Domínio recusa centro de custo em conta de ativo/passivo
        (sel.append((n, ls)) if ls else pend.append((n, motivo)))
    if pend:
        n, mot = pend[0]
        raise HTTPException(409, f'{len(pend)} nota{"s" if len(pend) > 1 else ""} do período ainda sem lançamento completo. '
                                 f'Ex.: {n["modelo"]} {n["numero"]} {n["fornecedor"]}: {mot}.')
    if not sel:
        raise HTTPException(409, f'Nenhuma nota de {MV._br_d(inicio)} a {MV._br_d(fim)}' + (f' que ainda não tenha ido para o sistema contábil ({ja} já foram; '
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


# ------------------------------------------------------------------ v3.0.72: contas por GRUPO de itens (NCM)

def grupo_do_item(i):
    """Grupo sugerido do item (pelo NCM; bem durável caro → imobilizado). Só rótulo e sugestão: quem decide é a conta."""
    if NAT.possivel_imobilizado(i):
        return NAT.subgrupo_imob(i) or NAT.IMOBILIZADO
    if NAT.eh_oem(i):
        return NAT.OEM
    if NAT.eh_software(i):
        return NAT.SOFTWARE
    ncm = _dig(i.get('ncm'))
    melhor = ('', 0)
    for k, _, prefs in NAT.GRUPOS_NCM:
        for p in prefs:
            if ncm.startswith(p) and len(p) > melhor[1]:
                melhor = (k, len(p))
    return melhor[0]


NOMES_GRUPO = {k: nome for k, nome, _ in NAT.GRUPOS_NCM} | {k: nome for k, nome, _ in NAT.SUBGRUPOS_IMOB} | {NAT.IMOBILIZADO: 'Imobilizado · conta geral (tipo sem conta própria)',
                                                          NAT.SOFTWARE: 'Software e licenças (Office, antivírus, assinaturas)',
                                                          NAT.OEM: 'Licença OEM/COA (Windows do computador): sem conta, segue o equipamento da mesma nota',
                                                          '': 'Outros itens'}


@router.get('/company/{company_id}/notas-xml/grupos')
def rota_grupos(company_id: str, req: Request, mes: str = ''):
    """Itens das NF-e na provisão por grupo: quantos, quanto, em quantas notas, e a conta já definida (regra de NCM)."""
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _, notas, *_ = _estado(db, cid)
        regras = regras_ncm(db, cid)
        plano = MV._plano(db, cid)
    notas = _filtrar(notas, mes if re.fullmatch(r'\d{4}-\d{2}', mes or '') else '', 'mercadoria')
    g = {}
    for n in notas:
        for i in n.get('itens') or []:
            k = grupo_do_item(i)
            x = g.setdefault(k, {'itens': 0, 'valor': Z, 'notas': set(), 'exemplos': []})
            x['itens'] += 1; x['valor'] += i.get('parte') or i['valor']; x['notas'].add(n['chave'])
            if len(x['exemplos']) < 4 and i['produto'] not in x['exemplos']:
                x['exemplos'].append(i['produto'])
    mistas = sum(1 for n in notas if len({grupo_do_item(i) for i in n.get('itens') or []}) > 1)
    prefs = {k: p for k, _, p in NAT.GRUPOS_NCM} | {k: [k] for k, _, _ in NAT.SUBGRUPOS_IMOB} | {NAT.IMOBILIZADO: [NAT.IMOBILIZADO], NAT.OEM: [NAT.OEM], NAT.SOFTWARE: [NAT.SOFTWARE]}
    out = []
    for k in [k for k, _, _ in NAT.GRUPOS_NCM] + [k for k, _, _ in NAT.SUBGRUPOS_IMOB] + [NAT.IMOBILIZADO, NAT.OEM, NAT.SOFTWARE, '']:
        x = g.get(k)
        contas = sorted({regras[p]['debito'] for p in prefs.get(k, []) if p in regras}) if k else []
        if not x and not contas:
            continue
        out.append({'grupo': k, 'nome': NOMES_GRUPO[k], 'itens': x['itens'] if x else 0, 'valor': MV._br(x['valor']) if x else '0,00',
                    'notas': len(x['notas']) if x else 0, 'exemplos': x['exemplos'] if x else [], 'prefixos': prefs.get(k, []),
                    'conta': contas[0] if len(contas) == 1 else '', 'contas_diferentes': len(contas) > 1,
                    'conta_nome': (plano.get(contas[0]) or {}).get('description', '') if len(contas) == 1 else ''})
    return {'grupos': out, 'notas_com_mais_de_um_grupo': mistas, 'notas': len(notas)}


@router.post('/company/{company_id}/notas-xml/grupos')
async def rota_grupos_salvar(company_id: str, req: Request):
    """{grupo, debito}: grava a conta para todos os prefixos de NCM do grupo (regra por NCM, a mesma tela de NCM edita uma a
    uma). Regras de NCM mais específicas que o usuário já criou (6 ou 8 dígitos) continuam valendo. Débito vazio apaga."""
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    k = str(o.get('grupo') or '')
    prefs = {g: p for g, _, p in NAT.GRUPOS_NCM} | {k: [k] for k, _, _ in NAT.SUBGRUPOS_IMOB} | {NAT.IMOBILIZADO: [NAT.IMOBILIZADO], NAT.OEM: [NAT.OEM], NAT.SOFTWARE: [NAT.SOFTWARE]}
    if k not in prefs:
        raise HTTPException(422, 'Grupo inválido')
    destino = 'imobilizado' if k.startswith(NAT.IMOBILIZADO) else ''
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with _db() as db:
        _tabelas(db)
        deb = MV._conta_ok(db, cid, o.get('debito'))
        for p in prefs[k]:
            if deb:
                db.execute('INSERT OR REPLACE INTO notas_xml_ncm_v363 VALUES (?,?,?,?,?)', (cid, p, deb, destino, agora))
            else:
                db.execute('DELETE FROM notas_xml_ncm_v363 WHERE company_id=? AND prefixo=?', (cid, p))
    return {'saved': True, 'grupo': k, 'debito': deb, 'prefixos': len(prefs[k])}
