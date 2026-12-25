#!/usr/bin/env python3
"""Prepare the blind cold-session folder for G40-CONTEXTO-LIVE.

Builds the 100-capsule workspace (healthy snapshot applied) in a fresh
output directory and copies in only: the workspace root, the public
manual (docs/workspace.md), the versioned defect capsule with its
initial diagnostic, and a generic task text. Evaluator material (suite,
reports, expected sets, this script) never enters the folder; the
script self-checks the tree and refuses non-empty outputs.
"""
import argparse
import hashlib
import json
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


def prepare(output: Path) -> dict:
    from axiomc import workspace as ws
    output = Path(output).resolve()
    if output.exists() and any(output.iterdir()):
        raise SystemExit(f"refusing non-empty output directory: {output}")
    output.mkdir(parents=True, exist_ok=True)
    fixture = ROOT / "examples" / "fubu_phase40" / "context100"
    fman = json.loads((fixture / "manifest.json").read_text())
    wsroot = output / "workspace"
    (wsroot).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="axiom_f40_cold_") as td:
        td = Path(td)
        policy = td / "policy.json"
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
                    shutil.copy(fixture / en["path"], pdir / fname)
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
    manual_dir = output / "manual"
    manual_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "docs" / "workspace.md", manual_dir / "workspace.md")
    # Initial diagnostic through a normal command on the versioned defect.
    diag_dir = output / "diagnostic"
    diag_dir.mkdir(parents=True, exist_ok=True)
    defect_src = fixture / "defect_inc5.ax"
    shutil.copy(defect_src, diag_dir / "defect_inc5.ax")
    out = subprocess.run([sys.executable, "-m", "axiomc.cli", "oracle", "check",
                          str(defect_src), "--json"],
                         cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    (diag_dir / "diagnostic.json").write_text(out.stdout, encoding="utf-8")
    (output / "tarefa.md").write_text(
        "# Tarefa (sessão fria)\n\n"
        "Workspace: `workspace/` (raiz do projeto; estado sob `workspace/.axiom/workspace/`).\n"
        "Manual: `manual/workspace.md`. Diagnóstico inicial: `diagnostic/`.\n\n"
        "Snapshot ativo: `" + snapshot + "` (token `" + token + "`).\n\n"
        "Use `axiom pkg workspace --root workspace context --snapshot " + snapshot
        + " --target core@1.0.0:inc5 --budget-tokens <N> --json` para obter "
        "definição, cone de chamadores e um exemplo utilizável. Diagnostique o "
        "defeito a partir do diagnóstico inicial e proponha o reparo pelo fluxo "
        "normal (`preview` → `apply`) com casos de referência e regressão para os "
        "consumidores afetados. Registre cada consulta executada e os tokens "
        "efetivamente lidos (fonte da contagem); métrica indisponível é "
        "`unavailable` com causa, nunca zero.\n", encoding="utf-8")
    files = sorted(str(p.relative_to(output)) for p in output.rglob("*") if p.is_file())
    for rel in files:
        low = rel.lower()
        assert not any(f in low for f in FORBIDDEN), f"forbidden evaluator material in cold folder: {rel}"
    return {"output": str(output), "snapshot_sha256": snapshot, "token": token, "files": files}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    info = prepare(Path(args.output))
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
