"""v3.0.150 — Base interna de normas (etapa 1 do Vero consultor e do módulo de Reforma Tributária).

O que faz:
  * guarda textos normativos OFICIAIS importados pelo administrador (página salva do Planalto/Receita em .html, .txt ou .pdf),
    quebrados por artigo, com documento, esfera, publicação, vigência, versão e data de importação;
  * reimportar o mesmo documento cria NOVA VERSÃO e preserva a anterior (consulta "vigente em" uma data escolhe a versão);
  * marca trechos com anotação de revogação ou nova redação que vieram no próprio texto oficial;
  * busca por palavra e por assunto, sem acento, tolerante a erro de digitação e com sinônimos do dia a dia.

O que NÃO faz: não escreve nem resume norma (nada é gerado por IA aqui), não baixa sozinha da internet e não decide
interpretação. O que não estiver importado aparece como lacuna. A base é do escritório (comum a todas as empresas)."""
from __future__ import annotations

import difflib
import hashlib
import html as H
import io
import re
import unicodedata
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form

router = APIRouter()
API = '/api/v3150/normas'
ESFERAS = ('federal', 'estadual', 'municipal', 'coletiva')

# sinônimos e jeitos de falar → termos que aparecem na norma (só ampliam a busca; a conclusão é sempre o texto)
SINONIMOS = {
    'ibs': ['imposto sobre bens e servicos', 'ibs'], 'cbs': ['contribuicao social sobre bens e servicos', 'cbs'],
    'is': ['imposto seletivo'], 'seletivo': ['imposto seletivo'], 'iva': ['ibs', 'cbs'],
    'credito': ['credito', 'creditamento', 'apropriacao', 'nao cumulatividade'], 'creditar': ['credito', 'apropriacao'],
    'aliquota': ['aliquota', 'aliquotas'], 'reducao': ['reducao', 'reduzida', 'reduzidas'],
    'saude': ['saude', 'servicos de saude', 'hospitalar', 'medicamentos', 'dispositivos medicos'],
    'hospital': ['saude', 'servicos de saude', 'hospitalar'], 'remedio': ['medicamentos'], 'remedios': ['medicamentos'],
    'nota': ['documento fiscal', 'nota fiscal', 'documentos fiscais eletronicos'], 'nf': ['documento fiscal', 'nota fiscal'], 'nfe': ['documento fiscal eletronico', 'nota fiscal'],
    'transicao': ['transicao', 'periodo de transicao', 'a partir de'], 'quando': ['a partir de', 'vigencia', 'produz efeitos'],
    'simples': ['simples nacional'], 'presumido': ['lucro presumido'], 'real': ['lucro real'],
    'obra': ['construcao civil', 'bens imoveis', 'obra'], 'obras': ['construcao civil', 'bens imoveis'], 'imovel': ['bens imoveis'],
    'imobilizado': ['ativo imobilizado', 'bens de uso e consumo'], 'patrimonio': ['ativo imobilizado'],
    'devolucao': ['devolucao', 'cashback'], 'cashback': ['devolucao personalizada'], 'split': ['recolhimento na liquidacao financeira', 'split payment'],
    'retencao': ['retencao', 'reter'], 'exportacao': ['exportacao', 'exportacoes'], 'importacao': ['importacao', 'importacoes'],
    'folha': ['folha de pagamento', 'remuneracao'], 'salario': ['remuneracao', 'salario'],
}
STOP = set('a o as os de da do das dos e em no na nos nas um uma uns umas que se por para com sem sobre isso esse essa este esta vai vou eu meu minha qual quais como onde entra dá da? ou ao aos pela pelo'.split())


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def norm(s: str) -> str:
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    return re.sub(r'\s+', ' ', ''.join(c for c in s if not unicodedata.combining(c))).strip()


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS normas_doc_v3150 (id INTEGER PRIMARY KEY, chave TEXT NOT NULL, versao INTEGER NOT NULL,
        titulo TEXT NOT NULL, esfera TEXT NOT NULL, orgao TEXT NOT NULL DEFAULT '', publicacao TEXT NOT NULL DEFAULT '',
        vigencia_inicio TEXT NOT NULL DEFAULT '', vigencia_fim TEXT NOT NULL DEFAULT '', fonte TEXT NOT NULL DEFAULT '',
        abrangencia TEXT NOT NULL DEFAULT '', nota TEXT NOT NULL DEFAULT '', hash TEXT NOT NULL, importado_em TEXT NOT NULL, por TEXT,
        UNIQUE(chave, versao))''')
    db.execute('''CREATE TABLE IF NOT EXISTS normas_trecho_v3150 (id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL, ordem INTEGER NOT NULL,
        ref TEXT NOT NULL, texto TEXT NOT NULL, situacao TEXT NOT NULL DEFAULT 'vigente', anotacao TEXT NOT NULL DEFAULT '')''')
    db.execute('''CREATE VIRTUAL TABLE IF NOT EXISTS normas_fts_v3150 USING fts5(ref, texto, titulo, content='',
        tokenize="unicode61 remove_diacritics 2")''')
    db.execute('CREATE TABLE IF NOT EXISTS normas_vocab_v3150 (termo TEXT PRIMARY KEY)')


# ------------------------------------------------------------------ leitura do texto oficial

def texto_do_arquivo(nome: str, data: bytes) -> str:
    n = nome.lower()
    if n.endswith('.pdf'):
        import pdfplumber
        with pdfplumber.open(io.BytesIO(data)) as doc:
            return '\n'.join((p.extract_text() or '') for p in doc.pages)
    for enc in ('utf-8', 'cp1252', 'latin-1'):
        try:
            t = data.decode(enc); break
        except UnicodeDecodeError:
            continue
    if n.endswith(('.htm', '.html')) or '<html' in t[:2000].lower():
        # Planalto: texto revogado vem riscado (<strike>/<s>/<del>); marca para não ser lido como vigente
        t = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', t)
        t = re.sub(r'(?is)<(strike|s|del)\b[^>]*>(.*?)</\1>', lambda m: ' [[REVOGADO]]' + m.group(2) + '[[/REVOGADO]] ', t)
        t = re.sub(r'(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>', '\n', t)
        t = H.unescape(re.sub(r'<[^>]+>', ' ', t))
    t = t.replace('\xa0', ' ')
    return '\n'.join(re.sub(r'[ \t]+', ' ', l).strip() for l in t.splitlines())


ART = re.compile(r'^(?:\[\[REVOGADO\]\]\s*)?(Art\.?\s*\d+[\d.]*\s*[º°o]?(?:-[A-Z])?)[\s.–-]+', re.M)


def quebrar(texto: str):
    """Divide em artigos. O que vem antes do art. 1º vira 'Preâmbulo'. Devolve [(ref, texto, situacao, anotacao)]."""
    texto = re.sub(r'\n{2,}', '\n', texto)
    ms = list(ART.finditer(texto))
    partes = []
    if not ms:
        return [('Texto', texto.strip(), 'vigente', '')] if texto.strip() else []
    if texto[:ms[0].start()].strip():
        partes.append(('Preâmbulo', texto[:ms[0].start()].strip()))
    for i, m in enumerate(ms):
        fim = ms[i + 1].start() if i + 1 < len(ms) else len(texto)
        ref = re.sub(r'\s+', ' ', m.group(1)).strip()
        partes.append((ref.strip(), texto[m.start():fim].strip()))
    vistos, out = {}, []
    for ref, tx in partes:
        resto = re.sub(r'\[\[REVOGADO\]\].*?\[\[/REVOGADO\]\]', '', tx, flags=re.S).replace(ref, '')
        rev_total = '[[REVOGADO]]' in tx and not re.sub(r'\([^)]*\)', '', resto).strip(' .–-\n')
        anot = '; '.join(sorted(set(re.findall(r'\((?:Revogad[oa]|Reda[çc][ãa]o dada|Inclu[ií]d[oa]|Vide|Vig[êe]ncia)[^)]{0,120}\)', tx))))[:500]
        sit = 'revogado' if rev_total or re.match(r'^Art\.?[^\n]{0,20}\(Revogad', tx) else ('alterado' if '[[REVOGADO]]' in tx else 'vigente')
        tx = re.sub(r'\[\[REVOGADO\]\](.*?)\[\[/REVOGADO\]\]', r'⟦texto revogado: \1⟧', tx, flags=re.S)
        vistos[ref] = vistos.get(ref, 0) + 1
        out.append((ref if vistos[ref] == 1 else f'{ref} ({vistos[ref]})', tx, sit, anot))
    return out


# ------------------------------------------------------------------ gravação

def importar(db, *, chave, titulo, esfera, texto, publicacao='', vigencia_inicio='', vigencia_fim='', orgao='', fonte='', abrangencia='', nota='', por=''):
    schema(db)
    chave = re.sub(r'[^a-z0-9_.-]+', '-', norm(chave)).strip('-')
    if not chave or not titulo.strip():
        raise ValueError('Informe a identificação e o título do documento.')
    if esfera not in ESFERAS:
        raise ValueError('Esfera inválida.')
    trechos = quebrar(texto)
    if len(trechos) < 1 or sum(len(t[1]) for t in trechos) < 200:
        raise ValueError('Não encontrei texto normativo no arquivo. Envie a página oficial salva (.html), o .txt ou o PDF com texto.')
    hs = hashlib.sha256(texto.encode('utf-8')).hexdigest()
    ult = db.execute('SELECT versao,hash FROM normas_doc_v3150 WHERE chave=? ORDER BY versao DESC LIMIT 1', (chave,)).fetchone()
    if ult and ult[1] == hs:
        return {'chave': chave, 'versao': ult[0], 'trechos': len(trechos), 'repetido': True}
    versao = (ult[0] + 1) if ult else 1
    cur = db.execute('''INSERT INTO normas_doc_v3150(chave,versao,titulo,esfera,orgao,publicacao,vigencia_inicio,vigencia_fim,fonte,abrangencia,nota,hash,importado_em,por)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (chave, versao, titulo.strip()[:300], esfera, orgao[:120], publicacao[:10],
                        vigencia_inicio[:10], vigencia_fim[:10], fonte[:500], abrangencia[:300], nota[:1000], hs, _agora(), por))
    did = cur.lastrowid
    vocab = set()
    for i, (ref, tx, sit, anot) in enumerate(trechos):
        tid = db.execute('INSERT INTO normas_trecho_v3150(doc_id,ordem,ref,texto,situacao,anotacao) VALUES (?,?,?,?,?,?)', (did, i, ref, tx, sit, anot)).lastrowid
        db.execute('INSERT INTO normas_fts_v3150(rowid,ref,texto,titulo) VALUES (?,?,?,?)', (tid, ref, tx, titulo))
        vocab.update(w for w in re.findall(r'[a-z]{4,}', norm(tx)))
    db.executemany('INSERT OR IGNORE INTO normas_vocab_v3150 VALUES (?)', [(w,) for w in vocab])
    return {'chave': chave, 'versao': versao, 'trechos': len(trechos), 'revogados': sum(1 for t in trechos if t[2] == 'revogado'),
            'alterados': sum(1 for t in trechos if t[2] == 'alterado'), 'repetido': False}


