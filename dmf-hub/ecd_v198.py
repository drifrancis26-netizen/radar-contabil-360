"""v1.9.8 — Auditoria da ECD (Escrituração Contábil Digital, leiaute 9) antes do programa oficial (PGE).

Lê o TXT da ECD exportado pelo sistema contábil (ou por qualquer sistema), confere as regras do leiaute que dá para provar só
com o arquivo e cruza com o que o Saldovera já tem da empresa (Balancete importado, extratos). Cada apontamento diz
o que é, onde está (registro, linha do arquivo, conta, lançamento, período), a evidência (os números) e como investigar.

Três classes, nunca misturadas:
- erro: o arquivo viola uma regra do leiaute que o PGE trata como erro e a prova está no próprio arquivo;
- alerta: aviso do PGE, ou ponto contábil que costuma virar problema (natureza invertida, resultado não encerrado,
  diferença com o Balancete/extrato do Saldovera) — precisa de revisão, não é erro certo;
- nao_verificado: depende de tabela ou serviço externo (plano referencial da RFB, Junta Comercial, certificado,
  hash da escrituração substituída, versão do PGE). O Saldovera diz o que não conferiu.

Nada é alterado: o arquivo original fica guardado como veio e nenhum valor é ajustado. Passar aqui não garante que o
PGE não aponte nada: a validação oficial continua necessária.

Referências (rótulos REGRA_* do Manual de Orientação do Leiaute 9 da ECD, ADE Cofis; leiaute 9.00):
0000, I010, I030, I050/I051/I052, I150/I155, I200/I250, I350/I355, J005/J100/J150, J900/J930, 9900/9999.
"""
from __future__ import annotations

from texto_pt import plur
import hashlib
import json
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

import hub_api
from hub_api import _db, _local

router = APIRouter(prefix='/api/v20')
Z = Decimal('0')
TOL = Decimal('0.005')
MAX_BYTES = 400 * 1024 * 1024
LEIAUTE_ATUAL = '9.00'
LIMITE_EXEMPLOS = 12

REGISTROS = {
    '0000', '0001', '0007', '0020', '0035', '0150', '0180', '0990',
    'C001', 'C040', 'C050', 'C051', 'C052', 'C150', 'C155', 'C600', 'C650', 'C990',
    'I001', 'I010', 'I012', 'I015', 'I020', 'I030', 'I050', 'I051', 'I052', 'I053', 'I075', 'I100', 'I150', 'I155', 'I157',
    'I200', 'I250', 'I300', 'I310', 'I350', 'I355', 'I500', 'I510', 'I550', 'I555', 'I990',
    'J001', 'J005', 'J100', 'J150', 'J210', 'J215', 'J800', 'J801', 'J900', 'J930', 'J932', 'J935', 'J990',
    'K001', 'K030', 'K100', 'K110', 'K115', 'K200', 'K210', 'K300', 'K310', 'K315', 'K990',
    '9001', '9900', '9990', '9999'}
NATUREZAS = {'01': 'Ativo', '02': 'Passivo', '03': 'Patrimônio líquido', '04': 'Resultado', '05': 'Compensação', '09': 'Outras'}


# ------------------------------------------------------------------ utilidades

def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _num(s):
    s = (s or '').strip()
    if not s:
        return None
    if not re.fullmatch(r'-?\d+(,\d{1,2})?', s):
        raise ValueError(s)
    return Decimal(s.replace(',', '.'))


def _dt(s):
    s = (s or '').strip()
    if not re.fullmatch(r'\d{8}', s):
        return None
    try:
        return date(int(s[4:]), int(s[2:4]), int(s[:2]))
    except ValueError:
        return None


def _br(v):
    if v is None:
        return '—'
    q = Decimal(v).quantize(Decimal('0.01'))
    return ('-' if q < 0 else '') + f'{abs(q):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _dc(v):
    """Valor com sinal (D +, C −) → '1.234,56 D'."""
    if v is None:
        return '—'
    return f'{_br(abs(v))} {"D" if v >= 0 else "C"}'


def _fmt_data(d):
    return d.strftime('%d/%m/%Y') if d else '—'


def _cnpj_ok(c):
    d = re.sub(r'\D', '', c or '')
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for n, pesos in ((12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]), (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])):
        r = sum(int(a) * b for a, b in zip(d[:n], pesos)) % 11
        if int(d[n]) != (0 if r < 2 else 11 - r):
            return False
    return True


def _cpf_ok(c):
    d = re.sub(r'\D', '', c or '')
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        r = sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10 % 11
        if r % 10 != int(d[n]):
            return False
    return True


class Achados:
    def __init__(self):
        self.lista = []
        self._idx = {}

    def add(self, gravidade, codigo, titulo, *, regra='', onde='', evidencia='', investigar='', corrigir='', linha=None, conta='', lancamento='', periodo='', chave=None):
        """Agrupa repetições da mesma ocorrência (mesma chave): guarda a contagem e os primeiros exemplos."""
        k = chave or (codigo, titulo)
        ex = {'linha': linha, 'conta': conta, 'lancamento': lancamento, 'periodo': periodo, 'onde': onde, 'evidencia': evidencia}
        if k in self._idx:
            a = self._idx[k]
            a['ocorrencias'] += 1
            if len(a['exemplos']) < LIMITE_EXEMPLOS:
                a['exemplos'].append(ex)
            return a
        a = {'gravidade': gravidade, 'codigo': codigo, 'regra': regra, 'titulo': titulo, 'investigar': investigar, 'corrigir': corrigir,
             'ocorrencias': 1, 'exemplos': [ex]}
        self._idx[k] = a
        self.lista.append(a)
        return a


# ------------------------------------------------------------------ leitura

