"""v3.0.72 — XML das provisões: NFS-e de Salvador em ConsultarNfseResposta/ListaNfse, consignação (1.918/1.919) fora,
5.929 compra, histórico padrão, filtro por mês e tipo, totais para conferir com o SIEG e contas por grupo de itens.
XMLs sintéticos."""
import asyncio
import io
import sqlite3
import zipfile
from decimal import Decimal

import pytest

import hub_setup
import notas_mv_v353 as MV
import notas_natureza_v363 as NAT
import provisao_xml_v356 as P

TOMA = '11222333000181'


def _abrasf_lista(numero, valor, cnpj='14406482000199', n_notas=1):
    comp = ''.join(f'''<CompNfse><Nfse><InfNfse><Numero>{numero + k}</Numero><CodigoVerificacao>AB{k}</CodigoVerificacao><DataEmissao>2026-09-25T17:07:05</DataEmissao>
      <Competencia>2026-09-01T00:00:00</Competencia><Servico><Valores><ValorServicos>{valor}</ValorServicos><IssRetido>2</IssRetido>
      <ValorLiquidoNfse>{valor}</ValorLiquidoNfse></Valores><ItemListaServico>1719</ItemListaServico><Discriminacao>Honorarios contabeis set/2026</Discriminacao></Servico>
      <PrestadorServico><IdentificacaoPrestador><Cnpj>{cnpj}</Cnpj></IdentificacaoPrestador><RazaoSocial>ESCRITORIO FICTICIO LTDA</RazaoSocial></PrestadorServico>
      <TomadorServico><IdentificacaoTomador><CpfCnpj><Cnpj>{TOMA}</Cnpj></CpfCnpj></IdentificacaoTomador></TomadorServico></InfNfse></Nfse></CompNfse>''' for k in range(n_notas))
    return f'<ConsultarNfseResposta xmlns="http://www.abrasf.org.br/nfse.xsd"><ListaNfse>{comp}</ListaNfse></ConsultarNfseResposta>'.encode()


def _nfe(numero, itens, fin='1', emissao='2026-09-10', emit='22333444000155', nome='DISTRIBUIDORA FICTICIA LTDA'):
    det = ''.join(f'''<det nItem="{k + 1}"><prod><xProd>{p}</xProd><NCM>{ncm}</NCM><CFOP>{cfop}</CFOP><qCom>{q}</qCom><uCom>UN</uCom>
      <vUnCom>{u}</vUnCom><vProd>{v}</vProd></prod><imposto><ICMS><ICMS00/></ICMS></imposto></det>''' for k, (p, ncm, cfop, q, u, v) in enumerate(itens))
    tot = sum(Decimal(v) for *_, v in itens)
    return f'''<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe2926{numero:038d}"><ide><nNF>{numero}</nNF><dhEmi>{emissao}T10:00:00-03:00</dhEmi>
      <finNFe>{fin}</finNFe><natOp>VENDA</natOp></ide><emit><CNPJ>{emit}</CNPJ><xNome>{nome}</xNome></emit><dest><CNPJ>{TOMA}</CNPJ></dest>{det}
      <total><ICMSTot><vNF>{tot}</vNF></ICMSTot></total></infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>'''.encode()


def _zip(arqs):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n, d in arqs:
            z.writestr(n, d)
    return b.getvalue()


def test_nfse_salvador_consultar_nfse_resposta_e_lista_com_varias():
    n = P.ler_xml(_abrasf_lista(8588, '17831.00'), 'B4ZPHKPS.xml')
    assert (n['numero'], n['total'], n['fornecedor_cod'], n['tomador']) == ('8588', Decimal('17831.00'), '14406482000199', TOMA)
    notas, erros = P.ler_pacote(_zip([('lista.xml', _abrasf_lista(100, '50.00', n_notas=3))]), 'x.zip')
    assert [x['numero'] for x in notas] == ['100', '101', '102'] and not erros


def test_cfop_consignacao_e_ecf():
    assert NAT.tipo_cfop('1918') == NAT.tipo_cfop('1919') == NAT.tipo_cfop('5917') == 'remessa'
    assert NAT.tipo_cfop('5929') == 'compra' and NAT.tipo_cfop('1202') == 'devolucao' and NAT.tipo_cfop('5114') == 'compra'


def test_historico_padrao_curto():
    base = {'modelo': 'NF-e', 'numero': '954', 'fornecedor': 'J.  OLIVEIRA COMERCIO LTDA', 'devolucao': False,
            'descricao': 'TEXTO MUITO LONGO ' * 30}
    assert MV.historico(base) == 'VALOR REF. NF 954 - J. OLIVEIRA COMERCIO LTDA'
    assert MV.historico({**base, 'modelo': 'NFS-e', 'numero': '8588'}) == 'VALOR REF. NFS-e 8588 - J. OLIVEIRA COMERCIO LTDA'
    assert MV.historico({**base, 'modelo': 'CT-e'}).startswith('VALOR REF. CT-e 954')
    assert MV.historico({**base, 'devolucao': True}) == 'DEVOLUÇÃO REF. NF 954 - J. OLIVEIRA COMERCIO LTDA'
    assert len(MV.historico({**base, 'fornecedor': 'X' * 300})) <= 120


