"""v3.0.180 — Importações recusadas: resumo do registro do diagnóstico para o administrador.

Lê `diagnostico/erros_importacao.jsonl` (só neste computador) e agrupa as recusas por causa, por empresa e por pessoa,
para mostrar onde a equipe trava. Não mostra o conteúdo dos arquivos.
"""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Request

router = APIRouter(prefix='/api/v3180/recusas', tags=['diagnóstico'])

# (causa, o que fazer) — a primeira regra que casar vale
CAUSAS = [
    (r'n[aã]o teve movimenta|traz \d+ contas com movimento|^CONFIRMAR', 'Orientação ao usuário (não é erro)',
     'A própria mensagem diz o que fazer; nada a corrigir no arquivo.'),
    (r'relat[oó]rio fiscal', 'Relatório de notas do sistema contábil não fecha com o total impresso',
     'Confira se o relatório saiu completo; se o total for de milhão, mande ao suporte.'),
    (r'centros? do raz[aã]o sem c[oó]digo', 'Centro de custo do Razão sem código no cadastro',
     'Importe o relatório de Centros de Custo do sistema contábil antes do Razão.'),
    (r'codec can.t decode|charmap', 'Arquivo com acentuação não reconhecida', 'Exporte o arquivo de novo em texto padrão do Windows.'),
    (r'saldo (di[aá]rio )?n[aã]o fecha|total impresso', 'O saldo do extrato não fecha',
     'Confira se o PDF está completo (todas as páginas) e se é o extrato original do banco.'),
    (r'conta diferente|ag[eê]ncia|d[ií]gito verificador|titular|cadastro banc[aá]rio|n[uú]mero do extrato|conta banc[aá]ria n[aã]o identificada|cadastre o n[uú]mero',
     'Conta do extrato diferente do cadastro', 'Confira o número da conta e a agência cadastrados na empresa.'),
    (r'comparativo', 'Comparativo de Movimento não lido', 'Emita o Comparativo do sistema contábil com código e classificação das contas.'),
    (r'\bsped\b', 'SPED não conferiu ou é de outra empresa', 'Confira se o SPED é da empresa aberta e do período certo.'),
    (r'outro relat|n[aã]o reconhecido como|n[aã]o [eé] extrato|documento n[aã]o reconhecido|outro cnpj|cnpj do arquivo|[eé] do cnpj',
     'Arquivo de outro tipo ou de outra empresa', 'Use o arquivo pedido na tela, da empresa aberta.'),
    (r'amb[ií]gu|n[aã]o reconhecid|leitura bloqueada|layout|n[aã]o consegui ler', 'Leitor não entendeu o arquivo',
     'Mande o arquivo para o suporte do Saldovera (o pedido de leitura fica na fila).'),
    (r'plano de contas|classifica[cç][aã]o .*repetida', 'Plano de contas com problema', 'Corrija o plano no sistema contábil e exporte de novo.'),
    (r'corrompid|protegido por senha|digitalizado', 'PDF corrompido, protegido ou digitalizado', 'Exporte o PDF de novo pelo sistema de origem.'),
]


def causa(msg):
    m = str(msg or '')
    try:
        o = json.loads(m)
        m = o.get('mensagem') or m if isinstance(o, dict) else m
    except ValueError:
        pass
    for rx, nome, dica in CAUSAS:
        if re.search(rx, m, re.I):
            return nome, dica, m
    return 'Outros', 'Veja a mensagem completa.', m


def resumo(dias=30, agora=None):
    import diagnostico_v3073 as DG
    agora = agora or datetime.now()
    corte = (agora - timedelta(days=dias)).isoformat(timespec='seconds')
    arq = DG.pasta() / 'erros_importacao.jsonl'
    linhas = []
    try:
        for t in arq.read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                r = json.loads(t)
            except ValueError:
                continue
            if str(r.get('quando') or '') >= corte:
                linhas.append(r)
    except FileNotFoundError:
        pass
    nomes = {}
    try:
        import hub_api
        with hub_api._db() as db:
            nomes = dict(db.execute('SELECT company_id, name FROM companies').fetchall())
    except Exception:
        pass
    por_causa, exemplos, dicas = Counter(), {}, {}
    por_emp, por_usu = Counter(), Counter()
    emp_causa = defaultdict(Counter)
    ultimas = []
    for r in linhas:
        nome, dica, msg = causa(r.get('mensagem'))
        por_causa[nome] += 1
        dicas[nome] = dica
        exemplos.setdefault(nome, msg[:220])
        cid = str(r.get('empresa') or '') or (re.search(r'company_\d+', str(r.get('rota') or '')) or [''])[0]
        emp = nomes.get(cid) or cid or '—'
        por_emp[emp] += 1
        emp_causa[emp][nome] += 1
        por_usu[str(r.get('usuario') or 'sem login')] += 1
        ultimas.append({'quando': r.get('quando'), 'empresa': emp, 'usuario': r.get('usuario') or '', 'arquivo': r.get('arquivo') or '',
                        'causa': nome, 'mensagem': msg[:260]})
    ultimas.sort(key=lambda x: x['quando'] or '', reverse=True)
    return {'dias': dias, 'total': len(linhas),
            'causas': [{'causa': k, 'vezes': v, 'dica': dicas[k], 'exemplo': exemplos[k]} for k, v in por_causa.most_common()],
            'empresas': [{'empresa': k, 'vezes': v, 'principal': emp_causa[k].most_common(1)[0][0]} for k, v in por_emp.most_common(10)],
            'usuarios': [{'usuario': k, 'vezes': v} for k, v in por_usu.most_common(10)],
            'ultimas': ultimas[:15], 'copias_dias': DG.DIAS_COPIA}


@router.get('')
def r_resumo(req: Request, dias: int = 30):
    import sieg_v3164 as SG
    SG._admin(req)
    return resumo(max(1, min(int(dias or 30), 365)))