def ler(raw: bytes):
    """Lê o TXT linha a linha e monta a estrutura mínima para as conferências."""
    try:
        texto = raw.decode('utf-8')
    except UnicodeDecodeError:
        texto = raw.decode('latin-1')
    E = {'linhas': 0, 'r0000': None, 'i010': None, 'i030': None, 'j900': None, 'contagem': defaultdict(int), 'linhas_bloco': defaultdict(int),
         'r9900': {}, 'r9999': None, 'r990': {}, 'contas': {}, 'contas_dup': [], 'i051': [], 'i052': [], 'i075': set(), 'i100': set(), 'p0150': set(),
         'periodos': [], 'lanc': {}, 'lanc_dup': [], 'partidas_ruins': [], 'part_por_conta': defaultdict(lambda: [Z, Z]), 'i350': [], 'j005': [],
         'j930': [], 'formato': [], 'desconhecidos': [], 'campos_ruins': [], 'c050': False, 'enc': defaultdict(lambda: Z)}
    conta_atual = None
    per_atual = None
    lanc_atual = None
    i350_atual = None
    j_atual = None
    for n, ln in enumerate(texto.splitlines(), 1):
        if not ln.strip():
            E['formato'].append((n, 'linha vazia'))
            continue
        E['linhas'] += 1
        if not (ln.startswith('|') and ln.endswith('|')):
            E['formato'].append((n, ln[:60]))
            continue
        f = ln.split('|')[1:-1]
        reg = f[0] if f else ''
        if reg not in REGISTROS:
            E['desconhecidos'].append((n, reg))
            continue
        E['contagem'][reg] += 1
        E['linhas_bloco'][reg[0]] += 1
        g = lambda i: f[i].strip() if i < len(f) else ''

        def num(i, campo):
            try:
                return _num(g(i))
            except ValueError:
                E['campos_ruins'].append((n, reg, campo, g(i)))
                return None
        if reg == '0000':
            E['r0000'] = {'linha': n, 'dt_ini': _dt(g(2)), 'dt_fin': _dt(g(3)), 'nome': g(4), 'cnpj': g(5), 'uf': g(6), 'ind_fin_esc': g(13),
                          'cod_hash_sub': g(14), 'ident_mf': g(18), 'cod_plan_ref': g(22), 'ind_centralizada': g(20), 'ind_mudanc_pc': g(21), 'campos': len(f)}
        elif reg == 'I010':
            E['i010'] = {'linha': n, 'ind_esc': g(1), 'cod_ver': g(2)}
        elif reg == 'I030':
            E['i030'] = {'linha': n, 'num_ord': g(2), 'qtd_lin': g(4), 'nome': g(5), 'nire': g(6), 'cnpj': g(7)}
        elif reg == 'J900':
            E['j900'] = {'linha': n, 'num_ord': g(2), 'nome': g(4), 'qtd_lin': g(5), 'dt_ini': _dt(g(6)), 'dt_fin': _dt(g(7))}
        elif reg == '9900':
            E['r9900'][g(1)] = (n, g(2))
        elif reg == '9999':
            E['r9999'] = (n, g(1))
        elif reg.endswith('990') and reg != '9990' or reg == '9990':
            E['r990'][reg[0]] = (n, g(1))
        elif reg in ('C050', 'C150', 'C155'):
            E['c050'] = True
        elif reg == '0150':
            E['p0150'].add(g(1))
        elif reg == 'I075':
            E['i075'].add(g(1))
        elif reg == 'I100':
            E['i100'].add(g(2))
        elif reg == 'I050':
            cod = g(5)
            try:
                nivel = int(g(4))
            except ValueError:
                nivel = None
            c = {'linha': n, 'dt_alt': _dt(g(1)), 'nat': g(2), 'ind': g(3), 'nivel': nivel, 'cod': cod, 'sup': g(6), 'nome': g(7), 'ref': [], 'agl': []}
            if cod in E['contas']:
                E['contas_dup'].append((n, cod))
            else:
                E['contas'][cod] = c
            conta_atual = c
        elif reg == 'I051':
            E['i051'].append((n, conta_atual['cod'] if conta_atual else None, g(2)))
            if conta_atual:
                conta_atual['ref'].append(g(2))
        elif reg == 'I052':
            E['i052'].append((n, conta_atual['cod'] if conta_atual else None, g(2)))
            if conta_atual:
                conta_atual['agl'].append(g(2))
        elif reg == 'I150':
            per_atual = {'linha': n, 'ini': _dt(g(1)), 'fin': _dt(g(2)), 'saldos': {}, 'dup': []}
            E['periodos'].append(per_atual)
        elif reg == 'I155' and per_atual is not None:
            k = (g(1), g(2))
            s = {'linha': n, 'ini': num(3, 'VL_SLD_INI'), 'dc_ini': g(4), 'deb': num(5, 'VL_DEB'), 'cred': num(6, 'VL_CRED'), 'fin': num(7, 'VL_SLD_FIN'), 'dc_fin': g(8)}
            if k in per_atual['saldos']:
                per_atual['dup'].append((n, k))
            else:
                per_atual['saldos'][k] = s
        elif reg == 'I200':
            num_l = g(1)
            lanc_atual = {'linha': n, 'num': num_l, 'dt': _dt(g(2)), 'dt_txt': g(2), 'vl': num(3, 'VL_LCTO'), 'ind': g(4), 'dt_ext': g(5), 'deb': Z, 'cred': Z,
                          'nd': 0, 'nc': 0, 'contas_d': set(), 'contas_c': set(), 'sem_hist': 0, 'partidas': 0}
            if num_l in E['lanc']:
                E['lanc_dup'].append((n, num_l, E['lanc'][num_l]['linha']))
                num_l = f'{num_l}#{n}'
            E['lanc'][num_l] = lanc_atual
        elif reg == 'I250' and lanc_atual is not None:
            cta, ccus, vl, ind = g(1), g(2), num(3, 'VL_DC'), g(4)
            lanc_atual['partidas'] += 1
            if vl is not None:
                if ind == 'D':
                    lanc_atual['deb'] += vl; lanc_atual['nd'] += 1; lanc_atual['contas_d'].add(cta)
                elif ind == 'C':
                    lanc_atual['cred'] += vl; lanc_atual['nc'] += 1; lanc_atual['contas_c'].add(cta)
            if not g(6) and not g(7):
                lanc_atual['sem_hist'] += 1
            E['partidas_ruins'].append((n, lanc_atual['num'], cta, ccus, ind, g(6), g(8), vl)) if (ind not in ('D', 'C')) else None
            if lanc_atual['dt'] and vl is not None and ind in ('D', 'C'):
                pos = E['part_por_conta'][(lanc_atual['dt'], cta, ccus)]
                pos[0 if ind == 'D' else 1] += vl
            if lanc_atual['ind'] == 'E' and lanc_atual['dt'] and vl is not None and ind in ('D', 'C'):
                E['enc'][(lanc_atual['dt'], cta, ccus)] += vl if ind == 'D' else -vl
            E.setdefault('i250_refs', []).append((n, lanc_atual['num'], cta, ccus, g(6), g(8), lanc_atual['ind']))
        elif reg == 'I350':
            i350_atual = {'linha': n, 'dt': _dt(g(1)), 'contas': {}}
            E['i350'].append(i350_atual)
        elif reg == 'I355' and i350_atual is not None:
            i350_atual['contas'][(g(1), g(2))] = {'linha': n, 'vl': num(3, 'VL_CTA'), 'dc': g(4)}
        elif reg == 'J005':
            j_atual = {'linha': n, 'ini': _dt(g(1)), 'fin': _dt(g(2)), 'id': g(3), 'j100': [], 'j150': []}
            E['j005'].append(j_atual)
        elif reg == 'J100' and j_atual is not None:
            j_atual['j100'].append({'linha': n, 'cod': g(1), 'ind': g(2), 'nivel': int(g(3)) if g(3).isdigit() else None, 'sup': g(4), 'grp': g(5), 'desc': g(6),
                                    'ini': num(7, 'VL_CTA_INI'), 'dc_ini': g(8), 'fin': num(9, 'VL_CTA_FIN'), 'dc_fin': g(10)})
        elif reg == 'J150' and j_atual is not None:
            j_atual['j150'].append({'linha': n, 'ordem': g(1), 'cod': g(2), 'ind': g(3), 'nivel': int(g(4)) if g(4).isdigit() else None, 'sup': g(5), 'desc': g(6),
                                    'ini': num(7, 'VL_CTA_INI'), 'dc_ini': g(8), 'fin': num(9, 'VL_CTA_FIN'), 'dc_fin': g(10), 'grp': g(11)})
        elif reg == 'J930':
            E['j930'].append({'linha': n, 'nome': g(1), 'doc': g(2), 'qualif': g(3), 'cod': g(4), 'crc': g(5), 'email': g(6), 'uf_crc': g(8),
                              'seq_crc': g(9), 'dt_crc': _dt(g(10)), 'resp_legal': g(11)})
    return E


def _sig(v, dc):
    if v is None:
        return None
    return v if dc == 'D' else -v


# ------------------------------------------------------------------ conferências

