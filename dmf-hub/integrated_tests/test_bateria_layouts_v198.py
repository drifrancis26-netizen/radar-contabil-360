"""v1.9.8 — bateria do Leitor de layouts: documentos sintéticos difíceis, receitas erradas que TÊM de ser bloqueadas,
o ciclo da IA (resposta inválida → receita que não fecha → receita corrigida) e, opcionalmente, os PDFs reais
(DMF_TEST_DOCUMENTS) comparados com os leitores nativos."""
import copy
import json
import os
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip('reportlab')
pytest.importorskip('pdfplumber')

import bateria_layouts_docs as B  # noqa: E402
import layouts_v197 as L  # noqa: E402


def _ler(rec, raw):
    r = L.aplicar(copy.deepcopy(rec), raw, 'x.pdf' if raw.startswith(b'%PDF') else 'x.csv')
    return r, [(x['data'], int((Decimal(x['valor'].replace('.', '').replace(',', '.')) * 100))) for x in r['rows']]


@pytest.mark.parametrize('caso', B.CASOS, ids=lambda f: f.__name__)
def test_caso_difícil_lido_exatamente(caso):
    nome, raw, gab, rec = caso()
    if gab is None:
        with pytest.raises(ValueError):
            L.aplicar(rec, raw, 'x.pdf')
        return
    r, lido = _ler(rec, raw)
    assert lido == gab, nome
    assert r['metadata']['prova'] in ('saldo_por_linha', 'saldo_do_dia', 'totais', 'saldo_final')


def _mut(caso, **mudancas):
    nome, raw, gab, rec = caso()
    rec = copy.deepcopy(rec)
    for k, v in mudancas.items():
        if v is None:
            rec.pop(k, None)
        elif callable(v):
            rec[k] = v(rec.get(k))
        else:
            rec[k] = v
    return raw, rec


ERRADAS = {
    'credito_e_debito_trocados': lambda: _mut(B.c01_colunas_credito_debito, colunas=lambda c: {**c, 'credito': 'Debito', 'debito': 'Credito'}),
    'sem_linha_sem_data': lambda: _mut(B.c03_data_so_no_primeiro_do_dia, linha_sem_data=None),
    'formato_de_data_errado': lambda: _mut(B.c08_ano_dois_digitos, formato_data='dd/mm/aaaa'),
    'ignora_o_indicador_dc': lambda: _mut(B.c02_dc_indicador, valor='sinal'),
    'csv_colunas_trocadas': lambda: _mut(B.c12_csv_ponto_virgula, csv_colunas=lambda c: {**c, 'valor': 'Saldo (R$)', 'saldo': 'Valor (R$)'}),
    'regex_perde_os_negativos': lambda: _mut(B.c07_so_totais, linha=r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>[\d.]+,\d{2})$'),
    'ordem_invertida': lambda: _mut(B.c01_colunas_credito_debito, ordem='decrescente'),
    'regex_nao_casa_nada': lambda: _mut(B.c10_paginas_e_quebra_no_historico, linha=r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<doc>\d{7})\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$'),
    'ignorar_come_lancamento_do_meio': lambda: _mut(B.c11_numeros_no_historico, ignorar=[r'^SALDO ANTERIOR', r'DEVOLUCAO']),
    'sem_tolerancia_de_centavo_no_erp': lambda: _mut(B.c20_erp_colunas_de_texto_vizinhas, arredondamento_centavo=None),
    'leu_alem_do_fim': lambda: _mut(B.c21_cabecalho_repetido_no_meio_da_pagina, fim=None, ignorar=[r'^Total\s+-?[\d.]+,\d{2}']),
}


@pytest.mark.parametrize('nome', list(ERRADAS))
def test_receita_errada_é_bloqueada(nome):
    raw, rec = ERRADAS[nome]()
    with pytest.raises(ValueError):
        L.aplicar(rec, raw, 'x.pdf' if raw.startswith(b'%PDF') else 'x.csv')


def test_ignorar_que_come_o_ultimo_lancamento_gera_aviso():
    # o último movimento não tem saldo depois dele para denunciar a falta: o motor avisa da linha pulada
    raw, rec = _mut(B.c11_numeros_no_historico, ignorar=[r'^SALDO ANTERIOR', r'JUROS'])
    r = L.aplicar(rec, raw, 'x.pdf')
    assert len(r['rows']) == 3 and any('puladas pela regra "ignorar"' in w and 'JUROS' in w for w in r['metadata']['warnings'])


