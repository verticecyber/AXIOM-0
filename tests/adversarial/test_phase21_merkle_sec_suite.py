"""Phase 21 (AX-MERKLE-SEC) adversarial suite: L0v3 decoder hardening,
transitive/cap-bound program hashes, signed registry trust store,
private v3 cache, graph root/proof-cache completeness (P1-09/P1-10/P1-14
plus v5.3 increments). The frozen P0 matrix lives in
tests/adversarial/test_p0_regression_matrix.py."""
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.ast_nodes import Instruction, NodeDecl, SpecBlock
from axiomc.graph_workspace import AxiomGraphWorkspace
from axiomc.ir import (
    L0_V2_MAGIC,
    L0_V3_MAGIC,
    LegacyFormatUnsupportedError,
    _body_enc,
    _budget_enc,
    _params_enc,
    _spec_enc,
    _str_enc,
    _str_list_enc,
    _uvar_enc,
    compute_fill_merkle_hash,
    compute_node_merkle_hash,
    compute_program_hashes_v3,
    decode_l0_binary,
    decode_l0_v3_binary,
    encode_l0_binary,
    encode_l0_v2_binary,
    encode_l0_v3_binary,
)
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache, compute_program_merkle_key
from axiomc.registry import AxiomMerkleRegistry, RegistryIntegrityError, RegistryVerificationError, compute_package_id
from axiomc.trust_store import load_trust_store

SIMPLE_SRC = (
    "!AXIOM v0.1 @core\n"
    "@node #n\n"
    "  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms, Calls<=1]\n"
    "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n"
    "  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
)


def _framed(payload: bytes) -> bytes:
    return L0_V3_MAGIC + struct.pack(">I", len(payload)) + hashlib.sha256(payload).digest() + payload