# ------------------------------------------------------------------ busca

def _corrige(db, w):
    if db.execute('SELECT 1 FROM normas_vocab_v3150 WHERE termo=?', (w,)).fetchone() or len(w) < 5:
        return w
    cand = [r[0] for r in db.execute('SELECT termo FROM normas_vocab_v3150 WHERE termo LIKE ? AND length(termo) BETWEEN ? AND ?', (w[:2] + '%', len(w) - 2, len(w) + 2))]
    m = difflib.get_close_matches(w, cand, n=1, cutoff=0.78)
    return m[0] if m else w


def entender(db, pergunta: str):
    """Transforma a pergunta em termos de busca: tira palavras vazias, corrige digitação pelo vocabulário da base e
    acrescenta sinônimos. Devolve (consulta FTS, termos usados, correções)."""
    ws = [w for w in re.findall(r'[a-z0-9]+', norm(pergunta)) if w not in STOP and len(w) > 1]
    termos, correc = [], {}
    for w in ws:
        c = _corrige(db, w)
        if c != w:
            correc[w] = c
        grupo = {c} | set(SINONIMOS.get(c, [])) | set(SINONIMOS.get(w, []))
        termos.append(sorted(grupo))
    if not termos:
        return '', [], {}
    def frase(t):
        t = re.sub(r'[^a-z0-9 ]', '', t)
        return f'"{t}"' if ' ' in t else (t + '*' if len(t) >= 5 else t)
    q = ' OR '.join('(' + ' OR '.join(frase(t) for t in g) + ')' for g in termos)
    return q, termos, correc


