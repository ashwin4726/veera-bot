"""Provider wrapper for Anthropic Messages API and OpenRouter chat completions.

- Structured JSON output with schema validation
- hard timeout per call; returns None on any failure so callers fall back
- in-process memo keyed by provider, model, and full prompt
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import Any, Optional

from . import config

log = logging.getLogger("vera.llm")

_memo: dict[str, dict] = {}
_fallbacks_supported = True  # flipped off if the API rejects the server-side fallback beta


def enabled() -> bool:
    return config.LLM_ENABLED


def _key(system: str, user: str, schema: dict) -> str:
    h = hashlib.sha256()
    h.update(config.LLM_PROVIDER.encode())
    h.update(config.MODEL.encode())
    h.update(system.encode())
    h.update(user.encode())
    h.update(json.dumps(schema, sort_keys=True).encode())
    return h.hexdigest()


async def _call(system: str, user: str, schema: dict, max_tokens: int):
    if config.LLM_PROVIDER == "openrouter":
        return await _call_openrouter(system, user, schema, max_tokens)
    return await _call_anthropic(system, user, schema, max_tokens)


async def _call_anthropic(system: str, user: str, schema: dict, max_tokens: int):
    global _fallbacks_supported
    import anthropic

    client = anthropic.AsyncAnthropic(
        api_key=config.ANTHROPIC_API_KEY,
        max_retries=0,
        timeout=config.LLM_TIMEOUT,
    )
    common: dict[str, Any] = dict(
        model=config.MODEL,
        max_tokens=max_tokens,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
        output_config={"effort": config.EFFORT, "format": {"type": "json_schema", "schema": schema}},
    )
    try:
        if _fallbacks_supported and config.MODEL in {
            "claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"
        }:
            try:
                return await client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **common
                )
            except anthropic.BadRequestError as e:
                log.warning("server-side fallback rejected (%s); disabling", getattr(e, "message", e))
                _fallbacks_supported = False
        return await client.messages.create(**common)
    finally:
        await client.close()


async def _call_openrouter(system: str, user: str, schema: dict, max_tokens: int) -> str:
    import httpx

    system_with_schema = (
        f"{system}\nReturn exactly one JSON object matching this schema:\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )
    async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT) as client:
        response = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {config.OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://magicpin.com",
                "X-Title": "Vera Bot",
            },
            json={
                "model": config.MODEL,
                "messages": [
                    {"role": "system", "content": system_with_schema},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()
    result = response.json()
    choices = result.get("choices") or []
    if not choices:
        raise ValueError("OpenRouter returned no completion choices")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    if not isinstance(content, str) or not content.strip():
        raise ValueError("OpenRouter returned empty completion content")
    return content


def _matches_schema(data: dict, schema: dict) -> bool:
    if not isinstance(data, dict):
        return False
    if any(field not in data for field in schema.get("required", [])):
        return False
    for field, definition in schema.get("properties", {}).items():
        if field not in data:
            continue
        value = data[field]
        expected = definition.get("type")
        if expected == "string" and not isinstance(value, str):
            return False
        if expected == "array" and not isinstance(value, list):
            return False
        if expected == "array":
            item_schema = definition.get("items", {})
            if not all(_matches_value_schema(item, item_schema) for item in value):
                return False
        if expected == "object" and not isinstance(value, dict):
            return False
        if "enum" in definition and value not in definition["enum"]:
            return False
    return True


def _matches_value_schema(value: Any, schema: dict) -> bool:
    expected = schema.get("type")
    if expected == "string" and not isinstance(value, str):
        return False
    if expected == "object" and not isinstance(value, dict):
        return False
    if expected == "array" and not isinstance(value, list):
        return False
    return "enum" not in schema or value in schema["enum"]


async def complete_json(system: str, user: str, schema: dict, *, timeout: Optional[float] = None,
                        max_tokens: int = 4000) -> Optional[dict]:
    if not enabled():
        return None
    k = _key(system, user, schema)
    if k in _memo:
        return _memo[k]
    try:
        resp = await asyncio.wait_for(_call(system, user, schema, max_tokens), timeout or config.LLM_TIMEOUT)
    except asyncio.TimeoutError:
        log.warning("LLM timeout")
        return None
    except Exception as e:  # never let the LLM crash a handler
        log.warning("%s LLM request failed: %s", config.LLM_PROVIDER, e)
        return None

    if isinstance(resp, str):
        text = resp
    else:
        if getattr(resp, "stop_reason", None) in {"refusal", "max_tokens"}:
            log.warning("LLM stop_reason=%s", resp.stop_reason)
            return None
        text = next((b.text for b in resp.content if getattr(b, "type", None) == "text"), None)
        if not text:
            return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log.warning("LLM returned non-JSON")
        return None
    if not _matches_schema(data, schema):
        log.warning("LLM JSON did not match the required response schema")
        return None
    _memo[k] = data
    return data
