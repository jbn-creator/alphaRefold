"""Browser test of the Next.js page against the API's fake-data replay.

Builds the frontend pointed at a local API, then checks that Replay streams rounds into the
commentary feed and that the 3Dmol view follows each round. Needs `npm ci` in frontend/ and
`playwright install chromium`. Run with: python3 -m pytest tests/test_frontend.py
"""
import io
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
FAKE_RUN = ROOT / "data" / "examples" / "fake_run.json"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait(url, proc, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        assert proc.poll() is None, f"process for {url} exited"
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.HTTPError:
            time.sleep(0.5)
    raise TimeoutError(url)


@pytest.fixture(scope="module")
def site():
    api_port, web_port = free_port(), free_port()
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.server:app", "--port", str(api_port)], cwd=ROOT)
    env = dict(os.environ, NEXT_PUBLIC_API_URL=f"http://127.0.0.1:{api_port}")
    build = subprocess.run(["npm", "run", "build"], cwd=FRONTEND, env=env, capture_output=True, text=True)
    assert build.returncode == 0, build.stdout[-2000:] + build.stderr[-2000:]
    web = subprocess.Popen(["npx", "next", "start", "-p", str(web_port), "-H", "127.0.0.1"], cwd=FRONTEND, env=env)
    try:
        wait(f"http://127.0.0.1:{api_port}/api/health", api)
        wait(f"http://127.0.0.1:{web_port}", web)
        yield f"http://127.0.0.1:{web_port}"
    finally:
        for proc in (web, api):
            proc.terminate()
            proc.wait(timeout=10)


@pytest.mark.skipif((ROOT / "data" / "backup_run.json").exists(),
                    reason="Replay plays the real backup once it exists; the acceptance tests cover that")
def test_fake_replay_fills_feed_and_3d_view(site):
    fake = json.loads(FAKE_RUN.read_text())
    last = len(fake["rounds"])
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(site)
        view = page.locator('[data-testid="structure-view"]')
        view.wait_for()
        page.evaluate("""() => {
            window.__seen = [];
            const el = document.querySelector('[data-testid="structure-view"]');
            new MutationObserver(() => window.__seen.push(el.getAttribute('data-round')))
                .observe(el, {attributes: true, attributeFilter: ['data-round']});
        }""")
        page.get_by_role("button", name="Replay saved run").click()
        page.locator(f'[data-testid="round-entry"][data-round="{last}"]').wait_for(timeout=60_000)
        page.get_by_text("Example data, not a real run").wait_for()
        mutations = page.locator('[data-testid="round-entry"]').evaluate_all(
            "els => els.map(e => e.getAttribute('data-mutation'))")
        page.wait_for_function(
            f"document.querySelector('[data-testid=\"structure-view\"]').getAttribute('data-round') === '{last}'")
        seen = page.evaluate("window.__seen")
        assert view.get_attribute("data-color-by") == "plddt"
        assert view.locator("canvas").count() >= 1
        page.wait_for_timeout(1000)
        image = Image.open(io.BytesIO(view.screenshot())).convert("RGB")
        browser.close()
    assert mutations == [r["entry"]["mutation"] for r in fake["rounds"]]
    for rnd in range(1, last + 1):
        assert str(rnd) in seen, seen
    assert len(image.getcolors(maxcolors=1_000_000) or []) > 50, "3D view looks blank"
