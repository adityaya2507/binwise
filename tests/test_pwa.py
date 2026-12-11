"""Installable app: manifest, service worker with a real asset list, icons present."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def test_manifest_and_icons():
    r = TestClient(app).get("/manifest.webmanifest")
    assert r.status_code == 200 and "manifest" in r.headers["content-type"]
    m = r.json()
    assert m["display"] == "standalone" and m["start_url"].startswith("/")
    for icon in m["icons"]:
        assert (FRONTEND / icon["src"].removeprefix("/static/")).is_file(), icon["src"]
    assert any(i.get("purpose") == "maskable" for i in m["icons"])


def test_service_worker_lists_real_files_and_never_caches_api():
    c = TestClient(app)
    r = c.get("/sw.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    body = r.text
    assert "__VERSION__" not in body and "__ASSETS__" not in body
    assets = json.loads(body.split("const ASSETS = ", 1)[1].split(";\n", 1)[0])
    assert "/static/data/guide.json" in assets and "/static/js/main.js" in assets
    for path in assets:
        assert c.get(path).status_code == 200, path
    assert 'url.pathname.startsWith("/api/")) return' in body


def test_page_links_manifest_and_icon_sprite():
    html = TestClient(app).get("/").text
    assert 'rel="manifest"' in html and 'id="i-camera"' in html and "viewport-fit=cover" in html


def test_static_files_are_compressed():
    r = TestClient(app).get("/static/data/guide.json", headers={"accept-encoding": "gzip"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
