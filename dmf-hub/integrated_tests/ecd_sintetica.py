"""ECD SINTÉTICA (leiaute 9, escrituração G) de uma empresa inventada, consistente de ponta a ponta:
saldos de abertura, 12 meses de vendas/recebimentos/despesas, encerramento do resultado em 31/12, I350/I355,
Balanço (J100) e DRE (J150), signatários e bloco 9. `gerar(defeitos)` injeta defeitos conhecidos para os testes."""
from __future__ import annotations

import calendar
from collections import defaultdict
from decimal import Decimal as D

ANO = 2025
CNPJ = '11222333000181'
PLANO = [  # cod, nat, ind, nivel, sup, nome, agl, ref
    ('1', '01', 'S', 1, '', 'ATIVO', '', ''), ('1.1', '01', 'S', 2, '1', 'ATIVO CIRCULANTE', '', ''), ('1.1.1', '01', 'S', 3, '1.1', 'DISPONIVEL', '', ''),
    ('1.1.1.01', '01', 'S', 4, '1.1.1', 'CAIXA E BANCOS', '', ''), ('1.1.1.01.001', '01', 'A', 5, '1.1.1.01', 'CAIXA', 'A11', '1.01.01.01.01'),
    ('1.1.1.01.002', '01', 'A', 5, '1.1.1.01', 'BANCO MOVIMENTO', 'A11', '1.01.01.02.01'), ('1.1.2', '01', 'S', 3, '1.1', 'CLIENTES', '', ''),
    ('1.1.2.01', '01', 'S', 4, '1.1.2', 'CLIENTES', '', ''), ('1.1.2.01.001', '01', 'A', 5, '1.1.2.01', 'CLIENTES DIVERSOS', 'A12', '1.01.02.01.01'),
    ('2', '02', 'S', 1, '', 'PASSIVO', '', ''), ('2.1', '02', 'S', 2, '2', 'PASSIVO CIRCULANTE', '', ''), ('2.1.1', '02', 'S', 3, '2.1', 'FORNECEDORES', '', ''),
    ('2.1.1.01', '02', 'S', 4, '2.1.1', 'FORNECEDORES', '', ''), ('2.1.1.01.001', '02', 'A', 5, '2.1.1.01', 'FORNECEDORES DIVERSOS', 'P11', '2.01.01.01.01'),
    ('2.3', '03', 'S', 2, '2', 'PATRIMONIO LIQUIDO', '', ''), ('2.3.1', '03', 'S', 3, '2.3', 'CAPITAL', '', ''), ('2.3.1.01', '03', 'S', 4, '2.3.1', 'CAPITAL SOCIAL', '', ''),
    ('2.3.1.01.001', '03', 'A', 5, '2.3.1.01', 'CAPITAL SUBSCRITO', 'P21', '2.03.01.01.01'), ('2.3.2', '03', 'S', 3, '2.3', 'LUCROS', '', ''),
    ('2.3.2.01', '03', 'S', 4, '2.3.2', 'LUCROS OU PREJUIZOS', '', ''), ('2.3.2.01.001', '03', 'A', 5, '2.3.2.01', 'LUCROS ACUMULADOS', 'P22', '2.03.04.01.01'),
    ('3', '04', 'S', 1, '', 'RESULTADO', '', ''), ('3.1', '04', 'S', 2, '3', 'RECEITAS', '', ''), ('3.1.1', '04', 'S', 3, '3.1', 'RECEITA BRUTA', '', ''),
    ('3.1.1.001', '04', 'A', 4, '3.1.1', 'RECEITA DE VENDAS', 'R1', '3.01.01.01.01'), ('3.2', '04', 'S', 2, '3', 'DESPESAS', '', ''),
    ('3.2.1', '04', 'S', 3, '3.2', 'DESPESAS OPERACIONAIS', '', ''), ('3.2.1.001', '04', 'A', 4, '3.2.1', 'DESPESAS GERAIS', 'R2', '3.11.01.01.01')]
CAIXA, BANCO, CLI, FORN, CAP, LUC, REC, DESP = '1.1.1.01.001', '1.1.1.01.002', '1.1.2.01.001', '2.1.1.01.001', '2.3.1.01.001', '2.3.2.01.001', '3.1.1.001', '3.2.1.001'
ABERTURA = {CAIXA: D('1000.00'), BANCO: D('9000.00'), CAP: D('-10000.00')}


def br(v):
    return f'{abs(v):.2f}'.replace('.', ',')


