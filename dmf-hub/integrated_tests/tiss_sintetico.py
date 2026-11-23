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


# ---------------------------------------------------------------- v3.0.190: Demonstrativo de Análise de Conta (inventado)
def _motivo(tag, cod, desc=''):
    return f'<ans:{tag}><ans:codigoGlosa>{cod}</ans:codigoGlosa>' + (f'<ans:descricaoGlosa>{desc}</ans:descricaoGlosa>' if desc else '') + f'</ans:{tag}>'


def analise(numero='A0001', registro_ans='999991', operadora='OPERADORA FICTICIA SAUDE', data='2026-10-20', protocolos=None,
            geral_liberado=None, glosa_geral=True, nome_paciente='PACIENTE FICTICIO DA SILVA', carteira='0000111122223333'):
    """protocolos: [{'protocolo','lote','data','glosa_prot':(cod, valor)|None, 'guias':[{'guia','motivos_guia':[(cod,desc)],
    'glosa_guia_extra': valor, 'itens':[(cod_proc, desc_proc, informado, liberado, [(valor_glosa, tipo)])]}]}]
    Os totais de guia, protocolo e geral são calculados a partir dos itens (o arquivo fecha), salvo geral_liberado."""
    protocolos = protocolos or [{'protocolo': 'P900', 'lote': 'L90', 'data': '2026-09-30', 'guias': [
        {'guia': 'G1', 'itens': [('10101012', 'CONSULTA EM CONSULTORIO', '200.00', '200.00', [])]},
        {'guia': 'G2', 'itens': [('40301630', 'HEMOGRAMA', '50.00', '30.00', [('20.00', '1801')]),
                                 ('40302580', 'GLICOSE', '30.00', '0.00', [('30.00', '1705')])]}]}]
    D_ = Decimal
    x = ['<ans:demonstrativoAnaliseConta>',
         f'<ans:cabecalhoDemonstrativo><ans:registroANS>{registro_ans}</ans:registroANS><ans:numeroDemonstrativo>{numero}</ans:numeroDemonstrativo>'
         f'<ans:nomeOperadora>{operadora}</ans:nomeOperadora><ans:numeroCNPJ>11222333000181</ans:numeroCNPJ><ans:dataEmissao>{data}</ans:dataEmissao></ans:cabecalhoDemonstrativo>',
         '<ans:dadosPrestador><ans:dadosContratado><ans:codigoPrestadorNaOperadora>000123</ans:codigoPrestadorNaOperadora>'
         '<ans:nomeContratado>CLINICA EXEMPLO LTDA</ans:nomeContratado></ans:dadosContratado><ans:CNES>1234567</ans:CNES></ans:dadosPrestador><ans:dadosConta>']
    G_inf = G_lib = G_glo = D_('0')
    for p in protocolos:
        P_inf = P_lib = P_glo = D_('0')
        corpo = []
        for g in p['guias']:
            inf = sum(D_(i[2]) for i in g['itens'])
            lib = sum(D_(i[3]) for i in g['itens']) - D_(g.get('glosa_guia_extra', '0'))
            glo = inf - lib
            itens = ''.join(
                f'<ans:detalhesGuia><ans:dataRealizacao>2026-09-15</ans:dataRealizacao><ans:procedimento><ans:codigoTabela>22</ans:codigoTabela>'
                f'<ans:codigoProcedimento>{c}</ans:codigoProcedimento><ans:descricaoProcedimento>{d}</ans:descricaoProcedimento></ans:procedimento>'
                f'<ans:valorInformado>{_v(i)}</ans:valorInformado><ans:qtdExecutada>1.0000</ans:qtdExecutada><ans:valorProcessado>{_v(i)}</ans:valorProcessado>'
                f'<ans:valorLiberado>{_v(l)}</ans:valorLiberado>'
                + ''.join(f'<ans:relacaoGlosa><ans:valorGlosa>{_v(vg)}</ans:valorGlosa><ans:tipoGlosa>{tg}</ans:tipoGlosa></ans:relacaoGlosa>' for vg, tg in gl)
                + '</ans:detalhesGuia>' for c, d, i, l, gl in g['itens'])
            corpo.append(f'<ans:relacaoGuias><ans:numeroGuiaPrestador>{g["guia"]}</ans:numeroGuiaPrestador><ans:numeroGuiaOperadora>OP{g["guia"]}</ans:numeroGuiaOperadora>'
                         f'<ans:senha>S{g["guia"]}</ans:senha><ans:nomeBeneficiario>{nome_paciente}</ans:nomeBeneficiario><ans:numeroCarteira>{carteira}</ans:numeroCarteira>'
                         f'<ans:dataInicioFat>2026-09-15</ans:dataInicioFat>'
                         + ''.join(_motivo('motivoGlosaGuia', c, d) for c, d in g.get('motivos_guia', []))
                         + itens + f'<ans:valorInformadoGuia>{_v(inf)}</ans:valorInformadoGuia><ans:valorProcessadoGuia>{_v(inf)}</ans:valorProcessadoGuia>'
                         f'<ans:valorLiberadoGuia>{_v(lib)}</ans:valorLiberadoGuia><ans:valorGlosaGuia>{_v(glo)}</ans:valorGlosaGuia></ans:relacaoGuias>')
            P_inf, P_lib, P_glo = P_inf + inf, P_lib + lib, P_glo + glo
        gp = p.get('glosa_prot')
        if gp:
            P_lib -= D_(gp[1]); P_glo += D_(gp[1])
        x.append(f'<ans:dadosProtocolo><ans:numeroLotePrestador>{p["lote"]}</ans:numeroLotePrestador><ans:numeroProtocolo>{p["protocolo"]}</ans:numeroProtocolo>'
                 f'<ans:dataProtocolo>{p["data"]}</ans:dataProtocolo><ans:valorProtocolo>{_v(P_inf)}</ans:valorProtocolo><ans:valorGlosaProtocolo>{_v(P_glo)}</ans:valorGlosaProtocolo>'
                 + (_motivo('GlosaProtocolo', gp[0]) if gp else '') + ''.join(corpo)
                 + f'<ans:valorInformadoProtocolo>{_v(P_inf)}</ans:valorInformadoProtocolo><ans:valorProcessadoProtocolo>{_v(P_inf)}</ans:valorProcessadoProtocolo>'
                 f'<ans:valorLiberadoProtocolo>{_v(P_lib)}</ans:valorLiberadoProtocolo><ans:valorGlosaProtocolo>{_v(P_glo)}</ans:valorGlosaProtocolo></ans:dadosProtocolo>')
        G_inf, G_lib, G_glo = G_inf + P_inf, G_lib + P_lib, G_glo + P_glo
    x.append(f'</ans:dadosConta><ans:valorInformadoGeral>{_v(G_inf)}</ans:valorInformadoGeral><ans:valorProcessadoGeral>{_v(G_inf)}</ans:valorProcessadoGeral>'
             f'<ans:valorLiberadoGeral>{_v(geral_liberado if geral_liberado is not None else G_lib)}</ans:valorLiberadoGeral>'
             + (f'<ans:valorGlosaGeral>{_v(G_glo)}</ans:valorGlosaGeral>' if glosa_geral else '') + '</ans:demonstrativoAnaliseConta>')
    return ''.join(x)


