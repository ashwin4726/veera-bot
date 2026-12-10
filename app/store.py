"""In-memory state: versioned contexts, conversations, per-merchant engagement state."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

SCOPES = ("category", "merchant", "customer", "trigger")


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass
class Turn:
    role: str  # "vera" | "merchant" | "customer"
    body: str
    ts: str = field(default_factory=utcnow_iso)
    label: Optional[str] = None  # classifier label for inbound turns


@dataclass
class ConversationState:
    conversation_id: str
    merchant_id: Optional[str]
    customer_id: Optional[str] = None
    trigger_id: Optional[str] = None
    send_as: str = "vera"
    turns: list[Turn] = field(default_factory=list)
    phase: str = "pitch"  # pitch | qualifying | action | waiting | ended
    auto_reply_count: int = 0
    last_cta: Optional[str] = None
    language: Optional[str] = None  # last detected inbound language
    offered_next_step: Optional[str] = None
    off_topic_count: int = 0

    def vera_bodies(self) -> list[str]:
        return [t.body for t in self.turns if t.role == "vera"]


@dataclass
class MerchantState:
    merchant_id: str
    inbound_text_counts: dict[str, int] = field(default_factory=dict)  # normalized text -> count
    auto_reply_total: int = 0
    opted_out_until: Optional[float] = None  # epoch seconds
    last_outbound_at: Optional[float] = None
    sent_bodies: list[str] = field(default_factory=list)


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.started_at = time.time()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.contexts: dict[tuple[str, str], dict[str, Any]] = {}
            self.conversations: dict[str, ConversationState] = {}
            self.merchant_states: dict[str, MerchantState] = {}
            self.used_suppression_keys: set[str] = set()
            self.trigger_conversations: dict[tuple[str, str], str] = {}  # (merchant, trigger) -> conv

    # ---------------- contexts ----------------
    def upsert(self, scope: str, context_id: str, version: int, payload: dict) -> tuple[int, dict]:
        """Returns (http_status, body)."""
        if scope not in SCOPES:
            return 400, {"accepted": False, "reason": "invalid_scope", "details": f"scope must be one of {SCOPES}"}
        if not isinstance(payload, dict):
            return 400, {"accepted": False, "reason": "invalid_payload", "details": "payload must be an object"}
        with self._lock:
            cur = self.contexts.get((scope, context_id))
            if cur and cur["version"] >= version:
                return 409, {"accepted": False, "reason": "stale_version", "current_version": cur["version"]}
            stored_at = utcnow_iso()
            self.contexts[(scope, context_id)] = {"version": version, "payload": payload, "stored_at": stored_at}
        return 200, {"accepted": True, "ack_id": f"ack_{context_id}_v{version}", "stored_at": stored_at}

    def get(self, scope: str, context_id: Optional[str]) -> Optional[dict]:
        if not context_id:
            return None
        rec = self.contexts.get((scope, context_id))
        return rec["payload"] if rec else None

    def version(self, scope: str, context_id: Optional[str]) -> int:
        rec = self.contexts.get((scope, context_id or ""))
        return rec["version"] if rec else 0

    def counts(self) -> dict[str, int]:
        out = {s: 0 for s in SCOPES}
        for scope, _ in list(self.contexts.keys()):
            out[scope] = out.get(scope, 0) + 1
        return out

    def category_for(self, merchant: Optional[dict]) -> Optional[dict]:
        if not merchant:
            return None
        return self.get("category", merchant.get("category_slug"))

    # ---------------- engagement state ----------------
    def merchant_state(self, merchant_id: Optional[str]) -> MerchantState:
        mid = merchant_id or "_unknown"
        with self._lock:
            ms = self.merchant_states.get(mid)
            if ms is None:
                ms = MerchantState(merchant_id=mid)
                self.merchant_states[mid] = ms
            return ms

    def conversation(self, conversation_id: str, merchant_id: Optional[str] = None,
                     customer_id: Optional[str] = None) -> ConversationState:
        with self._lock:
            conv = self.conversations.get(conversation_id)
            if conv is None:
                conv = ConversationState(conversation_id=conversation_id, merchant_id=merchant_id,
                                         customer_id=customer_id,
                                         send_as="merchant_on_behalf" if customer_id else "vera")
                self.conversations[conversation_id] = conv
            else:
                if merchant_id and not conv.merchant_id:
                    conv.merchant_id = merchant_id
                if customer_id and not conv.customer_id:
                    conv.customer_id = customer_id
            return conv


STORE = Store()
