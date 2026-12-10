import asyncio

from app import config
from app import llm


def test_openrouter_provider_is_selected(monkeypatch):
    async def fake_openrouter(system, user, schema, max_tokens):
        return '{"answer":"ok"}'

    monkeypatch.setattr(config, "LLM_PROVIDER", "openrouter")
    monkeypatch.setattr(llm, "_call_openrouter", fake_openrouter)
    result = asyncio.run(llm._call("system", "user", {"type": "object"}, 30))
    assert result == '{"answer":"ok"}'


def test_json_schema_validation_checks_required_fields_and_items():
    schema = {
        "type": "object",
        "required": ["body", "params"],
        "properties": {
            "body": {"type": "string"},
            "params": {"type": "array", "items": {"type": "string"}},
        },
    }
    assert llm._matches_schema({"body": "Hello", "params": ["name"]}, schema)
    assert not llm._matches_schema({"body": "Hello", "params": [3]}, schema)
    assert not llm._matches_schema({"body": "Hello"}, schema)
