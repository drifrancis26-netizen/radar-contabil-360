"""Diagnóstico de leitura bancária sem cadastro, sem banco de dados e sem exportar transações."""
from pathlib import Path
from sys import argv
from decimal import Decimal
from hub_imports import process, dec


def main():
    if len(argv)!=2:
        print('Uso: python testar_extrato_local.py "C:\\Extratos\\seu_extrato.pdf"')
        return 2
    path=Path(argv[1].strip().strip('"'))
    if not path.is_file():
        print('[ERRO] Arquivo não encontrado.');return 2
    try:
        data=process(path.read_bytes(),path.name,'bank')
    except (ValueError,OSError) as exc:
        print('[BLOQUEADO] O arquivo não pode ser interpretado com segurança:',str(exc))
        return 1
    m=data['metadata'];rows=data['rows']
    credits=sum((dec(x['valor']) for x in rows if dec(x['valor'])>0),Decimal(0))
    debits=sum((dec(x['valor']) for x in rows if dec(x['valor'])<0),Decimal(0))
    print('[OK] Extrato reconhecido SEM cadastrar ou alterar dados')
    for label,value in [('Banco',m.get('bank')),('Titular',m.get('company_detected')),
        ('Agência',m.get('branch')),('Conta',m.get('account')),('Início',m.get('start')),
        ('Fim',m.get('end')),('Movimentos',len(rows)),('Saldos diários (não são movimentos)',len(m.get('daily_balances',[]))),
        ('Estornos identificados',m.get('reversals','-')),
        ('Entradas',f'R$ {credits:.2f}'),('Saídas',f'R$ {debits:.2f}'),('Movimento líquido',f'R$ {credits+debits:.2f}')]:
        print(f'{label:37s}: {value}')
    print('Atenção: leitura não constitui conciliação nem comprova todas as operações bancárias.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
