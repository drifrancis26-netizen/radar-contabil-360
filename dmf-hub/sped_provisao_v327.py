"""v3.0.27/v3.0.28 — Provisões do SPED Fiscal (EFD ICMS/IPI) para a contabilidade.

Caso: o fiscal é feito em outra unidade e o sistema contábil da contabilidade não enxerga o módulo fiscal. Esta ferramenta
lê o SPED e gera os lançamentos no TXT de importação do sistema contábil (export_dominio_txt):
- ENTRADAS: débito na conta do CFOP (estoque, despesa, imobilizado...) × crédito no participante (fornecedor);
- SAÍDAS: débito no participante (clientes/caixa) × crédito na conta do CFOP (receita, devolução...);
- ICMS: o ICMS destacado nas saídas (ICMS s/ vendas × ICMS a recolher) e os ajustes da apuração (E111),
  conferidos com o E110 (ICMS a recolher).
Cada CFOP tem regra (provisionar/não lançar, contas, agrupamento por nota/dia/mês, histórico) e cada documento
pode ter exceção (outras contas ou não lançar).

Segurança: o arquivo é conferido inteiro (0000/9999, contagem do 9900, soma dos CFOPs = valor de cada documento);
CNPJ do SPED = empresa aberta; CFOP sem regra ou conta não analítica bloqueia o TXT; canceladas/denegadas fora.
Sugestões por CFOP são só ajuda: a conta é sempre escolhida pelo usuário.
"""
from __future__ import annotations

import calendar
import hashlib
import io
import json
import re
import secrets
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response

Z = Decimal('0')
SIT_FORA = {'02': 'cancelada', '03': 'cancelada (extemporâneo)', '04': 'denegada', '05': 'numeração inutilizada'}
MODELO = {'55': 'NF-E', '65': 'NFC-E', '57': 'CT-E', '67': 'CT-E OS', '06': 'NF ENERGIA', '21': 'NF COMUNICACAO',
          '22': 'NF TELECOMUNICACAO', '01': 'NF', '1B': 'NF AVULSA', '59': 'CF-E SAT', '2D': 'CUPOM FISCAL', '63': 'BP-E'}


def _v(s) -> Decimal:
    s = (s or '').strip()
    return Decimal(s.replace(',', '.')) if s else Z


def _iso(d: str) -> str:
    d = (d or '').strip()
    return f'{d[4:8]}-{d[2:4]}-{d[0:2]}' if re.fullmatch(r'\d{8}', d) else ''


def _br(v: Decimal) -> str:
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def _dbr(iso: str) -> str:
    return f'{iso[8:10]}/{iso[5:7]}/{iso[0:4]}' if iso else ''


def nota_id(n: dict) -> str:
    return n['chave'] or f'{n["registro"]}|{n["cnpj"]}|{n["modelo"]}|{n["serie"]}|{n["numero"]}'


# ====================================================================== leitura e provas

E110_CAMPOS = ('tot_debitos', 'aj_debitos', 'tot_aj_debitos', 'estornos_cred', 'tot_creditos', 'aj_creditos', 'tot_aj_creditos',
               'estornos_deb', 'sld_credor_ant', 'sld_apurado', 'tot_ded', 'icms_recolher', 'sld_credor_transportar', 'deb_esp')


class SpedDivergente(ValueError):
    """v3.0.117: notas cujos CFOPs (C190) não somam o documento. Não trava: o usuário vê e decide se importa."""
    def __init__(self, itens):
        self.itens = itens
        super().__init__('SPED com notas cujos CFOPs não somam o valor do documento: ' + ' | '.join(itens[:4])
                         + (f' | e mais {len(itens) - 4}' if len(itens) > 4 else ''))


