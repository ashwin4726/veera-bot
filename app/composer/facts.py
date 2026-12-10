"""FactSheet builder — deterministic, no LLM.

The FactSheet is the *only* source of truth the composer is allowed to use. It also
produces the set of numbers that may legitimately appear in an outbound message, which
the validator uses to catch fabrication.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional

from . import language as L

NUM_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def norm_num(s: str | float | int) -> str:
    try:
        x = float(str(s).replace(",", ""))
    except ValueError:
        return str(s)
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.4f}".rstrip("0").rstrip(".")


def _pct(x: Any, digits: int = 1) -> Optional[str]:
    try:
        v = float(x) * 100
    except (TypeError, ValueError):
        return None
    s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
    return s


def _signed_pct(x: Any) -> Optional[str]:
    p = _pct(x, 0)
    if p is None:
        return None
    return p if p.startswith("-") else f"+{p}"


def _collect_numbers(obj: Any, out: set[str]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(norm_num(obj))
        if isinstance(obj, float) and -1.0 < obj < 1.0 and obj != 0:
            for d in (0, 1):
                p = _pct(abs(obj), d)
                if p:
                    out.add(norm_num(p))
        if isinstance(obj, float) and abs(obj) >= 1:  # ratios like 1.5x
            out.add(norm_num(round(obj, 1)))
        return
    if isinstance(obj, str):
        for m in NUM_RE.findall(obj):
            out.add(norm_num(m))
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_numbers(v, out)
        return
    if isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_numbers(v, out)


def _parse_date(s: Any) -> Optional[date]:
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(s[:10])
        except ValueError:
            return None


def _human_date(s: Any) -> Optional[str]:
    d = _parse_date(s)
    return d.strftime("%-d %b %Y") if d else None


def _months_between(a: date, b: date) -> int:
    return max(0, (b.year - a.year) * 12 + (b.month - a.month) - (1 if b.day < a.day else 0))


@dataclass
class FactSheet:
    data: dict
    allowed_numbers: set[str]
    salutation: str
    language: str
    language_note: str
    category_slug: str
    merchant_name: str
    trigger_kind: str
    customer_facing: bool
    digest_item: Optional[dict] = None
    placeholder_payload: bool = False
    taboos: list[str] = field(default_factory=list)
    active_offers: list[str] = field(default_factory=list)
    catalog_offers: list[str] = field(default_factory=list)
    customer_name: Optional[str] = None


def resolve_digest_item(category: dict, trigger: dict) -> Optional[dict]:
    payload = trigger.get("payload", {}) or {}
    ref = payload.get("top_item_id") or payload.get("digest_item_id") or payload.get("alert_id")
    if not ref:
        return None
    for item in category.get("digest", []) or []:
        if item.get("id") == ref:
            return item
    return None


def _peer_compare(merchant: dict, category: dict) -> dict:
    perf = merchant.get("performance", {}) or {}
    peer = category.get("peer_stats", {}) or {}
    out: dict[str, Any] = {}
    if perf.get("ctr") is not None and peer.get("avg_ctr") is not None:
        out["ctr"] = {"yours_pct": _pct(perf["ctr"]), "peer_avg_pct": _pct(peer["avg_ctr"]),
                      "below_peer": perf["ctr"] < peer["avg_ctr"]}
    for k_m, k_p in (("views", "avg_views_30d"), ("calls", "avg_calls_30d"), ("directions", "avg_directions_30d")):
        if perf.get(k_m) is not None and peer.get(k_p) is not None:
            out[k_m] = {"yours_30d": perf[k_m], "peer_avg_30d": peer[k_p], "below_peer": perf[k_m] < peer[k_p]}
    ident = merchant.get("identity", {}) or {}
    rc = merchant.get("review_count") or ident.get("review_count")
    if rc is not None and peer.get("avg_review_count") is not None:
        out["reviews"] = {"yours": rc, "peer_avg": peer["avg_review_count"]}
    if peer.get("scope"):
        out["peer_scope"] = peer["scope"]
    return out


def _humanize_signals(signals: list) -> list[str]:
    out = []
    for s in signals or []:
        s = str(s)
        if s.startswith("stale_posts:"):
            out.append(f"last Google post was {s.split(':', 1)[1].replace('d', ' days')} ago")
        else:
            out.append(s.replace("_", " "))
    return out


def build_facts(category: dict, merchant: dict, trigger: dict, customer: Optional[dict] = None) -> FactSheet:
    category = category or {}
    merchant = merchant or {}
    trigger = trigger or {}
    slug = category.get("slug") or merchant.get("category_slug") or "unknown"
    ident = merchant.get("identity", {}) or {}
    perf = merchant.get("performance", {}) or {}
    payload = trigger.get("payload", {}) or {}
    customer_facing = bool(customer) or trigger.get("scope") == "customer"
    placeholder = bool(payload.get("placeholder"))

    lang = L.customer_language(customer) if customer_facing and customer else L.merchant_language(merchant)
    cust_pref = (customer or {}).get("identity", {}).get("language_pref") if customer else None
    lang_note = L.language_instruction(lang, cust_pref)

    digest_item = resolve_digest_item(category, trigger)
    offers = merchant.get("offers", []) or []
    active = [o.get("title") for o in offers if o.get("status") == "active" and o.get("title")]
    expired = [o.get("title") for o in offers if o.get("status") in ("expired", "paused") and o.get("title")]
    catalog = [o.get("title") for o in category.get("offer_catalog", []) or [] if o.get("title")]

    delta = perf.get("delta_7d", {}) or {}
    perf_view = {
        "window_days": perf.get("window_days"),
        "views": perf.get("views"), "calls": perf.get("calls"), "directions": perf.get("directions"),
        "leads": perf.get("leads"),
        "ctr_pct": _pct(perf.get("ctr")) if perf.get("ctr") is not None else None,
        "delta_7d_pct": {k.replace("_pct", ""): _signed_pct(v) for k, v in delta.items()},
    }

    voice = category.get("voice", {}) or {}
    taboos = list(voice.get("vocab_taboo", []) or voice.get("taboos", []) or [])

    merchant_view = {
        "business_name": ident.get("name"),
        "owner_first_name": ident.get("owner_first_name"),
        "locality": ident.get("locality"), "city": ident.get("city"),
        "verified_on_google": ident.get("verified"),
        "languages": ident.get("languages"),
        "established_year": ident.get("established_year"),
        "subscription": merchant.get("subscription"),
        "performance_30d": perf_view,
        "vs_peers": _peer_compare(merchant, category),
        "active_offers": active, "expired_or_paused_offers": expired,
        "customer_aggregate": merchant.get("customer_aggregate"),
        "signals": _humanize_signals(merchant.get("signals", [])),
        "review_themes": merchant.get("review_themes"),
        "recent_conversation_with_vera": (merchant.get("conversation_history") or [])[-4:],
    }
    for extra in ("rating", "review_count", "photos_count", "gbp_completeness_pct"):
        if merchant.get(extra) is not None:
            merchant_view[extra] = merchant[extra]

    category_view = {
        "slug": slug,
        "voice": {k: voice.get(k) for k in ("tone", "register", "code_mix", "vocab_allowed", "tone_examples")
                  if voice.get(k)},
        "taboo_words": taboos,
        "offer_catalog": catalog,
        "peer_stats": category.get("peer_stats"),
        "digest": [{k: d.get(k) for k in ("id", "kind", "title", "source", "trial_n", "patient_segment",
                                         "summary", "actionable", "deadline", "date") if d.get(k) is not None}
                   for d in (category.get("digest", []) or [])[:8]],
        "seasonal_beats": category.get("seasonal_beats"),
        "trend_signals": (category.get("trend_signals") or [])[:6],
        "shareable_content_titles": [c.get("title") for c in (category.get("patient_content_library") or [])][:5],
    }

    trigger_view: dict[str, Any] = {
        "id": trigger.get("id"), "kind": trigger.get("kind"), "scope": trigger.get("scope"),
        "source": trigger.get("source"), "urgency": trigger.get("urgency"),
        "expires_at": trigger.get("expires_at"),
        "payload": {k: v for k, v in payload.items() if k != "placeholder"},
    }
    if placeholder:
        trigger_view["payload_note"] = (
            "Trigger payload has NO specific details. Anchor the message on the merchant's own data "
            "(performance, offers, customer aggregate, signals) and category facts instead; do not invent "
            "event specifics.")
    if digest_item:
        trigger_view["resolved_digest_item"] = digest_item
    derived: dict[str, Any] = {}
    for k in ("deadline_iso", "due_date", "last_service_date", "stock_runs_out_iso", "wedding_date",
              "trial_date", "date", "opened_date", "match_time_iso", "last_refill"):
        hd = _human_date(payload.get(k))
        if hd:
            derived[f"{k}_human"] = hd
    if payload.get("available_slots"):
        derived["slot_labels"] = [s.get("label") for s in payload["available_slots"] if s.get("label")]
    if payload.get("next_session_options"):
        derived["slot_labels"] = [s.get("label") for s in payload["next_session_options"] if s.get("label")]
    if derived:
        trigger_view["derived"] = derived

    customer_view = None
    customer_name = None
    if customer:
        cid = customer.get("identity", {}) or {}
        rel = customer.get("relationship", {}) or {}
        customer_name = cid.get("name")
        customer_view = {
            "name": customer_name, "language_pref": cid.get("language_pref"), "age_band": cid.get("age_band"),
            "state": customer.get("state"), "relationship": rel,
            "preferences": customer.get("preferences"), "consent_scope": (customer.get("consent") or {}).get("scope"),
        }
        lv = _parse_date(rel.get("last_visit"))
        ref = _parse_date(payload.get("due_date")) or None
        if lv:
            customer_view["last_visit_human"] = lv.strftime("%-d %b %Y")
            if ref and ref > lv:
                customer_view["months_from_last_visit_to_due_date"] = _months_between(lv, ref)
        if payload.get("days_since_last_visit") is not None:
            customer_view["days_since_last_visit"] = payload["days_since_last_visit"]

    sal = L.customer_salutation(customer) if customer_facing and customer else L.salutation(merchant, slug)

    data = {
        "salutation_to_use": sal,
        "send_as": "merchant_on_behalf" if customer_facing else "vera",
        "language_rule": lang_note,
        "merchant": merchant_view,
        "category": category_view,
        "trigger": trigger_view,
    }
    if customer_view:
        data["customer"] = customer_view

    nums: set[str] = set()
    _collect_numbers(data, nums)
    # also raw inputs (covers anything we didn't surface explicitly)
    for raw in (merchant, trigger, customer or {}, category.get("peer_stats") or {}, digest_item or {}):
        _collect_numbers(raw, nums)

    return FactSheet(
        data=data, allowed_numbers=nums, salutation=sal, language=lang, language_note=lang_note,
        category_slug=slug, merchant_name=ident.get("name") or "", trigger_kind=str(trigger.get("kind") or ""),
        customer_facing=customer_facing, digest_item=digest_item, placeholder_payload=placeholder,
        taboos=taboos, active_offers=active, catalog_offers=catalog, customer_name=customer_name,
    )
