"""v3.0.136: dossiê da Revisão do fechamento em Excel (função pura sobre o que a tela já mostra).

Uma pasta de trabalho para guardar ou mandar junto com o fechamento do mês: resumo e fontes, contas a revisar, pontos
de atenção com evidência e lançamentos, conferência do Razão, o que mudou desde o mês anterior, pendências anotadas e
limitações. Valores como número (não texto), com formato brasileiro; nada é recalculado aqui.
"""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

AZUL = '103C46'
FONTE = 'Arial'
MOEDA = '#,##0.00;-#,##0.00;"-"'
SALDO = '#,##0.00" D";#,##0.00" C";"-"'          # saldo contábil: D positivo, C negativo
_FINA = Side(style='thin', color='D9D9D9')


def _n(v):
    if v is None or v == '':
        return None
    try:
        return float(Decimal(str(v)))
    except Exception:
        return None


def _d(iso):
    s = str(iso or '')
    return f'{s[8:10]}/{s[5:7]}/{s[:4]}' if len(s) >= 10 and s[4] == '-' else s


def _aba(wb, titulo, cabecalho, linhas, larguras, moeda=(), saldo=(), primeira=False, nota=''):
    ws = wb.active if primeira else wb.create_sheet()
    ws.title = titulo[:31]
    r0 = 1
    if nota:
        ws.cell(1, 1, nota).font = Font(name=FONTE, italic=True, size=9, color='595959')
        r0 = 3
    for j, h in enumerate(cabecalho, 1):
        c = ws.cell(r0, j, h)
        c.font = Font(name=FONTE, bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor=AZUL)
        c.alignment = Alignment(wrap_text=True, vertical='center')
    for i, linha in enumerate(linhas, r0 + 1):
        for j, v in enumerate(linha, 1):
            c = ws.cell(i, j, v)
            c.font = Font(name=FONTE, size=10)
            c.alignment = Alignment(vertical='top', wrap_text=isinstance(v, str) and len(v) > 40)
            c.border = Border(bottom=_FINA)
            if j in moeda:
                c.number_format = MOEDA
            elif j in saldo:
                c.number_format = SALDO
    for j, w in enumerate(larguras, 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.row_dimensions[r0].height = 30
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    if linhas:
        ws.auto_filter.ref = f'A{r0}:{get_column_letter(len(cabecalho))}{r0 + len(linhas)}'
    else:
        ws.cell(r0 + 1, 1, 'Nada a listar nas fontes importadas.').font = Font(name=FONTE, italic=True, color='595959')
    ws.page_setup.orientation = 'landscape'
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.print_title_rows = f'{r0}:{r0}'
    return ws


def gerar(visao, detalhes, gerado_por='', agora=None):
    """visao: saída de revisao_dados.montar; detalhes: {conta: saída de conta_detalhe} das contas listadas."""
    agora = agora or datetime.now()
    wb = Workbook()
    v = visao
    r = v.get('resumo') or {}
    f = v.get('fontes') or {}
    cf = (v.get('conferencia') or {}).get('resumo') or {}
    pd = (v.get('pendencias') or {}).get('resumo') or {}
    # ---------------------------------------------------------------- Resumo
    ws = wb.active
    ws.title = 'Resumo'
    linhas = [
        ('Revisão do fechamento', ''),
        ('Empresa', v.get('empresa', '')),
        ('Competência', v.get('mes', '')),
        ('Gerado em', agora.strftime('%d/%m/%Y %H:%M') + (f' por {gerado_por}' if gerado_por else '')),
        ('', ''),
        ('Contas com ponto de atenção', r.get('com_atencao', 0)),
        ('Revisadas (sem mudança depois)', r.get('revisadas', 0)),
        ('Revisar de novo', r.get('revisar_de_novo', 0)),
        ('Saldo do lado contrário', r.get('contrarias', 0)),
        ('Balancete diferente do Razão', r.get('divergentes', 0)),
        ('Possíveis lançamentos repetidos sem banco', cf.get('duplicidades_sem_banco', 0)),
        ('Transitórias que não fecham', cf.get('transitorias_abertas', 0)),
        ('Contas de pendência com saldo', cf.get('pendencias', 0)),
        ('Pendências anotadas em aberto', pd.get('abertas', 0)),
        ('', ''),
        ('Critério da lista', r.get('criterio', '')),
        ('', ''),
        ('Fontes', ''),
        ('Balancete', (f"{f['balancete']['arquivo']} (até {_d(f['balancete']['fim'])})" if f.get('balancete') else 'não importado')),
        ('Balancete do mês anterior', (f"{f['balancete_anterior']['arquivo']} (até {_d(f['balancete_anterior']['fim'])})" if f.get('balancete_anterior') else 'não importado')),
        ('Razão', (f"{f['razao']['contas']} contas até {_d(f['razao']['ate'])} · " + ', '.join(f['razao']['arquivos'])) if (f.get('razao') or {}).get('contas') else 'não importado'),
        ('Notas e títulos', '; '.join(f"{x['tipo']}: {x['arquivo']} ({x['notas']})" for x in f.get('fiscal') or []) or 'nenhum relatório importado'),
        ('', ''),
        ('Avisos', '\n'.join(v.get('avisos') or []) or '—'),
        ('', ''),
        ('Como ler', 'Ponto de atenção é prioridade de revisão, não certeza de erro. O Balancete é a referência do saldo; '
                     'o Razão explica a movimentação. Vínculo "candidato" é baixa com o mesmo valor de um documento, sem o número: '
                     'não confirma a baixa. Ausência nos arquivos importados não prova que o documento não existe.'),
    ]
    for i, (a, b) in enumerate(linhas, 1):
        ca, cb = ws.cell(i, 1, a), ws.cell(i, 2, b)
        ca.font = Font(name=FONTE, bold=bool(a) and i in (1, 6, 16, 18, 24, 26), size=14 if i == 1 else 10)
        cb.font = Font(name=FONTE, size=10)
        cb.alignment = Alignment(wrap_text=True, vertical='top')
        ca.alignment = Alignment(vertical='top')
    ws.column_dimensions['A'].width = 40
    ws.column_dimensions['B'].width = 110
    # ---------------------------------------------------------------- Contas a revisar
    def sit(c):
        rv = c.get('revisao')
        if not rv:
            return 'A revisar', ''
        if rv.get('mudou') is False:
            return f"Revisada por {rv['revisor']} em {_d(rv['em'])}", rv.get('nota') or ''
        return 'Revisar de novo', rv.get('motivo') or ''
    contas = v.get('contas') or []
    _aba(wb, 'Contas a revisar',
         ['Conta', 'Nome', 'Grupo', 'Saldo Balancete', 'Saldo Razão', 'Diferença', 'Saldo contrário', 'Principal ponto', 'Pontos', 'Valor dos pontos', 'Situação', 'Observação'],
         [[c['conta'], c['nome'], (v.get('grupos') or {}).get(c['grupo'], c['grupo']), _n(c['saldo_balancete']), _n(c['saldo_razao']), _n(c['diferenca']),
           'Sim' if c['contrario'] else '', c['principal'], c['pontos'], _n(c['valor_pontos']), *sit(c)] for c in contas],
         [9, 40, 14, 17, 17, 14, 10, 32, 8, 15, 30, 40], moeda=(6, 10), saldo=(4, 5))
    # ---------------------------------------------------------------- Pontos de atenção e lançamentos
    pontos, lancs = [], []
    for c in contas:
        d = detalhes.get(c['conta'])
        if not d:
            continue
        for p in d.get('pontos') or []:
            pontos.append([c['conta'], c['nome'], p['rotulo'], 'Forte' if p.get('peso') == 'forte' else 'Leve', _n(p['valor']),
                           'Sim' if p.get('antes_da_competencia') else '', p['texto'], p['proxima_acao'],
                           (f"Da conta {p['reclassificar']['de']} para a {p['reclassificar']['para']}" if p.get('reclassificar') else ''),
                           '; '.join(p.get('evidencias') or []), p['id']])
            for l in p.get('lancamentos') or []:
                lancs.append([p['id'], c['conta'], p['rotulo'], _d(l['data']), l['numero'], l['historico'], l['lado'], _n(l['valor']),
                              'Candidato (mesmo valor)' if l.get('candidato') else ''])
    _aba(wb, 'Pontos de atenção',
         ['Conta', 'Nome', 'Ponto', 'Peso', 'Valor', 'Vem de antes do mês', 'O que foi encontrado', 'Próxima ação', 'Reclassificação a conferir', 'Evidência', 'Ref.'],
         pontos, [9, 30, 28, 8, 14, 10, 70, 45, 26, 50, 10], moeda=(5,))
    _aba(wb, 'Lançamentos dos pontos', ['Ref.', 'Conta', 'Ponto', 'Data', 'Nº', 'Histórico', 'D/C', 'Valor', 'Vínculo'],
         lancs, [10, 9, 28, 12, 10, 70, 5, 14, 22], moeda=(8,))
    # ---------------------------------------------------------------- Conferência do Razão
    conf = v.get('conferencia') or {'duplicidades': [], 'transitorias': [], 'pendencias': []}
    _aba(wb, 'Repetidos', ['Data', 'Conta', 'Nome', 'Histórico', 'Valor', 'Lançamentos', 'Com banco', 'O que conferir'],
         [[_d(x['data']), x['conta'], x['conta_nome'], x['historico'], _n(x['valor']), ', '.join(x['numeros']), 'Sim' if x['com_banco'] else '', x['texto']]
          for x in conf['duplicidades']], [12, 9, 30, 50, 14, 24, 10, 60], moeda=(5,),
         nota='Mesma data, conta, lado, valor, histórico e contrapartida, com números diferentes.')
    _aba(wb, 'Transitórias', ['Conta', 'Nome', 'Saldo no fim do mês', 'Dias que não fecham'],
         [[t['conta'], t['nome'], _n(t['saldo']), ', '.join(f"{_d(x['data'])} ({x['diferenca']})" for x in t['dias_abertos']) or 'Fecha todos os dias']
          for t in conf['transitorias']], [9, 40, 18, 90], saldo=(3,))
    pen_linhas = []
    for p in conf['pendencias']:
        for l in p['lancamentos']:
            pen_linhas.append([p['conta'], p['nome'], _n(p['saldo']), _d(l['data']), l['historico'], _n(l['valor'])])
        if p.get('anterior_sem_detalhe') and _n(p['anterior_sem_detalhe']):
            pen_linhas.append([p['conta'], p['nome'], _n(p['saldo']), '', 'Antes do Razão importado (sem composição detalhada)', _n(p['anterior_sem_detalhe'])])
    _aba(wb, 'Contas de pendência', ['Conta', 'Nome', 'Saldo da conta', 'Data', 'Histórico', 'Valor'], pen_linhas, [9, 30, 16, 12, 70, 14], moeda=(6,), saldo=(3,))
    bancos = v.get('bancos') or []
    _aba(wb, 'Bancos', ['Conta bancária', 'Situação', 'Detalhe'],
         [[b.get('banco', ''), {'ok': 'Confere', 'divergente': 'Diferença'}.get(b.get('status'), 'Sem dado'), b.get('detalhe', '')] for b in bancos], [40, 14, 90])
    # ---------------------------------------------------------------- O que mudou
    var = v.get('variacoes')
    mud = []
    if var:
        for chave, rot in (('mudou_de_lado', 'Mudou de lado'), ('variacoes', 'Variação relevante'), ('novas', 'Conta nova'), ('zeradas', 'Conta zerada')):
            for x in var[chave]:
                mud.append([rot, x['codigo'], x['classificacao'], x['descricao'], _n(x['anterior']), _n(x['atual']), _n(x['variacao']), x.get('texto', '')])
    _aba(wb, 'O que mudou', ['Tipo', 'Conta', 'Classificação', 'Nome', 'Mês anterior', 'Este mês', 'Variação', 'Observação'],
         mud, [18, 9, 16, 40, 17, 17, 15, 50], moeda=(7,), saldo=(5, 6),
         nota=(f"De {_d(var['de'])} para {_d(var['ate'])}. {var['criterio']['texto']}" if var else 'Sem os dois Balancetes (deste mês e do anterior).'))
    # ---------------------------------------------------------------- Pendências anotadas
    pend = (v.get('pendencias') or {}).get('itens') or []
    _aba(wb, 'Pendências anotadas', ['Situação', 'Com quem', 'Conta', 'Nome', 'Data', 'Histórico', 'Valor', 'Anotação', 'Anotado em', 'Dias', 'No Razão atual'],
         [[p['situacao_rotulo'], p['com_quem'], p['conta'], p['nome'], _d(p['data']), p['historico'], _n(p['valor']), p['nota'], _d(p['anotado_em']),
           p['dias_anotado'], 'Sim' if p['no_razao'] else 'Não (sumiu na reimportação)'] for p in pend],
         [22, 18, 9, 30, 12, 50, 14, 50, 12, 7, 20], moeda=(7,), nota='Anotações feitas no Conciliador de Razão.')
    # ---------------------------------------------------------------- Limitações
    lim = sorted({l for d in detalhes.values() for l in (d.get('limitacoes') or [])})
    _aba(wb, 'Limitações', ['Limitação'], [[l] for l in (v.get('avisos') or []) + lim], [140])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def nome_arquivo(empresa, comp):
    base = ''.join(ch if ch.isalnum() else '_' for ch in (empresa or 'empresa'))[:40].strip('_')
    return f'Revisao_fechamento_{base}_{comp}.xlsx'
