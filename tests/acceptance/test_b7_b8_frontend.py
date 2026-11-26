"""B7 Frontend and B8 3D view.

B7: npm ci, build and lint pass; clicking Run in a real browser shows real rounds from the API;
    no timer-driven fake progress, no hard-coded score or RMSD values.
B8: the structure view renders the latest round's PDB with 3Dmol.js, coloured by pLDDT,
    and updates every round.

UI contract: a button named "Run..." starts a live run, a button named "Replay..." plays the
backup; each round is an element with data-testid="round-entry", data-round and data-mutation;
the 3D view is data-testid="structure-view" with data-round (the round whose PDB is shown,
0 for the start) and data-color-by="plddt". The API base URL comes from NEXT_PUBLIC_API_URL.
"""
import io
import json
import os
import re
import subprocess

import httpx
import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

from conftest import BACKUP, FRONTEND, free_port, start_api, stop, wait_http

FAKE_PATTERNS = [
    (re.compile(r"setInterval|setTimeout"), "timer-driven updates"),
    (re.compile(r"Math\.random"), "random fake values"),
    (re.compile(r"RMSD|Å", re.I), "RMSD display without a reference structure"),
    (re.compile(r"""["'>`]\s*\d{1,3}\.\d+\s*(%|["'<`])"""), "hard-coded score literal"),
]


def npm(*args, env=None, timeout=900):
    return subprocess.run(["npm", *args], cwd=FRONTEND, env=env, capture_output=True, text=True, timeout=timeout)


@pytest.fixture(scope="module")
def stack():
    api_proc, api_url = start_api()
    env = dict(os.environ, NEXT_PUBLIC_API_URL=api_url)
    results = {"ci": npm("ci", env=env)}
    results["build"] = npm("run", "build", env=env)
    results["lint"] = npm("run", "lint", env=env)
    web_proc = None
    web_url = None
    if all(r.returncode == 0 for r in results.values()):
        port = free_port()
        web_proc = subprocess.Popen(["npx", "next", "start", "-p", str(port), "-H", "127.0.0.1"],
                                    cwd=FRONTEND, env=env)
        web_url = f"http://127.0.0.1:{port}"
        wait_http(web_url, timeout=120, proc=web_proc)
    yield {"api": api_url, "web": web_url, "results": results}
    if web_proc:
        stop(web_proc)
    stop(api_proc)


def test_b7_ci_build_lint_pass(stack):
    for name, result in stack["results"].items():
        assert result.returncode == 0, f"npm {name} failed:\n{result.stdout[-3000:]}\n{result.stderr[-3000:]}"


def test_b7_no_fake_values_in_source():
    sources = [p for p in (FRONTEND / "src").rglob("*") if p.suffix in (".ts", ".tsx", ".js", ".jsx")]
    assert sources
    problems = []
    for path in sources:
        for n, line in enumerate(path.read_text().splitlines(), start=1):
            for pattern, why in FAKE_PATTERNS:
                if pattern.search(line):
                    problems.append(f"{path.relative_to(FRONTEND)}:{n} {why}: {line.strip()}")
    assert not problems, "\n".join(problems)


def test_b7_run_shows_real_rounds_from_api(stack):
    assert stack["web"], "frontend did not build"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(stack["web"])
        with page.expect_response(lambda r: r.url.endswith("/api/runs") and r.request.method == "POST",
                                  timeout=60_000) as resp_info:
            page.get_by_role("button", name=re.compile(r"^\s*run\b", re.I)).click()
        run_id = resp_info.value.json()["run_id"]
        first = page.locator('[data-testid="round-entry"][data-round="1"]')
        first.wait_for(timeout=900_000)
        shown_mutation = first.get_attribute("data-mutation")
        browser.close()
    status = httpx.get(f"{stack['api']}/api/runs/{run_id}", timeout=10).json()
    api_rounds = [e for e in status["events"] if e["type"] == "round"]
    assert api_rounds, "API has no rounds for this run"
    assert api_rounds[0]["entry"]["mutation"] == shown_mutation


def test_b8_structure_view_follows_each_round(stack):
    assert stack["web"], "frontend did not build"
    package = json.loads((FRONTEND / "package.json").read_text())
    assert "3dmol" in package.get("dependencies", {}), "3Dmol.js is not a frontend dependency"
    backup = json.loads(BACKUP.read_text())
    rounds_with_pdb = [r["entry"]["round"] for r in backup["rounds"] if r["pdb"]]
    assert rounds_with_pdb
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(stack["web"])
        view = page.locator('[data-testid="structure-view"]')
        view.wait_for(timeout=60_000)
        page.evaluate("""() => {
            window.__seenRounds = [];
            const el = document.querySelector('[data-testid="structure-view"]');
            new MutationObserver(() => window.__seenRounds.push(el.getAttribute('data-round')))
                .observe(el, {attributes: true, attributeFilter: ['data-round']});
        }""")
        page.get_by_role("button", name=re.compile(r"^\s*replay\b", re.I)).click()
        page.locator(f'[data-testid="round-entry"][data-round="{len(backup["rounds"])}"]').wait_for(timeout=300_000)
        page.wait_for_function(
            f"document.querySelector('[data-testid=\"structure-view\"]').getAttribute('data-round') === '{rounds_with_pdb[-1]}'",
            timeout=30_000)
        seen = page.evaluate("window.__seenRounds")
        assert view.get_attribute("data-color-by") == "plddt"
        assert view.locator("canvas").count() >= 1, "no 3Dmol canvas"
        page.wait_for_timeout(1500)
        image = Image.open(io.BytesIO(view.screenshot())).convert("RGB")
        browser.close()
    for rnd in rounds_with_pdb:
        assert str(rnd) in seen, f"structure view never showed round {rnd}; saw {seen}"
    colours = image.getcolors(maxcolors=1_000_000) or []
    assert len(colours) > 50, f"structure view looks blank ({len(colours)} colours)"
