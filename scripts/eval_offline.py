from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot import compose


def main() -> None:
    dataset = ROOT.parent / "magicpin-ai-challenge" / "dataset" / "expanded"
    rows = []
    by_kind: dict[str, list[int]] = {}
    for trigger_path in sorted((dataset / "triggers").glob("*.json")):
        trigger = json.loads(trigger_path.read_text())
        mid = trigger.get("merchant_id") or (trigger.get("payload") or {}).get("merchant_id")
        merchant_path = next(((dataset / "merchants").glob(f"{mid}*.json")), None)
        customer = None
        cid = trigger.get("customer_id") or (trigger.get("payload") or {}).get("customer_id")
        if cid:
            customer_path = next(((dataset / "customers").glob(f"{cid}*.json")), None)
            if customer_path:
                customer = json.loads(customer_path.read_text())
        if not mid or not merchant_path:
            continue
        merchant = json.loads(merchant_path.read_text())
        category_path = dataset / "categories" / f"{merchant['category_slug']}.json"
        category = json.loads(category_path.read_text())
        message = compose(category, merchant, trigger, customer)
        kind = trigger.get("kind", "generic")
        length = len(message["body"])
        url = "http://" in message["body"].lower() or "https://" in message["body"].lower()
        score = 10 if length <= 320 and not url else 7
        by_kind.setdefault(kind, []).append(score)
        rows.append({"trigger_id": trigger_path.stem, "kind": kind,
                     "body_chars": length, "cta": message["cta"], "rationale": message["rationale"]})
    out = ROOT / "offline_eval.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["trigger_id", "kind", "body_chars", "cta", "rationale"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {out}")
    for kind, scores in sorted(by_kind.items()):
        print(f"{kind}: {sum(scores) / len(scores):.1f}")


if __name__ == "__main__":
    main()