def auditar(raw: bytes, empresa=None):
    """empresa: {'cnpj', 'balancetes': [...], 'extratos': [(conta_dominio, data, saldo, nome)], 'plano': {codigo: classificacao}}"""
    E = ler(raw)
    A = Achados()
    r0 = E['r0000']
    ind_esc = (E['i010'] or {}).get('ind_esc', '')
    completa = ind_esc in ('G', 'R')

    # ---------------- estrutura do arquivo
    for n, t in E['formato'][:200]:
        A.add('erro', 'EST-FORMATO', 'Linha fora do formato |REG|campo|…|', regra='Leiaute: cada linha começa e termina com "|"', linha=n, evidencia=t,
              investigar='Abra o TXT num editor e veja a linha indicada: quebra de linha no meio de um histórico ou caractere de controle.',
              corrigir='Corrija o histórico no sistema contábil (sem quebras de linha nem "|") e gere o arquivo de novo.')
    for n, reg in E['desconhecidos'][:200]:
        A.add('erro', 'EST-REGISTRO', 'Registro que não existe no leiaute da ECD', linha=n, evidencia=f'REG = "{reg}"',
              investigar='Normalmente é sujeira de outro arquivo ou texto colado no histórico.', corrigir='Gere o arquivo de novo pelo sistema contábil.')
    for n, reg, campo, val in E['campos_ruins'][:300]:
        A.add('erro', 'EST-NUMERO', f'Valor numérico fora do padrão em {reg}.{campo}', regra='Leiaute: número sem separador de milhar, vírgula decimal, até 2 casas',
              linha=n, evidencia=f'"{val}"', investigar='O leiaute aceita só dígitos e vírgula (ex.: 1234,56).', corrigir='Gere o arquivo novamente; não edite valores à mão.', chave=('EST-NUMERO', reg, campo))
    if not r0:
        A.add('erro', 'EST-0000', 'Registro 0000 (abertura) ausente', regra='Registro obrigatório', investigar='O arquivo não é uma ECD ou veio cortado.')
        return E, A, None
    if r0['linha'] != 1:
        A.add('erro', 'EST-0000', 'O registro 0000 não está na primeira linha', linha=r0['linha'])
    total = E['linhas']
    if E['r9999']:
        n, q = E['r9999']
        if q != str(total):
            A.add('erro', 'EST-9999', 'Quantidade de linhas do arquivo (9999) não confere', regra='9999.QTD_LIN = total de linhas', linha=n,
                  evidencia=f'9999 informa {q}; o arquivo tem {total} linhas', investigar='Arquivo editado depois de gerado ou cortado no envio.', corrigir='Gere o arquivo novamente no sistema contábil, sem editar.')
    else:
        A.add('erro', 'EST-9999', 'Registro 9999 (encerramento do arquivo) ausente', investigar='O arquivo provavelmente veio cortado.')
    for bloco, (n, q) in E['r990'].items():
        if q != str(E['linhas_bloco'][bloco]):
            A.add('erro', 'EST-990', f'Quantidade de linhas do bloco {bloco} não confere', regra=f'{bloco}990.QTD_LIN_{bloco} = linhas do bloco', linha=n,
                  evidencia=f'informado {q}; o bloco tem {E["linhas_bloco"][bloco]}', corrigir='Gere o arquivo novamente.')
    for reg, (n, q) in E['r9900'].items():
        real = E['contagem'].get(reg, 0)
        if q != str(real):
            A.add('erro', 'EST-9900', f'Totalizador do registro {reg} (9900) não confere', regra='9900.QTD_REG_BLC = quantidade do registro', linha=n,
                  evidencia=f'informado {q}; o arquivo tem {real}', corrigir='Gere o arquivo novamente.', chave=('EST-9900', reg))
    for reg, q in E['contagem'].items():
        if reg not in E['r9900'] and E['r9900']:
            A.add('erro', 'EST-9900', f'Registro {reg} sem totalizador no bloco 9', evidencia=f'{plur(q, "linha", "linhas")} {reg}', chave=('EST-9900f', reg))
    for nome, r in (('I030 (termo de abertura)', E['i030']), ('J900 (termo de encerramento)', E['j900'])):
        if r and r['qtd_lin'] and r['qtd_lin'] != str(total):
            A.add('erro', 'EST-TERMO', f'Quantidade de linhas no {nome} não confere', linha=r['linha'], evidencia=f'informado {r["qtd_lin"]}; o arquivo tem {total}',
                  corrigir='Gere o arquivo novamente.')

    # ---------------- abertura
    if not r0['dt_ini'] or not r0['dt_fin'] or r0['dt_ini'] > r0['dt_fin'] or r0['dt_ini'].year != r0['dt_fin'].year:
        A.add('erro', 'ABR-PERIODO', 'Período do arquivo inválido (0000.DT_INI / DT_FIN)', regra='Datas no mesmo ano e início antes do fim', linha=r0['linha'],
              evidencia=f'{_fmt_data(r0["dt_ini"])} a {_fmt_data(r0["dt_fin"])}', corrigir='Ajuste o período na geração da ECD.')
    if not _cnpj_ok(r0['cnpj']):
        A.add('erro', 'ABR-CNPJ', 'CNPJ do 0000 inválido', linha=r0['linha'], evidencia=r0['cnpj'], corrigir='Confira o cadastro da empresa no sistema contábil.')
    if empresa and empresa.get('cnpj') and re.sub(r'\D', '', r0['cnpj']) != empresa['cnpj']:
        A.add('erro', 'ABR-EMPRESA', 'O arquivo é de outra empresa (CNPJ diferente do cadastro no Saldovera)', linha=r0['linha'],
              evidencia=f'ECD: {r0["cnpj"]} · Saldovera: {empresa["cnpj"]}', investigar='Confira se escolheu a empresa certa.')
    if r0['ind_fin_esc'] in ('1', '2', '3') and not r0['cod_hash_sub']:
        A.add('erro', 'ABR-SUBST', 'ECD substituta sem o hash da escrituração substituída', regra='0000.COD_HASH_SUB obrigatório na substituta', linha=r0['linha'],
              corrigir='Informe o hash do recibo da ECD original nos parâmetros da ECD.')
    if E['i030'] and E['i030']['cnpj'] and re.sub(r'\D', '', E['i030']['cnpj']) != re.sub(r'\D', '', r0['cnpj']):
        A.add('erro', 'ABR-TERMO', 'CNPJ do termo de abertura (I030) diferente do 0000', linha=E['i030']['linha'], evidencia=f'{E["i030"]["cnpj"]} × {r0["cnpj"]}')
    if E['i030'] and E['j900'] and E['i030']['num_ord'] != E['j900']['num_ord']:
        A.add('erro', 'ABR-LIVRO', 'Número do livro diferente na abertura (I030) e no encerramento (J900)', linha=E['j900']['linha'],
              evidencia=f'I030: {E["i030"]["num_ord"]} · J900: {E["j900"]["num_ord"]}')
    if not E['i010']:
        A.add('erro', 'ABR-I010', 'Registro I010 (forma de escrituração) ausente')
    elif E['i010']['cod_ver'] != LEIAUTE_ATUAL:
        A.add('alerta', 'ABR-LEIAUTE', f'Versão do leiaute diferente de {LEIAUTE_ATUAL}', linha=E['i010']['linha'], evidencia=f'I010.COD_VER_LC = {E["i010"]["cod_ver"]}',
              investigar='O leiaute 9 (código 9.00) vale para os anos-calendário desde 2020. Confira a versão do sistema contábil usada na geração.')

    # ---------------- plano de contas
    contas = E['contas']
    for n, cod in E['contas_dup']:
        A.add('erro', 'PLC-DUP', 'Conta duplicada no plano (I050)', regra='REGRA_COD_CTA_DUPLICADO', linha=n, conta=cod, corrigir='Plano de contas da empresa no sistema contábil.')
    for c in contas.values():
        if c['nat'] not in NATUREZAS:
            A.add('erro', 'PLC-NAT', 'Natureza da conta inválida', regra='REGRA_TABELA_NATUREZA', linha=c['linha'], conta=c['cod'], evidencia=f'COD_NAT = "{c["nat"]}"')
        if c['ind'] not in ('S', 'A'):
            A.add('erro', 'PLC-IND', 'Tipo da conta deve ser S (sintética) ou A (analítica)', linha=c['linha'], conta=c['cod'])
        if c['nivel'] is None or c['nivel'] < 1:
            A.add('erro', 'PLC-NIVEL', 'Nível da conta inválido', regra='REGRA_MAIOR_QUE_UM', linha=c['linha'], conta=c['cod'])
            continue
        if c['nivel'] == 1 and c['sup']:
            A.add('erro', 'PLC-SUP', 'Conta de nível 1 não pode ter conta superior', regra='REGRA_CONTA_SUPERIOR_NAO_SE_APLICA', linha=c['linha'], conta=c['cod'])
        if c['nivel'] > 1:
            s = contas.get(c['sup'])
            if not c['sup']:
                A.add('erro', 'PLC-SUP', 'Conta sem a conta superior', regra='REGRA_COD_CTA_SUP_OBRIGATORIO', linha=c['linha'], conta=c['cod'])
            elif c['sup'] == c['cod']:
                A.add('erro', 'PLC-SUP', 'Conta superior igual à própria conta', regra='REGRA_COD_CTA_IGUAL_COD_CTA_SUP', linha=c['linha'], conta=c['cod'])
            elif not s:
                A.add('erro', 'PLC-SUP', 'Conta superior não existe no plano', regra='REGRA_CODIGO_CONTA_NIVEL_SUPERIOR_INVALIDO', linha=c['linha'], conta=c['cod'], evidencia=f'superior "{c["sup"]}"')
            else:
                if s['ind'] != 'S':
                    A.add('erro', 'PLC-SUP', 'Conta superior não é sintética', regra='REGRA_CONTA_NIVEL_SUPERIOR_NAO_SINTETICA', linha=c['linha'], conta=c['cod'], evidencia=f'superior {s["cod"]} é analítica')
                if s['nivel'] is not None and s['nivel'] >= c['nivel']:
                    A.add('erro', 'PLC-SUP', 'Nível da conta não é maior que o da conta superior', regra='REGRA_NIVEL_DE_CONTA_NIVEL_SUPERIOR_INVALIDO', linha=c['linha'], conta=c['cod'],
                          evidencia=f'nível {c["nivel"]}; superior {s["cod"]} nível {s["nivel"]}')
                if c['nivel'] > 2 and s['nat'] != c['nat']:
                    A.add('erro', 'PLC-NATSUP', 'Natureza diferente da conta superior', regra='REGRA_NATUREZA_CONTA', linha=c['linha'], conta=c['cod'],
                          evidencia=f'{c["cod"]} natureza {c["nat"]}; superior {s["cod"]} natureza {s["nat"]}', corrigir='Plano de contas: grupo da conta.')
        if c['ind'] == 'A' and c['nat'] in ('01', '02', '03') and ind_esc in ('G', 'R', 'B') and c['nivel'] < 4:
            A.add('erro', 'PLC-NIVEL4', 'Conta analítica patrimonial em nível menor que 4', regra='REGRA_VALIDA_NIVEL_CONTAS', linha=c['linha'], conta=c['cod'],
                  evidencia=f'nível {c["nivel"]}', investigar='Contas analíticas de ativo, passivo e PL ficam a partir do 4º nível.', corrigir='Estrutura do plano de contas.')
        if c['ref'] and c['ind'] != 'A':
            A.add('erro', 'PLC-REF', 'Mapeamento referencial (I051) em conta sintética', regra='REGRA_REGISTRO_PARA_CONTA_ANALITICA', linha=c['linha'], conta=c['cod'])
        if c['agl'] and c['ind'] != 'A':
            A.add('erro', 'PLC-AGL', 'Código de aglutinação (I052) em conta sintética', linha=c['linha'], conta=c['cod'])
    if r0['cod_plan_ref']:
        for c in contas.values():
            if c['ind'] == 'A' and c['nat'] in ('01', '02', '03', '04') and not c['ref']:
                A.add('erro', 'PLC-SEMREF', 'Conta analítica sem mapeamento para o plano referencial (I051)', regra='REGRA_I051_OBRIGATORIO', linha=c['linha'],
                      conta=f'{c["cod"]} {c["nome"]}', investigar='Com o plano referencial informado no 0000, toda conta analítica de ativo, passivo, PL e resultado precisa do I051.',
                      corrigir='Mapeamento referencial do plano de contas no sistema contábil.')

    # ---------------- saldos periódicos
    per = sorted([p for p in E['periodos'] if p['ini'] and p['fin']], key=lambda p: p['ini'])
    for p in E['periodos']:
        if not p['ini'] or not p['fin'] or p['ini'] > p['fin']:
            A.add('erro', 'SLD-PER', 'Período de saldos (I150) com datas inválidas', linha=p['linha'])
        elif r0['dt_ini'] and r0['dt_fin'] and (p['ini'] < r0['dt_ini'] or p['fin'] > r0['dt_fin']):
            A.add('erro', 'SLD-PER', 'Período de saldos (I150) fora do período do arquivo', linha=p['linha'], evidencia=f'{_fmt_data(p["ini"])} a {_fmt_data(p["fin"])}')
        for n, k in p['dup']:
            A.add('erro', 'SLD-DUP', 'Saldo da mesma conta repetido no período', regra='REGRA_DUPLICIDADE_CONTA_SALDO_PERIODICO', linha=n, conta=k[0], periodo=_fmt_data(p['fin']))
    for a, b in zip(per, per[1:]):
        if (b['ini'] - a['fin']).days != 1:
            A.add('alerta', 'SLD-BURACO', 'Períodos de saldo (I150) não são contínuos', linha=b['linha'], evidencia=f'{_fmt_data(a["fin"])} → {_fmt_data(b["ini"])}',
                  investigar='Na escrituração completa, os saldos são mensais e cobrem todo o período do arquivo.')
    if completa and r0['dt_ini'] and per and (per[0]['ini'] != r0['dt_ini'] or per[-1]['fin'] != r0['dt_fin']):
        A.add('alerta', 'SLD-COBRE', 'Os saldos periódicos não cobrem o período inteiro do arquivo', evidencia=f'saldos de {_fmt_data(per[0]["ini"])} a {_fmt_data(per[-1]["fin"])}; arquivo de {_fmt_data(r0["dt_ini"])} a {_fmt_data(r0["dt_fin"])}')
    # movimento dos lançamentos por período
    mov = defaultdict(lambda: [Z, Z])
    fora_periodo = []
    for (dt, cta, ccus), (d, c) in E['part_por_conta'].items():
        p = next((p for p in per if p['ini'] <= dt <= p['fin']), None)
        if p is None:
            fora_periodo.append((dt, cta))
            continue
        m = mov[(id(p), cta, ccus)]
        m[0] += d; m[1] += c
    for dt, cta in fora_periodo[:50]:
        A.add('erro', 'SLD-SEMPER', 'Lançamento em data sem período de saldos (I150)', conta=cta, periodo=_fmt_data(dt),
              investigar='Há lançamento num mês sem I150/I155: os totais de débito e crédito não fecham com os saldos.', chave=('SLD-SEMPER', dt.strftime('%Y-%m')))
    anterior = {}
    for p in per:
        rot = f'{_fmt_data(p["ini"])} a {_fmt_data(p["fin"])}'
        soma_ini = soma_fin = tdeb = tcred = Z
        vistos = set()
        for (cta, ccus), s in p['saldos'].items():
            vistos.add((cta, ccus))
            c = contas.get(cta)
            if not c:
                A.add('erro', 'SLD-CONTA', 'Saldo de conta que não existe no plano', regra='REGRA_CONTA_NO_PLANO_CONTAS', linha=s['linha'], conta=cta, periodo=rot)
            elif c['ind'] != 'A':
                A.add('erro', 'SLD-CONTA', 'Saldo informado em conta sintética', regra='REGRA_CONTA_ANALITICA', linha=s['linha'], conta=cta, periodo=rot)
            if ccus and ccus not in E['i100']:
                A.add('erro', 'SLD-CCUS', 'Centro de custos do saldo não está no I100', regra='REGRA_CCUS_NO_CENTRO_CUSTOS', linha=s['linha'], conta=cta, evidencia=ccus)
            for campo in ('dc_ini', 'dc_fin'):
                if s[campo] not in ('D', 'C'):
                    A.add('erro', 'SLD-DC', 'Indicador D/C do saldo não informado', regra='REGRA_IND_DC_INI_OBRIGATORIO' if campo == 'dc_ini' else 'REGRA_IND_DC_FIN_OBRIGATORIO',
                          linha=s['linha'], conta=cta, periodo=rot, chave=('SLD-DC', campo))
            if None in (s['ini'], s['deb'], s['cred'], s['fin']):
                continue
            ini, fin = _sig(s['ini'], s['dc_ini']), _sig(s['fin'], s['dc_fin'])
            soma_ini += ini; soma_fin += fin; tdeb += s['deb']; tcred += s['cred']
            if abs(ini + s['deb'] - s['cred'] - fin) > TOL:
                A.add('erro', 'SLD-EQUACAO', 'Saldo final ≠ saldo inicial + débitos − créditos', regra='REGRA_VALIDACAO_SALDO_FINAL', linha=s['linha'], conta=cta, periodo=rot,
                      evidencia=f'{_dc(ini)} + {_br(s["deb"])} − {_br(s["cred"])} = {_dc(ini + s["deb"] - s["cred"])}, informado {_dc(fin)}',
                      corrigir='Recalcule os saldos no sistema contábil (há lançamento alterado depois do cálculo) e gere de novo.')
            if s['ini'] == 0 and s['deb'] == 0 and s['cred'] == 0 and s['fin'] == 0:
                A.add('erro', 'SLD-ZERO', 'Saldo periódico todo zerado', regra='REGRA_CAMPOS_SALDOS_PERIODICOS_DIFERENTE_ZERO', linha=s['linha'], conta=cta, periodo=rot,
                      investigar='Conta sem saldo e sem movimento não deve ir para o I155.')
            if completa:
                m = mov.get((id(p), cta, ccus), [Z, Z])
                if abs(m[0] - s['deb']) > TOL:
                    A.add('erro', 'SLD-DEB', 'Débitos do saldo ≠ soma dos lançamentos a débito da conta no período', regra='REGRA_VALIDACAO_VALOR_DEB', linha=s['linha'], conta=cta, periodo=rot,
                          evidencia=f'I155 {_br(s["deb"])} × lançamentos {_br(m[0])} (diferença {_br(s["deb"] - m[0])})',
                          investigar='Lançamento fora do período, excluído depois do cálculo dos saldos, ou saldo inicial importado como movimento.', corrigir='Recalcule os saldos e confira os lançamentos da conta no mês.')
                if abs(m[1] - s['cred']) > TOL:
                    A.add('erro', 'SLD-CRED', 'Créditos do saldo ≠ soma dos lançamentos a crédito da conta no período', regra='REGRA_VALIDACAO_VALOR_CRED', linha=s['linha'], conta=cta, periodo=rot,
                          evidencia=f'I155 {_br(s["cred"])} × lançamentos {_br(m[1])} (diferença {_br(s["cred"] - m[1])})', corrigir='Recalcule os saldos e confira os lançamentos da conta no mês.')
            ant = anterior.get((cta, ccus))
            if ant is not None and abs(ant - ini) > TOL:
                A.add('erro', 'SLD-CONT', 'Saldo inicial ≠ saldo final do período anterior', regra='REGRA_VALIDACAO_SALDO_INI_DIF_FIN', linha=s['linha'], conta=cta, periodo=rot,
                      evidencia=f'final anterior {_dc(ant)} · inicial {_dc(ini)}', corrigir='Recalcule os saldos desde o primeiro mês do ano.')
            if c and c['ind'] == 'A' and abs(fin) > TOL and p is per[-1]:
                if c['nat'] == '01' and fin < 0:
                    A.add('alerta', 'SLD-INVERTIDO', 'Conta de ativo com saldo credor no fim do período', linha=s['linha'], conta=f'{cta} {c["nome"]}', periodo=rot, evidencia=_dc(fin),
                          investigar='Caixa ou banco credor costuma ser pagamento sem a entrada correspondente; clientes credor, recebimento a mais ou adiantamento. Confira o razão.', chave=('SLD-INV', cta))
                elif c['nat'] == '02' and fin > 0:
                    A.add('alerta', 'SLD-INVERTIDO', 'Conta de passivo com saldo devedor no fim do período', linha=s['linha'], conta=f'{cta} {c["nome"]}', periodo=rot, evidencia=_dc(fin),
                          investigar='Fornecedor devedor costuma ser pagamento em duplicidade ou nota não lançada. Confira o razão.', chave=('SLD-INV', cta))
        for k, v in anterior.items():
            if k not in vistos and abs(v) > TOL:
                A.add('erro', 'SLD-SUMIU', 'Conta com saldo final no período anterior não aparece no período seguinte', regra='REGRA_VALIDACAO_SALDO_INI_DIF_FIN', conta=k[0], periodo=rot,
                      evidencia=f'saldo anterior {_dc(v)}', chave=('SLD-SUMIU', k))
        if abs(soma_ini) > TOL:
            A.add('erro', 'SLD-SOMAINI', 'A soma dos saldos iniciais do período não é zero', regra='REGRA_VALIDACAO_SOMA_SALDO_INICIAL', linha=p['linha'], periodo=rot, evidencia=_dc(soma_ini),
                  investigar='Saldo de abertura desbalanceado (implantação ou transferência de saldos).')
        if abs(soma_fin) > TOL:
            A.add('erro', 'SLD-SOMAFIN', 'A soma dos saldos finais do período não é zero', regra='REGRA_VALIDACAO_SOMA_SALDO_FINAL', linha=p['linha'], periodo=rot, evidencia=_dc(soma_fin))
        if abs(tdeb - tcred) > TOL:
            A.add('erro', 'SLD-DEBCRED', 'Total de débitos ≠ total de créditos no período', regra='REGRA_VALIDACAO_DEB_DIF_CRED', linha=p['linha'], periodo=rot,
                  evidencia=f'débitos {_br(tdeb)} · créditos {_br(tcred)}')
        anterior = {k: _sig(s['fin'], s['dc_fin']) for k, s in p['saldos'].items() if s['fin'] is not None}

    # ---------------- lançamentos
    for n, num_l, primeira in E['lanc_dup'][:200]:
        A.add('erro', 'LAN-DUP', 'Número de lançamento repetido', regra='REGRA_REGISTRO_DUPLICADO', linha=n, lancamento=num_l, evidencia=f'já usado na linha {primeira}')
    quatro = 0
    for L in E['lanc'].values():
        rot = f'{L["num"]} de {_fmt_data(L["dt"])}'
        if not L['dt']:
            A.add('erro', 'LAN-DATA', 'Data do lançamento inválida', linha=L['linha'], lancamento=L['num'], evidencia=L['dt_txt'])
        elif r0['dt_ini'] and r0['dt_fin'] and not r0['dt_ini'] <= L['dt'] <= r0['dt_fin']:
            A.add('erro', 'LAN-FORA', 'Lançamento fora do período do arquivo', regra='REGRA_DATA_INTERVALO_DO_ARQUIVO', linha=L['linha'], lancamento=rot)
        if L['ind'] not in ('N', 'E', 'X'):
            A.add('erro', 'LAN-IND', 'Tipo do lançamento inválido (N, E ou X)', linha=L['linha'], lancamento=rot, evidencia=f'IND_LCTO = "{L["ind"]}"')
        if L['ind'] == 'X' and not L['dt_ext']:
            A.add('erro', 'LAN-EXT', 'Lançamento extemporâneo sem a data dos fatos', regra='REGRA_DT_LCTO_EXT_OBRIGATORIA', linha=L['linha'], lancamento=rot)
        if L['ind'] != 'X' and L['dt_ext']:
            A.add('erro', 'LAN-EXT', 'Data de fato extemporâneo em lançamento que não é extemporâneo', regra='REGRA_DT_LCTO_EXT_INDEVIDA', linha=L['linha'], lancamento=rot)
        if not L['partidas']:
            A.add('erro', 'LAN-VAZIO', 'Lançamento sem partidas (I250)', linha=L['linha'], lancamento=rot)
            continue
        if L['vl'] is not None and L['vl'] == 0:
            A.add('erro', 'LAN-ZERO', 'Lançamento com valor zero', regra='REGRA_OBRIG_NAO_MF_I200', linha=L['linha'], lancamento=rot)
        if ind_esc != 'A' and L['vl'] is not None:
            if abs(L['deb'] - L['vl']) > TOL or abs(L['cred'] - L['vl']) > TOL:
                A.add('erro', 'LAN-SOMA', 'Valor do lançamento ≠ soma dos débitos ou dos créditos das partidas', regra='REGRA_VALIDACAO_VL_LCTO_DEB / _CRED', linha=L['linha'], lancamento=rot,
                      evidencia=f'I200 {_br(L["vl"])} · débitos {_br(L["deb"])} · créditos {_br(L["cred"])}', corrigir='Abra o lote no sistema contábil: falta uma partida ou o valor foi digitado diferente.')
        if L['sem_hist']:
            A.add('erro', 'LAN-HIST', 'Partida sem histórico (HIST e COD_HIST_PAD vazios)', regra='REGRA_HISTORICO_OBRIGATORIO', linha=L['linha'], lancamento=rot,
                  evidencia=f'{plur(L["sem_hist"], "partida", "partidas")}', corrigir='Complete o histórico do lançamento.')
        if L['nd'] >= 2 and L['nc'] >= 2:
            quatro += 1
            A.add('alerta', 'LAN-4F', 'Lançamento de 4ª fórmula (vários débitos e vários créditos)', regra='REGRA_LCTO_4_FORMULA (aviso)', linha=L['linha'], lancamento=rot,
                  investigar='O PGE avisa: lançamentos assim dificultam ver a contrapartida de cada débito.', chave=('LAN-4F',))
        mesmas = L['contas_d'] & L['contas_c']
        if mesmas:
            A.add('alerta', 'LAN-MESMA', 'Mesma conta a débito e a crédito no mesmo lançamento', linha=L['linha'], lancamento=rot, conta=', '.join(sorted(mesmas)),
                  investigar='Pode ser estorno dentro do lote ou contrapartida trocada.', chave=('LAN-MESMA',))
    for n, num_l, cta, ccus, hp, hist, ind_l in E.get('i250_refs', []):
        c = contas.get(cta)
        if not c:
            A.add('erro', 'PAR-CONTA', 'Partida em conta que não existe no plano', regra='REGRA_CONTA_NO_PLANO_CONTAS', linha=n, lancamento=num_l, conta=cta, chave=('PAR-CONTA', cta),
                  corrigir='Inclua a conta no plano ou corrija o lançamento.')
        elif c['ind'] != 'A':
            A.add('erro', 'PAR-SINT', 'Partida em conta sintética', regra='REGRA_CONTA_ANALITICA', linha=n, lancamento=num_l, conta=f'{cta} {c["nome"]}', chave=('PAR-SINT', cta))
        elif ind_l == 'X' and c['nat'] == '04':
            A.add('erro', 'PAR-EXTRES', 'Lançamento extemporâneo em conta de resultado', regra='REGRA_LANC_EXT_CONTA_RESULTADO', linha=n, lancamento=num_l, conta=cta)
        if ccus and ccus not in E['i100']:
            A.add('erro', 'PAR-CCUS', 'Centro de custos da partida não está no I100', regra='REGRA_CCUS_NO_CENTRO_CUSTOS', linha=n, lancamento=num_l, evidencia=ccus, chave=('PAR-CCUS', ccus))
        if hp and hp not in E['i075']:
            A.add('erro', 'PAR-HP', 'Histórico padrão da partida não está no I075', regra='REGRA_COD_HIS_PAD_NO_HISTORICO_PADRAO', linha=n, lancamento=num_l, evidencia=hp, chave=('PAR-HP', hp))
    for n, num_l, cta, ccus, ind, *_ in E['partidas_ruins'][:200]:
        A.add('erro', 'PAR-DC', 'Partida sem indicador D ou C', linha=n, lancamento=num_l, conta=cta)

    # ---------------- encerramento do resultado
    lanc_e = [L for L in E['lanc'].values() if L['ind'] == 'E']
    if E['i350'] and not lanc_e and completa:
        A.add('erro', 'RES-SEMENC', 'Há saldos antes do encerramento (I350) mas nenhum lançamento de encerramento (tipo E)', regra='REGRA_REGISTRO_OBRIGATORIO_I350',
              linha=E['i350'][0]['linha'], corrigir='Faça o encerramento do exercício no sistema contábil ou marque o lançamento de zeramento como tipo E.')
    for i350 in E['i350']:
        # REGRA_VALIDACAO_SALDO_CONTA: os lançamentos de encerramento (E) da data, invertidos, = saldo antes do encerramento (I355)
        for (cta, ccus), s in i350['contas'].items():
            if s['vl'] is None or not lanc_e:
                continue
            antes = s['vl'] if s['dc'] == 'D' else -s['vl']
            zerou = -E['enc'].get((i350['dt'], cta, ccus), Z)
            if abs(antes - zerou) > TOL:
                A.add('erro', 'RES-ZERAMENTO', 'Encerramento (lançamentos E) não zera o saldo da conta informado no I355', regra='REGRA_VALIDACAO_SALDO_CONTA', linha=s['linha'],
                      conta=f'{cta} {contas.get(cta, {}).get("nome", "")}', periodo=_fmt_data(i350['dt']),
                      evidencia=f'I355 {_dc(antes)} · encerramento {_dc(zerou)} · diferença {_br(antes - zerou)}',
                      investigar='Lançamento de resultado feito depois do encerramento, ou encerramento parcial.', corrigir='Refaça o encerramento do exercício no sistema contábil.')
        for (cta, ccus), s in i350['contas'].items():
            c = contas.get(cta)
            if c and c['nat'] != '04':
                A.add('alerta', 'RES-NAT', 'Conta no I355 que não é de resultado', linha=s['linha'], conta=f'{cta} {c["nome"]}', evidencia=f'natureza {NATUREZAS.get(c["nat"], c["nat"])}')
            if not c:
                A.add('erro', 'RES-CONTA', 'Conta do I355 não existe no plano', linha=s['linha'], conta=cta)
    if per and completa:
        ultimo = per[-1]
        nao_zeradas = [(cta, s) for (cta, ccus), s in ultimo['saldos'].items() if contas.get(cta, {}).get('nat') == '04' and s['fin'] not in (None, Z)]
        if nao_zeradas and r0['dt_fin'] and r0['dt_fin'].month == 12 and r0['dt_fin'].day == 31:
            for cta, s in nao_zeradas[:200]:
                A.add('alerta', 'RES-ABERTO', 'Conta de resultado com saldo no fim do exercício (resultado não encerrado)', linha=s['linha'], conta=f'{cta} {contas[cta]["nome"]}',
                      periodo=_fmt_data(ultimo['fin']), evidencia=_dc(_sig(s['fin'], s['dc_fin'])), investigar='No fim do ano as contas de resultado são zeradas contra a apuração.',
                      chave=('RES-ABERTO',))

    # ---------------- demonstrações (bloco J)
    if completa and not E['j005']:
        A.add('alerta', 'DEM-AUSENTE', 'Escrituração sem demonstrações contábeis (J005/J100/J150)', investigar='Na escrituração G ou R o Balanço e a DRE vão no bloco J.')
    agl_contas = defaultdict(list)
    for c in contas.values():
        for a in c['agl']:
            agl_contas[a].append(c['cod'])
    for j in E['j005']:
        rot = f'demonstração de {_fmt_data(j["ini"])} a {_fmt_data(j["fin"])}'
        bal = j['j100']
        if bal:
            cods = defaultdict(list)
            for l in bal:
                cods[l['cod']].append(l)
            for cod, ls in cods.items():
                if len(ls) > 1:
                    A.add('erro', 'BAL-DUP', 'Código de aglutinação repetido no Balanço', regra='REGRA_COD_AGL_DUPLICIDADE', linha=ls[1]['linha'], conta=cod)
            n1 = [l for l in bal if l['nivel'] == 1]
            if len(n1) != 2 or {l['grp'] for l in n1} != {'A', 'P'}:
                A.add('erro', 'BAL-N1', 'O Balanço precisa de exatamente duas linhas de nível 1 (Ativo e Passivo+PL)', regra='REGRA_EXISTEM_2_NIVEIS_1', linha=bal[0]['linha'],
                      evidencia=f'{plur(len(n1), "linha", "linhas")} de nível 1', periodo=rot)
            for campo, dc, regra in (('ini', 'dc_ini', 'REGRA_VALIDA_ATIVO_PASSIVO_INI'), ('fin', 'dc_fin', 'REGRA_VALIDA_ATIVO_PASSIVO_FIN')):
                at = sum((abs(l[campo] or Z) for l in n1 if l['grp'] == 'A'), Z)
                ps = sum((abs(l[campo] or Z) for l in n1 if l['grp'] == 'P'), Z)
                if n1 and abs(at - ps) > TOL:
                    A.add('erro', 'BAL-AP', f'Ativo ≠ Passivo + PL no Balanço ({"saldo inicial" if campo == "ini" else "saldo final"})', regra=regra, linha=n1[0]['linha'], periodo=rot,
                          evidencia=f'Ativo {_br(at)} · Passivo+PL {_br(ps)} · diferença {_br(at - ps)}')
            for l in bal:
                filhos = [x for x in bal if x['sup'] == l['cod']]
                if l['ind'] == 'T' and filhos:
                    for campo, dc, regra in (('ini', 'dc_ini', 'REGRA_SOMA_DAS_PARCELAS_BALANCO_INI'), ('fin', 'dc_fin', 'REGRA_SOMA_DAS_PARCELAS_BALANCO_FIN')):
                        tot = sum((_sig(x[campo] or Z, x[dc]) for x in filhos), Z)
                        if abs(tot - _sig(l[campo] or Z, l[dc])) > TOL:
                            A.add('erro', 'BAL-SOMA', 'Linha totalizadora do Balanço ≠ soma das linhas de baixo', regra=regra, linha=l['linha'], conta=f'{l["cod"]} {l["desc"]}', periodo=rot,
                                  evidencia=f'informado {_dc(_sig(l[campo] or Z, l[dc]))}; soma {_dc(tot)}', chave=('BAL-SOMA', l['cod'], campo))
                if l['nivel'] and l['nivel'] > 1 and not l['sup']:
                    A.add('erro', 'BAL-SUP', 'Linha do Balanço sem código superior', regra='REGRA_COD_AGL_SUP_OBRIGATORIO', linha=l['linha'], conta=l['cod'])
                if l['nivel'] == 1 and l['ind'] != 'T':
                    A.add('erro', 'BAL-N1T', 'Linha de nível 1 do Balanço precisa ser totalizadora (T)', regra='REGRA_VALIDA_NIVEL_AGL', linha=l['linha'], conta=l['cod'])
                if l['ind'] == 'D':
                    cts = agl_contas.get(l['cod'], [])
                    if not cts:
                        A.add('erro', 'BAL-I052', 'Linha de detalhe do Balanço sem contas ligadas (I052)', regra='REGRA_OBRIGATORIO_I052', linha=l['linha'], conta=f'{l["cod"]} {l["desc"]}', periodo=rot,
                              corrigir='Informe o código de aglutinação nas contas analíticas do plano.')
                        continue
                    pf = next((p for p in per if p['fin'] == j['fin']), None)
                    if pf:
                        soma = sum((_sig(s['fin'], s['dc_fin']) for (cta, _), s in pf['saldos'].items() if cta in cts and s['fin'] is not None), Z)
                        inf = _sig(l['fin'] or Z, l['dc_fin'])
                        if abs(soma - inf) > TOL:
                            A.add('erro', 'BAL-SALDO', 'Valor da linha do Balanço ≠ saldo final das contas aglutinadas (I155)', regra='REGRA_VALIDA_BALANCO_SALDO_FIN', linha=l['linha'],
                                  conta=f'{l["cod"]} {l["desc"]}', periodo=rot, evidencia=f'Balanço {_dc(inf)} · contas {_dc(soma)} ({plur(len(cts), "conta", "contas")})',
                                  investigar='Saldo recalculado depois de gerar as demonstrações, ou conta nova sem aglutinação.', corrigir='Gere o Balanço de novo depois de recalcular os saldos.')
                    p0 = next((p for p in per if p['ini'] == j['ini']), None)
                    if p0 and l['ini'] is not None:
                        soma = sum((_sig(s['ini'], s['dc_ini']) for (cta, _), s in p0['saldos'].items() if cta in cts and s['ini'] is not None), Z)
                        if abs(soma - _sig(l['ini'], l['dc_ini'])) > TOL:
                            A.add('alerta', 'BAL-SALDOINI', 'Saldo inicial da linha do Balanço ≠ saldo inicial das contas aglutinadas', regra='REGRA_VALIDA_BALANCO_SALDO_INI (aviso)', linha=l['linha'],
                                  conta=f'{l["cod"]} {l["desc"]}', periodo=rot, evidencia=f'Balanço {_dc(_sig(l["ini"], l["dc_ini"]))} · contas {_dc(soma)}')
            if not any(l['ind'] == 'D' for l in bal):
                A.add('erro', 'BAL-DET', 'Balanço sem nenhuma linha de detalhe', regra='REGRA_EXISTE_IND_COD_AGLU_DETALHE', linha=bal[0]['linha'])
        dre = j['j150']
        if dre:
            res = {k: s['vl'] * (1 if s['dc'] == 'D' else -1) for i in E['i350'] if i['dt'] == j['fin'] for (k, _), s in i['contas'].items() if s['vl'] is not None}
            for l in dre:
                if l['ind'] == 'D' and l['cod']:
                    cts = agl_contas.get(l['cod'], [])
                    if not cts:
                        A.add('alerta', 'DRE-I052', 'Linha de detalhe da DRE sem contas ligadas (I052)', linha=l['linha'], conta=f'{l["cod"]} {l["desc"]}', periodo=rot)
                    elif res:
                        soma = sum((res.get(c, Z) for c in cts), Z)
                        if abs(abs(soma) - abs(l['fin'] or Z)) > TOL:
                            A.add('alerta', 'DRE-VALOR', 'Valor da linha da DRE ≠ saldo antes do encerramento das contas aglutinadas (I355)', linha=l['linha'], conta=f'{l["cod"]} {l["desc"]}',
                                  periodo=rot, evidencia=f'DRE {_br(l["fin"])} · contas {_dc(soma)}', investigar='DRE gerada antes de ajustes ou conta de resultado sem aglutinação.')
                if l['grp'] not in ('D', 'R'):
                    A.add('erro', 'DRE-GRP', 'Linha da DRE sem indicação de grupo (D redutora / R)', linha=l['linha'], conta=l['cod'], chave=('DRE-GRP',))

    # ---------------- signatários
    if not E['j930']:
        A.add('erro', 'ASS-AUSENTE', 'Nenhum signatário (J930)', corrigir='Cadastre contador e responsável legal nos parâmetros da ECD.')
    else:
        if not any(s['cod'] == '900' for s in E['j930']):
            A.add('erro', 'ASS-CONTADOR', 'Falta o contador entre os signatários (qualificação 900)', linha=E['j930'][0]['linha'])
        if not any(s['resp_legal'] == 'S' for s in E['j930']):
            A.add('erro', 'ASS-RESP', 'Nenhum signatário marcado como responsável legal', linha=E['j930'][0]['linha'], corrigir='Marque o representante legal (IND_RESP_LEGAL = S).')
        for s in E['j930']:
            doc = re.sub(r'\D', '', s['doc'])
            if not (_cpf_ok(doc) if len(doc) == 11 else _cnpj_ok(doc)):
                A.add('erro', 'ASS-DOC', 'CPF/CNPJ do signatário inválido', linha=s['linha'], evidencia=f'{s["nome"]}: {s["doc"]}')
            if s['cod'] == '900':
                if not s['crc'] or not s['uf_crc']:
                    A.add('alerta', 'ASS-CRC', 'Contador sem CRC ou UF do CRC', linha=s['linha'], evidencia=s['nome'])
                if s['dt_crc'] and r0['dt_fin'] and s['dt_crc'] < date.today():
                    A.add('alerta', 'ASS-CRCVENC', 'Certidão de regularidade (DHP) do contador vencida', linha=s['linha'], evidencia=f'{s["nome"]}: válida até {_fmt_data(s["dt_crc"])}',
                          investigar='Emita nova certidão no CRC e atualize o número e a validade.')

    # ---------------- cruzamento com o Saldovera
    cruz = []
    if empresa:
        cruz = _cruzar(E, per, empresa, A)

    # ---------------- o que não foi verificado
    nv = [('NV-REF', 'Existência das contas referenciais (I051) na tabela da Receita para o ano', 'Precisa da tabela do plano referencial publicada pela RFB; o PGE confere ao importar.'),
          ('NV-ASSIN', 'Assinatura digital e certificados dos signatários', 'Só o PGE/assinador confere.'),
          ('NV-JUNTA', 'NIRE, data de arquivamento e dados da Junta Comercial (I030)', 'Depende do cadastro na Junta.'),
          ('NV-MUN', 'Códigos de município (IBGE) e de país', 'Precisa das tabelas oficiais.'),
          ('NV-PGE', 'Regras que dependem da versão do PGE e de validações em lote do programa', 'Rode o validador oficial depois desta revisão.')]
    if r0['ind_fin_esc'] in ('1', '2', '3'):
        nv.append(('NV-HASH', 'Hash da escrituração substituída', 'O PGE confere com a base do Sped.'))
    if not E['c050'] and r0['ind_mudanc_pc'] == '1':
        nv.append(('NV-REC', 'Recuperação da ECD anterior (C050/C155) com mudança de plano', 'O arquivo informa mudança de plano mas não traz o bloco C.'))
    for cod, t, motivo in nv:
        A.add('nao_verificado', cod, t, investigar=motivo)
    resumo = _resumo(E, per, A, cruz)
    return E, A, resumo