def test_sem_prova_lê_mas_avisa():
    raw, rec = _mut(B.c07_so_totais, total_creditos=None, total_debitos=None)
    r = L.aplicar(rec, raw, 'x.pdf')
    assert r['metadata']['prova'] == 'sem_prova' and any('confer' in w.lower() for w in r['metadata']['warnings'])


def test_colunas_de_texto_vizinhas_e_centavo_marcado():
    _, raw, _, rec = B.c20_erp_colunas_de_texto_vizinhas()
    r = L.aplicar(rec, raw, 'x.pdf')
    assert all(x['pessoa'] in ('ASA INDUSTRIA E COM LT', 'NUTRILARA SUPLEMENT', 'G7NET SERVICOS INTERN', 'N & C TRANSPORTES') for x in r['rows'])
    assert all(x['descricao'].startswith('FATURA Nº') and x['descricao'].endswith('08912') for x in r['rows'])
    assert any(x.get('diferenca_saldo') for x in r['rows']) and any('1 centavo' in w for w in r['metadata']['warnings'])


def test_ciclo_da_ia_resposta_invalida_receita_errada_e_corrigida(monkeypatch):
    import ia_nucleo as IA
    _, raw, gab, certa = B.c03_data_so_no_primeiro_do_dia()
    errada = {k: v for k, v in certa.items() if k != 'linha_sem_data'}
    respostas = iter(['Claro! Segue a receita: (sem JSON)', json.dumps(errada), json.dumps(certa)])
    pedidos = []
    monkeypatch.setattr(IA, 'perguntar', lambda db, cid, agente, sis, msg, **k: (pedidos.append(msg), next(respostas))[1])
    receita, lido, erro = L.propor(None, 'a', raw, 'x.pdf', 'bank')
    assert erro is None and len(lido['rows']) == len(gab) and len(pedidos) == 3
    assert 'não veio em JSON' in pedidos[1] and 'falhou' in pedidos[2]


def test_ia_que_nunca_acerta_devolve_erro_sem_ler(monkeypatch):
    import ia_nucleo as IA
    _, raw, _, certa = B.c01_colunas_credito_debito()
    ruim = json.dumps({**certa, 'colunas': {**certa['colunas'], 'credito': 'Debito', 'debito': 'Credito'}})
    monkeypatch.setattr(IA, 'perguntar', lambda *a, **k: ruim)
    receita, lido, erro = L.propor(None, 'a', raw, 'x.pdf', 'bank')
    assert lido is None and 'não fecha' in erro


# ------------------------------------------------------------- PDFs reais (opcional: DMF_TEST_DOCUMENTS)

REAIS = os.environ.get('DMF_TEST_DOCUMENTS')
GMX = {'id': 'gmx-generico', 'nome': 'Gerente MAX (genérica)', 'tipo': 'finance', 'modo': 'colunas',
       'colunas': {'data': 'Data', 'descricao': 'Descrição', 'pessoa': 'Pessoa', 'forma': 'Forma Pagto', 'credito': 'Crédito', 'debito': 'Débito', 'saldo': 'Saldo'},
       'arredondamento_centavo': True, 'formato_data': 'dd/mm/aaaa', 'descricao_extra': 'abaixo',
       'ignorar': [r'SALDO ANTERIOR', r'^Sub Total', r'^Saldo Anterior', r'^Total ', r'^Saldo Atual', r'Página \d+ de \d+'],
       'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>-?[\d.]+,\d{2})'}


@pytest.mark.skipif(not REAIS, reason='DMF_TEST_DOCUMENTS não definido')
def test_receita_generica_igual_ao_leitor_nativo_nos_financeiros_reais():
    from hub_imports import process
    arquivos = sorted(p for p in Path(REAIS).rglob('*.pdf') if b'GERENTE MAX' in p.read_bytes()[:0] or 'MTZ' in p.name or True)
    conferidos = 0
    for p in arquivos:
        raw = p.read_bytes()
        try:
            nat = process(raw, p.name, 'finance')['rows']
        except Exception:
            continue
        r = L.aplicar(copy.deepcopy(GMX), raw, p.name)
        assert sorted((x['data'], x['valor']) for x in r['rows']) == sorted((x['data'], str(x['valor'])) for x in nat), p.name
        conferidos += 1
    if not conferidos:
        pytest.skip('nenhum financeiro Gerente MAX na pasta')
