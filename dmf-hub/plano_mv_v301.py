"""v3.0.1: Plano de Contas do MV (SOULMV - Sistema de Contabilidade), relatório "Plano de Contas em ordem de código contábil".

Colunas do relatório: Código Contábil (a classificação, ex.: 1.1.1.02.01.001) · Grau · Código Reduzido · Tipo de Conta
(Sintética/Analítica) · Descrição da Conta. O Saldovera trabalha pelo código reduzido, como no sistema contábil.

Regras conservadoras:
- toda linha que começa com uma classificação precisa ser lida; se alguma não for, nada é importado;
- o grau tem que bater com o número de níveis da classificação;
- código reduzido repetido bloqueia (o Saldovera identifica a conta por ele);
- conta marcada "Analítica" no MV mas com subcontas no próprio relatório é tratada como sintética (não recebe
  lançamento, porque tem filhas) e aparece no aviso da prévia, para conferir no MV.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter

LINHA = re.compile(r'^(?P<cl>\d+(?:\.\d+)*)\s+(?P<grau>\d{1,2})\s+(?P<cod>\d{1,12})\s*'
                   r'(?P<tipo>Sint[ée]tica|Anal[íi]tica)\s+(?P<desc>\S.*?)\s*$', re.I)
CABECALHO = re.compile(r'C[óo]digo\s*Cont[áa]bil\s*Grau\s*C[óo]digo\s*Reduzido\s*Tipo\s*de\s*Conta', re.I)


def e_plano_mv(paginas: list[str]) -> bool:
    inicio = '\n'.join(paginas[:2])
    return bool(CABECALHO.search(inicio)) and ('SOULMV' in inicio.upper() or 'PLANO DE CONTAS' in inicio.upper())


def ler_plano_mv(paginas: list[str], raw: bytes) -> dict:
    from hub_setup import normalize_plan
    itens, ruins = [], []
    for pn, texto in enumerate(paginas, 1):
        for linha in texto.splitlines():
            s = linha.strip()
            m = LINHA.match(s)
            if m:
                if int(m['grau']) != len(m['cl'].split('.')):
                    ruins.append(f'página {pn}: grau {m["grau"]} não confere com {m["cl"]}')
                    continue
                itens.append((m['cod'], m['cl'], m['desc'], 'S' if m['tipo'].lower().startswith('sint') else 'A', pn))
            elif re.match(r'^\d+(?:\.\d+)*\s+\d', s):
                ruins.append(f'página {pn}: "{s[:80]}"')
    if ruins:
        raise ValueError('Plano do MV com linhas que não foram lidas (nada foi importado): ' + '; '.join(ruins[:5])
                         + ('…' if len(ruins) > 5 else ''))
    if len(itens) < 10:
        raise ValueError('Plano do MV incompleto: poucas contas encontradas. Gere o relatório com CONTA: TODAS.')
    rep = [c for c, n in Counter(i[0] for i in itens).items() if n > 1]
    if rep:
        raise ValueError('Código reduzido repetido no plano do MV: ' + '; '.join(
            f"{c} (página {', '.join(str(i[4]) for i in itens if i[0] == c)})" for c in rep[:5]) + '. Corrija no MV e gere o relatório de novo.')
    classes = {i[1] for i in itens}
    from hierarquia import com_filhas as _cf
    pais = _cf(classes)
    com_filhas = {i[1] for i in itens if i[1] in pais}
    corrigidas = [i for i in itens if i[3] == 'A' and i[1] in com_filhas]
    linhas = [(cod, cl, desc, 'SINTETICA' if (t == 'S' or cl in com_filhas) else 'ANALITICA') for cod, cl, desc, t, _ in itens]
    out = normalize_plan(linhas, 'PDF MV')
    aviso = 'Plano do MV (SOULMV): confira completude e contas analíticas antes de aprovar. O relatório do MV não traz CNPJ.'
    if corrigidas:
        aviso += (' Marcadas como analíticas no MV, mas com subcontas, tratadas aqui como sintéticas: '
                  + '; '.join(f'{c} {cl} {d}' for c, cl, d, _, _ in corrigidas[:5]) + '. Vale corrigir o tipo no MV.')
    dup = [c for c, n in Counter(i[1] for i in itens).items() if n > 1]
    if dup:
        aviso += ' Classificação repetida no MV (mantidas, o Saldovera usa o código reduzido): ' + ', '.join(dup[:5]) + '.'
    return {'rows': out, 'metadata': {
        'count': len(out), 'cnpj': '', 'scope': 'PLANO DE CONTAS · PDF MV', 'origem': 'MV', 'warning': aviso,
        'tipo_corrigido': [c for c, *_ in corrigidas], 'classificacoes_repetidas': dup,
        'hash': hashlib.sha256(raw).hexdigest(), 'analytics': sum(x['analytical'] for x in out)}}
