"""Planilha do Conciliador de Razão: composição do saldo em aberto, pronta para conferir ou mandar
ao cliente.

Abas:
  Resumo                    números do Razão, quanto está conciliado, idade do saldo em aberto,
                            em aberto por mês e a conferência com o saldo final do relatório
  Em aberto                 lançamentos não conciliados (tabela do Excel, com filtro e total
                            que acompanha o filtro), saldo acumulado e dias em aberto
  Conciliações              uma linha por conciliação feita (tipo, quantidades, totais, diferença)
  Lançamentos conciliados   cada lançamento conciliado, com o número da conciliação

Os totais do Resumo são fórmulas sobre a aba "Em aberto": se o contador apagar ou corrigir uma
linha ali, o Resumo acompanha. Decimal na origem; nada é arredondado.
"""
from __future__ import annotations
from texto_pt import seguro

import io
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

FONTE = 'Arial'
TINTA, AZUL, AMARELO, CINZA, LINHA = '121A2B', '2F4BD8', 'FFE066', '5B6475', 'D5D9E0'
FUNDO_SUAVE, AZUL_SUAVE, VERMELHO_SUAVE, VERDE = 'F2F3F5', 'EBEEFC', 'FCE8E1', '1E7F55'
MOEDA = '#,##0.00;(#,##0.00);"–"'
INTEIRO = '#,##0;(#,##0);"–"'
PCT = '0.0%;(0.0%);"–"'
DATA = 'DD/MM/YYYY'
ANTERIOR = 'Saldo anterior ao período'
FAIXAS = [(0, 30, 'Até 30 dias'), (31, 60, '31 a 60 dias'), (61, 90, '61 a 90 dias'), (91, 180, '91 a 180 dias'),
          (181, 365, '181 a 365 dias'), (366, 100000, 'Mais de 1 ano')]
TIPOS = {'automatica': 'Automática', 'sugestao': 'Sugestão aceita', 'combinacao': 'Combinação', 'manual': 'Manual',
         'nota': 'Pela nota', 'saldo_anterior': 'Saldo anterior', 'entre_contas': 'Entre contas (reclassificar no sistema contábil)'}
MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

fino = Side(style='thin', color=LINHA)
grosso = Side(style='medium', color=TINTA)


def f(size=10, bold=False, color=TINTA, italic=False):
    return Font(name=FONTE, size=size, bold=bold, color=color, italic=italic)


def _num(txt):
    """'107619' vira número (sem o triângulo verde de 'número como texto'); o resto fica texto."""
    t = str(txt or '').strip()
    return int(t) if t.isdigit() and len(t) < 15 else (t or None)


def _faixa(dias):
    return next(n for a, b, n in FAIXAS if a <= dias <= b)


