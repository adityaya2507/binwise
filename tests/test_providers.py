"""AI routes with fake clients: provider paths, JSON fallback, and failover when a key hits its limit."""

import json
from types import SimpleNamespace

from backend.services import ai, limits

RESULT = {"items": [{"name": "Can", "material": "metal", "category": "metal", "soiled": "none",
                     "certainty": "clear", "question": "", "extra_steps": []}],
          "needs_better_photo": False, "clarifying_question": "", "scene_description": "A can.", "fun_fact": ""}


class StatusError(Exception):
    def __init__(self, status, msg="error"):
        super().__init__(msg)
        self.status_code = status


class FakeCompat:
    """OpenAI-SDK-shaped client. `fail` = exception to raise on every call."""

    def __init__(self, fail=None, reject_schema=False):
        self.fail, self.reject_schema, self.calls = fail, reject_schema, 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls += 1
        if self.fail:
            raise self.fail
        if self.reject_schema and kw.get("response_format", {}).get("type") == "json_schema":
            raise StatusError(400, "schema not supported")
        msg = SimpleNamespace(content="```json\n" + json.dumps(RESULT) + "\n```")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class FakeClaude:
    def __init__(self):
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kw):
        if "tools" in kw:
            assert kw["messages"][0]["content"][0]["type"] == "image"
            return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=RESULT)])
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="Blue bin.")])


def use_routes(monkeypatch, *specs):
    routes = []
    for provider, key, model, client in specs:
        r = ai.Route(provider, key, model)
        r._client = client
        routes.append(r)
    monkeypatch.setattr(ai, "_routes", routes)
    limits.reset_for_tests()
    return routes


def test_json_mode_fallback_when_schema_rejected(monkeypatch):
    fake = FakeCompat(reject_schema=True)
    use_routes(monkeypatch, ("gemini", "k1", "flash-lite", fake))
    out = ai.classify(None, "can", "en")
    assert out["items"][0]["bin"] == "BLUE_RECYCLING" and fake.calls == 2 and out["demo"] is False


def test_claude_path(monkeypatch):
    use_routes(monkeypatch, ("claude", "c1", "haiku", FakeClaude()))
    out = ai.classify("data:image/jpeg;base64,AAAA", None, "en")
    assert out["scene_description"] == "A can."
    assert ai.ask("where?", "", "en")["answer"] == "Blue bin."


def test_failover_to_next_key_when_limit_hit(monkeypatch):
    limited = FakeCompat(fail=StatusError(429, "RESOURCE_EXHAUSTED: quota exceeded"))
    backup = FakeCompat()
    routes = use_routes(monkeypatch, ("gemini", "key-one", "flash-lite", limited), ("gemini", "key-two", "flash-lite", backup))
    out = ai.classify(None, "soda can", "en")
    assert out["demo"] is False and backup.calls == 1
    assert not routes[0].available(ai.time.time()) and routes[0].last_problem == "rate limit"
    ai.classify(None, "different item", "en")           # the resting route is skipped
    assert limited.calls == 1 and backup.calls == 2


def test_daily_quota_rests_longer_and_falls_to_other_provider(monkeypatch):
    daily = FakeCompat(fail=StatusError(429, "Quota exceeded for requests per day"))
    routes = use_routes(monkeypatch, ("gemini", "g", "flash-lite", daily), ("claude", "c", "haiku", FakeClaude()))
    assert ai.ask("where?", "", "en")["answer"] == "Blue bin."
    assert routes[0].last_problem == "daily quota"
    assert routes[0].resting_until - ai.time.time() > ai.RATE_LIMIT_COOLDOWN_SECONDS


def test_all_routes_limited_gives_friendly_offline_answer(monkeypatch):
    use_routes(monkeypatch, ("gemini", "g", "m", FakeCompat(fail=StatusError(429, "rate limit"))))
    out = ai.classify(None, "pizza box", "en")
    assert out["demo"] is True and out["fallback_reason"] == ai.BUSY_NOTICE and out["items"]


def test_status_hides_keys(monkeypatch):
    use_routes(monkeypatch, ("gemini", "AQ.secret-key-1234", "m", FakeCompat()))
    status = ai.routes_status()[0]
    assert status["key"] == "…1234" and "secret" not in json.dumps(status)


def test_guard_moves_dirty_foil_tray_out_of_compost():
    def item(name, material, category):
        return {"name": name, "material": material, "category": category, "soiled": "heavy",
                "certainty": "clear", "question": "", "extra_steps": []}
    result = ai._normalize({"items": [item("Aluminum foil tray", "aluminum", "food_scraps"),
                                      item("Lasagna leftovers", "food", "food_scraps"),
                                      item("Glass jar", "glass", "glass_bottle_jar")]})
    items = result["items"]
    assert [i["bin"] for i in items] == ["BLUE_RECYCLING", "BROWN_COMPOST", "BLUE_RECYCLING"]
    assert ai.SCRAPE_FIRST in items[0]["prep_steps"]
