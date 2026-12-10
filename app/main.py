from __future__ import annotations

import time

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from . import config
from .planner import plan_tick
from .reply_engine import respond
from .schemas import ContextRequest, ReplyRequest, TickRequest
from .store import STORE


app = FastAPI(title="Vera Bot", version=config.BOT_VERSION)


@app.get("/v1/healthz")
async def healthz():
    return {
        "status": "ok",
        "uptime_seconds": max(0, int(time.time() - STORE.started_at)),
        "contexts_loaded": STORE.counts(),
    }


@app.get("/v1/metadata")
async def metadata():
    return {
        "team_name": config.TEAM_NAME,
        "team_members": config.TEAM_MEMBERS,
        "model": config.MODEL,
        "approach": config.APPROACH,
        "contact_email": config.CONTACT_EMAIL,
        "version": config.BOT_VERSION,
        "submitted_at": config.SUBMITTED_AT,
    }


@app.post("/v1/context")
async def context(req: ContextRequest):
    status, body = STORE.upsert(req.scope, req.context_id, req.version, req.payload)
    return JSONResponse(status_code=status, content=body)


@app.post("/v1/tick")
async def tick(req: TickRequest):
    try:
        return await plan_tick(STORE, req.now, req.available_triggers)
    except Exception:
        return {"actions": []}


@app.post("/v1/reply")
async def reply(req: ReplyRequest):
    try:
        return await respond(STORE, req.conversation_id, req.merchant_id, req.customer_id,
                             req.from_role, req.message)
    except Exception:
        return {"action": "end", "rationale": "Internal safety fallback: conversation ended gracefully."}


@app.post("/v1/teardown")
async def teardown():
    STORE.reset()
    return {"accepted": True}
