#!/usr/bin/env python3
"""F44 clean-tree distribution gate with ordered, read-verified evidence."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from release42 import parse_lock, verify_lock_artifacts


ROOT = Path(__file__).resolve().parents[1]
CORE = ("clean-tree", "mirror", "wheel-a", "wheel-b", "wheel-identity",
        "cold-install-311", "cold-install-312", "cross-runtime", "suite-311", "suite-312")
REGRESSION = ("f38-smoke", "f39-replay", "f40", "f41", "f42", "f43",
              "historical", "make-test", "site-byte-identity", "final-clean-tree")
SCHEMA = "axiom.phase44-gate.v1"
REPLAY_SHA = "dfd5efaa8979621945d71ab0e074f6bda18abe71f7ac6ccf73d20808695b13d5"


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(log_base, name, command, env, cwd=ROOT):
    started = time.monotonic()
    log = log_base / (name + ".log")
    cmd = list(map(str, command))
    # Both complete test discoveries run inside this single step.
    timeout = 5400 if name == "make-test" else 2700
    with log.open("wb") as output:
        try:
            rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=output,
                                stderr=subprocess.STDOUT, timeout=timeout).returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            output.write((f"\n{type(exc).__name__}: {exc}\n").encode())
            rc = 125
    item = {"name": name, "command": cmd, "expected_rc": 0, "observed_rc": rc,
            "classification": "PASS" if rc == 0 else "FAIL", "log": f"logs/{log.name}",
            "log_sha256": digest(log), "duration_ms": round((time.monotonic() - started) * 1000)}
    print(f"{name} {item['classification']} rc={rc} ({item['duration_ms']} ms)", flush=True)
    return item


def verify_receipt(path, head, tree):
    data = json.loads(path.read_text(encoding="utf-8"))
    if set(data) != {"schema", "head", "tree", "scope", "result", "steps",
                     "environment", "started_utc"} or data["schema"] != SCHEMA:
        raise ValueError("invalid F44 receipt schema")
    if (data["head"], data["tree"]) != (head, tree):
        raise ValueError("F44 receipt source identity mismatch")
    scope = data["scope"]
    if scope not in ("core", "local"):
        raise ValueError("invalid F44 gate scope")
    mandatory = CORE if scope == "core" else CORE + REGRESSION
    if not data["steps"]:
        raise ValueError("F44 receipt without steps")
    names = tuple(step["name"] for step in data["steps"])
    if names != mandatory[:len(names)]:
        raise ValueError("F44 receipt steps missing, out of order or unexpected")
    for step in data["steps"]:
        name = step["name"]
        if set(step) != {"name", "command", "expected_rc", "observed_rc", "classification",
                        "log", "log_sha256", "duration_ms"}:
            raise ValueError(f"invalid step schema: {name}")
        if step["log"] != f"logs/{name}.log" or digest(path.parent / step["log"]) != step["log_sha256"]:
            raise ValueError(f"log mismatch: {name}")
        if (type(step["expected_rc"]) is not int or step["expected_rc"] != 0
                or type(step["observed_rc"]) is not int
                or step["classification"] != ("PASS" if step["observed_rc"] == 0 else "FAIL")):
            raise ValueError(f"classification mismatch: {name}")
        if not step["command"] or type(step["duration_ms"]) is not int or step["duration_ms"] < 0:
            raise ValueError(f"missing command or duration: {name}")
    recorded_failure = [item["name"] for item in data["steps"] if item["observed_rc"] != 0]
    if data["result"] == "PASS":
        if names != mandatory or recorded_failure:
            raise ValueError("incomplete or failed PASS receipt")
    elif data["result"] != "FAIL" or recorded_failure != [names[-1]]:
        raise ValueError("FAIL receipt must end in the recording of one failure")
    return data


def check_mirror(mirror):
    for runtime in (311, 312):
        lock = ROOT / f"requirements-runtime-py{runtime}.lock"
        verify_lock_artifacts(mirror, parse_lock(lock))
        print(f"{lock.name} sha256={digest(lock)}")
    print(json.dumps({path.name: digest(path) for path in sorted(mirror.glob("*.whl"))},
                     sort_keys=True))


def check_wheels(evidence):
    wheel_a, = (evidence / "wheel-a").glob("axiom0-*.whl")
    wheel_b, = (evidence / "wheel-b").glob("axiom0-*.whl")
    if digest(wheel_a) != digest(wheel_b):
        raise ValueError("candidate wheels differ")
    from zipfile import ZipFile
    required = {f"axiomc/data/{path.name}" for path in (ROOT / "axiomc/data").glob("fubu44-*")}
    with ZipFile(wheel_a) as archive:
        if not required or not required.issubset(set(archive.namelist())):
            raise ValueError("missing bundled F44 resources")
        for item in sorted(required):
            if archive.read(item) != (ROOT / item).read_bytes():
                raise ValueError(f"bundled source divergence: {item}")
    shutil.copyfile(wheel_a, evidence / wheel_a.name)
    print(f"{wheel_a.name} sha256={digest(wheel_a)} resources={len(required)}")


def check_cold(evidence):
    left = json.loads((evidence / "cold-311/result.json").read_text(encoding="utf-8"))
    right = json.loads((evidence / "cold-312/result.json").read_text(encoding="utf-8"))
    for key in ("proxy_snapshot", "batch_snapshot", "report_sha256"):
        if left[key] != right[key]:
            raise ValueError(f"cold identity differs for {key}")
    print(json.dumps({key: left[key] for key in ("proxy_snapshot", "batch_snapshot", "report_sha256")},
                     sort_keys=True))


def check_replay(path):
    if digest(path) != REPLAY_SHA:
        raise ValueError("F39 replay differs from the pinned phase baseline")
    print(f"F39 replay sha256={REPLAY_SHA}")


def compare_sites(evidence):
    results = []
    for side in ("a", "b"):
        directory = evidence / f"site-{side}"
        subprocess.run([sys.executable, ROOT / "scripts/build_documentacao.py",
                        "--output", directory], check=True, cwd=ROOT)
        inventory = {str(item.relative_to(directory)): digest(item)
                     for item in sorted(directory.rglob("*")) if item.is_file()}
        target = evidence / f"site-{side}.sha256"
        target.write_text("".join(f"{sha}  {name}\n" for name, sha in inventory.items()),
                          encoding="utf-8")
        if (directory / "search/search_index.json").stat().st_size > 2_800_000:
            raise ValueError("search index exceeds the historical limit")
        results.append(inventory)
    if results[0] != results[1]:
        raise ValueError("strict site builds differ")
    print(f"{len(results[0])} files; manifest sha256={digest(evidence / 'site-a.sha256')}")


def install_and_run(evidence, mirror, minor):
    python_suffix = str(minor)
    python_version = "3." + python_suffix[-2:]
    env = dict(os.environ, PIP_NO_INDEX="1", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    venv = evidence / f"venv-{minor}"
    work = evidence / f"cold-{minor}"
    work.mkdir()
    subprocess.run(["uv", "venv", "--offline", "--seed", "--python", python_version, venv],
                   env=env, check=True)
    python = venv / "bin/python"
    version = subprocess.check_output([python, "-c", "import sys; print(sys.version[:4])"], text=True).strip()
    if version != python_version:
        raise ValueError(f"expected Python {python_version}, observed {version}")
    lock = ROOT / f"requirements-runtime-py{minor}.lock"
    wheel, = evidence.glob("axiom0-*.whl")
    pip = [python, "-m", "pip", "install", "--no-index", "--find-links", mirror]
    subprocess.run([*pip, "--require-hashes", "-r", lock], env=env, check=True)
    subprocess.run([*pip, "--no-deps", wheel], env=env, check=True)
    subprocess.run([python, "-m", "pip", "check"], env=env, check=True)
    for name in ("f44_cold_install.py", "prepare_phase44.py"):
        shutil.copyfile(ROOT / "scripts" / name, work / name)
    for sample in ("l1", "l2", "over-domain"):
        shutil.copyfile(ROOT / f"examples/fubu_phase44/batch/inputs/{sample}.ndjson",
                        work / f"{sample}.ndjson")
    with (work / "result.json").open("wb") as output:
        subprocess.run([python, work / "f44_cold_install.py", "--source-root", ROOT,
                        "--input", work / "l1.ndjson"], cwd=work, env=env, stdout=output,
                       check=True, timeout=150)
    print((work / "result.json").read_text(encoding="utf-8").strip())


def run_gate(options):
    evidence, mirror = options.evidence.resolve(), options.wheelhouse.resolve()
    if evidence == ROOT or ROOT in evidence.parents:
        raise ValueError("F44 evidence path must be outside the checkout")
    evidence.mkdir(parents=True, exist_ok=False)
    log_dir = evidence / "logs"
    log_dir.mkdir()
    head, tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TZ="UTC", LC_ALL="C.UTF-8",
               PYTHONHASHSEED="0", SOURCE_DATE_EPOCH=git("show", "-s", "--format=%ct", head))
    env.pop("AXIOM_F44_INNER_GATE", None)
    env.pop("AXIOM_F43_INNER_GATE", None)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    py = sys.executable
    runner = ROOT / "scripts/f44_gate.py"
    data = {"schema": SCHEMA, "head": head, "tree": tree,
            "scope": "core" if options.core else "local", "result": "FAIL", "steps": [],
            "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "environment": {"python": platform.python_version(), "platform": platform.platform()}}

    def step(name, command, run_env=None):
        item = record(log_dir, name, command, run_env or env)
        data["steps"].append(item)
        return item["observed_rc"] == 0

    def execute():
        if not step("clean-tree", [py, runner, "clean"]):
            return False
        if not step("mirror", [py, runner, "mirror", mirror]):
            return False
        for side in ("a", "b"):
            if not step(f"wheel-{side}", [py, runner, "wheel", evidence, side], dict(env, PIP_NO_INDEX="1")):
                return False
        if not step("wheel-identity", [py, runner, "wheel-identity", evidence]):
            return False
        for minor in (311, 312):
            if not step(f"cold-install-{minor}", [py, runner, "install", evidence, mirror, str(minor)]):
                return False
        if not step("cross-runtime", [py, runner, "cross-runtime", evidence]):
            return False
        for minor in (311, 312):
            p = evidence / f"venv-{minor}/bin/python"
            if not step(f"suite-{minor}", [p, "-B", "-m", "unittest",
                                          "tests.adversarial.test_phase44_dogfood_suite", "-v"]):
                return False
        if options.core:
            return True
        path = os.pathsep.join((str(Path(py).parent), env.get("PATH", "")))
        patched_env = dict(env, PATH=path, PYTHON=py, F42_WHEELHOUSE=str(mirror))
        history = [
            ("f38-smoke", ["bash", "scripts/check_phase38.sh", "smoke"]),
            ("f39-replay", [py, runner, "replay", evidence / "f39-replay.json"]),
            ("f40", ["bash", "scripts/check_phase40.sh"]),
            ("f41", ["bash", "scripts/check_phase41.sh"]),
            ("f42", ["bash", "scripts/check_phase42.sh"]),
            ("f43", ["bash", "scripts/check_phase43.sh"]),
            ("historical", [py, "-B", "-m", "unittest", "-v",
                            "tests.adversarial.test_phase26_tier_fidelity_suite",
                            "tests.adversarial.test_phase31_edit_algebra_suite",
                            "tests.adversarial.test_phase36_site_truth_suite",
                            "tests.adversarial.test_phase37_agent_mode_suite",
                            "tests.adversarial.test_phase39_local_oracle_suite",
                            "tests.test_phase8_ffi_wasm_suite",
                            "tests.test_phase10_async_streams_persist_suite",
                            "tests.test_phase11_registry_net_replay_suite",
                            "tests.test_phase15_graph_gbnf_prune_suite"]),
            ("make-test", ["make", "test", f"PYTHON={py}"]),
            ("site-byte-identity", [py, runner, "site", evidence]),
            ("final-clean-tree", [py, runner, "clean"]),
        ]
        for name, cmd in history:
            run_env = dict(patched_env, F42_EVIDENCE=str(evidence / "f42"),
                           F43_EVIDENCE=str(evidence / "f43"))
            if not step(name, cmd, run_env):
                return False
        return True

    ok = execute()
    data["result"] = "PASS" if ok else "FAIL"
    receipt = evidence / "status.json"
    provisional = receipt.with_suffix(".tmp")
    provisional.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    provisional.replace(receipt)
    assert verify_receipt(receipt, head, tree) == data
    print(f"F44 {data['scope']} gate {data['result']} receipt={receipt} sha256={digest(receipt)}")
    return 0 if ok else 1


def main():
    operation = sys.argv[1:2]
    args = sys.argv[2:]
    if operation == ["clean"]:
        if git("status", "--porcelain"):
            raise ValueError("checkout has local changes")
        print("checkout clean")
    elif operation == ["mirror"]:
        check_mirror(Path(args[0]))
    elif operation == ["wheel"]:
        evidence, side = Path(args[0]), args[1]
        target = evidence / f"wheel-{side}"
        with tempfile.TemporaryDirectory(prefix="source-", dir=evidence) as tmp:
            with subprocess.Popen(["git", "archive", "HEAD"], cwd=ROOT, stdout=subprocess.PIPE) as archive:
                subprocess.run(["tar", "-x", "-C", tmp], stdin=archive.stdout, check=True)
                if archive.wait() != 0:
                    raise ValueError("cannot archive candidate")
            subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-build-isolation",
                            "--no-deps", "-w", target, "."], cwd=tmp, check=True)
    elif operation == ["wheel-identity"]:
        check_wheels(Path(args[0]))
    elif operation == ["install"]:
        install_and_run(Path(args[0]), Path(args[1]), int(args[2]))
    elif operation == ["cross-runtime"]:
        check_cold(Path(args[0]))
    elif operation == ["replay"]:
        output = Path(args[0])
        with output.open("wb") as handle:
            subprocess.run([sys.executable, ROOT / "scripts/f39_replay.py", "--corpus",
                            "tests/fixtures/f38_f39/f39", "--json"],
                           cwd=ROOT, stdout=handle, check=True)
        check_replay(output)
    elif operation == ["site"]:
        compare_sites(Path(args[0]))
    elif operation == ["verify"]:
        print(json.dumps(verify_receipt(Path(args[0]), args[1], args[2]), sort_keys=True))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--evidence", type=Path, required=True)
        parser.add_argument("--wheelhouse", type=Path, required=True)
        parser.add_argument("--core", action="store_true")
        return run_gate(parser.parse_args())
    return 0


if __name__ == "__main__":
    sys.exit(main())
