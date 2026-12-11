"""Security regression tests: headers, upload validation, auth boundaries, no secrets or photos in responses."""

import base64

from fastapi.testclient import TestClient

from backend.main import app
from backend.services import limits

JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 200).decode()


def setup_function():
    limits.reset_for_tests()


def test_security_headers_on_pages_and_api():
    c = TestClient(app)
    for path in ("/", "/api/health", "/static/js/main.js"):
        h = c.get(path).headers
        assert "frame-ancestors 'none'" in h["content-security-policy"], path
        assert "script-src 'self';" in h["content-security-policy"]  # no outside scripts at all
        assert "cdnjs" not in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff" and "camera=(self)" in h["permissions-policy"]


def test_hsts_only_over_https():
    c = TestClient(app)
    assert "strict-transport-security" not in c.get("/api/health").headers
    assert "max-age" in c.get("/api/health", headers={"x-forwarded-proto": "https"}).headers["strict-transport-security"]


def test_upload_must_be_a_real_photo():
    c = TestClient(app)
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
    fake_png = "data:image/png;base64," + base64.b64encode(b"MZ\x90\x00 not a png").decode()
    for bad in (svg, fake_png, "data:image/jpeg;base64,@@@@", "https://example.com/a.jpg", "data:text/html;base64,PGh0bWw+"):
        assert c.post("/api/classify", json={"image": bad}).status_code == 400, bad[:30]
    assert c.post("/api/classify", json={"image": JPEG}).status_code == 200


def test_oversized_upload_rejected():
    big = "data:image/jpeg;base64," + "A" * 8_000_001
    assert TestClient(app).post("/api/classify", json={"image": big}).status_code == 413


def test_signed_out_cannot_read_private_data():
    c = TestClient(app)
    for method, path in (("GET", "/api/history"), ("GET", "/api/account/export"), ("GET", "/api/account/prefs"),
                         ("DELETE", "/api/history"), ("GET", "/api/me/insights")):
        assert c.request(method, path).status_code == 401, path


def test_cannot_delete_someone_elses_scan():
    a, b = TestClient(app), TestClient(app)
    a.post("/api/auth/signup", json={"email": "sa@example.com", "password": "correct horse battery"})
    b.post("/api/auth/signup", json={"email": "sb@example.com", "password": "correct horse battery"})
    a.post("/api/classify", json={"text": "soda can"})
    scan_id = a.get("/api/history").json()["scans"][0]["id"]
    assert b.delete(f"/api/history/{scan_id}").status_code == 404
    assert a.get("/api/history").json()["total"] == 1


def test_session_cookie_flags():
    r = TestClient(app).post("/api/auth/signup", json={"email": "cookie@example.com", "password": "correct horse battery"},
                             headers={"x-forwarded-proto": "https"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" in cookie


def test_photo_never_saved_in_history():
    c = TestClient(app)
    c.post("/api/auth/signup", json={"email": "photo@example.com", "password": "correct horse battery"})
    c.post("/api/classify", json={"image": JPEG})
    data = c.get("/api/account/export").json()
    assert data["history"] and data["history"][0]["had_photo"] is True
    assert "base64" not in str(data)


def test_health_does_not_leak_keys():
    body = TestClient(app).get("/api/health").text
    assert "sk-" not in body and "AIza" not in body


def test_access_log_drops_query_strings():
    import logging
    from backend.main import _NoQueryStrings
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4:5", "GET", "/api/local/sites?lat=40.7&lng=-73.9", "1.1", 200), None)
    _NoQueryStrings().filter(rec)
    assert "lat=" not in rec.getMessage() and "/api/local/sites" in rec.getMessage()


def test_rate_limit_ip_cannot_be_forged():
    from starlette.requests import Request as R
    from backend.services.limits import client_ip

    def req(headers):
        return R({"type": "http", "headers": [(k.encode(), v.encode()) for k, v in headers.items()], "client": ("10.0.0.1", 1)})

    assert client_ip(req({"cf-connecting-ip": "99.61.165.29", "x-forwarded-for": "6.6.6.6, 99.61.165.29, 104.22.17.40"})) == "99.61.165.29"
    assert client_ip(req({"x-forwarded-for": "6.6.6.6, 99.61.165.29, 104.22.17.40"})) == "99.61.165.29"  # forged first entry ignored
    assert client_ip(req({"x-forwarded-for": "99.61.165.29"})) == "99.61.165.29"
    assert client_ip(req({})) == "10.0.0.1"


LEAFLET_SHA256 = "db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a"  # npm leaflet@1.9.4 dist/leaflet.js


def test_leaflet_is_self_hosted_and_unchanged():
    """The map library is served by BinWise (no CDN), and the file is byte-for-byte the published 1.9.4 release."""
    import hashlib
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "frontend"
    js = root / "vendor" / "leaflet-1.9.4" / "leaflet.js"
    assert hashlib.sha256(js.read_bytes()).hexdigest() == LEAFLET_SHA256
    assert (root / "vendor" / "leaflet-1.9.4" / "LICENSE").exists()
    local = (root / "js" / "local.js").read_text()
    assert "cdnjs" not in local and "/static/vendor/leaflet-1.9.4/leaflet.js" in local
    c = TestClient(app)
    assert c.get("/static/vendor/leaflet-1.9.4/leaflet.js").status_code == 200
    assert c.get("/static/vendor/leaflet-1.9.4/leaflet.css").status_code == 200
