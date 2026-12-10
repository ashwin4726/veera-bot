from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from typing import Any, Optional

from . import config
from .composer.compose import compose_message
from .store import Store


def _parse_iso(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _merchant_id(trigger: dict) -> Optional[str]:
    return trigger.get("merchant_id") or (trigger.get("payload") or {}).get("merchant_id")


def _customer_id(trigger: dict) -> Optional[str]:
    return trigger.get("customer_id") or (trigger.get("payload") or {}).get("customer_id")


def _conversation_id(mid: str, kind: str, now: str) -> str:
    short = re.sub(r"[^a-z0-9]+", "_", mid.lower()).strip("_")[:16] or "merchant"
    date = now[:10].replace("-", "")
    base = f"conv_{short}_{kind or 'trigger'}_{date}"
    suffix = 2
    candidate = base
    while candidate in STORE.conversations:
        candidate = f"{base}_{suffix}"
        suffix += 1
    return candidate


STORE: Store


async def plan_tick(store: Store, now: str, available: list[str]) -> dict:
    global STORE
    STORE = store
    actions: list[dict] = []
    now_dt = _parse_iso(now) or datetime.now(timezone.utc)
    selected: list[tuple[dict, dict, dict, Optional[dict]]] = []
    seen_merchants: set[str] = set()

    for tid in available[:100]:
        trigger = store.get("trigger", tid)
        if not trigger:
            continue
        if tid not in available:
            continue
        expires = _parse_iso(trigger.get("expires_at"))
        if expires and expires < now_dt:
            continue

        suppression = trigger.get("suppression_key")
        if suppression and suppression in store.used_suppression_keys:
            continue
        mid = _merchant_id(trigger)
        cid = _customer_id(trigger)
        if not mid:
            continue
        ms = store.merchant_state(mid)
        if ms.opted_out_until and ms.opted_out_until > now_dt.timestamp():
            continue
        if mid in seen_merchants:
            continue
        if (mid, tid) in store.trigger_conversations:
            conv_id = store.trigger_conversations[(mid, tid)]
            conv = store.conversations.get(conv_id)
            if conv and conv.phase != "ended":
                continue

        merchant = store.get("merchant", mid)
        if not merchant:
            continue
        slug = merchant.get("category_slug") or (trigger.get("payload") or {}).get("category")
        category = store.get("category", slug) if slug else None
        customer = store.get("customer", cid) if cid else None
        if trigger.get("scope") == "customer" or cid:
            if customer:
                consent = (customer.get("consent") or {}).get("scope", [])
                purpose_map = {
                    "recall_due": "recall_reminders",
                    "appointment_tomorrow": "appointment_reminders",
                    "trial_followup": "recall_reminders",
                    "wedding_package_followup": "promotional",
                    "chronic_refill_due": "medication_refills",
                }
                kind = trigger.get("kind")
                required = purpose_map.get(kind)
                if required and required not in consent:
                    continue
        kind = str(trigger.get("kind") or "")
        payload = trigger.get("payload") or {}
        if kind == "festival_upcoming":
            days = payload.get("days_until")
            if isinstance(days, (int, float)) and days > 30:
                continue
        if kind == "seasonal_perf_dip" and payload.get("is_expected_seasonal") is True:
            pass
        selected.append((trigger, merchant, category or {}, customer))

    def rank(item):
        trigger = item[0]
        return (-int(trigger.get("urgency") or 1), 0 if trigger.get("source") == "internal" else 1)

    selected.sort(key=rank)
    selected = selected[: config.MAX_ACTIONS_PER_TICK]
    sem = asyncio.Semaphore(config.MAX_CONCURRENCY)

    async def one(item):
        trigger, merchant, category, customer = item
        mid = _merchant_id(trigger) or merchant.get("merchant_id") or ""
        tid = trigger.get("id") or ""
        async with sem:
            return await compose_message(category, merchant, trigger, customer, tid=tid)

    if not selected:
        return {"actions": []}
    results = await asyncio.wait_for(
        asyncio.gather(*(one(item) for item in selected)),
        timeout=config.CALL_DEADLINE,
    )

    for item, composed in zip(selected, results):
        trigger, merchant, category, customer = item
        mid = _merchant_id(trigger) or merchant.get("merchant_id") or ""
        cid = _customer_id(trigger)
        kind = str(trigger.get("kind") or "generic")
        suppression = trigger.get("suppression_key") or f"{kind}:{mid}"
        conv_id = _conversation_id(mid, kind, now)
        conv = store.conversation(conv_id, mid, cid)
        conv.trigger_id = trigger.get("id")
        conv.last_cta = composed["cta"]
        conv.phase = "waiting"
        conv.turns.append(__import__("app.store", fromlist=["Turn"]).Turn(role="vera", body=composed["body"]))
        store.trigger_conversations[(mid, trigger.get("id") or "")] = conv_id
        store.used_suppression_keys.add(suppression)
        ms = store.merchant_state(mid)
        ms.sent_bodies.append(composed["body"])
        ms.last_outbound_at = now_dt.timestamp()
        seen_merchants.add(mid)
        actions.append({
            "conversation_id": conv_id,
            "merchant_id": mid,
            "customer_id": cid,
            "send_as": composed["send_as"],
            "trigger_id": trigger.get("id"),
            "template_name": composed["template_name"],
            "template_params": composed["template_params"],
            "body": composed["body"],
            "cta": composed["cta"],
            "suppression_key": suppression,
            "rationale": composed["rationale"],
        })
    return {"actions": actions[:20]}
