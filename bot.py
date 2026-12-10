from __future__ import annotations

import asyncio
from typing import Optional

from app.composer.compose import compose_message


def compose(category, merchant, trigger, customer: Optional[dict] = None) -> dict:
    return asyncio.run(compose_message(category or {}, merchant or {}, trigger or {}, customer))