def ler(raw: bytes, aceitar: bool = False) -> dict:
    try:
        texto = raw.decode('utf-8')
    except UnicodeDecodeError:
        texto = raw.decode('latin-1')
    regs = []
    for n, l in enumerate(texto.splitlines(), 1):
        l = l.strip()
        if not l:
            continue
        if not (l.startswith('|') and l.endswith('|')):
            if regs and regs[-1][1][0] == '9999':
                break                                   # assinatura digital depois do 9999
            if not regs:
                raise ValueError('Arquivo não é o SPED Fiscal (.txt com registros |0000|...). O recibo de transmissão (.REC) '
                                 'não traz as notas: importe o .txt.')
            raise ValueError(f'Linha {n} fora do formato do SPED; nada foi importado.')
        r = l.split('|')[1:-1]
        regs.append((n, r))
        if r[0] == '9999':
            break
    if not regs or regs[0][1][0] != '0000' or regs[-1][1][0] != '9999':
        raise ValueError('Arquivo não é um SPED Fiscal completo (falta 0000 ou 9999); nada foi importado. '
                         'O recibo de transmissão (.REC) não serve: importe o .txt.')
    r0 = regs[0][1]
    if len(r0) < 9 or not re.fullmatch(r'\d{14}', r0[6] or ''):
        raise ValueError('Registro 0000 sem CNPJ: este leitor é do SPED Fiscal (EFD ICMS/IPI) de pessoa jurídica.')
    cont = {}
    for _, r in regs:
        cont[r[0]] = cont.get(r[0], 0) + 1
    decl = {r[1]: int(r[2]) for _, r in regs if r[0] == '9900' and len(r) > 2 and r[2].isdigit()}
    erradas = [k for k in set(cont) | set(decl) if cont.get(k, 0) != decl.get(k, 0)]
    if erradas:
        raise ValueError('Contagem do registro 9900 não bate (' + ', '.join(sorted(erradas)[:6]) + '): arquivo incompleto ou alterado.')
    if int(regs[-1][1][1]) != len(regs):
        raise ValueError(f'9999 informa {regs[-1][1][1]} linhas e o arquivo tem {len(regs)}: arquivo incompleto.')
    part = {}
    for _, r in regs:
        if r[0] == '0150':
            part[r[1]] = {'nome': r[2], 'cnpj': r[4] if len(r) > 4 else '', 'cpf': r[5] if len(r) > 5 else ''}
    notas, fora, div, div_valor = [], [], [], []
    e110, e111, e116 = None, [], []
    atual = None

    avs = []

    def fecha():
        if atual is None:
            return
        soma = sum((c['valor'] for c in atual['cfops']), Z)
        ipi_c = sum((c.get('ipi', Z) for c in atual['cfops']), Z)
        if atual['cfops'] and soma != atual['valor'] and ipi_c and soma - ipi_c == atual['valor']:
            # prova: tirando o IPI de cada linha, os CFOPs fecham exatamente com o documento (IPI contado 2x no C190)
            for c in atual['cfops']:
                c['valor'] -= c.get('ipi', Z)
            avs.append(f'{"Saída" if atual["op"] == "S" else "Entrada"} nº {atual["numero"]} (linha {atual["linha"]}): o C190 soma {_br(soma)} '
                       f'e o documento {_br(atual["valor"])}; a diferença é exatamente o IPI ({_br(ipi_c)}), contado duas vezes no C190. '
                       'Usado o valor do documento.')
            soma = atual['valor']
        if atual['cfops'] and soma != atual['valor']:
            # v3.0.117: escrituração incompleta no próprio SPED — atenção, não bloqueio (o usuário aceita ou revisa)
            dif = atual['valor'] - soma
            atual['diverge'] = {'documento': _br(atual['valor']), 'cfops': _br(soma), 'diferenca': _br(dif)}
            div_valor.append(f'{"Saída" if atual["op"] == "S" else "Entrada"} nº {atual["numero"]} '
                             f'{(part.get(atual["cod_part"]) or {}).get("nome", "")[:40]} (linha {atual["linha"]}): '
                             f'documento {_br(atual["valor"])}, CFOPs/itens escriturados {_br(soma)}, diferença {_br(dif)}')
        elif not atual['cfops']:
            div.append(f'{atual["registro"]} nº {atual["numero"]} (linha {atual["linha"]}): CFOPs somam {_br(soma)}, '
                       f'documento {_br(atual["valor"])}')
        notas.append(atual)

    # registro pai: (filho, i_modelo, i_numero, i_emissao, i_entrada, i_valor, {i_filho: imposto})
    PAI = {'C100': ('C190', 4, 7, 9, 10, 11, {6: 'icms', 8: 'icms_st', 10: 'ipi'}),
           'C500': ('C590', 4, 9, 10, 11, 12, {6: 'icms', 8: 'icms_st'}),
           'D100': ('D190', 4, 8, 10, 11, 14, {6: 'icms'})}
    filho = None
    for n, r in regs:
        reg = r[0]
        if reg in PAI:
            fecha(); atual = None
            f_reg, i_mod, i_num, i_emi, i_ent, i_val, imp = PAI[reg]
            filho = (f_reg, imp)
            p = part.get(r[3], {})
            sai = r[1] == '1'
            doc = {'registro': reg, 'linha': n, 'op': 'S' if sai else 'E', 'modelo': r[i_mod], 'situacao': r[5], 'serie': r[6],
                   'numero': r[i_num], 'chave': r[8] if reg == 'C100' else (r[9] if reg == 'D100' else ''),
                   'emissao': _iso(r[i_emi]), 'valor': _v(r[i_val]) if len(r) > i_val else Z, 'emissao_propria': r[2] == '0',
                   'cod_part': r[3], 'participante': p.get('nome', '') or ('CONSUMIDOR FINAL' if sai else ''),
                   'cnpj': p.get('cnpj') or p.get('cpf') or '', 'cfops': []}
            doc['data'] = doc['emissao'] if sai else (_iso(r[i_ent]) or doc['emissao'])
            if r[5] in SIT_FORA:
                fora.append({**doc, 'motivo': SIT_FORA[r[5]]})
                continue
            if r[3] and not p:
                div.append(f'{reg} nº {doc["numero"]}: participante {r[3]} sem cadastro 0150')
            atual = doc
        elif filho and reg == filho[0] and atual is not None:
            c = {'cst': r[1], 'cfop': r[2], 'valor': _v(r[4])}
            for i, k in filho[1].items():
                c[k] = _v(r[i]) if len(r) > i else Z
            atual['cfops'].append(c)
        elif reg.endswith('990') and reg[0] in 'CD':
            fecha(); atual = None; filho = None
        elif reg == 'E110':
            e110 = {k: _v(r[i + 1]) if len(r) > i + 1 else Z for i, k in enumerate(E110_CAMPOS)}
        elif reg == 'E111':
            e111.append({'codigo': r[1], 'descricao': r[2], 'valor': _v(r[3]), 'linha': n})
        elif reg == 'E116':
            e116.append({'codigo': r[1], 'valor': _v(r[2]), 'vencimento': _iso(r[3]), 'receita': r[4] if len(r) > 4 else ''})
    fecha()
    if div:
        raise ValueError('SPED não conferiu; nada foi importado. ' + ' | '.join(div[:4]) + (f' | e mais {len(div) - 4}' if len(div) > 4 else ''))
    if div_valor and not aceitar:
        raise SpedDivergente(div_valor)
    for x in div_valor:
        avs.append('Atenção — nota escriturada incompleta no SPED: ' + x + '. Os lançamentos usam os valores dos CFOPs '
                   '(C190); confira a nota e, se preciso, use "Ajustar" no documento.')
    lido = {'cnpj': r0[6], 'nome': r0[5], 'uf': r0[8], 'inicio': _iso(r0[3]), 'fim': _iso(r0[4]), 'notas': notas, 'fora': fora,
            'e110': e110, 'e111': e111, 'e116': e116, 'avisos': avs, 'linhas': len(regs), 'hash': hashlib.sha256(raw).hexdigest()}
    return lido


# ====================================================================== natureza do CFOP (sugestão e histórico)

_NAT_E = [
    ('compra', 'Compra de mercadoria/insumo', 'provisionar',
     ('101', '102', '111', '113', '116', '117', '118', '120', '121', '122', '401', '403', '651', '652')),
    ('combustivel', 'Combustível/lubrificante para consumo', 'provisionar', ('653',)),
    ('imobilizado', 'Ativo imobilizado', 'provisionar', ('551', '406')),
    ('uso', 'Uso e consumo', 'provisionar', ('556', '407')),
    ('servico', 'Serviço/industrialização tomada', 'provisionar', ('933', '124', '125', '126')),
    ('energia', 'Energia elétrica', 'provisionar', ('251', '252', '253', '254', '255', '256', '257')),
    ('comunicacao', 'Comunicação', 'provisionar', ('301', '302', '303', '304', '305', '306')),
    ('frete', 'Frete/transporte', 'provisionar', ('351', '352', '353', '354', '355', '356', '360')),
    ('dev_venda', 'Devolução de venda', 'provisionar', ('201', '202', '203', '204', '410', '411', '553', '660', '661', '662')),
    ('comodato', 'Comodato (sem valor a pagar)', 'ignorar', ('908', '909')),
    ('bonificacao', 'Bonificação/brinde/amostra (sem valor a pagar)', 'ignorar', ('910', '911')),
    ('remessa', 'Remessa/retorno (sem valor a pagar)', 'ignorar', ('912', '913', '914', '915', '916', '920', '921', '923', '924', '925')),
    ('transferencia', 'Transferência entre estabelecimentos', 'ignorar', ('151', '152', '153', '154', '408', '409', '552', '557', '659')),
]
_NAT_S = [
    ('venda', 'Venda de mercadoria/produção', 'provisionar',
     ('101', '102', '103', '104', '105', '106', '109', '110', '111', '112', '113', '114', '115', '116', '117', '118', '119', '120',
      '122', '123', '124', '125', '401', '402', '403', '405', '651', '652', '653', '654', '655', '656', '667', '933')),
    ('dev_compra', 'Devolução de compra', 'provisionar',
     ('201', '202', '208', '209', '210', '410', '411', '412', '413', '553', '555', '556', '660', '661', '662')),
    ('cupom', 'NF de venda já registrada no cupom/NFC-e (não duplicar a receita)', 'ignorar', ('929',)),
    ('comodato', 'Comodato', 'ignorar', ('908', '909')),
    ('bonificacao', 'Bonificação/brinde/amostra', 'ignorar', ('910', '911')),
    ('remessa', 'Remessa/retorno', 'ignorar', ('912', '913', '914', '915', '916', '920', '921', '923', '924', '925')),
    ('transferencia', 'Transferência entre estabelecimentos', 'ignorar', ('151', '152', '155', '156', '408', '409', '552', '557', '659')),
]
_HIST = {
    'compra': 'COMPRA DE MERCADORIA', 'combustivel': 'AQUISICAO DE COMBUSTIVEL', 'imobilizado': 'AQUISICAO DE ATIVO IMOBILIZADO',
    'uso': 'AQUISICAO DE MATERIAL DE USO E CONSUMO', 'servico': 'SERVICO TOMADO', 'energia': 'CONSUMO DE ENERGIA ELETRICA',
    'comunicacao': 'SERVICO DE COMUNICACAO', 'frete': 'SERVICO DE FRETE', 'dev_venda': 'DEVOLUCAO DE VENDA',
    'venda': 'VENDA DE MERCADORIA', 'dev_compra': 'DEVOLUCAO DE COMPRA', 'cupom': 'VENDA ACOBERTADA POR CUPOM',
    'comodato': 'ENTRADA EM COMODATO', 'bonificacao': 'BONIFICACAO RECEBIDA', 'remessa': 'REMESSA/RETORNO',
    'transferencia': 'TRANSFERENCIA', 'outros': 'OPERACAO',
}


