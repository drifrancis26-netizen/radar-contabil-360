"""Empresa e escritório FICTÍCIOS para demonstração e vídeo comercial.

Cria os arquivos (plano de contas, extratos OFX, financeiros, balancetes, relatório de líquidos da folha e a carteira
do Controle) e importa tudo pelas MESMAS rotas que as telas usam, num servidor local já iniciado com uma pasta de
dados vazia. Nenhum dado de cliente real: nomes, CNPJs, valores e históricos são inventados.

Uso:
    DMF_DATA_DIR=/tmp/demo python -m uvicorn server:app --port 8633
    python ferramentas/demo_video.py 8633 /tmp/demo_arquivos
"""
from __future__ import annotations

import io
import json
import random
import sqlite3
import sys
import urllib.request
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8633
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/demo_arquivos')
OUT.mkdir(parents=True, exist_ok=True)
BASE = f'http://localhost:{PORT}'
R = random.Random(20260930)
D2 = Decimal('0.01')


def cnpj_dv(base12):
    def dv(n):
        pesos = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-len(n):]
        s = sum(int(a) * b for a, b in zip(n, pesos)) % 11
        return '0' if s < 2 else str(11 - s)
    d1 = dv(base12); d2 = dv(base12 + d1)
    return base12 + d1 + d2


def fmt_cnpj(d):
    return f'{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}'


EMPRESA = 'Horizonte Alimentos Ltda'
CNPJ = cnpj_dv('123456780001')
CID = 'company_' + CNPJ
ESCRITORIO = 'Exemplo Contabilidade'

# ------------------------------------------------------------------ HTTP com sessão
COOKIE, CSRF = '', ''


def req(method, path, body=None, files=None, fields=None):
    global COOKIE
    h = {'Host': f'localhost:{PORT}'}
    if COOKIE:
        h['Cookie'] = COOKIE
    if method != 'GET':
        h['x-dmf-csrf'] = CSRF
    data = None
    if files is not None or fields is not None:
        b = '----demo' + uuid.uuid4().hex
        parts = []
        for k, v in (fields or {}).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (nome, raw) in (files or {}).items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{nome}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + raw + b'\r\n')
        data = b''.join(parts) + f'--{b}--\r\n'.encode()
        h['Content-Type'] = 'multipart/form-data; boundary=' + b
    elif body is not None:
        data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    r = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=300) as resp:
            ck = resp.headers.get('set-cookie')
            if ck and not COOKIE:
                COOKIE = ck.split(';')[0]
            txt = resp.read()
            return json.loads(txt) if txt[:1] in (b'{', b'[') else txt
    except urllib.error.HTTPError as e:
        raise SystemExit(f'{method} {path} → {e.code}: {e.read()[:400]!r}')


def boot():
    global CSRF
    CSRF = req('GET', '/api/bootstrap')['csrf']


