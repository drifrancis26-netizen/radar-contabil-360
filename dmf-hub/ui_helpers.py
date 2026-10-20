"""Helpers de apresentação isolados do motor. Nunca alteram valores de origem."""
from __future__ import annotations
import hashlib
import json
import re
from html import escape
from pathlib import Path

STATUSES = ("CONCILIADO", "DIFERENÇA", "FALTA FONTE", "SEM EVIDÊNCIA")


def safe_html(value: object) -> str:
    return escape(str(value), quote=True)


def stable_signature(payload: object) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def export_filename(company: str, first: str, last: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", company)[:64] or "SEM_EMPRESA"
    return f"DMF_Conferencia_{safe}_{first}_{last}.zip"


def make_summary(result: dict) -> dict[str, int]:
    rows = result["resumo"]
    return {
        "comparacoes": len(rows),
        "conciliadas": sum(r["status"] == "CONCILIADO" for r in rows),
        "diferencas": sum(r["status"] == "DIFERENÇA" for r in rows),
        "sem_fonte": sum(r["status"] in ("FALTA FONTE", "SEM EVIDÊNCIA") for r in rows),
        "avisos": len(result["avisos"]),
    }


def template_path(name: str) -> Path:
    return Path(__file__).resolve().parent / "exemplos" / name
