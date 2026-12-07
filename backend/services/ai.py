"""AI calls for Gemini (free tier), Claude or OpenAI — whichever key is in .env.

Gemini and OpenAI share the OpenAI SDK (Gemini via its OpenAI-compatible endpoint).
Claude uses the Anthropic SDK with a forced tool call to get schema-shaped JSON.
Every function falls back to offline demo answers so a live demo never dies.
"""

import json
import logging
import re
import time

from openai import APIConnectionError, APITimeoutError

from backend.config import (
    AI_MAX_RETRIES,
    AI_MODEL,
    AI_PROVIDER,
    AI_TIMEOUT_SECONDS,
    ANTHROPIC_API_KEY,
    ASK_TEMPERATURE,
    CLASSIFY_TEMPERATURE,
    CLAUDE_MAX_TOKENS,
    GEMINI_API_KEY,
    GEMINI_BASE_URL,
    GEMINI_REASONING_EFFORT,
    IMAGE_DETAIL,
    OPENAI_API_KEY,
    PROVIDER_CLAUDE,
    PROVIDER_GEMINI,
    PROVIDER_OPENAI,
    language_name,
)
from backend.demo import demo_answer, demo_classify
from backend.rules import ASK_SYSTEM_PROMPT, CLASSIFY_SCHEMA, SYSTEM_PROMPT
from backend.services.limits import cache_get, cache_key, cache_put, take_daily_ai_call

log = logging.getLogger("binwise.ai")