# ------------------------------------------------------------------ plano de contas
# (código, classificação, descrição) — analítica = sem filhos
PLANO = [
    ('1', '1', 'ATIVO'), ('2', '1.1', 'ATIVO CIRCULANTE'), ('3', '1.1.1', 'DISPONÍVEL'),
    ('4', '1.1.1.01', 'Caixa geral'), ('5', '1.1.1.02', 'BANCOS CONTA MOVIMENTO'),
    ('6', '1.1.1.02.001', 'Banco Aurora c/c 12345-6'), ('7', '1.1.1.02.002', 'Banco Atlântico c/c 7890-1'),
    ('93', '1.1.1.02.003', 'Cooperativa Serra c/c 5544-0'),
    ('8', '1.1.1.03', 'APLICAÇÕES FINANCEIRAS'), ('9', '1.1.1.03.001', 'Aplicação automática Banco Aurora'),
    ('10', '1.1.2', 'CLIENTES'), ('11', '1.1.2.01', 'Duplicatas a receber'),
    ('12', '1.1.3', 'OUTROS CRÉDITOS'), ('13', '1.1.3.01', 'Adiantamentos a fornecedores'), ('14', '1.1.3.02', 'Impostos a recuperar'),
    ('15', '1.1.5', 'ESTOQUES'), ('16', '1.1.5.01', 'Mercadorias para revenda'),
    ('17', '1.2', 'ATIVO NÃO CIRCULANTE'), ('18', '1.2.1', 'IMOBILIZADO'),
    ('19', '1.2.1.01', 'Máquinas e equipamentos'), ('20', '1.2.1.02', 'Veículos'), ('21', '1.2.1.03', '(-) Depreciação acumulada'),
    ('22', '2', 'PASSIVO'), ('23', '2.1', 'PASSIVO CIRCULANTE'),
    ('24', '2.1.1', 'FORNECEDORES'), ('25', '2.1.1.01', 'Fornecedores nacionais'),
    ('26', '2.1.2', 'OBRIGAÇÕES TRABALHISTAS'), ('27', '2.1.2.01', 'Salários a pagar'), ('28', '2.1.2.02', 'FGTS a recolher'),
    ('29', '2.1.2.03', 'INSS a recolher'), ('30', '2.1.2.04', 'Férias a pagar'),
    ('31', '2.1.3', 'OBRIGAÇÕES TRIBUTÁRIAS'), ('32', '2.1.3.01', 'ICMS a recolher'), ('33', '2.1.3.02', 'PIS a recolher'),
    ('34', '2.1.3.03', 'COFINS a recolher'), ('35', '2.1.3.04', 'IRPJ a recolher'), ('36', '2.1.3.05', 'CSLL a recolher'),
    ('37', '2.1.4', 'EMPRÉSTIMOS E FINANCIAMENTOS'), ('38', '2.1.4.01', 'Empréstimo capital de giro Banco Aurora'),
    ('39', '2.1.5', 'OUTRAS OBRIGAÇÕES'), ('40', '2.1.5.01', 'Transferências entre contas (transitória)'),
    ('41', '2.3', 'PATRIMÔNIO LÍQUIDO'), ('42', '2.3.1', 'CAPITAL SOCIAL'), ('43', '2.3.1.01', 'Capital subscrito'),
    ('44', '2.3.2', 'LUCROS ACUMULADOS'), ('45', '2.3.2.01', 'Lucros acumulados'),
    ('46', '3', 'RECEITAS'), ('47', '3.1', 'RECEITA OPERACIONAL'), ('48', '3.1.1', 'Venda de mercadorias'),
    ('49', '3.2', 'DEDUÇÕES DA RECEITA'), ('50', '3.2.1', '(-) ICMS sobre vendas'), ('51', '3.2.2', '(-) PIS sobre vendas'),
    ('52', '3.2.3', '(-) COFINS sobre vendas'), ('53', '3.2.4', '(-) Devoluções de vendas'),
    ('54', '3.3', 'RECEITAS FINANCEIRAS'), ('55', '3.3.1', 'Rendimentos de aplicações'),
    ('60', '4', 'CUSTOS E DESPESAS'), ('61', '4.1', 'CUSTOS'), ('62', '4.1.1', 'Custo das mercadorias vendidas'),
    ('63', '4.2', 'DESPESAS COM VENDAS'), ('64', '4.2.1', 'Fretes sobre vendas'), ('65', '4.2.2', 'Comissões sobre vendas'),
    ('66', '4.2.3', 'Propaganda e publicidade'),
    ('70', '4.3', 'DESPESAS ADMINISTRATIVAS'), ('71', '4.3.1', 'Salários e ordenados'), ('72', '4.3.2', 'Encargos sociais'),
    ('73', '4.3.3', 'Aluguéis'), ('74', '4.3.4', 'Energia elétrica'), ('75', '4.3.5', 'Telefone e internet'),
    ('76', '4.3.6', 'Combustíveis e lubrificantes'), ('77', '4.3.7', 'Material de escritório'), ('78', '4.3.8', 'Depreciação'),
    ('79', '4.3.9', 'Honorários contábeis'),
    ('80', '4.4', 'DESPESAS TRIBUTÁRIAS'), ('81', '4.4.1', 'Impostos e taxas diversas'),
    ('85', '4.5', 'DESPESAS FINANCEIRAS'), ('86', '4.5.1', 'Juros sobre empréstimos'), ('87', '4.5.2', 'Tarifas bancárias'),
    ('88', '4.5.3', 'IOF'),
    ('90', '4.6', 'IMPOSTO DE RENDA E CONTRIBUIÇÃO SOCIAL'), ('91', '4.6.1', 'IRPJ sobre o lucro'), ('92', '4.6.2', 'CSLL sobre o lucro'),
]


def plano_csv():
    return ('Código;Classificação;Descrição\n' + '\n'.join(f'{c};{cl};{d}' for c, cl, d in PLANO) + '\n').encode('utf-8')


# ------------------------------------------------------------------ movimentos bancários
CLIENTES = ['Mercado Bom Preço Ltda', 'Supermercados Estrela Ltda', 'Rede Sabor da Terra Ltda', 'Empório Central Ltda',
            'Distribuidora Litoral Ltda', 'Atacadão Serrano Ltda', 'Padaria Trigo de Ouro Ltda', 'Restaurante Fogão Mineiro Ltda']
FORNECEDORES = ['Cooperativa Vale do Sol', 'Laticínios Campo Verde Ltda', 'Moinho Santa Clara Ltda', 'Embalagens Nova Forma Ltda',
                'Transportadora Rota Sul Ltda', 'Frigorífico Boa Mesa Ltda', 'Granja Sol Nascente Ltda']
