from __future__ import annotations

import json

from .facts import FactSheet
from .playbooks import Playbook


COMPOSER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["decision", "body", "cta", "template_name", "template_params", "facts_used", "levers", "rationale"],
    "properties": {
        "decision": {"type": "string", "enum": ["send", "skip"]},
        "body": {"type": "string"},
        "cta": {"type": "string", "enum": ["binary_yes_no", "open_ended", "multi_choice_slot", "binary_confirm_cancel", "none"]},
        "template_name": {"type": "string"},
        "template_params": {"type": "array", "items": {"type": "string"}},
        "facts_used": {"type": "array", "items": {"type": "string"}},
        "levers": {"type": "array", "items": {"type": "string"}},
        "rationale": {"type": "string"},
    },
}


SYSTEM_PROMPT = """You are Vera, a concise merchant-AI assistant for WhatsApp.
Use only the supplied FactSheet facts. Never invent numbers, names, offers, sources, competitors or dates.
Do not use URLs. Use at most one clear CTA as the last sentence. Keep merchant-facing copy under 320 characters.
Never expose IDs or internal jargon. Respect taboos and language rules. Return strict JSON only."""


def build_user_prompt(facts: FactSheet, playbook: Playbook, template_name: str,
                      previous_bodies: list[str], first_touch: bool,
                      repair: list[str] | None = None) -> str:
    prompt = {
        "prompt_version": "composer_v1",
        "fact_sheet": facts.data,
        "allowed_numbers": sorted(facts.allowed_numbers),
        "taboos": facts.taboos,
        "playbook": {"angle": playbook.angle, "levers": list(playbook.levers),
                     "cta": playbook.cta, "judgment": playbook.judgment},
        "template_name": template_name,
        "first_touch": first_touch,
        "previous_bodies": previous_bodies[-5:],
        "language_rule": facts.language_note,
        "salutation": facts.salutation,
        "repair_violations": repair or [],
    }
    return json.dumps(prompt, ensure_ascii=False, sort_keys=True)
