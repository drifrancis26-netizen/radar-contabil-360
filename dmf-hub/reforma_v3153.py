"""v3.0.153 — Simulador de impacto IBS/CBS (etapa 2 do módulo de Reforma Tributária).

Compara, para um mês, a carga sobre a receita no modelo atual (tributos informados) com um cenário de IBS e CBS
(alíquotas informadas pelo usuário). Cálculo determinístico em Decimal, arredondamento a cada etapa em centavos
(ROUND_HALF_UP) e memória de cálculo linha a linha. Toda alíquota é PARÂMETRO informado pelo usuário: o simulador não
traz alíquota "oficial" embutida e nunca apresenta o resultado como valor devido. Fundamentação: tela Normas."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
Z, C, CEM = Decimal('0'), Decimal('0.01'), Decimal('100')


def _d(v, nome, maximo=None):
    t = str(v if v is not None else '').strip() or '0'
    if ',' in t:                       # formato brasileiro: 1.234,56
        t = t.replace('.', '').replace(',', '.')
    try:
        x = Decimal(t)
    except InvalidOperation:
        raise ValueError(f'{nome}: valor inválido.')
    if not x.is_finite() or x < 0 or (maximo is not None and x > maximo):
        raise ValueError(f'{nome}: fora do intervalo permitido.')
    return x


def r2(x):
    return x.quantize(C, rounding=ROUND_HALF_UP)


def f(x):
    s = f'{abs(x):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if x < 0 else '') + s


def p(x):
    return f'{x.normalize():f}'.replace('.', ',') + '%'


def simular(o: dict) -> dict:
    receita = _d(o.get('receita'), 'Receita do mês')
    compras = _d(o.get('compras_credito'), 'Compras e serviços com direito a crédito')
    cbs, ibs = _d(o.get('aliq_cbs'), 'Alíquota da CBS', CEM), _d(o.get('aliq_ibs'), 'Alíquota do IBS', CEM)
    red = _d(o.get('reducao_pct'), 'Redução de alíquota', CEM)
    nom_compras = _d(o.get('aliq_compras'), 'Alíquota nas compras', CEM) if o.get('aliq_compras') not in (None, '') else cbs + ibs
    atuais = [(str(t.get('nome') or 'Tributo')[:40], _d(t.get('aliq'), t.get('nome') or 'Tributo', CEM)) for t in (o.get('tributos_atuais') or [])][:8]
    cred_atual = _d(o.get('credito_atual_pct'), 'Crédito atual sobre compras', CEM)
    mem, prem = [], []
    # --- modelo atual
    deb_at = Z
    for nome, a in atuais:
        v = r2(receita * a / CEM); deb_at += v
        mem.append(['Atual', f'{nome}: receita R$ {f(receita)} × {p(a)}', v])
    cr_at = r2(compras * cred_atual / CEM)
    if cred_atual:
        mem.append(['Atual', f'Créditos atuais: compras R$ {f(compras)} × {p(cred_atual)}', -cr_at])
    liq_at = deb_at - cr_at
    mem.append(['Atual', 'Carga líquida atual', liq_at])
    # --- cenário IBS/CBS
    efet = (cbs + ibs) * (CEM - red) / CEM
    deb_cbs = r2(receita * cbs * (CEM - red) / CEM / CEM)
    deb_ibs = r2(receita * ibs * (CEM - red) / CEM / CEM)
    mem.append(['Cenário', f'CBS sobre a receita: R$ {f(receita)} × {p(cbs)}' + (f' × (1 − {p(red)})' if red else ''), deb_cbs])
    mem.append(['Cenário', f'IBS sobre a receita: R$ {f(receita)} × {p(ibs)}' + (f' × (1 − {p(red)})' if red else ''), deb_ibs])
    cr_nv = r2(compras * nom_compras / CEM)
    mem.append(['Cenário', f'Créditos de IBS/CBS das compras: R$ {f(compras)} × {p(nom_compras)}', -cr_nv])
    liq_nv = deb_cbs + deb_ibs - cr_nv
    mem.append(['Cenário', 'Carga líquida no cenário', liq_nv])
    dif = liq_nv - liq_at
    prem += [f'Alíquotas de CBS {p(cbs)} e IBS {p(ibs)} informadas como hipótese' + (f', com redução de {p(red)}' if red else '') + '.',
             f'Alíquota efetiva sobre a receita no cenário: {p(r2(efet))}.',
             f'Crédito nas compras calculado a {p(nom_compras)} sobre R$ {f(compras)} informados como creditáveis; a existência do crédito depende do documento fiscal e das condições da norma.',
             'Tributos atuais informados: ' + (', '.join(f'{n} {p(a)}' for n, a in atuais) or 'nenhum') + '.',
             'Não considera Imposto Seletivo, regimes específicos, split payment, prazos de recolhimento nem efeitos no preço; é simulação, não apuração.']
    if liq_nv < 0:
        prem.append('No cenário os créditos superam os débitos do mês: o saldo credor fica para compensação ou ressarcimento conforme a norma (não é dinheiro a receber automaticamente).')
    cg = lambda v: (r2(v / receita * CEM) if receita else None)
    return {'atual': {'debitos': str(deb_at), 'creditos': str(cr_at), 'liquido': str(liq_at), 'carga_pct': str(cg(liq_at)) if receita else None},
            'cenario': {'cbs': str(deb_cbs), 'ibs': str(deb_ibs), 'creditos': str(cr_nv), 'liquido': str(liq_nv), 'carga_pct': str(cg(liq_nv)) if receita else None,
                        'aliquota_efetiva': str(r2(efet))},
            'diferenca': str(dif), 'memoria': [[a, b, str(v)] for a, b, v in mem], 'premissas': prem,
            'aviso': 'Simulação com parâmetros informados pelo usuário. Não é alíquota oficial nem valor devido.'}


@router.post('/api/v3153/reforma/simular')
async def rota(req: Request):
    import usuarios_v210 as SV
    if SV.servidor():
        SV.exige(req)
    try:
        return simular(await req.json())
    except ValueError as e:
        raise HTTPException(422, str(e))
