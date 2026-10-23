"""v1.9.8 — Auditoria da ECD: arquivo sintético consistente não tem erro; cada defeito injetado é apontado com a regra,
a linha e a evidência; classes erro / alerta / não verificado separadas; cruzamento com o Balancete do Saldovera."""
import json

import pytest

import ecd_sintetica as S
import ecd_v198 as X
from test_v109_motor import client as _client  # noqa: F401


def _codigos(raw, empresa=None):
    _, A, R = X.auditar(raw, empresa)
    return {a['codigo'] for a in A.lista if a['gravidade'] == 'erro'}, {a['codigo'] for a in A.lista if a['gravidade'] == 'alerta'}, A, R


def test_ecd_consistente_nao_tem_erro_nem_alerta():
    erros, alertas, A, R = _codigos(S.gerar())
    assert not erros and not alertas
    assert (R['lancamentos'], R['periodos'], R['forma'], R['leiaute']) == (38, 12, 'G', '9.00')
    # o que depende de tabela/serviço externo aparece como "não verificado", nunca como aprovado
    assert {a['codigo'] for a in A.lista if a['gravidade'] == 'nao_verificado'} >= {'NV-REF', 'NV-ASSIN', 'NV-PGE'}


@pytest.mark.parametrize('defeito,esperado', [
    ('lancamento_desbalanceado', {'LAN-SOMA'}),
    ('conta_inexistente', {'PAR-CONTA'}),
    ('conta_sintetica', {'PAR-SINT'}),
    ('sem_historico', {'LAN-HIST'}),
    ('lancamento_fora_periodo', {'LAN-FORA', 'SLD-SEMPER'}),
    ('numero_repetido', {'LAN-DUP'}),
    ('sem_mapeamento', {'PLC-SEMREF'}),
    ('natureza_diferente', {'PLC-NATSUP'}),
    ('nivel_analitica_3', {'PLC-NIVEL4'}),
    ('saldo_quebrado', {'SLD-EQUACAO', 'SLD-CONT'}),
    ('balanco_errado', {'BAL-SALDO', 'BAL-AP'}),
    ('sem_contador', {'ASS-CONTADOR'}),
    ('linhas_erradas', {'EST-9999', 'EST-TERMO'}),
    ('linha_quebrada', {'EST-FORMATO'}),
    ('i355_diferente', {'RES-ZERAMENTO'}),
])
def test_cada_defeito_vira_erro_com_regra_e_linha(defeito, esperado):
    erros, _, A, _ = _codigos(S.gerar([defeito]))
    assert esperado <= erros, (defeito, erros)
    for a in A.lista:
        if a['codigo'] in esperado:
            assert a['exemplos'] and (a['exemplos'][0]['linha'] or a['exemplos'][0]['conta'] or a['exemplos'][0]['lancamento'] or a['exemplos'][0]['periodo'])


def test_regras_do_manual_citadas():
    _, _, A, _ = _codigos(S.gerar(['saldo_quebrado', 'lancamento_desbalanceado', 'sem_mapeamento']))
    regras = {a['codigo']: a['regra'] for a in A.lista}
    assert regras['SLD-EQUACAO'] == 'REGRA_VALIDACAO_SALDO_FINAL' and regras['PLC-SEMREF'] == 'REGRA_I051_OBRIGATORIO'
    eq = next(a for a in A.lista if a['codigo'] == 'SLD-EQUACAO')
    assert '1.1.1.01.001' in eq['exemplos'][0]['conta'] and 'informado' in eq['exemplos'][0]['evidencia']


def test_resultado_nao_encerrado_e_alerta_nao_erro():
    erros, alertas, _, _ = _codigos(S.gerar(['sem_encerramento']))
    assert 'RES-ABERTO' in alertas and 'RES-ABERTO' not in erros


def test_sem_plano_referencial_nao_exige_i051():
    erros, _, _, R = _codigos(S.gerar(['sem_plano_referencial']))
    assert 'PLC-SEMREF' not in erros and R['plano_referencial'] == ''


def test_repeticoes_sao_agrupadas():
    raw = S.gerar(['sem_historico']).replace(b'|RECEBIMENTO NF 2|', b'||')
    _, _, A, _ = _codigos(raw)
    a = next(a for a in A.lista if a['codigo'] == 'LAN-HIST')
    assert a['ocorrencias'] == 2 and len(a['exemplos']) == 2


def test_rota_cruza_com_balancete_e_guarda_original(_client):
    t, h = _client
    import hub_api
    from hub_api import _db
    STORE = None
    with _db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS analysis_v1 (id TEXT PRIMARY KEY,company_id TEXT NOT NULL,kind TEXT NOT NULL,sha256 TEXT NOT NULL,plan_version TEXT NOT NULL,filename TEXT NOT NULL,result_json TEXT NOT NULL,created_at TEXT NOT NULL)')
        rows = [{'codigo': '5', 'classificacao': '1.1.1.01.001', 'descricao': 'CAIXA', 'saldo_atual': '1000.00'},
                {'codigo': '6', 'classificacao': '1.1.1.01.002', 'descricao': 'BANCO MOVIMENTO', 'saldo_atual': '9999.99'}]
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', ('bal3', 'a', 'balancete', 'f' * 64, 'v', 'balancete_mar.pdf',
                                                                          json.dumps({'metadata': {'start': '01/03/2025', 'end': '31/03/2025'}, 'rows': rows}), '2025-04-02'))
    raw = S.gerar()
    r = t.post('/api/v20/company/a/ecd/auditar', headers=h, files={'file': ('ecd.txt', raw)})
    assert r.status_code == 200, r.text
    j = r.json()
    sv = [a for a in j['achados'] if a['codigo'] == 'SV-BALANCETE']
    assert len(sv) == 1 and sv[0]['gravidade'] == 'alerta' and '1.1.1.01.002' in sv[0]['exemplos'][0]['conta']
    assert j['resumo']['cruzamentos'][0]['contas_conferidas'] == 2 and j['resumo']['erros'] == 0
    STORE = hub_api.STORE
    assert (STORE / 'ecd' / 'a').is_dir() and any(p.read_bytes() == raw for p in (STORE / 'ecd' / 'a').iterdir())
    lst = t.get('/api/v20/company/a/ecd/auditorias').json()['auditorias']
    assert lst[0]['id'] == j['id'] and t.get(f'/api/v20/company/a/ecd/auditoria/{j["id"]}').json()['resumo']['lancamentos'] == 38
    # arquivo de outra empresa: apontado
    outro = raw.replace(b'11222333000181', b'11444777000161')
    j2 = t.post('/api/v20/company/a/ecd/auditar', headers=h, files={'file': ('o.txt', outro)}).json()
    assert any(a['codigo'] == 'ABR-EMPRESA' for a in j2['achados'])
    assert t.post('/api/v20/company/a/ecd/auditar', headers=h, files={'file': ('x.txt', b'qualquer coisa')}).status_code == 422