FUNCIONARIOS = [('Ana Souza Ribeiro', '3.180,40'), ('Bruno Lima Carvalho', '2.940,15'), ('Carla Mendes Duarte', '4.215,90'),
                ('Diego Rocha Martins', '2.610,00'), ('Elisa Martins Prado', '5.870,35'), ('Fábio Costa Teixeira', '2.488,70'),
                ('Gabriela Nunes Faria', '3.355,25'), ('Henrique Alves Moura', '6.120,80')]


def dias_uteis(ano, mes):
    d = date(ano, mes, 1); out = []
    while d.month == mes:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def brl(v):
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def movimentos(ano, mes):
    """Lista de (data, banco, descricao_extrato, valor, pessoa, historico_financeiro)."""
    dias = dias_uteis(ano, mes)
    M = []
    pick = lambda: R.choice(dias)
    for i in range(30):                                                    # recebimentos de clientes
        c = R.choice(CLIENTES); v = Decimal(R.randrange(180000, 2400000)) / 100
        banco = 'aurora' if R.random() < .72 else 'atlantico'
        M.append((pick(), banco, f'PIX RECEBIDO {c.upper()[:28]}', v, c, f'RECEBIMENTO NF {R.randrange(4100, 4999)}'))
    for i in range(22):                                                    # pagamentos de fornecedores
        f = R.choice(FORNECEDORES); v = -Decimal(R.randrange(120000, 1950000)) / 100
        tipo = R.choice(['PIX ENVIADO', 'BOLETO PAGO'])
        M.append((pick(), 'aurora' if R.random() < .8 else 'atlantico', f'{tipo} {f.upper()[:28]}', v, f, f'PAGAMENTO NF {R.randrange(20000, 29999)}'))
    pag_sal = dias[4] if mes != 9 else date(ano, mes, 5)
    for nome, liq in FUNCIONARIOS:                                         # salários (folha do mês anterior)
        M.append((pag_sal, 'aurora', f'PIX ENVIADO {nome.upper()}', -Decimal(liq.replace('.', '').replace(',', '.')), nome, 'SALARIO'))
    for d in (dias[0], dias[-1]):                                          # tarifas
        M.append((d, 'aurora', 'TARIFA PACOTE SERVICOS', -Decimal('89.90'), '', 'TARIFA BANCARIA'))
    M.append((dias[0], 'atlantico', 'TARIFA MANUTENCAO CONTA', -Decimal('42.00'), '', 'TARIFA BANCARIA'))
    for k in range(6):
        M.append((pick(), 'aurora', 'TARIFA PIX ENVIADO', -Decimal('1.95'), '', 'TARIFA BANCARIA'))
    t1 = dias[7]; vt = Decimal('25000.00')                                 # transferência entre contas próprias
    M.append((t1, 'aurora', 'TED ENVIADA HORIZONTE ALIMENTOS', -vt, 'Horizonte Alimentos Ltda', 'TRANSFERENCIA ENTRE CONTAS'))
    M.append((t1, 'atlantico', 'TED RECEBIDA HORIZONTE ALIMENTOS', vt, 'Horizonte Alimentos Ltda', 'TRANSFERENCIA ENTRE CONTAS'))
    fixos = [(dias[2], 'aurora', 'PAGTO BOLETO IMOBILIARIA HORIZONTE', Decimal('-8500.00'), 'Imobiliária Horizonte Ltda', 'ALUGUEL GALPAO'),
             (dias[6], 'aurora', 'PAGTO CONTA ENERGIA CIA ENERGIA REGIONAL', -Decimal(R.randrange(310000, 420000)) / 100, 'Companhia de Energia Regional', 'ENERGIA ELETRICA'),
             (dias[8], 'atlantico', 'PAGTO CONTA CONECTA FIBRA TELECOM', Decimal('-689.90'), 'Conecta Fibra Telecom', 'TELEFONE E INTERNET'),
             (dias[10], 'aurora', 'PAGTO DARF RECEITA FEDERAL', -Decimal(R.randrange(1500000, 2200000)) / 100, 'Receita Federal', 'DARF PIS COFINS'),
             (dias[11], 'aurora', 'PAGTO GUIA FGTS', -Decimal(R.randrange(240000, 290000)) / 100, 'Caixa - FGTS', 'FGTS'),
             (dias[13], 'aurora', 'PAGTO GUIA ICMS SEFAZ', -Decimal(R.randrange(2600000, 3400000)) / 100, 'Secretaria da Fazenda', 'ICMS'),
             (dias[14], 'aurora', 'DEBITO PARCELA EMPRESTIMO 09/24', Decimal('-12480.37'), 'Banco Aurora', 'PARCELA EMPRESTIMO CAPITAL DE GIRO'),
             (dias[14], 'aurora', 'JUROS EMPRESTIMO CAPITAL GIRO', Decimal('-3216.55'), 'Banco Aurora', 'JUROS EMPRESTIMO'),
             (dias[-1], 'aurora', 'RENDIMENTO APLIC AUTOMATICA', Decimal(R.randrange(30000, 52000)) / 100, 'Banco Aurora', 'RENDIMENTO'),
             (dias[16], 'atlantico', 'PAGTO HONORARIOS EXEMPLO CONTABILIDADE', Decimal('-3200.00'), 'Exemplo Contabilidade', 'HONORARIOS CONTABEIS')]
    M += fixos
    for k in range(4):                                                     # combustível: sem nota, fica para revisar
        M.append((pick(), 'atlantico', 'COMPRA CARTAO AUTO POSTO ESTRELA', -Decimal(R.randrange(18000, 61000)) / 100, 'Auto Posto Estrela', 'COMBUSTIVEL FROTA'))
    M.append((pick(), 'aurora', 'PIX ENVIADO M S COMERCIO DE PECAS', Decimal('-1347.80'), '', ''))   # sem explicação: pendência
    M.append((pick(), 'atlantico', 'PIX RECEBIDO J R ALMEIDA', Decimal('2150.00'), '', ''))
    M.sort(key=lambda x: (x[0], -x[3]))
    return M