def natureza(cfop: str) -> dict:
    sai = cfop[:1] in '567'
    for chave, rotulo, acao, finais in (_NAT_S if sai else _NAT_E):
        if cfop[1:] in finais:
            break
    else:
        chave, rotulo, acao = 'outros', 'Outras operações: decida caso a caso', 'decidir'
    if chave == 'bonificacao' and sai:
        h = 'BONIFICACAO CONCEDIDA'
    elif chave == 'comodato' and sai:
        h = 'SAIDA EM COMODATO'
    else:
        h = _HIST[chave]
    # lado do participante: em entrada vai no crédito; em saída, no débito
    papel = 'cliente' if chave in ('venda', 'dev_venda') else 'fornecedor'
    return {'chave': chave, 'rotulo': rotulo, 'acao': acao, 'op': 'S' if sai else 'E', 'papel': papel,
            'historico': h + ' {periodo} CONF. {doc} {participante}'}


# ====================================================================== motor de lançamentos

def _competencia(iso):
    return f'{iso[5:7]}/{iso[0:4]}'


def _num_doc(x):
    try:
        return int(re.sub(r'\D', '', x) or 0)
    except ValueError:
        return 0


def _hist(modelo: str, docs: list, cfop: str, agrupar: str, data: str, lido: dict) -> str:
    rot = OrderedDict.fromkeys(MODELO.get(d['modelo'], 'DOC') for d in docs)
    tipo = ' / '.join(rot)
    if len(docs) == 1:
        d = docs[0]
        doc = f'{tipo} {d["numero"]}' + (f' SERIE {d["serie"]}' if d['serie'] and d['serie'] not in ('0', '000') else '')
    else:
        nums = sorted(_num_doc(d['numero']) for d in docs)
        doc = f'{len(docs)} {tipo} ({nums[0]} A {nums[-1]})'
    parts = list(OrderedDict.fromkeys(d['participante'] for d in docs))
    participante = ('- ' + parts[0]) if len(parts) == 1 and parts[0] else ('- DIVERSOS' if parts else '')
    periodo = '' if agrupar == 'nota' else (f'DO DIA {_dbr(data)}' if agrupar == 'dia' else f'REF. {_competencia(lido["fim"])}')
    h = modelo.replace('{doc}', doc).replace('{participante}', participante).replace('{periodo}', periodo)
    h = h.replace('{cfop}', cfop).replace('{competencia}', _competencia(lido['fim'])).replace('{data}', _dbr(data))
    if len(docs) > 1 and cfop not in h:
        h += f' - CFOP {cfop}'
    return re.sub(r'\s+', ' ', h).strip()


def _itens(lido):
    """Uma linha por documento e CFOP (o mesmo CFOP em mais de um C190, por CST, vira uma só)."""
    for n in lido['notas']:
        juntos = OrderedDict()
        for c in n['cfops']:
            j = juntos.setdefault(c['cfop'], {'cfop': c['cfop'], 'valor': Z, 'icms': Z, 'icms_st': Z, 'ipi': Z})
            for k in ('valor', 'icms', 'icms_st', 'ipi'):
                j[k] += c.get(k, Z)
        for c in juntos.values():
            yield n, c