def _cruzar(E, per, empresa, A):
    """ECD × Balancete importado no Saldovera (mesma conta, mesmo mês) e × saldo do extrato bancário."""
    out = []
    plano = empresa.get('plano') or {}                     # codigo reduzido -> classificação
    por_class = {v: k for k, v in plano.items()}
    contas = E['contas']

    def no_balancete(cta, rows):
        r = rows.get(cta) or rows.get(plano.get(cta, '\0')) or rows.get(por_class.get(cta, '\0'))
        if r is None and contas.get(cta):
            r = rows.get(re.sub(r'\D', '', cta))
        return r
    for b in empresa.get('balancetes') or []:
        p = next((p for p in per if p['fin'].isoformat() == b['end']), None)
        if not p:
            continue
        rows = {}
        for r in b['rows']:
            try:
                v = Decimal(str(r.get('saldo_atual')))
            except InvalidOperation:
                continue
            rows[str(r.get('codigo'))] = v
            rows[str(r.get('classificacao'))] = v
        difs, conferidas = 0, 0
        for (cta, ccus), s in p['saldos'].items():
            if s['fin'] is None:
                continue
            v = no_balancete(cta, rows)
            if v is None:
                continue
            conferidas += 1
            ecd = _sig(s['fin'], s['dc_fin'])
            if abs(ecd - v) > TOL:
                difs += 1
                nome = contas.get(cta, {}).get('nome', '')
                A.add('alerta', 'SV-BALANCETE', 'Saldo da ECD ≠ Balancete importado no Saldovera', linha=s['linha'], conta=f'{cta} {nome}', periodo=_fmt_data(p['fin']),
                      evidencia=f'ECD {_dc(ecd)} · Balancete "{b["filename"]}" {_dc(v)} · diferença {_br(ecd - v)}',
                      investigar='Lançamento feito ou alterado depois de emitir o Balancete, ou Balancete de outra data.', chave=('SV-BAL', cta, p['fin']))
        out.append({'tipo': 'balancete', 'arquivo': b['filename'], 'data': b['end'], 'contas_conferidas': conferidas, 'diferencas': difs})
    for conta_dom, data_ext, saldo, nome in empresa.get('extratos') or []:
        p = next((p for p in per if p['ini'].isoformat() <= data_ext <= p['fin'].isoformat()), None)
        if not p or data_ext != p['fin'].isoformat():
            continue
        cands = [k for k in p['saldos'] if k[0] in (conta_dom, plano.get(conta_dom, '\0'))]
        if not cands:
            out.append({'tipo': 'extrato', 'banco': nome, 'data': data_ext, 'status': 'conta_nao_achada'})
            continue
        s = p['saldos'][cands[0]]
        ecd = _sig(s['fin'], s['dc_fin'])
        ok = abs(ecd - saldo) <= TOL
        out.append({'tipo': 'extrato', 'banco': nome, 'data': data_ext, 'status': 'confere' if ok else 'diferente', 'ecd': str(ecd), 'extrato': str(saldo)})
        if not ok:
            A.add('alerta', 'SV-BANCO', 'Saldo da conta bancária na ECD ≠ saldo do extrato importado no Saldovera', linha=s['linha'], conta=f'{cands[0][0]} {nome}', periodo=_fmt_data(p['fin']),
                  evidencia=f'ECD {_dc(ecd)} · extrato {_br(saldo)} · diferença {_br(ecd - saldo)}', investigar='Abra a Conciliação do mês no Saldovera: os pendentes explicam a diferença.',
                  chave=('SV-BANCO', cands[0][0], p['fin']))
    return out