def buscar(db, pergunta: str, vigente_em: str = '', limite: int = 20, chave: str = ''):
    schema(db)
    q, termos, correc = entender(db, pergunta)
    if not q:
        return {'resultados': [], 'termos': [], 'correcoes': {}}
    data = vigente_em or datetime.now().strftime('%Y-%m-%d')
    # versão de cada documento em vigor na data (a mais recente importada com vigência iniciada até a data)
    docs = {}
    for r in db.execute('SELECT id,chave,versao,vigencia_inicio,vigencia_fim FROM normas_doc_v3150 ORDER BY chave,versao'):
        if (not r[3] or r[3] <= data) and (not r[4] or r[4] >= data):
            docs[r[1]] = r[0]
    if chave:
        docs = {k: v for k, v in docs.items() if k == chave}
    if not docs:
        return {'resultados': [], 'termos': termos, 'correcoes': correc, 'lacuna': 'Nenhum documento da base estava em vigor nessa data.'}
    ids = ','.join(str(i) for i in docs.values())
    rows = db.execute(f'''SELECT t.id,t.ref,t.texto,t.situacao,t.anotacao,d.chave,d.versao,d.titulo,d.esfera,d.publicacao,d.vigencia_inicio,d.vigencia_fim,d.fonte,
        bm25(normas_fts_v3150) AS s FROM normas_fts_v3150 JOIN normas_trecho_v3150 t ON t.id=normas_fts_v3150.rowid JOIN normas_doc_v3150 d ON d.id=t.doc_id
        WHERE normas_fts_v3150 MATCH ? AND d.id IN ({ids}) ORDER BY s LIMIT ?''', (q, limite * 3)).fetchall()
    nt = [g for g in termos]
    out = []
    for r in rows:
        tx = norm(r[2])
        cobre = sum(1 for g in nt if any(norm(t) in tx for t in g))   # quantos assuntos da pergunta o trecho cobre
        out.append((-cobre, r[13], r))
    out.sort(key=lambda x: (x[0], x[1]))
    res = []
    for _, _, r in out[:limite]:
        res.append({'id': r[0], 'ref': r[1], 'trecho': _recorte(r[2], nt), 'situacao': r[3], 'anotacao': r[4], 'doc': {'chave': r[5], 'versao': r[6],
                    'titulo': r[7], 'esfera': r[8], 'publicacao': r[9], 'vigencia_inicio': r[10], 'vigencia_fim': r[11], 'fonte': r[12]}})
    return {'resultados': res, 'termos': termos, 'correcoes': correc, 'vigente_em': data,
            'lacuna': '' if res else 'Não encontrei esse assunto nos documentos importados. Pode não estar na base ainda.'}