def lancamentos():
    out, n = [], 0
    for m in range(1, 13):
        for dia, partidas, hist in ((5, [(CLI, D('500.00'), 'D'), (REC, D('500.00'), 'C')], 'VENDA NF {m}'),
                                    (15, [(BANCO, D('500.00'), 'D'), (CLI, D('500.00'), 'C')], 'RECEBIMENTO NF {m}'),
                                    (20, [(DESP, D('200.00'), 'D'), (BANCO, D('200.00'), 'C')], 'PAGAMENTO DESPESAS {m}')):
            n += 1
            out.append({'num': str(n), 'dt': (ANO, m, dia), 'ind': 'N', 'partidas': partidas, 'hist': hist.format(m=m)})
    n += 1
    out.append({'num': str(n), 'dt': (ANO, 12, 31), 'ind': 'E', 'partidas': [(REC, D('6000.00'), 'D'), (LUC, D('6000.00'), 'C')], 'hist': 'ENCERRAMENTO RECEITAS'})
    n += 1
    out.append({'num': str(n), 'dt': (ANO, 12, 31), 'ind': 'E', 'partidas': [(LUC, D('2400.00'), 'D'), (DESP, D('2400.00'), 'C')], 'hist': 'ENCERRAMENTO DESPESAS'})
    return out


