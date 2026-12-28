"""Phase 43 test worker: same stdin/stdout protocol as the real worker.

Behavior is selected by inert comment markers in the submitted source:
vs_barrier (wait for <test_barrier_dir>/release), vs_forge (tamper the
subject binding), vs_big (oversized stdout), vs_sleep (hang), vs_child
(spawn a same-group child then hang), vs_crash (stderr + rc 3).
Any other source delegates to the real F39 envelope logic.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def main() -> int:
    raw = sys.stdin.buffer.read()
    try:
        envelope = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        print(f"fake worker bad envelope: {exc}", file=sys.stderr)
        return 1
    source = envelope.get("source") or ""
    barrier_dir = envelope.get("test_barrier_dir")
    if "vs_barrier" in source and barrier_dir:
        root = Path(barrier_dir)
        root.mkdir(parents=True, exist_ok=True)
        (root / f"{envelope['task_id']}.started").write_text(str(os.getpid()), encoding="utf-8")
        deadline = float(envelope.get("deadline_monotonic") or 0)
        while not (root / "release").exists():
            if deadline and time.monotonic() >= deadline:
                break
            time.sleep(0.01)
    if "vs_sleep" in source:
        time.sleep(120)
        return 0
    if "vs_child" in source:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        if barrier_dir:
            root = Path(barrier_dir)
            root.mkdir(parents=True, exist_ok=True)
            (root / f"{envelope['task_id']}.childpid").write_text(str(child.pid), encoding="utf-8")
        time.sleep(120)
        return 0
    if "vs_rlimitfail" in source:
        print("RLIMIT_FAILED:PermissionError", file=sys.stderr, flush=True)
        return 4
    if "vs_crash" in source:
        print("fake crash marker on stderr", file=sys.stderr, flush=True)
        return 3
    if "vs_big" in source:
        sys.stdout.write("x" * 700_000)
        sys.stdout.flush()
        return 0

    from axiomc.oracle_worker import run_check_envelope

    result = run_check_envelope(
        {"schema": "axiom.local-oracle.v1", "operation": "check", "source": source})
    if "vs_forge" in source:
        result = dict(result)
        result["subject_sha256"] = "0" * 64
    wrapper = {
        "schema": "axiom.verify-service.worker-result.v1",
        "task_id": envelope["task_id"],
        "request_id": envelope["request_id"],
        "principal_id": envelope["principal_id"],
        "project_id": envelope["project_id"],
        "source_sha256": envelope["source_sha256"],
        "config_sha256": envelope["config_sha256"],
        "result": result,
    }
    sys.stdout.write(json.dumps(wrapper, sort_keys=True, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
