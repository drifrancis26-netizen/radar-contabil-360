"""Testes com PDFs sintéticos - sem dados reais de clientes."""
import io
import sys
from pathlib import Path
import pytest
from reportlab.pdfgen import canvas
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from balancete_soulmv_v302 import parse_balancete_soulmv


def pdf_data(lines):
    stream=io.BytesIO()
    c=canvas.Canvas(stream,pagesize=(595,842))
    c.setFont('Helvetica',8)
    for i,line in enumerate(lines):c.drawString(12,820-i*15,line)
    c.save()
    return stream.getvalue()

HDR=['HOSPITAL EXEMPLO LTDA Pagina:1','SOULMV - Sistema de Contabilidade',
     'Relatorio Balancete Versao: 1.6.4',
     'Competencia: 01/08/2026 à 31/08/2026, Contas: Todas as contas, Grau da conta: 6, Moeda: R$, Plano: PL_001, Origem:',
     'Consolidado','Conta Descricao Saldo Anterior Valor Debito Valor Credito Saldo Atual']
ROWS=['3 CONTAS DE RESULTADO - RECEITAS 0,00 0,00 100,00 100,00',
      '3.1 RECEITAS FINANCEIRAS 0,00 0,00 100,00 100,00',
      '3.1.01 RECEITAS FINANCEIRAS 0,00 0,00 100,00 100,00',
      '4 CONTAS DE RESULTADO - DESPESAS 0,00 30,00 0,00 30,00',
      '4.1 DESPESAS ADMINISTRATIVAS 0,00 30,00 0,00 30,00',
      '4.1.01 DESPESAS ADMINISTRATIVAS 0,00 30,00 0,00 30,00',
      'Total : 6 Contas','Resultado : 70,00']

def test_extracao_valida():
    r=parse_balancete_soulmv(pdf_data(HDR+ROWS))
    assert r['metadata']['source_system']=='SOULMV'
    assert r['metadata']['count']==6
    assert r['metadata']['result_report']=='70,00'
    assert r['metadata']['requires_company_confirmation'] is True
    assert sum(x['analitica']=='SIM' for x in r['rows'])==2

def test_saldo_inconsistente_bloqueado():
    linhas=ROWS.copy()
    linhas[0]=linhas[0].replace('100,00 100,00','100,00 200,00')
    with pytest.raises(ValueError,match='não confere'):
        parse_balancete_soulmv(pdf_data(HDR+linhas))

def test_total_de_contas_diferente_bloqueado():
    linhas=ROWS.copy();linhas[-2]='Total : 7 Contas'
    with pytest.raises(ValueError,match='Total de contas'):
        parse_balancete_soulmv(pdf_data(HDR+linhas))

def test_resultado_impresso_diferente_bloqueado():
    linhas=ROWS.copy();linhas[-1]='Resultado : 71,00'
    with pytest.raises(ValueError,match='Resultado impresso'):
        parse_balancete_soulmv(pdf_data(HDR+linhas))

def test_documento_outro_sistema_bloqueado():
    with pytest.raises(ValueError,match='não é Balancete do SOULMV'):
        parse_balancete_soulmv(pdf_data([x.replace('SOULMV','DOMINIO') for x in HDR]+ROWS))

def test_classificacao_duplicada_bloqueada():
    linhas=ROWS.copy()
    linhas.insert(1,ROWS[0])
    linhas[-2]='Total : 7 Contas'
    with pytest.raises(ValueError,match='duplicada'):
        parse_balancete_soulmv(pdf_data(HDR+linhas))
