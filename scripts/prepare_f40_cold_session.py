#!/usr/bin/env python3
"""Prepare the blind cold-session folder for G40-CONTEXTO-LIVE.

The session receives ONLY the prepared folder: ``workspace/`` (including
the delivered ``policy.json`` with the exact bytes bound to the lock and
snapshot), ``manual/workspace.md``, ``diagnostic/`` (versioned defect
source plus its initial ``REFUTED`` diagnostic), and ``tarefa.md``.
Evaluator material (suite, reports, expected sets, this script, the
authorization for the concrete repair) never enters the folder.

The package is built and verified inside an exclusive staging directory
created by this invocation inside the destination's parent. Readback
runs on a copy renamed within that staging (preparation origin already
gone). The final destination is published by rename only after the
package passes verification; a non-empty or concurrently occupied
destination is refused explicitly. On any failure only this invocation's
staging is removed — pre-existing siblings are never touched.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

IMPORTS_BY_PACKAGE = {
    "quotea": {"inc5": {"package": "core", "version": "1.0.0", "export": "inc5"}},
    "quoteb": {"inc5": {"package": "core", "version": "1.0.0", "export": "inc5"}},
    "checkouta": {"quote_a": {"package": "quotea", "version": "1.0.0", "export": "quote_a"}},
    "checkoutb": {"quote_b": {"package": "quoteb", "version": "1.0.0", "export": "quote_b"}},
    "rowpkg": {"quote_b": {"package": "quoteb", "version": "1.0.0", "export": "quote_b"}},
}
FORBIDDEN = ("test_", "RELATORIO", "suite", "check_phase40", "auditoria", "matcher", "expected")
EXPECTED_CALLERS = {
    "quotea@1.0.0:quote_a", "quoteb@1.0.0:quote_b",
    "checkouta@1.0.0:checkout_a", "checkoutb@1.0.0:checkout_b",
    "rowpkg@1.0.0:row",
}
TOP_LEVEL = {"workspace", "manual", "diagnostic", "tarefa.md"}


def _inventory(pkg: Path) -> list:
    files = sorted(str(p.relative_to(pkg)) for p in pkg.rglob("*") if p.is_file())
    for rel in files:
        low = rel.lower()
        assert not any(f in low for f in FORBIDDEN), f"forbidden evaluator material in cold folder: {rel}"
        allowed = (
            rel.startswith("workspace/")
            or rel == "manual/workspace.md"
            or rel == "diagnostic/defect_inc5.ax"
            or rel == "diagnostic/diagnostic.json"
            or rel == "tarefa.md"
        )
        assert allowed, f"unexpected file in cold package inventory: {rel}"
    return files


def _verify_package(ws, pkg: Path, snapshot: str, policy_sha: str) -> dict:
    """Readback of the delivered package standing alone (origin gone)."""
    top = {p.name for p in pkg.iterdir()}
    if top != TOP_LEVEL:
        raise SystemExit(f"cold readback: unexpected top-level inventory {sorted(top)}")
    wsroot = pkg / "workspace"
    cur = ws._Root(str(wsroot)).read_current()
    if cur is None or cur["snapshot_sha256"] != snapshot:
        raise SystemExit("cold readback: active pointer mismatch")
    snap = ws._load_snapshot(ws._Root(str(wsroot)), snapshot)
    delivered_policy_sha = hashlib.sha256((wsroot / "policy.json").read_bytes()).hexdigest()
    if delivered_policy_sha != policy_sha or snap["policy_sha256"] != policy_sha:
        raise SystemExit("cold readback: delivered policy bytes diverge from lock/snapshot policy")
    ctx_result, ctx_rc = ws.op_context(str(wsroot), snapshot, "core@1.0.0:inc5", 30000)
    if ctx_rc != 0 or ctx_result["status"] != "CONTEXT_READY":
        raise SystemExit(f"cold readback context failed: {ctx_result}")
    result = ctx_result["result"]
    if result["total_capsules"] != 100:
        raise SystemExit(f"cold readback: expected 100 capsules, got {result['total_capsules']}")
    if set(result["cone"]["all"]) != EXPECTED_CALLERS:
        raise SystemExit(f"cold readback: unexpected caller cone {result['cone']['all']}")
    if "%t = ADD [x, 2]" not in result["definition"]["source"]:
        raise SystemExit("cold readback: active definition is not the versioned healthy source")
    diag = json.loads((pkg / "diagnostic" / "diagnostic.json").read_text(encoding="utf-8"))
    defect_sha = hashlib.sha256((pkg / "diagnostic" / "defect_inc5.ax").read_bytes()).hexdigest()
    bound = {
        diag.get("subject_sha256"),
        (diag.get("diagnostic") or {}).get("source_sha256"),
        (diag.get("receipt") or {}).get("source_sha256"),
    }
    if diag.get("status") != "REFUTED" or bound != {defect_sha}:
        raise SystemExit("cold readback: diagnostic does not bind REFUTED to the delivered defect source")
    return {"policy_sha256": delivered_policy_sha, "diagnostic_source_sha256": defect_sha}


def prepare(output: Path) -> dict:
    from axiomc import workspace as ws
    output = Path(output).resolve()
    parent = output.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SystemExit(f"cannot create destination parent {parent}: {exc}")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise SystemExit(f"refusing non-empty or occupied output destination: {output}")
    fixture = ROOT / "examples" / "fubu_phase40" / "context100"
    fman = json.loads((fixture / "manifest.json").read_text())
    # Exclusive staging owned by this invocation, in the destination's
    # parent (same filesystem): nothing outside it is ever removed.
    staging_root = Path(tempfile.mkdtemp(prefix=".f40-cold-staging-", dir=str(parent)))
    try:
        pkg = staging_root / "origin"
        pkg.mkdir()
        wsroot = pkg / "workspace"
        wsroot.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="axiom_f40_cold_") as td:
            td = Path(td)
            policy = wsroot / "policy.json"
            policy.write_text(json.dumps(
                {"version": 1, "caps": {},
                 "gate": {"min_confidence_bps": 9500, "required_bounds": []}}, indent=2) + "\n")
            policy_sha = hashlib.sha256(policy.read_bytes()).hexdigest()
            registry = str(td / "reg")
            by_package = {}
            for e in fman["capsules"]:
                by_package.setdefault(e["package"], []).append(e)
            # Manifest order is dependency-first by construction of the fixture.
            for e in fman["capsules"]:
                if e["package"] in by_package:
                    pkg_name = e["package"]
                    entries = by_package.pop(pkg_name)
                    pdir = td / "pkgs" / pkg_name
                    pdir.mkdir(parents=True, exist_ok=True)
                    sources, exports = [], {}
                    for en in entries:
                        fname = Path(en["path"]).name
                        _src = (fixture / "inc5_active.ax") if pkg_name == "core" else (fixture / en["path"])
                        shutil.copy(_src, pdir / fname)
                        sources.append(fname)
                        exports[en["node"].lstrip("#")] = en["node"]
                    (pdir / "package.json").write_text(json.dumps(
                        {"schema": ws.SCHEMA_PACKAGE, "name": pkg_name, "version": "1.0.0",
                         "sources": sources, "exports": exports,
                         "imports": IMPORTS_BY_PACKAGE.get(pkg_name, {})}, indent=2) + "\n")
                    result, rc = ws.op_publish(str(wsroot), str(pdir / "package.json"),
                                               registry, str(policy))
                    if rc != 0:
                        raise SystemExit(f"publish failed for {pkg_name}: {result}")
            manifest = {"schema": ws.SCHEMA_WORKSPACE,
                        "roots": [{"name": p, "version": "1.0.0"} for p in sorted({e["package"] for e in fman["capsules"]})],
                        "policy_sha256": policy_sha}
            mpath = td / "manifest.json"
            mpath.write_text(json.dumps(manifest, indent=2) + "\n")
            lock_path = td / "workspace.lock.json"
            result, rc = ws.op_lock(str(wsroot), str(mpath), registry, str(policy), str(lock_path))
            if rc != 0:
                raise SystemExit(f"lock failed: {result}")
            lock = json.loads(lock_path.read_text())
            result, rc = ws.op_build(str(wsroot), str(lock_path), True, str(policy))
            if rc != 0:
                raise SystemExit(f"build failed: {result}")
            snapshot = result["result"]["snapshot_sha256"]
            prop = {"schema": ws.SCHEMA_PROPOSAL, "expected_current": "none",
                    "scope": "implementation_only", "operation": "bootstrap", "target": None,
                    "candidate_lock_sha256": ws.obj_sha256(lock), "affected_callers": [],
                    "cases": [{"target": "checkouta@1.0.0:checkout_a", "input": [0], "expected": 8, "kind": "reference"},
                              {"target": "checkouta@1.0.0:checkout_a", "input": [7], "expected": 15, "kind": "regression"}],
                    "change": {"snapshot_sha256": snapshot}}
            ppath = td / "bootstrap.json"
            ppath.write_text(json.dumps(prop, indent=2) + "\n")
            auth = {"schema": ws.SCHEMA_AUTHORIZATION, "expected_current": "none",
                    "proposal_sha256": ws.obj_sha256(prop), "allowed_scope": "implementation_only",
                    "policy_sha256": policy_sha}
            apath = td / "bootstrap-auth.json"
            apath.write_text(json.dumps(auth, indent=2) + "\n")
            plan = td / "bootstrap-plan.json"
            result, rc = ws.op_preview(str(wsroot), str(ppath), str(apath), str(policy), str(plan))
            if rc != 0:
                raise SystemExit(f"bootstrap preview failed: {result}")
            result, rc = ws.op_apply(str(wsroot), str(plan), str(apath), str(policy), "none")
            if rc != 0:
                raise SystemExit(f"bootstrap apply failed: {result}")
            token = result["result"]["token"]
        # Manual (public) only.
        manual_dir = pkg / "manual"
        manual_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "docs" / "workspace.md", manual_dir / "workspace.md")
        # Initial diagnostic through a normal command on the versioned defect.
        diag_dir = pkg / "diagnostic"
        diag_dir.mkdir(parents=True, exist_ok=True)
        defect_src = fixture / "defect_inc5.ax"
        shutil.copy(defect_src, diag_dir / "defect_inc5.ax")
        out = subprocess.run([sys.executable, "-m", "axiomc.cli", "oracle", "check",
                              str(defect_src), "--json"],
                             cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        _diag = json.loads(out.stdout)
        if out.returncode != 1 or _diag.get("status") != "REFUTED":
            raise SystemExit(f"diagnostic check failed rc={out.returncode}: {_diag.get('status')}")
        (diag_dir / "diagnostic.json").write_text(out.stdout, encoding="utf-8")
        (pkg / "tarefa.md").write_text(
            "# Tarefa (sessão fria)\n\n"
            "Workspace: `workspace/` (raiz do projeto; estado sob `workspace/.axiom/workspace/`).\n"
            "Manual: `manual/workspace.md`. Diagnóstico inicial: `diagnostic/`.\n"
            "Política: `workspace/policy.json` (os mesmos bytes vinculados ao lock e ao snapshot).\n"
            "A autorização para a proposta concreta será entregue pelo avaliador fora desta pasta, "
            "já vinculada à proposta, à política e ao token observado.\n\n"
            "Snapshot ativo: `" + snapshot + "` (token `" + token + "`).\n\n"
            "Use `axiom pkg workspace --root workspace context --snapshot " + snapshot
            + " --target core@1.0.0:inc5 --budget-tokens <N> --json` para obter "
            "definição, cone de chamadores e um exemplo utilizável. Diagnostique o "
            "defeito a partir do diagnóstico inicial e proponha o reparo pelo fluxo "
            "normal (`preview` → `apply`) com casos de referência e regressão para os "
            "consumidores afetados. Registre cada consulta executada e os tokens "
            "efetivamente lidos (fonte da contagem); métrica indisponível é "
            "`unavailable` com causa, nunca zero.\n", encoding="utf-8")
        _inventory(pkg)
        # Readback from a moved copy inside this invocation's staging: the
        # preparation origin is already gone when the package is verified.
        moved = staging_root / "readback"
        os.rename(pkg, moved)
        if pkg.exists():
            raise SystemExit("cold readback: preparation origin still present after move")
        provenance = _verify_package(ws, moved, snapshot, policy_sha)
        # Publish by rename only now that the package is verified. A
        # destination occupied during preparation refuses explicitly and
        # its contents are preserved.
        if output.exists():
            if not output.is_dir() or any(output.iterdir()):
                raise SystemExit(f"output destination became occupied during preparation: {output}")
            output.rmdir()
        os.rename(moved, output)
        try:
            _fd = os.open(str(parent), os.O_RDONLY)
            try:
                os.fsync(_fd)
            finally:
                os.close(_fd)
        except OSError:
            pass
        files = _inventory(output)
        return {"output": str(output), "snapshot_sha256": snapshot, "token": token,
                "policy_sha256": provenance["policy_sha256"],
                "diagnostic_source_sha256": provenance["diagnostic_source_sha256"],
                "files": files}
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    info = prepare(Path(args.output))
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
