"""v3.0.77 — Saldovera Auditor: papéis de trabalho no MODELO DO ESCRITÓRIO (o do trabalho da Associação Tristão).

Reproduz, célula por célula, o leiaute dos papéis feitos à mão: cabeçalho (cliente, WP, data-base, preparado/revisado),
fontes (Calibri 11/12; Trebuchet 10 no controle de áreas), formatos numéricos, fórmulas (SUM, variação, %), subtotais,
total, tie-in, tickmarks, objetivo/escopo/conclusão; e a pasta do trabalho com a mesma estrutura
(01. Planejamento · 02. Plano de auditoria · 03. Obtenção de evidências/Ativo|Passivo e PL|Resultado · 04. Encerramento).
Nenhum dado de cliente fica no código: os modelos são montados aqui; os valores vêm do trabalho.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

AZUL = '002060'
FMT_INT = '_(* #,##0_);_(* \\(#,##0\\);_(* "-"_);_(@_)'
FMT_2 = '_-* #,##0.00_-;\\-* #,##0.00_-;_-* "-"??_-;_-@_-'
FMT_2P = '_(* #,##0.00_);_(* \\(#,##0.00\\);_(* "-"??_);_(@_)'
FMT_DATA = 'dd/mm/yyyy'
fino, duplo, capilar = Side(style='thin'), Side(style='double'), Side(style='hair')
STATUS_COR = {'EM ANDAMENTO': 'FFFF66', 'NÃO INICIADO': 'FF552D', 'A REVISAR': '00B0F0', 'PONTO DE REVISÃO': 'FFC000', 'CONCLUÍDO': '99FF99'}
PASTA_FASE = {'1- Planejamento': '01. Planejamento', '2 - Plano de auditoria': '02. Plano de auditoria',
              '3 - Execução': '03. Obtenção de evidências', '4 - Encerramento': '04. Encerramento'}


def _f(cell, valor=None, b=False, sz=12, nome='Calibri', cor=None, fmt=None, al=None, borda=None, fundo=None):
    if valor is not None:
        cell.value = valor
    cell.font = Font(name=nome, size=sz, bold=b, color=cor)
    if fmt:
        cell.number_format = fmt
    if al:
        cell.alignment = Alignment(horizontal=al, vertical='center', wrap_text=al == 'wrap') if al != 'wrap' else Alignment(wrap_text=True, vertical='top')
    if borda:
        cell.border = borda
    if fundo:
        cell.fill = PatternFill('solid', fgColor=fundo)
    return cell


def _dt(iso):
    try:
        return datetime.strptime(str(iso)[:10], '%Y-%m-%d')
    except ValueError:
        return None


def _num(v):
    try:
        return float(Decimal(str(v))) if v not in (None, '') else None
    except Exception:
        return None


def _assin(quem, quando):
    """'FD 30/10/2026' — iniciais de quem assinou + data, como no papel do escritório."""
    if not quem:
        return ''
    base = str(quem).split('@')[0].replace('.', ' ').replace('_', ' ')
    ini = ''.join(p[0] for p in base.split() if p)[:3].upper() or base[:2].upper()
    d = _dt(quando)
    return f'{ini} {d:%d/%m/%Y}' if d else ini


def _larg(ws, larguras):
    for col, w in larguras.items():
        ws.column_dimensions[col].width = w


def _salvar(wb):
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


# ------------------------------------------------------------------ 00.00 Controle de áreas e cronograma

def controle_areas(t, papeis):
    wb = Workbook(); ws = wb.active; ws.title = _aba(t['data_base'])
    _larg(ws, {'A': 3.1, 'B': 20.7, 'C': 12.6, 'D': 50.6, 'E': 16.3, 'F': 16.6, 'G': 53.4})
    T = dict(nome='Trebuchet MS', sz=10)
    for i, (rot, val) in enumerate((('Nome do cliente:', t['cliente']), ('Nome do W.P:', 'Controle de áreas de execução'),
                                    ('Data-base:', _dt(t['data_base'])), ('Data-atualização:', '=TODAY()')), 2):
        _f(ws[f'B{i}'], rot, b=True, **T); _f(ws[f'C{i}'], val, b=True, fmt=FMT_DATA if i >= 4 else None, **T)
    for i, s in enumerate(('EM ANDAMENTO', 'NÃO INICIADO', 'A REVISAR', 'PONTO DE REVISÃO'), 2):
        _f(ws[f'F{i}'], s, b=True, fundo=STATUS_COR[s], al='center', borda=Border(fino, fino, fino, fino), **T)
    for j, h in enumerate(('ÁREA', 'CÓDIGO', 'EXECUÇÃO', 'Responsável', 'Status', 'OBSERVAÇÕES'), 2):
        _f(ws.cell(8, j), h, b=True, cor='FFFFFF', fundo=AZUL, al='center', borda=Border(fino, fino, fino, fino), **T)
    r, fase = 9, None
    for p in papeis:
        if p['fase'] != fase:
            fase = p['fase']
            _f(ws.cell(r, 2), fase, fundo='D9E1F2', **T); _f(ws.cell(r, 3), p['grupo'], b=True, fundo='D9E1F2', **T)
            for j in range(4, 8):
                _f(ws.cell(r, j), fundo='D9E1F2', **T)
            r += 1
        caixa = Border(fino, fino, fino, fino)
        vals = (fase, p['codigo'], p['nome'], p.get('responsavel') or '', p['status'], p.get('obs') or '')
        for j, v in enumerate(vals, 2):
            _f(ws.cell(r, j), v, b=j == 6, borda=caixa, al='wrap' if j in (4, 7) else 'left',
               fundo=STATUS_COR.get(v) if j == 6 else None, **T)
        r += 1
    return _salvar(wb)


def _aba(iso):
    d = _dt(iso)
    return f'{d:%d-%m-%Y}' if d else 'WP'


# ------------------------------------------------------------------ 1.07 Lista de solicitações

def lista_solicitacoes(t, itens):
    wb = Workbook(); ws = wb.active; ws.title = re.sub(r'[^\w]', '', t['cliente'])[:20] or 'Lista'
    _larg(ws, {'A': 3.7, 'B': 8.7, 'C': 90, 'D': 17.1, 'E': 17.1, 'F': 24.1, 'G': 21.6, 'H': 60})
    _f(ws['B3'], 'LISTA DE SOLICITAÇÕES DOCUMENTAL', b=True, sz=14, cor=AZUL)
    _f(ws['B6'], t['cliente'].upper(), b=True, sz=11)
    _f(ws['B7'], f'CNPJ: {_cnpj(t.get("cnpj"))}', sz=11)
    _f(ws['B8'], 'Relação de solicitações para análise', sz=11)
    d = _dt(t['data_base'])
    _f(ws['B9'], f'Data-base: {d:%d/%m/%Y}' if d else '', b=True, sz=11)
    _f(ws['G11'], 'STATUS DAS SOLICITAÇÕES', b=True, sz=11)
    for i, (s, txt, cor) in enumerate((('OK', 'Recebida de forma satisfatória.', 'C6EFCE'), ('EM ANÁLISE', 'Recebida, mas não analisada pelo time contábil.', 'FFEB9C'),
                                       ('NÃO CONFORME', 'Recebida de forma insatisfatória. Cliente precisa rever algum detalhe.', 'FFC7CE'),
                                       ('N/A', 'Não aplicável', 'EDEDED'), ('PARC. RECEBIDA', 'Apenas parte da demanda foi disponibilizada.', 'FCE4D6'),
                                       ('PENDENTE', 'Não recebida.', 'F8CBAD')), 12):
        _f(ws[f'G{i}'], s, b=True, sz=11, fundo=cor, al='center'); _f(ws[f'H{i}'], txt, sz=11)
    _f(ws['B18'], 'Relação prévia de documentos', b=True, sz=11)
    caixa = Border(fino, fino, fino, fino)
    for j, (a, b2) in enumerate((('ITEM', ''), ('SOLICITAÇÃO', ''), ('DATA DE ', 'SOLICITAÇÃO'), ('DATA DE ', 'ENTREGA'),
                                 ('RESPONSÁVEL', 'CLIENTE'), ('STATUS', ''), ('OBSERVAÇÕES', '')), 2):
        _f(ws.cell(20, j), a, b=True, sz=11, cor='FFFFFF', fundo=AZUL, al='center', borda=caixa)
        _f(ws.cell(21, j), b2, b=True, sz=11, cor='FFFFFF', fundo=AZUL, al='center', borda=caixa)
    cores = {'OK': 'C6EFCE', 'EM ANÁLISE': 'FFEB9C', 'NÃO CONFORME': 'FFC7CE', 'N/A': 'EDEDED', 'PARC. RECEBIDA': 'FCE4D6', 'PENDENTE': 'F8CBAD'}
    r = 22
    for x in itens:
        grupo = '.' not in str(x['item'])
        vals = (str(x['item']), x['descricao'], _dt(x.get('solicitada_em')), _dt(x.get('entregue_em')), x.get('responsavel') or '',
                '' if grupo else x.get('status') or '', x.get('obs') or '')
        for j, v in enumerate(vals, 2):
            _f(ws.cell(r, j), v, b=grupo, sz=11, borda=caixa, fmt=FMT_DATA if j in (4, 5) else None,
               fundo='D9E1F2' if grupo else cores.get(v) if j == 7 else None, al='wrap' if j in (3, 8) else 'center' if j in (2, 4, 5, 7) else 'left')
        r += 1
    return _salvar(wb)


def _cnpj(c):
    d = re.sub(r'\D', '', str(c or ''))
    return f'{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}' if len(d) == 14 else str(c or '')


# ------------------------------------------------------------------ cabeçalho dos papéis de execução (LEAD, A.02, voucher)

def _cab_lead(ws, t, p, wp_nome):
    for cel, rot, val, fmt, bold in (('Q2', 'Cód. W.P:', p['codigo'], '@', True), ('Q3', 'Data-base:', _dt(t['data_base']), FMT_DATA, False),
                                     ('Q4', 'Preparado por:', _assin(p.get('preparado_por'), p.get('preparado_em')), None, False),
                                     ('Q5', 'Revisado por:', _assin(p.get('revisado_por'), p.get('revisado_em')), None, False)):
        _f(ws[cel], rot); _f(ws[cel.replace('Q', 'R')], val, b=bold, fmt=fmt)
    _f(ws['B5'], 'Nome do Cliente:', b=True, cor=AZUL); _f(ws['C5'], t['cliente'], b=True, cor=AZUL)
    _f(ws['B6'], 'Nome do wp:', b=True, cor=AZUL); _f(ws['C6'], wp_nome, b=True, cor=AZUL)
    _f(ws['B7'], '(Valores expressos em reais, centavos omitidos)', b=True)


def _materialidade_cab(ws, t):
    mat = (t.get('dados') or {}).get('materialidade') or {}
    _f(ws['Q7'], 'Materialidade'); _f(ws['R7'], _num(mat.get('mg')), b=True, fmt=FMT_INT)
    _f(ws['Q8'], '(P.M.)'); _f(ws['R8'], f'=R7*{_num(mat.get("pm_pct")) or 70:g}%', fmt=FMT_INT)
    _f(ws['Q9'], '(C.T.)'); _f(ws['R9'], f'=R7*{_num(mat.get("ct_pct")) or 5:g}%', fmt=FMT_INT)


def lead(t, p, nomes_grupo):
    """Leiaute do 50.1 / 60.1 LEAD: Account | Description | (Ajustado) = Adj's + Reclass + saldo | REF | anterior |
    Variação | % Chg, um bloco por grupo de contas com SUBTOTAL, TOTAL, tie-in por REF e tickmarks."""
    r0 = p.get('resultado') or {}
    wb = Workbook(); ws = wb.active; ws.title = 'LEAD'
    _larg(ws, {'A': 4.7, 'B': 18.7, 'C': 52.8, 'D': 14, 'E': 1.7, 'F': 9, 'G': 2.7, 'H': 9, 'I': 2.7, 'J': 14, 'K': 7.2, 'L': 14,
               'M': 2.7, 'N': 14, 'O': 2.7, 'P': 9, 'Q': 14, 'R': 14})
    _cab_lead(ws, t, p, p['nome'].replace('LEAD — ', 'LEAD - '))
    _materialidade_cab(ws, t)
    cab = Border(bottom=fino)
    for col, txt in (('B', 'Account'), ('C', 'Description'), ('D', '=J13'), ('F', "Adj's"), ('H', 'Reclass'), ('J', '=R3'), ('K', 'REF'),
                     ('L', _dt(t.get('data_base_anterior')) or 'Anterior'), ('N', 'Variação'), ('P', '% Chg')):
        _f(ws[f'{col}13'], txt, b=True, al='center', fmt=FMT_DATA if col in ('D', 'J', 'L') else '@', borda=cab)
    _f(ws['D14'], '(Ajustado)', b=True, al='center')
    for col, tk in (('C', '=$A$64'), ('F', '=$A$65'), ('H', '=$A$65'), ('J', '=$A$64'), ('L', '=$A$64'), ('N', '=$A$65'), ('P', '=$A$65')):
        _f(ws[f'{col}15'], tk, al='center', cor='FF0000')
    linhas = r0.get('linhas') or []
    grupos = []
    for pref in (p.get('config') or {}).get('prefixos') or []:
        ls = [x for x in linhas if x['classificacao'] == pref or x['classificacao'].startswith(pref + '.')]
        if ls:
            grupos.append((nomes_grupo.get(pref) or pref, ls))
    r, subt = 16, []
    for nome, ls in grupos:
        _f(ws[f'B{r}'], nome.upper(), b=True); r += 1
        ini = r
        for x in ls:
            _f(ws[f'B{r}'], x['classificacao'], fmt='@'); _f(ws[f'C{r}'], x['descricao'])
            _f(ws[f'D{r}'], f'=SUM(F{r}:J{r})', fmt=FMT_INT)
            _f(ws[f'F{r}'], 0, fmt=FMT_2); _f(ws[f'H{r}'], 0, fmt=FMT_2)
            _f(ws[f'J{r}'], _num(x['atual']), fmt=FMT_INT); _f(ws[f'K{r}'], None, b=True, al='center')
            _f(ws[f'L{r}'], _num(x['anterior']), fmt=FMT_INT)
            _f(ws[f'N{r}'], f'=D{r}-L{r}', fmt=FMT_INT); _f(ws[f'P{r}'], f'=IF(ISERROR(D{r}/L{r}-1),"",(D{r}/L{r}-1))', fmt='0%')
            if x.get('alerta'):
                _f(ws[f'Q{r}'], x['alerta'], sz=10, cor='C00000')
            r += 1
        fim = r - 1
        _f(ws[f'C{r}'], 'SUBTOTAL', b=True, al='center')
        for col in 'DFHJLN':
            _f(ws[f'{col}{r}'], f'=SUM({col}{ini}:{col}{fim})', b=True, fmt=FMT_INT, borda=Border(top=fino))
        _f(ws[f'P{r}'], f'=IF(ISERROR(D{r}/L{r}-1),"",(D{r}/L{r}-1))', b=True, fmt='0%', borda=Border(top=fino))
        subt.append(r); r += 3
    if subt:
        _f(ws[f'C{r}'], 'TOTAL ', b=True, al='center')
        for col in 'DFHJLN':
            _f(ws[f'{col}{r}'], '=' + '+'.join(f'{col}{s}' for s in subt), b=True, fmt=FMT_INT, borda=Border(top=fino, bottom=duplo))
        _f(ws[f'P{r}'], f'=IF(ISERROR(D{r}/L{r}-1),"",(D{r}/L{r}-1))', b=True, fmt='0%')
        for col in 'DJLN':
            _f(ws[f'{col}{r + 1}'], 't', cor='FF0000', al='center', nome='Wingdings 2')
    base = max(r + 4, 52)
    _f(ws[f'C{base}'], 'Tie-in da matriz de resultado', b=True)
    _f(ws[f'B{base + 8}'], 'Objetivo:', b=True)
    _f(ws[f'B{base + 9}'], 'Demonstrar o saldo contábil e efetuar a análise da variação entre os exercícios, '
                          'identificando as contas que exigem procedimentos adicionais (variação acima do erro tolerável).')
    _tickmarks(ws, 64 if base + 11 <= 63 else base + 11, (('(a)', 'Conforme balancete contábil na data base.'), ('y', 'Calculado.'),
                                                          ('=', 'Somado.'), ('i', 'Imaterial.')), titulo_linha=True)
    _fontes(ws, (64 if base + 11 <= 63 else base + 11) + 7, p)
    return _salvar(wb)


def _tickmarks(ws, linha, itens, titulo_linha=False, titulo="Tickmark's:"):
    if titulo_linha:
        _f(ws[f'B{linha - 1}'], titulo, b=True)
    for i, (k, txt) in enumerate(itens):
        _f(ws[f'A{linha + i}'], k, b=True, cor='FF0000', al='center'); _f(ws[f'B{linha + i}'], txt)


def _fontes(ws, linha, p):
    fs = p.get('fontes_usadas') or []
    if not fs:
        return
    _f(ws[f'B{linha}'], 'Fontes (Saldovera):', b=True, sz=10)
    for i, f in enumerate(fs, 1):
        _f(ws[f'B{linha + i}'], f"{f.get('rotulo')} · v{f.get('versao')} · {f.get('arquivo')} · SHA-256 {str(f.get('sha256') or '')[:16]}… · "
                                f"importado em {str(f.get('versao_origem') or '')[:10]}", sz=9, cor='595959')


# ------------------------------------------------------------------ A.02 Conciliação de bancos

def bancos(t, p):
    r0 = p.get('resultado') or {}
    wb = Workbook(); ws = wb.active; ws.title = p['codigo'][:30]
    _larg(ws, {'A': 5.7, 'B': 16.7, 'C': 14.4, 'D': 44.9, 'E': 44, 'F': 16.3, 'G': 3.1, 'H': 22.7, 'I': 2.3, 'J': 8.7, 'K': 3.7, 'L': 21, 'M': 14})
    db = _dt(t['data_base'])
    _f(ws['B6'], 'Nome do cliente:', b=True); _f(ws['D6'], t['cliente'], b=True)
    _f(ws['B7'], 'Nome do WP:', b=True); _f(ws['D7'], f'Conciliação Bancos – {db:%d/%m/%Y}' if db else 'Conciliação Bancos', b=True)
    _f(ws['B8'], '(Valores expressos em reais, com centavos)', b=True)
    for cel, rot, val, fmt in (('L6', 'Código WP:', p['codigo'], '@'), ('L7', 'Data base:', db, FMT_DATA),
                               ('L8', 'Preparado por:', _assin(p.get('preparado_por'), p.get('preparado_em')), None),
                               ('L9', 'Revisado por:', _assin(p.get('revisado_por'), p.get('revisado_em')), None)):
        _f(ws[cel], rot, b=True, sz=11); _f(ws[cel.replace('L', 'M')], val, b=cel == 'L6', sz=11, fmt=fmt)
    cab = Border(bottom=fino)
    for col, txt in (('B', 'Conta'), ('C', 'Bc/Co/Fo'), ('D', 'Descrição'), ('E', 'Instituição financeira / Ag. / Conta'),
                     ('F', f'Saldo balancete em {db:%d/%m/%Y}' if db else 'Saldo balancete'), ('H', f'Saldo do extrato em {db:%d/%m/%Y}' if db else 'Saldo do extrato'),
                     ('L', 'Saldo calculado'), ('M', 'Notas')):
        _f(ws[f'{col}12'], txt, b=True, sz=11, al='center', borda=cab)
    _f(ws['J13'], 'REF', b=True, sz=11, al='center')
    for col, tk in (('B', 'w'), ('C', 'w'), ('D', 'w'), ('E', 'w'), ('F', 'w'), ('H', 'q'), ('L', 'y')):
        _f(ws[f'{col}14'], tk, sz=11, cor='FF0000', al='center')
    r = 15
    hair = Border(top=capilar, bottom=capilar)
    for i, x in enumerate(r0.get('linhas') or [], 1):
        _f(ws[f'B{r}'], x['conta'], sz=11, borda=hair, al='left'); _f(ws[f'C{r}'], x['classificacao'], sz=11, borda=hair)
        _f(ws[f'D{r}'], x['descricao'], sz=11, borda=hair); _f(ws[f'E{r}'], x['banco'], sz=11, borda=hair)
        _f(ws[f'F{r}'], _num(x['saldo_balancete']), sz=11, fmt=FMT_2); _f(ws[f'H{r}'], _num(x['saldo_extrato']), sz=11, fmt=FMT_2)
        _f(ws[f'J{r}'], f"{p['codigo']}.{i:02d}", b=True, sz=11, al='center')
        _f(ws[f'L{r}'], f'=+H{r}-F{r}', sz=11, fmt=FMT_2P, borda=hair)
        if x['situacao'] != 'confere':
            _f(ws[f'M{r}'], x['situacao'], sz=10, cor='C00000')
        r += 1
    fim = r - 1
    r += 1
    _f(ws[f'D{r}'], 'Total', b=True, sz=11, borda=Border(top=fino, bottom=duplo))
    for col in 'FHL':
        _f(ws[f'{col}{r}'], f'=SUM({col}15:{col}{fim})', b=True, sz=11, fmt=FMT_2, borda=Border(top=fino, bottom=duplo))
        _f(ws[f'{col}{r + 1}'], '=', sz=11, cor='FF0000', al='center')
    r += 4
    divs = sum(1 for x in r0.get('linhas') or [] if x['situacao'] != 'confere')
    for rot, txt in (('Objetivo:', 'Verificar se os saldos das contas bancárias registrados no balancete conferem com os extratos bancários na data-base.'),
                     ('Escopo:', 'Contas bancárias e aplicações financeiras de liquidez imediata do balancete na data-base.'),
                     ('Conclusão:', 'As contas bancárias existem e os saldos conferem com os extratos.' if not divs else
                      f'{divs} conta(s) com diferença ou sem conta contábil: ver notas e procedimentos adicionais.')):
        _f(ws[f'B{r}'], rot, b=True, sz=11); _f(ws[f'B{r + 1}'], txt, sz=11); r += 3
    _tickmarks(ws, r + 1, (('q', 'Conforme extrato bancário na data-base.'), ('w', 'Conforme balancete contábil na data-base.'),
                           ('y', 'Calculado pela equipe.'), ('=', 'Somado / total conferido.')), titulo_linha=True, titulo='Tickmarks:')
    _fontes(ws, r + 7, p)
    return _salvar(wb)


# ------------------------------------------------------------------ 1.03 Materialidade

def materialidade(t, p):
    from auditor_v376 import REFERENCIAIS
    r0 = p.get('resultado') or {}
    wb = Workbook(); ws = wb.active; ws.title = '1.03'
    _larg(ws, {'A': 3, 'B': 46, 'C': 34, 'D': 12, 'E': 12, 'F': 14, 'G': 18})
    _f(ws['B2'], 'REF:', b=True, sz=11); _f(ws['C2'], p['codigo'], b=True, sz=11)
    _f(ws['B3'], 'Data-base:', b=True, sz=11); _f(ws['C3'], _dt(t['data_base']), sz=11, fmt=FMT_DATA)
    _f(ws['B4'], 'Cliente:', b=True, sz=11); _f(ws['C4'], t['cliente'], b=True, sz=11)
    _f(ws['E4'], 'Preparado por:', b=True, sz=11); _f(ws['G4'], _assin(p.get('preparado_por'), p.get('preparado_em')), sz=11)
    _f(ws['B5'], 'WP:', b=True, sz=11); _f(ws['C5'], 'Cálculo de materialidade', sz=11)
    _f(ws['E5'], 'Revisado por:', b=True, sz=11); _f(ws['G5'], _assin(p.get('revisado_por'), p.get('revisado_em')), sz=11)
    _f(ws['B7'], 'GUIA DE APLICAÇÃO PARA DETERMINAÇÃO DE MATERIALIDADE', b=True, sz=12, cor=AZUL)
    caixa = Border(fino, fino, fino, fino)
    for j, h in enumerate(('Condição', 'Referencial (benchmark)', 'Mínimo', 'Máximo', 'Intervalo'), 2):
        _f(ws.cell(9, j), h, b=True, sz=11, cor='FFFFFF', fundo=AZUL, al='center', borda=caixa)
    grupos = {'lair': 'Entidades baseadas no lucro e receita', 'receita_liquida': 'Entidades baseadas no lucro e receita',
              'ativo_total': 'Entidades/fundos baseados em ativos', 'pl': 'Entidades/fundos baseados em ativos',
              'receita_bruta': 'Entidades sem fins lucrativos', 'despesas': 'Entidades sem fins lucrativos'}
    r = 10
    for k, (nome, lo, hi) in REFERENCIAIS.items():
        sel = r0.get('referencial') == nome
        for j, v in enumerate((grupos[k], nome, float(lo), float(hi), float((hi - lo) / 3)), 2):
            _f(ws.cell(r, j), v, b=sel, sz=11, borda=caixa, fmt='0.00%' if j >= 4 else None, fundo='FFF2CC' if sel else None)
        r += 1
    r += 1
    for rot, v, fmt in (('Risco conforme avaliação de riscos (1.05):', r0.get('risco'), None), ('Benchmark selecionado:', r0.get('referencial'), None),
                        ('Valor do benchmark', _num(r0.get('valor')), FMT_2), ('% aplicado', (_num(r0.get('percentual')) or 0) / 100, '0.000%'),
                        ('Materialidade global (MG)', _num(r0.get('mg')), FMT_INT), (f"Materialidade de execução - P.M. ({r0.get('pm_pct', '70')}%)", _num(r0.get('pm')), FMT_INT),
                        (f"Erro tolerável / C.T. ({r0.get('ct_pct', '5')}%)", _num(r0.get('ct')), FMT_INT)):
        _f(ws[f'B{r}'], rot, b=True, sz=11, borda=caixa); _f(ws[f'C{r}'], v, b='global' in rot, sz=11, fmt=fmt, borda=caixa); r += 1
    return _salvar(wb)


# ------------------------------------------------------------------ I.03 Sumário de erros (SAD) e I.05 CCI

def sad(t, p, achados, deficiencias=False):
    wb = Workbook(); ws = wb.active; ws.title = p['codigo'][:30]
    _larg(ws, {'A': 3, 'B': 8, 'C': 40, 'D': 50, 'E': 16, 'F': 16, 'G': 40, 'H': 14})
    _cab_simples(ws, t, p, 'Comunicação de deficiências de controle interno (CCI)' if deficiencias else 'Sumário de erros e ajustes propostos (SAD)')
    caixa = Border(fino, fino, fino, fino)
    cols = ('Nº', 'Achado', 'Descrição', 'Conta', 'Valor', 'Recomendação / resposta', 'Status') if deficiencias else \
           ('Nº', 'Achado', 'Descrição', 'Conta', 'Valor', 'Tipo', 'Status')
    for j, h in enumerate(cols, 2):
        _f(ws.cell(10, j), h, b=True, sz=11, cor='FFFFFF', fundo=AZUL, al='center', borda=caixa)
    r = 11
    sel = [a for a in achados if (a['tipo'] == 'Deficiência de controle') == deficiencias]
    for i, a in enumerate(sel, 1):
        vals = (i, a['titulo'], a.get('descricao') or '', a.get('conta') or '', _num(a.get('valor')),
                a.get('recomendacao') or '' if deficiencias else a['tipo'], a.get('status') or '')
        for j, v in enumerate(vals, 2):
            _f(ws.cell(r, j), v, sz=11, borda=caixa, fmt=FMT_2 if j == 6 else None, al='wrap' if j in (3, 4, 7) else None)
        r += 1
    if not deficiencias and sel:
        _f(ws.cell(r, 5), 'Total', b=True, sz=11); _f(ws.cell(r, 6), f'=SUM(F11:F{r - 1})', b=True, sz=11, fmt=FMT_2, borda=Border(top=fino, bottom=duplo))
        mat = (t.get('dados') or {}).get('materialidade') or {}
        if mat.get('mg'):
            _f(ws.cell(r + 2, 5), 'Materialidade global', sz=11); _f(ws.cell(r + 2, 6), _num(mat['mg']), sz=11, fmt=FMT_2)
            _f(ws.cell(r + 3, 5), 'Erro tolerável (C.T.)', sz=11); _f(ws.cell(r + 3, 6), _num(mat.get('ct')), sz=11, fmt=FMT_2)
    return _salvar(wb)


def _cab_simples(ws, t, p, wp):
    db = _dt(t['data_base'])
    _f(ws['B2'], 'Nome do cliente:', b=True, sz=11); _f(ws['D2'], t['cliente'], b=True, sz=11)
    _f(ws['B3'], 'Nome do WP:', b=True, sz=11); _f(ws['D3'], wp, b=True, sz=11)
    _f(ws['F2'], 'Código WP:', b=True, sz=11); _f(ws['G2'], p['codigo'], b=True, sz=11)
    _f(ws['F3'], 'Data base:', b=True, sz=11); _f(ws['G3'], db, sz=11, fmt=FMT_DATA)
    _f(ws['F4'], 'Preparado por:', b=True, sz=11); _f(ws['G4'], _assin(p.get('preparado_por'), p.get('preparado_em')), sz=11)
    _f(ws['F5'], 'Revisado por:', b=True, sz=11); _f(ws['G5'], _assin(p.get('revisado_por'), p.get('revisado_em')), sz=11)


def capa(t, p, docs):
    """Papel sem cálculo automático: cabeçalho do escritório, status, observação, pontos de revisão e documentos anexados."""
    wb = Workbook(); ws = wb.active; ws.title = p['codigo'][:30] or 'WP'
    _larg(ws, {'A': 3, 'B': 22, 'C': 22, 'D': 60, 'E': 4, 'F': 18, 'G': 22})
    _cab_simples(ws, t, p, p['nome'])
    _f(ws['B7'], 'Status:', b=True, sz=11); _f(ws['D7'], p['status'], b=True, sz=11, fundo=STATUS_COR.get(p['status']))
    _f(ws['B8'], 'Responsável:', b=True, sz=11); _f(ws['D8'], p.get('responsavel') or '', sz=11)
    _f(ws['B9'], 'Observação:', b=True, sz=11); _f(ws['D9'], p.get('obs') or '', sz=11, al='wrap')
    r = 11
    if docs:
        _f(ws[f'B{r}'], 'Documentos (evidências):', b=True, sz=11); r += 1
        for d in docs:
            _f(ws[f'C{r}'], d['nome'], sz=11); _f(ws[f'D{r}'], f"SHA-256 {d.get('sha256', '')[:16]}… · {d.get('enviado_por')} · {str(d.get('em'))[:10]}", sz=9, cor='595959'); r += 1
    pts = p.get('pontos') or []
    if pts:
        r += 1; _f(ws[f'B{r}'], 'Pontos de revisão:', b=True, sz=11); r += 1
        for x in pts:
            _f(ws[f'C{r}'], f"{x['autor']} {str(x['em'])[:10]}", sz=10); _f(ws[f'D{r}'], x['texto'], sz=11, al='wrap')
            _f(ws[f'F{r}'], 'Resolvido' if x.get('resolvido_em') else 'Em aberto', sz=10, cor='00B050' if x.get('resolvido_em') else 'C00000'); r += 1
    return _salvar(wb)


# ------------------------------------------------------------------ nomes de arquivo e pasta do trabalho

def _cliente_curto(t):
    pal = [w for w in re.split(r'\s+', t['cliente']) if len(w) > 3 and w.upper() not in ('LTDA', 'ASSOCIACAO', 'ASSOCIAÇÃO', 'EIRELI', 'COMERCIO')]
    return (pal[0] if pal else t['cliente'].split()[0]).capitalize()


def nome_arquivo(t, p):
    cli, ano = _cliente_curto(t), str(t['data_base'])[:4]
    d = _dt(t['data_base'])
    if p['tipo'] == 'controle':
        return f"{p['codigo']} Controle de áreas e cronograma.xlsx"
    if p['tipo'] == 'solicitacoes':
        return f"{p['codigo']} {cli}_Lista de solicitações.xlsx"
    if p['tipo'] == 'materialidade':
        return f"{p['codigo']} Materialidade {cli} {d:%d-%m-%Y}.xlsx" if d else f"{p['codigo']} Materialidade.xlsx"
    if p['tipo'] == 'bancos':
        return f"{p['codigo']}_{cli.upper()}_{ano}_Conciliacao_Bancos.xlsx"
    nome = re.sub(r'[\\/:*?"<>|]', '-', p['nome'].replace('LEAD — ', 'LEAD - ').replace('—', '-'))
    return f"{p['codigo']} {nome}.xlsx"


def pasta(p):
    base = PASTA_FASE.get(p['fase'], '05. Outros')
    return f"{base}/{p['sub']}" if p.get('sub') else base
