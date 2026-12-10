"""Runtime configuration (env-driven)."""
from __future__ import annotations

import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


def _env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN", "")
LLM_PROVIDER = os.getenv(
    "VERA_LLM_PROVIDER",
    "openrouter" if OPENROUTER_API_KEY else "anthropic",
).strip().lower()
if LLM_PROVIDER not in {"anthropic", "openrouter"}:
    raise ValueError("VERA_LLM_PROVIDER must be 'anthropic' or 'openrouter'")

MODEL = os.getenv(
    "VERA_MODEL",
    "nvidia/nemotron-3-ultra-550b-a55b:free"
    if LLM_PROVIDER == "openrouter"
    else "claude-opus-5-5",
)
EFFORT = os.getenv("VERA_EFFORT", "low")
LLM_TIMEOUT = float(os.getenv("VERA_LLM_TIMEOUT", "9"))
# Hard budget for a whole /tick or /reply call. The simulator times out at 15 s,
# the real judge at 30 s; stay well under both.
CALL_DEADLINE = float(os.getenv("VERA_CALL_DEADLINE", "11"))
MAX_CONCURRENCY = int(os.getenv("VERA_MAX_CONCURRENCY", "8"))
MAX_ACTIONS_PER_TICK = 20

DISABLE_LLM = _env_bool("VERA_DISABLE_LLM")
HAS_CREDENTIALS = bool(
    OPENROUTER_API_KEY if LLM_PROVIDER == "openrouter" else ANTHROPIC_API_KEY
)
LLM_ENABLED = (not DISABLE_LLM) and HAS_CREDENTIALS

PROMPT_VERSION = "composer_v1"

TEAM_NAME = os.getenv("TEAM_NAME", "Team Vera")
TEAM_MEMBERS = [m.strip() for m in os.getenv("TEAM_MEMBERS", "Ashwin").split(",") if m.strip()]
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "")
BOT_VERSION = "1.0.0"
SUBMITTED_AT = os.getenv("SUBMITTED_AT", "2026-12-10T00:00:00Z")
APPROACH = (
    f"Deterministic fact-sheet + per-trigger-kind playbooks -> {LLM_PROVIDER} composer (JSON output) -> "
    "validator (numbers provenance, taboo, URL, CTA, repetition) with repair + template fallback; "
    "rule-first reply classifier (auto-reply / opt-out / hostile / commit / defer / off-topic) with state machine."
)
