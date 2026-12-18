"""Optional Chromium integration with controlled model replies and real HTTP/tools."""
import argparse
import json
import secrets
import tempfile
from pathlib import Path
from unittest.mock import patch

from rc_identity import IdentityStore
from rc59_research import Corpus
from test_rc_multiagent import ASSIGN, GOAL, RESEARCH, SCIENCE, SCOPES, encoded, server


def benchmark(browser_path, image=None):
    from playwright.sync_api import sync_playwright, expect
    checks = []
    with tempfile.TemporaryDirectory() as working:
        folder = Path(working)
        registry = IdentityStore(folder / "identities.sqlite")
        token, peer = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        registry.add("operator", SCOPES, token)
        registry.add("peer", {"agents", "science"}, peer)
        corpus = Corpus({"fixture.txt": "A quantum fixture with verifiable evidence."})
        with server(registry, folder / "workspaces", corpus) as port, sync_playwright() as pw:
            with patch("rc_multiagent.request_text", side_effect=encoded(ASSIGN, RESEARCH, SCIENCE)) as inference:
                browser = pw.chromium.launch(executable_path=browser_path, headless=True)
                try:
                    page = browser.new_page(viewport={"width": 1440, "height": 900})
                    page.set_default_timeout(10000)
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    assert page.goto(f"http://127.0.0.1:{port}/").status == 200
                    expect(page.get_by_text("Serviço local ativo", exact=True)).to_be_visible()

                    def login(credential, handle):
                        page.get_by_role("button", name="Entrar", exact=True).click()
                        page.get_by_label("Token de identidade").fill(credential)
                        page.get_by_role("button", name="Ligar", exact=True).click()
                        expect(page.get_by_role("button", name="Sair · " + handle, exact=True)).to_be_visible()

                    login(token, "operator")
                    page.get_by_role("button", name="Planos", exact=True).click()
                    page.get_by_label("Objetivo").fill(GOAL)
                    page.get_by_label("Modo", exact=True).select_option("team")
                    page.get_by_role("button", name="Propor plano", exact=True).click()
                    expect(page.get_by_text("Investigação · Pesquisa local", exact=True)).to_be_visible()
                    expect(page.get_by_text("Matemática e ciência · Cálculo exato", exact=True)).to_be_visible()
                    assert inference.call_count == 3
                    checks.append("two specialists visible after three separate controlled inferences")
                    expect(page.locator("#advance-plan")).to_be_disabled()
                    checks.append("no execution before save")
                    page.locator("#save-plan").click()
                    expect(page.locator("#advance-plan")).to_be_enabled()
                    expect(page.locator("#plan-details").get_by_text("Plano guardado", exact=True)).to_be_visible()
                    checks.append("save persists without tool execution")
                    plan_id = page.locator("#plan-details").get_by_text("Identificador ", exact=False).inner_text().split()[-1]
                    page.locator("#advance-plan").click()
                    expect(page.get_by_text("Investigação · Resultado da etapa", exact=True)).to_be_visible()
                    expect(page.get_by_text("Matemática e ciência · Resultado da etapa", exact=True)).to_have_count(0)
                    checks.append("first approval executes exactly one specialist step")
                    page.reload()
                    expect(page.get_by_text("Serviço local ativo", exact=True)).to_be_visible()
                    login(token, "operator")
                    page.get_by_role("button", name="Planos", exact=True).click()
                    page.get_by_label("Identificador", exact=True).fill(plan_id)
                    page.get_by_role("button", name="Abrir", exact=True).click()
                    expect(page.get_by_text("Plano recuperado.", exact=True)).to_be_visible()
                    page.locator("#advance-plan").click()
                    expect(page.get_by_text("Valor calculado: 8/3", exact=True)).to_be_visible()
                    expect(page.get_by_text("Matemática e ciência · Resultado da etapa", exact=True)).to_be_visible()
                    expect(page.locator("#advance-plan")).to_be_disabled()
                    checks.append("reload and resume preserves role metadata and exact calculation")
                    if image is not None:
                        page.screenshot(path=str(image), full_page=True)
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    checks.append("mobile layout")
                    page.get_by_role("button", name="Sair · operator", exact=True).click()
                    login(peer, "peer")
                    page.get_by_role("button", name="Planos", exact=True).click()
                    page.get_by_label("Identificador", exact=True).fill(plan_id)
                    page.get_by_role("button", name="Abrir", exact=True).click()
                    expect(page.get_by_text("O registo solicitado não está disponível.", exact=True)).to_be_visible()
                    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
                    checks.append("other identity denied and credentials absent from browser storage")
                    assert not errors, errors
                    checks.append("no uncaught browser errors")
                finally:
                    browser.close()
    return {"passed": len(checks), "total": 8, "checks": checks,
            "inference": "controlled local model responses; real HTTP, browser, persistence and tools"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--image", type=Path)
    args = parser.parse_args()
    report = benchmark(args.browser, args.image)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
    print(f"BROWSER: {report['passed']}/{report['total']}")


if __name__ == "__main__":
    main()
