"""Smoke test of the migrated Radar Contábil 360 Pro shell.

Run with a Vite server already started, for example:
  python tests/migration_browser_smoke.py http://127.0.0.1:5173/
"""
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173/"
FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
PREVIEW = Path("/workspace/shared/radar-preview-loaded.png")


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        executable_path="/usr/bin/chromium",
        headless=True,
        args=["--no-sandbox"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    page.goto(URL, wait_until="commit")
    page.wait_for_timeout(1200)
    expect(page).to_have_title("Radar Contábil 360")
    expect(page.locator(".tab")).to_have_count(7)
    expect(page.locator("#heroTitle")).to_contain_text("Análise contábil")

    # Histórico isolado remains explicitly limited until the Balancete arrives.
    page.locator("#compFile").set_input_files(FIXTURES / "comparativo.csv")
    expect(page.locator("#compStatus")).to_contain_text("11 linhas")
    expect(page.locator("#modeNotice")).to_contain_text("Somente Comparativo")
    expect(page.locator("#kpis")).to_contain_text("Balancete")
    expect(page.locator("#kpis")).to_contain_text("—")

    # Full analysis: Balancete drives saldo/nature and Comparativo drives history.
    page.locator("#balFile").set_input_files(FIXTURES / "balancete.csv")
    expect(page.locator("#balStatus")).to_contain_text("11 linhas")
    expect(page.locator("#modeNotice")).to_contain_text("Análise completa ativa")
    expect(page.locator("#accounts tbody tr")).to_have_count(11)
    expect(page.locator("#pendingTable")).to_contain_text("Banco em revisão")
    expect(page.locator("#resultChart")).to_be_visible()

    # Account drawer and persisted review.
    page.locator('.tab[data-tab="contas"]').click()
    page.locator('#accounts tr[data-account-code="1.2"]').click()
    expect(page.locator("#drawer")).to_have_class("drawer on")
    expect(page.locator("#drawerTitle")).to_contain_text("Banco em revisão")
    page.locator("#reviewStatus").select_option(label="Concluído")
    page.locator("#reviewNote").fill("Validado no smoke test")
    page.locator("#saveReview").click()
    expect(page.locator("#reviewSaved")).to_contain_text("Salvo")
    page.locator("#closeDrawer").click()

    # Navigation renders every production area without losing the loaded model.
    for tab, panel in {
        "contas": "#contas",
        "pendencias": "#pendencias",
        "conciliacao": "#conciliacao",
        "mudancas": "#mudancas",
        "relatorio": "#relatorio",
        "salvos": "#salvos",
        "dashboard": "#dashboard",
    }.items():
        page.locator(f'.tab[data-tab="{tab}"]').click()
        expect(page.locator(panel)).not_to_have_class("hidden")

    # Closing persistence and workbook export are wired to the migrated state.
    page.locator("#saveClosing").click()
    page.locator('.tab[data-tab="salvos"]').click()
    expect(page.locator("#savedList")).to_contain_text("2026-01")
    with page.expect_download() as download_info:
        page.locator("#exportXlsx").click()
    download = download_info.value
    assert download.suggested_filename.endswith(".xlsx")

    page.locator("#presentationBtn").click()
    expect(page.locator("body")).to_have_class("presentation")
    expect(page.locator("#presentationBtn")).to_contain_text("Sair")
    page.locator("#presentationBtn").click()

    # The production responsive layout remains usable on a narrow screen.
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    expect(page.locator(".sidebar")).to_be_visible()

    page.screenshot(path=str(PREVIEW), full_page=True)
    assert not errors, errors
    browser.close()

print("PASS: shell, upload, Balancete/Comparativo, charts, drawer review, navigation, saved closing and XLSX export.")
