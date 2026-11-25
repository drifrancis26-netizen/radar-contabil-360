"""v3.0.99 — Balancete do sistema contábil em PDF (o mesmo relatório que sai em Excel).

O PDF do sistema contábil desenha, em linhas alternadas, o nome da conta DUAS vezes: uma em letra maior por cima do código e
da classificação (some na tela, mas embaralha a leitura do texto). O leitor descarta essa camada (letra maior que a do
corpo) e lê a linha limpa:   código  classificação  descrição  saldo anterior  débito  crédito  saldo atual
Valores com milhar separado por espaço e D/C no saldo ("1 040 092,39D"). Provas, linha a linha e no total:
  saldo anterior + débito − crédito = saldo atual (D positivo, C negativo);  cada sintética = soma das filhas diretas.
Qualquer linha que não feche bloqueia a leitura (nada é importado pela metade).
"""
from __future__ import annotations

import io
import re
from datetime import datetime
from decimal import Decimal

Z = Decimal('0')
NUM = r'\d{1,3}(?:[ .]\d{3})*,\d{2}'   # v3.0.199: milhar com espaço (Windows em pt-PT) ou com ponto (pt-BR)
LINHA = re.compile(rf'^(\d{{1,7}}) (\d+(?:\.\d+)*) (.+?) ({NUM}[DC]?) ({NUM}) ({NUM}) ({NUM}[DC]?)$')
# nome comprido que invade a coluna do saldo anterior: os algarismos do saldo saem misturados às letras ("BRAS0I,L0 0-")
MISTA = re.compile(rf'^(\d{{1,7}}) (\d+(?:\.\d+)*) (.+?) ({NUM}) ({NUM}) ({NUM}[DC]?)$')


def _desmistura(desc, deb, cred, atual):
    """Tira do fim da descrição os algarismos do saldo anterior (o trecho mais curto que forma um valor e fecha o saldo)."""
    for ini in range(len(desc) - 1, -1, -1):
        cauda = desc[ini:]
        num = ''.join(ch for ch in cauda if ch.isdigit() or ch in ',DC')
        if not re.fullmatch(rf'{NUM}[DC]?', num.replace(' ', '').replace('.', '')) or not re.fullmatch(r'\d+,\d{2}[DC]?', num):
            continue
        if _v(num) + deb - cred == atual:
            resto = desc[:ini] + ''.join(ch for ch in cauda if not (ch.isdigit() or ch in ','))
            return re.sub(r'\s+', ' ', resto).strip(), _v(num)
    return None


def _v(t):
    s = t.strip()
    sinal = -1 if s.endswith('C') else 1
    return sinal * Decimal(s.rstrip('DC').replace(' ', '').replace('.', '').replace(',', '.'))


def _br(v):
    return f'{v:.2f}'.replace('.', ',')


def _paginas(raw):
    import pdfplumber
    cab, corpo = '', []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for i, pg in enumerate(pdf.pages):
            if i == 0:
                cab = pg.extract_text() or ''
            tam = [round(c['size'], 1) for c in pg.chars if c['text'].strip()]
            if not tam:
                continue
            base = max(set(tam), key=tam.count)                    # letra do corpo do relatório
            limpa = pg.filter(lambda o, b=base: o.get('object_type') != 'char' or o['size'] <= b + 0.6)
            corpo.append(limpa.extract_text() or '')
    return cab, corpo


def eh_balancete_dominio(texto: str) -> bool:
    t = texto.upper()
    return 'BALANCETE' in t and 'CLASSIFICAÇÃO' in t and 'SALDO ANTERIOR' in t and 'SALDO ATUAL' in t


def _separa(m):
    """Descrição que termina em número pode 'engolir' o começo do saldo anterior (ou o contrário): devolve as leituras
    possíveis, da mais provável para a menos; a prova do saldo escolhe."""
    cod, cls, desc, ant, deb, cred, atual = m.groups()
    out = [(desc, ant)]
    p = ant.split(' ')
    for k in range(1, len(p)):                       # "12 345,67" pode ser descrição "... 12" + valor "345,67"
        out.append((f'{desc} {" ".join(p[:k])}', ' '.join(p[k:])))
    return cod, cls, out, deb, cred, atual