def provisoes(lido: dict, regras: dict, cfg: dict, plano: dict | None = None, excecoes: dict | None = None) -> dict:
    plano = plano or {}
    excecoes = excecoes or {}
    analitica = lambda c: bool(c) and (not plano or (c in plano and plano[c].get('analytical')))
    pend, avisos = OrderedDict(), []
    part_map = {**(cfg.get('fornecedores') or {}), **(cfg.get('participantes') or {})}
    separar = bool(cfg.get('separar_impostos'))
    icms_saidas = bool(cfg.get('lancar_icms_saidas'))
    avisos.extend(lido.get('avisos') or [])
    usa_emissao = cfg.get('data') == 'emissao'
    fim = lido['fim']
    tot = {'E': {'notas': Z, 'ignorado': Z, 'provisionado': Z}, 'S': {'notas': Z, 'ignorado': Z, 'provisionado': Z}}
    grupos = OrderedDict()
    ignorados = []

    def p(chave, msg):
        pend.setdefault(chave, msg)

    def conta_part(n, nat):
        if n['cnpj'] and part_map.get(n['cnpj']):
            return part_map[n['cnpj']].strip()
        return (cfg.get('conta_clientes') if nat['papel'] == 'cliente' else cfg.get('conta_fornecedor') or '').strip()

    def junta(chave, lanc, doc):
        g = grupos.get(chave)
        if g is None:
            grupos[chave] = g = {**lanc, 'value': Z, 'docs': []}
        g['value'] += lanc['value']
        g['docs'].append(doc)

    for n, c in _itens(lido):
        cfop = c['cfop']
        nat = natureza(cfop)
        op = nat['op']
        tot[op]['notas'] += c['valor']
        rg = dict(regras.get(cfop) or {})
        ex = excecoes.get((nota_id(n), cfop))
        individual = bool(ex)
        if ex:
            rg = {**rg, **{k: v for k, v in ex.items() if v not in (None, '')}}
        acao = rg.get('acao')
        agrupar = 'nota' if individual else (rg.get('agrupar') or 'nota')
        data = (n['emissao'] if usa_emissao else n['data']) if agrupar != 'mes' else fim
        periodo = nota_id(n) if agrupar == 'nota' else (data if agrupar == 'dia' else 'mes')
        doc = {'numero': n['numero'], 'serie': n['serie'], 'modelo': n['modelo'], 'participante': n['participante'],
               'cnpj': n['cnpj'], 'chave': n['chave'], 'linha': n['linha'], 'id': nota_id(n), 'data': n['data']}
        # ICMS destacado na saída: entra na apuração qualquer que seja a regra da receita
        if op == 'S' and icms_saidas and c['icms']:
            d_ic, c_ic = (cfg.get('conta_icms_vendas') or '').strip(), (cfg.get('conta_icms_recolher') or '').strip()
            if not (analitica(d_ic) and analitica(c_ic)):
                p('icms', 'Informe as contas de ICMS s/ vendas e ICMS a recolher (analíticas) em "ICMS da apuração".')
            else:
                ag_ic = 'mes' if agrupar == 'mes' else agrupar
                junta(('ICMS', cfop, periodo, d_ic, c_ic),
                      {'date': data, 'debit': d_ic, 'credit': c_ic, 'cfop': cfop, 'tipo': 'ICMS', 'op': op, 'agrupar': ag_ic,
                       'modelo_hist': 'ICMS S/ VENDAS {periodo} CONF. {doc}', 'value': c['icms']}, doc)
        if acao == 'ignorar':
            tot[op]['ignorado'] += c['valor']
            ignorados.append({'doc': doc, 'cfop': cfop, 'valor': c['valor']})
            continue
        if acao != 'provisionar':
            p('cfop:' + cfop, f'CFOP {cfop}: defina a regra (provisionar ou não lançar).')
            continue
        conta_cfop = (rg.get('debito') if op == 'E' else rg.get('credito')) or ''
        conta_outro = (rg.get('credito') if op == 'E' else rg.get('debito')) or conta_part(n, nat)
        conta_cfop, conta_outro = conta_cfop.strip(), conta_outro.strip()
        if not analitica(conta_cfop):
            p('conta:' + cfop, f'CFOP {cfop}: conta {"de débito" if op == "E" else "de crédito"} '
                               f'{conta_cfop or "(vazia)"} não é analítica no plano da empresa.')
            continue
        if not analitica(conta_outro):
            p('part:' + (n['cnpj'] or nat['papel']) if conta_outro else 'padrao:' + nat['papel'],
              f'Conta de {nat["papel"]} {conta_outro} ({n["participante"]}) não é analítica no plano.' if conta_outro
              else f'Informe a conta padrão de {"clientes" if nat["papel"] == "cliente" else "fornecedores"} (Contas padrão).')
            continue
        deb, cred = (conta_cfop, conta_outro) if op == 'E' else (conta_outro, conta_cfop)
        imp = []
        if op == 'E' and separar and rg.get('recupera_icms') and c['icms']:
            imp.append(('conta_icms', c['icms'], 'ICMS'))
        if op == 'E' and separar and rg.get('recupera_ipi') and c['ipi']:
            imp.append(('conta_ipi', c['ipi'], 'IPI'))
        liquido = c['valor'] - sum((x[1] for x in imp), Z)
        modelo = (rg.get('historico') or '').strip() or nat['historico']
        tot[op]['provisionado'] += c['valor']
        if liquido:
            junta(('V', cfop, periodo, deb, cred), {'date': data, 'debit': deb, 'credit': cred, 'cfop': cfop, 'tipo': 'valor', 'op': op,
                                                    'agrupar': agrupar, 'modelo_hist': modelo, 'value': liquido}, doc)
        for k, v, nome in imp:
            conta = (cfg.get(k) or '').strip()
            if not analitica(conta):
                p(k, f'Informe a conta de {nome} a recuperar (analítica) em Contas padrão.')
                continue
            junta((nome, cfop, periodo, conta, cred), {'date': data, 'debit': conta, 'credit': cred, 'cfop': cfop, 'tipo': nome, 'op': op,
                                                      'agrupar': agrupar, 'modelo_hist': f'{nome} A RECUPERAR S/ ' + modelo, 'value': v}, doc)
    lancs = []
    for g in grupos.values():
        docs = g.pop('docs')
        g['history'] = _hist(g.pop('modelo_hist'), docs, g['cfop'], g['agrupar'], g['date'], lido)
        g['docs'] = [d['id'] for d in docs]
        g['qtd_docs'] = len(docs)
        if len(docs) == 1:
            d = docs[0]
            g.update(nota=d['numero'], serie=d['serie'], participante=d['participante'], cnpj=d['cnpj'], chave=d['chave'], linha_sped=d['linha'])
        else:
            g.update(nota='', serie='', participante='DIVERSOS', cnpj='', chave='', linha_sped='')
        lancs.append(g)
    lancs.sort(key=lambda l: (l['date'], l['op'], l['cfop'], l['tipo'] != 'valor'))
    # ---- ajustes da apuração (E111) e conferência do ICMS com o E110
    icms = {'destacado_saidas': sum((c['icms'] for n, c in _itens(lido) if natureza(c['cfop'])['op'] == 'S'), Z)}
    e110 = lido.get('e110')
    if e110:
        icms['e110_debitos'] = e110['tot_debitos']
        icms['e110_recolher'] = e110['icms_recolher']
        if icms['destacado_saidas'] != e110['tot_debitos']:
            avisos.append(f'ICMS destacado nas saídas lidas ({_br(icms["destacado_saidas"])}) difere do total de débitos do E110 '
                          f'({_br(e110["tot_debitos"])}): há documentos de saída em registros que esta ferramenta não lê.')
    if icms_saidas and e110:
        d_ic, c_ic = (cfg.get('conta_icms_vendas') or '').strip(), (cfg.get('conta_icms_recolher') or '').strip()
        contra = (cfg.get('conta_icms_ajustes') or '').strip() or d_ic
        liquido = sum((l['value'] for l in lancs if l['tipo'] == 'ICMS'), Z)
        for a in lido['e111']:
            util = a['codigo'][3:4] if len(a['codigo']) >= 4 else ''
            if a['codigo'][2:3] not in ('0', ''):
                avisos.append(f'Ajuste {a["codigo"]} não é do ICMS próprio: não lançado.')
                continue
            aumenta = util in ('0', '1', '5')
            if util not in ('0', '1', '2', '3', '4', '5') or not a['valor']:
                continue
            if not (analitica(d_ic) and analitica(c_ic) and analitica(contra)):
                p('icms', 'Informe as contas de ICMS s/ vendas e ICMS a recolher (analíticas) em "ICMS da apuração".')
                break
            deb, cred = (contra, c_ic) if aumenta else (c_ic, contra)
            desc = re.sub(r'\s+', ' ', a['descricao'] or 'AJUSTE').strip().upper()
            lancs.append({'date': fim, 'debit': deb, 'credit': cred, 'cfop': '', 'tipo': 'AJUSTE ICMS', 'op': 'A', 'agrupar': 'mes',
                          'value': a['valor'], 'history': f'{desc} - AJUSTE DA APURACAO DO ICMS REF. {_competencia(fim)} ({a["codigo"]})',
                          'docs': [], 'qtd_docs': 0, 'nota': '', 'serie': '', 'participante': '', 'cnpj': '', 'chave': '',
                          'linha_sped': a['linha']})
            liquido += a['valor'] if aumenta else -a['valor']
        icms['lancado_liquido'] = liquido
        extras = e110['aj_debitos'] or e110['aj_creditos'] or e110['tot_creditos'] or e110['sld_credor_ant'] or e110['tot_ded']
        if extras:
            avisos.append('A apuração tem créditos de entrada, saldo credor anterior, deduções ou ajustes por documento (C197): '
                          'a compensação não é gerada aqui; lance-a na contabilidade.')
        elif liquido != e110['icms_recolher'] and not pend:
            avisos.append(f'ICMS lançado ({_br(liquido)}) difere do ICMS a recolher do E110 ({_br(e110["icms_recolher"])}).')
    total = {op: {**t, 'confere': t['provisionado'] + t['ignorado'] == t['notas']} for op, t in tot.items()}
    return {'lancamentos': lancs, 'pendencias': list(pend.values()), 'avisos': avisos, 'ignorados': ignorados,
            'totais': {'entradas': total['E'], 'saidas': total['S'], 'icms': icms, 'lancado': sum((l['value'] for l in lancs), Z),
                       'confere': not pend and total['E']['confere'] and total['S']['confere']}}