@pytest.fixture
def db(monkeypatch):
    d = sqlite3.connect(':memory:')

    class _C:
        def __enter__(self): return d
        def __exit__(self, *a): return False
    monkeypatch.setattr(P, '_ctx', lambda req, cid, g=False: (cid, lambda: _C()))
    monkeypatch.setattr(hub_setup, 'company_record', lambda db, cid: (TOMA, 'EMPRESA FICTICIA'))
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {})
    monkeypatch.setattr(MV, '_conta_ok', lambda db, cid, c: str(c or '').strip())
    return d


class _UF:
    def __init__(self, raw): self.raw, self.filename = raw, 'xmls.zip'
    async def read(self, n=None): return self.raw


def _importar(arqs):
    return asyncio.run(P.rota_ler('c1', None, _UF(_zip(arqs))))


def test_filtro_mes_tipo_totais_e_consignacao_fora(db):
    _importar([
        ('a.xml', _nfe(1, [('DIPIRONA 500MG', '30049099', '5102', '10', '2.00', '20.00'), ('LUVA PROCEDIMENTO M', '40151900', '5102', '5', '16.00', '80.00')])),
        ('b.xml', _nfe(2, [('CAMA HOSPITALAR ELETRICA', '94029010', '6102', '1', '9800.00', '9800.00')], emissao='2026-08-20')),
        ('c.xml', _nfe(3, [('STENT CONSIGNADO', '90213190', '1918', '1', '13195.99', '13195.99')], fin='4')),
        ('d.xml', _nfe(4, [('PAPEL A4', '48025610', '1202', '2', '349.00', '698.00')], fin='4')),
        ('e.xml', _abrasf_lista(8588, '17831.00')),
    ])
    r = P.rota_resumo('c1', None)
    assert r['modelos'] == {'NF-e': 3, 'NFS-e': 1} and r['devolucoes'] == 1 and r['meses_todos'] == ['2026-08', '2026-09']
    assert {(t['mes'], t['modelo'], t['notas'], t['valor'], t['liquido']) for t in r['totais']} == {
        ('2026-08', 'NF-e', 1, '9.800,00', '9.800,00'), ('2026-09', 'NF-e', 2, '798,00', '-598,00'), ('2026-09', 'NFS-e', 1, '17.831,00', '17.831,00')}
    assert r['fora_motivos'][0]['motivo'].startswith('CFOP 1.918 devolução de mercadoria em consignação') and r['fora_motivos'][0]['valor'] == '13.195,99'
    s = P.rota_resumo('c1', None, '2026-09', 'mercadoria')
    assert s['notas'] == 2 and s['filtro'] == {'mes': '2026-09', 'tipo': 'mercadoria'} and s['modelos'] == {'NF-e': 2}
    assert P.rota_resumo('c1', None, '2026-08', 'servico')['notas'] == 0
    f = P.rota_fornecedor('c1', '22333444000155', None, '2026-08')
    assert [n['numero'] for n in f['notas']] == ['2']


def test_grupos_rateiam_a_nota_pelos_itens_e_imobilizado_vem_antes_do_ncm(db):
    _importar([('a.xml', _nfe(1, [('DIPIRONA 500MG', '30049099', '5102', '10', '2.00', '20.00'), ('LUVA PROCEDIMENTO M', '40151900', '5102', '5', '16.00', '80.00')])),
               ('b.xml', _nfe(2, [('MONITOR MULTIPARAMETRO', '90181990', '6102', '1', '9800.00', '9800.00'), ('SERINGA 10ML', '90183119', '6102', '100', '0.50', '50.00')]))])
    g = {x['grupo']: x for x in P.rota_grupos('c1', None)['grupos']}
    assert g['medicamentos']['valor'] == '20,00' and g['material_hospitalar']['itens'] == 2 and g['IMOB:MED']['valor'] == '9.800,00'  # v3.0.72.4: por tipo
    for grupo, conta in (('medicamentos', '1101'), ('material_hospitalar', '1102'), ('IMOB', '1301')):
        asyncio.run(P.rota_grupos_salvar('c1', type('R', (), {'json': staticmethod(lambda grupo=grupo, conta=conta: _aw({'grupo': grupo, 'debito': conta}))})()))
    _, notas, *_ = P._estado(db, 'c1')
    por = {n['numero']: {d['conta']: d['valor'] for d in n.get('debitos_ncm') or []} for n in notas}
    assert por['1'] == {'1101': Decimal('20.00'), '1102': Decimal('80.00')}          # uma nota, duas contas
    assert por['2'] == {'1301': Decimal('9800.00'), '1102': Decimal('50.00')}        # monitor caro → imobilizado, seringa → material
    assert P.rota_grupos('c1', None)['notas_com_mais_de_um_grupo'] == 2


async def _aw(v):
    return v
