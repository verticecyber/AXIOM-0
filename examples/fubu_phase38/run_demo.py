"""Run phase 38 pure capsule fixtures through the installed CLI."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def require_int(value):
    if type(value) is not int or not 0 <= value <= 1000000:
        raise ValueError("expected integer in [0, 1000000]")
    return value


def validate(data):
    if type(data) is not dict or set(data) != {"reserve", "reconcile"}:
        raise ValueError("invalid fixture schema")
    if type(data["reserve"]) is not list or not data["reserve"]:
        raise ValueError("reserve cases required")
    if type(data["reconcile"]) is not list or not data["reconcile"]:
        raise ValueError("reconcile cases required")
    for case in data["reserve"]:
        if type(case) is not dict or set(case) != {"input", "expected"}:
            raise ValueError("invalid reserve case")
        values = case["input"]
        if type(values) is not list or len(values) != 4:
            raise ValueError("four inputs required")
        limit, spent, reserved, request = map(require_int, values)
        if request < 1 or spent + reserved > limit:
            raise ValueError("input violates PRE")
        if type(case["expected"]) is not int:
            raise ValueError("integer expected required")
    for case in data["reconcile"]:
        if type(case) is not dict or set(case) != {"lines", "expected", "total"}:
            raise ValueError("invalid reconciliation case")
        lines = case["lines"]
        expected = case["expected"]
        if type(lines) is not list or not 1 <= len(lines) <= 100:
            raise ValueError("batch size outside [1,100]")
        if type(expected) is not list or len(expected) != len(lines):
            raise ValueError("invalid expected results")
        if any(type(v) is not int for v in expected) or type(case["total"]) is not int:
            raise ValueError("integer expected results required")
        for row in lines:
            if type(row) is not list or len(row) != 2:
                raise ValueError("invalid reconciliation row")
            for value in row:
                require_int(value)


def call(*args):
    return subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", *args],
                          text=True, capture_output=True, timeout=120)


def verify(path):
    result = call("check", str(path), "--json")
    if result.returncode:
        raise ValueError(f"check failed: {result.stdout} {result.stderr}")
    doc = json.loads(result.stdout)
    if (doc.get("status") != "PROVED" or not doc.get("capsules")
            or any(c.get("tier") != "SMT_PROVED" for c in doc["capsules"])):
        raise ValueError("formal proof required")
    return {"rc": result.returncode, "status": doc["status"],
            "capsules": doc["capsules"]}


def run(path, inputs):
    result = call("run", str(path), "--ints=" + ",".join(map(str, inputs)),
                  "--target", "c11")
    matches = re.findall(r"^OUTCOME:\s+OK\(value=(-?\d+),", result.stdout, re.M)
    if result.returncode or len(matches) != 1 or len(re.findall(r"^OUTCOME:", result.stdout, re.M)) != 1:
        raise ValueError(f"run failed: {result.stdout} {result.stderr}")
    return {"rc": result.returncode, "value": int(matches[0])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True)
    args = parser.parse_args()
    try:
        data = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        validate(data)
        reserve = HERE / "reserve_budget.ax"
        delta = HERE / "reconcile_delta.ax"
        receipts = {"proofs": {"reserve": verify(reserve), "reconcile": verify(delta)},
                    "reserve": [], "reconcile": []}
        for case in data["reserve"]:
            observed = run(reserve, case["input"])
            if observed["value"] != case["expected"]:
                raise ValueError("reserve result differs")
            receipts["reserve"].append({"input": case["input"], **observed})
        for case in data["reconcile"]:
            observed = [run(delta, row) for row in case["lines"]]
            values = [item["value"] for item in observed]
            if values != case["expected"] or sum(values) != case["total"]:
                raise ValueError("reconciliation result differs")
            receipts["reconcile"].append({"lines": case["lines"], "results": observed,
                                           "total": sum(values)})
        print(json.dumps(receipts, indent=2))
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "REJECTED", "error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