def _resumo(E, per, A, cruz):
    r0 = E['r0000']
    cont = defaultdict(int)
    for a in A.lista:
        cont[a['gravidade']] += 1
    return {'empresa': r0['nome'], 'cnpj': r0['cnpj'], 'inicio': r0['dt_ini'].isoformat() if r0['dt_ini'] else None, 'fim': r0['dt_fin'].isoformat() if r0['dt_fin'] else None,
            'forma': (E['i010'] or {}).get('ind_esc'), 'leiaute': (E['i010'] or {}).get('cod_ver'), 'finalidade': {'0': 'Original', '1': 'Substituta', '2': 'Substituta', '3': 'Substituta'}.get(r0['ind_fin_esc'], r0['ind_fin_esc']),
            'linhas': E['linhas'], 'contas': len(E['contas']), 'analiticas': sum(1 for c in E['contas'].values() if c['ind'] == 'A'), 'periodos': len(per),
            'lancamentos': len(E['lanc']), 'partidas': E['contagem'].get('I250', 0), 'demonstracoes': len(E['j005']), 'signatarios': len(E['j930']),
            'erros': cont['erro'], 'alertas': cont['alerta'], 'nao_verificados': cont['nao_verificado'], 'cruzamentos': cruz,
            'plano_referencial': r0['cod_plan_ref']}


