from __future__ import annotations

import re
import time
import unicodedata
from typing import Optional

from .composer.compose import compose_message
from .composer.language import detect_language
from .composer.validator import validate
from .store import Store


AUTO_PATTERNS = (
    "thank you for contacting", "will respond shortly", "will get back",
    "automated assistant", "auto reply", "business hours", "team will",
)
OPT_OUT = (
    "stop", "unsubscribe", "not interested", "don't message", "do not message",
    "band karo", "band kar", "nahi bhejna", "ruk jao",
)
HOSTILE = ("useless", "spam", "bothering", "why are you messaging", "stop messaging",
           "bakwas", "faltu", "bewakoof")
COMMIT = (
    "yes", "ok", "okay", "go ahead", "haan", "han", "kar do", "kardo", "confirm",
    "confirm", "lets do", "let's do", "join", "proceed", "next",
)
DEFER = ("later", "busy", "tomorrow", "baad mein", "baadme", "call back",
         "kal baat", "abhi nahi")
OFF_TOPIC = ("gst", "income tax", "weather", "cricket match", "election",
             "movie", "who is the pm", "capital")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def classify(text: str) -> str:
    low = normalize(text)
    if any(p in low for p in AUTO_PATTERNS):
        return "AUTO_REPLY"
    if any(p in low for p in OPT_OUT):
        return "OPT_OUT"
    if any(p in low for p in HOSTILE):
        return "HOSTILE"
    if any(re.search(rf"\b{re.escape(p)}\b", low) for p in COMMIT):
        return "COMMIT"
    if any(p in low for p in DEFER):
        return "DEFER"
    if any(p in low for p in OFF_TOPIC):
        return "OFF_TOPIC"
    if "?" in text:
        return "QUESTION"
    return "ENGAGED"


def _resolve_context(store: Store, conv, merchant_id: str | None,
                     customer_id: str | None):
    mid = merchant_id or conv.merchant_id
    cid = customer_id or conv.customer_id
    merchant = store.get("merchant", mid)
    if merchant:
        slug = merchant.get("category_slug")
    else:
        slug = None
    category = store.get("category", slug) if slug else {}
    customer = store.get("customer", cid) if cid else None
    trigger = store.get("trigger", conv.trigger_id) if conv.trigger_id else None
    return merchant or {}, category or {}, trigger or {}, customer


async def respond(store: Store, conversation_id: str, merchant_id: str | None,
                  customer_id: str | None, from_role: str, message: str) -> dict:
    conv = store.conversation(conversation_id, merchant_id, customer_id)
    conv.turns.append(__import__("app.store", fromlist=["Turn"]).Turn(role=from_role, body=message))
    ms = store.merchant_state(merchant_id or conv.merchant_id)
    detected = detect_language(message)
    if detected:
        conv.language = detected

    cls = classify(message)
    normalized = normalize(message)
    if normalized:
        ms.inbound_text_counts[normalized] = ms.inbound_text_counts.get(normalized, 0) + 1
        if cls == "AUTO_REPLY":
            ms.auto_reply_total += 1

    merchant, category, trigger, customer = _resolve_context(
        store, conv, merchant_id, customer_id)

    if cls == "AUTO_REPLY":
        count = ms.inbound_text_counts.get(normalized, 0)
        if count >= 3 or ms.auto_reply_total >= 3:
            conv.phase = "ended"
            return {"action": "end", "rationale": "AUTO_REPLY: repeated canned response from the merchant; ending to avoid spam."}
        if count >= 2:
            conv.phase = "waiting"
            return {"action": "wait", "wait_seconds": 86400,
                    "rationale": "AUTO_REPLY: second repeated canned response; waiting 24 hours before another contact."}
        conv.phase = "waiting"
        return {
            "action": "send",
            "body": "Looks like an auto-reply. When the owner sees this, just reply YES and I will proceed.",
            "cta": "binary_yes_no",
            "rationale": "AUTO_REPLY: first detected canned response; one short owner-flag and one low-friction CTA.",
        }

    if cls == "OPT_OUT" or cls == "HOSTILE":
        conv.phase = "ended"
        ms.opted_out_until = time.time() + 30 * 86400
        if cls == "HOSTILE":
            return {"action": "send", "body": "Sorry, I won't message again. Reply 'Hi Vera' anytime.",
                    "cta": "none",
                    "rationale": "HOSTILE: acknowledged the abuse, opted the merchant out for 30 days, and sent a graceful exit."}
        return {"action": "end", "rationale": "OPT_OUT: explicit stop request; suppressing merchant triggers for 30 days."}

    if cls == "DEFER":
        conv.phase = "waiting"
        wait = 14400
        match = re.search(r"in\s+(\d+)\s+(hour|hr|min|minute)", message.lower())
        if match:
            amount = int(match.group(1))
            wait = amount * 60 if "min" in match.group(2) else amount * 3600
        return {"action": "wait", "wait_seconds": wait,
                "rationale": "DEFER: merchant requested time; waiting before resuming."}

    if cls == "COMMIT":
        conv.phase = "action"
        topic = (trigger.get("payload") or {}).get("intent_topic") or trigger.get("kind")
        if topic:
            body = f"Done — I’m drafting the next step for {str(topic).replace('_', ' ')} now. Confirm and I’ll proceed."
        else:
            body = "Done — I’m drafting the next step now. Confirm and I’ll proceed."
        return {"action": "send", "body": body, "cta": "binary_confirm_cancel",
                "rationale": "COMMIT: switched immediately to action mode and offered a concrete next step."}

    if cls == "OFF_TOPIC":
        conv.phase = "qualifying"
        return {"action": "send",
                "body": "That's outside my remit; I can help with your Vera plan. Want me to continue with the original request?",
                "cta": "binary_yes_no",
                "rationale": "OFF_TOPIC: politely declined and redirected to the original trigger."}

    if cls == "QUESTION":
        conv.phase = "qualifying"
        item = (trigger.get("payload") or {}).get("top_item_id") if trigger else None
        digest = next((d for d in (category.get("digest") or []) if d.get("id") == item), None)
        if digest:
            body = f"{digest.get('title')}. Source: {digest.get('source')}. Want me to send the details?"
        else:
            body = "I can only confirm the details already in your Vera context. Want me to check the next step?"
        return {"action": "send", "body": body, "cta": "binary_yes_no",
                "rationale": "QUESTION: answered only from the resolved FactSheet/context and offered one next step."}

    conv.phase = "qualifying"
    conv.off_topic_count += 1
    if conv.off_topic_count >= 3 or conv.turns.__len__() >= 5:
        conv.phase = "ended"
        return {"action": "end",
                "rationale": "ENGAGED: no progress after multiple turns; ending gracefully to avoid continued nudging."}

    previous = conv.vera_bodies()
    kind = str(trigger.get("kind") or "generic")
    if trigger:
        composed = await compose_message(category, merchant, trigger, customer,
                                         previous_bodies=previous,
                                         first_touch=(len(previous) == 0))
        body = composed["body"]
        cta = composed["cta"]
    else:
        body = "Thanks — I have recorded the request and will share the concrete next step. Please reply CONFIRM to proceed."
        cta = "binary_confirm_cancel"
    conv.turns.append(__import__("app.store", fromlist=["Turn"]).Turn(role="vera", body=body))
    if merchant_id:
        store.merchant_state(merchant_id).sent_bodies.append(body)
    return {"action": "send", "body": body, "cta": cta,
            "rationale": f"ENGAGED: classified as substantive; advanced the existing '{kind}' conversation with one next step."}