def _recorte(texto, grupos, tam=420):
    t = norm(texto)
    pos = min([p for g in grupos for w in g for p in [t.find(norm(w))] if p >= 0] or [0])
    ini = max(0, pos - 120)
    return ('…' if ini else '') + texto[ini:ini + tam].strip() + ('…' if ini + tam < len(texto) else '')


# ------------------------------------------------------------------ rotas

def _db():
    from hub_api import _db as abre
    return abre()


def _quem(req, admin=False):
    import usuarios_v210 as SV
    if not SV.servidor():
        import server                 # v3.0.155: modo local também exige a sessão da tela e o CSRF nas importações
        server._session(req, req.method not in ('GET', 'HEAD'))
        return {'email': 'local', 'papel': 'admin'}
    return SV.exige(req, admin=admin)


@router.get(API)
def documentos(req: Request):
    _quem(req)
    with _db() as db:
        schema(db)
        rows = db.execute('''SELECT d.chave,d.versao,d.titulo,d.esfera,d.orgao,d.publicacao,d.vigencia_inicio,d.vigencia_fim,d.fonte,d.abrangencia,d.nota,d.importado_em,
            (SELECT COUNT(*) FROM normas_trecho_v3150 t WHERE t.doc_id=d.id),(SELECT COUNT(*) FROM normas_trecho_v3150 t WHERE t.doc_id=d.id AND t.situacao='revogado')
            FROM normas_doc_v3150 d ORDER BY d.chave,d.versao DESC''').fetchall()
    ks = ('chave', 'versao', 'titulo', 'esfera', 'orgao', 'publicacao', 'vigencia_inicio', 'vigencia_fim', 'fonte', 'abrangencia', 'nota', 'importado_em', 'trechos', 'revogados')
    return {'documentos': [dict(zip(ks, r)) for r in rows]}


@router.get(API + '/buscar')
def rota_buscar(req: Request, q: str = '', em: str = '', doc: str = ''):
    _quem(req)
    if em and not re.match(r'^\d{4}-\d{2}-\d{2}$', em):
        raise HTTPException(422, 'Data inválida.')
    with _db() as db:
        return buscar(db, q[:300], em, 20, doc)