class TestPhase21MerkleSec(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="axiom_p21_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _crafted_node_blob(self, *, tier_byte=0, domain_byte=0, body_bytes=None):
        node = NodeDecl(
            name="#n",
            inputs=[("x", "Int64")],
            out_type="Int64",
            caps=[],
            budget={},
            spec=SpecBlock(post=["OUT >= 0"]),
            body=[Instruction(reg="%0", op="ADD", args="[x, 1]")],
            ret_expr="%0",
        )
        p = bytearray([1, 0])
        for _ in range(6):
            p.extend(_uvar_enc(0))
        p.extend(_uvar_enc(1))
        p.extend(bytes.fromhex(compute_node_merkle_hash(node)[4:]))
        p.extend(_str_enc("#n"))
        p.extend(_params_enc([("x", "Int64")]))
        p.extend(_str_enc("Int64"))
        p.extend(_str_list_enc([]))
        p.extend(_budget_enc({}))
        p.extend([domain_byte, tier_byte])
        p.extend(_spec_enc(node.spec))
        p.extend(_body_enc(node.body, "%0") if body_bytes is None else body_bytes)
        p.extend(_uvar_enc(0))
        p.extend(_uvar_enc(0))
        return _framed(bytes(p))

    # ---- P1-09: hardened L0v3 decoder, legacy rejection -------------------
    def test_decoder_rejects_legacy_ax0x01_and_ax0x02_artifacts(self):
        prog = parse_l1(SIMPLE_SRC)
        # Encoders for legacy formats are retired fail-closed.
        with self.assertRaises(LegacyFormatUnsupportedError):
            encode_l0_binary(prog)
        with self.assertRaises(LegacyFormatUnsupportedError):
            encode_l0_v2_binary(prog)
        # Hand-framed AX0x01 (L1 payload) and AX0x02 (v3 payload, old magic).
        l1_payload = SIMPLE_SRC.encode("utf-8")
        v1_blob = bytes([65, 88, 48, 1]) + struct.pack(">I", len(l1_payload)) + hashlib.sha256(l1_payload).digest() + l1_payload
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_binary(v1_blob)
        v2_blob = bytearray(encode_l0_v3_binary(prog))
        v2_blob[3] = 2
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_binary(bytes(v2_blob))
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(bytes(v2_blob))
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(encode_l0_v3_binary(prog).replace(L0_V3_MAGIC, L0_V2_MAGIC, 1))

    def test_decoder_rejects_unknown_profile_tier_domain_and_abi_ids(self):
        # Unknown profile id (255) must not be laundered to @core.
        payload = bytearray(encode_l0_v3_binary(parse_l1(SIMPLE_SRC))[40:])
        payload[1] = 255
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(_framed(bytes(payload)))
        # Unknown tier / domain ids on a crafted node.
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(self._crafted_node_blob(tier_byte=99))
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(self._crafted_node_blob(domain_byte=99))
        # Unknown ABI id (99) on a crafted extern section.
        p = bytearray([1, 0])
        p.extend(_uvar_enc(0))  # imports
        p.extend(_uvar_enc(0))  # types
        p.extend(_uvar_enc(0))  # caps
        p.extend(_uvar_enc(1))  # externs
        p.extend(_str_enc("#ext"))
        p.extend(_str_enc("#C1"))
        p.extend(_str_enc("Read"))
        p.append(99)
        p.extend(_str_enc("ax_read"))
        p.extend(_params_enc([]))
        p.extend(_str_enc("Int64<Origin:External>"))
        p.extend(_budget_enc({}))
        for _ in range(4):
            p.extend(_uvar_enc(0))
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(_framed(bytes(p)))

    def test_decoder_rejects_trailing_garbage_truncation_and_unknown_opcode(self):
        blob = encode_l0_v3_binary(parse_l1(SIMPLE_SRC))
        with self.assertRaises(ValueError):
            decode_l0_binary(blob + b"X")
        with self.assertRaises(ValueError):
            decode_l0_binary(blob[: len(blob) // 2])
        tampered = bytearray(blob)
        tampered[-1] ^= 0x01
        with self.assertRaises(ValueError):
            decode_l0_binary(bytes(tampered))
        bad_body = (
            _uvar_enc(1) + bytes([0]) + _uvar_enc(0)
            + struct.pack(">H", 0xFFFF) + _str_enc("[]") + _str_enc("%0")
        )
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(self._crafted_node_blob(body_bytes=bad_body))

    def test_decoder_varint_continuation_fails_fast_bounded(self):
        payload = bytearray([1, 0]) + b"\xff" * 400
        blob = _framed(bytes(payload))
        t0 = time.perf_counter()
        with self.assertRaises(LegacyFormatUnsupportedError):
            decode_l0_v3_binary(blob)
        self.assertLess(time.perf_counter() - t0, 2.0)

    # ---- P1-14 + v5.3(c): published digest width, Latency exclusion -------
    def test_published_digest_formats_are_128bit_and_distinct(self):
        prog = parse_l1(SIMPLE_SRC)
        intrinsic = compute_node_merkle_hash(prog.nodes[0])
        self.assertRegex(intrinsic, r"^#h3_[0-9a-f]{32}$")
        self.assertRegex(compute_program_hashes_v3(prog)["#n"], r"^#h3_[0-9a-f]{32}$")
        self.assertRegex(compute_package_id(encode_l0_v3_binary(prog)), r"^#pkg3_[0-9a-f]{32}$")
        self.assertRegex(compute_program_merkle_key(prog), r"^ax3_[0-9a-f]{32}$")
        hashes = set()
        for k in range(200):
            src = SIMPLE_SRC.replace("ADD [x, 1]", f"ADD [x, {k + 1}]")
            hashes.add(compute_node_merkle_hash(parse_l1(src).nodes[0]))
        self.assertEqual(len(hashes), 200)

    def test_latency_budget_never_enters_hashes(self):
        base = parse_l1(SIMPLE_SRC)
        slow = parse_l1(SIMPLE_SRC.replace("Latency<=2ms", "Latency<=999ms"))
        self.assertEqual(
            compute_node_merkle_hash(base.nodes[0]),
            compute_node_merkle_hash(slow.nodes[0]),
        )
        self.assertEqual(compute_program_merkle_key(base), compute_program_merkle_key(slow))
        more_calls = parse_l1(SIMPLE_SRC.replace("Calls<=1", "Calls<=2"))
        self.assertNotEqual(
            compute_node_merkle_hash(base.nodes[0]),
            compute_node_merkle_hash(more_calls.nodes[0]),
        )

    # ---- v5.3(b): fill hash binds the full hole contract -------------------
    def test_fill_hash_binds_full_hole_contract(self):
        from axiomc.ast_nodes import FillDecl, HoleDecl, SpecBlock as _SB

        def _fill_with(post):
            hole = HoleDecl(
                name="#h", inputs=[("x", "Int64")], out_type="Int64",
                spec=_SB(pre=["x >= 0"], post=post),
            )
            fl = FillDecl(
                hole_name="#h", agent_meta="agent-a",
                body=[Instruction(reg="%0", op="ADD", args="[x, 1]")], ret_expr="%0",
            )
            return compute_fill_merkle_hash(hole, fl)

        self.assertNotEqual(_fill_with(["OUT >= 0"]), _fill_with(["OUT >= 100"]))
        self.assertRegex(_fill_with(["OUT >= 0"]), r"^#f3_[0-9a-f]{32}$")

    def test_program_hash_binds_cap_definition_and_transitive_callees(self):
        cap_src = (
            "!AXIOM v0.1 @core\n@cap #V\n  ALLOW: [Safe]\n  DENY: []\n"
            "@node #fn\n  IN: [x: Int64, v: @cap#V]\n  OUT: Int64\n  CAPS: [#V]\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n  BODY:\n    %0 = CALL v.Safe [x]\n    RET %0\n"
        )
        widened = cap_src.replace("ALLOW: [Safe]", "ALLOW: [Safe, ExportRawKeys]")
        h_base = compute_program_hashes_v3(parse_l1(cap_src))["#fn"]
        h_wide = compute_program_hashes_v3(parse_l1(widened))["#fn"]
        self.assertNotEqual(h_base, h_wide)
        # Two-hop transitivity: changing the leaf body changes the root hash.
        chain = (
            "!AXIOM v0.1 @core\n"
            "@node #leaf\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
            "@node #mid\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000\n  BODY:\n    %0 = CALL #leaf [x]\n    RET %0\n"
            "@node #top\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000\n  BODY:\n    %0 = CALL #mid [x]\n    RET %0\n"
        )
        h_top = compute_program_hashes_v3(parse_l1(chain))["#top"]
        h_top2 = compute_program_hashes_v3(parse_l1(chain.replace("ADD [x, 1]", "ADD [x, 2]")))["#top"]
        self.assertNotEqual(h_top, h_top2)

    # ---- P1-10: graph root completeness + proof-cache invalidation --------
    def test_graph_root_binds_cap_extern_symbol_and_infer_prompt(self):
        src = (
            "!AXIOM v0.1 @core\n"
            "@cap #V\n  ALLOW: [Safe]\n  DENY: []\n"
            "@extern #ext_read\n  CAP: #V\n  OP: Read\n  ABI: C\n  SYMBOL: \"ax_read\"\n"
            "  IN: [x: Int64]\n  OUT: Int64<Origin:External>\n  BUDGET: []\n"
            "@infer #risk\n  IN: [x: Int64]\n  OUT: Int64<Origin:Model, Conf>=0.50>\n"
            "  MODEL: Capability[Score]\n  BUDGET: []\n  PROMPT: \"score the risk\"\n"
            "  VERIFY: OUT >= 0\n  FALLBACK: Return(0)\n"
            "@node #main\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n"
            "  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        )
        ws = AxiomGraphWorkspace("ws-p21-root")
        ws.load_program(src)
        root0 = ws.compute_graph_merkle_root()

        ws.caps["#V"].allow.append("ExportRawKeys")
        self.assertNotEqual(root0, ws.compute_graph_merkle_root())

        ws.caps["#V"].allow.remove("ExportRawKeys")
        self.assertEqual(root0, ws.compute_graph_merkle_root())

        ws.externs["#ext_read"].symbol = "ax_other"
        self.assertNotEqual(root0, ws.compute_graph_merkle_root())

        ws.externs["#ext_read"].symbol = "ax_read"
        ws.infers["#risk"].prompt = "score something else"
        self.assertNotEqual(root0, ws.compute_graph_merkle_root())

    def test_graph_proof_cache_invalidated_by_callee_body_change(self):
        src = (
            "!AXIOM v0.1 @core\n"
            "@node #helper\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n"
            "  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
            "@node #caller\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n"
            "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n"
            "  BODY:\n    %0 = CALL #helper [x]\n    RET %0\n"
        )
        ws = AxiomGraphWorkspace("ws-p21-cache")
        opened = ws.load_program(src)
        self.assertEqual(opened["status"], "OPEN_PROVED")
        self.assertIn("#caller", ws._proof_cache)
        # Same contract, different callee body: the caller's cached proof
        # must not survive (transitive program hash changed).
        ws.nodes["#helper"].body[0].args = "[x, 2]"
        ok, err, reverified = ws._verify_node_set(["#caller"])
        self.assertTrue(ok, err)
        self.assertIn("#caller", reverified)

    # ---- Signed registry: trust roots, tamper, revocation ------------------
    def _keypair(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        priv = Ed25519PrivateKey.generate()
        pub_b64 = base64.b64encode(
            priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        ).decode("ascii")
        return priv, pub_b64

    def _write_trust(self, reg_dir, did, pub_b64, revoked=False):
        os.makedirs(reg_dir, exist_ok=True)
        roots = {"roots": [{
            "did": did, "public_key": pub_b64, "roles": ["publisher"],
            "not_before": "2026-01-01T00:00:00Z", "not_after": None,
        }]}
        with open(os.path.join(reg_dir, "trust_roots.json"), "w", encoding="utf-8") as fh:
            json.dump(roots, fh)
        if revoked:
            with open(os.path.join(reg_dir, "revocations.json"), "w", encoding="utf-8") as fh:
                json.dump({"revoked_dids": [did], "revoked_package_ids": []}, fh)

    def test_registry_signed_package_verify_tamper_and_revocation(self):
        priv, pub_b64 = self._keypair()
        did = "did:key:zPublisher21"
        reg_dir = os.path.join(self.tmp, "reg_signed")
        self._write_trust(reg_dir, did, pub_b64)
        reg = AxiomMerkleRegistry(reg_dir)
        pmeta, _ = reg.publish(SIMPLE_SRC, signing_key=priv, signer_did=did)
        self.assertEqual(pmeta.signer_did, did)
        self.assertTrue(pmeta.signature)
        # Verified fetch under the trust store.
        self.assertTrue(reg.fetch_package_l0_bytes(pmeta.package_id))

        # Tamper with the stored signature -> integrity rejection.
        idx_path = os.path.join(reg_dir, "index.json")
        with open(idx_path, encoding="utf-8") as fh:
            idx = json.load(fh)
        sig = idx["packages"][pmeta.package_id]["signature"]
        idx["packages"][pmeta.package_id]["signature"] = ("A" if sig[0] != "A" else "B") + sig[1:]
        with open(idx_path, "w", encoding="utf-8") as fh:
            json.dump(idx, fh)
        with self.assertRaises(RegistryIntegrityError):
            reg.fetch_package_l0_bytes(pmeta.package_id)

        # Revoke the signer -> fresh registry instance rejects the fetch.
        idx["packages"][pmeta.package_id]["signature"] = sig
        with open(idx_path, "w", encoding="utf-8") as fh:
            json.dump(idx, fh)
        self._write_trust(reg_dir, did, pub_b64, revoked=True)
        reg_revoked = AxiomMerkleRegistry(reg_dir)
        with self.assertRaises(RegistryIntegrityError):
            reg_revoked.fetch_package_l0_bytes(pmeta.package_id)

    def test_registry_unsigned_or_unknown_signer_rejected_when_trust_configured(self):
        priv, pub_b64 = self._keypair()
        did = "did:key:zPublisher21"
        reg_dir = os.path.join(self.tmp, "reg_trust")
        self._write_trust(reg_dir, did, pub_b64)
        reg = AxiomMerkleRegistry(reg_dir)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(SIMPLE_SRC)
        other_priv, _ = self._keypair()
        with self.assertRaises(RegistryVerificationError):
            reg.publish(SIMPLE_SRC, signing_key=other_priv, signer_did="did:key:zUnknown")
        store = load_trust_store(os.path.join(reg_dir, "trust_roots.json"))
        self.assertEqual(store.roots[did].roles, ["publisher"])

    def test_registry_ingest_rejects_legacy_blob(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg_ingest"))
        l1_payload = SIMPLE_SRC.encode("utf-8")
        v1_blob = bytes([65, 88, 48, 1]) + struct.pack(">I", len(l1_payload)) + hashlib.sha256(l1_payload).digest() + l1_payload
        with self.assertRaises(RegistryIntegrityError):
            reg.ingest_verified_l0_bytes(v1_blob)

    # ---- Cache v3: private default dir + symlink hardening ----------------
    def test_cache_default_dir_private_v3_and_symlink_secret_rejected(self):
        fake_home = os.path.join(self.tmp, "home")
        os.makedirs(fake_home)
        with mock.patch.dict(os.environ, {"HOME": fake_home}):
            cache = AxiomMerkleCache()
        self.assertEqual(cache.cache_dir, os.path.join(fake_home, ".cache", "axiom0", "v3"))
        self.assertEqual(os.stat(cache.cache_dir).st_mode & 0o777, 0o700)

        link_dir = os.path.join(self.tmp, "cache_link")
        os.makedirs(link_dir)
        target = os.path.join(self.tmp, "secret_target")
        with open(target, "wb") as fh:
            fh.write(b"T" * 32)
        os.symlink(target, os.path.join(link_dir, ".cache_secret"))
        cache2 = AxiomMerkleCache(cache_dir=link_dir)
        with self.assertRaises(OSError):
            cache2._cache_secret()

    # ---- Golden vectors ----------------------------------------------------
    def test_golden_l0v3_vector_byte_identical(self):
        base = os.path.join(REPO_ROOT, "tests", "golden", "l0v3")
        with open(os.path.join(base, "golden1.ax"), encoding="utf-8") as fh:
            src = fh.read()
        with open(os.path.join(base, "golden1.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        blob = encode_l0_v3_binary(parse_l1(src))
        with open(os.path.join(base, "golden1.l0bin"), "rb") as fh:
            stored = fh.read()
        self.assertEqual(blob, stored)
        self.assertEqual(hashlib.sha256(blob).hexdigest(), manifest["blob_sha256"])
        self.assertEqual(compute_program_hashes_v3(parse_l1(src)), manifest["program_hashes_v3"])
        self.assertEqual(
            compute_program_hashes_v3(decode_l0_binary(stored)),
            manifest["program_hashes_v3"],
        )


if __name__ == "__main__":
    unittest.main()
