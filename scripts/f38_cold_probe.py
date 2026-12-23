"""Validate a recorded cold-agent attempt without inventing measurements."""
import argparse
import datetime
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlparse


def validate(receipt):
    required = {
        "head", "published_head_or_preview", "timestamp", "environment",
        "model", "model_version", "adapter", "token_source", "urls", "target",
        "check_rc", "check_status", "run_rc", "input", "output", "false_post_rc",
        "delta", "witness", "capsule_sha256", "repaired_sha256", "ttfp_s",
        "ttfp_tokens", "repair_turns", "tool_calls", "discovery_failures",
        "http_404_count", "limits", "final_reason", "kind",
        "proof_tier", "repair_check_rc", "repair_check_status",
        "pre_sha256", "repaired_pre_sha256"
    }
    if not isinstance(receipt, dict) or not required.issubset(receipt):
        raise ValueError("missing required fields")
    if receipt["kind"] not in ("real", "fixture"):
        raise ValueError("invalid kind")
    for field in ("head", "capsule_sha256", "repaired_sha256", "pre_sha256", "repaired_pre_sha256"):
        if not isinstance(receipt[field], str) or not re.fullmatch(
                r"[0-9a-f]{40}" if field == "head" else r"[0-9a-f]{64}", receipt[field]):
            raise ValueError("invalid " + field)
    datetime.datetime.fromisoformat(receipt["timestamp"].replace("Z", "+00:00"))
    for field in ("environment", "model", "model_version", "adapter", "token_source",
                  "published_head_or_preview", "target", "delta", "witness", "final_reason"):
        if not isinstance(receipt[field], str) or not receipt[field].strip():
            raise ValueError("invalid " + field)
    if type(receipt["ttfp_s"]) not in (int, float) or receipt["ttfp_s"] < 0:
        raise ValueError("invalid elapsed time")
    for field in ("repair_turns", "tool_calls", "http_404_count"):
        if type(receipt[field]) is not int or receipt[field] < 0:
            raise ValueError("invalid " + field)
    if not isinstance(receipt["urls"], list) or not receipt["urls"]:
        raise ValueError("URLs required")
    for item in receipt["urls"]:
        if (not isinstance(item, dict) or set(item) != {"url", "status", "lang"}
                or urlparse(item["url"]).scheme not in ("http", "https")
                or type(item["status"]) is not int or item["lang"] not in ("en", "pt")):
            raise ValueError("invalid URL record")
    if sum(item["status"] == 404 for item in receipt["urls"]) != receipt["http_404_count"]:
        raise ValueError("404 count mismatch")
    tokens = receipt["ttfp_tokens"]
    if not isinstance(tokens, dict) or set(tokens) != {"input", "output"}:
        raise ValueError("invalid token counts")
    for value in tokens.values():
        if value != "unavailable" and (type(value) is not int or value < 0):
            raise ValueError("invalid token count")
    if "unavailable" in tokens.values() and receipt["token_source"] == "available":
        raise ValueError("missing token source reason")
    if not isinstance(receipt["discovery_failures"], list) or not isinstance(receipt["limits"], list):
        raise ValueError("invalid lists")
    for field in ("check_rc", "run_rc", "input", "output", "false_post_rc", "repair_check_rc"):
        if type(receipt[field]) is not int:
            raise ValueError("invalid " + field)
    if (receipt["check_rc"], receipt["check_status"], receipt["run_rc"],
            receipt["input"], receipt["output"], receipt["false_post_rc"]) != (0, "PROVED", 0, 7, 30, 1):
        raise ValueError("task not completed")
    if (receipt["proof_tier"], receipt["repair_check_rc"],
            receipt["repair_check_status"]) != ("SMT_PROVED", 0, "PROVED"):
        raise ValueError("missing successful formal repair")
    if receipt["pre_sha256"] != receipt["repaired_pre_sha256"]:
        raise ValueError("repair changed PRE")
    if "POST" not in receipt["delta"] or receipt["repair_turns"] < 1:
        raise ValueError("no POST repair evidence")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["validate"])
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    try:
        validate(json.loads(Path(args.receipt).read_text(encoding="utf-8")))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    print("VALID schema and reported result; evidence still needs independent verification")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
