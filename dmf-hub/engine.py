"""Núcleo determinístico de conferência fiscal x contábil. Sem IA decisória.
Valores monetários nunca passam por float; não grava documentos recebidos em disco.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET

VERSION = "0.1.0"
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_XLSX_INFLATED = 65 * 1024 * 1024
MAX_ROWS = 60_000
MAX_COLS = 160
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFF_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"m": MAIN_NS}
HEADERS = ["empresa", "estabelecimento", "competencia", "codigo", "valor", "documento"]

class ValidationError(ValueError):
    pass

@dataclass
class TableData:
    name: str
    sha256: str
    sheet: str
    columns: list[str]
    entries: list[tuple[int, dict[str, str]]]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm_key(v: object) -> str:
    t = unicodedata.normalize("NFKD", str(v or ""))
    return "".join(ch for ch in t if not unicodedata.combining(ch)).casefold().strip()


def parse_money(value: str, locale: str = "BR") -> Decimal:
    """Explicit decimal convention, reject ambiguous and scientific strings."""
    s = str(value or "").strip().replace("\u00a0", "").replace(" ", "")
    s = re.sub(r"^(R\$|BRL)", "", s, flags=re.I).strip()
    if not s:
        raise ValidationError("Valor monetário vazio")
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    if locale == "BR":
        # 1.234,56 / 1234,56 / 1234; 1.234 without comma is ambiguous.
        if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?", s):
            raise ValidationError(f"Valor inválido para padrão BR: {value!r}")
        if "." in s and "," not in s:
            raise ValidationError(f"Ponto sem vírgula decimal é ambíguo: {value!r}")
        s = s.replace(".", "").replace(",", ".")
    elif locale == "EN":
        if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", s):
            raise ValidationError(f"Valor inválido para padrão EN: {value!r}")
        if "," in s and "." not in s:
            raise ValidationError(f"Vírgula sem ponto decimal é ambígua: {value!r}")
        s = s.replace(",", "")
    else:
        raise ValidationError("Padrão decimal desconhecido")
    try:
        d = Decimal(s)
    except InvalidOperation as exc:
        raise ValidationError(f"Valor inválido: {value!r}") from exc
    if not d.is_finite():
        raise ValidationError("Valor não finito")
    return d


def parse_period(s: str) -> str:
    s = str(s or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}", s):
        y, m = map(int, s.split("-"))
    elif re.fullmatch(r"\d{2}/\d{4}", s):
        m, y = map(int, s.split("/"))
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            dt = datetime.strptime(s, "%Y-%m-%d")
        except ValueError as exc:
            raise ValidationError(f"Competência inválida: {s}") from exc
        y, m = dt.year, dt.month
    elif re.fullmatch(r"\d{2}/\d{2}/\d{4}", s):
        try:
            dt = datetime.strptime(s, "%d/%m/%Y")
        except ValueError as exc:
            raise ValidationError(f"Competência inválida: {s}") from exc
        y, m = dt.year, dt.month
    else:
        raise ValidationError(f"Competência inválida: {s!r}; use AAAA-MM ou MM/AAAA")
    if not (1900 <= y <= 2100 and 1 <= m <= 12):
        raise ValidationError(f"Competência fora do intervalo aceito: {s}")
    return f"{y:04d}-{m:02d}"


def periods_between(first: str, last: str) -> list[str]:
    a = parse_period(first)
    b = parse_period(last)
    i = int(a[:4])*12 + int(a[5:]) - 1
    j = int(b[:4])*12 + int(b[5:]) - 1
    if i > j or j-i > 35:
        raise ValidationError("Intervalo inválido (máximo 36 competências)")
    return [f"{k//12:04d}-{k%12+1:02d}" for k in range(i,j+1)]


def _decode_csv(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "cp850"):   # v3.0.180: DOS (cp850) das exportações antigas
        try:
            s = data.decode(encoding)
            if "\x00" in s:
                raise ValidationError("CSV contém byte NUL")
            return s
        except UnicodeDecodeError:
            pass
    raise ValidationError("Não foi possível interpretar a codificação do CSV")


def _csv_entries(data: bytes, sep: str = "auto") -> list[tuple[int,list[str]]]:
    decoded = _decode_csv(data)
    if sep == "auto":
        try:
            d = csv.Sniffer().sniff(decoded[:8000], delimiters=";,\t|")
            sep = d.delimiter
        except csv.Error:
            sep = ";"
    rdr = csv.reader(io.StringIO(decoded), delimiter=sep, strict=True)
    out = []
    for row in rdr:
        if len(out) >= MAX_ROWS + 50:
            raise ValidationError("Limite de linhas excedido")
        if len(row) > MAX_COLS:
            raise ValidationError("Limite de colunas excedido")
        out.append((rdr.line_num, [str(c) for c in row]))
    return out


def _xlsx_zip(data: bytes) -> zipfile.ZipFile:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationError("Arquivo excede o limite de 15 MB")
    z = zipfile.ZipFile(io.BytesIO(data))
    files = z.infolist()
    if len(files) > 2500 or sum(f.file_size for f in files) > MAX_XLSX_INFLATED:
        z.close()
        raise ValidationError("Arquivo Excel excede os limites de segurança")
    if any(f.filename.startswith("xl/vbaProject") for f in files):
        z.close()
        raise ValidationError("Excel com macros não é aceito")
    return z


def _sheet_metadata(z: zipfile.ZipFile) -> list[tuple[str,str]]:
    root = ET.fromstring(z.read("xl/workbook.xml"))
    relroot = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rels = {r.get("Id"): r.get("Target") for r in relroot.findall(f"{{{PKG_NS}}}Relationship")}
    out = []
    for sh in root.findall("m:sheets/m:sheet", NS):
        rid = sh.get(f"{{{OFF_NS}}}id")
        target = rels.get(rid)
        if not target:
            continue
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target
        parts = []
        for part in PurePosixPath(path).parts:
            if part == "..":
                if not parts: raise ValidationError("Caminho de aba inválido")
                parts.pop()
            elif part not in (".", ""):
                parts.append(part)
        out.append((sh.get("name",""), "/".join(parts)))
    return out


def list_sheets(data: bytes, filename: str) -> list[str]:
    if not filename.lower().endswith(".xlsx"):
        return ["CSV"]
    try:
        with _xlsx_zip(data) as z:
            return [name for name,_ in _sheet_metadata(z)]
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise ValidationError(f"XLSX inválido: {exc}") from exc


def _xlsx_entries(data: bytes, sheet: str) -> list[tuple[int,list[str]]]:
    with _xlsx_zip(data) as z:
        sheets = dict(_sheet_metadata(z))
        if sheet not in sheets:
            raise ValidationError("Aba solicitada não existe")
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            ss = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in ss.findall("m:si", NS):
                shared.append("".join(n.text or "" for n in si.iter(f"{{{MAIN_NS}}}t")))
        xml = z.read(sheets[sheet])
        root = ET.fromstring(xml)
        res = []
        for row in root.findall(".//m:sheetData/m:row", NS):
            cells = {}
            for c in row.findall("m:c", NS):
                ref = c.get("r", "")
                mt = re.match(r"([A-Z]+)", ref)
                if not mt: continue
                idx = 0
                for ch in mt.group(1): idx = idx * 26 + ord(ch) - 64
                idx -= 1
                if idx >= MAX_COLS:
                    raise ValidationError("Planilha excede o limite de colunas")
                if c.find("m:f", NS) is not None:
                    raise ValidationError(f"Fórmula identificada em {sheet}!{ref}; exporte os valores de origem, sem fórmulas")
                t = c.get("t")
                v = c.find("m:v", NS)
                if t == "inlineStr":
                    val = "".join(x.text or "" for x in c.findall(".//m:is/m:t", NS))
                elif v is None:
                    val = ""
                elif t == "s":
                    sid = int(v.text or "-1")
                    if sid < 0 or sid >= len(shared):
                        raise ValidationError("Índice de texto Excel inválido")
                    val = shared[sid]
                elif t in ("e", "str") and (v.text or "").startswith("#"):
                    raise ValidationError(f"Erro Excel em {sheet}!{ref}")
                else:
                    val = v.text or ""
                cells[idx] = str(val)
            if cells:
                width = max(cells)+1
                res.append((int(row.get("r", len(res)+1)), [cells.get(i, "") for i in range(width)]))
                if len(res) > MAX_ROWS+50:
                    raise ValidationError("Limite de linhas excedido")
        return res


def read_table(data: bytes, filename: str, sheet: str = "CSV", header_line: int = 1, delimiter: str = "auto") -> TableData:
    if not data:
        raise ValidationError("Arquivo vazio")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationError("Arquivo excede o limite de 15 MB")
    filename = filename.rsplit("/",1)[-1].rsplit("\\",1)[-1]
    if filename.lower().endswith(".csv"):
        matrix = _csv_entries(data, delimiter)
        sheet = "CSV"
    elif filename.lower().endswith(".xlsx"):
        matrix = _xlsx_entries(data, sheet)
    else:
        raise ValidationError("Formato não suportado: use CSV ou XLSX (sem macros)")
    candidates = [row for line,row in matrix if line == header_line]
    if not candidates:
        raise ValidationError(f"Cabeçalho não encontrado na linha {header_line}")
    names = [c.strip() for c in candidates[0]]
    if len(names) != len(set(names)) or any(not n for n in names):
        raise ValidationError("Cabeçalho com colunas duplicadas ou vazias")
    entries=[]
    for line, row in matrix:
        if line <= header_line or not any(x.strip() for x in row): continue
        if len(row) > len(names):
            if any(x.strip() for x in row[len(names):]):
                raise ValidationError(f"Linha {line} tem mais colunas que o cabeçalho")
        if len(entries) >= MAX_ROWS:
            raise ValidationError("Limite de 60.000 linhas excedido")
        entries.append((line, {names[i]: row[i] if i < len(row) else "" for i in range(len(names))}))
    if not entries:
        raise ValidationError("Sem lançamentos após o cabeçalho")
    return TableData(filename,digest(data),sheet,names,entries)


def clean_code(s: object) -> str:
    s = str(s or "").strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s.upper()


def validate_rules(rules: list[dict]) -> list[dict]:
    if not rules:
        raise ValidationError("Informe pelo menos um grupo de conciliação")
    normalized=[]
    seen_f=set(); seen_c=set(); keys=set()
    for r in rules:
        key = str(r.get("grupo", "")).strip().upper()
        if not key or key in keys:
            raise ValidationError("Grupos vazios ou repetidos")
        keys.add(key)
        fs = [clean_code(x) for x in str(r.get("codigos_fiscais", "")).split(";") if str(x).strip()]
        cs = [clean_code(x) for x in str(r.get("contas_contabeis", "")).split(";") if str(x).strip()]
        if not fs or not cs:
            raise ValidationError(f"Grupo {key}: falta código fiscal ou conta contábil")
        if any(x in seen_f for x in fs) or any(x in seen_c for x in cs):
            raise ValidationError("Um código não pode pertencer a dois grupos no mesmo lado")
        seen_f.update(fs);seen_c.update(cs)
        sf = int(r.get("sinal_fiscal", 1));sc = int(r.get("sinal_contabil", 1))
        if sf not in (-1,1) or sc not in (-1,1):
            raise ValidationError("Sinais devem ser +1 ou -1")
        normalized.append({"grupo":key,"codigos_fiscais":fs,"contas_contabeis":cs,"sinal_fiscal":sf,"sinal_contabil":sc,"operacional":bool(r.get("operacional",True))})
    return normalized


def br_decimal(d: Decimal) -> str:
    s = format(d,"f")
    neg = s.startswith("-")
    if neg: s=s[1:]
    integer,_,frac=s.partition(".")
    pieces=[]
    while integer:
        pieces.insert(0,integer[-3:]); integer=integer[:-3]
    return ("-" if neg else "") + ".".join(pieces or ["0"]) + (","+frac if frac else "")


def _prepare_source(table: TableData, columns: dict[str,str], scope: dict, signs: dict, locale: str, source: str, periods: set[str]):
    required = ("empresa","estabelecimento","competencia","codigo","valor")
    for f in required:
        if not columns.get(f) or columns[f] not in table.columns:
            raise ValidationError(f"{source}: coluna obrigatória não mapeada: {f}")
    doc_field=columns.get("documento")
    errors=[]; warnings=[]; normalized=[]; duplicates=Counter(); unused=[]
    expected_company=scope["empresa"].strip().upper()
    expected_unit=scope["estabelecimento"].strip().upper()
    if not expected_company or not expected_unit:
        raise ValidationError("Empresa e estabelecimento obrigatórios")
    for line,r in table.entries:
        try:
            company=str(r[columns["empresa"]]).strip().upper()
            unit=str(r[columns["estabelecimento"]]).strip().upper()
            if company!=expected_company or unit!=expected_unit:
                raise ValidationError(f"Empresa/estabelecimento divergente ({company}/{unit}); arquivo misto é bloqueado")
            period=parse_period(r[columns["competencia"]])
            code=clean_code(r[columns["codigo"]])
            if not code:
                raise ValidationError("Código vazio")
            amt=parse_money(r[columns["valor"]],locale)
            doc=str(r[doc_field]).strip() if doc_field and doc_field in r else ""
            obj={"fonte":source,"arquivo":table.name,"aba":table.sheet,"linha":line,"empresa":company,"estabelecimento":unit,"competencia":period,"codigo":code,"valor_original":str(r[columns["valor"]]),"valor":amt,"documento":doc}
            if period not in periods:
                unused.append(obj);continue
            if code not in signs:
                unused.append(obj);continue
            group,sign=signs[code]
            obj["grupo"]=group
            obj["sinal"]=sign
            obj["valor_conciliacao"]=amt*sign
            normalized.append(obj)
            if amt.as_tuple().exponent < -2:
                warnings.append({"severidade":"ATENÇÃO","origem":source,"linha":line,"tipo":"PRECISÃO","detalhe":f"Valor com mais de 2 decimais preservado integralmente: {amt}"})
            if doc:
                fingerprint=(period,code,str(amt),doc)
                duplicates[fingerprint]+=1
        except (ValidationError, KeyError) as exc:
            errors.append({"severidade":"BLOQUEIO","origem":source,"linha":line,"tipo":"DADO_INVÁLIDO","detalhe":str(exc)})
    for finger,n in duplicates.items():
        if n>1:
            warnings.append({"severidade":"ATENÇÃO","origem":source,"linha":"","tipo":"POSSÍVEL_REPETIÇÃO","detalhe":f"Ocorrências idênticas na mesma fonte: {n}; competência {finger[0]}, código {finger[1]}, documento {finger[3]} (nenhuma excluída)"})
    if unused:
        warnings.append({"severidade":"ATENÇÃO","origem":source,"linha":"","tipo":"FORA_ESCOPO","detalhe":f"{len(unused)} linhas fora das regras ou do período, não somadas (consultar rastreabilidade)."})
    return normalized, unused, errors, warnings


def reconcile(fiscal: TableData, accounting: TableData, fiscal_cols:dict, contabil_cols:dict, scope:dict, rules:list[dict], locale_fiscal="BR",locale_contabil="BR") -> dict:
    valid_rules=validate_rules(rules)
    all_months=periods_between(scope["inicio"],scope["fim"])
    months=set(all_months)
    fcode={code:(r["grupo"],r["sinal_fiscal"]) for r in valid_rules for code in r["codigos_fiscais"]}
    ccode={code:(r["grupo"],r["sinal_contabil"]) for r in valid_rules for code in r["contas_contabeis"]}
    fa,fu,fe,fw=_prepare_source(fiscal,fiscal_cols,scope,fcode,locale_fiscal,"FISCAL",months)
    ca,cu,ce,cw=_prepare_source(accounting,contabil_cols,scope,ccode,locale_contabil,"CONTÁBIL",months)
    if fe or ce:
        raise ValidationError(f"Conferência BLOQUEADA. {len(fe)+len(ce)} erros.\n" + "\n".join(f"{x['origem']} linha {x['linha']}: {x['detalhe']}" for x in (fe+ce)[:25]))
    totals=defaultdict(lambda: [Decimal("0"),0])
    by_doc=defaultdict(lambda: [Decimal("0"),0])
    by_code=defaultdict(lambda: [Decimal("0"),0])
    for idx,lines in enumerate((fa,ca)):
        for r in lines:
            totals[(r["competencia"],r["grupo"],idx)][0]+=r["valor_conciliacao"]
            totals[(r["competencia"],r["grupo"],idx)][1]+=1
            by_code[(r["competencia"],r["grupo"],r["codigo"],idx)][0]+=r["valor_conciliacao"]
            by_code[(r["competencia"],r["grupo"],r["codigo"],idx)][1]+=1
            if r["documento"]:
                by_doc[(r["competencia"],r["grupo"],r["documento"],idx)][0]+=r["valor_conciliacao"]
                by_doc[(r["competencia"],r["grupo"],r["documento"],idx)][1]+=1
    summary=[]
    for p in all_months:
        for r in valid_rules:
            grp=r["grupo"]
            f,nf=totals[(p,grp,0)]
            c,nc=totals[(p,grp,1)]
            status=("SEM EVIDÊNCIA" if not nf and not nc else
                    "FALTA FONTE" if not nf or not nc else
                    "CONCILIADO" if f==c else "DIFERENÇA")
            summary.append({"competencia":p,"grupo":grp,"fiscal":f,"contabil":c,"diferenca":f-c,"linhas_fiscais":nf,"linhas_contabeis":nc,"status":status,"operacional":r["operacional"]})
    doc_comparison=[]
    # Comparação documental é orientativa: códigos e agrupamentos podem ter granularidade distinta.
    dk=sorted({(p,g,doc) for p,g,doc,side in by_doc})
    for p,g,doc in dk:
        f,nf=by_doc[(p,g,doc,0)]; c,nc=by_doc[(p,g,doc,1)]
        doc_comparison.append({"competencia":p,"grupo":g,"documento":doc,"fiscal":f,"contabil":c,"diferenca":f-c,"status":"CONCILIADO" if nf and nc and f==c else "PENDENTE","linhas_fiscais":nf,"linhas_contabeis":nc})
    ignored = [{"origem":r["fonte"],"arquivo":r["arquivo"],"aba":r["aba"],"linha":r["linha"],"competencia":r["competencia"],"codigo":r["codigo"],"valor_original":r["valor_original"],"motivo":"fora da competência" if r["competencia"] not in months else "código sem regra"} for r in fu+cu]
    trace=[{k:(str(v) if isinstance(v,Decimal) else v) for k,v in r.items()} for r in fa+ca]
    project={k:str(scope[k]).strip() for k in ("empresa","estabelecimento","inicio","fim")}
    proof={"versao":VERSION,"gerado_em_utc":datetime.now(timezone.utc).isoformat(),"escopo":project,"fontes":[{"tipo":"FISCAL","arquivo":fiscal.name,"aba":fiscal.sheet,"sha256":fiscal.sha256,"linhas_lidas":len(fiscal.entries)},{"tipo":"CONTABIL","arquivo":accounting.name,"aba":accounting.sheet,"sha256":accounting.sha256,"linhas_lidas":len(accounting.entries)}],"colunas":{"fiscal":fiscal_cols,"contabil":contabil_cols},"regras":valid_rules,"padrao_decimal":{"fiscal":locale_fiscal,"contabil":locale_contabil},"linhas_incluidas":len(trace),"linhas_fora_escopo":len(ignored),"pendencias":sum(x["status"]!="CONCILIADO" for x in summary),"total_conciliado":all(x["status"]=="CONCILIADO" for x in summary),"aviso":"Nenhuma escrituração ou importação realizada. A ausência de linhas não equivale a saldo zero confirmado."}
    proof["parametros_sha256"]=digest(json.dumps({k:v for k,v in proof.items() if k not in ("gerado_em_utc","parametros_sha256")},ensure_ascii=False,sort_keys=True).encode())
    return {"resumo":summary,"documentos":doc_comparison,"rastreabilidade":trace,"excluidos":ignored,"avisos":fw+cw,"evidencia":proof}


def csv_bytes(records: list[dict], keys: list[str]) -> bytes:
    io_ = io.StringIO(newline="")
    writer=csv.DictWriter(io_,fieldnames=keys,delimiter=";",extrasaction="ignore")
    writer.writeheader()
    for row in records:
        safe = {}
        for k in keys:
            val = row.get(k, "")
            val = format(val, "f") if isinstance(val, Decimal) else ("" if val is None else str(val))
            # Evita fórmulas executáveis ao abrir CSV no Excel/LibreOffice.
            # Para reconstrução bit a bit do conteúdo de origem, consulte o JSON de rastreabilidade.
            if val and val.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) and not (k in ("fiscal", "contabil", "diferenca", "valor", "valor_conciliacao", "sinal", "linhas_fiscais", "linhas_contabeis") and re.fullmatch(r"-?\d+(?:\.\d+)?", val)):
                val = "'" + val
            safe[k] = val
        writer.writerow(safe)
    return io_.getvalue().encode("utf-8-sig")


def export_zip(result: dict) -> bytes:
    result_summary=result["resumo"]
    summary_fields=["competencia","grupo","fiscal","contabil","diferenca","linhas_fiscais","linhas_contabeis","status","operacional"]
    doc_fields=["competencia","grupo","documento","fiscal","contabil","diferenca","status","linhas_fiscais","linhas_contabeis"]
    audit_fields=["fonte","arquivo","aba","linha","empresa","estabelecimento","competencia","grupo","codigo","valor_original","valor","documento","sinal","valor_conciliacao"]
    ignored_fields=["origem","arquivo","aba","linha","competencia","codigo","valor_original","motivo"]
    issues_fields=["severidade","origem","linha","tipo","detalhe"]
    d=io.BytesIO()
    with zipfile.ZipFile(d,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in [
            ("01_resumo_mensal.csv",csv_bytes(result_summary,summary_fields)),
            ("02_documentos_indicativos.csv",csv_bytes(result["documentos"],doc_fields)),
            ("03_rastreabilidade.csv",csv_bytes(result["rastreabilidade"],audit_fields)),
            ("04_fora_escopo.csv",csv_bytes(result["excluidos"],ignored_fields)),
            ("05_alertas.csv",csv_bytes(result["avisos"],issues_fields)),
            ("06_manifesto_auditoria.json",json.dumps(result["evidencia"],ensure_ascii=False,indent=2).encode("utf-8")),
            ("07_relatorio.html",html_report(result).encode("utf-8")),
            ("08_rastreabilidade_original.json",json.dumps(result["rastreabilidade"],ensure_ascii=False,indent=2).encode("utf-8"))
        ]:
            z.writestr(name,data)
    return d.getvalue()


def html_report(result:dict)->str:
    def e(v):
        return escape(br_decimal(v) if isinstance(v,Decimal) else str(v))
    lines=[]
    for r in result["resumo"]:
        lines.append("<tr>"+"".join(f"<td>{e(r[k])}</td>" for k in ("competencia","grupo","fiscal","contabil","diferenca","status"))+"</tr>")
    data=result["evidencia"]
    source_rows="".join(f"<li>{e(x['tipo'])} · {e(x['arquivo'])} · SHA-256 {e(x['sha256'])}</li>" for x in data["fontes"])
    return f'''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>DMF Hub · Conferência</title>
<style>body{{font:14px Arial,sans-serif;max-width:1100px;margin:40px auto;color:#172f3d}}h1{{color:#0f607d}}table{{width:100%;border-collapse:collapse}}td,th{{border-bottom:1px solid #d7dfe3;padding:9px;text-align:left}}th{{background:#e9f4f8}}.small{{font-size:12px;color:#526775}}</style>
<h1>Conferência fiscal × contábil</h1><p>Empresa: <b>{e(data['escopo']['empresa'])}</b> · Estabelecimento: <b>{e(data['escopo']['estabelecimento'])}</b> · Intervalo: <b>{e(data['escopo']['inicio'])} a {e(data['escopo']['fim'])}</b></p>
<p>Competências/grupos pendentes: <b>{data['pendencias']}</b>. Um resultado conciliado não substitui validação documental e de critérios.</p>
<table><thead><tr><th>Competência</th><th>Grupo</th><th>Fiscal</th><th>Contábil</th><th>Diferença</th><th>Status</th></tr></thead><tbody>{''.join(lines)}</tbody></table>
<h3>Proveniência</h3><ul>{source_rows}</ul><p class="small">Gerado em {e(data['gerado_em_utc'])}. Hash dos parâmetros {e(data['parametros_sha256'])}.</p>
<p class="small">Sem lançamentos, ajustes de valores, exclusão automática ou acesso direto ao sistema contábil/MV. A comparação documental é indicativa.</p></html>'''


GRAOS_PRESET = [
 {"grupo":"VENDAS", "codigos_fiscais":"5000;5001;5002;6000;6001;6002", "contas_contabeis":"408", "sinal_fiscal":1,"sinal_contabil":1,"operacional":True},
 {"grupo":"SERVIÇOS", "codigos_fiscais":"5651", "contas_contabeis":"411", "sinal_fiscal":1,"sinal_contabil":1,"operacional":True},
 {"grupo":"DEVOLUÇÕES", "codigos_fiscais":"1402", "contas_contabeis":"417", "sinal_fiscal":1,"sinal_contabil":1,"operacional":True},
 {"grupo":"IMOBILIZADO — SEGREGADO", "codigos_fiscais":"6902", "contas_contabeis":"2334", "sinal_fiscal":1,"sinal_contabil":1,"operacional":False},
]