def ofx(banco, ano, mes, movs, saldo_ini):
    conta, bankid, ag = ('12345-6', '901', '0001') if banco == 'aurora' else ('7890-1', '902', '0042')
    linhas, saldo = [], saldo_ini
    for i, (d, b, desc, v, *_r) in enumerate(m for m in movs if m[1] == banco):
        saldo += v
        linhas.append(f'<STMTTRN><TRNTYPE>{"CREDIT" if v > 0 else "DEBIT"}<DTPOSTED>{d:%Y%m%d}120000<TRNAMT>{v:.2f}<FITID>{banco[:3].upper()}{d:%Y%m%d}{i:04d}<MEMO>{desc}</STMTTRN>')
    fim = date(ano, mes, 1).replace(day=28) + timedelta(days=4); fim = fim - timedelta(days=fim.day)
    txt = ('OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\n\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>BRL'
           f'<BANKACCTFROM><BANKID>{bankid}<BRANCHID>{ag}<ACCTID>{conta}<ACCTTYPE>CHECKING</BANKACCTFROM>'
           f'<BANKTRANLIST><DTSTART>{ano}{mes:02d}01<DTEND>{fim:%Y%m%d}\n' + '\n'.join(linhas) +
           f'\n</BANKTRANLIST><LEDGERBAL><BALAMT>{saldo:.2f}<DTASOF>{fim:%Y%m%d}</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>\n')
    return txt.encode('utf-8'), saldo


def financeiro_csv(banco, movs):
    """Financeiro da Domínio exportado: o mesmo dinheiro, com a pessoa e o histórico do título."""
    out = ['Data pagamento;Documento;Histórico;Valor']
    for i, (d, b, desc, v, pessoa, hist) in enumerate(m for m in movs if m[1] == banco):
        if desc.startswith('TARIFA') or desc.startswith('RENDIMENTO') or not pessoa:
            continue            # tarifas, rendimentos e o que o cliente não lançou ficam "só no banco"
        out.append(f'{d:%d/%m/%Y};{banco[:2].upper()}{d:%m%d}{i:03d};{pessoa.upper()} - {hist};{brl(v)}')
    return ('\n'.join(out) + '\n').encode('utf-8')


# ------------------------------------------------------------------ balancete (XLSX no leiaute da Domínio)
def balancete_xlsx(ini, fim, finais, abertura):
    import openpyxl
    filhos = {}
    cls_de = {c: cl for c, cl, _ in PLANO}
    for c, cl, d in PLANO:
        pai = '.'.join(cl.split('.')[:-1])
        filhos.setdefault(pai, []).append(cl)
    analit = {cl for c, cl, d in PLANO if cl not in filhos}
    mov = {}
    for c, cl, d in PLANO:
        if cl in analit:
            a = abertura.get(cl, Decimal(0)); f = finais.get(cl, Decimal(0))
            giro = (abs(f - a) * Decimal('0.35') + Decimal(R.randrange(0, 900000)) / 100).quantize(D2) if (f - a) else Decimal(0)
            deb = (max(f - a, Decimal(0)) + giro).quantize(D2); cre = (max(a - f, Decimal(0)) + giro).quantize(D2)
            mov[cl] = (a, deb, cre, f)
    for c, cl, d in sorted(PLANO, key=lambda x: -len(x[1].split('.'))):
        if cl not in analit:
            ks = [mov[k] for k in filhos[cl]]
            mov[cl] = tuple(sum((k[i] for k in ks), Decimal(0)) for i in range(4))
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Balancete'
    ws.append([f'Empresa: {EMPRESA.upper()}']); ws.append([f'C.N.P.J.: {fmt_cnpj(CNPJ)}'])
    ws.append([f'Período: {ini} - {fim}']); ws.append(['BALANCETE'])
    ws.append(['Código', 'Classificação', '', 'Descrição', '', '', '', 'Saldo Anterior', '', 'Débito', '', 'Crédito', '', 'Saldo Atual'])
    for c, cl, d in PLANO:
        a, de, cr, f = mov[cl]
        ws.append([c, cl, '', d, '', '', '', float(a), '', float(de), '', float(cr), '', float(f)])
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


