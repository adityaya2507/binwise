"""AI calls with automatic failover.

Every key/model you configure becomes a "route" (see config.AI_ROUTES). A request tries the routes in
order; when one hits its rate limit or quota, times out, or errors, it rests for a while and the next
route answers instead. If every route is resting, users get offline demo answers, so the app never breaks.

Gemini and OpenAI share the OpenAI SDK (Gemini via its OpenAI-compatible endpoint).
Claude uses the Anthropic SDK with a forced tool call to get schema-shaped JSON.
"""

import json
import logging
import re
from functools import lru_cache
import threading
import time
from dataclasses import dataclass, field

from backend.config import (
    AI_ROUTES,
    AI_TIMEOUT_SECONDS,
    ASK_TEMPERATURE,
    CLASSIFY_TEMPERATURE,
    CLAUDE_MAX_TOKENS,
    DAILY_QUOTA_COOLDOWN_SECONDS,
    ERROR_COOLDOWN_SECONDS,
    GEMINI_BASE_URL,
    GEMINI_REASONING_EFFORT,
    IMAGE_DETAIL,
    PROVIDER_CLAUDE,
    PROVIDER_GEMINI,
    RATE_LIMIT_COOLDOWN_SECONDS,
    language_name,
)
from backend.demo import demo_answer, demo_classify
from backend import assistant, rules_engine
from backend.rules import CLASSIFY_SCHEMA, SYSTEM_PROMPT
from backend.services.limits import cache_get, cache_key, cache_put, take_daily_ai_call

log = logging.getLogger("binwise.ai")

FALLBACK_NOTICE = "AI service unavailable — showing an offline demo answer."
BUSY_NOTICE = "BinWise's AI is at its limit right now — showing an offline answer. Try again in a minute."
DAILY_LIMIT_NOTICE = "BinWise hit today's free AI limit — showing an offline answer. Try again tomorrow!"
CLAUDE_TOOL_NAME = "report_sorting"
DATA_URL_PATTERN = re.compile(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", re.DOTALL)
TOTAL_BUDGET_SECONDS = AI_TIMEOUT_SECONDS * 1.5  # stop trying more routes after this, answer offline
SDK_RETRIES = 0                                   # failover handles retries, so a 429 never waits in place
KEY_SUFFIX_CHARS = 4
DAILY_HINTS = ("per day", "perday", "daily", "requests per day")
QUOTA_HINTS = ("resource_exhausted", "quota", "rate limit", "rate_limit", "too many requests")
AUTH_STATUSES = (401, 403)
RATE_LIMIT_STATUS = 429


class RouteError(Exception):
    """A route failed; cooldown says how long it should rest."""

    def __init__(self, kind: str, cooldown: float, detail: str):
        super().__init__(detail)
        self.kind = kind
        self.cooldown = cooldown


@dataclass
class Route:
    provider: str
    api_key: str
    model: str
    resting_until: float = 0.0
    last_problem: str = ""
    successes: int = 0
    _client: object = field(default=None, repr=False)

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}:…{self.api_key[-KEY_SUFFIX_CHARS:]}"

    def available(self, now: float) -> bool:
        return now >= self.resting_until

    @property
    def client(self):
        if self._client is None:
            if self.provider == PROVIDER_CLAUDE:
                import anthropic

                self._client = anthropic.Anthropic(api_key=self.api_key, timeout=AI_TIMEOUT_SECONDS, max_retries=SDK_RETRIES)
            else:
                from openai import OpenAI

                kwargs = {"base_url": GEMINI_BASE_URL} if self.provider == PROVIDER_GEMINI else {}
                self._client = OpenAI(api_key=self.api_key, timeout=AI_TIMEOUT_SECONDS, max_retries=SDK_RETRIES, **kwargs)
        return self._client


_routes = [Route(p, k, m) for p, k, m in AI_ROUTES]
_routes_lock = threading.Lock()
log.info("AI routes: %s", ", ".join(r.label for r in _routes) or "none (demo mode)")


def is_demo_mode() -> bool:
    return not _routes


def routes_status() -> list[dict]:
    now = time.time()
    return [{"provider": r.provider, "model": r.model, "key": f"…{r.api_key[-KEY_SUFFIX_CHARS:]}",
             "ready": r.available(now), "resting_seconds": max(0, round(r.resting_until - now)),
             "last_problem": r.last_problem, "answers": r.successes} for r in _routes]


