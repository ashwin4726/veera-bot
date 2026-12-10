from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot import compose


def main() -> None:
    dataset = ROOT.parent / "magicpin-ai-challenge" / "dataset" / "expanded"
    pairs = json.loads((dataset / "test_pairs.json").read_text())["pairs"]
    lines = []
    for pair in pairs:
        trigger = json.loads((dataset / "triggers" / f"{pair['trigger_id']}.json").read_text())
        merchant = json.loads((dataset / "merchants" / f"{pair['merchant_id']}.json").read_text())
        category = json.loads((dataset / "categories" / f"{merchant['category_slug']}.json").read_text())
        customer = None
        if pair.get("customer_id"):
            customer_path = next((dataset / "customers").glob(f"{pair['customer_id']}*.json"), None)
            if customer_path:
                customer = json.loads(customer_path.read_text())
        message = compose(category, merchant, trigger, customer)
        lines.append(json.dumps({
            "test_id": pair["test_id"],
            "body": message["body"],
            "cta": message["cta"],
            "send_as": message["send_as"],
            "template_name": message["template_name"],
            "template_params": message["template_params"],
            "rationale": message["rationale"],
        }, ensure_ascii=False))
    out = ROOT / "submission.jsonl"
    out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    print(f"Wrote {len(lines)} lines to {out}")


if __name__ == "__main__":
    main()
