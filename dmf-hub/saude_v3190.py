"""v3.0.190: Saldovera Saúde — regras puras dos módulos (sem FastAPI, sem banco).

ler_analise()       Demonstrativo de Análise de Conta do Padrão TISS (XML). Só aceita o que fecha: guias somam o protocolo,
                    protocolos somam o geral. Distribui a glosa por motivo até fechar com a glosa geral.
                    NÃO guarda nome do beneficiário, carteirinha nem senha: só número da guia, procedimento e valores.
envelhecer()        o que foi enviado à operadora e não teve retorno, por faixa de dias (até 30, 31–60, 61–90, mais de 90).
projetar_caixa()    saldo do banco + entradas previstas − saídas estimadas, semana a semana. É estimativa; as premissas vão
                    na resposta.

Estrutura conferida no esquema público 3.00.01 (ctm_demonstrativoAnaliseConta, ct_contaMedicaResumo, ct_motivoGlosa).
PENDENTE: validar com o XSD oficial 04.03.00 ou com um arquivo real de operadora.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import convenios_v3189 as C

Z = Decimal('0')
CENT = Decimal('0.01')
SEM_MOTIVO = 'sem_motivo'
_local, _filhos, _todos, _dec, _data = C._local, C._filhos, C._todos, C._dec, C._data


def _filho(no, nome):
    f = _filhos(no, nome)
    return f[0] if f else None


def _txt(no, nome):
    f = _filho(no, nome)
    return (f.text or '').strip() if f is not None else ''


def _txt_ultimo(no, nome):
    """O esquema 3.00.01 repete valorGlosaProtocolo; vale o último (o total do protocolo)."""
    fs = _filhos(no, nome)
    return (fs[-1].text or '').strip() if fs else ''


def _motivos(no, nome):
    out = []
    for m in _filhos(no, nome):
        cod = _txt(m, 'codigoGlosa')
        if cod:
            out.append((cod, _txt(m, 'descricaoGlosa')))
    return out


def _um(no):
    cab = _todos(no, 'cabecalhoDemonstrativo')
    if not cab:
        raise C.ArquivoRecusado('Demonstrativo sem cabeçalho (cabecalhoDemonstrativo).')
    cab = cab[0]
    op = {'registro_ans': C._texto(cab, 'registroANS'), 'nome': C._texto(cab, 'nomeOperadora'),
          'cnpj': ''.join(ch for ch in C._texto(cab, 'numeroCNPJ') if ch.isdigit())}
    numero = C._texto(cab, 'numeroDemonstrativo')
    if not op['registro_ans'] or not numero:
        raise C.ArquivoRecusado('Demonstrativo sem registro ANS da operadora ou sem número.')
    emissao = C._texto(cab, 'dataEmissao')
    conta = _todos(no, 'dadosConta')
    protos = _filhos(conta[0], 'dadosProtocolo') if conta else []
    if not protos:
        raise C.ArquivoRecusado('Demonstrativo de análise sem protocolo (dadosProtocolo).')

    def exige(rotulo, soma, total):
        if soma != total:
            raise C.ArquivoRecusado(f'O demonstrativo {numero} não fecha: {rotulo} somado dá {soma} e o total informado é {total} '
                                    f'(diferença {soma - total}). Nada foi lido.')

    motivos = defaultdict(lambda: {'valor': Z, 'descricao': '', 'guias': set(), 'itens': 0})
    procedimentos = defaultdict(lambda: {'descricao': '', 'valor': Z, 'itens': 0})
    protocolos, guias_glosadas = [], []

    def soma_motivo(cod, desc, valor, guia=None, item=False):
        m = motivos[cod]
        m['valor'] += valor
        if desc and not m['descricao']:
            m['descricao'] = desc[:200]
        if guia:
            m['guias'].add(guia)
        if item:
            m['itens'] += 1

    for p in protos:
        prot = _txt(p, 'numeroProtocolo')
        if not prot:
            raise C.ArquivoRecusado('Protocolo sem número (numeroProtocolo).')
        dp = _txt(p, 'dataProtocolo')
        p_inf = _dec(_txt(p, 'valorInformadoProtocolo'), 'valorInformadoProtocolo')
        p_proc = _dec(_txt(p, 'valorProcessadoProtocolo'), 'valorProcessadoProtocolo')
        p_lib = _dec(_txt(p, 'valorLiberadoProtocolo'), 'valorLiberadoProtocolo')
        p_glo = _dec(_txt_ultimo(p, 'valorGlosaProtocolo'), 'valorGlosaProtocolo', obrigatorio=False)
        p_glo = p_glo if p_glo is not None else p_inf - p_lib
        guias = _filhos(p, 'relacaoGuias')
        g_inf = g_proc = g_lib = g_glo = Z
        for g in guias:
            num = _txt(g, 'numeroGuiaPrestador') or _txt(g, 'numeroGuiaOperadora')
            if not num:
                raise C.ArquivoRecusado(f'Guia sem número no protocolo {prot}.')
            inf = _dec(_txt(g, 'valorInformadoGuia'), 'valorInformadoGuia')
            proc = _dec(_txt(g, 'valorProcessadoGuia'), 'valorProcessadoGuia')
            lib = _dec(_txt(g, 'valorLiberadoGuia'), 'valorLiberadoGuia')
            glo = _dec(_txt(g, 'valorGlosaGuia'), 'valorGlosaGuia', obrigatorio=False)
            glo = glo if glo is not None else inf - lib
            g_inf, g_proc, g_lib, g_glo = g_inf + inf, g_proc + proc, g_lib + lib, g_glo + glo
            nos_itens = Z
            cods_guia = []
            for it in _filhos(g, 'detalhesGuia'):
                pr = _filho(it, 'procedimento')
                cod_pr = _txt(pr, 'codigoProcedimento') if pr is not None else ''
                desc_pr = _txt(pr, 'descricaoProcedimento') if pr is not None else ''
                for rg in _filhos(it, 'relacaoGlosa'):
                    v = _dec(_txt(rg, 'valorGlosa'), 'valorGlosa')
                    tipo = _txt(rg, 'tipoGlosa') or SEM_MOTIVO
                    soma_motivo(tipo, '', v, num, True)
                    nos_itens += v
                    cods_guia.append(tipo)
                    if cod_pr:
                        pp = procedimentos[cod_pr]
                        pp['valor'] += v
                        pp['itens'] += 1
                        pp['descricao'] = pp['descricao'] or desc_pr[:150]
            resto = glo - nos_itens
            mg = _motivos(g, 'motivoGlosaGuia')
            if resto:
                if len(mg) == 1:
                    soma_motivo(mg[0][0], mg[0][1], resto, num)
                    cods_guia.append(mg[0][0])
                elif mg:
                    chave = '+'.join(sorted({c for c, _ in mg}))
                    soma_motivo(chave, 'Vários motivos na guia: ' + ', '.join(sorted({c for c, _ in mg})), resto, num)
                    cods_guia.append(chave)
                else:
                    soma_motivo(SEM_MOTIVO, '', resto, num)
                    cods_guia.append(SEM_MOTIVO)
            for c, d in mg:
                if d and c in motivos and not motivos[c]['descricao']:
                    motivos[c]['descricao'] = d[:200]
            if glo:
                guias_glosadas.append({'guia': num, 'protocolo': prot, 'informado': inf, 'liberado': lib, 'glosa': glo,
                                       'motivos': sorted(set(cods_guia))})
        if guias:
            exige(f'valor informado das guias do protocolo {prot}', g_inf, p_inf)
            exige(f'valor processado das guias do protocolo {prot}', g_proc, p_proc)
        resto_p = p_glo - (g_glo if guias else Z)       # glosa aplicada no protocolo inteiro, além da das guias
        if guias:
            exige(f'valor liberado das guias do protocolo {prot} (menos a glosa do protocolo)', g_lib - resto_p, p_lib)
        if resto_p:
            mp = _motivos(p, 'GlosaProtocolo') or _motivos(p, 'glosaProtocolo')
            soma_motivo(mp[0][0] if mp else SEM_MOTIVO, mp[0][1] if mp else '', resto_p)
        protocolos.append({'protocolo': prot, 'lote': _txt(p, 'numeroLotePrestador'), 'data_protocolo': _data(dp, 'dataProtocolo').isoformat() if dp else '',
                           'situacao': _txt(p, 'situacaoProtocolo'), 'guias': len(guias),
                           'informado': p_inf, 'processado': p_proc, 'liberado': p_lib, 'glosa': p_glo})

    inf = _dec(C._texto(no, 'valorInformadoGeral'), 'valorInformadoGeral')
    proc = _dec(C._texto(no, 'valorProcessadoGeral'), 'valorProcessadoGeral')
    lib = _dec(C._texto(no, 'valorLiberadoGeral'), 'valorLiberadoGeral')
    glo = _dec(C._texto(no, 'valorGlosaGeral'), 'valorGlosaGeral', obrigatorio=False)
    exige('valor informado dos protocolos', sum((p['informado'] for p in protocolos), Z), inf)
    exige('valor processado dos protocolos', sum((p['processado'] for p in protocolos), Z), proc)
    exige('valor liberado dos protocolos', sum((p['liberado'] for p in protocolos), Z), lib)
    soma_glo = sum((p['glosa'] for p in protocolos), Z)
    if glo is not None:
        exige('valor glosado dos protocolos', soma_glo, glo)
    glo = soma_glo
    exige('glosa distribuída por motivo', sum((m['valor'] for m in motivos.values()), Z), glo)
    lista = [{'codigo': k, 'descricao': v['descricao'], 'valor': v['valor'], 'guias': len(v['guias']), 'itens': v['itens']}
             for k, v in motivos.items() if v['valor']]
    lista.sort(key=lambda x: (-x['valor'], x['codigo']))
    procs = [{'codigo': k, **v} for k, v in procedimentos.items() if v['valor']]
    procs.sort(key=lambda x: (-x['valor'], x['codigo']))
    return {'operadora': op, 'numero': numero, 'data_emissao': _data(emissao, 'dataEmissao').isoformat() if emissao else '',
            'protocolos': protocolos, 'motivos': lista, 'procedimentos': procs[:50],
            'guias_glosadas': sorted(guias_glosadas, key=lambda g: -g['glosa'])[:500],
            'informado': inf, 'processado': proc, 'liberado': lib, 'glosa': glo}


def ler_analise(conteudo):
    """XML (bytes) → lista de Demonstrativos de Análise de Conta. Levanta ArquivoRecusado se algo não fecha."""
    raiz = C._raiz(conteudo)
    nos = [n for n in raiz.iter() if _local(n.tag) == 'demonstrativoAnaliseConta']
    if not nos and _todos(raiz, 'cabecalhoDemonstrativo') and _todos(raiz, 'dadosConta'):
        nos = [raiz]
    if not nos:
        if any(_local(n.tag) == 'demonstrativoPagamento' for n in raiz.iter()):
            raise C.ArquivoRecusado('Este arquivo é um Demonstrativo de Pagamento: importe em Convênios.')
        raise C.ArquivoRecusado('Não é um Demonstrativo de Análise de Conta do Padrão TISS.')
    lidos = [_um(n) for n in nos]
    vistos = set()
    for d in lidos:
        k = (d['operadora']['registro_ans'], d['numero'])
        if k in vistos:
            raise C.ArquivoRecusado(f'O demonstrativo {d["numero"]} aparece duas vezes no mesmo arquivo.')
        vistos.add(k)
    return lidos


FAIXAS = (('ate_30', 0, 30), ('31_60', 31, 60), ('61_90', 61, 90), ('mais_90', 91, 10 ** 6))


def faixa(dias):
    for nome, a, b in FAIXAS:
        if a <= dias <= b:
            return nome
    return 'ate_30'


def envelhecer(enviados, retornos, hoje):
    """enviados: [{'id','registro_ans','operadora','lote','protocolo','data_envio','valor'}]
    retornos: {(registro_ans, 'L:'+lote | 'P:'+protocolo): {'liberado','glosa','fonte','data'}} — o que a operadora já respondeu.
    Devolve cada envio com 'situacao' ('respondido' ou 'sem_retorno'), 'dias' e 'faixa'; e os totais por faixa."""
    out, tot = [], {n: Z for n, _, _ in FAIXAS}
    for e in enviados:
        ans = e['registro_ans']
        r = None
        if e.get('protocolo'):
            r = retornos.get((ans, 'P:' + e['protocolo']))
        if r is None and e.get('lote'):
            r = retornos.get((ans, 'L:' + e['lote']))
        dias = (hoje - date.fromisoformat(e['data_envio'])).days
        linha = dict(e, dias=dias, faixa=faixa(max(dias, 0)))
        if r:
            linha.update(situacao='respondido', retorno=r)
        else:
            linha.update(situacao='sem_retorno', retorno=None)
            tot[linha['faixa']] += e['valor']
        out.append(linha)
    out.sort(key=lambda x: (x['situacao'] != 'sem_retorno', -x['dias'], x['operadora']))
    return out, tot


def prazo_mediano(pares):
    """pares: [(data_protocolo, data_pagamento)] → mediana de dias (inteiro) ou None com menos de 3 pares."""
    d = sorted((date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in pares if a and b)
    d = [x for x in d if 0 <= x <= 365]
    if len(d) < 3:
        return None
    m = len(d) // 2
    return d[m] if len(d) % 2 else (d[m - 1] + d[m]) // 2


def projetar_caixa(saldo_inicial, data_base, entradas, saida_semanal, outras_entradas_semanal, semanas=12):
    """Semana a semana, a partir de data_base (inclusive). entradas: [{'data','valor','origem'}] previstas.
    saldo_inicial pode ser None (sem extrato): a projeção mostra só o movimento, sem saldo.
    Entrada prevista com data já passada (atrasada) NÃO entra na projeção: pode não vir. Fica em 'atrasado', à parte.
    Devolve {'semanas': [...], 'menor': {...} | None, 'negativas': n, 'atrasado': valor}."""
    base = date.fromisoformat(data_base)
    linhas, saldo = [], saldo_inicial
    menor = None
    for i in range(semanas):
        ini, fim = base + timedelta(days=7 * i), base + timedelta(days=7 * i + 6)
        conv = sum((e['valor'] for e in entradas if ini.isoformat() <= e['data'] <= fim.isoformat()), Z)
        mov = conv + outras_entradas_semanal - saida_semanal
        saldo = (saldo + mov) if saldo is not None else None
        l = {'semana': i + 1, 'inicio': ini.isoformat(), 'fim': fim.isoformat(), 'convenios': conv,
             'outras_entradas': outras_entradas_semanal, 'saidas': saida_semanal, 'movimento': mov, 'saldo': saldo}
        linhas.append(l)
        if saldo is not None and (menor is None or saldo < menor['saldo']):
            menor = {'semana': l['semana'], 'inicio': l['inicio'], 'saldo': saldo}
    neg = sum(1 for l in linhas if l['saldo'] is not None and l['saldo'] < 0)
    atrasado = sum((e['valor'] for e in entradas if e['data'] < base.isoformat()), Z)
    return {'semanas': linhas, 'menor': menor, 'negativas': neg, 'atrasado': atrasado}