# ---------- error classification ----------
def _classify_error(exc: Exception) -> RouteError:
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    text = str(exc).lower()
    name = type(exc).__name__
    if status == RATE_LIMIT_STATUS or any(h in text for h in QUOTA_HINTS):
        if any(h in text for h in DAILY_HINTS):
            return RouteError("daily quota", DAILY_QUOTA_COOLDOWN_SECONDS, text[:200])
        return RouteError("rate limit", RATE_LIMIT_COOLDOWN_SECONDS, text[:200])
    if status in AUTH_STATUSES:
        return RouteError("bad key", DAILY_QUOTA_COOLDOWN_SECONDS, text[:200])
    if "timeout" in name.lower() or "timed out" in text:
        return RouteError("timeout", ERROR_COOLDOWN_SECONDS, text[:200])
    return RouteError(f"error {status or name}", ERROR_COOLDOWN_SECONDS, text[:200])


def _run(task) -> object:
    """Try each ready route in order until one answers. Raises RouteError if none could."""
    started = time.monotonic()
    last: RouteError | None = None
    for route in list(_routes):
        if not route.available(time.time()):
            continue
        if time.monotonic() - started > TOTAL_BUDGET_SECONDS:
            break
        t0 = time.monotonic()
        try:
            result = task(route)
            route.successes += 1
            log.info("AI ok via %s in %.1fs", route.label, time.monotonic() - t0)
            return result
        except Exception as exc:  # noqa: BLE001 — every failure moves us to the next route
            err = _classify_error(exc)
            with _routes_lock:
                route.resting_until = time.time() + err.cooldown
                route.last_problem = err.kind
            log.warning("AI route %s failed (%s), resting %ss: %s", route.label, err.kind, err.cooldown, err)
            last = err
    raise last or RouteError("all resting", RATE_LIMIT_COOLDOWN_SECONDS, "every AI route is resting")


# ---------- prompts ----------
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


def _extra_args(route: Route) -> dict:
    return {"reasoning_effort": GEMINI_REASONING_EFFORT} if route.provider == PROVIDER_GEMINI and GEMINI_REASONING_EFFORT else {}


# ---------- OpenAI-compatible (Gemini + OpenAI) ----------
def _classify_openai_compat(route: Route, image: str | None, text: str | None, language: str) -> dict:
    content = [{"type": "text", "text": _instruction(text, bool(image), language)}]
    if image:
        content.append({"type": "image_url", "image_url": {"url": image, "detail": IMAGE_DETAIL}})
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": content}]
    try:
        response = route.client.chat.completions.create(
            model=route.model, temperature=CLASSIFY_TEMPERATURE, messages=messages,
            response_format={"type": "json_schema", "json_schema": CLASSIFY_SCHEMA}, **_extra_args(route),
        )
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        if status != 400:
            raise  # limits, timeouts, outages: move to the next route right away
        # This model rejected strict schemas: ask for plain JSON instead.
        log.warning("Strict schema rejected by %s, retrying with JSON mode", route.label)
        messages[0]["content"] += "\nReturn ONLY JSON matching this schema:\n" + json.dumps(CLASSIFY_SCHEMA["schema"])
        response = route.client.chat.completions.create(
            model=route.model, temperature=CLASSIFY_TEMPERATURE, messages=messages,
            response_format={"type": "json_object"}, **_extra_args(route),
        )
    return _parse_json(response.choices[0].message.content)


def _ask_openai_compat(route: Route, messages: list) -> str:
    response = route.client.chat.completions.create(
        model=route.model, temperature=ASK_TEMPERATURE, messages=messages, **_extra_args(route))
    return response.choices[0].message.content.strip()