FALLBACK_NOTICE = "AI service unavailable — showing an offline demo answer."
DAILY_LIMIT_NOTICE = "BinWise hit today's free AI limit — showing an offline answer. Try again tomorrow!"
CLAUDE_TOOL_NAME = "report_sorting"
DATA_URL_PATTERN = re.compile(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", re.DOTALL)

_client = None
if AI_PROVIDER == PROVIDER_CLAUDE:
    import anthropic

    _client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY, timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
elif AI_PROVIDER in (PROVIDER_GEMINI, PROVIDER_OPENAI):
    from openai import OpenAI

    _client = (
        OpenAI(api_key=GEMINI_API_KEY, base_url=GEMINI_BASE_URL, timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
        if AI_PROVIDER == PROVIDER_GEMINI
        else OpenAI(api_key=OPENAI_API_KEY, timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
    )

log.info("AI provider: %s (model: %s)", AI_PROVIDER or "demo", AI_MODEL)


def is_demo_mode() -> bool:
    return _client is None


def _instruction(text: str | None, has_image: bool, language: str) -> str:
    s = f"Write all text in {language_name(language)}. "
    if text:
        s += f'The user describes the item(s) as: "{text}". '
    return s + ("Sort every disposable item in this photo." if has_image else "Sort the described item(s).")


def _parse_json(raw: str) -> dict:
    """Parse model JSON, tolerating ```json fences."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw[raw.find("{"):]
    return json.loads(raw[: raw.rfind("}") + 1])


# ---------- OpenAI-compatible (Gemini + OpenAI) ----------
def _extra_args() -> dict:
    return {"reasoning_effort": GEMINI_REASONING_EFFORT} if AI_PROVIDER == PROVIDER_GEMINI and GEMINI_REASONING_EFFORT else {}


def _classify_openai_compat(image: str | None, text: str | None, language: str) -> dict:
    content = [{"type": "text", "text": _instruction(text, bool(image), language)}]
    if image:
        content.append({"type": "image_url", "image_url": {"url": image, "detail": IMAGE_DETAIL}})
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": content}]
    try:
        response = _client.chat.completions.create(
            model=AI_MODEL, temperature=CLASSIFY_TEMPERATURE, messages=messages,
            response_format={"type": "json_schema", "json_schema": CLASSIFY_SCHEMA}, **_extra_args(),
        )
    except (APITimeoutError, APIConnectionError):
        raise  # slow/down: go straight to the fallback instead of doubling the wait
    except Exception:
        # Some models/endpoints don't support strict schemas: ask for plain JSON instead.
        log.warning("Strict schema rejected, retrying with JSON mode")
        messages[0]["content"] += "\nReturn ONLY JSON matching this schema:\n" + json.dumps(CLASSIFY_SCHEMA["schema"])
        response = _client.chat.completions.create(
            model=AI_MODEL, temperature=CLASSIFY_TEMPERATURE, messages=messages,
            response_format={"type": "json_object"}, **_extra_args(),
        )
    return _parse_json(response.choices[0].message.content)


def _ask_openai_compat(messages: list) -> str:
    response = _client.chat.completions.create(model=AI_MODEL, temperature=ASK_TEMPERATURE, messages=messages, **_extra_args())
    return response.choices[0].message.content.strip()


# ---------- Claude ----------
def _classify_claude(image: str | None, text: str | None, language: str) -> dict:
    content = []
    if image:
        match = DATA_URL_PATTERN.match(image)
        if not match:
            raise ValueError("Bad image data URL")
        content.append({"type": "image", "source": {"type": "base64", "media_type": match.group(1), "data": match.group(2)}})
    content.append({"type": "text", "text": _instruction(text, bool(image), language)})
    response = _client.messages.create(
        model=AI_MODEL,
        max_tokens=CLAUDE_MAX_TOKENS,
        temperature=CLASSIFY_TEMPERATURE,
        system=SYSTEM_PROMPT,
        tools=[{
            "name": CLAUDE_TOOL_NAME,
            "description": "Report how each item should be sorted in NYC.",
            "input_schema": CLASSIFY_SCHEMA["schema"],
        }],
        tool_choice={"type": "tool", "name": CLAUDE_TOOL_NAME},
        messages=[{"role": "user", "content": content}],
    )
    for block in response.content:
        if block.type == "tool_use":
            return dict(block.input)
    raise ValueError("Claude returned no tool call")


def _ask_claude(messages: list) -> str:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    user = [m for m in messages if m["role"] != "system"]
    response = _client.messages.create(
        model=AI_MODEL, max_tokens=CLAUDE_MAX_TOKENS, temperature=ASK_TEMPERATURE, system=system, messages=user,
    )
    return "".join(b.text for b in response.content if b.type == "text").strip()


# ---------- public ----------
def _normalize(result: dict) -> dict:
    result.setdefault("items", [])
    result.setdefault("needs_better_photo", False)
    result.setdefault("clarifying_question", "")
    result.setdefault("scene_description", "")
    result.setdefault("fun_fact", "")
    result["demo"] = False
    return result


def classify(image: str | None, text: str | None, language: str) -> dict:
    if _client is None:
        return demo_classify(text, bool(image))
    key = cache_key("classify", language, text, image)
    cached = cache_get(key)
    if cached:
        return {**cached, "cached": True}
    if not take_daily_ai_call():
        result = demo_classify(text, bool(image))
        result["fallback_reason"] = DAILY_LIMIT_NOTICE
        return result
    started = time.monotonic()
    try:
        if AI_PROVIDER == PROVIDER_CLAUDE:
            result = _normalize(_classify_claude(image, text, language))
        else:
            result = _normalize(_classify_openai_compat(image, text, language))
        log.info("classify ok in %.1fs (%d items)", time.monotonic() - started, len(result["items"]))
        if result["items"]:
            cache_put(key, result)
        return result
    except Exception:
        log.exception("Classify failed, using demo fallback")
        result = demo_classify(text, bool(image))
        result["fallback_reason"] = FALLBACK_NOTICE
        return result


def ask(question: str, context: str, language: str) -> dict:
    if _client is None:
        return {"answer": demo_answer(question), "demo": True}
    messages = [{"role": "system", "content": ASK_SYSTEM_PROMPT}]
    if context:
        messages.append({"role": "system", "content": f"Items the user just scanned: {context}"})
    messages.append({"role": "user", "content": f"(Answer in {language_name(language)}) {question}"})
    key = cache_key("ask", language, question, context)
    cached = cache_get(key)
    if cached:
        return {**cached, "cached": True}
    if not take_daily_ai_call():
        return {"answer": DAILY_LIMIT_NOTICE, "demo": True}
    try:
        answer = _ask_claude(messages) if AI_PROVIDER == PROVIDER_CLAUDE else _ask_openai_compat(messages)
        result = {"answer": answer, "demo": False}
        cache_put(key, result)
        return result
    except Exception:
        log.exception("Ask failed, using demo fallback")
        return {"answer": demo_answer(question), "demo": True}
