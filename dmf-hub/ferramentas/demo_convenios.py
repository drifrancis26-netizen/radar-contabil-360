"""Demonstração do módulo Convênios com um mês inventado (nenhum dado de cliente).

Uso, a partir de dmf-hub/:  python ferramentas/demo_convenios.py
Mostra o que o módulo entrega hoje: leitura com prova de fechamento, resumo por operadora e conferência com o banco.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), 'integrated_tests'))

import convenios_v3189 as C      # noqa: E402
import tiss_sintetico as T       # noqa: E402

ROTULO = {'recebido': 'RECEBIDO', 'valor_diferente': 'VALOR DIFERENTE', 'nao_localizado': 'NÃO LOCALIZADO NO BANCO', 'conferir': 'CONFERIR (mais de um crédito igual)',
          'sem_valor': 'SEM VALOR A RECEBER'}


def br(v):
    s = f'{v:,.2f}'
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')


def main():
    arquivos, extrato = T.mes_ficticio()
    dem = []
    for a in arquivos:
        dem += C.ler_demonstrativo(a)
    conf = C.conferir(dem, extrato)
    print(f'DADOS FICTÍCIOS · {len(arquivos)} arquivos XML lidos · {len(dem)} demonstrativos · todos fecharam ao centavo\n')
    print('POR OPERADORA')
    for r in C.resumo(dem, conf):
        print(f"  {r['operadora']}")
        print(f"    apresentado {br(r['informado']):>12}   liberado {br(r['liberado']):>12}   glosado {br(r['glosa']):>10} ({br(r['glosa_pct'])}%)")
        print(f"    a receber   {br(r['a_receber']):>12}   no banco {br(r['recebido']):>12}   não localizado {br(r['nao_localizado']):>10}   a conferir {br(r['conferir']):>10}")
    print('\nPONTOS PARA REVISÃO (nada é baixado nem lançado)')
    for l in conf:
        extra = ''
        if l['situacao'] == 'recebido':
            extra = f" · crédito de {l['credito']['data']} ({l['dias']} dia(s) depois) · {l['credito']['historico']}"
        elif l['situacao'] == 'valor_diferente':
            extra = f" · entrou {br(l['credito']['valor'])} em {l['credito']['data']} (diferença {br(l['diferenca'])}) · {l['credito']['historico']}"
        elif l['situacao'] == 'conferir':
            extra = ' · candidatos: ' + '; '.join(f"{c['data']} {c['historico']}" for c in l['candidatos'])
        print(f"  {l['data_pagamento']}  {l['operadora'][:26]:<26} {l['numero']:<6} {br(l['a_receber']):>12}  {ROTULO[l['situacao']]}{extra}")
    try:
        C.ler_demonstrativo(T.mensagem(T.demonstrativo('D9999', total_liberado='1380.01')))
    except C.ArquivoRecusado as e:
        print(f'\nARQUIVO QUE NÃO FECHA É RECUSADO\n  {e}')


if __name__ == '__main__':
    main()
