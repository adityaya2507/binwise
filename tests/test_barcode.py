"""Barcode lookups: Open Food Facts is mocked (no network). Listed packaging stays separate from
BinWise's inferred categories; unknown products and missing packaging ask instead of guessing."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import barcode, limits

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean():
    limits._hits.clear()
    limits._cache.clear()


def mock_off(monkeypatch, product):
    calls = []

    def fetch(code):
        calls.append(code)
        return product
    monkeypatch.setattr(barcode, "_fetch", fetch)
    return calls


def test_structured_packaging_goes_through_the_rules(monkeypatch):
    mock_off(monkeypatch, {"product_name": "Sparkling water", "brands": "Test Co", "packagings": [
        {"shape": "en:bottle", "material": "en:pet-1-polyethylene-terephthalate"},
        {"shape": "en:bottle-cap", "material": "en:hdpe-high-density-polyethylene"},
        {"shape": "en:label", "material": "en:paper"},
    ]})
    data = client.get("/api/barcode/5449000000996").json()
    assert data["found"] and data["product_name"] == "Sparkling water"
    assert data["packaging_listed"][0].startswith("bottle")
    cats = [i["category"] for i in data["items"]]
    assert cats == ["rigid_plastic", "rigid_plastic", "paper"]
    assert all(i["inferred"] and i["certainty"] == "likely" for i in data["items"])
    assert data["items"][0]["bin"] == "BLUE_RECYCLING" and data["items"][0]["rule"]["source_url"].startswith("https://")
    assert "Open Food Facts" in data["source"]["title"] and data["edit_url"].endswith("/5449000000996")


@pytest.mark.parametrize("material,shape,expected", [
    ("glass", "jar", "glass_bottle_jar"),
    ("glass", "drinking glass", "glass_other"),
    ("aluminium", "can", "metal"),
    ("tetra pak", "brick", "carton"),
    ("plastic", "bag", "soft_plastic"),
    ("plastic", "film", "soft_plastic"),
    ("plastic", "pouch", "plastic_tube_pouch"),
    ("plastic", "tray", "rigid_plastic"),
    ("plastic", "", "unknown"),
    ("cardboard", "box", "cardboard"),
    ("polystyrene", "tray", "foam"),
    ("mystery composite", "thing", "unknown"),
])
def test_inference_table(material, shape, expected):
    assert barcode.infer_category(material, shape) == expected


def test_free_text_packaging_and_unknown_material_asks(monkeypatch):
    mock_off(monkeypatch, {"product_name": "Crackers", "packaging": "Plastic, Mystery wrap"})
    data = client.get("/api/barcode/12345678").json()
    assert [i["category"] for i in data["items"]] == ["unknown", "unknown"]
    assert all(i["needs_confirmation"] and i["bin"] == "UNKNOWN" for i in data["items"])
    assert "What is it made of" in data["items"][0]["question"]


def test_product_without_packaging_data(monkeypatch):
    mock_off(monkeypatch, {"product_name": "Granola"})
    data = client.get("/api/barcode/12345670").json()
    assert data["found"] and data["items"] == [] and "no packaging details" in data["message"]


def test_unknown_barcode(monkeypatch):
    mock_off(monkeypatch, None)
    data = client.get("/api/barcode/00000000").json()
    assert not data["found"] and "isn't in Open Food Facts" in data["message"]


def test_invalid_barcode_rejected():
    assert client.get("/api/barcode/12ab").status_code == 400
    assert client.get("/api/barcode/123").status_code == 400


def test_upstream_down_is_an_honest_error(monkeypatch):
    def down(code):
        raise RuntimeError("timeout")
    monkeypatch.setattr(barcode, "_fetch", down)
    res = client.get("/api/barcode/5449000000996")
    assert res.status_code == 502 and "didn't answer" in res.json()["detail"]


def test_results_are_cached(monkeypatch):
    calls = mock_off(monkeypatch, {"product_name": "Soup", "packagings": [{"shape": "en:can", "material": "en:steel"}]})
    client.get("/api/barcode/40000001")
    client.get("/api/barcode/40000001")
    assert calls == ["40000001"]


def test_fetch_sends_a_user_agent_and_handles_404(monkeypatch):
    seen = {}

    class FakeResponse:
        status_code = 404

    class FakeClient:
        def __init__(self, **kw):
            seen.update(kw)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None):
            seen["url"] = url
            return FakeResponse()
    monkeypatch.setattr(barcode.httpx, "Client", FakeClient)
    assert barcode._fetch("12345678") is None
    assert "BinWise" in seen["headers"]["User-Agent"] and seen["url"].endswith("/12345678.json")
