"""v3.0.76 — Saldovera Auditor: ambiente próprio de auditoria (/auditor).

Acesso: permissão individual "auditor_acesso" (tabela aud_acessos). Na primeira vez, é concedida só ao ÚNICO
administrador ativo do Saldovera; depois, um usuário com acesso ao Auditor e papel admin concede ou retira de outros.
Toda rota, página, arquivo, download e exportação que começa com /auditor, /api/auditor ou /assets/auditor passa pelo
portão (middleware do server.py) e, de novo, pela dependência de cada rota. Quem não tem acesso recebe 404 (o ambiente
nem aparece).

Dados: o trabalho de auditoria NÃO lê os dados do Saldovera ao vivo. O administrador escolhe cliente, período e fontes
(balancete, razão, extratos, financeiro); o Auditor guarda uma cópia congelada (aud_fontes) com origem, id, hash e data
da versão. Quando a origem muda (nova importação do mesmo período), o trabalho mostra "nova versão disponível" e só
atualiza se o administrador mandar: a versão anterior fica guardada, e os papéis que a usaram continuam apontando para ela.
Tudo que muda no Auditor fica em aud_historico (quem, quando, antes, depois). Nada aqui altera dados do Saldovera.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import secrets
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

router = APIRouter()
RAIZ = Path(__file__).resolve().parent
PREFIXOS = ('/auditor', '/api/auditor', '/assets/auditor')
Z = Decimal('0')

STATUS_PAPEL = ['NÃO INICIADO', 'EM ANDAMENTO', 'A REVISAR', 'PONTO DE REVISÃO', 'CONCLUÍDO']
STATUS_SOLIC = ['PENDENTE', 'PARC. RECEBIDA', 'EM ANÁLISE', 'NÃO CONFORME', 'OK', 'N/A']
TIPOS_ACHADO = ['Ajuste proposto', 'Reclassificação', 'Deficiência de controle', 'Divulgação', 'Outro']

# Programa padrão: o índice do "Controle de áreas e cronograma" do escritório (fase, código, execução, tipo)
F1, F2, F3, F4 = '1- Planejamento', '2 - Plano de auditoria', '3 - Execução', '4 - Encerramento'
GRUPO_FASE = {F1: 'Escopo', F2: 'Plano', F3: 'Obtenção de evidência de auditoria', F4: 'Encerramento dos trabalhos e revisão'}
PROGRAMA = [
    (F1, '00.00', 'Controle de áreas', 'controle'), (F1, '1.01', 'Estatuto / contrato social', ''),
    (F1, '1.02', 'Certificações e registros', ''), (F1, '1.03', 'Materialidade', 'materialidade'),
    (F1, '1.04', 'Check-list de aceitação e independência', ''), (F1, '1.05', 'Memorando de avaliação de riscos', ''),
    (F1, '1.06', 'Cartas de representação de bancos, advogados e atas', ''), (F1, '1.07', 'Lista de solicitações', 'solicitacoes'),
    (F1, '1.08', 'Memorando da Administração', ''), (F1, '1.09', 'Declaração de independência', ''),
    (F2, '2.01', 'Análise balancete x SPED', ''), (F2, '2.02', 'BT, FSA, DFs e NEs', ''),
    (F3, 'A.01', 'Conciliação de bancos - cruzar saldo com extrato', 'bancos'),
    (F3, 'C.01', 'Contas a receber - débito x receita, crédito x recebimentos e recebimento subsequente', 'lead'),
    (F3, 'AA.01', 'Fornecedores - composição do saldo a pagar e pagamento subsequente', 'lead'),
    (F3, 'CC.01', 'Salários e encargos a pagar e pagamento subsequente', 'lead'),
    (F3, 'DD.01', 'Parcelamentos - saldo junto ao e-CAC e pagamentos posteriores', 'lead'),
    (F3, 'FF.01', 'Resumo de contingências', ''), (F3, 'NN.01', 'Resumo dos atos societários', ''),
    (F3, '10.1', 'LEAD — Receitas', 'lead'), (F3, '10.3', 'Voucher da receita', ''),
    (F3, '20.1', 'LEAD — Custos', 'lead'), (F3, '20.03', 'Voucher do custo', ''),
    (F3, '50.1', 'LEAD — Despesas gerais e Adm', 'lead'), (F3, '50.2', 'Resumo dos serviços prestados por terceiros', ''),
    (F3, '50.03', 'Voucher Serviços de terceiros', ''), (F3, '50.04', 'Voucher Outras despesas operacionais', ''),
    (F3, '60.1', 'LEAD — Despesas com pessoal', 'lead'), (F3, '60.03', 'Revisão da folha e encargos', ''),
    (F4, 'I.01', 'Carta de representação da Administração', ''), (F4, 'I.02', 'Eventos subsequentes assinado', ''),
    (F4, 'I.03', 'Sumário de erros - SAD', 'sad'), (F4, 'I.04', 'Relatório e DFs', ''), (F4, 'I.05', 'CCI', 'cci'),
]
# Lista de solicitações no formato do escritório: grupo (1, 2…) e itens (1.1, 1.2…)
SOLICITACOES_MODELO = [
    ('Geral', ['Alterações contratuais e atas', 'Estatuto / contrato social', 'Memorando da Administração assinado',
               'Check-list de Eventos Subsequentes assinado', 'Certificações e registros', 'Carta de representação de atas']),
    ('Banco conta movimento', ['Extratos bancários de todo o período, de cada conta do balancete']),
    ('Aplicações Financeiras', ['Extratos de aplicação de todo o período, de cada aplicação do balancete']),
    ('Contas a receber', ['Relatório financeiro por cliente, nota fiscal, data de emissão e data de vencimento com posição na data-base',
                          'Planilha de controle do PDD com o critério adotado para provisão, se aplicável']),
    ('Bloqueios Judiciais', ['Composição dos bloqueios judiciais, por conta bancária, valor e data', 'Extratos que comprovam os bloqueios']),
    ('Folha de pagamento e diversos', ['Relatório de adiantamento de férias com posição acumulada na data-base',
                                       'Relatório de adiantamento de salários com posição acumulada na data-base',
                                       'Relatório de salários a pagar com posição na data-base (pagos no exercício seguinte)',
                                       'Composição do INSS e FGTS a recolher na data-base',
                                       'Guias e comprovantes de pagamento de INSS e FGTS das duas últimas competências']),
    ('Fornecedores', ['Relatório financeiro por fornecedor, NF, emissão e vencimento com posição em aberto na data-base',
                      'Relação de todos os pagamentos realizados nos três meses seguintes à data-base']),
    ('Parcelamentos', ['Extrato do e-CAC dos pagamentos realizados no exercício e no seguinte',
                       'Extrato do e-CAC compondo as pendências de pagamento na presente data']),
    ('Receitas', ['Composição das receitas por origem (cliente/doador), data e valor de todo o exercício',
                  'Contratos, convênios e termos que suportam as receitas']),
    ('SELEÇÃO DOCUMENTAL', ['NF e comprovante de pagamento/recebimento dos itens selecionados (vouchers)']),
]


def sub_pasta(codigo):
    """Subpasta de "03. Obtenção de evidências" pelo código: A–D Ativo; AA–NN Passivo e PL; 10–70 Resultado."""
    c = str(codigo).split('.')[0]
    if c.isdigit():
        return 'Resultado'
    return 'Ativo' if len(c) == 1 else 'Passivo e PL'


# Faixas de materialidade por referencial (as do papel 1.03 do escritório)
REFERENCIAIS = {
    'lair': ('LAIR (lucro antes do IR)', Decimal('0.03'), Decimal('0.10')),
    'receita_liquida': ('Receita líquida', Decimal('0.005'), Decimal('0.03')),
    'ativo_total': ('Ativo total', Decimal('0.01'), Decimal('0.02')),
    'pl': ('Patrimônio líquido', Decimal('0.02'), Decimal('0.05')),
    'receita_bruta': ('Receita bruta (sem fins lucrativos)', Decimal('0.005'), Decimal('0.02')),
    'despesas': ('Despesas (sem fins lucrativos)', Decimal('0.005'), Decimal('0.03')),
}


# ------------------------------------------------------------------ banco

def _db():
    from hub_api import _db as abre
    return abre()


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _id():
    return secrets.token_urlsafe(9)


def _schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS aud_acessos (usuario_id TEXT PRIMARY KEY, concedido_por TEXT, em TEXT);
    CREATE TABLE IF NOT EXISTS aud_config (chave TEXT PRIMARY KEY, valor TEXT);
    CREATE TABLE IF NOT EXISTS aud_trabalhos (id TEXT PRIMARY KEY, company_id TEXT, cliente TEXT, cnpj TEXT, data_base TEXT,
        data_base_anterior TEXT, status TEXT, criado_por TEXT, criado_em TEXT, dados_json TEXT DEFAULT '{}');
    CREATE TABLE IF NOT EXISTS aud_fontes (id TEXT PRIMARY KEY, trabalho_id TEXT, tipo TEXT, origem_tabela TEXT, origem_id TEXT,
        chave TEXT, rotulo TEXT, arquivo TEXT, sha256 TEXT, versao_origem TEXT, versao INTEGER, ativa INTEGER,
        capturado_por TEXT, capturado_em TEXT, dados_json TEXT);
    CREATE TABLE IF NOT EXISTS aud_papeis (id TEXT PRIMARY KEY, trabalho_id TEXT, area TEXT, codigo TEXT, nome TEXT, tipo TEXT,
        status TEXT, responsavel TEXT, config_json TEXT DEFAULT '{}', resultado_json TEXT DEFAULT '{}', fontes_json TEXT DEFAULT '[]',
        versao INTEGER DEFAULT 1, preparado_por TEXT, preparado_em TEXT, revisado_por TEXT, revisado_em TEXT, obs TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS aud_papeis_versoes (papel_id TEXT, versao INTEGER, resultado_json TEXT, fontes_json TEXT, em TEXT, por TEXT,
        PRIMARY KEY(papel_id, versao));
    CREATE TABLE IF NOT EXISTS aud_solicitacoes (id TEXT PRIMARY KEY, trabalho_id TEXT, item INTEGER, descricao TEXT, solicitada_em TEXT,
        entregue_em TEXT, responsavel TEXT, status TEXT, obs TEXT);
    CREATE TABLE IF NOT EXISTS aud_achados (id TEXT PRIMARY KEY, trabalho_id TEXT, papel_id TEXT, tipo TEXT, titulo TEXT, descricao TEXT,
        valor TEXT, conta TEXT, recomendacao TEXT, status TEXT, criado_por TEXT, criado_em TEXT);
    CREATE TABLE IF NOT EXISTS aud_documentos (id TEXT PRIMARY KEY, trabalho_id TEXT, papel_id TEXT, nome TEXT, arquivo TEXT, sha256 TEXT,
        bytes INTEGER, enviado_por TEXT, em TEXT);
    CREATE TABLE IF NOT EXISTS aud_revisoes (id TEXT PRIMARY KEY, trabalho_id TEXT, papel_id TEXT, texto TEXT, autor TEXT, em TEXT,
        resposta TEXT, resolvido_por TEXT, resolvido_em TEXT);
    CREATE TABLE IF NOT EXISTS aud_historico (id INTEGER PRIMARY KEY AUTOINCREMENT, trabalho_id TEXT, entidade TEXT, entidade_id TEXT,
        acao TEXT, antes_json TEXT, depois_json TEXT, usuario TEXT, em TEXT);
    ''')
    _semente(db)


def _semente(db):
    """Primeira vez: auditor_acesso só para o único administrador ativo. Não repete (retirar o acesso não o devolve)."""
    if db.execute("SELECT 1 FROM aud_config WHERE chave='semente'").fetchone():
        return
    try:
        adm = db.execute("SELECT id, email FROM usuarios_v210 WHERE papel='admin' AND ativo=1").fetchall()
    except Exception:
        adm = []
    if len(adm) == 1:
        db.execute('INSERT OR IGNORE INTO aud_acessos VALUES (?,?,?)', (adm[0][0], 'semente', _agora()))
        _hist(db, '', 'acesso', adm[0][0], 'conceder', None, {'email': adm[0][1], 'motivo': 'único administrador ativo'}, 'sistema')
    db.execute("INSERT INTO aud_config VALUES ('semente', ?)", (json.dumps({'em': _agora(), 'admins': len(adm)}),))


def _hist(db, tid, ent, eid, acao, antes, depois, usuario):
    db.execute('INSERT INTO aud_historico (trabalho_id, entidade, entidade_id, acao, antes_json, depois_json, usuario, em) VALUES (?,?,?,?,?,?,?,?)',
               (tid, ent, eid, acao, json.dumps(antes, ensure_ascii=False, default=str) if antes is not None else None,
                json.dumps(depois, ensure_ascii=False, default=str) if depois is not None else None, usuario, _agora()))


# ------------------------------------------------------------------ acesso

def e_rota_auditor(path: str) -> bool:
    return path == '/auditor' or any(path.startswith(p + '/') or path.startswith(p + '.') for p in PREFIXOS) or path.startswith('/assets/auditor')


def _usuario(req: Request):
    import usuarios_v210 as SV
    if not SV.servidor():
        return {'id': 'local', 'email': 'local', 'nome': 'Este computador', 'papel': 'admin'}
    return SV.usuario_da_sessao(req)


def tem_acesso(req: Request):
    """Usuário com auditor_acesso, ou None. Modo local (só este computador) = o dono da máquina."""
    u = _usuario(req)
    if not u:
        return None
    if u['id'] == 'local':
        return u
    with _db() as db:
        _schema(db)
        ok = db.execute('SELECT 1 FROM aud_acessos a JOIN usuarios_v210 u ON u.id=a.usuario_id WHERE a.usuario_id=? AND u.ativo=1',
                        (u['id'],)).fetchone()
    return u if ok else None


def portao(req: Request):
    """Chamado pelo middleware do server.py antes de qualquer outra coisa: sem acesso = 404 (o ambiente não existe).
    Sem sessão numa página/API, segue o fluxo normal (tela Entrar / 401); arquivo estático sem sessão = 404."""
    if tem_acesso(req):
        return None
    if not _usuario(req) and not req.url.path.startswith('/assets/'):
        return None
    if req.url.path.startswith('/api/'):
        return JSONResponse({'detail': 'Não encontrado'}, status_code=404, headers={'Cache-Control': 'no-store'})
    return Response('Não encontrado', status_code=404, media_type='text/plain', headers={'Cache-Control': 'no-store'})


def _exige(req: Request, gravar=False):
    """Segunda trava, em cada rota: sessão (com CSRF quando grava) + auditor_acesso."""
    import usuarios_v210 as SV
    SV.exige(req)                      # sessão válida; nas mudanças (POST) também o CSRF
    u = tem_acesso(req)
    if not u:
        raise HTTPException(404, 'Não encontrado')
    return u


def _quem(u):
    return u.get('email') or u.get('nome') or u.get('id')


# ------------------------------------------------------------------ util

def _d(x):
    """Aceita 1234.56, 1.234,56 e 1234,56."""
    if x in (None, ''):
        return Z
    s = str(x).strip().replace(' ', '')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return Decimal(s)
    except InvalidOperation:
        return Z


def _iso(br):
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', str(br or ''))
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else str(br or '')


def _trab(db, tid):
    r = db.execute('SELECT id, company_id, cliente, cnpj, data_base, data_base_anterior, status, criado_por, criado_em, dados_json '
                   'FROM aud_trabalhos WHERE id=?', (tid,)).fetchone()
    if not r:
        raise HTTPException(404, 'Trabalho não encontrado')
    return dict(zip(('id', 'company_id', 'cliente', 'cnpj', 'data_base', 'data_base_anterior', 'status', 'criado_por', 'criado_em', 'dados'),
                    r[:9] + (json.loads(r[9] or '{}'),)))


# ------------------------------------------------------------------ fontes do Saldovera

def fontes_disponiveis(db, cid):
    """O que o Saldovera tem desta empresa e pode ser aproveitado (só leitura): balancetes, razões, extratos, financeiros."""
    out = []
    for i, fn, sha, criado, rj in db.execute("SELECT id, filename, sha256, created_at, result_json FROM analysis_v1 WHERE company_id=? AND kind='balancete'", (cid,)):
        m = (json.loads(rj or '{}').get('metadata') or {})
        ini, fim = _iso(m.get('start')), _iso(m.get('end'))
        out.append({'tipo': 'balancete', 'origem_tabela': 'analysis_v1', 'origem_id': i, 'chave': f'balancete|{fim}', 'arquivo': fn,
                    'sha256': sha, 'versao_origem': criado, 'rotulo': f'Balancete {m.get("start")} a {m.get("end")}', 'inicio': ini, 'fim': fim})
    contas = {}
    for conta, nome, ini, fim, sha, fn, em in db.execute('SELECT conta, nome, inicio, fim, sha256, filename, imported_at FROM razao_v14_contas WHERE company_id=?', (cid,)):
        contas.setdefault((ini, fim), []).append((conta, nome, sha, fn, em))
    for (ini, fim), ls in contas.items():
        sha = hashlib.sha256(''.join(sorted(x[2] or '' for x in ls)).encode()).hexdigest()
        out.append({'tipo': 'razao', 'origem_tabela': 'razao_v14_contas', 'origem_id': f'{ini}|{fim}', 'chave': f'razao|{_iso(fim)}',
                    'arquivo': f'{len(ls)} contas', 'sha256': sha, 'versao_origem': max(x[4] or '' for x in ls),
                    'rotulo': f'Razão {ini} a {fim} ({len(ls)} contas)', 'inicio': _iso(ini), 'fim': _iso(fim)})
    bancos = {b[0]: b for b in db.execute('SELECT id, name, account_number, dominio_code FROM bank_accounts WHERE company_id=?', (cid,))}
    for i, fn, sha, em, mj in db.execute("SELECT id, filename, sha256, imported_at, metadata_json FROM uploads WHERE company_id=? AND kind='bank'", (cid,)):
        m = json.loads(mj or '{}')
        b = bancos.get(m.get('bank_id')) or (None, m.get('bank_detected') or 'Conta', m.get('account') or '', '')
        out.append({'tipo': 'extrato', 'origem_tabela': 'uploads', 'origem_id': i, 'chave': f'extrato|{m.get("bank_id") or i}|{m.get("end")}',
                    'arquivo': fn, 'sha256': sha, 'versao_origem': em, 'rotulo': f'Extrato {b[1]} {b[2]} · {m.get("start")} a {m.get("end")}',
                    'inicio': m.get('start'), 'fim': m.get('end')})
    for i, fn, sha, em, mj in db.execute("SELECT id, filename, sha256, imported_at, metadata_json FROM v08_sources WHERE company_id=? AND kind='finance'", (cid,)):
        m = json.loads(mj or '{}')
        out.append({'tipo': 'financeiro', 'origem_tabela': 'v08_sources', 'origem_id': i, 'chave': f'financeiro|{m.get("bank_id") or i}|{m.get("end")}',
                    'arquivo': fn, 'sha256': sha, 'versao_origem': em, 'rotulo': f'Financeiro {fn} · {m.get("start")} a {m.get("end")}',
                    'inicio': m.get('start'), 'fim': m.get('end')})
    out.sort(key=lambda f: (f['tipo'], str(f.get('fim') or ''), f['versao_origem'] or ''), reverse=True)
    return out


def _congelar(db, cid, f):
    """Cópia dos dados da origem no momento da captura (a evidência não muda quando o Saldovera muda)."""
    if f['tipo'] == 'balancete':
        d = json.loads(db.execute('SELECT result_json FROM analysis_v1 WHERE id=?', (f['origem_id'],)).fetchone()[0])
        cols = ('codigo', 'classificacao', 'descricao', 'saldo_anterior_relatorio', 'debito', 'credito', 'saldo_atual', 'analitica')
        return {'metadata': d.get('metadata') or {}, 'linhas': [{k: r.get(k) for k in cols} for r in d.get('rows') or []]}
    if f['tipo'] == 'razao':
        ini, fim = f['origem_id'].split('|', 1)
        cols = ('conta', 'classificacao', 'nome', 'saldo_anterior', 'total_debito', 'total_credito', 'saldo_final', 'lancamentos_json')
        ls = [dict(zip(cols, r)) for r in db.execute('SELECT conta, classificacao, nome, saldo_anterior, total_debito, total_credito, saldo_final, '
                                                       'lancamentos_json FROM razao_v14_contas WHERE company_id=? AND inicio=? AND fim=?', (cid, ini, fim))]
        for x in ls:
            x['lancamentos'] = json.loads(x.pop('lancamentos_json') or '[]')
        return {'contas': ls}
    if f['tipo'] == 'extrato':
        mj = db.execute('SELECT metadata_json FROM uploads WHERE id=?', (f['origem_id'],)).fetchone()[0]
        rows = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, f['origem_id'])).fetchone()
        return {'metadata': json.loads(mj or '{}'), 'linhas': json.loads(rows[0]) if rows else []}
    r = db.execute('SELECT metadata_json, rows_json FROM v08_sources WHERE id=?', (f['origem_id'],)).fetchone()
    return {'metadata': json.loads(r[0] or '{}'), 'linhas': json.loads(r[1] or '[]')}


def _fontes_trab(db, tid, todas=False):
    q = 'SELECT id, tipo, origem_tabela, origem_id, chave, rotulo, arquivo, sha256, versao_origem, versao, ativa, capturado_por, capturado_em FROM aud_fontes WHERE trabalho_id=?'
    cols = ('id', 'tipo', 'origem_tabela', 'origem_id', 'chave', 'rotulo', 'arquivo', 'sha256', 'versao_origem', 'versao', 'ativa', 'capturado_por', 'capturado_em')
    return [dict(zip(cols, r)) for r in db.execute(q + ('' if todas else ' AND ativa=1') + ' ORDER BY tipo, chave, versao', (tid,))]


def novas_versoes(db, t):
    """Fonte ativa cuja origem tem versão mais nova (mesma chave, outro hash, importada depois)."""
    disp = fontes_disponiveis(db, t['company_id'])
    out = []
    for f in _fontes_trab(db, t['id']):
        nova = [d for d in disp if d['chave'] == f['chave'] and d['sha256'] != f['sha256'] and (d['versao_origem'] or '') > (f['versao_origem'] or '')]
        if nova:
            n = max(nova, key=lambda d: d['versao_origem'] or '')
            out.append({'fonte_id': f['id'], 'rotulo': f['rotulo'], 'versao_atual': f['versao'], 'origem_nova': n})
    return out


# ------------------------------------------------------------------ papéis automáticos

def _balancete(db, tid, fonte_id=None, fim=None):
    fs = [f for f in _fontes_trab(db, tid) if f['tipo'] == 'balancete' and (not fonte_id or f['id'] == fonte_id)]
    if fim:
        fs = [f for f in fs if f['chave'].endswith(fim)] or fs
    if not fs:
        return None, None
    f = sorted(fs, key=lambda f: f['chave'], reverse=True)[0]
    d = json.loads(db.execute('SELECT dados_json FROM aud_fontes WHERE id=?', (f['id'],)).fetchone()[0])
    return f, d


def gerar_lead(db, t, cfg):
    """LEAD: contas do balancete com a classificação nos prefixos escolhidos; atual × anterior, variação, % e o que passa
    do erro tolerável (CT) e da materialidade de execução (PM)."""
    prefixos = [p.strip() for p in cfg.get('prefixos') or [] if p.strip()]
    if not prefixos:
        raise HTTPException(422, 'Informe os prefixos de classificação das contas desta LEAD (ex.: 4.2.10)')
    fa, a = _balancete(db, t['id'], cfg.get('fonte_atual'), t['data_base'])
    if not a:
        raise HTTPException(422, 'Aproveite um balancete do Saldovera neste trabalho (Fontes) antes de gerar a LEAD')
    fb, b = _balancete(db, t['id'], cfg.get('fonte_anterior'), t.get('data_base_anterior')) if t.get('data_base_anterior') else (None, None)
    if fb and fb['id'] == fa['id']:
        fb, b = None, None
    ant = {r['classificacao']: _d(r['saldo_atual']) for r in (b or {}).get('linhas', [])}
    mat = (t['dados'].get('materialidade') or {})
    pm, ct = _d(mat.get('pm')), _d(mat.get('ct'))
    linhas, tot_a, tot_b = [], Z, Z
    for r in a['linhas']:
        cl = str(r.get('classificacao') or '')
        if (r.get('analitica') or 'SIM') != 'SIM' or not any(cl == p or cl.startswith(p + '.') for p in prefixos):
            continue
        va, vb = _d(r.get('saldo_atual')), ant.get(cl, Z)
        var = va - vb
        pct = (var / vb * 100).quantize(Decimal('0.1')) if vb else None
        alerta = 'acima da PM' if pm and abs(var) >= pm else 'acima do CT' if ct and abs(var) >= ct else ''
        linhas.append({'classificacao': cl, 'codigo': r.get('codigo'), 'descricao': r.get('descricao'), 'atual': str(va), 'anterior': str(vb),
                       'variacao': str(var), 'pct': str(pct) if pct is not None else '', 'alerta': alerta})
        tot_a += va; tot_b += vb
    nomes = {str(r.get('classificacao')): r.get('descricao') for r in a['linhas'] if str(r.get('classificacao')) in prefixos}
    return {'linhas': linhas, 'grupos': nomes, 'total_atual': str(tot_a), 'total_anterior': str(tot_b), 'total_variacao': str(tot_a - tot_b),
            'com_alerta': sum(1 for x in linhas if x['alerta']), 'pm': str(pm), 'ct': str(ct)}, [x['id'] for x in (fa, fb) if x]


def gerar_bancos(db, t, cfg):
    """A.01: saldo do balancete × saldo final do extrato, por conta bancária (pela conta contábil cadastrada no Saldovera)."""
    fa, a = _balancete(db, t['id'], cfg.get('fonte_atual'), t['data_base'])
    if not a:
        raise HTTPException(422, 'Aproveite o balancete da data-base neste trabalho (Fontes) antes de gerar a conciliação')
    por_codigo = {str(r.get('codigo')): r for r in a['linhas']}
    bancos = {b[0]: b for b in db.execute('SELECT id, name, account_number, dominio_code FROM bank_accounts WHERE company_id=?', (t['company_id'],))}
    linhas, usadas = [], [fa['id']]
    for f in _fontes_trab(db, t['id']):
        if f['tipo'] != 'extrato':
            continue
        d = json.loads(db.execute('SELECT dados_json FROM aud_fontes WHERE id=?', (f['id'],)).fetchone()[0])
        m = d.get('metadata') or {}
        b = bancos.get(m.get('bank_id'))
        cod = str(b[3]) if b and b[3] else ''
        r = por_codigo.get(cod)
        sb = _d(r.get('saldo_atual')) if r else None
        se = _d(m.get('saldo_final') or m.get('closingBalance'))
        dif = (sb - se) if sb is not None else None
        linhas.append({'conta': cod, 'classificacao': (r or {}).get('classificacao', ''), 'descricao': (r or {}).get('descricao') or (b[1] if b else ''),
                       'banco': f'{b[1]} {b[2]}' if b else f['rotulo'], 'saldo_balancete': str(sb) if sb is not None else '',
                       'saldo_extrato': str(se), 'extrato_fim': m.get('end'), 'diferenca': str(dif) if dif is not None else '',
                       'situacao': 'sem conta contábil' if r is None else 'confere' if dif == 0 else 'diverge', 'fonte_extrato': f['id']})
        usadas.append(f['id'])
    if not linhas:
        raise HTTPException(422, 'Aproveite os extratos da data-base neste trabalho (Fontes) antes de gerar a conciliação')
    return {'linhas': linhas, 'divergencias': sum(1 for x in linhas if x['situacao'] != 'confere')}, usadas


def calcular_materialidade(cfg):
    ref = REFERENCIAIS.get(cfg.get('referencial'))
    if not ref:
        raise HTTPException(422, 'Escolha o referencial da materialidade')
    valor = _d(cfg.get('valor'))
    if valor <= 0:
        raise HTTPException(422, 'Informe o valor do referencial')
    nome, lo, hi = ref
    passo = (hi - lo) / 3
    sugerido = {'Alto': lo + passo, 'Médio': lo + 2 * passo, 'Baixo': hi}.get(cfg.get('risco') or 'Alto', lo + passo)
    pct = _d(cfg.get('percentual')) / 100 if cfg.get('percentual') not in (None, '') else sugerido
    if not (lo <= pct <= hi):
        raise HTTPException(422, f'Percentual fora da faixa do referencial ({lo * 100}% a {hi * 100}%)')
    pm_pct, ct_pct = _d(cfg.get('pm_pct') or 70) / 100, _d(cfg.get('ct_pct') or 5) / 100
    mg = (valor * pct).quantize(Decimal('0.01'))
    return {'referencial': nome, 'valor': str(valor), 'faixa': [str(lo * 100), str(hi * 100)], 'percentual': str((pct * 100).quantize(Decimal('0.001'))),
            'sugerido': str((sugerido * 100).quantize(Decimal('0.001'))), 'risco': cfg.get('risco') or 'Alto',
            'mg': str(mg), 'pm': str((mg * pm_pct).quantize(Decimal('0.01'))), 'ct': str((mg * ct_pct).quantize(Decimal('0.01'))),
            'pm_pct': str(pm_pct * 100), 'ct_pct': str(ct_pct * 100)}


# ------------------------------------------------------------------ rotas: página e acesso

@router.get('/auditor')
def pagina(req: Request):
    _exige(req)
    return FileResponse(RAIZ / 'auditor.html', headers={'Cache-Control': 'no-store'})


@router.get('/api/auditor/acesso')
def acesso(req: Request):
    u = _exige(req)
    import usuarios_v210 as SV
    return {'ok': True, 'usuario': _quem(u), 'pode_conceder': u.get('papel') == 'admin', 'servidor': SV.servidor()}


@router.get('/api/auditor/acessos')
def acessos(req: Request):
    u = _exige(req)
    if u.get('papel') != 'admin':
        raise HTTPException(403, 'Só administrador')
    with _db() as db:
        _schema(db)
        try:
            us = db.execute('SELECT u.id, u.email, u.nome, u.papel, u.ativo, a.em, a.concedido_por FROM usuarios_v210 u LEFT JOIN aud_acessos a ON a.usuario_id=u.id ORDER BY u.nome').fetchall()
        except Exception:
            us = []
    return {'usuarios': [{'id': r[0], 'email': r[1], 'nome': r[2], 'papel': r[3], 'ativo': bool(r[4]), 'auditor_acesso': bool(r[5]),
                          'desde': r[5], 'por': r[6]} for r in us]}


@router.post('/api/auditor/acessos/{usuario_id}')
async def conceder(usuario_id: str, req: Request):
    """Concede ou retira auditor_acesso de UM usuário (só administrador que já tem acesso ao Auditor)."""
    u = _exige(req, True)
    if u.get('papel') != 'admin':
        raise HTTPException(403, 'Só administrador')
    o = await req.json()
    with _db() as db:
        _schema(db)
        # v3.0.155: no modo local a tabela de usuários pode não existir ainda (era erro 500)
        tem_tab = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usuarios_v210'").fetchone()
        if not tem_tab or not db.execute('SELECT 1 FROM usuarios_v210 WHERE id=?', (usuario_id,)).fetchone():
            raise HTTPException(404, 'Usuário não encontrado')
        if o.get('conceder'):
            db.execute('INSERT OR REPLACE INTO aud_acessos VALUES (?,?,?)', (usuario_id, _quem(u), _agora()))
        else:
            if usuario_id == u['id']:
                raise HTTPException(409, 'Você não pode retirar o próprio acesso')
            db.execute('DELETE FROM aud_acessos WHERE usuario_id=?', (usuario_id,))
        _hist(db, '', 'acesso', usuario_id, 'conceder' if o.get('conceder') else 'retirar', None, None, _quem(u))
    return {'ok': True}


# ------------------------------------------------------------------ trabalhos

@router.get('/api/auditor/clientes')
def clientes(req: Request):
    _exige(req)
    with _db() as db:
        rs = db.execute('SELECT company_id, name, cnpj FROM companies ORDER BY name').fetchall()
    return {'clientes': [{'id': r[0], 'nome': r[1], 'cnpj': r[2]} for r in rs]}


@router.get('/api/auditor/clientes/{cid}/fontes')
def fontes_cliente(cid: str, req: Request):
    _exige(req)
    with _db() as db:
        return {'fontes': [{k: v for k, v in f.items()} for f in fontes_disponiveis(db, cid)]}


@router.get('/api/auditor/trabalhos')
def trabalhos(req: Request):
    _exige(req)
    with _db() as db:
        _schema(db)
        out = []
        for (tid,) in db.execute('SELECT id FROM aud_trabalhos ORDER BY criado_em DESC').fetchall():
            t = _trab(db, tid)
            st = dict(db.execute('SELECT status, COUNT(*) FROM aud_papeis WHERE trabalho_id=? GROUP BY status', (tid,)).fetchall())
            t.update(papeis=st, total_papeis=sum(st.values()),
                     solicitacoes_pendentes=db.execute("SELECT COUNT(*) FROM aud_solicitacoes WHERE trabalho_id=? AND status IN ('PENDENTE','PARC. RECEBIDA','NÃO CONFORME')", (tid,)).fetchone()[0],
                     achados=db.execute('SELECT COUNT(*) FROM aud_achados WHERE trabalho_id=?', (tid,)).fetchone()[0],
                     pontos_abertos=db.execute('SELECT COUNT(*) FROM aud_revisoes WHERE trabalho_id=? AND resolvido_em IS NULL', (tid,)).fetchone()[0],
                     novas_versoes=len(novas_versoes(db, t)))
            out.append(t)
    return {'trabalhos': out}


@router.post('/api/auditor/trabalhos')
async def criar_trabalho(req: Request):
    u = _exige(req, True)
    o = await req.json()
    cid, db_ = str(o.get('company_id') or ''), str(o.get('data_base') or '')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', db_):
        raise HTTPException(422, 'Data-base inválida (AAAA-MM-DD)')
    ant = str(o.get('data_base_anterior') or '')
    if ant and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', ant):
        raise HTTPException(422, 'Data-base anterior inválida (AAAA-MM-DD)')
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT name, cnpj FROM companies WHERE company_id=?', (cid,)).fetchone()
        if not r:
            raise HTTPException(404, 'Cliente não encontrado no Saldovera')
        tid = _id()
        db.execute('INSERT INTO aud_trabalhos VALUES (?,?,?,?,?,?,?,?,?,?)', (tid, cid, r[0], r[1], db_, ant, 'EM ANDAMENTO', _quem(u), _agora(), '{}'))
        for area, cod, nome, tipo in PROGRAMA:
            db.execute('INSERT INTO aud_papeis (id, trabalho_id, area, codigo, nome, tipo, status) VALUES (?,?,?,?,?,?,?)',
                       (_id(), tid, area, cod, nome, tipo, 'NÃO INICIADO'))
        _hist(db, tid, 'trabalho', tid, 'criar', None, {'cliente': r[0], 'data_base': db_, 'data_base_anterior': ant}, _quem(u))
    return {'id': tid}


@router.get('/api/auditor/trabalhos/{tid}')
def trabalho(tid: str, req: Request):
    _exige(req)
    with _db() as db:
        _schema(db)
        t = _trab(db, tid)
        cols = ('id', 'area', 'codigo', 'nome', 'tipo', 'status', 'responsavel', 'versao', 'preparado_por', 'preparado_em', 'revisado_por', 'revisado_em', 'fontes_json')
        papeis = [dict(zip(cols, r)) for r in db.execute(f'SELECT {",".join(cols)} FROM aud_papeis WHERE trabalho_id=?', (tid,))]
        ativas = {f['id'] for f in _fontes_trab(db, tid)}
        for p in papeis:
            fs = json.loads(p.pop('fontes_json') or '[]')
            p['desatualizado'] = bool(fs) and any(f not in ativas for f in fs)
            p['pontos_abertos'] = db.execute('SELECT COUNT(*) FROM aud_revisoes WHERE papel_id=? AND resolvido_em IS NULL', (p['id'],)).fetchone()[0]
        papeis.sort(key=lambda p: ([a for a, *_ in PROGRAMA].index(p['area']) if p['area'] in [a for a, *_ in PROGRAMA] else 99, p['codigo']))
        t.update(papeis=papeis, fontes=_fontes_trab(db, tid, todas=True), novas_versoes=novas_versoes(db, t))
    return t


@router.post('/api/auditor/trabalhos/{tid}/fontes')
async def aproveitar(tid: str, req: Request):
    """Aproveita fontes do Saldovera: guarda cópia congelada com origem, id, hash e versão."""
    u = _exige(req, True)
    o = await req.json()
    with _db() as db:
        _schema(db)
        t = _trab(db, tid)
        disp = {(f['origem_tabela'], f['origem_id']): f for f in fontes_disponiveis(db, t['company_id'])}
        novas = []
        for x in o.get('fontes') or []:
            f = disp.get((x.get('origem_tabela'), x.get('origem_id')))
            if not f:
                raise HTTPException(404, 'Fonte não encontrada neste cliente')
            if db.execute('SELECT 1 FROM aud_fontes WHERE trabalho_id=? AND chave=? AND sha256=?', (tid, f['chave'], f['sha256'])).fetchone():
                continue
            versao = (db.execute('SELECT MAX(versao) FROM aud_fontes WHERE trabalho_id=? AND chave=?', (tid, f['chave'])).fetchone()[0] or 0) + 1
            db.execute('UPDATE aud_fontes SET ativa=0 WHERE trabalho_id=? AND chave=?', (tid, f['chave']))
            fid = _id()
            db.execute('INSERT INTO aud_fontes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (fid, tid, f['tipo'], f['origem_tabela'], f['origem_id'], f['chave'], f['rotulo'], f['arquivo'], f['sha256'],
                        f['versao_origem'], versao, 1, _quem(u), _agora(), json.dumps(_congelar(db, t['company_id'], f), ensure_ascii=False, default=str)))
            _hist(db, tid, 'fonte', fid, 'aproveitar', None, {k: f[k] for k in ('tipo', 'origem_tabela', 'origem_id', 'sha256', 'versao_origem')} | {'versao': versao}, _quem(u))
            novas.append(fid)
    return {'aproveitadas': len(novas)}


@router.get('/api/auditor/trabalhos/{tid}/historico')
def historico(tid: str, req: Request):
    _exige(req)
    with _db() as db:
        _schema(db)
        _trab(db, tid)
        rs = db.execute('SELECT entidade, entidade_id, acao, antes_json, depois_json, usuario, em FROM aud_historico WHERE trabalho_id=? ORDER BY id DESC LIMIT 300', (tid,)).fetchall()
    return {'historico': [dict(zip(('entidade', 'entidade_id', 'acao', 'antes', 'depois', 'usuario', 'em'), r)) for r in rs]}


# ------------------------------------------------------------------ papéis

def _papel(db, pid):
    cols = ('id', 'trabalho_id', 'area', 'codigo', 'nome', 'tipo', 'status', 'responsavel', 'config_json', 'resultado_json', 'fontes_json',
            'versao', 'preparado_por', 'preparado_em', 'revisado_por', 'revisado_em', 'obs')
    r = db.execute(f'SELECT {",".join(cols)} FROM aud_papeis WHERE id=?', (pid,)).fetchone()
    if not r:
        raise HTTPException(404, 'Papel não encontrado')
    p = dict(zip(cols, r))
    for k in ('config_json', 'resultado_json', 'fontes_json'):
        p[k[:-5]] = json.loads(p.pop(k) or ('[]' if k == 'fontes_json' else '{}'))
    return p


@router.get('/api/auditor/papeis/{pid}')
def papel(pid: str, req: Request):
    _exige(req)
    with _db() as db:
        _schema(db)
        p = _papel(db, pid)
        ativas = {f['id']: f for f in _fontes_trab(db, p['trabalho_id'], todas=True)}
        p['fontes_usadas'] = [ativas.get(f, {'id': f}) for f in p['fontes']]
        p['desatualizado'] = any(not ativas.get(f, {}).get('ativa') for f in p['fontes'])
        p['versoes'] = [dict(zip(('versao', 'em', 'por'), r)) for r in db.execute('SELECT versao, em, por FROM aud_papeis_versoes WHERE papel_id=? ORDER BY versao DESC', (pid,))]
        p['pontos'] = [dict(zip(('id', 'texto', 'autor', 'em', 'resposta', 'resolvido_por', 'resolvido_em'), r)) for r in
                       db.execute('SELECT id, texto, autor, em, resposta, resolvido_por, resolvido_em FROM aud_revisoes WHERE papel_id=? ORDER BY em', (pid,))]
        p['documentos'] = [dict(zip(('id', 'nome', 'bytes', 'enviado_por', 'em'), r)) for r in
                           db.execute('SELECT id, nome, bytes, enviado_por, em FROM aud_documentos WHERE papel_id=?', (pid,))]
    return p


@router.post('/api/auditor/papeis/{pid}')
async def salvar_papel(pid: str, req: Request):
    """Status, responsável, observação e configuração. 'gerar': recalcula o papel automático com as fontes ATIVAS e guarda
    a versão anterior. 'assinar': preparado / revisado (revisor precisa ser outra pessoa)."""
    u = _exige(req, True)
    o = await req.json()
    with _db() as db:
        _schema(db)
        p = _papel(db, pid)
        t = _trab(db, p['trabalho_id'])
        antes = {k: p[k] for k in ('status', 'responsavel', 'obs', 'config', 'versao', 'preparado_por', 'revisado_por')}
        if 'status' in o:
            if o['status'] not in STATUS_PAPEL:
                raise HTTPException(422, 'Status inválido')
            p['status'] = o['status']
        for k in ('responsavel', 'obs'):
            if k in o:
                p[k] = str(o[k] or '')[:2000]
        if 'config' in o and isinstance(o['config'], dict):
            p['config'] = o['config']
        if o.get('gerar'):
            if p['tipo'] == 'lead':
                res, fontes = gerar_lead(db, t, p['config'])
            elif p['tipo'] == 'bancos':
                res, fontes = gerar_bancos(db, t, p['config'])
            elif p['tipo'] == 'materialidade':
                res, fontes = calcular_materialidade(p['config']), []
                dados = t['dados']; dados['materialidade'] = res
                db.execute('UPDATE aud_trabalhos SET dados_json=? WHERE id=?', (json.dumps(dados, ensure_ascii=False), t['id']))
            else:
                raise HTTPException(422, 'Este papel não tem cálculo automático')
            if p['resultado']:
                db.execute('INSERT OR REPLACE INTO aud_papeis_versoes VALUES (?,?,?,?,?,?)',
                           (pid, p['versao'], json.dumps(p['resultado'], ensure_ascii=False), json.dumps(p['fontes']), _agora(), _quem(u)))
                p['versao'] += 1
            p['resultado'], p['fontes'] = res, fontes
            if p['status'] == 'NÃO INICIADO':
                p['status'] = 'EM ANDAMENTO'
        if o.get('assinar') == 'preparado':
            p['preparado_por'], p['preparado_em'] = _quem(u), _agora()
            p['status'] = 'A REVISAR'
        elif o.get('assinar') == 'revisado':
            if not p['preparado_por']:
                raise HTTPException(409, 'O papel precisa ser assinado por quem preparou antes da revisão')
            if p['preparado_por'] == _quem(u) and (u.get('id') != 'local'):
                raise HTTPException(409, 'Quem preparou não pode revisar o próprio papel')
            if db.execute('SELECT 1 FROM aud_revisoes WHERE papel_id=? AND resolvido_em IS NULL', (pid,)).fetchone():
                raise HTTPException(409, 'Há pontos de revisão em aberto neste papel')
            p['revisado_por'], p['revisado_em'] = _quem(u), _agora()
            p['status'] = 'CONCLUÍDO'
        db.execute('UPDATE aud_papeis SET status=?, responsavel=?, obs=?, config_json=?, resultado_json=?, fontes_json=?, versao=?, '
                   'preparado_por=?, preparado_em=?, revisado_por=?, revisado_em=? WHERE id=?',
                   (p['status'], p['responsavel'], p['obs'], json.dumps(p['config'], ensure_ascii=False), json.dumps(p['resultado'], ensure_ascii=False),
                    json.dumps(p['fontes']), p['versao'], p['preparado_por'], p['preparado_em'], p['revisado_por'], p['revisado_em'], pid))
        _hist(db, t['id'], 'papel', pid, 'gerar' if o.get('gerar') else ('assinar ' + o['assinar']) if o.get('assinar') else 'alterar', antes,
              {k: p[k] for k in ('status', 'responsavel', 'obs', 'config', 'versao', 'preparado_por', 'revisado_por')}, _quem(u))
    return {'ok': True}


@router.post('/api/auditor/trabalhos/{tid}/papeis')
async def novo_papel(tid: str, req: Request):
    u = _exige(req, True)
    o = await req.json()
    if not str(o.get('codigo') or '').strip() or not str(o.get('nome') or '').strip():
        raise HTTPException(422, 'Informe código e nome do papel')
    with _db() as db:
        _schema(db)
        _trab(db, tid)
        pid = _id()
        tipo = o.get('tipo') if o.get('tipo') in ('', 'lead', 'bancos') else ''
        area = o.get('area') if o.get('area') in GRUPO_FASE else F3
        db.execute('INSERT INTO aud_papeis (id, trabalho_id, area, codigo, nome, tipo, status) VALUES (?,?,?,?,?,?,?)',
                   (pid, tid, area, str(o['codigo'])[:20], str(o['nome'])[:200], tipo, 'NÃO INICIADO'))
        _hist(db, tid, 'papel', pid, 'criar', None, {k: o.get(k) for k in ('area', 'codigo', 'nome', 'tipo')}, _quem(u))
    return {'id': pid}


def _papel_modelo(db, t, p):
    """(nome do arquivo, pasta, bytes) do papel no modelo do escritório (auditor_modelos_v377)."""
    import auditor_modelos_v377 as M
    fontes = {f['id']: f for f in _fontes_trab(db, t['id'], todas=True)}
    p = dict(p, fase=p['area'], grupo=GRUPO_FASE.get(p['area'], ''), sub=sub_pasta(p['codigo']) if p['area'] == F3 else '',
             fontes_usadas=[fontes[f] for f in p.get('fontes') or [] if f in fontes])
    p['pontos'] = [dict(zip(('texto', 'autor', 'em', 'resolvido_em'), r)) for r in
                   db.execute('SELECT texto, autor, em, resolvido_em FROM aud_revisoes WHERE papel_id=? ORDER BY em', (p['id'],))]
    docs = [dict(zip(('id', 'nome', 'arquivo', 'sha256', 'enviado_por', 'em'), r)) for r in
            db.execute('SELECT id, nome, arquivo, sha256, enviado_por, em FROM aud_documentos WHERE papel_id=?', (p['id'],))]
    if p['tipo'] == 'controle':
        todos = [dict(zip(('area', 'codigo', 'nome', 'responsavel', 'status', 'obs'), r)) for r in
                 db.execute('SELECT area, codigo, nome, responsavel, status, obs FROM aud_papeis WHERE trabalho_id=?', (t['id'],))]
        ordem = {(a, c): i for i, (a, c, *_r) in enumerate(PROGRAMA)}
        todos.sort(key=lambda x: (list(GRUPO_FASE).index(x['area']) if x['area'] in GRUPO_FASE else 9, ordem.get((x['area'], x['codigo']), 999), x['codigo']))
        raw = M.controle_areas(t, [dict(x, fase=x['area'], grupo=GRUPO_FASE.get(x['area'], '')) for x in todos])
    elif p['tipo'] == 'solicitacoes':
        its = [dict(zip(('item', 'descricao', 'solicitada_em', 'entregue_em', 'responsavel', 'status', 'obs'), r)) for r in
               db.execute('SELECT item, descricao, solicitada_em, entregue_em, responsavel, status, obs FROM aud_solicitacoes WHERE trabalho_id=? ORDER BY rowid', (t['id'],))]
        raw = M.lista_solicitacoes(t, its)
    elif p['tipo'] == 'materialidade' and p['resultado']:
        raw = M.materialidade(t, p)
    elif p['tipo'] == 'lead' and p['resultado']:
        raw = M.lead(t, p, p['resultado'].get('grupos') or {})
    elif p['tipo'] == 'bancos' and p['resultado']:
        raw = M.bancos(t, p)
    elif p['tipo'] in ('sad', 'cci'):
        ach = [dict(zip(('tipo', 'titulo', 'descricao', 'valor', 'conta', 'recomendacao', 'status'), r)) for r in
               db.execute('SELECT tipo, titulo, descricao, valor, conta, recomendacao, status FROM aud_achados WHERE trabalho_id=? ORDER BY criado_em', (t['id'],))]
        raw = M.sad(t, p, ach, deficiencias=p['tipo'] == 'cci')
    else:
        raw = M.capa(t, p, docs)
    return M.nome_arquivo(t, p), M.pasta(p), raw, docs


XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@router.get('/api/auditor/papeis/{pid}/xlsx')
def exportar_papel(pid: str, req: Request):
    """Papel em Excel no modelo do escritório (cabeçalho, fórmulas, tickmarks, fontes usadas)."""
    _exige(req)
    from urllib.parse import quote
    with _db() as db:
        _schema(db)
        p = _papel(db, pid)
        nome, _pasta, raw, _docs = _papel_modelo(db, _trab(db, p['trabalho_id']), p)
    return Response(raw, media_type=XLSX, headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(nome)}", 'Cache-Control': 'no-store'})


@router.get('/api/auditor/trabalhos/{tid}/exportar/pasta')
def exportar_pasta(tid: str, req: Request):
    """A pasta do trabalho, na estrutura do escritório (01. Planejamento … 04. Encerramento), com todos os papéis no
    modelo e os documentos anexados a cada papel (nome original)."""
    _exige(req)
    import zipfile
    from urllib.parse import quote
    buf = io.BytesIO()
    with _db() as db:
        _schema(db)
        t = _trab(db, tid)
        ids = [r[0] for r in db.execute('SELECT id FROM aud_papeis WHERE trabalho_id=?', (tid,))]
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            usados = set()
            for pid in ids:
                p = _papel(db, pid)
                nome, pasta, raw, docs = _papel_modelo(db, t, p)
                z.writestr(f'{pasta}/{nome}', raw)
                for d in docs:
                    arq = _pasta_docs(tid) / re.sub(r'[^\w-]', '', d['arquivo'])
                    alvo = f"{pasta}/{p['codigo']} {d['nome']}"
                    if arq.exists() and alvo not in usados:
                        usados.add(alvo); z.write(arq, alvo)
            soltos = db.execute("SELECT nome, arquivo FROM aud_documentos WHERE trabalho_id=? AND (papel_id IS NULL OR papel_id='')", (tid,)).fetchall()
            for nome, arq in soltos:
                f = _pasta_docs(tid) / re.sub(r'[^\w-]', '', arq)
                if f.exists():
                    z.write(f, f'00. Documentos recebidos/{nome}')
    nome_zip = f"{t['cliente']} - {t['data_base']}.zip"
    return Response(buf.getvalue(), media_type='application/zip',
                    headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(nome_zip)}", 'Cache-Control': 'no-store'})


# ------------------------------------------------------------------ fontes: atualizar versão

@router.post('/api/auditor/trabalhos/{tid}/fontes/{fid}/atualizar')
def atualizar_fonte(tid: str, fid: str, req: Request):
    """Admin decide: a fonte passa para a versão nova da origem. A anterior fica guardada (inativa); papéis que a usaram
    ficam 'desatualizados' até serem gerados de novo (e a versão antiga do papel continua no histórico)."""
    u = _exige(req, True)
    with _db() as db:
        _schema(db)
        t = _trab(db, tid)
        nv = next((x for x in novas_versoes(db, t) if x['fonte_id'] == fid), None)
        if not nv:
            raise HTTPException(409, 'Não há versão nova para esta fonte')
        f = nv['origem_nova']
        versao = (db.execute('SELECT MAX(versao) FROM aud_fontes WHERE trabalho_id=? AND chave=?', (tid, f['chave'])).fetchone()[0] or 0) + 1
        db.execute('UPDATE aud_fontes SET ativa=0 WHERE trabalho_id=? AND chave=?', (tid, f['chave']))
        novo = _id()
        db.execute('INSERT INTO aud_fontes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (novo, tid, f['tipo'], f['origem_tabela'], f['origem_id'], f['chave'], f['rotulo'], f['arquivo'], f['sha256'],
                    f['versao_origem'], versao, 1, _quem(u), _agora(), json.dumps(_congelar(db, t['company_id'], f), ensure_ascii=False, default=str)))
        _hist(db, tid, 'fonte', novo, 'atualizar versão', {'fonte': fid}, {'versao': versao, 'sha256': f['sha256'], 'versao_origem': f['versao_origem']}, _quem(u))
    return {'id': novo, 'versao': versao}


# ------------------------------------------------------------------ solicitações, achados, revisão, documentos

def _crud(tabela, campos, validar=None):
    async def salvar(tid: str, req: Request):
        u = _exige(req, True)
        o = await req.json()
        with _db() as db:
            _schema(db)
            _trab(db, tid)
            if validar:
                validar(o)
            eid = o.get('id') or ''
            antes = None
            if eid:
                r = db.execute(f'SELECT {",".join(campos)} FROM {tabela} WHERE id=? AND trabalho_id=?', (eid, tid)).fetchone()
                if not r:
                    raise HTTPException(404, 'Registro não encontrado')
                antes = dict(zip(campos, r))
                novo = {**antes, **{k: o[k] for k in campos if k in o}}
                db.execute(f'UPDATE {tabela} SET {",".join(k + "=?" for k in campos)} WHERE id=?', [novo[k] for k in campos] + [eid])
            else:
                eid = _id()
                novo = {k: o.get(k) for k in campos}
                extra = {'aud_achados': {'criado_por': _quem(u), 'criado_em': _agora()}, 'aud_revisoes': {'autor': _quem(u), 'em': _agora()}}.get(tabela, {})
                cols = ['id', 'trabalho_id'] + list(campos) + list(extra)
                db.execute(f'INSERT INTO {tabela} ({",".join(cols)}) VALUES ({",".join("?" * len(cols))})', [eid, tid] + [novo[k] for k in campos] + list(extra.values()))
            _hist(db, tid, tabela[4:], eid, 'alterar' if antes else 'criar', antes, novo, _quem(u))
        return {'id': eid}
    return salvar


def _v_solic(o):
    if o.get('status') and o['status'] not in STATUS_SOLIC:
        raise HTTPException(422, 'Status inválido')


def _v_achado(o):
    if o.get('tipo') and o['tipo'] not in TIPOS_ACHADO:
        raise HTTPException(422, 'Tipo inválido')
    if o.get('valor') not in (None, ''):
        if _d(o['valor']) == Z and str(o['valor']).strip('0.,') != '':
            raise HTTPException(422, 'Valor inválido')
        o['valor'] = str(_d(o['valor']))


router.add_api_route('/api/auditor/trabalhos/{tid}/solicitacoes', _crud('aud_solicitacoes', ('item', 'descricao', 'solicitada_em', 'entregue_em', 'responsavel', 'status', 'obs'), _v_solic), methods=['POST'])
router.add_api_route('/api/auditor/trabalhos/{tid}/achados', _crud('aud_achados', ('papel_id', 'tipo', 'titulo', 'descricao', 'valor', 'conta', 'recomendacao', 'status'), _v_achado), methods=['POST'])
router.add_api_route('/api/auditor/trabalhos/{tid}/revisoes', _crud('aud_revisoes', ('papel_id', 'texto', 'resposta', 'resolvido_por', 'resolvido_em')), methods=['POST'])


@router.post('/api/auditor/trabalhos/{tid}/solicitacoes/modelo')
def solicitacoes_modelo(tid: str, req: Request):
    u = _exige(req, True)
    hoje = datetime.now().strftime('%Y-%m-%d')
    with _db() as db:
        _schema(db)
        _trab(db, tid)
        n = 0
        for g, (grupo, itens) in enumerate(SOLICITACOES_MODELO, 1):
            db.execute('INSERT INTO aud_solicitacoes VALUES (?,?,?,?,?,?,?,?,?)', (_id(), tid, str(g), grupo, None, None, '', '', ''))
            for i, d in enumerate(itens, 1):
                db.execute('INSERT INTO aud_solicitacoes VALUES (?,?,?,?,?,?,?,?,?)', (_id(), tid, f'{g}.{i}', d, hoje, None, '', 'PENDENTE', ''))
                n += 1
        _hist(db, tid, 'solicitacoes', '', 'modelo', None, {'itens': n}, _quem(u))
    return {'ok': True}


@router.post('/api/auditor/revisoes/{rid}/resolver')
async def resolver(rid: str, req: Request):
    u = _exige(req, True)
    o = await req.json()
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT trabalho_id, resolvido_em FROM aud_revisoes WHERE id=?', (rid,)).fetchone()
        if not r:
            raise HTTPException(404, 'Ponto não encontrado')
        db.execute('UPDATE aud_revisoes SET resposta=?, resolvido_por=?, resolvido_em=? WHERE id=?', (str(o.get('resposta') or '')[:2000], _quem(u), _agora(), rid))
        _hist(db, r[0], 'revisoes', rid, 'resolver', None, {'resposta': o.get('resposta')}, _quem(u))
    return {'ok': True}


@router.get('/api/auditor/trabalhos/{tid}/{lista}')
def listar(tid: str, lista: str, req: Request):
    _exige(req)
    mapa = {'solicitacoes': ('aud_solicitacoes', ('id', 'item', 'descricao', 'solicitada_em', 'entregue_em', 'responsavel', 'status', 'obs'), 'rowid'),
            'achados': ('aud_achados', ('id', 'papel_id', 'tipo', 'titulo', 'descricao', 'valor', 'conta', 'recomendacao', 'status', 'criado_por', 'criado_em'), 'criado_em'),
            'revisoes': ('aud_revisoes', ('id', 'papel_id', 'texto', 'autor', 'em', 'resposta', 'resolvido_por', 'resolvido_em'), 'em'),
            'documentos': ('aud_documentos', ('id', 'papel_id', 'nome', 'sha256', 'bytes', 'enviado_por', 'em'), 'em')}
    if lista not in mapa:
        raise HTTPException(404, 'Não encontrado')
    tab, cols, ordem = mapa[lista]
    with _db() as db:
        _schema(db)
        _trab(db, tid)
        rs = db.execute(f'SELECT {",".join(cols)} FROM {tab} WHERE trabalho_id=? ORDER BY {ordem}', (tid,)).fetchall()
    return {lista: [dict(zip(cols, r)) for r in rs], 'status': STATUS_SOLIC, 'tipos': TIPOS_ACHADO}


def _pasta_docs(tid):
    import hub_api
    p = Path(hub_api.STORE) / 'auditor' / re.sub(r'[^\w-]', '', tid)
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.post('/api/auditor/trabalhos/{tid}/documentos')
async def enviar_documento(tid: str, req: Request, file: UploadFile = File(...), papel_id: str = ''):
    u = _exige(req, True)
    raw = await file.read(60 * 1024 * 1024 + 1)
    if len(raw) > 60 * 1024 * 1024:
        raise HTTPException(413, 'Documento acima de 60 MB')
    nome = Path(file.filename or 'documento').name[:180]
    with _db() as db:
        _schema(db)
        _trab(db, tid)
        did = _id()
        (_pasta_docs(tid) / did).write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        db.execute('INSERT INTO aud_documentos VALUES (?,?,?,?,?,?,?,?,?)', (did, tid, papel_id or None, nome, did, sha, len(raw), _quem(u), _agora()))
        _hist(db, tid, 'documentos', did, 'enviar', None, {'nome': nome, 'sha256': sha, 'papel_id': papel_id}, _quem(u))
    return {'id': did, 'sha256': sha}


@router.get('/api/auditor/documentos/{did}')
def baixar_documento(did: str, req: Request):
    _exige(req)
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT trabalho_id, nome, arquivo FROM aud_documentos WHERE id=?', (did,)).fetchone()
    if not r:
        raise HTTPException(404, 'Documento não encontrado')
    caminho = _pasta_docs(r[0]) / re.sub(r'[^\w-]', '', r[2])
    if not caminho.exists():
        raise HTTPException(404, 'Arquivo não encontrado')
    return FileResponse(caminho, filename=r[1], headers={'Cache-Control': 'no-store'})
