from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_pdf_parser_has_no_fitz_dependency():
    source=(ROOT / "dominio_pdf.py").read_text(encoding="utf-8")
    assert "import fitz" not in source
    assert "import pymupdf" not in source
    deps=(ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "pymupdf" not in deps
    assert "pdfplumber" in deps
