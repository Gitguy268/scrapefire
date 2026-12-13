"""Structured extraction through any OpenAI-compatible endpoint (Ollama, llama.cpp, omni.cpp, a cloud key)."""

import json
import os
import re

import httpx


def _base() -> str:
    return os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")


def _headers() -> dict:
    key = os.environ.get("LLM_API_KEY")
    return {"Authorization": f"Bearer {key}"} if key else {}


async def _model(client: httpx.AsyncClient) -> str:
    if os.environ.get("LLM_MODEL"):
        return os.environ["LLM_MODEL"]
    r = await client.get(f"{_base()}/models", headers=_headers())
    r.raise_for_status()
    models = [m["id"] for m in r.json().get("data", [])]
    if not models:
        raise RuntimeError(f"no models at {_base()}; set LLM_MODEL")
    return models[0]


def parse_json(text: str):
    """Pull the JSON out of a model reply, tolerating thinking tags and code fences."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError(f"model reply has no JSON: {text[:200]!r}")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    return json.loads(text[start : end + 1])


async def chat(messages: list, schema: dict | None = None, json_mode: bool = False) -> str:
    formats = [None]
    if schema:
        formats = [{"type": "json_schema", "json_schema": {"name": "extract", "schema": schema}}, {"type": "json_object"}, None]
    elif json_mode:
        formats = [{"type": "json_object"}, None]
    timeout = float(os.environ.get("LLM_TIMEOUT", "300"))
    async with httpx.AsyncClient(timeout=timeout) as client:
        body = {"model": await _model(client), "messages": messages, "temperature": 0}
        for i, fmt in enumerate(formats):
            if fmt:
                body["response_format"] = fmt
            else:
                body.pop("response_format", None)
            r = await client.post(f"{_base()}/chat/completions", json=body, headers=_headers())
            if r.status_code in (400, 422) and i < len(formats) - 1:
                continue  # this server does not know that response_format; try a looser one
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"] or ""
    raise RuntimeError("unreachable")


def _clip(text: str) -> str:
    return text[: int(os.environ.get("LLM_MAX_CHARS", "24000"))]


async def extract_json(text: str, schema: dict | None = None, prompt: str | None = None, system: str | None = None):
    sys = system or "You extract data from web pages. Reply with JSON only, no prose. Use null for anything the page does not say."
    task = prompt or "Extract the information described by the schema."
    if schema:
        task += "\n\nJSON schema:\n" + json.dumps(schema)
    messages = [{"role": "system", "content": sys}, {"role": "user", "content": f"{task}\n\nPage content:\n{_clip(text)}"}]
    return parse_json(await chat(messages, schema=schema, json_mode=True))


async def summarize(text: str) -> str:
    messages = [
        {"role": "system", "content": "Summarize the web page in a short paragraph. Plain text."},
        {"role": "user", "content": _clip(text)},
    ]
    return re.sub(r"<think>.*?</think>", "", await chat(messages), flags=re.S).strip()
