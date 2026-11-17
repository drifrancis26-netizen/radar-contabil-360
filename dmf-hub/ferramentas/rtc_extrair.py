"""v3.0.154 — Extrai as tabelas oficiais da Reforma Tributária do Consumo (CST, cClassTrib, reduções, anexos por NCM/NBS,
alíquotas de referência) da calculadora publicada pela Receita Federal (github.com/ReceitaFederal/calculadora-rtc-regime-regular,
licença MIT) para dados_publicos/rtc_rfb.json.gz, que o Saldovera lê sem precisar de Java.

Uso (quando a Receita publicar nova versão):
    git clone --depth 1 https://github.com/ReceitaFederal/calculadora-rtc-regime-regular /tmp/rtc
    python ferramentas/rtc_extrair.py /tmp/rtc
Depois rode os testes (integrated_tests/test_rtc_v3154.py) e gere o pacote normalmente.
"""
import glob, gzip, json, os, re, sqlite3, subprocess, sys, tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / 'dados_publicos' / 'rtc_rfb.json.gz'


def montar_banco(repo: Path) -> sqlite3.Connection:
    sql = repo / 'flyway' / 'sql'
    arqs = [sql / 'criacao' / 'beforeMigrate.sql', *sorted((sql / 'criacao').glob('B*.sql'))]
    arqs += sorted((sql / 'manutencao').glob('V*.sql'), key=lambda f: int(re.search(r'V(\d+)', f.name).group(1)))
    arqs.append(sql / 'criacao' / 'afterMigrate.sql')
    db = sqlite3.connect(':memory:')
    db.execute('PRAGMA foreign_keys=OFF')      # a ordem de carga das migrações cria órfãos temporários; conferido ao final
    for a in arqs:
        db.executescript(re.sub(r'PRAGMA\s+foreign_keys\s*=\s*ON\s*;?', '', a.read_text(encoding='utf-8'), flags=re.I))
    orfaos = db.execute('PRAGMA foreign_key_check').fetchall()
    if orfaos:
        raise SystemExit(f'Base da Receita com {len(orfaos)} referências quebradas; não extraí.')
    return db