def resumo(lido: dict, regras: dict, excecoes: dict | None = None) -> dict:
    excecoes = excecoes or {}
    por = OrderedDict()
    for n, c in _itens(lido):
        x = por.setdefault(c['cfop'], {'cfop': c['cfop'], 'docs': 0, 'valor': Z, 'icms': Z, 'ipi': Z, 'excecoes': 0})
        x['docs'] += 1; x['valor'] += c['valor']; x['icms'] += c['icms']; x['ipi'] += c['ipi']
        if (nota_id(n), c['cfop']) in excecoes:
            x['excecoes'] += 1
    cfops = []
    for k, x in sorted(por.items()):
        nat = natureza(k)
        rg = regras.get(k)
        cfops.append({**x, 'valor': _br(x['valor']), 'icms': _br(x['icms']), 'ipi': _br(x['ipi']), 'natureza': nat, 'regra': rg,
                      'estado': (rg or {}).get('acao') or 'pendente'})
    forn = OrderedDict()
    for n in lido['notas']:
        if not n['cnpj']:
            continue
        f = forn.setdefault(n['cnpj'], {'cnpj': n['cnpj'], 'nome': n['participante'], 'docs': 0, 'valor': Z, 'op': set()})
        f['docs'] += 1; f['valor'] += n['valor']; f['op'].add(n['op'])
    soma = lambda op: sum((n['valor'] for n in lido['notas'] if n['op'] == op), Z)
    e110 = lido.get('e110')
    return {'empresa': lido['nome'], 'cnpj': lido['cnpj'], 'inicio': lido['inicio'], 'fim': lido['fim'],
            'entradas': {'docs': sum(1 for n in lido['notas'] if n['op'] == 'E'), 'total': _br(soma('E'))},
            'saidas': {'docs': sum(1 for n in lido['notas'] if n['op'] == 'S'), 'total': _br(soma('S'))},
            'fora': [{'numero': n['numero'], 'participante': n['participante'], 'motivo': n['motivo'], 'op': n['op']} for n in lido['fora']],
            'cfops': cfops,
            'participantes': [{**f, 'valor': _br(f['valor']), 'op': ''.join(sorted(f['op']))} for f in sorted(forn.values(), key=lambda f: -f['valor'])],
            'apuracao': ({k: _br(v) for k, v in e110.items()} if e110 else None),
            'ajustes': [{'codigo': a['codigo'], 'descricao': a['descricao'], 'valor': _br(a['valor'])} for a in lido['e111']],
            'obrigacoes': [{'valor': _br(o['valor']), 'vencimento': o['vencimento'], 'receita': o['receita']} for o in lido['e116']],
            'hash': lido['hash']}


def documentos_do_cfop(lido, cfop, excecoes):
    out = []
    for n, c in _itens(lido):
        if c['cfop'] != cfop:
            continue
        ex = excecoes.get((nota_id(n), cfop))
        out.append({'id': nota_id(n), 'data': n['data'], 'emissao': n['emissao'], 'modelo': MODELO.get(n['modelo'], n['modelo']),
                    'numero': n['numero'], 'serie': n['serie'], 'participante': n['participante'], 'cnpj': n['cnpj'],
                    'valor': _br(c['valor']), 'icms': _br(c['icms']), 'ipi': _br(c['ipi']), 'excecao': ex, 'linha': n['linha'], 'diverge': n.get('diverge')})
    return out


# ====================================================================== Excel de conferência

def excel(lido: dict, prov: dict, plano: dict) -> bytes:
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = 'Lançamentos'
    ws.append(['Data', 'Débito', 'Conta débito', 'Crédito', 'Conta crédito', 'Valor', 'Histórico', 'Tipo', 'CFOP', 'Documentos',
               'Participante', 'CNPJ', 'Chave', 'Linha do SPED'])
    nome = lambda c: plano.get(c, {}).get('description', '')
    for l in prov['lancamentos']:
        ws.append([l['date'], l['debit'], nome(l['debit']), l['credit'], nome(l['credit']), float(l['value']), l['history'], l['tipo'],
                   l['cfop'], l['qtd_docs'], l['participante'], l['cnpj'], l['chave'], l['linha_sped']])
    ws2 = wb.create_sheet('Documentos do SPED')
    ws2.append(['Linha', 'Operação', 'Registro', 'Modelo', 'Número', 'Série', 'Emissão', 'Data usada', 'Participante', 'CNPJ', 'CFOP',
                'Valor CFOP', 'ICMS', 'IPI', 'Valor do documento', 'Chave'])
    for n, c in _itens(lido):
        ws2.append([n['linha'], 'Saída' if n['op'] == 'S' else 'Entrada', n['registro'], n['modelo'], n['numero'], n['serie'], n['emissao'],
                    n['data'], n['participante'], n['cnpj'], c['cfop'], float(c['valor']), float(c['icms']), float(c['ipi']),
                    float(n['valor']), n['chave']])
    ws3 = wb.create_sheet('Conferência')
    t = prov['totais']
    for op, rot in (('entradas', 'Entradas'), ('saidas', 'Saídas')):
        x = t[op]
        ws3.append([f'{rot}: documentos (soma dos CFOPs)', float(x['notas'])])
        ws3.append([f'{rot}: não lançado', float(x['ignorado'])])
        ws3.append([f'{rot}: provisionado', float(x['provisionado'])])
        ws3.append([f'{rot}: confere', 'SIM' if x['confere'] else 'NÃO'])
    for k, v in t['icms'].items():
        ws3.append([f'ICMS · {k}', float(v)])
    for p in prov['pendencias']:
        ws3.append(['Pendência', p])
    for a in prov['avisos']:
        ws3.append(['Aviso', a])
    for w in (ws, ws2, ws3):
        for c in w[1]:
            c.font = Font(bold=True)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


# ====================================================================== API

router = APIRouter(prefix='/api/v22')
CFG_PADRAO = {'conta_fornecedor': '', 'conta_clientes': '', 'fornecedores': {}, 'participantes': {}, 'separar_impostos': False,
              'conta_icms': '', 'conta_ipi': '', 'data': 'entrada', 'lancar_icms_saidas': False, 'conta_icms_vendas': '',
              'conta_icms_recolher': '', 'conta_icms_ajustes': ''}


def _agora():
    return datetime.now(timezone.utc).isoformat()


def _tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_regras_v327 (company_id TEXT NOT NULL, cfop TEXT NOT NULL, regra_json TEXT NOT NULL, '
               'em TEXT NOT NULL, PRIMARY KEY(company_id,cfop))')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_cfg_v327 (company_id TEXT PRIMARY KEY, cfg_json TEXT NOT NULL, em TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_arquivos_v327 (company_id TEXT NOT NULL, sha TEXT NOT NULL, nome TEXT NOT NULL, '
               'inicio TEXT, fim TEXT, notas INTEGER, total TEXT, em TEXT NOT NULL, PRIMARY KEY(company_id,sha))')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_audit_v327 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, sha TEXT NOT NULL, '
               'acao TEXT NOT NULL, detalhe_json TEXT NOT NULL, em TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_excecoes_v328 (company_id TEXT NOT NULL, nota TEXT NOT NULL, cfop TEXT NOT NULL, '
               'excecao_json TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id,nota,cfop))')


def _regras(db, cid):
    return {c: json.loads(j) for c, j in db.execute('SELECT cfop,regra_json FROM sped_prov_regras_v327 WHERE company_id=?', (cid,))}