def parse(raw: bytes):
    cab, paginas = _paginas(raw)
    if not eh_balancete_dominio(cab):
        raise ValueError('PDF não é o Balancete do sistema contábil (Código / Classificação / Saldo Anterior / Débito / Crédito / Saldo Atual)')
    per = re.search(r'Per[íi]odo:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})', cab)
    if not per:
        raise ValueError('Período do balancete ausente')
    cnpj = re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}', cab)
    grupos = re.search(r'CONSOLIDADO\s*\(\s*Empresas:\s*([^)]*)\)', cab, re.I)
    escopo = 'CONSOLIDADO (' + grupos.group(1) + ')' if grupos else ('CONSOLIDADO' if 'CONSOLIDADO' in cab.upper() else 'INDIVIDUAL/NAO DECLARADO')
    dados, vistos = [], set()
    for pn, txt in enumerate(paginas, 1):
        for l in txt.splitlines():
            l = re.sub(r'\s+', ' ', l).strip()
            if l.upper().startswith('RESUMO DO BALANCETE'):
                break
            m = LINHA.match(l)
            certo = None
            if m:
                cod, cls, opcoes, deb, cred, atual = _separa(m)
                d, c, a = _v(deb), _v(cred), _v(atual)
                certo = next(((ds, _v(an)) for ds, an in opcoes if _v(an) + d - c == a), None)
            if not certo:
                m2 = MISTA.match(l)
                if m2:
                    cod, cls = m2[1], m2[2]
                    d, c, a = _v(m2[4]), _v(m2[5]), _v(m2[6])
                    certo = _desmistura(m2[3], d, c, a)
                if not m and not certo:
                    continue
            if not certo:
                raise ValueError(f'Balancete PDF, página {pn}, conta {cod} {cls}: saldo anterior + débito − crédito ≠ saldo atual. Leitura bloqueada.')
            if cod in vistos:
                raise ValueError(f'Balancete PDF: código {cod} aparece duas vezes (página {pn}). Leitura bloqueada.')
            vistos.add(cod)
            dados.append({'codigo': cod, 'classificacao': cls, 'descricao': certo[0].strip(), 'saldo_anterior': certo[1], 'debito': d, 'credito': c,
                          'saldo_atual': a, 'pagina': pn})
    if len(dados) < 5:
        raise ValueError('Balancete PDF: nenhuma conta lida. Confira se o arquivo foi salvo pelo próprio sistema contábil (PDF com texto, não imagem).')
    classes = {r['classificacao'] for r in dados}
    from hierarquia import com_filhas
    pais = com_filhas(classes)
    # prova: cada sintética = soma das filhas diretas presentes
    por = {r['classificacao']: r for r in dados}
    filhos = {}
    for r in dados:
        ps = r['classificacao'].split('.')
        pai = '.'.join(ps[:-1])                # só o pai imediato: conta "solta" (grupo sem sintética) a Domínio não soma acima
        if pai in por:
            filhos.setdefault(pai, []).append(r)
    for pai, fs in filhos.items():
        p = por[pai]
        for k in ('saldo_anterior', 'debito', 'credito', 'saldo_atual'):
            if sum((f[k] for f in fs), Z) != p[k]:
                raise ValueError(f'Balancete PDF: a conta {p["codigo"]} {pai} ({p["descricao"]}) não é a soma das contas dela em "{k}". '
                                 'Leitura bloqueada: exporte o balancete de novo.')
    an = [r for r in dados if r['classificacao'] not in pais]
    td, tc = sum((r['debito'] for r in an), Z), sum((r['credito'] for r in an), Z)
    comp = datetime.strptime(per.group(2), '%d/%m/%Y').strftime('%Y-%m')
    out = []
    for r in dados:
        grupo = {'1': 'ATIVO', '2': 'PASSIVO', '3': 'RECEITA', '4': 'DESPESA'}.get(r['classificacao'].split('.')[0], 'OUTRO')
        out.append({'codigo': r['codigo'], 'descricao': r['descricao'], 'grupo': grupo, 'analitica': 'SIM' if r['classificacao'] not in pais else 'NAO',
                    'saldo_atual': _br(r['saldo_atual']), 'saldo_anterior': '', 'movimento': _br(r['debito'] + r['credito']),
                    'redutora': 'SIM' if re.search(r'^\s*\(\-\)|REDUTORA|\(-\)', r['descricao'], re.I) else 'NAO', 'competencia': comp,
                    'classificacao': r['classificacao'], 'debito': _br(r['debito']), 'credito': _br(r['credito']),
                    'saldo_anterior_relatorio': _br(r['saldo_anterior']), 'escopo': escopo, 'periodo_completo': per.group(0).split(':', 1)[1].strip()})
    avisos = [f'Balancete em PDF do sistema contábil lido e conferido: {len(out)} contas; saldo de cada linha e soma de cada grupo fecham.']
    if td != tc:
        avisos.append(f'Débitos ({_br(td)}) e créditos ({_br(tc)}) das contas analíticas não são iguais neste balancete: confira no sistema contábil.')
    if per.group(1)[:2] != '01' or per.group(1)[3:5] != per.group(2)[3:5]:
        avisos.append('Este Balancete cobre mais de um mês: saldo anterior não é o do mês anterior.')
    cc = re.search(r'Centros de Custos:', cab)
    if cc:
        avisos.append('O relatório foi emitido com filtro de centros de custo: confira se todos os centros estavam marcados.')
    return {'kind': 'balancete', 'rows': out, 'metadata': {'cnpj': cnpj.group() if cnpj else '', 'scope': escopo, 'start': per.group(1), 'end': per.group(2),
            'count': len(out), 'analytic': sum(x['analitica'] == 'SIM' for x in out), 'warnings': avisos, 'adapter': 'balancete_dominio_pdf_v1'}}