def extrair(db: sqlite3.Connection, origem: str) -> dict:
    q = lambda s, *a: db.execute(s, a).fetchall()
    vig = lambda i, f: [i or '', f or '']
    trib = {r[0]: r[1] for r in q('SELECT TBTO_ID, TBTO_SIGLA FROM TRIBUTO')}
    dfe = {r[0]: r[1] for r in q('SELECT TPDF_ID, TPDF_TIPO FROM TIPO_DFE')}
    cst = {}
    for cd, d, i, f, *_ in q('SELECT SITR_CD, SITR_DESCRICAO, SITR_INICIO_VIGENCIA, SITR_FIM_VIGENCIA FROM SITUACAO_TRIBUTARIA'):
        cst.setdefault(cd, []).append({'d': d, 'vig': vig(i, f)})
    fund = {}
    for cl, t, ref in q('SELECT fc.FDCL_CLTR_ID, fl.FDLG_TEXTO_CURTO, fl.FDLG_TEXTO FROM FUNDAMENTACAO_CLASSIFICACAO fc '
                        'JOIN FUNDAMENTACAO_LEGAL fl ON fl.FDLG_ID = fc.FDCL_FDLG_ID'):
        fund.setdefault(cl, []).append(((t or '').strip(), re.sub(r'\s+', ' ', (ref or '').replace('\\n', ' ')).strip()[:400]))
    red = {}
    for cl, tb, v, i, f in q('SELECT PERE_CLTR_ID, PERE_TBTO_ID, PERE_VALOR, PERE_INICIO_VIGENCIA, PERE_FIM_VIGENCIA FROM PERCENTUAL_REDUCAO'):
        red.setdefault(cl, []).append({'t': trib.get(tb, str(tb)), 'p': v, 'vig': vig(i, f)})
    tdc = {}
    for cl, td in q('SELECT TDCL_CLTR_ID, TDCL_TPDF_ID FROM TIPO_DFE_CLASSIFICACAO WHERE TDCL_FIM_VIGENCIA IS NULL OR TDCL_FIM_VIGENCIA >= date("now")'):
        tdc.setdefault(cl, set()).add(dfe.get(td))
    ccl = {}
    for (cid, cd, d, tipo, nom, i, f, anx, cb, ib, sitr) in q(
            'SELECT ct.CLTR_ID, ct.CLTR_CD, ct.CLTR_DESCRICAO, ct.CLTR_TIPO_ALIQUOTA, ct.CLTR_NOMENCLATURA, ct.CLTR_INICIO_VIGENCIA, '
            'ct.CLTR_FIM_VIGENCIA, ct.CLTR_ANEXO, ct.CLTR_IN_APROPRIACAO_CREDITOS_ADQUIRENTES_CBS, '
            'ct.CLTR_IN_APROPRIACAO_CREDITOS_ADQUIRENTES_IBS, s.SITR_CD FROM CLASSIFICACAO_TRIBUTARIA ct '
            'JOIN SITUACAO_TRIBUTARIA s ON s.SITR_ID = ct.CLTR_SITR_ID'):
        f0 = (fund.get(cid) or [('', '')])[0]
        ccl.setdefault(cd, []).append({
            'id': cid, 'd': re.sub(r'\s+', ' ', d or '').strip(), 'cst': sitr, 'tipo': tipo or '', 'nom': nom or '',
            'anexo': (anx or '').strip(), 'cred': [bool(cb), bool(ib)], 'red': red.get(cid, []),
            'dfe': sorted(x for x in tdc.get(cid, ()) if x is not None), 'fund': f0[0], 'fund_txt': f0[1], 'vig': vig(i, f)})
    anexo = {r[0]: f'Anexo {r[1]}, item {r[2]}' for r in q('SELECT ANXO_ID, ANXO_NUMERO, ANXO_NUMERO_ITEM FROM ANEXO')}
    exc = {}
    for ncm, na in q('SELECT ENCM_NCM_CD, ENCM_NCMA_ID FROM EXCECAO_NCM_APLICAVEL WHERE ENCM_FIM_VIGENCIA IS NULL'):
        exc.setdefault(na, []).append(ncm)
    ncm_ap = [[ncm, cl, anexo.get(ax, ''), exc.get(nid, []), *vig(i, f)] for nid, ncm, cl, ax, i, f in
              q('SELECT NCMA_ID, NCMA_NCM_CD, NCMA_CLTR_ID, NCMA_ANXO_ID, NCMA_INICIO_VIGENCIA, NCMA_FIM_VIGENCIA FROM NCM_APLICAVEL')]
    nbs_ap = [[nbs, cl, anexo.get(ax, ''), [], *vig(i, f)] for nbs, cl, ax, i, f in
              q('SELECT NBSA_NBS_CD, NBSA_CLTR_ID, NBSA_ANXO_ID, NBSA_INICIO_VIGENCIA, NBSA_FIM_VIGENCIA FROM NBS_APLICAVEL')]
    aliq = [{'t': trib.get(tb, str(tb)), 'p': v, 'vig': vig(i, f)} for v, i, f, tb in
            q('SELECT ALRE_VALOR, ALRE_INICIO_VIGENCIA, ALRE_FIM_VIGENCIA, ALRE_TBTO_ID FROM ALIQUOTA_REFERENCIA')]
    ncm_d = {}
    cols = [c[1] for c in db.execute('PRAGMA table_info(NCM)')]
    cc, cdsc = next((c for c in cols if c.endswith('_CD')), None), next((c for c in cols if 'DESCR' in c), None)
    if cc and cdsc:
        ncm_d = {a: re.sub(r'\s+', ' ', b or '').strip()[:160] for a, b in q(f'SELECT {cc}, {cdsc} FROM NCM') if a}
    cols = [c[1] for c in db.execute('PRAGMA table_info(NBS)')]
    cc, cdsc = next((c for c in cols if c.endswith('_CD')), None), next((c for c in cols if 'DESCR' in c), None)
    nbs_d = {a: re.sub(r'\s+', ' ', b or '').strip()[:160] for a, b in q(f'SELECT {cc}, {cdsc} FROM NBS') if a} if cc and cdsc else {}
    ver = q('SELECT VRBD_VERSAO_BASE_DADO, VRBD_DATA, VRBD_DESCRICAO FROM VERSAO_BASE_DADO ORDER BY VRBD_ID DESC LIMIT 1')[0]
    return {'versao': ver[0], 'data': (ver[1] or '')[:10], 'descricao': ver[2], 'origem': origem,
            'fonte': 'Receita Federal — calculadora-rtc-regime-regular (licença MIT)',
            'cst': cst, 'cclass': ccl, 'ncm_ap': ncm_ap, 'nbs_ap': nbs_ap, 'aliq_ref': aliq, 'ncm': ncm_d, 'nbs': nbs_d}


def main(repo):
    repo = Path(repo)
    try:
        origem = subprocess.run(['git', 'log', '-1', '--format=%h %cs'], cwd=repo, capture_output=True, text=True).stdout.strip()
    except Exception:
        origem = ''
    dados = extrair(montar_banco(repo), origem)
    DESTINO.parent.mkdir(exist_ok=True)
    with gzip.open(DESTINO, 'wt', encoding='utf-8', compresslevel=9) as f:
        json.dump(dados, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{DESTINO.name}: base {dados["versao"]} ({dados["data"]}), {len(dados["cclass"])} cClassTrib, '
          f'{len(dados["ncm_ap"])} NCM em anexos, {DESTINO.stat().st_size // 1024} KB')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/tmp/rtc')