# ---------- Claude ----------
def _classify_claude(route: Route, image: str | None, text: str | None, language: str) -> dict:
    content = []
    if image:
        match = DATA_URL_PATTERN.match(image)
        if not match:
            raise ValueError("Bad image data URL")
        content.append({"type": "image", "source": {"type": "base64", "media_type": match.group(1), "data": match.group(2)}})
    content.append({"type": "text", "text": _instruction(text, bool(image), language)})
    response = route.client.messages.create(
        model=route.model, max_tokens=CLAUDE_MAX_TOKENS, temperature=CLASSIFY_TEMPERATURE, system=SYSTEM_PROMPT,
        tools=[{"name": CLAUDE_TOOL_NAME, "description": "Report how each item should be sorted in NYC.",
                "input_schema": CLASSIFY_SCHEMA["schema"]}],
        tool_choice={"type": "tool", "name": CLAUDE_TOOL_NAME},
        messages=[{"role": "user", "content": content}],
    )
    for block in response.content:
        if block.type == "tool_use":
            return dict(block.input)
    raise ValueError("Claude returned no tool call")


def _ask_claude(route: Route, messages: list) -> str:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    user = [m for m in messages if m["role"] != "system"]
    response = route.client.messages.create(
        model=route.model, max_tokens=CLAUDE_MAX_TOKENS, temperature=ASK_TEMPERATURE, system=system, messages=user)
    return "".join(b.text for b in response.content if b.type == "text").strip()


# ---------- public ----------
NOT_COMPOSTABLE = re.compile(r"alumin|foil|metal|steel|\btin\b|glass", re.IGNORECASE)
SCRAPE_FIRST = "Scrape any food into the brown compost bin first"
GUARD_REASON = "Metal and glass are never compost in NYC. Empty out the food, then recycle the container."


COMPOST_CATEGORIES = {"food_scraps", "food_soiled_paper", "yard_waste"}
GLASS = re.compile(r"glass", re.IGNORECASE)


def _apply_rule_guards(items: list) -> list:
    """Catch identification slips seen with fast models: a dirty foil tray called 'food scraps'.
    Metal and glass are never compost; the food on them is its own item."""
    for it in items:
        material = f"{it.get('material', '')} {it.get('name', '')}"
        if it.get("category") in COMPOST_CATEGORIES and NOT_COMPOSTABLE.search(material) \
                and "food" not in str(it.get("material", "")).lower():
            it["category"] = "glass_bottle_jar" if GLASS.search(material) else "metal"
            steps = list(it.get("extra_steps") or [])
            if SCRAPE_FIRST not in steps:
                steps.insert(0, SCRAPE_FIRST)
            it["extra_steps"] = steps
            if it.get("certainty") == "clear":
                it["certainty"] = "likely"
    return items


DANGER_RULES = {"hazardous", "paint", "medication", "sharps_medical", "battery_rechargeable", "car_battery",
                "large_appliance_refrigerant"}


@lru_cache
def _danger_phrases() -> list[tuple[list[str], str]]:
    """Names of guide items whose verified rule is a dangerous one, as word lists (longest first)."""
    from backend import assistant  # the guide matcher's normalizer, so both read names the same way
    out = []
    for item in assistant.guide()["items"]:
        if item["rule"] in DANGER_RULES:
            words = assistant.normalize(item["name"].split(" (")[0]).split()
            if words:
                out.append((words, item["rule"]))
    return sorted(out, key=lambda x: -len(x[0]))


def _apply_danger_guard(items: list) -> list:
    """If the AI names a dangerous item (e.g. 'nail polish bottle') but files it as glass or plastic, the
    verified rule for that item wins. Seen in the live scenario run: nail polish → blue bin."""
    from backend import assistant
    for it in items:
        if it.get("category") in DANGER_RULES:
            continue
        words = assistant.normalize(str(it.get("name", ""))).split()
        for phrase, rule in _danger_phrases():
            n = len(phrase)
            if any(words[i:i + n] == phrase for i in range(len(words) - n + 1)):
                it["category"] = rule
                if it.get("certainty") == "clear":
                    it["certainty"] = "likely"
                break
    return items


def _normalize(result: dict) -> dict:
    """The AI said what each item is; the verified rules engine decides where it goes."""
    result.setdefault("items", [])
    result["items"] = [rules_engine.apply(item) for item in _apply_danger_guard(_apply_rule_guards(result["items"]))]
    questions = [i["question"] for i in result["items"] if i.get("needs_confirmation") and i.get("question")]
    if questions and not result.get("clarifying_question"):
        result["clarifying_question"] = questions[0]
    result["fun_fact"] = ""  # not verifiable; no longer shown
    result.setdefault("needs_better_photo", False)
    result.setdefault("clarifying_question", "")
    result.setdefault("scene_description", "")
    result.setdefault("fun_fact", "")
    result["demo"] = False
    return result