def mensagem_analise(*analises):
    corpo = ''.join(f'<ans:demonstrativosRetorno>{a}</ans:demonstrativosRetorno>' for a in analises)
    return (f'<?xml version="1.0" encoding="ISO-8859-1"?><ans:mensagemTISS xmlns:ans="{NS}"><ans:cabecalho><ans:identificacaoTransacao>'
            f'<ans:tipoTransacao>DEMONSTRATIVO_ANALISE_CONTA</ans:tipoTransacao><ans:sequencialTransacao>1</ans:sequencialTransacao>'
            f'<ans:dataRegistroTransacao>2026-10-20</ans:dataRegistroTransacao><ans:horaRegistroTransacao>10:00:00</ans:horaRegistroTransacao>'
            f'</ans:identificacaoTransacao><ans:Padrao>3.00.01</ans:Padrao></ans:cabecalho><ans:operadoraParaPrestador>{corpo}</ans:operadoraParaPrestador></ans:mensagemTISS>').encode('iso-8859-1')


def analises_ficticias():
    """Três análises inventadas do mesmo mês fictício de mes_ficticio(): protocolos P501..P721 com glosas por motivo."""
    alfa = analise('AC1001', '999991', 'OPERADORA ALFA SAUDE', '2026-10-01', [
        {'protocolo': 'P501', 'lote': 'L51', 'data': '2026-08-30', 'guias': [
            {'guia': 'A-1', 'itens': [('40301630', 'HEMOGRAMA COMPLETO', '6250.40', '5600.15', [('650.25', '1801')])]},
            {'guia': 'A-2', 'itens': [('20104103', 'SESSAO DE FISIOTERAPIA', '12000.00', '11380.00', [('620.00', '1705')])]}]},
        {'protocolo': 'P502', 'lote': 'L52', 'data': '2026-08-30', 'guias': [
            {'guia': 'A-3', 'itens': [('10101012', 'CONSULTA EM CONSULTORIO', '7410.00', '7410.00', [])]}]}])
    alfa2 = analise('AC1002', '999991', 'OPERADORA ALFA SAUDE', '2026-10-16', [
        {'protocolo': 'P503', 'lote': 'L53', 'data': '2026-09-15', 'glosa_prot': ('1308', '120.00'), 'guias': [
            {'guia': 'A-4', 'itens': [('40301630', 'HEMOGRAMA COMPLETO', '9120.00', '8220.00', [('900.00', '1801')])]}]}])
    beta = analise('BC2001', '999992', 'BETA ASSISTENCIA MEDICA', '2026-10-06', [
        {'protocolo': 'P610', 'lote': 'L61', 'data': '2026-09-05', 'guias': [
            {'guia': 'B-1', 'motivos_guia': [('3052', 'CONTA SEM AUTORIZACAO PREVIA')], 'glosa_guia_extra': '3200.00',
             'itens': [('31009069', 'COLECISTECTOMIA', '20500.00', '20500.00', [])]},
            {'guia': 'B-2', 'itens': [('40301630', 'HEMOGRAMA COMPLETO', '12000.00', '10000.00', [('2000.00', '1801')])]}]},
        {'protocolo': 'P611', 'lote': 'L62', 'data': '2026-09-05', 'guias': [
            {'guia': 'B-3', 'itens': [('10101012', 'CONSULTA EM CONSULTORIO', '4800.00', '4800.00', [])]}]}])
    return [mensagem_analise(alfa, alfa2), mensagem_analise(beta)]
