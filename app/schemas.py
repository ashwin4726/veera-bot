from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ContextRequest(StrictModel):
    scope: str
    context_id: str = Field(min_length=1)
    version: int = Field(ge=0)
    payload: dict[str, Any]
    delivered_at: str | None = None


class TickRequest(StrictModel):
    now: str
    available_triggers: list[str] = Field(default_factory=list)


class ReplyRequest(StrictModel):
    conversation_id: str
    merchant_id: str | None = None
    customer_id: str | None = None
    from_role: Literal["merchant", "customer"] = "merchant"
    message: str
    received_at: str | None = None
    turn_number: int | None = None


class ContextResponse(StrictModel):
    accepted: bool
    ack_id: str | None = None
    stored_at: str | None = None
    reason: str | None = None
    current_version: int | None = None
    details: str | None = None