def gerar(defeitos=()):
    d = set(defeitos)
    L = lancamentos()
    if 'lancamento_desbalanceado' in d:
        L[0]['partidas'] = [(CLI, D('500.00'), 'D'), (REC, D('450.00'), 'C')]
    if 'conta_inexistente' in d:
        L[2]['partidas'] = [(DESP, D('200.00'), 'D'), ('9.9.9', D('200.00'), 'C')]
    if 'conta_sintetica' in d:
        L[2]['partidas'] = [(DESP, D('200.00'), 'D'), ('1.1.1.01', D('200.00'), 'C')]
    if 'sem_historico' in d:
        L[3]['hist'] = ''
    if 'lancamento_fora_periodo' in d:
        L[4]['dt'] = (ANO + 1, 1, 3)
    if 'sem_encerramento' in d:
        L = [l for l in L if l['ind'] != 'E']
    if 'numero_repetido' in d:
        L[5]['num'] = L[4]['num']
    # saldos mensais a partir dos lançamentos
    mov = defaultdict(lambda: [D(0), D(0)])
    for l in L:
        if l['dt'][0] != ANO or ('lancamento_desbalanceado' in d and l is L[0]):
            pass
        for cta, v, dc in l['partidas']:
            mov[(l['dt'][0], l['dt'][1], cta)][0 if dc == 'D' else 1] += v
    if 'lancamento_desbalanceado' in d:   # o I155 continua "como a Domínio calculou": pelo valor certo
        mov[(ANO, 1, REC)][1] = D('500.00')
    linhas = []
    add = lambda *c: linhas.append('|' + '|'.join(str(x) for x in c) + '|')
    plan_ref = '' if 'sem_plano_referencial' in d else '1'
    add('0000', 'LECD', f'0101{ANO}', f'3112{ANO}', 'EMPRESA TESTE LTDA', CNPJ, 'BA', '', '2927408', '', '', '0', '1', '0', '', '0', '0', '', 'N', 'N', '0', '0', plan_ref)
    add('0001', '0')
    add('0990', '__Q0__')
    add('I001', '0')
    add('I010', 'G', '9.00')
    add('I030', 'TERMO DE ABERTURA', '7', 'DIARIO GERAL', '__QT__', 'EMPRESA TESTE LTDA', '29200000001', CNPJ, f'0101{ANO - 5}', '', 'SALVADOR', f'3112{ANO}')
    for cod, nat, ind, niv, sup, nome, agl, ref in PLANO:
        if 'natureza_diferente' in d and cod == '1.1.2.01.001':
            nat = '02'
        if 'nivel_analitica_3' in d and cod == '1.1.1.01.002':
            niv, sup = 3, '1.1'
        add('I050', f'0101{ANO}', nat, ind, niv, cod, sup, nome)
        if ind == 'A' and plan_ref and not ('sem_mapeamento' in d and cod == CLI):
            add('I051', '', ref)
        if ind == 'A' and agl:
            add('I052', '', agl)
    saldo = dict(ABERTURA)
    for m in range(1, 13):
        ult = calendar.monthrange(ANO, m)[1]
        add('I150', f'01{m:02d}{ANO}', f'{ult}{m:02d}{ANO}')
        for cod, *_ in [p for p in PLANO if p[2] == 'A']:
            ini = saldo.get(cod, D(0))
            dv, cv = mov[(ANO, m, cod)]
            fin = ini + dv - cv
            if 'saldo_quebrado' in d and m == 3 and cod == CAIXA:
                fin += D('10.00')
            if ini == 0 and dv == 0 and cv == 0 and fin == 0:
                continue
            add('I155', cod, '', br(ini), 'D' if ini >= 0 else 'C', br(dv), br(cv), br(fin), 'D' if fin >= 0 else 'C')
            saldo[cod] = fin if not ('saldo_quebrado' in d and m == 3 and cod == CAIXA) else fin - D('10.00')
    for l in L:
        y, m, dd = l['dt']
        tot = sum((v for _, v, dc in l['partidas'] if dc == 'D'), D(0))
        add('I200', l['num'], f'{dd:02d}{m:02d}{y}', br(tot), l['ind'], '')
        for cta, v, dc in l['partidas']:
            add('I250', cta, '', br(v), dc, '', '', l['hist'], '')
    if 'sem_encerramento' not in d:
        add('I350', f'3112{ANO}')
        add('I355', REC, '', '6100,00' if 'i355_diferente' in d else '6000,00', 'C')
        add('I355', DESP, '', '2400,00', 'D')
    add('I990', '__QI__')
    add('J001', '0')
    add('J005', f'0101{ANO}', f'3112{ANO}', '1', '')
    disp = saldo[CAIXA] + saldo[BANCO]
    luc = -saldo.get(LUC, D(0))
    ativo_fin = disp + D('99.00') if 'balanco_errado' in d else disp
    add('J100', 'A', 'T', 1, '', 'A', 'ATIVO', '10000,00', 'D', br(ativo_fin), 'D', '')
    add('J100', 'A1', 'T', 2, 'A', 'A', 'ATIVO CIRCULANTE', '10000,00', 'D', br(ativo_fin), 'D', '')
    add('J100', 'A11', 'D', 3, 'A1', 'A', 'DISPONIVEL', '10000,00', 'D', br(ativo_fin), 'D', '')
    add('J100', 'A12', 'D', 3, 'A1', 'A', 'CLIENTES', '0,00', 'D', br(saldo[CLI]), 'D', '')
    add('J100', 'P', 'T', 1, '', 'P', 'PASSIVO', '10000,00', 'C', br(10000 + luc), 'C', '')
    add('J100', 'P1', 'T', 2, 'P', 'P', 'PASSIVO CIRCULANTE', '0,00', 'C', '0,00', 'C', '')
    add('J100', 'P11', 'D', 3, 'P1', 'P', 'FORNECEDORES', '0,00', 'C', '0,00', 'C', '')
    add('J100', 'P2', 'T', 2, 'P', 'P', 'PATRIMONIO LIQUIDO', '10000,00', 'C', br(10000 + luc), 'C', '')
    add('J100', 'P21', 'D', 3, 'P2', 'P', 'CAPITAL', '10000,00', 'C', '10000,00', 'C', '')
    add('J100', 'P22', 'D', 3, 'P2', 'P', 'LUCROS ACUMULADOS', '0,00', 'C', br(luc), 'C', '')
    add('J150', '1', 'R1', 'D', 1, '', 'RECEITA DE VENDAS', '0,00', 'C', '6000,00', 'C', 'R', '')
    add('J150', '2', 'R2', 'D', 1, '', 'DESPESAS GERAIS', '0,00', 'D', '2400,00', 'D', 'D', '')
    add('J150', '3', 'RL', 'T', 1, '', 'LUCRO DO EXERCICIO', '0,00', 'C', '3600,00', 'C', 'R', '')
    add('J900', 'TERMO DE ENCERRAMENTO', '7', 'DIARIO GERAL', 'EMPRESA TESTE LTDA', '__QT__', f'0101{ANO}', f'3112{ANO}')
    if 'sem_contador' not in d:
        add('J930', 'CONTADOR TESTE', '52998224725', 'Contador', '900', '1BA012345', 'c@x.com', '7130000000', 'BA', 'BA/2026/000123', '31122099', 'N')
    add('J930', 'SOCIO TESTE', '11144477735', 'Administrador', '205', '', '', '', '', '', '', 'S')
    add('J990', '__QJ__')
    # bloco 9
    regs = defaultdict(int)
    for l in linhas:
        regs[l.split('|')[1]] += 1
    corpo9 = ['|9001|0|'] + [f'|9900|{r}|{q}|' for r, q in regs.items()]
    n9900 = len(corpo9) - 1 + 4      # + 9900 de 9001/9900/9990/9999
    corpo9 += ['|9900|9001|1|', f'|9900|9900|{n9900}|', '|9900|9990|1|', '|9900|9999|1|']
    linhas += corpo9 + ['|9990|__Q9__|', '|9999|__QT__|']
    tot = len(linhas)
    blocos = defaultdict(int)
    for l in linhas:
        blocos[l.split('|')[1][0]] += 1
    out = []
    for l in linhas:
        l = l.replace('__QT__', str(tot + (1 if 'linhas_erradas' in d else 0)))
        for b in '0IJ9':
            l = l.replace(f'__Q{b}__', str(blocos[b]))
        out.append(l)
    if 'linha_quebrada' in d:
        out.insert(60, 'continuação de histórico sem barra')
    return ('\r\n'.join(out) + '\r\n').encode('latin-1')
