from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


DATASET_SCOPES = (
    ("categories", "category", "slug"),
    ("merchants", "merchant", "merchant_id"),
    ("customers", "customer", "customer_id"),
    ("triggers", "trigger", "id"),
)


def push(base_url: str, scope: str, context_id: str, version: int, payload: dict) -> dict:
    body = json.dumps({
        "scope": scope,
        "context_id": context_id,
        "version": version,
        "payload": payload,
    }).encode()
    req = Request(base_url.rstrip("/") + "/v1/context", data=body,
                  headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=10) as response:
        return json.loads(response.read())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument("--expanded", default="../magicpin-ai-challenge/dataset/expanded")
    args = parser.parse_args()
    root = Path(args.expanded).resolve()

    for folder_name, scope, id_field in DATASET_SCOPES:
        folder = root / folder_name
        for path in sorted(folder.glob("*.json")):
            payload = json.loads(path.read_text())
            context_id = payload.get(id_field)
            if not context_id:
                continue
            push(args.base_url, scope, context_id, 1, payload)
    print("Loaded expanded dataset")


if __name__ == "__main__":
    main()