def saldos_balancete(fator=Decimal(1), bancos=None):
    """Saldos finais (positivo = devedor) e de abertura; fecha em zero com lucros acumulados."""
    F = lambda v: (Decimal(v) * fator).quantize(D2)
    fin = {'1.1.1.01': F('4850.00'), '1.1.1.02.001': F('186420.55'), '1.1.1.02.002': F('41275.10'), '1.1.1.03.001': F('132600.00'),
           '1.1.2.01': F('1348200.00'), '1.1.3.01': F('46300.00'), '1.1.3.02': F('38950.00'), '1.1.5.01': F('982400.00'),
           '1.2.1.01': F('428000.00'), '1.2.1.02': F('196000.00'), '1.2.1.03': F('-181300.00'),
           '2.1.1.01': F('-741900.00'), '2.1.2.01': F('-30781.55'), '2.1.2.02': F('-6210.00'), '2.1.2.03': F('3940.00'),   # INSS virado
           '2.1.2.04': F('-48200.00'), '2.1.3.01': F('-61800.00'), '2.1.3.02': F('-4310.00'), '2.1.3.03': F('-19880.00'),
           '2.1.3.04': F('-26400.00'), '2.1.3.05': F('-14250.00'), '2.1.4.01': F('-452300.00'), '2.1.5.01': F('0'),
           '2.3.1.01': F('-1000000.00'),
           '3.1.1': F('-9612400.00'), '3.2.1': F('1153488.00'), '3.2.2': F('62480.60'), '3.2.3': F('288372.00'), '3.2.4': F('96124.00'),
           '3.3.1': F('-31640.00'), '4.1.1': F('5846800.00'), '4.2.1': F('312400.00'), '4.2.2': F('192248.00'), '4.2.3': F('58000.00'),
           '4.3.1': F('612000.00'), '4.3.2': F('214200.00'), '4.3.3': F('76500.00'), '4.3.4': F('33150.00'), '4.3.5': F('6209.10'),
           '4.3.6': F('41800.00'), '4.3.7': F('9850.00'), '4.3.8': F('46800.00'), '4.3.9': F('28800.00'), '4.4.1': F('18400.00'),
           '4.5.1': F('29600.00'), '4.5.2': F('2950.00'), '4.5.3': F('1840.00'), '4.6.1': F('148200.00'), '4.6.2': F('62100.00')}
    if bancos:                                   # o balancete fecha com os extratos (o Saldovera confere)
        fin['1.1.1.02.001'], fin['1.1.1.02.002'] = bancos['aurora'], bancos['atlantico']
        fin['1.1.1.02.003'] = bancos.get('serra', Decimal(0))
    fin['2.3.2.01'] = -sum(fin.values())
    ab = {k: (v * Decimal('0.86')).quantize(D2) for k, v in fin.items() if k[0] in '12' and k != '2.3.2.01'}
    ab['2.3.2.01'] = -sum(ab.values())
    return fin, ab


# ------------------------------------------------------------------ folha (relatório de líquidos)
def folha_csv():
    t = sum(Decimal(v.replace('.', '').replace(',', '.')) for _, v in FUNCIONARIOS)
    return ('Código;Nome;CPF;Líquido\n' + ''.join(f'{i};{n};;{v}\n' for i, (n, v) in enumerate(FUNCIONARIOS, 1)) + f';TOTAL;;{brl(t)}\n').encode()


