"""Rate limiting, daily cap and caching."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.main import app
from backend.services import ai, limits

client = TestClient(app)


def setup_function():
    limits.reset_for_tests()


def test_rate_limit_returns_429(monkeypatch):
    monkeypatch.setattr("backend.routes.api.CLASSIFY_PER_MINUTE", 3)
    codes = [client.post("/api/classify", json={"text": "can"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_rate_limit_is_per_person(monkeypatch):
    monkeypatch.setattr("backend.routes.api.CLASSIFY_PER_MINUTE", 1)
    a = client.post("/api/classify", json={"text": "can"}, headers={"x-forwarded-for": "1.1.1.1"})
    b = client.post("/api/classify", json={"text": "can"}, headers={"x-forwarded-for": "2.2.2.2"})
    assert a.status_code == b.status_code == 200


class CountingClient:
    def __init__(self):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls += 1
        content = '{"items":[{"name":"Can","material":"metal","bin":"BLUE_RECYCLING","confidence":0.9,' \
                  '"reason":"Metal.","prep_steps":[],"common_mistake":""}],"needs_better_photo":false,' \
                  '"clarifying_question":"","scene_description":"","fun_fact":""}'
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def test_cache_and_daily_cap(monkeypatch):
    fake = CountingClient()
    route = ai.Route("gemini", "k", "m")
    route._client = fake
    monkeypatch.setattr(ai, "_routes", [route])
    monkeypatch.setattr(limits, "DAILY_AI_LIMIT", 1)

    first = ai.classify(None, "Soda can", "en")
    again = ai.classify(None, "  soda CAN ", "en")       # same question → cache, no AI call
    assert fake.calls == 1 and again.get("cached")
    other = ai.classify(None, "pizza box", "en")         # daily cap hit → offline answer
    assert fake.calls == 1 and other["fallback_reason"] == ai.DAILY_LIMIT_NOTICE
    assert first["demo"] is False
