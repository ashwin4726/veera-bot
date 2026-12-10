from __future__ import annotations

from typing import Any

from app.store import STORE
from app.reply_engine import respond


def respond_adapter(state: dict, merchant_message: str) -> dict:
    merchant_id = state.get("merchant_id")
    conversation_id = state.get("conversation_id", "conv_local")
    return respond(STORE, conversation_id, merchant_id, state.get("customer_id"),
                   "merchant", merchant_message)
