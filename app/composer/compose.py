from __future__ import annotations

from typing import Optional

from .. import config
from ..llm import complete_json
from .facts import build_facts
from .fallback import compose_fallback
from .playbooks import get_playbook, template_name
from .prompts import COMPOSER_SCHEMA, SYSTEM_PROMPT, build_user_prompt
from .validator import validate


async def compose_message(category: dict, merchant: dict, trigger: dict,
                          customer: Optional[dict] = None, previous_bodies=(),
                          first_touch: bool = True, tid: str = "") -> dict:
    facts = build_facts(category or {}, merchant or {}, trigger or {}, customer)
    kind = facts.trigger_kind
    pb = get_playbook(kind, facts.customer_facing)
    tname = template_name(kind, facts.customer_facing)
    fallback = compose_fallback(facts)
    fallback["template_name"] = tname
    fallback["send_as"] = facts.data["send_as"]
    fallback["levers"] = list(pb.levers)
    fallback["facts_used"] = []

    data = await complete_json(
        SYSTEM_PROMPT,
        build_user_prompt(facts, pb, tname, list(previous_bodies), first_touch),
        COMPOSER_SCHEMA,
        timeout=config.LLM_TIMEOUT,
        max_tokens=600,
    )
    if not isinstance(data, dict) or data.get("decision") == "skip":
        return fallback

    body = str(data.get("body") or "")
    cta = str(data.get("cta") or pb.cta)
    issues = validate(
        body, cta, facts, previous_bodies=previous_bodies,
        first_touch=first_touch, action_mode=(kind == "active_planning_intent"),
    )
    if issues:
        repaired = await complete_json(
            SYSTEM_PROMPT,
            build_user_prompt(facts, pb, tname, list(previous_bodies), first_touch, issues),
            COMPOSER_SCHEMA,
            timeout=config.LLM_TIMEOUT,
            max_tokens=600,
        )
        if isinstance(repaired, dict) and repaired.get("decision") != "skip":
            body = str(repaired.get("body") or "")
            cta = str(repaired.get("cta") or pb.cta)
            issues = validate(body, cta, facts, previous_bodies=previous_bodies,
                              first_touch=first_touch,
                              action_mode=(kind == "active_planning_intent"))
        else:
            issues = ["repair failed"]
    if issues:
        return fallback

    return {
        "body": body,
        "cta": cta,
        "template_name": str(data.get("template_name") or tname),
        "template_params": [str(x) for x in data.get("template_params", [])],
        "send_as": facts.data["send_as"],
        "rationale": str(data.get("rationale") or fallback["rationale"]),
        "levers": list(data.get("levers") or pb.levers),
        "facts_used": list(data.get("facts_used") or []),
    }