def _cabecalho(ws, empresa, cnpj, c, titulo, ultima_col):
    ws.sheet_view.showGridLines = False
    ws['A1'] = empresa; ws['A1'].font = f(14, True)
    ws['A2'] = titulo; ws['A2'].font = f(11, False, AZUL, )
    ws['A3'] = (f"CNPJ {cnpj} · conta {c['conta']} – {c['classificacao']} {c['nome']} · Razão de {c['inicio']} a {c['fim']}"
                f" · gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    ws['A3'].font = f(9, color=CINZA)
    for col in range(1, ultima_col + 1):
        ws.cell(4, col).border = Border(top=Side(style='medium', color=AZUL))
    ws.row_dimensions[1].height = 22


def _imprimir(ws, linhas_titulo, paisagem=True):
    ws.page_setup.orientation = 'landscape' if paisagem else 'portrait'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = linhas_titulo
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.oddFooter.left.text = '&A'; ws.oddFooter.right.text = 'Página &P de &N'
    ws.oddFooter.left.size = ws.oddFooter.right.size = 8


def gerar(empresa, cnpj, c, itens, ativas, resumo, notas=None, revisao=None, pessoas=None):
    from razao_v14 import SITUACOES
    notas = notas or {}
    cnpj_fmt = f'{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}' if len(cnpj) == 14 else cnpj
    fim = date.fromisoformat('-'.join(reversed(c['fim'].split('/'))))
    wb = Workbook()
    res = wb.active; res.title = 'Resumo'
    ab = wb.create_sheet('Em aberto')
    conc = wb.create_sheet('Conciliações')
    det = wb.create_sheet('Lançamentos conciliados')
    pes = wb.create_sheet('Por pessoa', 2) if pessoas and pessoas.get('pessoas') else None

    # ------------------------------------------------------------------ Em aberto
    _cabecalho(ab, empresa, cnpj_fmt, c, 'Composição do saldo em aberto', 11)
    cab = ['Data', 'Mês', 'Número', 'Histórico', 'C/Part.', 'Débito', 'Crédito', 'Saldo acumulado', 'Dias em aberto', 'Idade', 'Situação / observação']
    H = 6
    ab['A5'] = 'Saldo acumulado = saldo anterior ainda não abatido + débitos − créditos em aberto, na ordem das datas. Dias em aberto contados até o fim do Razão.'
    ab['A5'].font = f(8.5, color=CINZA, italic=True)
    for i, t in enumerate(cab, 1):
        cell = ab.cell(H, i, t); cell.font = f(10, True, 'FFFFFF'); cell.fill = PatternFill('solid', fgColor=TINTA)
        cell.alignment = Alignment(horizontal='right' if i in (6, 7, 8, 9) else 'left', vertical='center', wrap_text=True)
    ab.row_dimensions[H].height = 30
    abertos = sorted((x for x in itens if x['conciliacao'] is None and not (x.get('anterior') and Decimal(x.get('restante', '0')) == 0)),
                     key=lambda x: (x['data'], x.get('i', -1)))
    r = H + 1
    for x in abertos:
        v = Decimal(x['restante']) if x.get('anterior') else Decimal(x['valor'])
        d = date.fromisoformat(x['data']); dias = (fim - d).days
        ab.cell(r, 1, d); ab.cell(r, 2, f'{MESES[d.month - 1]}/{d.year}')
        ab.cell(r, 3, _num(x['numero'])); ab.cell(r, 4, 'Saldo anterior ainda não abatido' if x.get('anterior') else seguro(x['historico']))
        ab.cell(r, 5, _num(x['contrapartida']))
        ab.cell(r, 6, v if x['lado'] == 'D' else None); ab.cell(r, 7, v if x['lado'] == 'C' else None)
        ab.cell(r, 8, f'=F{r}-G{r}' if r == H + 1 else f'=H{r - 1}+F{r}-G{r}')
        ab.cell(r, 9, None if x.get('anterior') else dias); ab.cell(r, 10, ANTERIOR if x.get('anterior') else _faixa(dias))
        nt = notas.get(x['k'])
        if nt: ab.cell(r, 11, ' – '.join(v for v in (SITUACOES.get(nt['status'], ''), nt['nota']) if v))
        if x.get('anterior'):
            for col in range(1, 12): ab.cell(r, col).font = f(10, True)
        r += 1
    ult = max(r - 1, H + 1)
    if r == H + 1:   # nada em aberto: uma linha vazia mantém a tabela válida
        ab.cell(r, 4, 'Nada em aberto: todo o Razão está conciliado.'); r += 1
    for row in ab.iter_rows(min_row=H + 1, max_row=ult):
        row[0].number_format = DATA
        for cell in row[5:8]: cell.number_format = MOEDA
        row[8].number_format = INTEIRO
        for cell in row:
            if cell.font.bold is not True: cell.font = f(10)
        row[2].alignment = row[4].alignment = Alignment(horizontal='left')
    tab = Table(displayName='EmAberto', ref=f'A{H}:K{ult}')
    tab.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True)
    ab.add_table(tab)
    # total que acompanha o filtro (SUBTOTAL ignora as linhas escondidas)
    t = ult + 2
    ab.cell(t, 4, 'Total em aberto (linhas visíveis)').font = f(10, True)
    ab.cell(t, 6, f'=SUBTOTAL(109,F{H + 1}:F{ult})'); ab.cell(t, 7, f'=SUBTOTAL(109,G{H + 1}:G{ult})')
    ab.cell(t + 1, 4, 'Saldo em aberto (débitos − créditos)').font = f(10, True)
    ab.cell(t + 1, 8, f'=F{t}-G{t}')
    for row in (t, t + 1):
        for col in range(1, 12):
            cell = ab.cell(row, col); cell.border = Border(top=fino if row == t + 1 else grosso)
            if col in (6, 7, 8): cell.number_format = MOEDA; cell.font = f(10, True)
    ab.cell(t + 1, 8).fill = PatternFill('solid', fgColor=AMARELO)
    # idade: mais de 180 dias em vermelho claro; barra de dados nos dias
    ab.conditional_formatting.add(f'I{H + 1}:I{ult}', DataBarRule(start_type='num', start_value=0, end_type='max', color='C9D1F6', showValue=True))
    ab.conditional_formatting.add(f'J{H + 1}:J{ult}', CellIsRule(operator='equal', formula=['"Mais de 1 ano"'], fill=PatternFill('solid', fgColor=VERMELHO_SUAVE)))
    ab.conditional_formatting.add(f'J{H + 1}:J{ult}', CellIsRule(operator='equal', formula=['"181 a 365 dias"'], fill=PatternFill('solid', fgColor='FFF5DE')))
    for col, w in zip('ABCDEFGHIJK', (11.5, 10, 10, 62, 8, 15, 15, 16, 10, 22, 30)):
        ab.column_dimensions[col].width = w
    ab.freeze_panes = f'A{H + 1}'
    _imprimir(ab, f'{H}:{H}')
    AB = f"'Em aberto'!"; FA, GA, JA, BA = (f"{AB}${l}${H + 1}:${l}${ult}" for l in 'FGJB')

    # ------------------------------------------------------------------ Resumo
    _cabecalho(res, empresa, cnpj_fmt, c, 'Resumo do Conciliador de Razão', 6)
    for col, w in zip('ABCDEF', (34, 18, 18, 18, 14, 4)): res.column_dimensions[col].width = w

    def secao(row, titulo):
        res.cell(row, 1, titulo).font = f(11, True, AZUL)
        for col in range(1, 6): res.cell(row, col).border = Border(bottom=Side(style='thin', color=AZUL))
        return row + 1

    def par(row, rotulo, valor, fmt=MOEDA, bold=False, fill=None, nota=None):
        res.cell(row, 1, rotulo).font = f(10, bold)
        v = res.cell(row, 2, valor); v.number_format = fmt; v.font = f(10, bold); v.alignment = Alignment(horizontal='right')
        if fill: v.fill = PatternFill('solid', fgColor=fill)
        if nota: res.cell(row, 3, nota).font = f(8.5, color=CINZA, italic=True)
        return row + 1

    r = secao(6, 'Razão do período')
    r = par(r, 'Saldo anterior', Decimal(c['saldo_anterior']))
    r = par(r, '(+) Débitos do período', Decimal(c['total_debito']))
    r = par(r, '(−) Créditos do período', Decimal(c['total_credito']))
    r_final = r; r = par(r, 'Saldo final do Razão', Decimal(c['saldo_final']), bold=True, nota='positivo = devedor (D); negativo = credor (C)')
    r += 1
    r = secao(r, 'Conciliação')
    total_l = resumo['itens']; abertos_l = resumo['itens_abertos']
    r = par(r, 'Lançamentos no Razão', total_l, INTEIRO)
    r_conc = r; r = par(r, 'Lançamentos conciliados', total_l - abertos_l, INTEIRO)
    r = par(r, '% conciliado', f'=IFERROR(B{r_conc}/B{r_conc - 1},0)', PCT, bold=True)
    r = par(r, 'Conciliações feitas', len(ativas), INTEIRO)
    r += 1
    r = secao(r, 'Saldo em aberto')
    r_d = r; r = par(r, 'Débitos em aberto', f'=SUM({FA})', nota='inclui o saldo anterior ainda não abatido')
    r_c = r; r = par(r, 'Créditos em aberto', f'=SUM({GA})')
    r_sa = r; r = par(r, 'Saldo em aberto', f'=B{r_d}-B{r_c}', bold=True, fill=AMARELO)
    r_dj = r; r = par(r, 'Diferenças justificadas em conciliações', Decimal(resumo['diferencas_justificadas']), nota='conciliações feitas com diferença e justificativa')
    # v3.0.20: conciliado com lançamento de outra conta (ex.: pagamento no Adiantamento × nota no fornecedor)
    r_ec = r; r = par(r, 'Conciliado com outras contas', Decimal(resumo.get('entre_contas') or 0), nota='reclassificar no sistema contábil (ver aba Conciliações)')
    r_chk = r
    res.cell(r, 1, 'Confere com o saldo final do Razão?').font = f(10, True)
    k = res.cell(r, 2, f'=IF(ROUND(B{r_sa}+B{r_dj}+B{r_ec}-B{r_final},2)=0,"Sim","Não – diferença de "&TEXT(B{r_sa}+B{r_dj}+B{r_ec}-B{r_final},"#,##0.00"))')
    k.font = f(10, True); k.alignment = Alignment(horizontal='right')
    res.conditional_formatting.add(f'B{r_chk}', CellIsRule(operator='equal', formula=['"Sim"'], font=Font(name=FONTE, bold=True, color=VERDE)))
    res.cell(r, 3, 'saldo em aberto + diferenças justificadas + conciliado com outras contas = saldo final').font = f(8.5, color=CINZA, italic=True)
    r += 2

    # idade do saldo
    r = secao(r, 'Idade do saldo em aberto (dias do lançamento até o fim do Razão)')
    for i, t in enumerate(['Faixa', 'Débitos', 'Créditos', 'Líquido', '% dos débitos'], 1):
        cell = res.cell(r, i, t); cell.font = f(9.5, True, 'FFFFFF'); cell.fill = PatternFill('solid', fgColor=TINTA)
        cell.alignment = Alignment(horizontal='left' if i == 1 else 'right')
    r += 1; r0 = r
    nomes = [n for _, _, n in FAIXAS] + [ANTERIOR]
    for nome in nomes:
        res.cell(r, 1, nome).font = f(10)
        res.cell(r, 2, f'=SUMIFS({FA},{JA},A{r})')
        res.cell(r, 3, f'=SUMIFS({GA},{JA},A{r})')
        res.cell(r, 4, f'=B{r}-C{r}')
        res.cell(r, 5, f'=IFERROR(B{r}/B${r0 + len(nomes)},0)')
        r += 1
    res.cell(r, 1, 'Total').font = f(10, True)
    for col, l in ((2, 'B'), (3, 'C'), (4, 'D')): res.cell(r, col, f'=SUM({l}{r0}:{l}{r - 1})')
    res.cell(r, 5, f'=IFERROR(B{r}/B{r},0)')
    for row in range(r0, r + 1):
        for col in range(2, 5): res.cell(row, col).number_format = MOEDA; res.cell(row, col).font = f(10, row == r)
        res.cell(row, 5).number_format = PCT; res.cell(row, 5).font = f(10, row == r)
        for col in range(1, 6): res.cell(row, col).border = Border(bottom=fino, top=grosso if row == r else None)
    res.conditional_formatting.add(f'E{r0}:E{r - 1}', DataBarRule(start_type='num', start_value=0, end_type='num', end_value=1, color='C9D1F6', showValue=True))
    r += 2

    # em aberto por mês
    meses = []
    for x in abertos:
        d = date.fromisoformat(x['data']); m = f'{MESES[d.month - 1]}/{d.year}'
        if m not in meses: meses.append(m)
    r = secao(r, 'Em aberto por mês do lançamento')
    for i, t in enumerate(['Mês', 'Débitos', 'Créditos', 'Líquido', 'Lançamentos'], 1):
        cell = res.cell(r, i, t); cell.font = f(9.5, True, 'FFFFFF'); cell.fill = PatternFill('solid', fgColor=TINTA)
        cell.alignment = Alignment(horizontal='left' if i == 1 else 'right')
    r += 1; m0 = r
    for m in meses:
        res.cell(r, 1, m).font = f(10)
        res.cell(r, 2, f'=SUMIFS({FA},{BA},A{r})'); res.cell(r, 3, f'=SUMIFS({GA},{BA},A{r})')
        res.cell(r, 4, f'=B{r}-C{r}'); res.cell(r, 5, f'=COUNTIFS({BA},A{r})')
        r += 1
    res.cell(r, 1, 'Total').font = f(10, True)
    for col, l in ((2, 'B'), (3, 'C'), (4, 'D'), (5, 'E')): res.cell(r, col, f'=SUM({l}{m0}:{l}{r - 1})' if meses else 0)
    for row in range(m0, r + 1):
        for col in range(2, 5): res.cell(row, col).number_format = MOEDA; res.cell(row, col).font = f(10, row == r)
        res.cell(row, 5).number_format = INTEIRO; res.cell(row, 5).font = f(10, row == r)
        for col in range(1, 6): res.cell(row, col).border = Border(bottom=fino, top=grosso if row == r else None)
    r += 2
    if revisao:
        em = revisao['em']
        try: em = datetime.fromisoformat(em).astimezone().strftime('%d/%m/%Y %H:%M')
        except (ValueError, TypeError): pass
        res.cell(r, 1, f"Revisada por {revisao['revisor']} em {em}" + (' — houve mudanças depois da revisão' if revisao.get('mudou') else '')).font = f(10, True, 'C8372D' if revisao.get('mudou') else VERDE)
        r += 1
    if notas:
        cont = {}
        for nt in notas.values(): cont[nt['status'] or 'sem'] = cont.get(nt['status'] or 'sem', 0) + 1
        res.cell(r, 1, 'Lançamentos anotados: ' + ' · '.join(f"{SITUACOES.get(k, 'só observação')} {v}" for k, v in cont.items())).font = f(10)
        r += 1
    r += 1
    res.cell(r, 1, 'Conciliações feitas no Saldovera: nenhum lançamento foi alterado no sistema contábil.').font = f(8.5, color=CINZA, italic=True)
    _imprimir(res, None, paisagem=False)

    # ------------------------------------------------------------------ Conciliações
    _cabecalho(conc, empresa, cnpj_fmt, c, 'Conciliações feitas', 9)
    por_k = {x['k']: x for x in itens}
    cabc = ['Nº', 'Tipo', 'Datas', 'Débitos (qtde)', 'Débitos (R$)', 'Créditos (qtde)', 'Créditos (R$)', 'Diferença', 'Justificativa', 'Feita em']
    for i, t in enumerate(cabc, 1):
        cell = conc.cell(6, i, t); cell.font = f(10, True, 'FFFFFF'); cell.fill = PatternFill('solid', fgColor=TINTA)
        cell.alignment = Alignment(horizontal='right' if i in (1, 4, 5, 6, 7, 8) else 'left')
    validas = [m for m in ativas if all(k in por_k for k in m['debitos'] + m['creditos'])]
    validas.sort(key=lambda m: min(por_k[k]['data'] for k in m['debitos'] + m['creditos']))
    numero = {}
    r = 7
    for n, m in enumerate(validas, 1):
        numero[m['id']] = n
        ds = sorted({por_k[k]['data'] for k in m['debitos'] + m['creditos']})
        datas = '–'.join(sorted({date.fromisoformat(ds[0]).strftime('%d/%m/%Y'), date.fromisoformat(ds[-1]).strftime('%d/%m/%Y')}, key=lambda s: s[6:] + s[3:5] + s[:2]))
        vd = sum((Decimal(por_k[k]['valor']) for k in m['debitos']), Decimal(0)); vc = sum((Decimal(por_k[k]['valor']) for k in m['creditos']), Decimal(0))
        em = (m.get('criado_em') or '')[:16].replace('T', ' ')
        try: em = datetime.fromisoformat(m['criado_em']).astimezone().strftime('%d/%m/%Y %H:%M')
        except (ValueError, KeyError, TypeError): pass
        vals = [n, TIPOS.get(m['tipo'], m['tipo']), datas, len(m['debitos']), vd, len(m['creditos']), vc, Decimal(m['diferenca']), m['nota'] or None, em]
        for i, v in enumerate(vals, 1):
            cell = conc.cell(r, i, v); cell.font = f(10)
            if i in (5, 7, 8): cell.number_format = MOEDA
        if Decimal(m['diferenca']): conc.cell(r, 8).fill = PatternFill('solid', fgColor='FFF5DE')
        r += 1
    if validas:
        tc = Table(displayName='Conciliacoes', ref=f'A6:J{r - 1}'); tc.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True); conc.add_table(tc)
        conc.cell(r + 1, 2, 'Total').font = f(10, True)
        for col, l in ((4, 'D'), (5, 'E'), (6, 'F'), (7, 'G'), (8, 'H')):
            cell = conc.cell(r + 1, col, f'=SUBTOTAL(109,{l}7:{l}{r - 1})'); cell.font = f(10, True); cell.border = Border(top=grosso)
            cell.number_format = MOEDA if col in (5, 7, 8) else INTEIRO
    else:
        conc.cell(7, 3, 'Nenhuma conciliação feita ainda.').font = f(10, italic=True, color=CINZA)
    for col, w in zip('ABCDEFGHIJ', (6, 16, 24, 9, 16, 9, 16, 13, 40, 17)): conc.column_dimensions[col].width = w
    conc.freeze_panes = 'A7'; _imprimir(conc, '6:6')

    # ------------------------------------------------------------------ Lançamentos conciliados
    _cabecalho(det, empresa, cnpj_fmt, c, 'Lançamentos conciliados (por conciliação)', 8)
    cabd = ['Conciliação', 'Tipo', 'Data', 'Número', 'Histórico', 'C/Part.', 'Débito', 'Crédito']
    for i, t in enumerate(cabd, 1):
        cell = det.cell(6, i, t); cell.font = f(10, True, 'FFFFFF'); cell.fill = PatternFill('solid', fgColor=TINTA)
        cell.alignment = Alignment(horizontal='right' if i in (1, 7, 8) else 'left')
    r = 7
    for m in validas:
        for lado, ks in (('D', m['debitos']), ('C', m['creditos'])):
            for k in sorted(ks, key=lambda k: por_k[k]['data']):
                x = por_k[k]; v = Decimal(x['valor'])
                vals = [numero[m['id']], TIPOS.get(m['tipo'], m['tipo']), date.fromisoformat(x['data']), _num(x['numero']),
                        'Saldo anterior' if x.get('anterior') else x['historico'], _num(x['contrapartida']), v if lado == 'D' else None, v if lado == 'C' else None]
                for i, val in enumerate(vals, 1):
                    cell = det.cell(r, i, val); cell.font = f(10)
                det.cell(r, 3).number_format = DATA; det.cell(r, 7).number_format = det.cell(r, 8).number_format = MOEDA
                det.cell(r, 4).alignment = det.cell(r, 6).alignment = Alignment(horizontal='left')
                r += 1
    if r > 7:
        td = Table(displayName='Conciliados', ref=f'A6:H{r - 1}'); td.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True); det.add_table(td)
    for col, w in zip('ABCDEFGH', (11, 16, 11.5, 10, 64, 8, 15, 15)): det.column_dimensions[col].width = w
    det.freeze_panes = 'A7'; _imprimir(det, '6:6')

    # ------------------------------------------------------------------ Por pessoa (v1.9)
    if pes is not None:
        _cabecalho(pes, empresa, cnpj_fmt, c, 'Saldo em aberto por cliente ou fornecedor', 11)
        lado = 'débito' if pessoas['lado_natural'] == 'D' else 'crédito'
        pes['A5'] = (f'Pessoa lida do histórico de cada lançamento em aberto. Idade calculada no lado natural da conta ({lado}), '
                     'em dias até o fim do Razão. CPF/CNPJ sem nome no histórico aparecem como estão.')
        pes['A5'].font = f(8.5, color=CINZA, italic=True)
        cab = ['Pessoa', 'Lançamentos', 'Débitos em aberto', 'Créditos em aberto', 'Saldo', 'Mais antigo', 'Até 30 dias', '31 a 60', '61 a 90', 'Mais de 90', '% do saldo']
        H = 6
        for i, t in enumerate(cab, 1):
            cell = pes.cell(H, i, t); cell.font = f(10, True, 'FFFFFF'); cell.fill = PatternFill('solid', fgColor=TINTA)
            cell.alignment = Alignment(horizontal='left' if i == 1 else 'right', vertical='center', wrap_text=True)
        pes.row_dimensions[H].height = 30
        r = H + 1
        lista = pessoas['pessoas']
        for g in lista:
            fx = g['faixas']
            vals = [g['nome'], g['itens'], float(Decimal(g['debito_aberto'])), float(Decimal(g['credito_aberto'])), None,
                    date.fromisoformat(g['mais_antigo']) if g['mais_antigo'] else None,
                    float(Decimal(fx['ate30'])), float(Decimal(fx['d31_60'])), float(Decimal(fx['d61_90'])), float(Decimal(fx['mais90'])), None]
            for i, v in enumerate(vals, 1):
                cell = pes.cell(r, i, v); cell.font = f(10, italic=g['anterior'] and i == 1)
                if i in (3, 4, 5, 7, 8, 9, 10): cell.number_format = MOEDA
                if i == 6: cell.number_format = 'DD/MM/YYYY'
            pes.cell(r, 5, f'=C{r}-D{r}' if pessoas['lado_natural'] == 'D' else f'=D{r}-C{r}').number_format = MOEDA
            r += 1
        ult = r - 1
        for rr in range(H + 1, ult + 1):
            x = pes.cell(rr, 11, f'=IF(SUM($E${H + 1}:$E${ult})=0,0,E{rr}/SUM($E${H + 1}:$E${ult}))'); x.number_format = '0.0%'; x.font = f(9, color=CINZA)
        tp = Table(displayName='PorPessoa', ref=f'A{H}:K{ult}'); tp.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True); pes.add_table(tp)
        t = ult + 2
        pes.cell(t, 1, 'Total (linhas visíveis)').font = f(10, True)
        for col in (2, 3, 4, 5, 7, 8, 9, 10):
            L = get_column_letter(col); x = pes.cell(t, col, f'=SUBTOTAL(109,{L}{H + 1}:{L}{ult})'); x.font = f(10, True)
            x.number_format = MOEDA if col != 2 else '0'
        for col in range(1, 12): pes.cell(t, col).border = Border(top=Side(style='medium', color=TINTA))
        pes.conditional_formatting.add(f'J{H + 1}:J{ult}', CellIsRule(operator='greaterThan', formula=['0'], fill=PatternFill('solid', fgColor=VERMELHO_SUAVE)))
        for col, w in zip('ABCDEFGHIJK', (46, 12, 17, 17, 17, 12, 15, 15, 15, 15, 10)): pes.column_dimensions[col].width = w
        pes.freeze_panes = f'B{H + 1}'; _imprimir(pes, f'{H}:{H}')

    wb.active = 0
    for ws in wb.worksheets: ws.sheet_view.zoomScale = 100
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