# ------------------------------------------------------------------ carteira do Controle
EMPRESAS_CARTEIRA = [
    ('Horizonte Alimentos Ltda', 'Lucro Presumido'), ('Vale Verde Agropecuária Ltda', 'Lucro Real'), ('Serra Azul Transportes Ltda', 'Lucro Presumido'),
    ('Clínica Bem Viver Ltda', 'Simples Nacional'), ('Padaria Trigo de Ouro Ltda', 'Simples Nacional'), ('Ótica Visão Clara Ltda', 'Simples Nacional'),
    ('Construtora Pedra Firme Ltda', 'Lucro Real'), ('Auto Peças Rodovia Ltda', 'Simples Nacional'), ('Farmácia Saúde Plena Ltda', 'Simples Nacional'),
    ('Escola Pequeno Saber Ltda', 'Simples Nacional'), ('Metalúrgica Forja Nova Ltda', 'Lucro Real'), ('Laticínios Campo Verde Ltda', 'Lucro Presumido'),
    ('Hotel Mirante do Lago Ltda', 'Lucro Presumido'), ('Pet Shop Amigo Fiel Ltda', 'Simples Nacional'), ('Gráfica Traço Fino Ltda', 'Simples Nacional'),
    ('Comércio de Grãos Planalto Ltda', 'Lucro Real'), ('Studio Fit Academia Ltda', 'Simples Nacional'), ('Restaurante Fogão Mineiro Ltda', 'Simples Nacional'),
    ('Imobiliária Horizonte Ltda', 'Lucro Presumido'), ('Distribuidora Litoral Ltda', 'Lucro Presumido'), ('Odonto Sorriso Ltda', 'Simples Nacional'),
    ('Tecnologia Nuvem Azul Ltda', 'Lucro Presumido'), ('Moinho Santa Clara Ltda', 'Lucro Real'), ('Papelaria Ponto Certo Ltda', 'Simples Nacional'),
    ('Agropecuária Boa Safra Ltda', 'Lucro Real'), ('Cerâmica Terra Viva Ltda', 'Lucro Presumido'), ('Mercado Bom Preço Ltda', 'Simples Nacional'),
    ('Transportes Via Norte Ltda', 'Lucro Presumido'),
]
PESSOAS = [('Rafael Antunes', 'Mariana Lopes'), ('Juliana Prates', 'Mariana Lopes'), ('Patrícia Gomes', 'Thiago Borges'),
           ('Lucas Ferreira', 'Thiago Borges'), ('Camila Rocha', 'Thiago Borges')]   # equipe = supervisora (convenção da carteira)


def carteira_xlsx():
    import openpyxl
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import controle_v198 as C
    wb = openpyxl.load_workbook(io.BytesIO(C.modelo_planilha()))
    ws = wb['Empresas']; ws.delete_rows(1, ws.max_row)
    ws.append(['Período: Set/2026'])
    ws.append(['Empresa', 'CNPJ / CPF', 'Código Domínio', 'Equipe', 'Responsável', 'Grupo', 'Regime', 'Contabilizado até', 'Situação', 'Observação'])
    sits = ['Completa'] * 13 + ['Parcial'] * 7 + ['Não recebido'] * 5 + [''] * 3
    R.shuffle(sits)
    for i, (nome, reg) in enumerate(EMPRESAS_CARTEIRA):
        doc = CNPJ if i == 0 else cnpj_dv(f'{R.randrange(10, 99)}{R.randrange(100000, 999999)}0001')
        resp, eq = PESSOAS[i % len(PESSOAS)]
        cont = '2026-08' if sits[i] == 'Completa' else '2026-07' if sits[i] == 'Parcial' else '2026-06'
        ws.append([nome, fmt_cnpj(doc), str(101 + i), eq, resp, '', reg, cont, 'Completa' if i == 0 else sits[i], ''])
    p = wb.create_sheet('Painel gerencial')
    p.append(['Período: Set/2026']); p.append([]); p.append(['Evolução no ano das empresas filtradas (12 meses)'])
    p.append(['Mês', 'Completa', 'Parcial', 'Não recebido', 'Sem registro'])
    hist = [(9, 8, 6, 5), (11, 8, 5, 4), (12, 9, 4, 3), (12, 9, 5, 2), (14, 8, 4, 2), (15, 8, 3, 2), (16, 7, 3, 2), (17, 7, 3, 1)]
    for m, h in zip(['Jan/2026', 'Fev/2026', 'Mar/2026', 'Abr/2026', 'Mai/2026', 'Jun/2026', 'Jul/2026', 'Ago/2026'], hist):
        p.append([m, *h])
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


# ------------------------------------------------------------------ notas (Acompanhamento de Entradas/Saídas)
def notas(tipo, partes, n):
    out = []
    for i in range(n):
        m = R.choice([7, 8, 9]); d = R.choice(dias_uteis(2026, m))
        out.append({'parte_nome': R.choice(partes).upper(), 'numero': str((4100 if tipo == 'saidas' else 20000) + i),
                    'data': d.isoformat(), 'valor': str(Decimal(R.randrange(150000, 2600000)) / 100), 'cfop': '5102' if tipo == 'saidas' else '1102'})
    return out


