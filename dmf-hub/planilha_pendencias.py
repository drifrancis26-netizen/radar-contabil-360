"""Planilha de pendências para o cliente (v1.0.9g).

Quando nem o financeiro nem as notas explicam um movimento do banco, o escritório envia
ao cliente uma planilha com os lançamentos SEM contrapartida; o cliente descreve cada
operação e devolve. A volta é importada no Hub: a descrição aparece no lançamento e entra
no histórico — a conta continua sendo escolhida e aprovada pelo contador.

Funções puras: `montar(...)` devolve os bytes do .xlsx; `ler(...)` devolve as respostas.
A identificação de cada linha (Ref = posição no extrato) vem conferida com data e valor,
e a aba oculta `_dmf` amarra o arquivo à empresa e ao extrato de origem.
"""
from __future__ import annotations
import io
from datetime import date
from decimal import Decimal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

TIPOS = ['Pagamento a fornecedor', 'Recebimento de cliente', 'Despesa da empresa', 'Imposto ou taxa',
         'Folha / pró-labore', 'Empréstimo ou financiamento', 'Aplicação ou resgate',
         'Transferência entre contas da empresa', 'Retirada ou aporte de sócio',
         'Adiantamento', 'Devolução / estorno', 'Outro (explique na descrição)']

TINTA = '17201C'
SUAVE = '6B7671'
LINHA = 'E3E7E5'
MARCA = '0E4D40'
FUNDO_MARCA = 'EEF4F1'
PREENCHER = 'FFF8E1'
BORDA_PREENCHER = 'E9C46A'
ENTRADA = '1F6F4A'
SAIDA = '9B2C2C'

COLUNAS = [  # chave, título, largura, preenchida pelo cliente
    ('ref', 'Ref.', 7, False), ('data', 'Data', 11, False), ('banco', 'Histórico no banco', 38, False),
    ('parte', 'Quem (segundo o banco/financeiro)', 30, False), ('entrada', 'Entrada (R$)', 16, False),
    ('saida', 'Saída (R$)', 16, False), ('tipo', 'Tipo da operação', 30, True),
    ('descricao', 'O que foi esta operação?', 46, True), ('documento', 'Nº da nota / documento', 18, True),
    ('obs', 'Observação', 30, True)]


def _iso(d):
    y, m, dd = (int(x) for x in str(d)[:10].split('-'))
    return date(y, m, dd)


