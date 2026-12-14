"""Phase 25 (P0-26): EXECUTED baselines — never hardcoded annotations.

Python baseline: the candidate/reference source is really run in a
subprocess (``sys.executable``) with stdin vectors. Rust baseline: really
compiled with ``rustc`` and run when a toolchain exists; without one the
arm is reported ``unavailable`` (no invented numbers, ever).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional


def _run(argv: List[str], stdin_text: str, timeout: float = 10.0, cwd: Optional[str] = None) -> Dict[str, Any]:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(argv, input=stdin_text, capture_output=True,
                              text=True, timeout=timeout, cwd=cwd)
        return {
            "status": "ran",
            "rc": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr[-2000:],
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "rc": None, "stdout": "", "stderr": "",
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2)}
    except OSError as exc:
        return {"status": "unavailable", "rc": None, "stdout": "", "stderr": str(exc),
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2)}


def run_python_source(source: str, input_ints: List[int], timeout: float = 10.0) -> Dict[str, Any]:
    """Execute a Python candidate: ints on stdin (one per line), result on stdout."""
    stdin_text = "\n".join(str(v) for v in input_ints) + ("\n" if input_ints else "")
    r = _run([sys.executable, "-I", "-c", source], stdin_text, timeout=timeout)
    r["arm"] = "python"
    return r


def run_rust_source(source: str, input_ints: List[int], timeout: float = 30.0) -> Dict[str, Any]:
    """Compile+run a Rust candidate with rustc; 'unavailable' without a toolchain."""
    rustc = shutil.which("rustc")
    if not rustc:
        return {"arm": "rust", "status": "unavailable", "rc": None, "stdout": "",
                "stderr": "rustc not found on PATH", "elapsed_ms": 0.0}
    stdin_text = "\n".join(str(v) for v in input_ints) + ("\n" if input_ints else "")
    with tempfile.TemporaryDirectory(prefix="ax_rust_base_") as td:
        src = os.path.join(td, "main.rs")
        exe = os.path.join(td, "main")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(source)
        comp = _run([rustc, "-O", src, "-o", exe], "", timeout=timeout)
        if comp["status"] != "ran" or comp["rc"] != 0:
            comp["arm"] = "rust"
            comp["status"] = "compile_failed" if comp["status"] == "ran" else comp["status"]
            return comp
        r = _run([exe], stdin_text, timeout=10.0)
        r["arm"] = "rust"
        return r


def grade_int_output(run_result: Dict[str, Any], expected: int) -> bool:
    """True iff the executed arm exited 0 and printed exactly the expected int."""
    if run_result.get("status") != "ran" or run_result.get("rc") != 0:
        return False
    out = (run_result.get("stdout") or "").strip()
    try:
        return int(out.split()[0]) == expected if out else False
    except (ValueError, IndexError):
        return False
