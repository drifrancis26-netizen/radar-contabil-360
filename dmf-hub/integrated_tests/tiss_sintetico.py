"""Demonstrativo de Pagamento TISS sintético (dados inventados), no formato de ctm_demonstrativoPagamento do esquema
público 3.00.01. Serve para testes e demonstração; nenhum dado de cliente. Defeitos injetáveis por parâmetro."""
from decimal import Decimal

NS = 'http://www.ans.gov.br/padroes/tiss/schemas'


def _v(x):
    return f'{Decimal(str(x)):.2f}'


def demonstrativo(numero='D0001', registro_ans='999991', operadora='OPERADORA FICTICIA SAUDE', cnpj='11222333000181',
                  data_pagamento='2026-10-15', protocolos=None, ajustes=None, total_liberado=None, final=None,
                  com_glosa=True, sem_cabecalho=False):
    """protocolos: [(protocolo, lote, informado, processado, liberado)]; ajustes: [(indicador '1'|'2', descricao, valor)]."""
    protocolos = protocolos or [('P100', 'L10', '1000.00', '1000.00', '900.00'), ('P101', 'L11', '500.00', '480.00', '480.00')]
    ajustes = ajustes or []
    inf = sum(Decimal(p[2]) for p in protocolos)
    proc = sum(Decimal(p[3]) for p in protocolos)
    lib = sum(Decimal(p[4]) for p in protocolos)
    deb = sum(Decimal(a[2]) for a in ajustes if a[0] == '1')
    cred = sum(Decimal(a[2]) for a in ajustes if a[0] == '2')
    x = ['<ans:demonstrativoPagamento>']
    if not sem_cabecalho:
        x.append(f'<ans:cabecalhoDemonstrativo><ans:registroANS>{registro_ans}</ans:registroANS>'
                 f'<ans:numeroDemonstrativo>{numero}</ans:numeroDemonstrativo><ans:nomeOperadora>{operadora}</ans:nomeOperadora>'
                 f'<ans:numeroCNPJ>{cnpj}</ans:numeroCNPJ><ans:dataEmissao>{data_pagamento}</ans:dataEmissao></ans:cabecalhoDemonstrativo>')
    x.append('<ans:dadosContratado><ans:dadosPrestador><ans:codigoPrestadorNaOperadora>000123</ans:codigoPrestadorNaOperadora>'
             '<ans:nomeContratado>CLINICA EXEMPLO LTDA</ans:nomeContratado></ans:dadosPrestador><ans:CNES>1234567</ans:CNES></ans:dadosContratado>')
    x.append(f'<ans:dadosPagamento><ans:dataPagamento>{data_pagamento}</ans:dataPagamento><ans:formaPagamento>1</ans:formaPagamento>'
             '<ans:banco>0341</ans:banco><ans:agencia>0001</ans:agencia><ans:nrContaCheque>12345-6</ans:nrContaCheque></ans:dadosPagamento>')
    for prot, lote, i, p, l in protocolos:
        g = f'<ans:valorGlosa>{_v(Decimal(i) - Decimal(l))}</ans:valorGlosa>' if com_glosa else ''
        x.append(f'<ans:dadosResumo><ans:relacaoProtocolos><ans:dataProtocolo>2026-09-30</ans:dataProtocolo>'
                 f'<ans:numeroProtocolo>{prot}</ans:numeroProtocolo><ans:numeroLote>{lote}</ans:numeroLote>'
                 f'<ans:valorInformado>{_v(i)}</ans:valorInformado><ans:valorProcessado>{_v(p)}</ans:valorProcessado>'
                 f'<ans:valorLiberado>{_v(l)}</ans:valorLiberado>{g}</ans:relacaoProtocolos></ans:dadosResumo>')
    x.append(f'<ans:valorInformadoBruto>{_v(inf)}</ans:valorInformadoBruto><ans:valorProcessadoBruto>{_v(proc)}</ans:valorProcessadoBruto>'
             f'<ans:valorLiberadoBruto>{_v(total_liberado if total_liberado is not None else lib)}</ans:valorLiberadoBruto>')
    if com_glosa:
        x.append(f'<ans:valorGlosaBruto>{_v(inf - lib)}</ans:valorGlosaBruto>')
    if ajustes:
        x.append('<ans:demaisDebitosCreditos>' + ''.join(
            f'<ans:descontos><ans:indicador>{ind}</ans:indicador><ans:tipoDebitoCredito>01</ans:tipoDebitoCredito>'
            f'<ans:descricaoDbCr>{desc}</ans:descricaoDbCr><ans:valorDbCr>{_v(val)}</ans:valorDbCr></ans:descontos>'
            for ind, desc, val in ajustes) + '</ans:demaisDebitosCreditos>')
        x.append(f'<ans:totalDemaisDebitos>{_v(deb)}</ans:totalDemaisDebitos><ans:totalDemaisCreditos>{_v(cred)}</ans:totalDemaisCreditos>')
    x.append(f'<ans:valorFinalReceber>{_v(final if final is not None else lib - deb + cred)}</ans:valorFinalReceber>')
    x.append('</ans:demonstrativoPagamento>')
    return ''.join(x)