def _excecoes(db, cid):
    return {(n, c): json.loads(j) for n, c, j in db.execute('SELECT nota,cfop,excecao_json FROM sped_prov_excecoes_v328 WHERE company_id=?', (cid,))}


def _cfg(db, cid):
    r = db.execute('SELECT cfg_json FROM sped_prov_cfg_v327 WHERE company_id=?', (cid,)).fetchone()
    return {**CFG_PADRAO, **(json.loads(r[0]) if r else {})}


def _pasta(cid):
    from hub_api import STORE
    p = STORE / 'sped_provisao' / cid
    p.mkdir(parents=True, exist_ok=True)
    return p


_CACHE = OrderedDict()


def _carregar(cid, sha):
    if not re.fullmatch(r'[0-9a-f]{64}', sha):
        raise HTTPException(422, 'Arquivo inválido')
    f = _pasta(cid) / (sha + '.txt')
    if not f.exists():
        raise HTTPException(404, 'SPED não encontrado nesta empresa')
    k = (cid, sha)
    if k not in _CACHE:
        _CACHE[k] = ler(f.read_bytes(), aceitar=True)   # só fica gravado o SPED que o usuário aceitou
        while len(_CACHE) > 3:
            _CACHE.popitem(last=False)
    return _CACHE[k]


