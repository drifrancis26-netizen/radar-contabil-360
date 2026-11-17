"""v3.0.152: Vero responde perguntas normativas com trechos da base interna (sem IA: localiza; nunca inventa)."""
import sqlite3
import normas_v3150 as N
import pergunte_v197 as P
from test_normas_v3150 import HTML_V1


class D:
    def __init__(self, db): self.db = db


def test_interpreta_pergunta_normativa_e_nao_rouba_lancamentos():
    assert P.interpretar('essa nota dá crédito de IBS?', [])[0]['ferramenta'] == 'normas'
    assert P.interpretar('aliquota reduzida para hospital na reforma', [])[0]['ferramenta'] == 'normas'
    a = P.interpretar('o que diz o art. 3 em 01/03/2027?', [])[0]
    assert a['ferramenta'] == 'normas' and a['args']['em'] == '2027-03-01'
    assert P.interpretar('quanto pagamos de impostos em agosto?', ['2026-08'])[0]['ferramenta'] != 'normas'


def test_consulta_e_resposta_sem_ia():
    db = sqlite3.connect(':memory:'); N.schema(db)
    vazio = P.c_normas(D(db), q='credito ibs')
    assert 'base de normas ainda está vazia' in P.responder_sem_ia([vazio])
    N.importar(db, chave='lc-ex', titulo='LC Exemplo', esfera='federal', texto=N.texto_do_arquivo('a.html', HTML_V1.encode()), vigencia_inicio='2026-01-01')
    r = P.c_normas(D(db), q='essa nota da credito de ibs?', em='2026-06-01')
    assert r['itens'][0]['ref'] == 'Art. 2º' and r['documentos_na_base'] == 1
    t = P.responder_sem_ia([r])
    assert 'Art. 2º — LC Exemplo' in t and 'não interpreto' in t
    r = P.c_normas(D(db), q='convencao coletiva dos vigilantes', em='2026-06-01')
    assert r['itens'] == [] and 'Não encontrei' in P.responder_sem_ia([r])
