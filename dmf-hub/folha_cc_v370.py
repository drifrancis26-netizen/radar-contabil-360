"""v3.0.70: folha por centro de custo — relatório "MOVIMENTOS" do sistema de folha, agrupado por Centro de Custo
(Relatórios › Movimentos, quebra por centro de custo, com nome do empregado).

Cada linha de rubrica traz: código, nome, referência, valor calculado, valor informado, tipo (P provento, D desconto,
I informativo) e unidade. O leitor só aceita o arquivo se fecharem os três totais impressos: de cada empregado, de
cada centro de custo e da empresa (o relatório soma P + D + I; a prova usa a mesma soma). Linha com valor fora do
layout bloqueia.

Visão gerencial: custo da folha = proventos + FGTS (informativo). O INSS patronal e as provisões de férias/13º não
estão neste relatório — a tela avisa.
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal

Z = Decimal('0')
VAL = r'\d{1,3}(?:[ .]\d{3})*,\d{2}'   # v3.0.199: milhar com espaço ou com ponto
INF = rf'(?:{VAL}|\d+:\d{{2}})'            # valor informado também vem em horas ("120:00")
_RUB = re.compile(rf'^(\d+) (.+?) (\d{{2}}/\d{{4}}) ({VAL}) ({INF}) ([PDI]) (\S+)(?: (.+))?$')
_EMP = re.compile(r'^(\d+) - (.+)$')
_CC = re.compile(r'^Centro de Custo:\s*(\d+)\s*-\s*(.+)$')
_TOT = re.compile(rf'^Total (do Empregado|do Centro de Custo|da empresa):\s*({VAL})\s+({VAL})$')
TIPO = {'P': 'Provento', 'D': 'Desconto', 'I': 'Informativo'}


def _d(s):
    if ':' in s:                                 # horas "120:00": o relatório soma como 120,00
        h, mi = s.split(':')
        return Decimal(h) + Decimal(mi) / 100
    return Decimal(s.replace(' ', '').replace('.', '').replace(',', '.'))


def _br(v):
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def eh_folha_cc(texto: str) -> bool:
    t = texto.upper()
    return 'MOVIMENTOS' in t and 'CENTRO DE CUSTO:' in t and 'VALOR CALCULADO' in t and 'COMPETÊNCIA:' in t


def natureza(tipo: str, nome: str) -> str:
    n = nome.upper().replace('.', '')
    if tipo == 'P':
        if 'TROCO' in n or 'ARREDOND' in n or 'ESTOURO' in n:
            return 'Ajustes (troco, estouro)'
        if 'FERIAS' in n or 'FÉRIAS' in n:
            return 'Férias'
        if '13' in n and 'SAL' in n:
            return '13º salário'
        if 'RESCIS' in n or 'AVISO PREVIO' in n or 'SALDO DE SALARIO' in n:
            return 'Rescisão'
        if any(k in n for k in ('INSALUBR', 'PERICULOS', 'ADICIONAL', 'NOTURNO', 'HORA EXTRA', 'HORAS EXTRAS', 'GRATIFIC', 'DSR')):
            return 'Adicionais e gratificações'
        return 'Salários'
    if tipo == 'I':
        return 'FGTS' if 'FGTS' in n else 'Informativo (base, vale)'
    if 'INSS' in n:
        return 'Desconto INSS'
    if 'IMPOSTO DE RENDA' in n or 'IRRF' in n:
        return 'Desconto IRRF'
    if 'ADIANT' in n:
        return 'Desconto adiantamento'
    if 'LIQUIDO' in n or 'LÍQUIDO' in n:
        return 'Líquido pago'
    return 'Outros descontos'


def custo(tipo: str, nat: str) -> bool:
    """Entra no custo gerencial da folha: proventos (menos ajustes de troco/estouro) + FGTS."""
    return (tipo == 'P' and nat != 'Ajustes (troco, estouro)') or nat == 'FGTS'


def ler(raw: bytes, paginas=None) -> dict:
    if paginas is None:
        from hub_imports import _pdf_text
        paginas = _pdf_text(raw)
    cab = paginas[0] if paginas else ''
    if not eh_folha_cc(cab):
        raise ValueError('Não é o relatório "Movimentos" da folha por centro de custo (sistema de folha).')
    emp = re.search(r'Empresa:\s*(\d+)\s*-\s*(.+?)\s+Página:', cab)
    cnpj = re.search(r'CNPJ:\s*([\d./-]+)', cab)
    comp = re.search(r'Competência:\s*(\d{2})/(\d{4})', cab)
    if not comp:
        raise ValueError('Folha por centro de custo sem competência no cabeçalho: nada foi importado.')
    linhas, erros, so_inf = [], [], []
    cc = vinculo = empregado = None
    soma_emp = soma_cc = soma_total = Z
    inf_emp = inf_cc = inf_total = Z
    centros, pessoas, total_impresso = {}, set(), None
    for pi, pg in enumerate(paginas, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if not ln or total_impresso is not None:
                continue
            m = _CC.match(ln)
            if m:
                novo = f'{m.group(1)} - {m.group(2).strip()}'
                if cc and novo != cc and soma_cc:
                    erros.append(f'centro de custo {cc} sem linha de total (página {pi})')
                cc = novo
                centros.setdefault(cc, Z)
                continue
            t = _TOT.match(ln)
            if t:
                v, inf = _d(t.group(2)), _d(t.group(3))
                if t.group(1) == 'do Empregado':
                    if v != soma_emp:
                        erros.append(f'{empregado}: total impresso {t.group(2)} x soma das rubricas {_br(soma_emp)} (página {pi})')
                    elif inf != inf_emp:
                        so_inf.append(f'{empregado}: valor informado impresso {t.group(3)} x soma {_br(inf_emp)} (página {pi})')
                    soma_emp = inf_emp = Z
                    empregado = None
                elif t.group(1) == 'do Centro de Custo':
                    if v != soma_cc:
                        erros.append(f'{cc}: total impresso {t.group(2)} x soma {_br(soma_cc)} (página {pi})')
                    elif inf != inf_cc:
                        so_inf.append(f'{cc}: valor informado impresso {t.group(3)} x soma {_br(inf_cc)} (página {pi})')
                    soma_cc = inf_cc = Z
                else:
                    total_impresso = v
                    if v != soma_total:
                        erros.append(f'total da empresa impresso {t.group(2)} x soma {_br(soma_total)}')
                    elif inf != inf_total:
                        so_inf.append(f'total da empresa: valor informado impresso {t.group(3)} x soma {_br(inf_total)}')
                continue
            r = _RUB.match(ln)
            if r and cc and empregado:
                cod, nome, ref, val, inf, tipo, unid, local = r.groups()
                v, vi = _d(val), _d(inf)
                nat = natureza(tipo, nome)
                linhas.append({'cc': cc, 'vinculo': vinculo or '', 'empregado': empregado, 'rubrica': f'{cod} {nome.strip()}',
                               'referencia': ref, 'valor': v, 'informado': vi, 'tipo': TIPO[tipo], 'unidade': unid,
                               'local': (local or '').strip(), 'natureza': nat, 'custo': custo(tipo, nat), 'pagina': pi})
                soma_emp += v; soma_cc += v; soma_total += v
                inf_emp += vi; inf_cc += vi; inf_total += vi
                centros[cc] += v
                continue
            e = _EMP.match(ln)
            if e and cc and not re.search(VAL + r'\s*$', ln):
                empregado = f'{e.group(1)} - {e.group(2).strip()}'
                pessoas.add(empregado)
                continue
            if cc and re.fullmatch(r'[A-Za-zÀ-ÿ ]{4,40}', ln) and not ln.upper().startswith(('MOVIMENTOS', 'SISTEMA')):
                vinculo = ln                                  # "Empregados", "Estagiários", "Contribuintes"...
                continue
            if cc and re.search(rf'{VAL} {INF} [PDI] ', ln):
                erros.append(f'linha com valor fora do layout (página {pi}): "{ln[:70]}"')
    if total_impresso is None:
        raise ValueError('A folha não chega ao "Total da empresa": arquivo incompleto, nada foi importado.')
    # v3.0.199: com o Windows em pt-BR (milhar com ponto), o sistema de folha imprime o total do "valor informado" sem as
    # rubricas acima de mil (ex.: 2.500,11 some da soma). O valor calculado — o que vira lançamento — continua provado
    # linha a linha; a divergência só no valor informado vira aviso. No milhar com espaço (como antes) continua bloqueando.
    ponto = any(re.search(r'\d\.\d{3},\d{2}', p) for p in paginas)
    if so_inf and not ponto:
        erros.extend(so_inf)
    if erros:
        raise ValueError(f'A folha por centro de custo não confere ({len(erros)} divergência(s)); nada foi importado. Ex.: {erros[0]}')
    if not linhas:
        raise ValueError('Folha por centro de custo sem rubricas: nada foi importado.')
    soma = lambda f: sum((l['valor'] for l in linhas if f(l)), Z)
    return {'competencia': f'{comp.group(2)}-{comp.group(1)}', 'empresa': emp.group(2).strip() if emp else '',
            'empresa_codigo': emp.group(1) if emp else '', 'cnpj': re.sub(r'\D', '', cnpj.group(1)) if cnpj else '',
            'linhas': linhas, 'centros': len(centros), 'empregados': len(pessoas), 'total_impresso': total_impresso,
            'proventos': soma(lambda l: l['tipo'] == 'Provento'), 'descontos': soma(lambda l: l['tipo'] == 'Desconto'),
            'fgts': soma(lambda l: l['natureza'] == 'FGTS'), 'custo': soma(lambda l: l['custo']),
            'hash': hashlib.sha256(raw).hexdigest(),
            'avisos': [f'Folha conferida: {len(linhas)} rubricas de {len(pessoas)} pessoas em {len(centros)} centros de custo '
                       f'fecham com os totais impressos (empresa: {_br(total_impresso)}).',
                       *([f'O total do "valor informado" impresso não confere em {len(so_inf)} ponto(s) (limitação do relatório com milhar '
                          'com ponto); o valor calculado confere em todos.'] if so_inf else []),
                       'Custo gerencial = proventos + FGTS. INSS patronal, RAT/terceiros e provisões de férias e 13º não vêm '
                       'neste relatório.']}