def _contexto(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only, company_record
    _local(req, gravar)
    return only(company_id), _db, company_record


def _conta(v):
    return str(v or '').strip()[:20]


@router.post('/company/{company_id}/sped-provisao/ler')
async def rota_ler(company_id: str, req: Request, file: UploadFile, aceitar: str = ''):
    cid, _db, company_record = _contexto(req, company_id, True)
    raw = await file.read()
    if len(raw) > 80 * 1024 * 1024:
        raise HTTPException(413, 'SPED acima de 80 MB')
    from starlette.concurrency import run_in_threadpool
    try:
        lido = await run_in_threadpool(ler, raw, aceitar in ('1', 'true', 'sim'))
    except SpedDivergente as e:
        raise HTTPException(409, {'confirmar': True, 'itens': e.itens,
                                  'mensagem': f'{len(e.itens)} nota(s) do SPED têm CFOPs/itens que não somam o valor do documento '
                                              '(escrituração incompleta no próprio arquivo).'})
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:
        _tabelas(db)
        cnpj_emp = re.sub(r'\D', '', company_record(db, cid)[0])
        if lido['cnpj'] != cnpj_emp:
            raise HTTPException(409, f'O SPED é do CNPJ {lido["cnpj"]} ({lido["nome"]}) e a empresa aberta é {cnpj_emp}: nada foi importado.')
        (_pasta(cid) / (lido['hash'] + '.txt')).write_bytes(raw)
        ent = [n for n in lido['notas'] if n['op'] == 'E']
        tot = _br(sum((n['valor'] for n in ent), Z))
        db.execute('INSERT OR REPLACE INTO sped_prov_arquivos_v327 VALUES (?,?,?,?,?,?,?,?)',
                   (cid, lido['hash'], (file.filename or 'sped.txt')[:200], lido['inicio'], lido['fim'], len(lido['notas']), tot, _agora()))
        _CACHE[(cid, lido['hash'])] = lido
        return resumo(lido, _regras(db, cid), _excecoes(db, cid))


@router.get('/company/{company_id}/sped-provisao')
def rota_lista(company_id: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    from hub_motor_v109 import _plan
    with _db() as db:
        _tabelas(db)
        arqs = [dict(zip(('sha', 'nome', 'inicio', 'fim', 'notas', 'total', 'em'), r)) for r in db.execute(
            'SELECT sha,nome,inicio,fim,notas,total,em FROM sped_prov_arquivos_v327 WHERE company_id=? ORDER BY inicio DESC, em DESC', (cid,))]
        plano = _plan(db, cid)
        return {'arquivos': arqs, 'regras': _regras(db, cid), 'cfg': _cfg(db, cid),
                'contas': [{'code': k, 'class_code': v.get('class_code') or '', 'description': v['description']}
                           for k, v in plano.items() if v.get('analytical')]}


@router.get('/company/{company_id}/sped-provisao/{sha}')
def rota_resumo(company_id: str, sha: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    lido = _carregar(cid, sha)
    with _db() as db:
        _tabelas(db)
        return resumo(lido, _regras(db, cid), _excecoes(db, cid))


@router.post('/company/{company_id}/sped-provisao/regras')
async def rota_regras(company_id: str, req: Request):
    cid, _db, _ = _contexto(req, company_id, True)
    obj = await req.json()
    with _db() as db:
        _tabelas(db)
        for cfop, rg in (obj.get('regras') or {}).items():
            if not re.fullmatch(r'[1-35-7]\d{3}', str(cfop)):
                raise HTTPException(422, f'CFOP inválido: {cfop}')
            if rg is None:
                db.execute('DELETE FROM sped_prov_regras_v327 WHERE company_id=? AND cfop=?', (cid, cfop))
                continue
            if rg.get('acao') not in ('provisionar', 'ignorar'):
                raise HTTPException(422, f'CFOP {cfop}: ação deve ser provisionar ou não lançar')
            limpo = {'acao': rg['acao'], 'debito': _conta(rg.get('debito')), 'credito': _conta(rg.get('credito')),
                     'agrupar': rg.get('agrupar') if rg.get('agrupar') in ('nota', 'dia', 'mes') else 'nota',
                     'historico': re.sub(r'\s+', ' ', str(rg.get('historico') or '')).strip()[:300],
                     'recupera_icms': bool(rg.get('recupera_icms')), 'recupera_ipi': bool(rg.get('recupera_ipi'))}
            db.execute('INSERT OR REPLACE INTO sped_prov_regras_v327 VALUES (?,?,?,?)', (cid, cfop, json.dumps(limpo), _agora()))
        if 'cfg' in obj:
            c = {**_cfg(db, cid), **(obj['cfg'] or {})}
            mapa = lambda m: {re.sub(r'\D', '', k): _conta(v) for k, v in (m or {}).items() if _conta(v)}
            cfg = {'conta_fornecedor': _conta(c.get('conta_fornecedor')), 'conta_clientes': _conta(c.get('conta_clientes')),
                   'fornecedores': {}, 'participantes': {**mapa(c.get('fornecedores')), **mapa(c.get('participantes'))},
                   'separar_impostos': bool(c.get('separar_impostos')), 'conta_icms': _conta(c.get('conta_icms')),
                   'conta_ipi': _conta(c.get('conta_ipi')), 'data': 'emissao' if c.get('data') == 'emissao' else 'entrada',
                   'lancar_icms_saidas': bool(c.get('lancar_icms_saidas')), 'conta_icms_vendas': _conta(c.get('conta_icms_vendas')),
                   'conta_icms_recolher': _conta(c.get('conta_icms_recolher')), 'conta_icms_ajustes': _conta(c.get('conta_icms_ajustes'))}
            db.execute('INSERT OR REPLACE INTO sped_prov_cfg_v327 VALUES (?,?,?)', (cid, json.dumps(cfg), _agora()))
        return {'regras': _regras(db, cid), 'cfg': _cfg(db, cid)}


@router.post('/company/{company_id}/sped-provisao/excecao')
async def rota_excecao(company_id: str, req: Request):
    """Exceção de um documento num CFOP: outras contas ou não lançar. Lançado sozinho (fora do agrupamento)."""
    cid, _db, _ = _contexto(req, company_id, True)
    obj = await req.json()
    nota, cfop = str(obj.get('nota') or '')[:120], str(obj.get('cfop') or '')
    if not nota or not re.fullmatch(r'[1-35-7]\d{3}', cfop):
        raise HTTPException(422, 'Documento ou CFOP inválido')
    with _db() as db:
        _tabelas(db)
        acao = obj.get('acao')
        if acao in (None, ''):
            db.execute('DELETE FROM sped_prov_excecoes_v328 WHERE company_id=? AND nota=? AND cfop=?', (cid, nota, cfop))
        elif acao in ('provisionar', 'ignorar'):
            ex = {'acao': acao, 'debito': _conta(obj.get('debito')), 'credito': _conta(obj.get('credito')),
                  'historico': re.sub(r'\s+', ' ', str(obj.get('historico') or '')).strip()[:300]}
            db.execute('INSERT OR REPLACE INTO sped_prov_excecoes_v328 VALUES (?,?,?,?,?)', (cid, nota, cfop, json.dumps(ex), _agora()))
        else:
            raise HTTPException(422, 'Ação deve ser provisionar ou não lançar')
        return {'ok': True}


_PCACHE = OrderedDict()


def _prov(cid, sha, _db):
    """Provisões do SPED com as regras atuais. v3.0.31: o resultado fica guardado enquanto regras, contas padrão,
    exceções e plano não mudam (a chave é o conteúdo deles), então clicar de um CFOP para outro não recalcula o mês."""
    from hub_motor_v109 import _plan
    lido = _carregar(cid, sha)
    with _db() as db:
        _tabelas(db)
        plano = _plan(db, cid)
        ex = _excecoes(db, cid)
        regras, cfg = _regras(db, cid), _cfg(db, cid)
    chave = hashlib.sha256(json.dumps([cid, sha, regras, cfg, sorted([list(k), v] for k, v in ex.items()),
                                       sorted((k, bool(v.get('analytical'))) for k, v in plano.items())],
                                      sort_keys=True, default=str).encode()).hexdigest()
    prov = _PCACHE.get(chave)
    if prov is None:
        prov = provisoes(lido, regras, cfg, plano, ex)
        _PCACHE[chave] = prov
        while len(_PCACHE) > 6:
            _PCACHE.popitem(last=False)
    return lido, prov, plano, ex


def _fmt_lanc(l, plano):
    return {**{k: v for k, v in l.items() if k != 'docs'}, 'value': _br(l['value']),
            'debit_name': plano.get(l['debit'], {}).get('description', ''), 'credit_name': plano.get(l['credit'], {}).get('description', '')}


def _fmt_tot(t):
    f = lambda d: {k: (_br(v) if isinstance(v, Decimal) else v) for k, v in d.items()}
    return {'entradas': f(t['entradas']), 'saidas': f(t['saidas']), 'icms': f(t['icms']), 'lancado': _br(t['lancado']), 'confere': t['confere']}


@router.get('/company/{company_id}/sped-provisao/{sha}/previa')
def rota_previa(company_id: str, sha: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    lido, prov, plano, _ = _prov(cid, sha, _db)
    pend = list(prov['pendencias'])
    if not plano:
        pend.insert(0, 'Importe o plano de contas da empresa antes de gerar as provisões.')
    return {'pendencias': pend, 'avisos': prov['avisos'], 'confere': prov['totais']['confere'] and bool(plano),
            'totais': _fmt_tot(prov['totais']), 'quantidade': len(prov['lancamentos']),
            'por_tipo': {t: sum(1 for l in prov['lancamentos'] if l['tipo'] == t) for t in OrderedDict.fromkeys(l['tipo'] for l in prov['lancamentos'])}}


@router.get('/company/{company_id}/sped-provisao/{sha}/cfop/{cfop}')
def rota_cfop(company_id: str, sha: str, cfop: str, req: Request):
    """Documentos do CFOP e os lançamentos que ele gera (como no Conciliador: clicou, vê embaixo)."""
    cid, _db, _ = _contexto(req, company_id)
    if not re.fullmatch(r'[1-35-7]\d{3}|ICMS', cfop):
        raise HTTPException(422, 'CFOP inválido')
    lido, prov, plano, ex = _prov(cid, sha, _db)
    if cfop == 'ICMS':
        ls = [l for l in prov['lancamentos'] if l['tipo'] in ('ICMS', 'AJUSTE ICMS')]
        return {'documentos': [], 'lancamentos': [_fmt_lanc(l, plano) for l in ls[:1000]], 'total_lancamentos': len(ls)}
    ls = [l for l in prov['lancamentos'] if l['cfop'] == cfop]
    docs = documentos_do_cfop(lido, cfop, ex)
    return {'documentos': docs[:2000], 'total_documentos': len(docs), 'lancamentos': [_fmt_lanc(l, plano) for l in ls[:1000]],
            'total_lancamentos': len(ls), 'valor_lancado': _br(sum((l['value'] for l in ls), Z))}


@router.get('/company/{company_id}/sped-provisao/{sha}/conferencia.xlsx')
def rota_xlsx(company_id: str, sha: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    lido, prov, plano, _ = _prov(cid, sha, _db)
    nome = f'provisoes_sped_{lido["inicio"][:7]}.xlsx'
    return Response(excel(lido, prov, plano), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"'})


@router.get('/company/{company_id}/sped-provisao/{sha}/dominio.txt')
def rota_txt(company_id: str, sha: str, req: Request, usuario: str = ''):
    cid, _db, company_record = _contexto(req, company_id)
    lido, prov, plano, _ = _prov(cid, sha, _db)
    if not plano:
        raise HTTPException(409, 'Importe o plano de contas da empresa antes de gerar as provisões.')
    if not prov['totais']['confere']:
        raise HTTPException(409, 'Há pendências; resolva antes de gerar o arquivo: ' + ' | '.join(prov['pendencias'][:3]))
    if not prov['lancamentos']:
        raise HTTPException(409, 'Nenhuma provisão a lançar neste SPED.')
    from export_dominio_txt import gerar
    from hub_motor_v109 import _export_settings, _usuario_dominio, _chave_usuario, _schema
    with _db() as db:
        _schema(db)
        cfg = _export_settings(db, cid)
        if not cfg.get('dominio_company_code'):
            raise HTTPException(409, 'Informe o código da empresa no sistema contábil (Conciliação › Configuração da exportação).')
        if usuario:
            cfg['usuario'] = _usuario_dominio(usuario)
    lancs = [{'date': l['date'], 'debit': l['debit'], 'credit': l['credit'], 'value': str(l['value']), 'history': l['history']}
             for l in prov['lancamentos']]
    contas = {k for k, v in plano.items() if v.get('analytical')}
    datas = sorted(l['date'] for l in lancs)
    try:
        body, info = gerar(cfg['dominio_company_code'], lido['cnpj'], datas[0], datas[-1], lancs, contas,
                           controle_cabecalho=cfg['controle_cabecalho'], usuario=cfg['usuario'],
                           complemento_02=cfg['complemento_02'], sequencia=cfg['sequencia'], bom=cfg['bom'])
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:
        _tabelas(db)
        _, quem = _chave_usuario(req)
        db.execute('INSERT INTO sped_prov_audit_v327 VALUES (?,?,?,?,?,?)', (secrets.token_urlsafe(12), cid, sha, 'EXPORTADO_DOMINIO', json.dumps(
            {'lancamentos': info['lancamentos'], 'total': _br(prov['totais']['lancado']), 'usuario_dominio': cfg['usuario'], 'por': quem}), _agora()))
    return Response(body, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="provisoes_sped_{lido["inicio"][:7]}_dominio.txt"',
                             'X-DMF-Lancamentos': str(info['lancamentos'])})


# v3.0.36: o SPED já importado nas Provisões alimenta o conciliador com clientes e fornecedores.
#   Só nome do participante e número da nota (o que Partes usa); nenhum valor do SPED vira lançamento aqui.
def partes_do_sped(db, cid, inicio='', fim=''):
    """Notas do SPED da empresa no formato de motor_fiscal_v109: (clientes, fornecedores, arquivos usados).
    Usa os SPEDs cujo período toca a janela [inicio-6 meses, fim]; sem janela, todos."""
    try:
        arqs = db.execute('SELECT sha,inicio,fim FROM sped_prov_arquivos_v327 WHERE company_id=?', (cid,)).fetchall()
    except Exception:
        return [], [], 0
    ini = str(inicio or '')[:10]
    lim = ''
    if len(ini) == 10:
        a, m = int(ini[:4]), int(ini[5:7]) - 6
        a, m = (a - 1, m + 12) if m < 1 else (a, m)
        lim = f'{a:04d}-{m:02d}-01'
    fim = str(fim or '')[:10]
    cli, forn, usados = [], [], 0
    for sha, a_ini, a_fim in arqs:
        if lim and a_fim and str(a_fim) < lim:
            continue
        if fim and a_ini and str(a_ini) > fim:
            continue
        try:
            lido = _carregar(cid, sha)
        except Exception:
            continue
        usados += 1
        proprio = re.sub(r'\D', '', lido.get('cnpj') or '')
        for n in lido.get('notas') or []:
            nome = str(n.get('participante') or '').strip()
            if not nome or nome == 'CONSUMIDOR FINAL' or (proprio and re.sub(r'\D', '', n.get('cnpj') or '') == proprio):
                continue
            nota = {'data': n.get('data'), 'numero': n.get('numero'), 'serie': n.get('serie'), 'parte_nome': nome,
                    'parte_doc': re.sub(r'\D', '', n.get('cnpj') or ''),
                    'parte_codigo': n.get('cod_part'), 'valor': str(n.get('valor') or ''), 'valor_liquido': None,
                    'cfop': ','.join(str(c.get('cfop', '')) for c in (n.get('cfops') or []))[:40], 'zerada': False, 'origem': 'SPED'}
            (cli if n.get('op') == 'S' else forn).append(nota)
    return cli, forn, usados


# ====================================================================== v3.0.116: busca em todos os SPEDs importados
_IDX: dict = {}       # (cid, sha) -> notas resumidas (montado uma vez por processo)


def _sem_acento(s):
    import unicodedata
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()


def _indice(cid, sha):
    k = (cid, sha)
    if k not in _IDX:
        lido = _carregar(cid, sha)
        _IDX[k] = [{'data': n['data'], 'emissao': n['emissao'], 'numero': n['numero'], 'serie': n['serie'], 'modelo': n['modelo'],
                    'participante': n['participante'], 'cnpj': n['cnpj'], 'op': n['op'], 'valor': n['valor'], 'chave': n.get('chave') or '',
                    'linha': n['linha'], 'cfops': [(c['cfop'], c['valor']) for c in n['cfops']], 'busca': _sem_acento(n['participante'])}
                   for n in lido['notas']]
    return _IDX[k]


def _valor_busca(q):
    """'1.882,70', '1882,70', 'R$ 1882.70' → Decimal; '1882' → (Decimal, inteiro=True)."""
    t = re.sub(r'(?i)r\$|\s', '', q)
    if not re.fullmatch(r'\d{1,3}(\.\d{3})*(,\d{1,2})?|\d+([.,]\d{1,2})?', t):
        return None, False
    inteiro = not re.search(r'[.,]\d{1,2}$', t)
    if re.fullmatch(r'\d{1,3}(\.\d{3})+', t):           # 1.882 = mil oitocentos e oitenta e dois
        t = t.replace('.', '')
    t = t.replace('.', '').replace(',', '.') if ',' in t else t
    try:
        return Decimal(t), inteiro
    except Exception:
        return None, False


@router.get('/company/{company_id}/sped-provisao-busca')
def rota_busca(company_id: str, req: Request, q: str = ''):
    """Procura notas em TODOS os SPEDs importados da empresa, por valor (total da nota ou de um CFOP), número, participante,
    CNPJ ou chave. Só leitura."""
    cid, _db, _ = _contexto(req, company_id)
    q = (q or '').strip()[:80]
    if len(q) < 2:
        return {'q': q, 'resultados': [], 'total': 0}
    v, inteiro = _valor_busca(q)
    texto = _sem_acento(q)
    dig = re.sub(r'\D', '', q)
    with _db() as db:
        _tabelas(db)
        arqs = db.execute('SELECT sha,nome,inicio,fim FROM sped_prov_arquivos_v327 WHERE company_id=? ORDER BY inicio DESC, em DESC', (cid,)).fetchall()
    out, vistos = [], set()
    for sha, nome, ini, fim in arqs:
        if (ini, fim) in vistos:          # mesmo período importado de novo: vale o mais recente
            continue
        vistos.add((ini, fim))
        try:
            notas = _indice(cid, sha)
        except HTTPException:
            continue
        for n in notas:
            motivo = ''
            if v is not None:
                iguais = (lambda x: int(x) == int(v)) if inteiro else (lambda x: x == v)
                if iguais(n['valor']):
                    motivo = 'valor da nota'
                else:
                    cf = next((c for c, x in n['cfops'] if iguais(x)), None)
                    if cf:
                        motivo = f'valor do CFOP {cf}'
            if not motivo and dig and (n['numero'].lstrip('0') == dig.lstrip('0') and dig.lstrip('0')):
                motivo = 'número'
            if not motivo and not v and len(texto) >= 3 and texto in n['busca']:
                motivo = 'participante'
            if not motivo and len(dig) >= 6 and (dig in re.sub(r'\D', '', n['cnpj']) or dig in n['chave']):
                motivo = 'CNPJ' if dig in re.sub(r'\D', '', n['cnpj']) else 'chave'
            if motivo:
                cf_val = [c for c, x in n['cfops'] if (v is not None and ((int(x) == int(v)) if inteiro else x == v))]
                out.append({'sha': sha, 'arquivo': nome, 'periodo': (ini or '')[:7], 'data': n['data'], 'emissao': n['emissao'],
                            'numero': n['numero'], 'serie': n['serie'], 'modelo': MODELO.get(n['modelo'], n['modelo']), 'op': n['op'],
                            'participante': n['participante'], 'cnpj': n['cnpj'], 'valor': _br(n['valor']), 'motivo': motivo,
                            'cfop': (cf_val or [c for c, _ in n['cfops']] or [''])[0], 'cfops': [c for c, _ in n['cfops']], 'linha': n['linha']})
    out.sort(key=lambda r: r['data'] or '', reverse=True)
    return {'q': q, 'resultados': out[:300], 'total': len(out), 'arquivos': len(vistos)}