@router.get(API + '/trecho/{tid}')
def trecho(tid: int, req: Request):
    _quem(req)
    with _db() as db:
        schema(db)
        r = db.execute('''SELECT t.ref,t.texto,t.situacao,t.anotacao,t.ordem,d.id,d.chave,d.versao,d.titulo,d.esfera,d.publicacao,d.vigencia_inicio,d.vigencia_fim,d.fonte,d.importado_em
            FROM normas_trecho_v3150 t JOIN normas_doc_v3150 d ON d.id=t.doc_id WHERE t.id=?''', (tid,)).fetchone()
        if not r:
            raise HTTPException(404, 'Trecho não encontrado.')
        viz = db.execute('SELECT id,ref FROM normas_trecho_v3150 WHERE doc_id=? AND ordem IN (?,?) ORDER BY ordem', (r[5], r[4] - 1, r[4] + 1)).fetchall()
    return {'ref': r[0], 'texto': r[1], 'situacao': r[2], 'anotacao': r[3], 'anterior': next(({'id': a, 'ref': b} for a, b in viz if a < tid), None),
            'proximo': next(({'id': a, 'ref': b} for a, b in viz if a > tid), None),
            'doc': dict(zip(('chave', 'versao', 'titulo', 'esfera', 'publicacao', 'vigencia_inicio', 'vigencia_fim', 'fonte', 'importado_em'), r[6:]))}


@router.post(API + '/importar')
async def rota_importar(req: Request, file: UploadFile = File(...), chave: str = Form(''), titulo: str = Form(''), esfera: str = Form('federal'),
                        publicacao: str = Form(''), vigencia_inicio: str = Form(''), vigencia_fim: str = Form(''), orgao: str = Form(''),
                        fonte: str = Form(''), abrangencia: str = Form(''), nota: str = Form('')):
    u = _quem(req, admin=True)
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, 'Arquivo grande demais (máx. 25 MB).')
    for d in (publicacao, vigencia_inicio, vigencia_fim):
        if d and not re.match(r'^\d{4}-\d{2}-\d{2}$', d):
            raise HTTPException(422, 'Datas no formato AAAA-MM-DD.')
    try:
        texto = texto_do_arquivo(file.filename or '', data)
        with _db() as db:
            return importar(db, chave=chave or titulo, titulo=titulo, esfera=esfera, texto=texto, publicacao=publicacao, vigencia_inicio=vigencia_inicio,
                            vigencia_fim=vigencia_fim, orgao=orgao, fonte=fonte, abrangencia=abrangencia, nota=nota, por=u.get('email', ''))
    except ValueError as e:
        raise HTTPException(422, str(e))


# ------------------------------------------------------------------ v3.0.153: importar pelo endereço oficial
OFICIAIS = ('planalto.gov.br', 'in.gov.br', 'receita.fazenda.gov.br', 'gov.br', 'leg.br', 'jus.br')


def baixar_oficial(url: str) -> tuple[str, bytes]:
    """Baixa a página oficial (só domínios de governo). O servidor do escritório faz o download; nada vai para terceiros."""
    from urllib.parse import urlparse
    from urllib.request import Request as R, urlopen
    u = urlparse(url.strip())
    host = (u.hostname or '').lower()
    if u.scheme not in ('http', 'https') or not any(host == d or host.endswith('.' + d) for d in OFICIAIS):
        raise ValueError('Use o endereço oficial (planalto.gov.br, gov.br, leg.br, jus.br).')
    with urlopen(R(u.geturl(), headers={'User-Agent': 'Mozilla/5.0 (Saldovera; base de normas)'}), timeout=90) as r:
        data = r.read(40 * 1024 * 1024 + 1)
    if len(data) > 40 * 1024 * 1024:
        raise ValueError('Página grande demais.')
    nome = u.path.rsplit('/', 1)[-1] or 'pagina.html'
    return (nome if '.' in nome else nome + '.html'), data


@router.post(API + '/importar-url')
async def rota_importar_url(req: Request):
    u = _quem(req, admin=True)
    o = await req.json()
    for d in (o.get('publicacao'), o.get('vigencia_inicio'), o.get('vigencia_fim')):
        if d and not re.match(r'^\d{4}-\d{2}-\d{2}$', str(d)):
            raise HTTPException(422, 'Datas no formato AAAA-MM-DD.')
    try:
        nome, data = baixar_oficial(str(o.get('url') or ''))
        texto = texto_do_arquivo(nome, data)
        with _db() as db:
            r = importar(db, chave=o.get('chave') or o.get('titulo') or '', titulo=str(o.get('titulo') or ''), esfera=str(o.get('esfera') or 'federal'),
                         texto=texto, publicacao=str(o.get('publicacao') or ''), vigencia_inicio=str(o.get('vigencia_inicio') or ''),
                         vigencia_fim=str(o.get('vigencia_fim') or ''), orgao=str(o.get('orgao') or ''), fonte=str(o.get('url')),
                         abrangencia=str(o.get('abrangencia') or ''), nota=str(o.get('nota') or ''), por=u.get('email', ''))
    except ValueError as e:
        raise HTTPException(422, str(e))
    except OSError as e:
        raise HTTPException(502, f'Não consegui baixar a página oficial: {e}')
    return r

