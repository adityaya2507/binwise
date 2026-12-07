"""Provider paths tested with fake clients (no network, no keys)."""

import json
from types import SimpleNamespace

from backend.services import ai

RESULT = {"items": [{"name": "Can", "material": "metal", "bin": "BLUE_RECYCLING", "confidence": 0.9,
                     "reason": "Metal.", "prep_steps": [], "common_mistake": ""}],
          "needs_better_photo": False, "clarifying_question": "", "scene_description": "A can.", "fun_fact": ""}


class FakeOpenAICompat:
    def __init__(self):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))
        self.calls = 0

    def create(self, **kw):
        self.calls += 1
        if kw.get("response_format", {}).get("type") == "json_schema":
            raise RuntimeError("schema not supported")  # exercises the JSON-mode retry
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


def test_gemini_path_with_json_fallback(monkeypatch):
    fake = FakeOpenAICompat()
    monkeypatch.setattr(ai, "_client", fake)
    monkeypatch.setattr(ai, "AI_PROVIDER", "gemini")
    out = ai.classify(None, "can", "en")
    assert out["items"][0]["bin"] == "BLUE_RECYCLING" and fake.calls == 2 and out["demo"] is False


def test_claude_path(monkeypatch):
    monkeypatch.setattr(ai, "_client", FakeClaude())
    monkeypatch.setattr(ai, "AI_PROVIDER", "claude")
    out = ai.classify("data:image/jpeg;base64,AAAA", None, "en")
    assert out["scene_description"] == "A can."
    assert ai.ask("where?", "", "en")["answer"] == "Blue bin."