ORDEM = {'erro': 0, 'alerta': 1, 'nao_verificado': 2}
GRUPOS = [('EST', 'Estrutura do arquivo'), ('ABR', 'Abertura e identificação'), ('PLC', 'Plano de contas'), ('SLD', 'Saldos periódicos'), ('LAN', 'Lançamentos'),
          ('PAR', 'Partidas dos lançamentos'), ('RES', 'Encerramento do resultado'), ('BAL', 'Balanço (J100)'), ('DRE', 'DRE (J150)'), ('ASS', 'Signatários'),
          ('SV', 'Cruzamento com o Saldovera'), ('NV', 'Não verificado aqui')]


# ------------------------------------------------------------------ dados do Saldovera para o cruzamento

def _empresa(db, cid):
    from fechamento_v19 import _balancetes, _extratos, saldo_extrato
    r = db.execute('SELECT cnpj FROM companies WHERE company_id=?', (cid,)).fetchone()
    if not r:
        raise HTTPException(404, 'Empresa não encontrada')
    plano = {}
    v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
    if v:
        plano = {a: b for a, b in db.execute('SELECT code,class_code FROM plan_accounts WHERE version_id=?', (v[0],)).fetchall()}
    bancos = {b[0]: (b[1], b[2]) for b in db.execute('SELECT id,dominio_code,name FROM bank_accounts WHERE company_id=?', (cid,)).fetchall()}
    ext = []
    for e in _extratos(db, cid):
        b = bancos.get(e['bank_id'])
        if not b or not b[0] or e['meta'].get('origem') == 'financeiro':
            continue
        d, s = saldo_extrato(e['meta'])
        if d:
            ext.append((str(b[0]), d, s, b[1]))
    return {'cnpj': r[0], 'plano': plano, 'balancetes': _balancetes(db, cid), 'extratos': ext}


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS ecd_auditorias_v20 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, filename TEXT NOT NULL, sha256 TEXT NOT NULL,
        bytes INTEGER NOT NULL, em TEXT NOT NULL, resumo_json TEXT NOT NULL, achados_json TEXT NOT NULL)''')


# ------------------------------------------------------------------ rotas

@router.post('/company/{cid}/ecd/auditar')
async def auditar_rota(req: Request, cid: str, file: UploadFile = File(...)):
    _local(req)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', cid):
        raise HTTPException(422, 'Empresa inválida')
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, 'Arquivo maior que 400 MB')
    if not raw.lstrip(b'\xef\xbb\xbf').startswith(b'|0000|'):
        raise HTTPException(422, 'Isto não parece um TXT da ECD (a primeira linha deve começar com |0000|LECD|).')
    sha = hashlib.sha256(raw).hexdigest()
    with _db() as db:
        _schema(db)
        emp = _empresa(db, cid)
    _, A, resumo = auditar(raw, emp)
    if resumo is None:
        raise HTTPException(422, 'O arquivo não tem o registro 0000 da ECD.')
    achados = sorted(A.lista, key=lambda a: (ORDEM[a['gravidade']], [g for g, _ in GRUPOS].index(a['codigo'].split('-')[0]) if a['codigo'].split('-')[0] in dict(GRUPOS) else 99, -a['ocorrencias']))
    pasta = hub_api.STORE / 'ecd' / cid
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f'{sha}.txt').write_bytes(raw)                  # original guardado como veio
    aid = uuid.uuid4().hex[:16]
    with _db() as db:
        _schema(db)
        db.execute('INSERT INTO ecd_auditorias_v20 VALUES (?,?,?,?,?,?,?,?)', (aid, cid, (file.filename or 'ecd.txt')[:200], sha, len(raw), _now(),
                                                                             json.dumps(resumo, ensure_ascii=False), json.dumps(achados, ensure_ascii=False, default=str)))
    return {'id': aid, 'resumo': resumo, 'achados': achados, 'grupos': GRUPOS}


@router.get('/company/{cid}/ecd/auditorias')
def listar(req: Request, cid: str):
    _local(req, False)
    with _db() as db:
        _schema(db)
        rows = db.execute('SELECT id,filename,sha256,bytes,em,resumo_json FROM ecd_auditorias_v20 WHERE company_id=? ORDER BY em DESC LIMIT 30', (cid,)).fetchall()
    return {'auditorias': [{'id': r[0], 'arquivo': r[1], 'sha256': r[2], 'bytes': r[3], 'em': r[4], 'resumo': json.loads(r[5])} for r in rows]}


@router.get('/company/{cid}/ecd/auditoria/{aid}')
def obter(req: Request, cid: str, aid: str):
    _local(req, False)
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT id,filename,em,resumo_json,achados_json FROM ecd_auditorias_v20 WHERE company_id=? AND id=?', (cid, aid)).fetchone()
    if not r:
        raise HTTPException(404, 'Auditoria não encontrada')
    return {'id': r[0], 'arquivo': r[1], 'em': r[2], 'resumo': json.loads(r[3]), 'achados': json.loads(r[4]), 'grupos': GRUPOS}


@router.get('/ecd/lacunas')
def lacunas(req: Request):
    """O que falta para o Saldovera GERAR a ECD (em vez de só auditar a do sistema contábil)."""
    _local(req, False)
    return {'etapas': [
        {'etapa': 1, 'titulo': 'Auditar o TXT do sistema contábil', 'situacao': 'pronto', 'detalhe': 'Esta tela.'},
        {'etapa': 2, 'titulo': 'Cruzar com o que o Saldovera já sabe', 'situacao': 'pronto', 'detalhe': 'Balancete importado (saldo por conta) e saldo final dos extratos.'},
        {'etapa': 3, 'titulo': 'Gerar a ECD pelo Saldovera', 'situacao': 'depende de dados', 'detalhe': 'O Saldovera só tem os lançamentos que nascem da conciliação bancária. Faltam: '
         'todos os demais lançamentos do ano (folha, fiscal, depreciação, provisões, encerramento) com histórico e número do lote; plano com natureza, nível e '
         'mapeamento referencial (I051) e aglutinação (I052); saldos de abertura do ano; termo de abertura (NIRE, data de arquivamento, número do livro); '
         'signatários com CRC e certidão; demonstrações (Balanço, DRE, DLPA/DMPL). Caminho: importar o Razão completo/lançamentos do sistema contábil ou o próprio TXT da ECD '
         'e gerar a partir dele — sem inventar nada que não venha da escrituração.'}]}