def _notice_for(err: RouteError) -> str:
    return BUSY_NOTICE if err.kind in ("rate limit", "daily quota", "all resting") else FALLBACK_NOTICE


def classify(image: str | None, text: str | None, language: str) -> dict:
    if not _routes:
        return demo_classify(text, bool(image))
    key = cache_key("classify", language, text, image)
    cached = cache_get(key)
    if cached:
        return {**cached, "cached": True}
    if not take_daily_ai_call():
        result = demo_classify(text, bool(image))
        result["fallback_reason"] = DAILY_LIMIT_NOTICE
        return result

    def task(route: Route) -> dict:
        if route.provider == PROVIDER_CLAUDE:
            return _normalize(_classify_claude(route, image, text, language))
        return _normalize(_classify_openai_compat(route, image, text, language))

    try:
        result = _run(task)
        if result["items"]:
            cache_put(key, result)
        return result
    except RouteError as err:
        result = demo_classify(text, bool(image))
        result["fallback_reason"] = _notice_for(err)
        return result


def _chat(messages: list) -> str:
    def task(route: Route) -> str:
        return _ask_claude(route, messages) if route.provider == PROVIDER_CLAUDE else _ask_openai_compat(route, messages)
    return _run(task)


def _translate(result: dict, language: str) -> dict:
    """A verified answer is written in English; other languages get a faithful AI translation
    (cached). If the AI isn't available, the English answer is better than none."""
    if language == "en" or not _routes:
        return result
    key = cache_key("translate", language, result["answer"], "")
    cached = cache_get(key)
    if cached:
        return {**result, "answer": cached["answer"], "translated": True}
    if not take_daily_ai_call():
        return result
    try:
        answer = _chat([{"role": "system", "content": assistant.translate_prompt(language_name(language))},
                        {"role": "user", "content": result["answer"]}])
    except RouteError:
        return result
    cache_put(key, {"answer": answer})
    return {**result, "answer": answer, "translated": True}


def ask(question: str, context: str, language: str, lat: float | None = None, lng: float | None = None) -> dict:
    """Answer from the verified rules and NYC data first; the AI only for what they don't settle."""
    from backend.services import local_data

    if not context:
        if assistant.SCHEDULE_PATTERN.search(question) and (assistant.WHEN_PATTERN.search(question) or "my" in question.lower()):
            return _translate(assistant.schedule_answer(question, lat, lng, local_data), language)
        matches = assistant.match_items(question)
        if matches:
            return _translate(assistant.rule_answer(question, matches, lat, lng, local_data), language)
    if assistant.DANGER_PATTERN.search(question):
        return _translate(assistant.danger_answer(), language)
    if not _routes:
        return {**assistant.not_covered(demo_answer(question)), "demo": True}

    messages = [{"role": "system", "content": assistant.ai_prompt()}]
    if context:
        messages.append({"role": "system", "content": f"Items the user just scanned: {context}"})
    messages.append({"role": "user", "content": f"(Answer in {language_name(language)}) {question}"})
    key = cache_key("ask2", language, question, context)
    cached = cache_get(key)
    if cached:
        return {**cached, "cached": True}
    if not take_daily_ai_call():
        return {**assistant.not_covered(DAILY_LIMIT_NOTICE), "demo": True}
    try:
        raw = _chat(messages)
    except RouteError as err:
        return {**assistant.not_covered(_notice_for(err)), "demo": True}
    answer, rule_ids = assistant.parse_ai_answer(raw)
    if rule_ids:
        result = assistant._empty(answer, "ai")
        result.update(rules=rule_ids, sources=assistant._dedupe([assistant._source(r) for r in rule_ids]),
                      safety=any(r in assistant.SAFETY_RULES for r in rule_ids), ai=True,
                      uncertain=any(rules_engine.rule_card(r)["verified"] is None for r in rule_ids))
    else:  # the AI used no verified rule: show its words, clearly marked, with the official fallback
        result = {**assistant.not_covered(), "answer": answer, "ai": True}
    cache_put(key, result)
    return result
