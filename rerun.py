"""Prepare the original requests offline. Only --generate contacts local Ollama."""

import argparse
import http.client
import json
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def request_body(protocol, item, group, index):
    """Keep the official facts, planted error and gold spans out of the prompt."""
    fields = protocol["partitions"][group][index]
    extracted = {
        "type": "object",
        "properties": {f: {"type": "array", "items": {"type": "string"}} for f in fields},
        "required": fields,
        "additionalProperties": False,
    }
    return {
        "model": protocol["model"],
        "system": protocol["systems"][group][index],
        "prompt": "【待审核稿件】\n" + item["draft"],
        "stream": False,
        "format": {
            "type": "object",
            "properties": {"extracted": extracted},
            "required": ["extracted"],
            "additionalProperties": False,
        },
        "options": item["options"],
    }


def plan(protocol, drafts):
    for item in drafts:
        for group in item["group_order"]:
            for index in range(len(protocol["partitions"][group])):
                key = dict(
                    case=item["case"], variant=item["variant"], group=group, subset_index=index
                )
                yield key, request_body(protocol, item, group, index)


def local_request(path, body=None):
    # A direct HTTP connection ignores proxy settings and never follows redirects.
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=300 if body else 5)
    try:
        if body is None:
            conn.request("GET", path)
        else:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            conn.request("POST", path, data, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama returned HTTP {response.status} for {path}")
        obj = json.load(response)
        if not isinstance(obj, dict):
            raise RuntimeError("Unexpected Ollama response")
        return obj
    finally:
        conn.close()


def generate(protocol, requests, destination):
    models = local_request("/api/tags")["models"]
    if not any(
        m.get("name") == protocol["model"] and m.get("digest") == protocol["model_digest"]
        for m in models
    ):
        raise RuntimeError("Original model tag and digest required. No model was downloaded.")

    destination.parent.mkdir(exist_ok=True)
    # Exclusive creation protects earlier runs. Keep partial results if a call fails.
    with destination.open("x", encoding="utf-8") as output:
        for number, (key, body) in enumerate(requests, 1):
            print(f"Generating {number}/{len(requests)}", flush=True)
            start = time.perf_counter()
            raw = local_request("/api/generate", body)
            elapsed = round(time.perf_counter() - start, 6)
            if raw.get("done") is not True or not isinstance(raw.get("response"), str):
                raise RuntimeError("Incomplete Ollama response")
            row = dict(
                key,
                response=raw["response"],
                input_tokens=raw["prompt_eval_count"],
                output_tokens=raw["eval_count"],
                wall_seconds=elapsed,
            )
            print(json.dumps(row, ensure_ascii=False), file=output, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generate", action="store_true", help="Run new inference on the local model")
    args = parser.parse_args()
    protocol = json.loads((ROOT / "data/protocol.json").read_text(encoding="utf-8"))
    drafts = json.loads((ROOT / "data/drafts.json").read_text(encoding="utf-8"))
    requests = list(plan(protocol, drafts))
    if not args.generate:
        print(f"Dry run: {len(requests)} requests for {len(drafts)} drafts. No model calls.")
        return

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = ROOT / "runs" / f"qwen-{stamp}.jsonl"
    print(f"New inference output: {path.relative_to(ROOT)}")
    try:
        generate(protocol, requests, path)
    except (OSError, http.client.HTTPException, RuntimeError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"Stopped: {exc}. Any partial output is incomplete.\n")
    print(f"Score from the repository root: python3 replay.py --responses {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
