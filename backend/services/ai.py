"""OpenAI calls. Every function falls back to offline demo answers so a live demo never dies."""

import json
import logging

from backend.config import (
    ASK_TEMPERATURE,
    CLASSIFY_TEMPERATURE,
    FORCE_DEMO_MODE,
    IMAGE_DETAIL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    language_name,
)
from backend.demo import demo_answer, demo_classify
from backend.rules import ASK_SYSTEM_PROMPT, CLASSIFY_SCHEMA, SYSTEM_PROMPT

log = logging.getLogger("binwise.ai")

_client = None
if OPENAI_API_KEY and not FORCE_DEMO_MODE:
    from openai import OpenAI

    _client = OpenAI(api_key=OPENAI_API_KEY)

FALLBACK_NOTICE = "AI service unavailable — showing an offline demo answer."


def is_demo_mode() -> bool:
    return _client is None


def classify(image: str | None, text: str | None, language: str) -> dict:
    if _client is None:
        return demo_classify(text, bool(image))

    instruction = f"Write all text in {language_name(language)}. "
    if text:
        instruction += f'The user describes the item(s) as: "{text}". '
    instruction += "Sort every disposable item in this photo." if image else "Sort the described item(s)."

    content = [{"type": "text", "text": instruction}]
    if image:
        content.append({"type": "image_url", "image_url": {"url": image, "detail": IMAGE_DETAIL}})

    try:
        response = _client.chat.completions.create(
            model=OPENAI_MODEL,
            temperature=CLASSIFY_TEMPERATURE,
            response_format={"type": "json_schema", "json_schema": CLASSIFY_SCHEMA},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
        )
        result = json.loads(response.choices[0].message.content)
        result["demo"] = False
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

    try:
        response = _client.chat.completions.create(
            model=OPENAI_MODEL, temperature=ASK_TEMPERATURE, messages=messages
        )
        return {"answer": response.choices[0].message.content.strip(), "demo": False}
    except Exception:
        log.exception("Ask failed, using demo fallback")
        return {"answer": demo_answer(question), "demo": True}
