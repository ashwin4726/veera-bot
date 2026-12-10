"""Hard checks on every outbound body. Returns a list of human-readable violations."""
from __future__ import annotations

import re
from typing import Iterable, Optional

from .facts import NUM_RE, FactSheet, norm_num

URL_RE = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|in|net|org|io|co)(?:/\S*)?\b)", re.I)
JARGON_RE = re.compile(r"\b(?:[a-z]+_[a-z_]+|m_\d{3}\w*|trg_\w+|c_\d{3}\w*|d_20\d\d\w*|o_\w+_\d+)\b")
REINTRO_RE = re.compile(r"\b(i am|i'm|this is|main)\s+vera\b|\bvera (se|here|from magicpin)\b", re.I)
QUALIFYING_RE = re.compile(r"\b(would you|do you|can you tell|what if|how about)\b", re.I)
VALID_CTAS = {"binary_yes_no", "open_ended", "multi_choice_slot", "binary_confirm_cancel", "none"}

# Numbers that are always fine (counts like "2-min", "3 posts", slot option numbers, times)
_ALWAYS_OK = {str(i) for i in range(0, 13)} | {"15", "20", "24", "30", "45", "48", "60", "90", "100"}


def strip_urls(body: str) -> str:
    return re.sub(r"\s{2,}", " ", URL_RE.sub("", body)).strip()


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9₹]+", s.lower()))


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def unknown_numbers(body: str, facts: FactSheet) -> list[str]:
    bad = []
    for m in NUM_RE.findall(body):
        n = norm_num(m)
        if n in _ALWAYS_OK or n in facts.allowed_numbers:
            continue
        # tolerate rounding of a fact (e.g. 2.08 -> 2.1, 38.0 -> 38)
        try:
            v = float(n)
            if any(abs(v - float(a)) <= max(0.06, 0.006 * abs(v)) for a in facts.allowed_numbers
                   if re.fullmatch(r"-?\d+(\.\d+)?", a)):
                continue
        except ValueError:
            pass
        bad.append(m)
    return bad


def validate(body: str, cta: str, facts: FactSheet, *, previous_bodies: Iterable[str] = (),
             first_touch: bool = True, action_mode: bool = False, extra_allowed_numbers: Optional[set] = None
             ) -> list[str]:
    issues: list[str] = []
    if not body or not body.strip():
        return ["empty body"]
    if URL_RE.search(body):
        issues.append("contains a URL (not allowed)")
    low = body.lower()
    for t in facts.taboos:
        t0 = re.sub(r"\s*\(.*?\)", "", str(t)).strip().lower()
        if t0 and t0 in low:
            issues.append(f"uses taboo phrase '{t0}'")
    if extra_allowed_numbers:
        facts.allowed_numbers |= extra_allowed_numbers
    bad = unknown_numbers(body, facts)
    if bad:
        issues.append(f"numbers not found in the provided facts (possible fabrication): {', '.join(bad[:5])}")
    if JARGON_RE.search(body):
        issues.append(f"exposes internal identifiers/jargon: '{JARGON_RE.search(body).group(0)}'")
    if not first_touch and REINTRO_RE.search(body):
        issues.append("re-introduces Vera after the first message")
    for prev in previous_bodies:
        if prev and similarity(prev, body) > 0.85:
            issues.append("near-duplicate of a message already sent")
            break
    if cta not in VALID_CTAS:
        issues.append(f"invalid cta '{cta}'")
    if action_mode and QUALIFYING_RE.search(body):
        issues.append("asks a qualifying question after the merchant committed (avoid 'would you/do you/what if/how about')")
    if len(re.findall(r"\breply\s+\w+\s+(?:for|to)\b", low)) >= 3 and cta != "multi_choice_slot":
        issues.append("multiple CTAs; keep a single primary ask")
    if len(body) > 900:
        issues.append("too long; keep it concise")
    return issues