def main():
    db_path = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    boot()
    # escritório (marca nos demonstrativos)
    req('POST', '/api/v20/escritorio', {'nome': ESCRITORIO, 'rodape': 'Exemplo Contabilidade · demonstração com dados fictícios', 'mostrar': True})
    logo = Path(__file__).resolve().parents[1] / 'assets' / 'brand' / 'apple-touch-icon.png'
    if logo.exists():
        pass                                     # o escritório fictício fica sem logotipo (só o nome)
    # empresas da tela de entrada
    req('POST', '/api/v4/company/upsert', {'company_id': CID, 'cnpj': CNPJ, 'name': EMPRESA, 'tax_regime': 'Lucro Presumido'})
    for nome, reg in EMPRESAS_CARTEIRA[1:4]:
        d = cnpj_dv(f'{R.randrange(10, 99)}{R.randrange(100000, 999999)}0001')
        req('POST', '/api/v4/company/upsert', {'company_id': 'company_' + d, 'cnpj': d, 'name': nome, 'tax_regime': reg})
    C = f'/api/v3/company/{CID}'; M = f'/api/v11/company/{CID}/motor'
    req('POST', C + '/plan/save', files={'file': ('plano_de_contas.csv', plano_csv())}, fields={'confirm_all': 'true'})
    req('POST', M + '/export-settings', {'dominio_company_code': '101', 'usuario': 'GERENTE', 'controle_cabecalho': 'N0500000117', 'complemento_02': '', 'sequencia': 'continua', 'bom': False})
    b1 = req('POST', C + '/banks', {'name': 'Banco Aurora', 'compe': '901', 'branch': '0001', 'account_number': '12345-6', 'dominio_code': '6'})
    b2 = req('POST', C + '/banks', {'name': 'Banco Atlântico', 'compe': '902', 'branch': '0042', 'account_number': '7890-1', 'dominio_code': '7'})
    req('POST', C + '/banks', {'name': 'Cooperativa Serra', 'compe': '903', 'branch': '0007', 'account_number': '5544-0', 'dominio_code': '93'})
    banks = {b['name']: b['id'] for b in req('GET', C)['banks']}
    req('POST', M + '/params', {'client_mode': 'unica', 'supplier_mode': 'unica', 'client_account': '11', 'supplier_account': '25', 'transit_account': '40'})
    for pat, conta in (('TARIFA', '87'), ('RENDIMENTO APLIC', '55')):
        req('POST', M + '/rules', {'pattern': pat, 'sign': '-' if pat == 'TARIFA' else '+', 'account': conta, 'label': ''})
    # notas da Domínio (clientes e fornecedores) — fictícias
    if db_path:
        db = sqlite3.connect(str(db_path))
        for tipo, partes, n in (('saidas', CLIENTES, 140), ('entradas', FORNECEDORES, 90)):
            ns = notas(tipo, partes, n)
            meta = {'start': '2026-07-01', 'end': '2026-09-30', 'count': n, 'total_geral': str(sum(Decimal(x['valor']) for x in ns)), 'cnpj': CNPJ}
            db.execute('INSERT INTO motor_fiscal_v109 VALUES (?,?,?,?,?,?,?,?)', (uuid.uuid4().hex[:20], CID, tipo, uuid.uuid4().hex * 2,
                       f'Acompanhamento de {"Saídas" if tipo == "saidas" else "Entradas"} 07-09 2026.pdf', json.dumps(meta), json.dumps(ns), '2026-10-02T12:00:00+00:00'))
        db.commit(); db.close()
    # extratos e financeiros de agosto e setembro
    saldo = {'aurora': Decimal('162300.00'), 'atlantico': Decimal('35880.00')}
    ids = {}
    for mes in (8, 9):
        movs = movimentos(2026, mes)
        for banco, nome in (('aurora', 'Banco Aurora'), ('atlantico', 'Banco Atlântico')):
            raw, saldo[banco] = ofx(banco, 2026, mes, movs, saldo[banco])
            fn = f'extrato_{banco}_{mes:02d}_2026.ofx'; (OUT / fn).write_bytes(raw)
            bid = banks[nome]
            p = req('POST', C + '/upload', files={'file': (fn, raw)}, fields={'kind': 'bank', 'bank_id': bid, 'action': 'preview'})
            u = req('POST', C + '/upload', files={'file': (fn, raw)}, fields={'kind': 'bank', 'bank_id': bid, 'confirmed_hash': p['sha256']})
            fr = financeiro_csv(banco, movs); ff = f'financeiro_{banco}_{mes:02d}_2026.csv'; (OUT / ff).write_bytes(fr)
            s = req('POST', f'/api/v4/company/{CID}/sources/finance', files={'file': (ff, fr)}, fields={'confirm_company': 'true', 'bank_id': bid, 'confirm_bank_link': 'true'})
            ids[(mes, banco)] = (u['upload_id'], s['source_id'])
    # conta só com financeiro (o cliente não mandou o extrato): saldos informados, "Prova do arquivo"
    dias = dias_uteis(2026, 9); linhas = ['Data pagamento;Documento;Histórico;Valor']; ini = Decimal('28400.00'); tot = Decimal(0)
    for i in range(14):
        if i % 3:
            pes = R.choice(CLIENTES); v = Decimal(R.randrange(90000, 820000)) / 100; h = f'RECEBIMENTO NF {R.randrange(4100, 4999)}'
        else:
            pes = R.choice(FORNECEDORES); v = -Decimal(R.randrange(60000, 640000)) / 100; h = f'PAGAMENTO NF {R.randrange(20000, 29999)}'
        tot += v; linhas.append(f'{dias[i]:%d/%m/%Y};CS{i:04d};{pes.upper()} - {h};{brl(v)}')
    fr = ('\n'.join(linhas) + '\n').encode(); (OUT / 'financeiro_serra_09_2026.csv').write_bytes(fr)
    s3 = req('POST', f'/api/v4/company/{CID}/sources/finance', files={'file': ('financeiro_serra_09_2026.csv', fr)}, fields={'confirm_company': 'true', 'bank_id': banks['Cooperativa Serra'], 'confirm_bank_link': 'true'})
    saldo['serra'] = ini + tot
    req('POST', f'/api/v17/company/{CID}/financeiro-unico', {'finance_source_id': s3['source_id'], 'saldo_final': {'valor': str(saldo['serra']), 'data': '2026-09-30'}, 'saldo_inicial': str(ini)})
    # folha: líquidos de agosto (pagos no início de setembro; vale também para o próprio mês)
    req('POST', f'/api/v20/company/{CID}/folha', files={'file': ('liquidos_folha_2026-08.csv', folha_csv())}, fields={'tipo': 'salario', 'competencia': '2026-08'})
    req('POST', f'/api/v20/company/{CID}/folha/contas', {'contas': {'salario': '27'}})
    # agosto todo aprovado (vira memória); setembro parcialmente
    def aprovar(mes, banco, filtro):
        up, fin = ids[(mes, banco)]
        j = req('GET', f'{M}/lancamentos?bank_upload_id={up}&finance_source_id={fin}')
        contas_manuais = {'ENERGIA': '74', 'CONECTA': '75', 'IMOBILIARIA': '73', 'DARF': '33', 'FGTS': '28', 'ICMS': '32', 'PARCELA EMPRESTIMO': '38',
                          'JUROS EMPRESTIMO': '86', 'HONORARIOS': '79', 'AUTO POSTO': '76'}
        itens = []
        for s in j['items']:
            if s['decision']['status'] == 'APROVADO' or s.get('fora_do_banco') or not filtro(s):
                continue
            contra = s.get('contra') or next((c for k, c in contas_manuais.items() if k in s['description'].upper()), '')
            if contra:
                itens.append({'bank_row': s['bank_row'], 'contra': contra})
        for k in range(0, len(itens), 200):
            req('POST', f'{M}/decision', {'action': 'APROVAR', 'items': itens[k:k + 200], 'bank_upload_id': up, 'finance_source_id': fin})
        return len(itens)
    for banco in ('aurora', 'atlantico'):
        print('agosto', banco, aprovar(8, banco, lambda s: s['layer'] != 'FOLHA'))   # salários ficam com a folha
    # setembro: aprova clientes e transferências; o resto fica para o vídeo
    for banco in ('aurora', 'atlantico'):
        print('setembro', banco, aprovar(9, banco, lambda s: s['layer'] in ('CLIENTE', 'TRANSFERENCIA') and R.random() < .7))
    # balancetes (jan–set de 2026 e de 2025, para comparar)
    fin, ab = saldos_balancete()
    for ini, fim, fator in (('01/01/2025', '30/09/2025', Decimal('0.88')), ('01/01/2026', '30/09/2026', Decimal(1))):
        f2, a2 = saldos_balancete(fator, saldo if fator == 1 else None)
        raw = balancete_xlsx(ini, fim, f2, a2)
        fn = f'balancete_{fim[-4:]}_jan_set.xlsx'; (OUT / fn).write_bytes(raw)
        r = req('POST', f'/api/v5/company/{CID}/audit', files={'file': (fn, raw)})
        print('balancete', fim, r['metadata'].get('count'), (r.get('ratios') or {}).get('status', 'ok'))
    # Controle de documentos: carteira fictícia
    raw = carteira_xlsx(); (OUT / 'carteira_ficticia_2026-09.xlsx').write_bytes(raw)
    r = req('POST', '/api/v20/controle/importar', files={'file': ('carteira_ficticia_2026-09.xlsx', raw)}, fields={'aplicar': '1', 'por': 'Mariana Lopes'})
    print('carteira', str(r)[:200])
    (OUT / 'plano_de_contas.csv').write_bytes(plano_csv()); (OUT / 'liquidos_folha_2026-08.csv').write_bytes(folha_csv())
    print('empresa', CID)


if __name__ == '__main__':
    main()