def mensagem(*demonstrativos, prefixo='', versao='3.00.01'):
    """Embrulha um ou mais demonstrativos numa mensagem TISS da operadora para o prestador."""
    corpo = ''.join(f'<ans:demonstrativosRetorno>{d}</ans:demonstrativosRetorno>' for d in demonstrativos)
    return (f'<?xml version="1.0" encoding="ISO-8859-1"?>{prefixo}<ans:mensagemTISS xmlns:ans="{NS}">'
            f'<ans:cabecalho><ans:identificacaoTransacao><ans:tipoTransacao>DEMONSTRATIVO_PAGAMENTO</ans:tipoTransacao>'
            f'<ans:sequencialTransacao>1</ans:sequencialTransacao><ans:dataRegistroTransacao>2026-10-15</ans:dataRegistroTransacao>'
            f'<ans:horaRegistroTransacao>10:00:00</ans:horaRegistroTransacao></ans:identificacaoTransacao>'
            f'<ans:Padrao>{versao}</ans:Padrao></ans:cabecalho><ans:operadoraParaPrestador>{corpo}</ans:operadoraParaPrestador>'
            f'</ans:mensagemTISS>').encode('iso-8859-1')


def mes_ficticio():
    """Um mês inventado de uma clínica: 3 operadoras, 5 demonstrativos, e o extrato do banco com as armadilhas comuns."""
    arquivos = [
        mensagem(demonstrativo('D1001', '999991', 'OPERADORA ALFA SAUDE', '11222333000181', '2026-10-05',
                               [('P501', 'L51', '18250.40', '18250.40', '16980.15'), ('P502', 'L52', '7410.00', '7410.00', '7410.00')],
                               [('1', 'IRRF', '365.85'), ('1', 'ISS RETIDO', '487.80')])),
        mensagem(demonstrativo('D1002', '999991', 'OPERADORA ALFA SAUDE', '11222333000181', '2026-10-20',
                               [('P503', 'L53', '9120.00', '9000.00', '8100.00')])),
        mensagem(demonstrativo('D2001', '999992', 'BETA ASSISTENCIA MEDICA', '22333444000172', '2026-10-10',
                               [('P610', 'L61', '32500.00', '32500.00', '27300.00'), ('P611', 'L62', '4800.00', '4800.00', '4800.00')],
                               [('2', 'ACERTO RECURSO DE GLOSA', '1250.00')])),
        mensagem(demonstrativo('D3001', '999993', 'GAMA PLANOS DE SAUDE', '33444555000163', '2026-10-15',
                               [('P720', 'L71', '5600.00', '5600.00', '5600.00')]),
                 demonstrativo('D3002', '999993', 'GAMA PLANOS DE SAUDE', '33444555000163', '2026-10-28',
                               [('P721', 'L72', '5600.00', '5600.00', '5600.00')])),
    ]
    extrato = [
        {'id': 1, 'data': '2026-10-05', 'valor': Decimal('23536.50'), 'historico': 'TED RECEBIDA OPERADORA ALFA'},   # D1001 líquido
        {'id': 2, 'data': '2026-10-06', 'valor': Decimal('-4200.00'), 'historico': 'PAGAMENTO FORNECEDOR'},
        {'id': 3, 'data': '2026-10-13', 'valor': Decimal('33350.00'), 'historico': 'PIX RECEBIDO BETA ASSIST'},      # D2001, 3 dias depois
        {'id': 4, 'data': '2026-10-15', 'valor': Decimal('5600.00'), 'historico': 'TED GAMA PLANOS'},                # D3001
        {'id': 5, 'data': '2026-10-16', 'valor': Decimal('5600.00'), 'historico': 'DEPOSITO PARTICULAR'},            # mesmo valor: confunde
        {'id': 6, 'data': '2026-10-21', 'valor': Decimal('7900.00'), 'historico': 'TED RECEBIDA OPERADORA ALFA'},    # D1002 pago a menor
        # D3002 (28/10, R$ 5.600,00) não caiu na conta
    ]
    return arquivos, extrato
