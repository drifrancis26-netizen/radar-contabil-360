"""v3.0.189 (em construção): Saldovera Saúde › Convênios — função pura, sem rota e sem tela ainda.

O que faz
  ler_demonstrativo()   lê o Demonstrativo de Pagamento do Padrão TISS (ANS) em XML e só devolve o que fecha:
                        a soma dos protocolos tem de bater com os totais brutos e o valor final a receber tem de
                        bater com liberado − demais débitos + demais créditos. Se não fecha, recusa o arquivo.
  conferir()            procura no extrato do banco o crédito de cada demonstrativo (mesmo valor, data perto da data
                        de pagamento). Devolve pontos para revisão: recebido, mais de um candidato, crédito de valor
                        diferente (pagamento a menor ou a maior) ou não localizado.
  resumo()              apresentado, processado, liberado, glosado, a receber e recebido, por operadora.

O que NÃO faz
  Não lança, não baixa e não aprova nada. Não guarda nome de paciente: este demonstrativo vem por protocolo e lote.

Base do leiaute
  Estrutura conferida no esquema público tissGuiasV3_00_01.xsd / tissComplexTypesV3_00_01.xsd
  (ctm_demonstrativoPagamento, ct_pagamentoDados, ct_dadosResumoDemonstrativo, ct_descontos,
  ct_demonstrativoCabecalho). A versão vigente do componente de comunicação é a 04.03.00; o leitor procura os campos
  pelo nome, sem depender do espaço de nomes nem da profundidade, para tolerar o reagrupamento da versão 4.
  PENDENTE: validar com o XSD oficial 04.03.00 (zip da ANS) ou com um arquivo real de operadora.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

Z = Decimal('0')
CENT = Decimal('0.01')
MAX_BYTES = 20 * 1024 * 1024
DEBITO, CREDITO = '1', '2'          # tabela de domínio 37 do Padrão TISS (indicador de débito ou crédito)


class ArquivoRecusado(ValueError):
    """O arquivo não é um Demonstrativo de Pagamento TISS legível ou os valores não fecham."""


def _local(tag):
    return tag.rsplit('}', 1)[-1] if isinstance(tag, str) else ''


def _filhos(no, nome):
    return [f for f in list(no) if _local(f.tag) == nome]


def _todos(no, nome):
    return [f for f in no.iter() if _local(f.tag) == nome]


def _texto(no, nome, padrao=''):
    for f in no.iter():
        if _local(f.tag) == nome and f is not no:
            return (f.text or '').strip()
    return padrao


def _dec(s, campo, obrigatorio=True):
    s = (s or '').strip()
    if not s:
        if obrigatorio:
            raise ArquivoRecusado(f'Campo {campo} sem valor.')
        return None
    try:
        v = Decimal(s)
    except InvalidOperation:
        raise ArquivoRecusado(f'Campo {campo} com valor inválido: {s[:30]!r}.')
    if not v.is_finite():
        raise ArquivoRecusado(f'Campo {campo} com valor inválido: {s[:30]!r}.')
    return v.quantize(CENT)


def _data(s, campo):
    s = (s or '').strip()
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', s) or None
    if m:
        a, me, d = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', s)
        if not m:
            raise ArquivoRecusado(f'Campo {campo} com data inválida: {s[:20]!r}.')
        d, me, a = (int(x) for x in m.groups())
    try:
        return date(a, me, d)
    except ValueError:
        raise ArquivoRecusado(f'Campo {campo} com data inválida: {s[:20]!r}.')


def _raiz(conteudo):
    if not isinstance(conteudo, (bytes, bytearray)):
        raise ArquivoRecusado('Envie o arquivo XML do demonstrativo.')
    if len(conteudo) > MAX_BYTES:
        raise ArquivoRecusado('Arquivo grande demais para um demonstrativo de pagamento.')
    inicio = bytes(conteudo[:4096]).upper()
    if b'<!DOCTYPE' in inicio or b'<!ENTITY' in bytes(conteudo).upper():
        raise ArquivoRecusado('XML com DOCTYPE ou ENTITY não é aceito.')
    try:
        return ET.fromstring(bytes(conteudo))
    except ET.ParseError as e:
        raise ArquivoRecusado(f'O arquivo não é um XML válido ({e}).')


def _um_demonstrativo(no):
    cab = _todos(no, 'cabecalhoDemonstrativo')
    if not cab:
        raise ArquivoRecusado('Demonstrativo sem cabeçalho (cabecalhoDemonstrativo).')
    cab = cab[0]
    operadora = {'registro_ans': _texto(cab, 'registroANS'), 'nome': _texto(cab, 'nomeOperadora'),
                 'cnpj': re.sub(r'\D', '', _texto(cab, 'numeroCNPJ'))}
    numero = _texto(cab, 'numeroDemonstrativo')
    if not operadora['registro_ans'] or not numero:
        raise ArquivoRecusado('Demonstrativo sem registro ANS da operadora ou sem número.')
    emissao = _texto(cab, 'dataEmissao')

    pag = _todos(no, 'dadosPagamento')
    if not pag:
        raise ArquivoRecusado('Demonstrativo sem dados do pagamento (dadosPagamento).')
    data_pag = _data(_texto(pag[0], 'dataPagamento'), 'dataPagamento')

    protocolos = []
    for r in _todos(no, 'relacaoProtocolos'):
        prot = _texto(r, 'numeroProtocolo')
        if not prot:
            raise ArquivoRecusado('Linha de protocolo sem número (numeroProtocolo).')
        informado = _dec(_texto(r, 'valorInformado'), 'valorInformado')
        processado = _dec(_texto(r, 'valorProcessado'), 'valorProcessado')
        liberado = _dec(_texto(r, 'valorLiberado'), 'valorLiberado')
        glosa = _dec(_texto(r, 'valorGlosa'), 'valorGlosa', obrigatorio=False)
        dp = _texto(r, 'dataProtocolo')
        protocolos.append({'protocolo': prot, 'lote': _texto(r, 'numeroLote'),
                           'data_protocolo': _data(dp, 'dataProtocolo').isoformat() if dp else '',
                           'informado': informado, 'processado': processado, 'liberado': liberado,
                           'glosa': glosa if glosa is not None else (informado - liberado)})
    if not protocolos:
        raise ArquivoRecusado('Demonstrativo sem nenhum protocolo (relacaoProtocolos).')

    bruto_inf = _dec(_texto(no, 'valorInformadoBruto'), 'valorInformadoBruto')
    bruto_proc = _dec(_texto(no, 'valorProcessadoBruto'), 'valorProcessadoBruto')
    bruto_lib = _dec(_texto(no, 'valorLiberadoBruto'), 'valorLiberadoBruto')
    bruto_glosa = _dec(_texto(no, 'valorGlosaBruto'), 'valorGlosaBruto', obrigatorio=False)
    final = _dec(_texto(no, 'valorFinalReceber'), 'valorFinalReceber')

    ajustes = []
    for d in _todos(no, 'descontos'):
        ind = _texto(d, 'indicador')
        if ind not in (DEBITO, CREDITO):
            raise ArquivoRecusado(f'Débito/crédito com indicador desconhecido: {ind[:10]!r}.')
        ajustes.append({'lado': 'debito' if ind == DEBITO else 'credito', 'tipo': _texto(d, 'tipoDebitoCredito'),
                        'descricao': _texto(d, 'descricaoDbCr'), 'valor': _dec(_texto(d, 'valorDbCr'), 'valorDbCr')})
    soma_deb = sum((a['valor'] for a in ajustes if a['lado'] == 'debito'), Z)
    soma_cred = sum((a['valor'] for a in ajustes if a['lado'] == 'credito'), Z)
    tot_deb = _dec(_texto(no, 'totalDemaisDebitos'), 'totalDemaisDebitos', obrigatorio=False)
    tot_cred = _dec(_texto(no, 'totalDemaisCreditos'), 'totalDemaisCreditos', obrigatorio=False)

    # ---- prova de fechamento: nada é aceito se não bater ao centavo ----
    def _exige(nome, soma, total):
        if soma != total:
            raise ArquivoRecusado(f'O demonstrativo {numero} não fecha: {nome} somado dá {soma} e o total informado é '
                                  f'{total} (diferença {soma - total}). Nada foi lido.')
    _exige('valor informado dos protocolos', sum((p['informado'] for p in protocolos), Z), bruto_inf)
    _exige('valor processado dos protocolos', sum((p['processado'] for p in protocolos), Z), bruto_proc)
    _exige('valor liberado dos protocolos', sum((p['liberado'] for p in protocolos), Z), bruto_lib)
    if bruto_glosa is not None:
        _exige('valor glosado dos protocolos', sum((p['glosa'] for p in protocolos), Z), bruto_glosa)
    if tot_deb is not None:
        _exige('demais débitos', soma_deb, tot_deb)
    if tot_cred is not None:
        _exige('demais créditos', soma_cred, tot_cred)
    deb = tot_deb if tot_deb is not None else soma_deb
    cred = tot_cred if tot_cred is not None else soma_cred
    _exige('liberado − débitos + créditos', bruto_lib - deb + cred, final)

    return {'operadora': operadora, 'numero': numero, 'data_emissao': _data(emissao, 'dataEmissao').isoformat() if emissao else '',
            'data_pagamento': data_pag.isoformat(), 'forma_pagamento': _texto(pag[0], 'formaPagamento'),
            'banco': _texto(pag[0], 'banco'), 'agencia': _texto(pag[0], 'agencia'), 'conta': _texto(pag[0], 'nrContaCheque'),
            'protocolos': protocolos, 'ajustes': ajustes,
            'informado': bruto_inf, 'processado': bruto_proc, 'liberado': bruto_lib,
            'glosa': bruto_glosa if bruto_glosa is not None else sum((p['glosa'] for p in protocolos), Z),
            'debitos': deb, 'creditos': cred, 'a_receber': final}


def ler_demonstrativo(conteudo):
    """XML (bytes) → lista de demonstrativos de pagamento do arquivo. Levanta ArquivoRecusado se algo não fecha."""
    raiz = _raiz(conteudo)
    nos = [n for n in raiz.iter() if _local(n.tag) == 'demonstrativoPagamento']
    if not nos and _todos(raiz, 'cabecalhoDemonstrativo') and _todos(raiz, 'dadosPagamento'):
        nos = [raiz]
    if not nos:
        if any(_local(n.tag) == 'demonstrativoAnaliseConta' for n in raiz.iter()):
            raise ArquivoRecusado('Este arquivo é um Demonstrativo de Análise de Conta, ainda não lido. '
                                  'Envie o Demonstrativo de Pagamento.')
        raise ArquivoRecusado('Não é um Demonstrativo de Pagamento do Padrão TISS.')
    lidos = [_um_demonstrativo(n) for n in nos]
    vistos = set()
    for d in lidos:
        chave = (d['operadora']['registro_ans'], d['numero'])
        if chave in vistos:
            raise ArquivoRecusado(f'O demonstrativo {d["numero"]} aparece duas vezes no mesmo arquivo.')
        vistos.add(chave)
    return lidos


def _creditos(extrato):
    out = []
    for i, l in enumerate(extrato or []):
        v = l.get('valor')
        v = v if isinstance(v, Decimal) else Decimal(str(v))
        if v <= 0:
            continue
        d = l.get('data')
        d = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
        out.append({'id': l.get('id', i), 'data': d, 'valor': v.quantize(CENT), 'historico': str(l.get('historico') or '')})
    return out


def conferir(demonstrativos, extrato, dias_antes=1, dias_depois=5, tolerancia_pct=Decimal('10')):
    """Cada demonstrativo × créditos do extrato. Só aponta; quem confirma é a pessoa.

    extrato: lista de {'id', 'data' (date ou 'aaaa-mm-dd'), 'valor' (Decimal; crédito > 0), 'historico'}.
    Situações:
      'recebido'         um único crédito de mesmo valor na janela; ou um único crédito igual à soma de todos os
                         demonstrativos da mesma operadora com a mesma data de pagamento ('agrupado': True, 'grupo': os outros);
      'conferir'         mais de um crédito de mesmo valor na janela;
      'valor_diferente'  nenhum crédito igual, mas há um crédito livre na janela com valor até tolerancia_pct % distante
                         (pagamento a menor ou a maior); 'diferenca' = crédito − a receber;
      'nao_localizado'   nada disso;
      'sem_valor'        a receber zero ou negativo.
    Um crédito do banco nunca é usado por dois demonstrativos, salvo no pagamento agrupado acima.
    """
    creditos = _creditos(extrato)
    usados = set()
    linhas = []
    ordem = sorted(demonstrativos, key=lambda d: (d['data_pagamento'], d['operadora']['registro_ans'], d['numero']))
    pendentes = []
    for d in ordem:
        base = {'operadora': d['operadora']['nome'] or d['operadora']['registro_ans'], 'registro_ans': d['operadora']['registro_ans'],
                'numero': d['numero'], 'data_pagamento': d['data_pagamento'], 'a_receber': d['a_receber'],
                'liberado': d['liberado'], 'glosa': d['glosa']}
        if d['a_receber'] <= 0:
            linhas.append({**base, 'situacao': 'sem_valor', 'credito': None, 'candidatos': []})
            continue
        dp = date.fromisoformat(d['data_pagamento'])
        ini, fim = dp - timedelta(days=dias_antes), dp + timedelta(days=dias_depois)
        janela = [c for c in creditos if ini <= c['data'] <= fim]
        pendentes.append((base, dp, [c for c in janela if c['valor'] == d['a_receber']], janela))

    def _cred(c):
        return {'id': c['id'], 'data': c['data'].isoformat(), 'historico': c['historico'], 'valor': c['valor']}
    # 1) valor igual: primeiro quem tem um único candidato; depois o resto, sem reutilizar crédito
    sem_igual, reservados = [], set()
    for base, dp, cands, janela in sorted(pendentes, key=lambda x: len(x[2])):
        livres = [c for c in cands if c['id'] not in usados]
        if len(livres) == 1:
            c = livres[0]
            usados.add(c['id'])
            linhas.append({**base, 'situacao': 'recebido', 'dias': (c['data'] - dp).days, 'credito': _cred(c), 'candidatos': []})
        elif not livres:
            sem_igual.append((base, dp, janela))
        else:
            reservados.update(c['id'] for c in livres)   # ficam para a escolha da pessoa; não viram "valor diferente" de outro
            linhas.append({**base, 'situacao': 'conferir', 'credito': None, 'candidatos': [_cred(c) for c in livres]})
    # 2) um crédito só para vários demonstrativos: a operadora paga, de uma vez, todos os demonstrativos da mesma data
    grupos = defaultdict(list)
    for item in sem_igual:
        grupos[(item[0]['registro_ans'], item[0]['data_pagamento'])].append(item)
    resto = []
    for (_, _), itens in sorted(grupos.items()):
        if len(itens) < 2:
            resto += itens
            continue
        soma = sum((b['a_receber'] for b, _, _ in itens), Z)
        dp, janela = itens[0][1], itens[0][2]
        livres = [c for c in janela if c['valor'] == soma and c['id'] not in usados and c['id'] not in reservados]
        if len(livres) != 1:
            resto += itens
            continue
        c = livres[0]
        usados.add(c['id'])
        numeros = [b['numero'] for b, _, _ in itens]
        for b, _, _ in itens:
            linhas.append({**b, 'situacao': 'recebido', 'dias': (c['data'] - dp).days, 'credito': _cred(c), 'candidatos': [],
                           'agrupado': True, 'grupo': [n for n in numeros if n != b['numero']]})
    sem_igual = resto
    # 3) valor diferente: o crédito livre mais próximo dentro da tolerância, do par mais próximo para o mais distante
    pares = []
    for i, (base, dp, janela) in enumerate(sem_igual):
        limite = (base['a_receber'] * tolerancia_pct / 100).quantize(CENT)
        for c in janela:
            dif = c['valor'] - base['a_receber']
            if dif != 0 and abs(dif) <= limite:
                pares.append((abs(dif), abs((c['data'] - dp).days), i, c))
    resolvidos = {}
    for _, _, i, c in sorted(pares, key=lambda x: (x[0], x[1], x[2], str(x[3]['id']))):
        if i in resolvidos or c['id'] in usados or c['id'] in reservados:
            continue
        usados.add(c['id'])
        resolvidos[i] = c
    for i, (base, dp, janela) in enumerate(sem_igual):
        c = resolvidos.get(i)
        if c:
            linhas.append({**base, 'situacao': 'valor_diferente', 'dias': (c['data'] - dp).days, 'credito': _cred(c),
                           'diferenca': c['valor'] - base['a_receber'], 'candidatos': []})
        else:
            linhas.append({**base, 'situacao': 'nao_localizado', 'credito': None, 'candidatos': []})
    linhas.sort(key=lambda l: (l['data_pagamento'], l['registro_ans'], l['numero']))
    return linhas


def resumo(demonstrativos, conferencia=None):
    """Totais por operadora. Com a conferência, separa o que já caiu no banco do que não foi localizado."""
    por = defaultdict(lambda: {'operadora': '', 'registro_ans': '', 'demonstrativos': 0, 'protocolos': 0,
                               'informado': Z, 'processado': Z, 'liberado': Z, 'glosa': Z, 'debitos': Z, 'creditos': Z,
                               'a_receber': Z, 'recebido': Z, 'nao_localizado': Z, 'conferir': Z, 'valor_diferente': Z})
    for d in demonstrativos:
        r = por[d['operadora']['registro_ans']]
        r['operadora'] = d['operadora']['nome'] or r['operadora']
        r['registro_ans'] = d['operadora']['registro_ans']
        r['demonstrativos'] += 1
        r['protocolos'] += len(d['protocolos'])
        for k in ('informado', 'processado', 'liberado', 'glosa', 'debitos', 'creditos', 'a_receber'):
            r[k] += d[k]
    for l in conferencia or []:
        if l['situacao'] in ('recebido', 'nao_localizado', 'conferir', 'valor_diferente'):
            por[l['registro_ans']][l['situacao']] += l['a_receber']
    out = []
    for r in sorted(por.values(), key=lambda x: (-x['informado'], x['registro_ans'])):
        r['glosa_pct'] = (r['glosa'] * 100 / r['informado']).quantize(CENT) if r['informado'] else Z
        out.append(r)
    return out