def montar(empresa, cnpj, conta, periodo, itens, meta):
    """itens: [{'bank_row', 'date', 'amount', 'description', 'party', 'fin_description'}]
    meta: {'company_id', 'bank_upload_id'} — gravado na aba oculta para conferir a volta."""
    itens = sorted(itens, key=lambda i: (str(i['date']), int(i['bank_row'])))
    wb = Workbook()
    ws = wb.active
    ws.title = 'Lançamentos'
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 100
    fino = Side(style='thin', color=LINHA)
    base = Font(name='Calibri', size=11, color=TINTA)

    # cabeçalho editorial
    ws['A1'] = 'Lançamentos para identificar'
    ws['A1'].font = Font(name='Calibri', size=18, bold=True, color=TINTA)
    ws['A2'] = f'{empresa} · CNPJ {cnpj}'
    ws['A2'].font = Font(name='Calibri', size=11, color=SUAVE)
    ws['A3'] = f'{conta} · {periodo}'
    ws['A3'].font = Font(name='Calibri', size=11, color=SUAVE)
    ent = sum(Decimal(str(i['amount'])) for i in itens if Decimal(str(i['amount'])) > 0)
    sai = -sum(Decimal(str(i['amount'])) for i in itens if Decimal(str(i['amount'])) < 0)
    ws['A5'] = (f'Encontramos {len(itens)} movimentos no extrato que não conseguimos identificar pelos '
                f'relatórios. Preencha as colunas em amarelo — principalmente "O que foi esta operação?" — '
                f'e devolva este arquivo. Não altere as colunas cinzas nem a ordem das linhas.')
    ws['A5'].font = Font(name='Calibri', size=11, color=TINTA)
    ws['A5'].alignment = Alignment(wrap_text=True, vertical='top')
    ws.merge_cells('A5:J5')
    ws.row_dimensions[5].height = 34
    resumo = [('Movimentos', len(itens), None), ('Entradas', float(ent), ENTRADA), ('Saídas', float(sai), SAIDA)]
    for k, (rot, val, cor) in enumerate(resumo):
        c = 1 + k * 2
        ws.cell(7, c, rot).font = Font(name='Calibri', size=9, color=SUAVE, bold=True)
        v = ws.cell(8, c, val)
        v.font = Font(name='Calibri', size=14, bold=True, color=cor or TINTA)
        if cor:
            v.number_format = '#,##0.00'
            v.alignment = Alignment(horizontal='left')

    # tabela
    H = 10
    for j, (_, titulo, larg, cliente) in enumerate(COLUNAS, 1):
        c = ws.cell(H, j, titulo)
        c.font = Font(name='Calibri', size=10, bold=True, color='FFFFFF' if not cliente else TINTA)
        c.fill = PatternFill('solid', fgColor=MARCA if not cliente else 'F4D58D')
        c.alignment = Alignment(vertical='center', wrap_text=True, horizontal='right' if j in (5, 6) else 'left', indent=0 if j in (5, 6) else 1)
        ws.column_dimensions[get_column_letter(j)].width = larg
    ws.row_dimensions[H].height = 30
    dv = DataValidation(type='list', formula1='"' + ','.join(TIPOS) + '"', allow_blank=True,
                        showErrorMessage=False, promptTitle='Tipo da operação',
                        prompt='Escolha na lista ou deixe em branco e explique na descrição.')
    ws.add_data_validation(dv)
    for n, it in enumerate(itens):
        r = H + 1 + n
        v = Decimal(str(it['amount']))
        from texto_pt import seguro
        vals = {'ref': int(it['bank_row']), 'data': _iso(it['date']), 'banco': seguro(it.get('description', '')),
                'parte': seguro(it.get('party') or ''), 'entrada': float(v) if v > 0 else None, 'saida': float(-v) if v < 0 else None,
                'tipo': None, 'descricao': None, 'documento': None, 'obs': None}
        listra = PatternFill('solid', fgColor='F7F9F8') if n % 2 else None
        for j, (k, _, _, cliente) in enumerate(COLUNAS, 1):
            c = ws.cell(r, j, vals[k])
            c.font = base if k not in ('ref',) else Font(name='Calibri', size=9, color=SUAVE)
            c.border = Border(bottom=fino, left=Side(style='thin', color=BORDA_PREENCHER) if cliente else None,
                              right=Side(style='thin', color=BORDA_PREENCHER) if cliente else None)
            c.alignment = Alignment(vertical='top', wrap_text=k in ('banco', 'parte', 'descricao', 'obs'), indent=1 if j not in (5, 6) else 0)
            if cliente:
                c.fill = PatternFill('solid', fgColor=PREENCHER)
                c.protection = Protection(locked=False)
            elif listra:
                c.fill = listra
            if k == 'data':
                c.number_format = 'dd/mm/yyyy'
            if k in ('entrada', 'saida'):
                c.number_format = '#,##0.00;-#,##0.00;""'
                c.font = Font(name='Calibri', size=11, color=ENTRADA if k == 'entrada' else SAIDA)
        dv.add(f'G{r}')
        ws.row_dimensions[r].height = 30
    fim = H + len(itens)
    ws.freeze_panes = ws.cell(H + 1, 3)
    if itens:
        ws.auto_filter.ref = f'A{H}:{get_column_letter(len(COLUNAS))}{fim}'
    ws.print_title_rows = f'{H}:{H}'
    ws.page_setup.orientation = 'landscape'
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    # protege só o que o cliente não deve mexer; ordenar e filtrar continuam liberados
    ws.protection.sheet = True
    ws.protection.autoFilter = False
    ws.protection.sort = False
    ws.protection.formatColumns = False
    ws.protection.formatRows = False

    m = wb.create_sheet('_dmf')
    for i, (k, v) in enumerate([('tipo', 'pendencias_cliente_v1'), ('company_id', meta['company_id']),
                                ('bank_upload_id', meta['bank_upload_id']), ('linha_cabecalho', H)], 1):
        m.cell(i, 1, k); m.cell(i, 2, v)
    m.sheet_state = 'hidden'
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ler(raw):
    """Devolve (meta, respostas). respostas: [{'bank_row', 'date', 'amount', 'tipo', 'descricao', 'documento', 'obs'}]
    só com as linhas em que o cliente escreveu alguma coisa."""
    try:
        wb = load_workbook(io.BytesIO(raw), data_only=True)
    except Exception:
        raise ValueError('Não foi possível abrir a planilha. Envie o .xlsx gerado pelo Hub, preenchido pelo cliente.')
    if '_dmf' not in wb.sheetnames or 'Lançamentos' not in wb.sheetnames:
        raise ValueError('Esta planilha não foi gerada pelo Hub (falta a identificação do extrato).')
    meta = {str(r[0]): r[1] for r in wb['_dmf'].iter_rows(values_only=True) if r and r[0]}
    if meta.get('tipo') != 'pendencias_cliente_v1':
        raise ValueError('Planilha de outro tipo.')
    ws = wb['Lançamentos']
    H = int(meta.get('linha_cabecalho') or 10)
    titulos = [str(c.value or '').strip() for c in ws[H]]
    esperado = [c[1] for c in COLUNAS]
    if titulos[:len(esperado)] != esperado:
        raise ValueError('As colunas da planilha foram alteradas. Peça ao cliente para preencher só as colunas em amarelo.')
    out = []
    for row in ws.iter_rows(min_row=H + 1, values_only=True):
        if row[0] is None:
            continue
        d = dict(zip([c[0] for c in COLUNAS], row))
        txt = {k: ' '.join(str(d[k] or '').split())[:300] for k in ('tipo', 'descricao', 'documento', 'obs')}
        if not any(txt.values()):
            continue
        dt = d['data']
        dt = dt.date().isoformat() if hasattr(dt, 'date') else str(dt or '')[:10]
        valor = Decimal(str(d['entrada'] or 0)) - Decimal(str(d['saida'] or 0))
        out.append({'bank_row': int(d['ref']), 'date': dt, 'amount': valor.quantize(Decimal('0.01')), **txt})
    return meta, out
