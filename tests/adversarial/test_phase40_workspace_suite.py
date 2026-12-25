"""Phase 40 (AX-WORKSPACE): multipackage workspace gates.

Covers G40-RESOLVE, G40-COMPOSE, G40-EDIT, G40-UPGRADE and the local
half of G40-CONTEXTO (the live cold-session sample is a separate gate
that stays pending without an authorized real session). Mutation
matrix (§4 of the phase prompt) maps to the negative tests here:
omit transitive closure, ignore identity/policy, ignore CALL PRE,
accept narrowed PRE, accept weakened POST, omit a caller, remove
revision control, publish before proof, treat UNKNOWN as green.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from axiomc import workspace as ws

EXAMPLES = ROOT / "examples" / "fubu_phase40"
DIGEST_POLICY = {"version": 1, "caps": {},
                 "gate": {"min_confidence_bps": 9500, "required_bounds": []}}


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def _policy_file(path):
    _write_json(path, DIGEST_POLICY)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _variant_pkg(src_pkg, dst, version=None, text_transform=None, manifest_transform=None):
    shutil.copytree(EXAMPLES / src_pkg, dst)
    man = json.loads((dst / "package.json").read_text())
    if version:
        man["version"] = version
        for ref in man["imports"].values():
            ref["version"] = version
    if manifest_transform:
        manifest_transform(man)
    _write_json(dst / "package.json", man)
    if text_transform:
        for ax in dst.glob("*.ax"):
            ax.write_text(text_transform(ax.read_text()), encoding="utf-8")
    return dst


def _proposal_auth(root_ws, token, scope, operation, target, cand_lock_sha,
                   affected, cases, change, policy_sha, tag):
    prop = {"schema": ws.SCHEMA_PROPOSAL, "expected_current": token, "scope": scope,
            "operation": operation, "target": target,
            "candidate_lock_sha256": cand_lock_sha, "affected_callers": affected,
            "cases": cases, "change": change}
    auth = {"schema": ws.SCHEMA_AUTHORIZATION, "expected_current": token,
            "proposal_sha256": ws.obj_sha256(prop), "allowed_scope": scope,
            "policy_sha256": policy_sha}
    ppath = Path(root_ws).parent / f"{tag}-prop.json"
    apath = Path(root_ws).parent / f"{tag}-auth.json"
    _write_json(ppath, prop)
    _write_json(apath, auth)
    return ppath, apath, prop


def _evaluator_diagnosis_binding(diag_path, defect_path):
    """Evaluator-side binding: the initial diagnostic must be REFUTED for
    exactly the delivered defect source (subject, diagnostic and receipt
    digests all equal the source bytes). A diagnostic produced from any
    other source refuses here, before any proposal is submitted."""
    diag = json.loads(Path(diag_path).read_text(encoding="utf-8"))
    defect_sha = hashlib.sha256(Path(defect_path).read_bytes()).hexdigest()
    bound = {diag.get("subject_sha256"),
             (diag.get("diagnostic") or {}).get("source_sha256"),
             (diag.get("receipt") or {}).get("source_sha256")}
    if diag.get("status") != "REFUTED" or bound != {defect_sha}:
        raise AssertionError(
            f"diagnostic does not bind REFUTED to the defect source: {bound} != {defect_sha}")
    return defect_sha


def _evaluator_reapply_to_defect(defect_text, body_lines, ret):
    """Evaluator-side replay: apply the proposal BODY/RET to the defective
    source itself and report the AST fields that changed. The boundary
    (header/spec) must be conserved: only target.BODY may change."""
    import copy as _copy
    from axiomc.edit_algebra import _parse_body_lines
    from axiomc.ir import emit_l1
    from axiomc.local_oracle import _changed_fields
    orig = ws._parse(defect_text)
    assert len(orig.nodes) == 1
    cand = _copy.deepcopy(orig)
    cnode = cand.nodes[0]
    new_body, new_ret = _parse_body_lines(cnode, list(body_lines), ret)
    cnode.body, cnode.ret_expr = new_body, new_ret
    changed = _changed_fields(orig, cand, orig.nodes[0].name)
    return emit_l1(cand), changed


class _Project:
    """One temp canonical project: 4 published packages + lock + snapshot."""

    def __init__(self, base):
        self.base = Path(base)
        self.wsroot = str(self.base / "ws")
        self.registry = str(self.base / "reg")
        self.policy = str(self.base / "policy.json")
        self.policy_sha = _policy_file(Path(self.policy))
        (self.base / "ws").mkdir(parents=True, exist_ok=True)
        (self.base / "reg").mkdir(parents=True, exist_ok=True)

    def publish(self, pkg_dir):
        result, rc = ws.op_publish(self.wsroot, str(pkg_dir), self.registry, self.policy)
        return result, rc

    def publish_canonical(self, base_manifest=None):
        self.results = {}
        for name in ("base", "tarifa", "venda", "lote"):
            manifest_path = base_manifest if name == "base" and base_manifest else EXAMPLES / name / "package.json"
            result, rc = self.publish(manifest_path)
            self.results[name] = (result, rc)
            assert rc == 0 and result["status"] == "PUBLISHED", result
        manifest = {"schema": ws.SCHEMA_WORKSPACE,
                    "roots": [{"name": "venda", "version": "1.0.0"},
                              {"name": "lote", "version": "1.0.0"}],
                    "policy_sha256": self.policy_sha}
        self.manifest = self.base / "manifest.json"
        _write_json(self.manifest, manifest)
        self.lock_path = self.base / "workspace.lock.json"
        result, rc = ws.op_lock(self.wsroot, str(self.manifest), self.registry,
                                self.policy, str(self.lock_path))
        assert rc == 0 and result["status"] == "LOCKED", result
        self.lock = json.loads(self.lock_path.read_text())
        self.lock_sha = ws.obj_sha256(self.lock)
        result, rc = ws.op_build(self.wsroot, str(self.lock_path), True, self.policy)
        assert rc == 0 and result["status"] == "BUILT", result
        self.snapshot = result["result"]["snapshot_sha256"]

    def lock_sha_now(self):
        return ws.obj_sha256(json.loads(Path(self.lock_path).read_text()))

    def bootstrap(self, tag="boot", cases=None):
        if cases is None:
            cases = [{"target": "venda@1.0.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
                     {"target": "venda@1.0.0:checkout", "input": [7], "expected": 15, "kind": "regression"}]
        pp, ap, _prop = _proposal_auth(self.wsroot, "none", "implementation_only", "bootstrap",
                                       None, self.lock_sha, [], cases,
                                       {"snapshot_sha256": self.snapshot}, self.policy_sha, tag)
        plan = str(self.base / f"{tag}-plan.json")
        result, rc = ws.op_preview(self.wsroot, str(pp), str(ap), self.policy, plan)
        assert rc == 0 and result["status"] == "PREVIEW_ACCEPTED", result
        result, rc = ws.op_apply(self.wsroot, plan, str(ap), self.policy, "none")
        assert rc == 0 and result["status"] == "APPLIED", result
        self.token = result["result"]["token"]
        return result

    def copied(self, dest):
        dest = Path(dest)
        shutil.copytree(self.base, dest)
        clone = _Project.__new__(_Project)
        clone.base = dest
        clone.wsroot = str(dest / "ws")
        clone.registry = str(dest / "reg")
        clone.policy = str(dest / "policy.json")
        clone.policy_sha = _policy_file(Path(clone.policy)) if False else self.policy_sha
        clone.manifest = dest / "manifest.json"
        clone.lock_path = dest / "workspace.lock.json"
        clone.lock = json.loads(clone.lock_path.read_text())
        clone.lock_sha = ws.obj_sha256(clone.lock)
        clone.snapshot = self.snapshot
        return clone


class TestPhase40Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="axiom_f40_")
        cls.proj = _Project(Path(cls._tmp.name) / "main")
        cls.proj.publish_canonical()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _copy(self):
        td = tempfile.TemporaryDirectory(prefix="axiom_f40_copy_")
        self.addCleanup(td.cleanup)
        return self.proj.copied(Path(td.name) / "clone")

    # ---- manifest strictness (composition of G40-RESOLVE preflight) ----
    def test_manifest_strict_rejections(self):
        base = Path(self._tmp.name) / "manifests"
        src = EXAMPLES / "base"

        counter = [0]

        def expect(mutate, code):
            counter[0] += 1
            dst = base / f"case{counter[0]}-{code}"
            shutil.copytree(src, dst)
            mutate(dst)
            with self.assertRaises(ws.WorkspaceError) as cm:
                ws._load_package_dir(str(dst))
            self.assertEqual(cm.exception.code, code)

        expect(lambda d: _write_json(d / "package.json",
                                     {**json.loads((d / "package.json").read_text()), "extra": 1}),
               "CLOSED_SCHEMA")
        expect(lambda d: (d / "package.json").write_text(
            '{"schema": "axiom.package.v1", "schema": "axiom.package.v1"}'), "DUPLICATE_KEY")
        expect(lambda d: _write_json(d / "package.json",
                                     {**json.loads((d / "package.json").read_text()),
                                      "sources": ["../escape.ax"]}), "SOURCE_PATH_ESCAPE")
        expect(lambda d: _write_json(d / "package.json",
                                     {**json.loads((d / "package.json").read_text()),
                                      "sources": ["/abs/inc5.ax"]}), "SOURCE_PATH_ESCAPE")
        expect(lambda d: _write_json(d / "package.json",
                                     {**json.loads((d / "package.json").read_text()),
                                      "sources": ["missing.ax"]}), "SOURCE_NOT_FOUND")
        expect(lambda d: _write_json(d / "package.json",
                                     {**json.loads((d / "package.json").read_text()),
                                      "version": "1.0"}), "BAD_VERSION")
        expect(lambda d: _write_json(d / "package.json",
                                     {**json.loads((d / "package.json").read_text()),
                                      "exports": {"ghost": "#ghost"}}), "EXPORT_NOT_FOUND")

        # Alias colliding with the local node name.
        dst = base / "alias"
        shutil.copytree(EXAMPLES / "tarifa", dst)
        man = json.loads((dst / "package.json").read_text())
        man["imports"] = {"quote": man["imports"]["inc5"]}
        _write_json(dst / "package.json", man)
        with self.assertRaises(ws.WorkspaceError) as cm:
            ws._load_package_dir(str(dst))
        self.assertEqual(cm.exception.code, "ALIAS_COLLISION")

        # Symlink escaping the package root.
        dst = base / "symlink"
        shutil.copytree(src, dst)
        outside = base / "outside.ax"
        outside.write_text((src / "inc5.ax").read_text(), encoding="utf-8")
        link = dst / "linked.ax"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        man = json.loads((dst / "package.json").read_text())
        man["sources"] = ["linked.ax"]
        _write_json(dst / "package.json", man)
        with self.assertRaises(ws.WorkspaceError) as cm:
            ws._load_package_dir(str(dst))
        self.assertEqual(cm.exception.code, "SOURCE_PATH_ESCAPE")

    def test_publish_idempotent_and_name_version_conflict(self):
        proj = self._copy()
        result, rc = proj.publish(EXAMPLES / "base" / "package.json")
        self.assertEqual(rc, 0)
        self.assertTrue(result["result"]["idempotent"])
        # Different bytes under the same name@version are refused at binding.
        variant = _variant_pkg(
            "base", Path(proj.base) / "base-alt",
            text_transform=lambda s: s.replace(
                "    TEST: [100] => 105",
                "    TEST: [100] => 105" + chr(10) + "    TEST: [1] => 6"))
        result, rc = proj.publish(variant / "package.json")
        # Valid altered bytes (extra TEST, still proves) under the same
        # name@version are refused at the workspace binding layer.
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"))
        binding = ws._find_binding(ws._Root(proj.wsroot), "base", "1.0.0")
        self.assertEqual(binding["artifact_sha256"],
                         self.proj.results["base"][0]["result"]["artifact_sha256"])

    # ---- G40-RESOLVE ----
    def test_lock_build_graph_canonical(self):
        self.assertEqual(len(self.proj.lock["packages"]), 4)
        self.assertEqual(len(self.proj.lock["edges"]), 3)
        result, rc = ws.op_graph(self.proj.wsroot, self.proj.snapshot)
        self.assertEqual(rc, 0)
        self.assertEqual(result["status"], "GRAPH_READY")
        self.assertEqual(result["result"]["callers"]["base@1.0.0:inc5"],
                         ["tarifa@1.0.0:quote"])
        self.assertEqual(result["result"]["callers"]["tarifa@1.0.0:quote"],
                         ["lote@1.0.0:row", "venda@1.0.0:checkout"])
        # Rebuild from the same lock is byte-identical offline.
        result2, rc2 = ws.op_build(self.proj.wsroot, str(self.proj.lock_path), True, self.proj.policy)
        self.assertEqual(rc2, 0)
        self.assertEqual(result2["result"]["snapshot_sha256"], self.proj.snapshot)

    def test_offline_missing_even_with_newer_available(self):
        proj = self._copy()
        newer = _variant_pkg("base", Path(proj.base) / "base110", version="1.1.0",
                             text_transform=lambda s: s.replace("x <= 100", "x <= 110"))
        result, rc = proj.publish(newer / "package.json")
        self.assertEqual(rc, 0)
        entry = next(p for p in proj.lock["packages"] if p["name"] == "base")
        blob = ws._Root(proj.wsroot).artifacts / entry["artifact_sha256"] / "artifact.l0"
        blob.unlink()
        result, rc = ws.op_build(proj.wsroot, str(proj.lock_path), True, proj.policy)
        self.assertEqual(rc, 1)
        self.assertEqual(result["status"], "OFFLINE_MISSING")

    def test_identity_tamper_and_policy_mismatch(self):
        proj = self._copy()
        entry = next(p for p in proj.lock["packages"] if p["name"] == "base")
        blob = ws._Root(proj.wsroot).artifacts / entry["artifact_sha256"] / "artifact.l0"
        data = bytearray(blob.read_bytes())
        data[10] ^= 0xFF
        blob.write_bytes(bytes(data))
        result, rc = ws.op_build(proj.wsroot, str(proj.lock_path), True, proj.policy)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"))

        proj2 = self._copy()
        other_policy = Path(proj2.base) / "other-policy.json"
        other_policy.write_text(json.dumps({**DIGEST_POLICY, "architect_did": "did:key:other"}) + "\n",
                                encoding="utf-8")
        result, rc = ws.op_build(proj2.wsroot, str(proj2.lock_path), True, str(other_policy))
        self.assertEqual((rc, result["status"]), (3, "POLICY_MISMATCH"))

    def test_version_conflict_unresolved_and_private(self):
        proj = self._copy()
        manifest = {"schema": ws.SCHEMA_WORKSPACE,
                    "roots": [{"name": "base", "version": "1.0.0"},
                              {"name": "base", "version": "1.1.0"}],
                    "policy_sha256": proj.policy_sha}
        mpath = Path(proj.base) / "conflict.json"
        _write_json(mpath, manifest)
        result, rc = ws.op_lock(proj.wsroot, str(mpath), proj.registry, proj.policy,
                                str(Path(proj.base) / "conflict.lock.json"))
        self.assertEqual((rc, result["status"]), (1, "VERSION_CONFLICT"))

        # Unknown import package: publish refuses before any proof.
        ghost = _variant_pkg(
            "tarifa", Path(proj.base) / "ghost",
            manifest_transform=lambda m: m["imports"].__setitem__(
                "inc5", {"package": "ghost", "version": "1.0.0", "export": "inc5"}))
        ghost_pkg = _Project.__new__(_Project)
        result, rc = ws.op_publish(proj.wsroot, str(ghost / "package.json"), proj.registry, proj.policy)
        self.assertEqual((rc, result["status"]), (1, "UNRESOLVED_IMPORT"))

        # Private (non-exported) symbol of a published package.
        priv = _variant_pkg(
            "tarifa", Path(proj.base) / "priv",
            manifest_transform=lambda m: m["imports"].__setitem__(
                "inc5", {"package": "base", "version": "1.0.0", "export": "nope"}))
        result, rc = ws.op_publish(proj.wsroot, str(priv / "package.json"), proj.registry, proj.policy)
        self.assertEqual((rc, result["status"]), (1, "UNRESOLVED_IMPORT"))

    def test_cycle_preflight_shared_domain(self):
        tmp = Path(self._tmp.name) / "cycle"
        tmp.mkdir(exist_ok=True)
        a = _variant_pkg("tarifa", tmp / "aa", manifest_transform=lambda m: (
            m.__setitem__("name", "aa"),
            m.__setitem__("imports", {"inc5": {"package": "bb", "version": "1.0.0", "export": "inc5"}})))
        b = _variant_pkg("tarifa", tmp / "bb", manifest_transform=lambda m: (
            m.__setitem__("name", "bb"),
            m.__setitem__("imports", {"inc5": {"package": "aa", "version": "1.0.0", "export": "inc5"}})))
        pa = ws._load_package_dir(str(a))
        pb = ws._load_package_dir(str(b))
        with self.assertRaises(ws.WorkspaceError) as cm:
            ws._topo_packages({("aa", "1.0.0"): pa, ("bb", "1.0.0"): pb})
        self.assertEqual(cm.exception.status, "DEPENDENCY_CYCLE")
        self.assertIn("aa@1.0.0", cm.exception.cause)
        self.assertIn("bb@1.0.0", cm.exception.cause)

    # ---- G40-COMPOSE ----
    def test_compose_receipts_and_call_pre_gate(self):
        snap = json.loads((ws._Root(self.proj.wsroot).snapshots / self.proj.snapshot
                           / "snapshot.json").read_text())
        self.assertEqual(len(snap["edge_receipts"]), 3)
        for r in snap["edge_receipts"]:
            self.assertEqual(r["status"], "PROVED")
            self.assertEqual(r["assurance"], "formal")
            self.assertTrue(r["callee_boundary_sha256"])
            self.assertEqual(r["lock_sha256"], self.proj.lock_sha)
        # Caller whose domain (<=101) exceeds the callee PRE (<=100).
        proj = self._copy()
        bad = _variant_pkg(
            "tarifa", Path(proj.base) / "badcaller",
            manifest_transform=lambda m: (m.__setitem__("name", "badcaller"),
                                          m.__setitem__("version", "1.0.0"),
                                          m.__setitem__("exports", {"badcaller": "#badcaller"})),
            text_transform=lambda s: (s.replace("#quote", "#badcaller")
                                      .replace("x <= 100", "x <= 101")
                                      .replace("%a = CALL #inc5 [x]", "%a = CALL #inc5 [x]")))
        result, rc = proj.publish(bad / "package.json")
        self.assertEqual((rc, result["status"]), (1, "CALL_PRE_UNPROVED"))
        witness = result["diagnostic"]["witness"]
        self.assertEqual(witness.get("x"), 101)
        self.assertIsNone(ws._find_binding(ws._Root(proj.wsroot), "badcaller", "1.0.0"))


    # ---- G40-EDIT ----
    def _edit_proposal(self, proj, token, affected, tag="edit", body_lines=None, ret="%r",
                       scope="implementation_only"):
        if body_lines is None:
            body_lines = ["%t = ADD [x, 2]", "%r = ADD [%t, 3]"]
        cand_text = (EXAMPLES / "base" / "inc5.ax").read_text()
        # Build candidate source the same way the domain derives it.
        import copy as _copy
        from axiomc.edit_algebra import _parse_body_lines
        from axiomc.ir import emit_l1
        prog = ws._parse(cand_text)
        node = _copy.deepcopy(prog.nodes[0])
        new_body, new_ret = _parse_body_lines(node, body_lines, ret)
        node.body, node.ret_expr = new_body, new_ret
        cand_prog = _copy.deepcopy(prog)
        cand_prog.nodes = [node]
        cand_text = emit_l1(cand_prog)
        _lock, cand_lock_sha, _sha = ws.derive_replace_body_candidate_lock(
            proj.lock, "base", "1.0.0", cand_text)
        cases = [{"target": "venda@1.0.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
                 {"target": "venda@1.0.0:checkout", "input": [100], "expected": 108, "kind": "reference"},
                 {"target": "venda@1.0.0:checkout", "input": [7], "expected": 15, "kind": "regression"},
                 {"target": "lote@1.0.0:row", "input": [0], "expected": 6, "kind": "reference"},
                 {"target": "lote@1.0.0:row", "input": [100], "expected": 106, "kind": "reference"},
                 {"target": "lote@1.0.0:row", "input": [7], "expected": 13, "kind": "regression"}]
        pp, ap, _prop = _proposal_auth(proj.wsroot, token, scope, "replace_body",
                                       "base@1.0.0:inc5", cand_lock_sha, affected, cases,
                                       {"body_lines": body_lines, "ret": ret}, proj.policy_sha, tag)
        return pp, ap, cand_text

    def test_edit_flow_cone_apply_rollback(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _cand = self._edit_proposal(proj, proj.token, affected)
        plan = str(Path(proj.base) / "edit-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        self.assertEqual(result["status"], "PREVIEW_ACCEPTED")
        self.assertEqual(sorted(result["result"]["reproved"]),
                         ["base@1.0.0:inc5", "lote@1.0.0:row",
                          "tarifa@1.0.0:quote", "venda@1.0.0:checkout"])
        self.assertEqual(result["result"]["reused"], [])
        self.assertTrue(all(c["ok"] for c in result["result"]["executed_cases"]))
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"))
        snap2 = result["result"]["snapshot_sha256"]
        token2 = result["result"]["token"]
        # The generation record was prepared and synced before the rename.
        self.assertTrue((ws._Root(proj.wsroot).history / f"2-{snap2}.json").is_file())
        self.assertTrue((ws._Root(proj.wsroot).history / f"1-{proj.snapshot}.json").is_file())
        # Context on the edited snapshot sees the new body.
        ctx, rc = ws.op_context(proj.wsroot, snap2, "base@1.0.0:inc5", 12000)
        self.assertEqual(rc, 0)
        self.assertIn("%t = ADD [x, 2]", ctx["result"]["definition"]["source"])
        # Reused plan is consumed: same token is now stale.
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (3, "REVISION_MISMATCH"))
        # Rollback to the first snapshot with a fresh generation.
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, token2)
        self.assertEqual((rc, result["status"]), (0, "ROLLED_BACK"))
        self.assertEqual(result["result"]["snapshot_sha256"], proj.snapshot)
        self.assertEqual(result["result"]["generation"], 3)

    def test_edit_negatives_cone_auth_persistence_writers(self):
        proj = self._copy()
        proj.bootstrap()
        # Cone mismatch: omitting row refuses even before proof.
        pp, ap, _c = self._edit_proposal(
            proj, proj.token, ["tarifa@1.0.0:quote", "venda@1.0.0:checkout"], tag="cone")
        plan = Path(proj.base) / "cone-plan.json"
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, str(plan))
        self.assertEqual((rc, result["status"]), (1, "CONE_MISMATCH"))
        self.assertFalse(plan.exists())
        # Missing authorization file.
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(Path(proj.base) / "nope.json"),
                                   proj.policy, str(Path(proj.base) / "x-plan.json"))
        self.assertEqual((rc, result["status"]), (2, "INVALID_REQUEST"))
        # Authorization bound to a different proposal digest.
        pp2, ap2, _c2 = self._edit_proposal(
            proj, proj.token,
            ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"], tag="authbad")
        auth = json.loads(Path(ap2).read_text())
        auth["proposal_sha256"] = "0" * 64
        _write_json(Path(ap2), auth)
        result, rc = ws.op_preview(proj.wsroot, str(pp2), str(ap2), proj.policy,
                                   str(Path(proj.base) / "auth-plan.json"))
        self.assertEqual((rc, result["status"]), (3, "POLICY_MISMATCH"))
        # Persistence failure injected before the pointer rename.
        pp3, ap3, _c3 = self._edit_proposal(
            proj, proj.token,
            ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"], tag="fault")
        plan3 = str(Path(proj.base) / "fault-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp3), str(ap3), proj.policy, plan3)
        self.assertEqual(rc, 0, result)
        current_before = (ws._Root(proj.wsroot).current_path).read_bytes()
        old_hook = ws._before_pointer_hook
        ws._before_pointer_hook = lambda: (_ for _ in ()).throw(OSError("injected fault"))
        try:
            result, rc = ws.op_apply(proj.wsroot, plan3, str(ap3), proj.policy, proj.token)
        finally:
            ws._before_pointer_hook = old_hook
        self.assertEqual((rc, result["status"]), (4, "INFRA_ERROR"))
        self.assertEqual((ws._Root(proj.wsroot).current_path).read_bytes(), current_before)
        # Failure after rename: pointer moved, durability uncertain (never green).
        pp4, ap4, _c4 = self._edit_proposal(
            proj, proj.token,
            ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"], tag="fault2")
        plan4 = str(Path(proj.base) / "fault2-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp4), str(ap4), proj.policy, plan4)
        self.assertEqual(rc, 0, result)
        _orig_fsync = ws._fsync_dir
        _root_state = ws._Root(proj.wsroot).root

        def _flaky(path):
            if str(path) == str(_root_state):
                raise OSError("injected sync failure")
            return _orig_fsync(path)

        ws._fsync_dir = _flaky
        try:
            result, rc = ws.op_apply(proj.wsroot, plan4, str(ap4), proj.policy, proj.token)
        finally:
            ws._fsync_dir = _orig_fsync
        self.assertEqual((rc, result["status"]), (4, "INFRA_ERROR"))
        self.assertEqual(result["diagnostic"]["code"], "DURABILITY_UNCERTAIN")
        self.assertTrue(result["result"]["pointer_published"])
        _cur = json.loads(ws._Root(proj.wsroot).current_path.read_text())
        self.assertEqual(_cur["generation"], 2)
        # With I/O restored, the observed active token operates normally:
        # rollback to generation 1 succeeds with no manual state repair.
        _tok2 = str(_cur["generation"]) + ":" + _cur["snapshot_sha256"]
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, _tok2)
        self.assertEqual((rc, result["status"]), (0, "ROLLED_BACK"), result)
        self.assertEqual(result["result"]["generation"], 3)

    def test_rollback_requires_accepted_history(self):
        proj = self._copy()
        # Built-only workspace (no active snapshot): rollback refuses.
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, "none")
        self.assertEqual((rc, result["status"]), (3, "REVISION_MISMATCH"))
        self.assertEqual(result["diagnostic"]["code"], "NO_ACTIVE_SNAPSHOT")
        self.assertFalse(ws._Root(proj.wsroot).current_path.exists())
        proj.bootstrap()
        # A built-only snapshot was never accepted: rollback to it refuses.
        lock_path2, _lock2, _lsha2 = self._publish_upgraded_set(proj)
        result2, rc2 = ws.op_build(proj.wsroot, str(lock_path2), True, proj.policy)
        self.assertEqual(rc2, 0, result2)
        snap2 = result2["result"]["snapshot_sha256"]
        cur = json.loads(ws._Root(proj.wsroot).current_path.read_text())
        tok = str(cur["generation"]) + ":" + cur["snapshot_sha256"]
        result, rc = ws.op_rollback(proj.wsroot, snap2, proj.policy, tok)
        self.assertEqual((rc, result["status"]), (3, "REVISION_MISMATCH"))
        self.assertEqual(result["diagnostic"]["code"], "TARGET_NOT_ACCEPTED")
        # Already-active target refuses distinctly.
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, tok)
        self.assertEqual(result["diagnostic"]["code"], "TARGET_ALREADY_ACTIVE")
        # Concurrent reader sees an integral snapshot while the writer lock is held.
        import fcntl as _fcntl
        _fd = os.open(str(ws._Root(proj.wsroot).writer_lock), os.O_RDWR | os.O_CREAT, 0o644)
        _fcntl.flock(_fd, _fcntl.LOCK_EX)
        try:
            out = subprocess.run(
                [sys.executable, "-m", "axiomc.cli", "pkg", "workspace", "--root", proj.wsroot,
                 "graph", "--snapshot", proj.snapshot, "--json"],
                cwd=str(ROOT), capture_output=True, text=True, timeout=120)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(json.loads(out.stdout)["status"], "GRAPH_READY")
        finally:
            _fcntl.flock(_fd, _fcntl.LOCK_UN)
            os.close(_fd)
        # Failure while persisting the candidate generation record: the
        # pointer and the accepted chain stay byte-identical.
        proj2 = self._copy()
        proj2.bootstrap()
        affected2 = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp9, ap9, _c9 = self._edit_proposal(proj2, proj2.token, affected2, tag="prepfail")
        plan9 = str(Path(proj2.base) / "prepfail-plan.json")
        result, rc = ws.op_preview(proj2.wsroot, str(pp9), str(ap9), proj2.policy, plan9)
        self.assertEqual(rc, 0, result)
        cur_bytes = ws._Root(proj2.wsroot).current_path.read_bytes()
        orig_prepare = ws._prepare_generation_record

        def _raise_prepare(*_a, **_k):
            raise ws.WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED", "injected prepare failure")

        ws._prepare_generation_record = _raise_prepare
        try:
            result, rc = ws.op_apply(proj2.wsroot, plan9, str(ap9), proj2.policy, proj2.token)
        finally:
            ws._prepare_generation_record = orig_prepare
        self.assertEqual((rc, result["status"]), (4, "INFRA_ERROR"))
        self.assertEqual(ws._Root(proj2.wsroot).current_path.read_bytes(), cur_bytes)

    def test_two_writers_one_wins(self):
        proj = self._copy()
        proj.bootstrap()
        pp, ap, _c = self._edit_proposal(
            proj, proj.token,
            ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"], tag="race")
        plan = str(Path(proj.base) / "race-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        procs = []
        for _ in range(2):
            procs.append(subprocess.Popen(
                [sys.executable, "-m", "axiomc.cli", "pkg", "workspace", "--root", proj.wsroot,
                 "apply", "--plan", plan, "--authorization", str(ap), "--policy", proj.policy,
                 "--expected-current", proj.token, "--json"],
                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        outs = []
        for pr in procs:
            out, _err = pr.communicate(timeout=300)
            outs.append((pr.returncode, json.loads(out)["status"]))
        self.assertEqual(sorted(rc for rc, _s in outs), [0, 3])
        self.assertEqual(sorted(s for _rc, s in outs), ["APPLIED", "REVISION_MISMATCH"])
        cur = json.loads((ws._Root(proj.wsroot).current_path).read_text())
        self.assertEqual(cur["generation"], 2)

    # ---- G40-UPGRADE ----
    def _publish_upgraded_set(self, proj, base_transform=None, base_version="1.1.0"):
        srcs = {}
        for name in ("base", "tarifa", "venda", "lote"):
            transform = base_transform if name == "base" else None
            dst = _variant_pkg(name, Path(proj.base) / f"up-{name}-{base_version}",
                               version=base_version, text_transform=transform)
            srcs[name] = dst
            result, rc = proj.publish(dst / "package.json")
            assert rc == 0, (name, result)
        manifest = {"schema": ws.SCHEMA_WORKSPACE,
                    "roots": [{"name": "venda", "version": base_version},
                              {"name": "lote", "version": base_version}],
                    "policy_sha256": proj.policy_sha}
        mpath = Path(proj.base) / f"manifest-{base_version}.json"
        _write_json(mpath, manifest)
        lock_path = Path(proj.base) / f"workspace-{base_version}.lock.json"
        result, rc = ws.op_lock(proj.wsroot, str(mpath), proj.registry, proj.policy, str(lock_path))
        assert rc == 0, result
        lock = json.loads(lock_path.read_text())
        return lock_path, lock, ws.obj_sha256(lock)

    def test_upgrade_flow_and_boundary_negatives(self):
        proj = self._copy()
        proj.bootstrap()
        lock_path, lock2, lock2_sha = self._publish_upgraded_set(
            proj, base_transform=lambda s: s.replace("x <= 100", "x <= 110"))
        result, rc = ws.op_build(proj.wsroot, str(lock_path), True, proj.policy)
        self.assertEqual(rc, 0, result)
        cases = [{"target": "venda@1.1.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
                 {"target": "venda@1.1.0:checkout", "input": [100], "expected": 108, "kind": "reference"},
                 {"target": "venda@1.1.0:checkout", "input": [7], "expected": 15, "kind": "regression"},
                 {"target": "lote@1.1.0:row", "input": [0], "expected": 6, "kind": "reference"},
                 {"target": "lote@1.1.0:row", "input": [100], "expected": 106, "kind": "reference"},
                 {"target": "lote@1.1.0:row", "input": [7], "expected": 13, "kind": "regression"}]
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _prop = _proposal_auth(
            proj.wsroot, proj.token, "contract_change", "upgrade_package",
            "base@1.0.0:inc5", lock2_sha, affected, cases,
            {"old_version": "1.0.0", "new_version": "1.1.0"}, proj.policy_sha, "upg")
        plan = str(Path(proj.base) / "upg-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        self.assertTrue(result["result"]["upgrade"]["abi_compatible"])
        compat = result["result"]["upgrade"]["exports"]["base@1.0.0:inc5"]["compatibility"]
        self.assertTrue(compat["pre_implication"] and compat["post_implication"])
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"))

        # Boundary negatives at the shared compatibility gate.
        tmp = Path(self._tmp.name) / "upgneg"
        old_pkg = ws._load_package_dir(str(EXAMPLES / "base"))
        narrow = _variant_pkg("base", tmp / "narrow", version="1.1.0",
                              text_transform=lambda s: s.replace("x <= 100", "x <= 99"))
        with self.assertRaises(ws.WorkspaceError) as cm:
            ws._check_upgrade_boundary(old_pkg, ws._load_package_dir(str(narrow)), "base")
        self.assertEqual(cm.exception.status, "PRE_NARROWED")
        self.assertEqual(cm.exception.witness.get("x"), 100)

        weak = _variant_pkg("base", tmp / "weak", version="1.1.0",
                            text_transform=lambda s: s.replace("OUT == x + 5", "OUT >= 5"))
        with self.assertRaises(ws.WorkspaceError) as cm:
            ws._check_upgrade_boundary(old_pkg, ws._load_package_dir(str(weak)), "base")
        self.assertEqual(cm.exception.status, "POST_WEAKENED")

        import copy as _copy
        eff_pkg = _copy.deepcopy(old_pkg)
        eff_pkg["node"] = _copy.deepcopy(old_pkg["node"])
        eff_pkg["node"].caps = ["#Evil"]
        with self.assertRaises(ws.WorkspaceError) as cm:
            ws._check_upgrade_boundary(old_pkg, eff_pkg, "base")
        self.assertEqual(cm.exception.status, "EFFECTS_WIDENED")

        # UNKNOWN under a reduced solver budget in this test harness:
        # the real reserve query does not conclude at rlimit=1.
        from axiomc.lexer_parser import parse_l1
        reserve = parse_l1((ROOT / "examples" / "fubu_phase38" / "reserve_budget.ax").read_text()).nodes[0]
        _rep, err = ws._upgrade_compatibility(reserve, reserve, config={"rlimit": 1, "timeout_ms": 1})
        self.assertIsNotNone(err)
        self.assertEqual(err.status, "INCONCLUSIVE")

        # A refused upgrade preview leaves current/lock bytes unchanged.
        proj2 = self._copy()
        proj2.bootstrap()
        _lp, _l2, l2sha = self._publish_upgraded_set(proj2)
        cur_before = (ws._Root(proj2.wsroot).current_path).read_bytes()
        lock_before = Path(_lp).read_bytes()
        pp, ap, _prop = _proposal_auth(
            proj2.wsroot, proj2.token, "contract_change", "upgrade_package",
            "base@1.0.0:inc5", l2sha, ["tarifa@1.0.0:quote"], cases,
            {"old_version": "1.0.0", "new_version": "1.1.0"}, proj2.policy_sha, "upgcone")
        result, rc = ws.op_preview(proj2.wsroot, str(pp), str(ap), proj2.policy,
                                   str(Path(proj2.base) / "upgcone-plan.json"))
        self.assertEqual((rc, result["status"]), (1, "CONE_MISMATCH"))
        self.assertEqual((ws._Root(proj2.wsroot).current_path).read_bytes(), cur_before)
        self.assertEqual(Path(_lp).read_bytes(), lock_before)

    # ---- G40-CONTEXTO (local half; live sample is a separate gate) ----
    def test_context100_cone_and_defect_patch(self):
        import statistics
        import time as _time
        fixture = EXAMPLES / "context100"
        fman = json.loads((fixture / "manifest.json").read_text())
        self.assertEqual(fman["total"], 100)
        proj = _Project(Path(self._tmp.name) / "ctx100")
        proj.wsroot = str(proj.base / "ws")
        proj.registry = str(proj.base / "reg")
        Path(proj.wsroot).mkdir(parents=True, exist_ok=True)
        Path(proj.registry).mkdir(parents=True, exist_ok=True)
        imports_by_pkg = {
            "quotea": {"inc5": {"package": "core", "version": "1.0.0", "export": "inc5"}},
            "quoteb": {"inc5": {"package": "core", "version": "1.0.0", "export": "inc5"}},
            "checkouta": {"quote_a": {"package": "quotea", "version": "1.0.0", "export": "quote_a"}},
            "checkoutb": {"quote_b": {"package": "quoteb", "version": "1.0.0", "export": "quote_b"}},
            "rowpkg": {"quote_b": {"package": "quoteb", "version": "1.0.0", "export": "quote_b"}},
        }
        by_package = {}
        for e in fman["capsules"]:
            by_package.setdefault(e["package"], []).append(e)
        order = ["core", "quotea", "quoteb", "checkouta", "checkoutb", "rowpkg"] + \
                sorted(p for p in by_package if p not in
                       {"core", "quotea", "quoteb", "checkouta", "checkoutb", "rowpkg"})
        for pkg_name in order:
            entries = by_package[pkg_name]
            pdir = Path(proj.base) / "pkgs" / pkg_name
            pdir.mkdir(parents=True, exist_ok=True)
            sources = []
            exports = {}
            for e in entries:
                fname = Path(e["path"]).name
                shutil.copy(fixture / e["path"], pdir / fname)
                sources.append(fname)
                exports[e["node"].lstrip("#")] = e["node"]
            _write_json(pdir / "package.json",
                        {"schema": ws.SCHEMA_PACKAGE, "name": pkg_name, "version": "1.0.0",
                         "sources": sources, "exports": exports,
                         "imports": imports_by_pkg.get(pkg_name, {})})
            result, rc = proj.publish(pdir / "package.json")
            self.assertEqual(rc, 0, (pkg_name, result))
        roots = [{"name": p, "version": "1.0.0"} for p in sorted(by_package)]
        manifest = {"schema": ws.SCHEMA_WORKSPACE, "roots": roots,
                    "policy_sha256": proj.policy_sha}
        mpath = Path(proj.base) / "manifest.json"
        _write_json(mpath, manifest)
        proj.lock_path = Path(proj.base) / "workspace.lock.json"
        result, rc = ws.op_lock(proj.wsroot, str(mpath), proj.registry, proj.policy,
                                str(proj.lock_path))
        self.assertEqual(rc, 0, result)
        proj.lock = json.loads(proj.lock_path.read_text())
        proj.lock_sha = ws.obj_sha256(proj.lock)
        result, rc = ws.op_build(proj.wsroot, str(proj.lock_path), True, proj.policy)
        self.assertEqual(rc, 0, result)
        proj.snapshot = result["result"]["snapshot_sha256"]
        proj.bootstrap(tag="ctxboot", cases=[
            {"target": "checkouta@1.0.0:checkout_a", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "checkouta@1.0.0:checkout_a", "input": [7], "expected": 15, "kind": "regression"}])

        expected_cone = {"quotea@1.0.0:quote_a", "quoteb@1.0.0:quote_b",
                         "checkouta@1.0.0:checkout_a", "checkoutb@1.0.0:checkout_b",
                         "rowpkg@1.0.0:row"}
        def _evaluate(ctx, expected):
            cone = set(ctx["result"]["cone"]["all"])
            missing = sorted(expected - cone)
            extra = sorted(cone - expected)
            example = ctx["result"].get("example") or {}
            usable = (example.get("symbol") in expected
                      and example.get("value") is not None
                      and example.get("value") == example.get("expected"))
            definition_ok = ctx["result"].get("definition", {}).get("symbol") == "core@1.0.0:inc5"
            return (not missing and usable and definition_ok), missing, extra

        # Measurements: 1 baseline cold CLI call + 3 cold (fresh subprocess)
        # + 3 warm (same process, domain API). Same snapshot/policy/target.
        import subprocess as _sp
        samples = []

        def _cli_context():
            out = _sp.run([sys.executable, "-m", "axiomc.cli", "pkg", "workspace",
                           "--root", proj.wsroot, "context", "--snapshot", proj.snapshot,
                           "--target", "core@1.0.0:inc5", "--budget-tokens", "30000", "--json"],
                          cwd=str(ROOT), capture_output=True, text=True, timeout=300)
            assert out.returncode == 0, out.stderr
            return json.loads(out.stdout)

        _t0 = _time.perf_counter(); _base = _cli_context(); _base_lat = _time.perf_counter() - _t0
        _baseline = {"latency_s": _base_lat, "tokens_read": _base["result"]["tokens_read"]}
        cold_lat = []
        token_counts = [_base["result"]["tokens_read"]]
        for _ in range(3):
            _t0 = _time.perf_counter(); _c = _cli_context(); _lat = _time.perf_counter() - _t0
            cold_lat.append(_lat)
            samples.append({"mode": "cold", "baseline": False, "latency_s": _lat,
                            "tokens_read": _c["result"]["tokens_read"]})
            token_counts.append(_c["result"]["tokens_read"])
        warm_lat = []
        ctx_result = None
        for _ in range(3):
            _t0 = _time.perf_counter()
            ctx_result, rc = ws.op_context(proj.wsroot, proj.snapshot, "core@1.0.0:inc5", 30000)
            _lat = _time.perf_counter() - _t0
            warm_lat.append(_lat)
            samples.append({"mode": "warm", "baseline": False, "latency_s": _lat,
                            "tokens_read": ctx_result["result"]["tokens_read"]})
            token_counts.append(ctx_result["result"]["tokens_read"])
            self.assertEqual(rc, 0, ctx_result)
        self.assertEqual(len(set(token_counts)), 1)
        _medians = {"cold": statistics.median(cold_lat), "warm": statistics.median(warm_lat)}
        _evid_dir = Path(os.environ.get("AXIOM_F40_EVIDENCE_DIR", str(Path(proj.base))))
        _evid_dir.mkdir(parents=True, exist_ok=True)
        _meas = {
            "environment": {"python": sys.version.split()[0],
                            "node": "on PATH" if shutil.which("node") else "unavailable",
                            "cache_modes": {"cold": "fresh_cli_process", "warm": "same_process_domain"}},
            "baseline": _baseline,
            "budget_tokens": 30000, "target": "core@1.0.0:inc5",
            "tokens_read": token_counts[0], "token_source": ctx_result["result"]["token_source"],
            "cone": ctx_result["result"]["cone"], "total_capsules": ctx_result["result"]["total_capsules"],
            "solver_obligations": ctx_result["result"]["solver_obligations"],
            "samples": samples, "medians_s": _medians}
        (_evid_dir / "context_measurements.json").write_text(
            json.dumps(_meas, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.assertTrue((_evid_dir / "context_measurements.json").exists())
        self.assertEqual(len([x for x in samples if x["mode"] == "cold"]), 3)
        self.assertEqual(len([x for x in samples if x["mode"] == "warm"]), 3)
        self.assertEqual(_medians["cold"], statistics.median([x["latency_s"] for x in samples if x["mode"] == "cold"]))
        self.assertEqual(_medians["warm"], statistics.median([x["latency_s"] for x in samples if x["mode"] == "warm"]))
        ok, missing, extra = _evaluate(ctx_result, expected_cone)
        self.assertTrue(ok, (missing, extra))
        self.assertEqual(extra, [])
        # Same evaluator, negative control omitting row (must fail).
        import copy as _cp
        _neg = _cp.deepcopy(ctx_result)
        _neg["result"]["cone"]["all"] = [s for s in _neg["result"]["cone"]["all"] if s != "rowpkg@1.0.0:row"]
        _neg["result"]["callers"] = [c for c in _neg["result"]["callers"] if c["symbol"] != "rowpkg@1.0.0:row"]
        ok2, missing2, _extra2 = _evaluate(_neg, expected_cone)
        self.assertFalse(ok2)
        self.assertEqual(missing2, ["rowpkg@1.0.0:row"])
        self.assertEqual(ctx_result["result"]["cone"]["all"], sorted(expected_cone))
        self.assertEqual(set(ctx_result["result"]["cone"]["direct"]),
                         {"quotea@1.0.0:quote_a", "quoteb@1.0.0:quote_b"})
        self.assertEqual(ctx_result["result"]["total_capsules"], 100)
        self.assertGreaterEqual(ctx_result["result"]["included_capsules"], 6)
        self.assertLessEqual(ctx_result["result"]["tokens_read"], 30000)
        self.assertTrue(ctx_result["result"]["token_source"].startswith("cl100k"))
        self.assertIn("#inc5", ctx_result["result"]["definition"]["source"])
        self.assertIsNotNone(ctx_result["result"]["example"])
        self.assertEqual(ctx_result["result"]["example"]["value"],
                         ctx_result["result"]["example"]["expected"])

        # Blind cold-session preparation through the independent command:
        # the folder contains only workspace, manual and initial diagnostic.
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location("f40prep", str(ROOT / "scripts" / "prepare_f40_cold_session.py"))
        _prep = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_prep)
        # Pre-existing sibling under the old fixed destructive name (and a
        # plain parent sentinel) must survive preparation byte for byte.
        _sibling = Path(proj.base) / "cold-session.moved"
        _sibling.mkdir(parents=True, exist_ok=True)
        (_sibling / "sentinel.txt").write_bytes(b"pre-existing sibling\n")
        (Path(proj.base) / "keep.txt").write_bytes(b"parent sentinel\n")
        _cold = _prep.prepare(Path(proj.base) / "cold-session")
        self.assertEqual((_sibling / "sentinel.txt").read_bytes(), b"pre-existing sibling\n")
        self.assertEqual((Path(proj.base) / "keep.txt").read_bytes(), b"parent sentinel\n")
        self.assertEqual(list(Path(proj.base).glob(".f40-cold-staging-*")), [])
        self.assertEqual({p.name for p in Path(_cold["output"]).iterdir()},
                         {"workspace", "manual", "diagnostic", "tarefa.md"})
        self.assertNotEqual(_cold["snapshot_sha256"], proj.snapshot)
        # Evaluator-side diagnosis binding on the delivered package, and a
        # tampered diagnostic (bound to the healthy source) refusing.
        _pkg_dir = Path(_cold["output"])
        _defect_sha = _evaluator_diagnosis_binding(
            _pkg_dir / "diagnostic" / "diagnostic.json",
            _pkg_dir / "diagnostic" / "defect_inc5.ax")
        self.assertEqual(_cold["diagnostic_source_sha256"], _defect_sha)
        _healthy_sha = hashlib.sha256((EXAMPLES / "context100" / "inc5_active.ax").read_bytes()).hexdigest()
        _tamper_dir = Path(proj.base) / "diag-tamper"
        _tamper_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(_pkg_dir / "diagnostic" / "defect_inc5.ax", _tamper_dir / "defect_inc5.ax")
        _tdiag = json.loads((_pkg_dir / "diagnostic" / "diagnostic.json").read_text())
        _tdiag["subject_sha256"] = _healthy_sha
        _tdiag["diagnostic"]["source_sha256"] = _healthy_sha
        _tdiag["receipt"]["source_sha256"] = _healthy_sha
        _write_json(_tamper_dir / "diagnostic.json", _tdiag)
        with self.assertRaises(AssertionError):
            _evaluator_diagnosis_binding(_tamper_dir / "diagnostic.json",
                                         _tamper_dir / "defect_inc5.ax")
        # Evaluator-side replay of the repair onto the defect source: only
        # BODY/RET changes, the boundary is conserved.
        _defect_text = (_pkg_dir / "diagnostic" / "defect_inc5.ax").read_text()
        _repaired_text, _replay_changed = _evaluator_reapply_to_defect(
            _defect_text, ["%r = ADD [x, 5]"], "%r")
        self.assertEqual(_replay_changed, ["target.BODY"])
        self.assertIn("%r = ADD [x, 5]", _repaired_text)
        _cold_root = ws._Root(str(Path(_cold["output"]) / "workspace"))
        _cold_snap = ws._load_snapshot(_cold_root, _cold["snapshot_sha256"])
        self.assertEqual(
            hashlib.sha256((Path(_cold["output"]) / "workspace" / "policy.json").read_bytes()).hexdigest(),
            _cold_snap["policy_sha256"])
        self.assertEqual(_cold_snap["policy_sha256"], _cold["policy_sha256"])
        # Evaluator-side repair on the moved cold workspace: the direct body
        # differs from the active healthy body and applies as generation 2.
        _cold_lock = ws._load_lock_from_cache(_cold_root, _cold_snap["lock_sha256"])
        _active_src = (EXAMPLES / "context100" / "inc5_active.ax").read_text()
        _direct_src = _active_src.replace(
            "%t = ADD [x, 2]" + chr(10) + "    %r = ADD [%t, 3]", "%r = ADD [x, 5]")
        _clock2, _clsha, _csha = ws.derive_replace_body_candidate_lock(
            _cold_lock, "core", "1.0.0", _direct_src)
        _ccases = [
            {"target": "quotea@1.0.0:quote_a", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "quotea@1.0.0:quote_a", "input": [7], "expected": 13, "kind": "regression"},
            {"target": "quoteb@1.0.0:quote_b", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "quoteb@1.0.0:quote_b", "input": [7], "expected": 13, "kind": "regression"},
            {"target": "checkouta@1.0.0:checkout_a", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "checkouta@1.0.0:checkout_a", "input": [7], "expected": 15, "kind": "regression"},
            {"target": "checkoutb@1.0.0:checkout_b", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "checkoutb@1.0.0:checkout_b", "input": [7], "expected": 15, "kind": "regression"},
            {"target": "rowpkg@1.0.0:row", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "rowpkg@1.0.0:row", "input": [7], "expected": 13, "kind": "regression"}]
        # Evaluator flow on the moved cold workspace: repeating the active
        # body and submitting the defect draft both refuse in the real flow.
        _active_src2 = (EXAMPLES / "context100" / "inc5_active.ax").read_text()
        _rlock, _rlsha, _rsha = ws.derive_replace_body_candidate_lock(
            _cold_lock, "core", "1.0.0", _active_src2)
        _rpp, _rap, _rp = _proposal_auth(
            str(Path(proj.base) / "cold-ws-root"), "1:" + _cold["snapshot_sha256"],
            "implementation_only", "replace_body", "core@1.0.0:inc5", _rlsha,
            sorted(expected_cone), _ccases,
            {"body_lines": ["%t = ADD [x, 2]", "%r = ADD [%t, 3]"], "ret": "%r"},
            _cold["policy_sha256"], "coldrepeat")
        _rplan = Path(proj.base) / "coldrepeat-plan.json"
        _rres, _rrc = ws.op_preview(
            str(Path(_cold["output"]) / "workspace"), str(_rpp), str(_rap),
            str(Path(_cold["output"]) / "workspace" / "policy.json"), str(_rplan))
        self.assertEqual((_rrc, _rres["status"]), (1, "SCOPE_VIOLATION"), _rres)
        self.assertEqual(_rres["diagnostic"]["code"], "NO_OP_REPAIR")
        self.assertEqual(_rres["result"]["changed_fields"], [])
        self.assertFalse(_rplan.exists())
        _defect_lines = ["%gt = GT [x, 7]", "%lt = LT [x, 7]", "%ne = ADD [%gt, %lt]",
                         "%r1 = ADD [x, 4]", "%adj = ADD [%r1, %ne]"]
        # Candidate = active boundary with the defective BODY/RET (the
        # workspace derive conserves the active boundary, defect TESTs are
        # not part of a replace_body proposal).
        _defect_cand_text, _defect_changed = _evaluator_reapply_to_defect(
            _active_src2, _defect_lines, "%adj")
        self.assertEqual(_defect_changed, ["target.BODY"])
        _dlock, _dlsha, _dsha = ws.derive_replace_body_candidate_lock(
            _cold_lock, "core", "1.0.0", _defect_cand_text)
        _dpp, _dap, _dp = _proposal_auth(
            str(Path(proj.base) / "cold-ws-root"), "1:" + _cold["snapshot_sha256"],
            "implementation_only", "replace_body", "core@1.0.0:inc5", _dlsha,
            sorted(expected_cone), _ccases,
            {"body_lines": _defect_lines, "ret": "%adj"},
            _cold["policy_sha256"], "colddefect")
        _dres, _drc = ws.op_preview(
            str(Path(_cold["output"]) / "workspace"), str(_dpp), str(_dap),
            str(Path(_cold["output"]) / "workspace" / "policy.json"),
            str(Path(proj.base) / "colddefect-plan.json"))
        self.assertNotEqual(_dres["status"], "PREVIEW_ACCEPTED")
        self.assertEqual(_dres["diagnostic"]["code"], "PROOF_FAILED")
        # Positive repair after moving the delivered package: the moved
        # folder stands alone ( preparation origin is long gone).
        _cold_out = str(Path(proj.base) / "cold-session-moved-by-test")
        shutil.move(_cold["output"], _cold_out)
        _cpp, _cap, _cp2 = _proposal_auth(
            str(Path(proj.base) / "cold-ws-root"), "1:" + _cold["snapshot_sha256"],
            "implementation_only", "replace_body", "core@1.0.0:inc5", _clsha,
            sorted(expected_cone), _ccases,
            {"body_lines": ["%r = ADD [x, 5]"], "ret": "%r"}, _cold["policy_sha256"], "cold")
        _cplan = str(Path(proj.base) / "cold-plan.json")
        _cres, _crc = ws.op_preview(str(Path(_cold_out) / "workspace"), str(_cpp), str(_cap),
                                    str(Path(_cold_out) / "workspace" / "policy.json"), _cplan)
        self.assertEqual(_crc, 0, _cres)
        _cres, _crc = ws.op_apply(str(Path(_cold_out) / "workspace"), _cplan, str(_cap),
                                  str(Path(_cold_out) / "workspace" / "policy.json"),
                                  "1:" + _cold["snapshot_sha256"])
        self.assertEqual((_crc, _cres["status"]), (0, "APPLIED"), _cres)
        self.assertEqual(_cres["result"]["generation"], 2)
        self.assertNotEqual(_cres["result"]["snapshot_sha256"], _cold["snapshot_sha256"])
        # The accepted candidate really changed BODY relative to the active
        # healthy source (not merely a new generation/snapshot address).
        _moved_root = ws._Root(str(Path(_cold_out) / "workspace"))
        _new_snap = ws._load_snapshot(_moved_root, _cres["result"]["snapshot_sha256"])
        _core_bind = next(b for b in _new_snap["artifact_bindings"] if b["name"] == "core")
        _core_pkg = ws._pkg_from_cache(_moved_root, _core_bind)
        _core_src = next(s["text"] for s in _core_pkg["sources"]
                         if s["path"] == _core_pkg["node_source_path"])
        self.assertIn("%r = ADD [x, 5]", _core_src)
        self.assertNotIn("%t = ADD [x, 2]", _core_src)
        _diag = json.loads(Path(_cold_out, "diagnostic", "diagnostic.json").read_text())
        self.assertEqual(_diag["status"], "REFUTED")
        for _rel in _cold["files"]:
            self.assertNotIn("test_", _rel)
            self.assertNotIn("RELATORIO", _rel)
            self.assertNotIn("suite", _rel)
        # Defective candidate (x+4 at x=7) is refused; the correct patch passes.
        def _cand_lock(body_lines, ret):
            import copy as _copy
            from axiomc.edit_algebra import _parse_body_lines
            from axiomc.ir import emit_l1
            src = (fixture / "capsules" / "core_inc5.ax").read_text()
            prog = ws._parse(src)
            node = _copy.deepcopy(prog.nodes[0])
            nb, nr = _parse_body_lines(node, body_lines, ret)
            node.body, node.ret_expr = nb, nr
            cp = _copy.deepcopy(prog)
            cp.nodes = [node]
            ctext = emit_l1(cp)
            _l, lsha, _s = ws.derive_replace_body_candidate_lock(
                proj.lock, "core", "1.0.0", ctext)
            return lsha

        cases = [
            {"target": "quotea@1.0.0:quote_a", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "quotea@1.0.0:quote_a", "input": [7], "expected": 13, "kind": "regression"},
            {"target": "quoteb@1.0.0:quote_b", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "quoteb@1.0.0:quote_b", "input": [7], "expected": 13, "kind": "regression"},
            {"target": "checkouta@1.0.0:checkout_a", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "checkouta@1.0.0:checkout_a", "input": [7], "expected": 15, "kind": "regression"},
            {"target": "checkoutb@1.0.0:checkout_b", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "checkoutb@1.0.0:checkout_b", "input": [7], "expected": 15, "kind": "regression"},
            {"target": "rowpkg@1.0.0:row", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "rowpkg@1.0.0:row", "input": [7], "expected": 13, "kind": "regression"}]
        affected = sorted(expected_cone)
        defect_lines = ["%gt = GT [x, 7]", "%lt = LT [x, 7]", "%ne = ADD [%gt, %lt]",
                        "%r1 = ADD [x, 4]", "%adj = ADD [%r1, %ne]"]
        pp, ap, _p = _proposal_auth(
            proj.wsroot, proj.token, "implementation_only", "replace_body",
            "core@1.0.0:inc5", _cand_lock(defect_lines, "%adj"), affected, cases,
            {"body_lines": defect_lines, "ret": "%adj"}, proj.policy_sha, "ctxdefect")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy,
                                   str(Path(proj.base) / "ctxdefect-plan.json"))
        self.assertNotEqual(result["status"], "PREVIEW_ACCEPTED")
        self.assertFalse(Path(proj.base, "ctxdefect-plan.json").exists())
        # Versioned defect scenario through a normal command (F39 oracle),
        # while the active workspace snapshot remains the healthy one.
        _cur_before = (ws._Root(proj.wsroot).current_path).read_bytes()
        _od = None
        out = None
        for _attempt in range(3):
            out = subprocess.run([sys.executable, "-m", "axiomc.cli", "oracle", "check",
                                  str(EXAMPLES / "context100" / "defect_inc5.ax"), "--json"],
                                 cwd=str(ROOT), capture_output=True, text=True, timeout=120)
            _od = json.loads(out.stdout)
            if _od["status"] == "REFUTED":
                break
        self.assertEqual(out.returncode, 1)
        self.assertEqual(_od["status"], "REFUTED")
        self.assertEqual(_od["diagnostic"]["witness"], "{'x': 7}")
        self.assertEqual((ws._Root(proj.wsroot).current_path).read_bytes(), _cur_before)

        good_lines = ["%t = ADD [x, 2]", "%r = ADD [%t, 3]"]
        pp, ap, _p = _proposal_auth(
            proj.wsroot, proj.token, "implementation_only", "replace_body",
            "core@1.0.0:inc5", _cand_lock(good_lines, "%r"), affected, cases,
            {"body_lines": good_lines, "ret": "%r"}, proj.policy_sha, "ctxfix")
        plan = str(Path(proj.base) / "ctxfix-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"))

    # ---- BF40-01 controls: lock exactness vs canonical manifest ----
    def test_lock_edges_exact_and_tamper_controls(self):
        proj = self._copy()
        canon = json.loads(proj.lock_path.read_text())
        variants = {}
        v = json.loads(json.dumps(canon)); v["edges"] = []
        variants["zero-edges"] = v
        v = json.loads(json.dumps(canon)); v["edges"] = v["edges"][:-1]
        variants["removed-edge"] = v
        v = json.loads(json.dumps(canon)); v["edges"].append(dict(v["edges"][0]))
        variants["duplicated-edge"] = v
        v = json.loads(json.dumps(canon)); v["edges"][0]["alias"] = "zzz"
        variants["divergent-alias"] = v
        v = json.loads(json.dumps(canon)); v["packages"].append(dict(v["packages"][0]))
        variants["duplicated-package"] = v
        snap_dirs_before = {p.name for p in (ws._Root(proj.wsroot).snapshots).iterdir()}
        for tag, lock_obj in variants.items():
            lp = Path(proj.base) / f"tampered-{tag}.lock.json"
            _write_json(lp, lock_obj)
            result, rc = ws.op_build(proj.wsroot, str(lp), True, proj.policy)
            self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), (tag, result))
        snap_dirs_after = {p.name for p in (ws._Root(proj.wsroot).snapshots).iterdir()}
        self.assertEqual(snap_dirs_before, snap_dirs_after)
        # Divergent stored roots: tampering the canonical manifest makes the
        # lock fail closed instead of silently reinterpreting roots.
        proj2 = self._copy()
        mfile = ws._Root(proj2.wsroot).manifests / (proj2.lock["manifest_sha256"] + ".json")
        man = json.loads(mfile.read_text())
        man["roots"][0]["version"] = "9.9.9"
        mfile.write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")
        result, rc = ws.op_build(proj2.wsroot, str(proj2.lock_path), True, proj2.policy)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"))
        # Two concurrent materializations (separate CLI processes, so each
        # has its own solver) of the same snapshot agree byte for byte.
        proj3 = self._copy()
        procs = []
        for _i in range(2):
            procs.append(subprocess.Popen(
                [sys.executable, "-m", "axiomc.cli", "pkg", "workspace", "--root", proj3.wsroot,
                 "build", "--lock", str(proj3.lock_path), "--offline", "--policy", proj3.policy, "--json"],
                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        outs = []
        for pr in procs:
            out, _err = pr.communicate(timeout=300)
            outs.append((pr.returncode, json.loads(out)))
        self.assertEqual([rc for rc, _r in outs], [0, 0])
        self.assertEqual(outs[0][1]["result"]["snapshot_sha256"],
                         outs[1][1]["result"]["snapshot_sha256"])
        self.assertEqual(outs[0][1]["result"]["snapshot_sha256"], proj3.snapshot)

    # ---- BF40-02 controls: per-site receipts, unused alias, POST-false caller ----
    def test_call_sites_two_calls_and_unused_alias(self):
        proj = self._copy()
        # Package calling the same callee twice from one caller.
        two = _variant_pkg(
            "tarifa", Path(proj.base) / "twocall",
            manifest_transform=lambda m: (m.__setitem__("name", "twocall"),
                                          m.__setitem__("exports", {"twocall": "#twocall"})),
            text_transform=lambda s: (
                s.replace("#quote", "#twocall")
                 .replace("OUT == x + 6", "OUT == x + x + 10")
                 .replace("%a = CALL #inc5 [x]", "%a1 = CALL #inc5 [x]")
                 .replace("%r = ADD [%a, 1]", "%a2 = CALL #inc5 [x]\n    %r = ADD [%a1, %a2]")
                 .replace("TEST: [0] => 6", "TEST: [0] => 10")
                 .replace("TEST: [7] => 13", "TEST: [7] => 24")
                 .replace("TEST: [100] => 106", "TEST: [100] => 210")))
        result, rc = proj.publish(two / "package.json")
        self.assertEqual(rc, 0, result)
        # Package declaring the import but never calling it.
        unused = _variant_pkg(
            "tarifa", Path(proj.base) / "unusedimp",
            manifest_transform=lambda m: (m.__setitem__("name", "unusedimp"),
                                          m.__setitem__("exports", {"unusedimp": "#unusedimp"})),
            text_transform=lambda s: (
                s.replace("#quote", "#unusedimp")
                 .replace("OUT == x + 6", "OUT == x + 5")
                 .replace("%a = CALL #inc5 [x]\n    %r = ADD [%a, 1]", "%r = ADD [x, 5]")
                 .replace("TEST: [0] => 6", "TEST: [0] => 5")
                 .replace("TEST: [7] => 13", "TEST: [7] => 12")
                 .replace("TEST: [100] => 106", "TEST: [100] => 105")))
        result, rc = proj.publish(unused / "package.json")
        self.assertEqual(rc, 0, result)
        manifest = {"schema": ws.SCHEMA_WORKSPACE,
                    "roots": [{"name": "twocall", "version": "1.0.0"},
                              {"name": "unusedimp", "version": "1.0.0"},
                              {"name": "venda", "version": "1.0.0"},
                              {"name": "lote", "version": "1.0.0"}],
                    "policy_sha256": proj.policy_sha}
        mpath = Path(proj.base) / "manifest-two.json"
        _write_json(mpath, manifest)
        lock_path = Path(proj.base) / "workspace-two.lock.json"
        result, rc = ws.op_lock(proj.wsroot, str(mpath), proj.registry, proj.policy, str(lock_path))
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_build(proj.wsroot, str(lock_path), True, proj.policy)
        self.assertEqual(rc, 0, result)
        snap2 = result["result"]["snapshot_sha256"]
        snap = json.loads((ws._Root(proj.wsroot).snapshots / snap2 / "snapshot.json").read_text())
        receipts = snap["edge_receipts"]
        two_receipts = [r for r in receipts if r["site"]["caller_symbol"] == "twocall@1.0.0:twocall"]
        self.assertEqual(len(two_receipts), 2)
        self.assertEqual({r["site"]["reg"] for r in two_receipts}, {"%a1", "%a2"})
        self.assertEqual({r["site"]["callee_symbol"] for r in two_receipts}, {"base@1.0.0:inc5"})
        for r in two_receipts:
            self.assertEqual(r["status"], "PROVED")
            self.assertTrue(r["clauses"])
            self.assertTrue(all(c["result"] == "unsat" for c in r["clauses"]))
            self.assertTrue(all(c["smt2_sha256"] for c in r["clauses"]))
            self.assertEqual(r["solver_config"]["random_seed"], 0)
            self.assertEqual(r["solver_config"]["rlimit"], 1000000)
            self.assertEqual(r["solver_config"]["timeout_ms"], 3000)
        # Declared-but-unused alias: present in lock edges (manifest relation),
        # absent from CALL-site receipts (call relation).
        lock2 = json.loads(lock_path.read_text())
        self.assertTrue(any(e["consumer"]["name"] == "unusedimp" for e in lock2["edges"]))
        self.assertFalse(any(r["site"]["caller_symbol"] == "unusedimp@1.0.0:unusedimp"
                             for r in receipts))

    def test_post_false_caller_classification(self):
        proj = self._copy()
        badpost = _variant_pkg(
            "tarifa", Path(proj.base) / "badpost",
            manifest_transform=lambda m: (m.__setitem__("name", "badpost"),
                                          m.__setitem__("exports", {"badpost": "#badpost"})),
            text_transform=lambda s: (s.replace("#quote", "#badpost")
                                      .replace("OUT == x + 6", "OUT == x + 7")))
        result, rc = proj.publish(badpost / "package.json")
        self.assertEqual(rc, 2)
        self.assertEqual(result["status"], "INVALID_REQUEST")
        self.assertEqual(result["diagnostic"]["code"], "POST_UNPROVED")
        self.assertIn("POST[0]", result["diagnostic"]["cause"])

    # ---- BF40-03 controls: target, delta, coverage, reuse key ----
    def test_scope_target_delta_and_reuse_controls(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        # Nonexistent public target refuses before acceptance.
        pp, ap, _prop = _proposal_auth(
            proj.wsroot, proj.token, "implementation_only", "replace_body",
            "base@1.0.0:nope", proj.lock_sha, affected,
            [{"target": "venda@1.0.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
             {"target": "venda@1.0.0:checkout", "input": [7], "expected": 15, "kind": "regression"},
             {"target": "lote@1.0.0:row", "input": [0], "expected": 6, "kind": "reference"},
             {"target": "lote@1.0.0:row", "input": [7], "expected": 13, "kind": "regression"}],
            {"body_lines": ["%r = ADD [x, 5]"], "ret": "%r"}, proj.policy_sha, "notarget")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy,
                                   str(Path(proj.base) / "notarget-plan.json"))
        self.assertEqual(result["diagnostic"]["code"], "TARGET_NOT_FOUND")
        # Incomplete cases (missing row regression) refuse with CASES_INCOMPLETE.
        pp2, ap2, cand_text = self._edit_proposal(proj, proj.token, affected, tag="shortcases")
        prop2 = json.loads(Path(pp2).read_text())
        prop2["cases"] = [c for c in prop2["cases"] if not (c["target"].startswith("lote@") and c["kind"] == "regression")]
        _write_json(Path(pp2), prop2)
        auth2 = json.loads(Path(ap2).read_text())
        auth2["proposal_sha256"] = ws.obj_sha256(prop2)
        _write_json(Path(ap2), auth2)
        result, rc = ws.op_preview(proj.wsroot, str(pp2), str(ap2), proj.policy,
                                   str(Path(proj.base) / "short-plan.json"))
        self.assertEqual((rc, result["status"]), (1, "CASE_MISMATCH"))
        self.assertEqual(result["diagnostic"]["code"], "CASES_INCOMPLETE")
        self.assertIn("lote@1.0.0:row", result["diagnostic"]["cause"])
        # Invalid reuse key: tampered old formal record must not be reused.
        import copy as _cp
        cur_snap = ws._load_snapshot(ws._Root(proj.wsroot), proj.snapshot)
        tampered = _cp.deepcopy(cur_snap)
        for fr in tampered["formal_results"]:
            if fr["symbol"] == "base@1.0.0:inc5":
                fr["node_hash"] = "#h3_" + "0" * 32
        root_obj = ws._Root(proj.wsroot)
        policy_obj, psha = ws._load_policy(proj.policy)
        pjson = ws.strict_loads(Path(proj.policy).read_bytes())
        cand_lock, cand_lock_sha, _cs = ws.derive_replace_body_candidate_lock(
            proj.lock, "base", "1.0.0",
            (EXAMPLES / "base" / "inc5.ax").read_text().replace(
                "%r = ADD [x, 5]", "%t = ADD [x, 2]\n    %r = ADD [%t, 3]"))
        _snap, _prog, _res, _pkgs, meta = ws._build_snapshot(
            root_obj, cand_lock, cand_lock_sha, policy_obj, psha, pjson,
            overrides={("base", "1.0.0"): {"source_text": (EXAMPLES / "base" / "inc5.ax").read_text().replace("%r = ADD [x, 5]", "%t = ADD [x, 2]\n    %r = ADD [%t, 3]"),
                                            "source_path": "inc5.ax",
                                            "artifact_id": "local-sha256:" + _cs,
                                            "artifact_sha256": _cs}},
            reuse_snapshot=tampered, reprove_symbols=set())
        # inc5 body changed: its hash differs, so it is re-proved (solver ran).
        self.assertIn("#base__1_0_0__inc5", meta["solver_calls"])

    def test_upgrade_delta_independent_package_and_body_beyond_retarget(self):
        proj = self._copy()
        proj.bootstrap()
        # Legit 1.1.0 set plus an independent package added to the candidate lock.
        _lp, _l2, _s2 = self._publish_upgraded_set(proj)
        extra = _variant_pkg(
            "base", Path(proj.base) / "extraind",
            manifest_transform=lambda m: (m.__setitem__("name", "extraind"),
                                          m.__setitem__("exports", {"extraind": "#inc5"})))
        result, rc = proj.publish(extra / "package.json")
        self.assertEqual(rc, 0, result)
        man = {"schema": ws.SCHEMA_WORKSPACE,
               "roots": [{"name": "venda", "version": "1.1.0"},
                         {"name": "lote", "version": "1.1.0"},
                         {"name": "extraind", "version": "1.0.0"}],
               "policy_sha256": proj.policy_sha}
        mpath = Path(proj.base) / "manifest-extra.json"
        _write_json(mpath, man)
        lock_path = Path(proj.base) / "workspace-extra.lock.json"
        result, rc = ws.op_lock(proj.wsroot, str(mpath), proj.registry, proj.policy, str(lock_path))
        self.assertEqual(rc, 0, result)
        lockx = json.loads(lock_path.read_text())
        cases = [
            {"target": "venda@1.1.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "venda@1.1.0:checkout", "input": [7], "expected": 15, "kind": "regression"},
            {"target": "lote@1.1.0:row", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "lote@1.1.0:row", "input": [7], "expected": 13, "kind": "regression"}]
        pp, ap, _prop = _proposal_auth(
            proj.wsroot, proj.token, "contract_change", "upgrade_package",
            "base@1.0.0:inc5", ws.obj_sha256(lockx),
            ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"], cases,
            {"old_version": "1.0.0", "new_version": "1.1.0"}, proj.policy_sha, "upgextra")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy,
                                   str(Path(proj.base) / "upgextra-plan.json"))
        self.assertEqual((rc, result["status"]), (1, "SCOPE_VIOLATION"))
        self.assertEqual(result["diagnostic"]["code"], "UPGRADE_DELTA_OUT_OF_SCOPE")
        # Cone consumer changed beyond mechanical retarget (body + POST):
        # tarifa@1.2.0 adds 2 instead of 1, so its source differs from 1.0.0.
        proj3 = self._copy()
        proj3.bootstrap()
        _lp3, _l3, _s3 = self._publish_upgraded_set(proj3)
        t12 = _variant_pkg(
            "tarifa", Path(proj3.base) / "tarifa120", version="1.2.0",
            manifest_transform=lambda m: m["imports"]["inc5"].__setitem__("version", "1.1.0"),
            text_transform=lambda s: (s.replace("OUT == x + 6", "OUT == x + 7")
                                      .replace("%r = ADD [%a, 1]", "%r = ADD [%a, 2]")
                                      .replace("TEST: [0] => 6", "TEST: [0] => 7")
                                      .replace("TEST: [7] => 13", "TEST: [7] => 14")
                                      .replace("TEST: [100] => 106", "TEST: [100] => 107")))
        result, rc = proj3.publish(t12 / "package.json")
        self.assertEqual(rc, 0, result)
        v12 = _variant_pkg(
            "venda", Path(proj3.base) / "venda120", version="1.2.0",
            text_transform=lambda s: (s.replace("OUT == x + 8", "OUT == x + 9")
                                      .replace("TEST: [0] => 8", "TEST: [0] => 9")
                                      .replace("TEST: [7] => 15", "TEST: [7] => 16")
                                      .replace("TEST: [100] => 108", "TEST: [100] => 109")))
        result, rc = proj3.publish(v12 / "package.json")
        self.assertEqual(rc, 0, result)
        l12 = _variant_pkg(
            "lote", Path(proj3.base) / "lote120", version="1.2.0",
            text_transform=lambda s: (s.replace("OUT == x + 6", "OUT == x + 7")
                                      .replace("TEST: [0] => 6", "TEST: [0] => 7")
                                      .replace("TEST: [7] => 13", "TEST: [7] => 14")
                                      .replace("TEST: [100] => 106", "TEST: [100] => 107")))
        result, rc = proj3.publish(l12 / "package.json")
        self.assertEqual(rc, 0, result)
        man3 = {"schema": ws.SCHEMA_WORKSPACE,
                "roots": [{"name": "venda", "version": "1.2.0"},
                          {"name": "lote", "version": "1.2.0"}],
                "policy_sha256": proj3.policy_sha}
        mpath3 = Path(proj3.base) / "manifest-120.json"
        _write_json(mpath3, man3)
        lock_path3 = Path(proj3.base) / "workspace-120.lock.json"
        result, rc = ws.op_lock(proj3.wsroot, str(mpath3), proj3.registry, proj3.policy, str(lock_path3))
        self.assertEqual(rc, 0, result)
        lock3 = json.loads(lock_path3.read_text())
        cases3 = [
            {"target": "venda@1.2.0:checkout", "input": [0], "expected": 9, "kind": "reference"},
            {"target": "venda@1.2.0:checkout", "input": [7], "expected": 16, "kind": "regression"},
            {"target": "lote@1.2.0:row", "input": [0], "expected": 7, "kind": "reference"},
            {"target": "lote@1.2.0:row", "input": [7], "expected": 14, "kind": "regression"}]
        pp3, ap3, _p3 = _proposal_auth(
            proj3.wsroot, proj3.token, "contract_change", "upgrade_package",
            "base@1.0.0:inc5", ws.obj_sha256(lock3),
            ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"], cases3,
            {"old_version": "1.0.0", "new_version": "1.1.0"}, proj3.policy_sha, "upgbeyond")
        result, rc = ws.op_preview(proj3.wsroot, str(pp3), str(ap3), proj3.policy,
                                   str(Path(proj3.base) / "upgbeyond-plan.json"))
        self.assertEqual((rc, result["status"]), (1, "SCOPE_VIOLATION"))
        self.assertEqual(result["diagnostic"]["code"], "UPGRADE_DELTA_OUT_OF_SCOPE")

    def test_snapshot_evidence_completeness(self):
        proj = self._copy()
        snap_path = ws._Root(proj.wsroot).snapshots / proj.snapshot / "snapshot.json"
        snap = json.loads(snap_path.read_text())
        self.assertEqual(len(snap["edge_receipts"]), 3)
        tampered = dict(snap)
        tampered["edge_receipts"] = []
        snap_path.write_bytes(ws.canonical_bytes(tampered))
        for result, rc in (ws.op_graph(proj.wsroot, proj.snapshot),
                           ws.op_context(proj.wsroot, proj.snapshot, "base@1.0.0:inc5", 8000)):
            self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        before = snap_path.read_bytes()
        result, rc = ws.op_build(proj.wsroot, str(proj.lock_path), True, proj.policy)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        self.assertEqual(snap_path.read_bytes(), before)
        # Duplicated receipt is refused by graph as well.
        proj2 = self._copy()
        snap_path2 = ws._Root(proj2.wsroot).snapshots / proj2.snapshot / "snapshot.json"
        snap2 = json.loads(snap_path2.read_text())
        snap2["edge_receipts"] = snap2["edge_receipts"] + [snap2["edge_receipts"][0]]
        snap_path2.write_bytes(ws.canonical_bytes(snap2))
        result, rc = ws.op_graph(proj2.wsroot, proj2.snapshot)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"))

    def test_worker_external_deadline(self):
        proj = self._copy()
        root = ws._Root(proj.wsroot)
        pkgs = ws._resolve_closure(root, [(p["name"], p["version"]) for p in proj.lock["packages"]])
        linked = ws._link_program(pkgs)
        policy_obj, _sha = ws._load_policy(proj.policy)
        old_wall = ws.LIMITS["wall_timeout_s"]
        ws.LIMITS["wall_timeout_s"] = 0.2
        try:
            with self.assertRaises(ws.WorkspaceError) as cm:
                ws._verify_linked(linked, policy_obj)
        finally:
            ws.LIMITS["wall_timeout_s"] = old_wall
        self.assertEqual(cm.exception.status, "INCONCLUSIVE")
        self.assertEqual(cm.exception.code, "WORKER_TIMEOUT")

    def test_rollback_retry_after_interrupted_rollback(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _c = self._edit_proposal(proj, proj.token, affected, tag="retry")
        plan = str(Path(proj.base) / "retry-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"), result)
        snap2 = result["result"]["snapshot_sha256"]
        token2 = result["result"]["token"]
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, token2)
        self.assertEqual((rc, result["status"]), (0, "ROLLED_BACK"), result)
        token3 = result["result"]["token"]
        self.assertEqual(result["result"]["generation"], 3)
        # Interrupted rollback to snap2: failure before the pointer rename.
        orig_hook = ws._before_pointer_hook

        def _boom():
            raise OSError("injected pre-rename failure")

        ws._before_pointer_hook = _boom
        try:
            result, rc = ws.op_rollback(proj.wsroot, snap2, proj.policy, token3)
        finally:
            ws._before_pointer_hook = orig_hook
        self.assertEqual((rc, result["status"]), (4, "INFRA_ERROR"), result)
        cur = ws._Root(proj.wsroot).read_current()
        self.assertEqual((cur["generation"], cur["snapshot_sha256"]), (3, proj.snapshot))
        # A new authorized apply of the same edit converges to snap2 as G4:
        # the prepared record has no operation bytes to collide with.
        pp2, ap2, _c2 = self._edit_proposal(proj, token3, affected, tag="retry2")
        plan2 = str(Path(proj.base) / "retry2-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp2), str(ap2), proj.policy, plan2)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan2, str(ap2), proj.policy, token3)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"), result)
        self.assertEqual(result["result"]["generation"], 4)
        self.assertEqual(result["result"]["snapshot_sha256"], snap2)
        rec4 = json.loads((ws._Root(proj.wsroot).history / f"4-{snap2}.json").read_text())
        self.assertNotIn("operation", rec4)
        # Failure while writing the candidate record (staging): pointer intact,
        # no final record left behind, retry succeeds.
        pp3, ap3, _c3 = self._edit_proposal(
            proj, result["result"]["token"], affected, tag="recfail",
            body_lines=["%u = ADD [x, 3]", "%r = ADD [%u, 2]"])
        plan3 = str(Path(proj.base) / "recfail-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp3), str(ap3), proj.policy, plan3)
        self.assertEqual(rc, 0, result)
        cur_before = ws._Root(proj.wsroot).current_path.read_bytes()
        orig_write = ws._write_bytes_sync

        def _flaky_write(path, data):
            if ".staging-" in str(path) and "history" in str(path):
                raise OSError("injected record write failure")
            return orig_write(path, data)

        token4 = f"4:{snap2}"
        ws._write_bytes_sync = _flaky_write
        try:
            result, rc = ws.op_apply(proj.wsroot, plan3, str(ap3), proj.policy, token4)
        finally:
            ws._write_bytes_sync = orig_write
        self.assertEqual((rc, result["status"]), (4, "INFRA_ERROR"), result)
        self.assertEqual(ws._Root(proj.wsroot).current_path.read_bytes(), cur_before)
        self.assertEqual(list(ws._Root(proj.wsroot).history.glob("5-*.json")), [])
        result, rc = ws.op_apply(proj.wsroot, plan3, str(ap3), proj.policy, token4)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"), result)
        self.assertEqual(result["result"]["generation"], 5)

    def test_legacy_history_conversion_and_incomplete(self):
        # Complete legacy chain (history.json gen1..2, no record files) converts.
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _c = self._edit_proposal(proj, proj.token, affected, tag="legacy")
        plan = str(Path(proj.base) / "legacy-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual(rc, 0, result)
        snap2 = result["result"]["snapshot_sha256"]
        token2 = result["result"]["token"]
        root = ws._Root(proj.wsroot)
        for f in root.history.glob("*.json"):
            f.unlink()
        entries = [{"generation": 1, "snapshot_sha256": proj.snapshot,
                    "previous_snapshot_sha256": None, "operation": "apply"},
                   {"generation": 2, "snapshot_sha256": snap2,
                    "previous_snapshot_sha256": proj.snapshot, "operation": "apply"}]
        root.history_path.write_bytes(ws.canonical_bytes(
            {"schema": "axiom.workspace.history.v1", "entries": entries}))
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, token2)
        self.assertEqual((rc, result["status"]), (0, "ROLLED_BACK"), result)
        self.assertTrue((root.history / f"1-{proj.snapshot}.json").is_file())
        self.assertTrue((root.history / f"2-{snap2}.json").is_file())
        # Incomplete legacy: pointer at G3, history.json proves only G1.
        proj2 = self._copy()
        proj2.bootstrap()
        pp2, ap2, _c2 = self._edit_proposal(proj2, proj2.token, affected, tag="legacy2")
        plan2 = str(Path(proj2.base) / "legacy2-plan.json")
        result, rc = ws.op_preview(proj2.wsroot, str(pp2), str(ap2), proj2.policy, plan2)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj2.wsroot, plan2, str(ap2), proj2.policy, proj2.token)
        self.assertEqual(rc, 0, result)
        snap2b = result["result"]["snapshot_sha256"]
        token2b = result["result"]["token"]
        result, rc = ws.op_rollback(proj2.wsroot, proj2.snapshot, proj2.policy, token2b)
        self.assertEqual(rc, 0, result)
        token3b = result["result"]["token"]
        root2 = ws._Root(proj2.wsroot)
        for f in root2.history.glob("3-*.json"):
            f.unlink()
        for f in root2.history.glob("2-*.json"):
            f.unlink()
        root2.history_path.write_bytes(ws.canonical_bytes(
            {"schema": "axiom.workspace.history.v1",
             "entries": [{"generation": 1, "snapshot_sha256": proj2.snapshot,
                          "previous_snapshot_sha256": None, "operation": "apply"}]}))
        cur_before = root2.current_path.read_bytes()
        result, rc = ws.op_rollback(proj2.wsroot, snap2b, proj2.policy, token3b)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        self.assertEqual(result["diagnostic"]["code"], "HISTORY_INCOMPLETE")
        self.assertEqual(root2.current_path.read_bytes(), cur_before)

    def test_aggregate_deadline_slices(self):
        proj = self._copy()
        lock_path, _lock2, l2sha = self._publish_upgraded_set(proj)
        proj.bootstrap()
        cases = [
            {"target": "venda@1.1.0:checkout", "input": [0], "expected": 8, "kind": "reference"},
            {"target": "venda@1.1.0:checkout", "input": [7], "expected": 15, "kind": "regression"},
            {"target": "lote@1.1.0:row", "input": [0], "expected": 6, "kind": "reference"},
            {"target": "lote@1.1.0:row", "input": [7], "expected": 13, "kind": "regression"}]
        pp, ap, _prop = _proposal_auth(
            proj.wsroot, proj.token, "contract_change", "upgrade_package",
            "base@1.0.0:inc5", l2sha, ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"],
            cases, {"old_version": "1.0.0", "new_version": "1.1.0"}, proj.policy_sha, "dl")
        fake_now = [1000.0]
        orig_mono = ws._MONOTONIC
        orig_run = ws._run_worker_envelope
        seen = []

        def _recording(env):
            if env.get("kind") == "compat":
                fake_now[0] = 1007.0
            elif env.get("kind") == "verify":
                fake_now[0] = 1011.0
            seen.append((env.get("kind"), ws._deadline_remaining()))
            return orig_run(env)

        ws._MONOTONIC = lambda: fake_now[0]
        ws._run_worker_envelope = _recording
        try:
            result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy,
                                       str(Path(proj.base) / "dl-plan.json"))
        finally:
            ws._MONOTONIC = orig_mono
            ws._run_worker_envelope = orig_run
        self.assertEqual((rc, result["status"]), (4, "INCONCLUSIVE"), result)
        self.assertEqual(result["diagnostic"]["code"], "WORKER_TIMEOUT")
        self.assertEqual(seen[0][0], "compat")
        self.assertEqual(seen[0][1], 3.0)
        self.assertEqual(seen[1][0], "verify")
        self.assertLess(seen[1][1], 0)
        self.assertFalse(Path(proj.base, "dl-plan.json").exists())

    def test_worker_response_digest_binding(self):
        proj = self._copy()
        root = ws._Root(proj.wsroot)
        pkgs = ws._resolve_closure(root, [(p["name"], p["version"]) for p in proj.lock["packages"]])
        linked = ws._link_program(pkgs)
        policy_obj, _sha = ws._load_policy(proj.policy)
        orig_run = ws._run_worker_envelope

        def _forged(env):
            return {"schema": "axiom.workspace.worker.v1", "kind": "verify", "ok": True,
                    "request_sha256": "0" * 64, "results": {}, "solver_calls": [],
                    "call_records": []}

        ws._run_worker_envelope = _forged
        try:
            with self.assertRaises(ws.WorkspaceError) as cm:
                ws._verify_linked(linked, policy_obj)
        finally:
            ws._run_worker_envelope = orig_run
        self.assertEqual(cm.exception.status, "INFRA_ERROR")
        self.assertEqual(cm.exception.code, "WORKER_RESPONSE_INVALID")

    def test_lock_immutable_admission(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _c = self._edit_proposal(proj, proj.token, affected, tag="lockimm")
        plan = str(Path(proj.base) / "lockimm-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        cand_sha = json.loads(Path(plan).read_text())["candidate_lock_sha256"]
        lock_path = ws._Root(proj.wsroot).locks / f"{cand_sha}.json"
        good = lock_path.read_bytes()
        cur_before = ws._Root(proj.wsroot).current_path.read_bytes()
        # Truncated candidate lock at the addressed cache entry: apply refuses
        # and preserves both the lock bytes and the pointer.
        lock_path.write_bytes(good[:20])
        truncated = lock_path.read_bytes()
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        self.assertEqual(lock_path.read_bytes(), truncated)
        self.assertEqual(ws._Root(proj.wsroot).current_path.read_bytes(), cur_before)
        # A different valid lock at the same address also refuses, preserved.
        lock_path.write_bytes(Path(proj.lock_path).read_bytes())
        divergent = lock_path.read_bytes()
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        self.assertEqual(lock_path.read_bytes(), divergent)
        self.assertEqual(ws._Root(proj.wsroot).current_path.read_bytes(), cur_before)
        # Identical bytes are idempotent: restore and apply succeeds.
        lock_path.write_bytes(good)
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual((rc, result["status"]), (0, "APPLIED"), result)

    def test_history_missing_refuses_advance(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _c = self._edit_proposal(proj, proj.token, affected, tag="histmiss")
        plan = str(Path(proj.base) / "histmiss-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual(rc, 0, result)
        snap2 = result["result"]["snapshot_sha256"]
        token2 = result["result"]["token"]
        result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, token2)
        self.assertEqual(rc, 0, result)
        token3 = result["result"]["token"]
        # Partial restore: pointer and snapshots intact, no history evidence.
        root = ws._Root(proj.wsroot)
        for f in root.history.glob("*.json"):
            f.unlink()
        if root.history_path.exists():
            root.history_path.unlink()
        cur_before = root.current_path.read_bytes()
        result, rc = ws.op_rollback(proj.wsroot, snap2, proj.policy, token3)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        self.assertEqual(result["diagnostic"]["code"], "HISTORY_INCOMPLETE")
        self.assertEqual(root.current_path.read_bytes(), cur_before)
        # An authorized apply from G3 also refuses before advancing.
        pp2, ap2, _c2 = self._edit_proposal(proj, token3, affected, tag="histmiss2")
        plan2 = str(Path(proj.base) / "histmiss2-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp2), str(ap2), proj.policy, plan2)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan2, str(ap2), proj.policy, token3)
        self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
        self.assertEqual(result["diagnostic"]["code"], "HISTORY_INCOMPLETE")
        self.assertEqual(root.current_path.read_bytes(), cur_before)

    def test_noop_repair_refused_in_flow(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _c = self._edit_proposal(
            proj, proj.token, affected, tag="noop",
            body_lines=["%r = ADD [x, 5]"], ret="%r")
        plan = Path(proj.base) / "noop-plan.json"
        cur_before = ws._Root(proj.wsroot).current_path.read_bytes()
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, str(plan))
        self.assertEqual((rc, result["status"]), (1, "SCOPE_VIOLATION"), result)
        self.assertEqual(result["diagnostic"]["code"], "NO_OP_REPAIR")
        self.assertEqual(result["result"]["changed_fields"], [])
        self.assertFalse(plan.exists())
        self.assertEqual(ws._Root(proj.wsroot).current_path.read_bytes(), cur_before)

    def test_lock_immutable_race_and_fault(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest import mock as _mock
        race_dir = Path(self._tmp.name) / "locks-race"
        race_dir.mkdir(parents=True, exist_ok=True)
        # Two writers, divergent payloads, one address: exactly one wins,
        # the loser refuses and the winner's bytes are preserved.
        race_path = race_dir / "deadbeef.json"
        payloads = [b'{"writer": "A"}\n', b'{"writer": "B"}\n']

        def _store(payload):
            try:
                ws._store_immutable_bytes(race_path, payload, "LOCK_BYTES_DIVERGED")
                return ("ok", payload)
            except ws.WorkspaceError as exc:
                return ("err", payload, exc.status, exc.code)

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(_store, payloads))
        oks = [o for o in outcomes if o[0] == "ok"]
        errs = [o for o in outcomes if o[0] == "err"]
        self.assertEqual(len(oks), 1, outcomes)
        self.assertEqual(len(errs), 1, outcomes)
        self.assertEqual((errs[0][2], errs[0][3]),
                         ("IDENTITY_MISMATCH", "LOCK_BYTES_DIVERGED"))
        self.assertEqual(race_path.read_bytes(), oks[0][1])
        # Two writers, identical payloads: both succeed idempotently.
        same_path = race_dir / "cafebabe.json"
        same = b'{"writer": "same"}\n'
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _p: ws._store_immutable_bytes(same_path, _p), [same, same]))
        self.assertEqual(same_path.read_bytes(), same)
        self.assertEqual(list(race_dir.glob(".staging-*")), [])
        # Injected failure before install: no final bytes, no staging left.
        fault_path = race_dir / "feedface.json"
        with _mock.patch.object(ws.os, "link", side_effect=OSError("injected link fault")):
            with self.assertRaises(ws.WorkspaceError) as cm:
                ws._store_immutable_bytes(fault_path, b"{}\n", "LOCK_BYTES_DIVERGED")
        self.assertEqual(cm.exception.status, "INFRA_ERROR")
        self.assertFalse(fault_path.exists())
        self.assertEqual(list(race_dir.glob(".staging-*")), [])

    def test_history_record_fsync_retry(self):
        proj = self._copy()
        proj.bootstrap()
        affected = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _c = self._edit_proposal(proj, proj.token, affected, tag="histfsync")
        plan = str(Path(proj.base) / "histfsync-plan.json")
        result, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, result)
        result, rc = ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)
        self.assertEqual(rc, 0, result)
        token2 = result["result"]["token"]
        root = ws._Root(proj.wsroot)
        cur_before = root.current_path.read_bytes()
        sync = ws._fsync_dir
        history_record = root.history / f"3-{proj.snapshot}.json"

        def fail_history(path):
            if path == root.history:
                raise ws.WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                                        "injected history directory sync failure")
            sync(path)

        with mock.patch.object(ws, "_fsync_dir", fail_history):
            for attempt in (1, 2):
                with self.subTest(attempt=attempt):
                    result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, token2)
                    self.assertEqual((rc, result["status"]), (4, "INFRA_ERROR"), result)
                    self.assertEqual(result["diagnostic"]["code"], "PERSISTENCE_FAILED")
                    self.assertEqual(root.current_path.read_bytes(), cur_before)
                    self.assertTrue(history_record.is_file())

        events = []

        def record_sync(path):
            sync(path)
            events.append(path)

        with (mock.patch.object(ws, "_fsync_dir", record_sync),
              mock.patch.object(ws, "_before_pointer_hook", lambda: events.append("rename"))):
            result, rc = ws.op_rollback(proj.wsroot, proj.snapshot, proj.policy, token2)
        self.assertEqual((rc, result["status"]), (0, "ROLLED_BACK"), result)
        self.assertEqual(result["result"]["generation"], 3)
        self.assertLess(events.index(root.history), events.index("rename"))
        self.assertLess(events.index("rename"), events.index(root.root))

    def test_candidate_artifact_retry_checks_persisted_components(self):
        proj = self._copy()
        proj.bootstrap()
        callers = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _ = self._edit_proposal(proj, proj.token, callers, tag="artifact-retry")
        plan = str(proj.base / "artifact-retry-plan.json")
        preview, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, preview)
        root = ws._Root(proj.wsroot)
        pointer = root.current_path.read_bytes()
        active = root.snapshots / proj.snapshot / "snapshot.json"
        active_lock = root.locks / f"{proj.lock_sha}.json"
        before = (pointer, active.read_bytes(), active_lock.read_bytes())
        candidate_lock = ws._load_lock_from_cache(root, preview["result"]["candidate_lock_sha256"])
        binding = next(p for p in candidate_lock["packages"] if p["name"] == "base")
        artifact = root.artifacts / binding["artifact_sha256"]
        candidate = preview["result"]["candidate_snapshot_sha256"]

        def apply():
            return ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)

        with mock.patch.object(ws, "_before_pointer_hook", side_effect=OSError("injected rename interruption")) as hook:
            result, rc = apply()
        self.assertEqual((rc, result["diagnostic"]["code"]), (4, "PERSISTENCE_FAILED"), result)
        hook.assert_called_once()
        metadata = (artifact / "meta.json").read_bytes()
        for relative, replacement, expected_code in (
            ("sources/inc5.ax", None, "CANDIDATE_ARTIFACT_INCOMPLETE"),
            ("artifact.bin", None, "CANDIDATE_ARTIFACT_INCOMPLETE"),
            ("sources/inc5.ax", b"divergent source", "CANDIDATE_ARTIFACT_DIVERGED"),
        ):
            with self.subTest(component=relative, code=expected_code):
                component = artifact / relative
                original = component.read_bytes()
                if replacement is None:
                    component.unlink()
                else:
                    component.write_bytes(replacement)
                try:
                    result, rc = apply()
                    self.assertEqual((rc, result["status"]), (1, "IDENTITY_MISMATCH"), result)
                    self.assertEqual(result["diagnostic"]["code"], expected_code)
                    self.assertEqual(component.read_bytes() if component.exists() else None, replacement)
                    self.assertEqual((artifact / "meta.json").read_bytes(), metadata)
                    self.assertEqual((root.current_path.read_bytes(), active.read_bytes(),
                                      active_lock.read_bytes()), before)
                    graph, graph_rc = ws.op_graph(proj.wsroot, proj.snapshot)
                    self.assertEqual((graph_rc, graph["status"]), (0, "GRAPH_READY"), graph)
                finally:
                    component.write_bytes(original)

        result, rc = apply()
        self.assertEqual((rc, result["status"]), (0, "APPLIED"), result)
        self.assertEqual(result["result"]["snapshot_sha256"], candidate)
        for command, args, expected in (
            ("graph", [], "GRAPH_READY"),
            ("context", ["--target", "base@1.0.0:inc5", "--budget-tokens", "12000"], "CONTEXT_READY"),
        ):
            observed = subprocess.run(
                [sys.executable, "-m", "axiomc.cli", "pkg", "workspace", "--root", proj.wsroot,
                 command, "--snapshot", candidate, *args, "--json"],
                cwd=ROOT, capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
            self.assertEqual(json.loads(observed.stdout)["status"], expected)

    def test_candidate_artifact_fsyncs_nested_sources_on_install_and_retry(self):
        folder = Path(self._tmp.name) / "nested-artifact"
        nested_package = _variant_pkg("base", folder / "base")
        manifest_path = nested_package / "package.json"
        manifest = json.loads(manifest_path.read_bytes())
        source_path = "lib/core/inc5.ax"
        nested_path = nested_package / source_path
        nested_path.parent.mkdir(parents=True)
        (nested_package / manifest["sources"][0]).rename(nested_path)
        manifest["sources"] = [source_path]
        _write_json(manifest_path, manifest)
        proj = _Project(folder / "project")
        proj.publish_canonical(base_manifest=manifest_path)
        proj.bootstrap()
        callers = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _ = self._edit_proposal(proj, proj.token, callers, tag="nested")
        plan = str(proj.base / "nested-plan.json")
        preview, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual(rc, 0, preview)
        root = ws._Root(proj.wsroot)
        lock = ws._load_lock_from_cache(root, preview["result"]["candidate_lock_sha256"])
        binding = next(p for p in lock["packages"] if p["name"] == "base")
        artifact = root.artifacts / binding["artifact_sha256"]
        pointer = root.current_path.read_bytes()
        sync = ws._fsync_dir
        expected = ["sources/lib/core", "sources/lib", "sources", ".", "rename"]

        def apply():
            return ws.op_apply(proj.wsroot, plan, str(ap), proj.policy, proj.token)

        def relative_directory(path):
            parts = path.relative_to(root.root).parts
            if len(parts) >= 2 and parts[0] == "artifacts":
                if parts[1].startswith(".staging-") or parts[1] == artifact.name:
                    return Path(*parts[2:]).as_posix()
            return None

        def fail_nested_sync(path):
            if relative_directory(path) == "sources/lib/core":
                raise ws.WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                                        "injected nested directory sync failure")
            sync(path)

        with mock.patch.object(ws, "_fsync_dir", fail_nested_sync):
            failure, rc = apply()
        self.assertEqual((rc, failure["diagnostic"]["code"]), (4, "PERSISTENCE_FAILED"), failure)
        self.assertFalse(artifact.exists())
        self.assertEqual(list(root.artifacts.glob(".staging-*")), [])
        self.assertEqual(root.current_path.read_bytes(), pointer)

        events = []

        def trace_sync(path):
            sync(path)
            relative = relative_directory(path)
            if relative is not None:
                events.append(relative)

        def interrupt_after_sync():
            events.append("rename")
            raise OSError("injected pointer rename interruption")

        with (mock.patch.object(ws, "_fsync_dir", trace_sync),
              mock.patch.object(ws, "_before_pointer_hook", interrupt_after_sync)):
            failure, rc = apply()
        self.assertEqual((rc, failure["diagnostic"]["code"]), (4, "PERSISTENCE_FAILED"), failure)
        self.assertEqual(events, expected)
        self.assertTrue((artifact / "sources" / source_path).is_file())
        self.assertEqual(root.current_path.read_bytes(), pointer)

        events.clear()
        with (mock.patch.object(ws, "_fsync_dir", trace_sync),
              mock.patch.object(ws, "_before_pointer_hook", lambda: events.append("rename"))):
            result, rc = apply()
        self.assertEqual((rc, result["status"]), (0, "APPLIED"), result)
        self.assertEqual(events, expected)

    def test_lock_retry_syncs_an_already_installed_entry(self):
        proj = self._copy()
        proj.bootstrap()
        callers = ["lote@1.0.0:row", "tarifa@1.0.0:quote", "venda@1.0.0:checkout"]
        pp, ap, _ = self._edit_proposal(proj, proj.token, callers, tag="lock-sync")
        plan = str(proj.base / "lock-sync-plan.json")
        root = ws._Root(proj.wsroot)
        pointer = root.current_path.read_bytes()
        sync = ws._fsync_dir
        def fail_lock_sync(path):
            if path == root.locks:
                raise ws.WorkspaceError("INFRA_ERROR", "PERSISTENCE_FAILED",
                                        "injected lock directory sync failure")
            sync(path)

        with mock.patch.object(ws, "_fsync_dir", fail_lock_sync):
            failure, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual((rc, failure["diagnostic"]["code"]), (4, "PERSISTENCE_FAILED"), failure)
        self.assertFalse(Path(plan).exists())
        lock_sha = json.loads(pp.read_bytes())["candidate_lock_sha256"]
        lock = root.locks / f"{lock_sha}.json"
        lock_before = lock.read_bytes()
        with mock.patch.object(ws, "_fsync_dir", wraps=sync) as traced:
            preview, rc = ws.op_preview(proj.wsroot, str(pp), str(ap), proj.policy, plan)
        self.assertEqual((rc, preview["status"]), (0, "PREVIEW_ACCEPTED"), preview)
        traced.assert_any_call(root.locks)
        self.assertEqual(lock.read_bytes(), lock_before)
        self.assertEqual(root.current_path.read_bytes(), pointer)

    def test_cold_prep_refusals_preserve_destination(self):
        import importlib.util as _ilu
        from unittest import mock as _mock
        _spec = _ilu.spec_from_file_location("f40prep", str(ROOT / "scripts" / "prepare_f40_cold_session.py"))
        _prep = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_prep)
        base = Path(self._tmp.name) / "prep-refusals"
        base.mkdir(parents=True, exist_ok=True)
        # Non-empty destination: explicit refusal, contents preserved.
        occupied = base / "occupied"
        occupied.mkdir()
        (occupied / "sentinel.txt").write_bytes(b"keep-me\n")
        with self.assertRaises(SystemExit):
            _prep.prepare(occupied)
        self.assertEqual((occupied / "sentinel.txt").read_bytes(), b"keep-me\n")
        self.assertEqual(list(base.glob(".f40-cold-staging-*")), [])
        # Failed diagnostic (rc 0 / not REFUTED): nothing is published and
        # only this invocation's staging is cleaned up.
        def _fake_run(*args, **kwargs):
            return subprocess.CompletedProcess(
                args[0] if args else [], 0,
                stdout=json.dumps({"status": "VERIFIED"}), stderr="")

        diag_dest = base / "diag-fail"
        with _mock.patch.object(_prep.subprocess, "run", _fake_run):
            with self.assertRaises(SystemExit):
                _prep.prepare(diag_dest)
        self.assertFalse(diag_dest.exists())
        self.assertEqual(list(base.glob(".f40-cold-staging-*")), [])
        self.assertEqual((occupied / "sentinel.txt").read_bytes(), b"keep-me\n")

    def test_cli_smoke(self):
        proj = self._copy()
        out = subprocess.run(
            [sys.executable, "-m", "axiomc.cli", "pkg", "workspace", "--root", proj.wsroot,
             "graph", "--snapshot", proj.snapshot, "--json"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["status"], "GRAPH_READY")
        # Legacy pkg surface is preserved.
        out = subprocess.run(
            [sys.executable, "-m", "axiomc.cli", "pkg", "list", "--registry", proj.registry, "--json"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("packages", json.loads(out.stdout))


if __name__ == "__main__":
    unittest.main()
