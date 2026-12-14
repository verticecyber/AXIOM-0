"""Phase 11 Merkle Package Registry, UCAN/Macaroons, !AXIOM-MSG Network Swarm & Deterministic Replay Suite (v0.11.0)."""
import json, os, shutil, socket, sqlite3, subprocess, sys, tempfile, time, unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.operator_fixture import operator_policy
from axiomc.cli import build_standalone_elf
from tests.operator_fixture import operator_cache_kwargs, operator_policy
from axiomc.codegen_wasm import generate_wasm_module
from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.net_swarm import (
    AxiomDistributedSwarmClient, AxiomMsgProtocolError, AxiomWorkerNodeServer,
    MSG_HELLO, RemoteWorkerRoute, encode_axiom_msg, p2p_pull_l0, p2p_push_l0, recv_axiom_msg,
)
from axiomc.registry import (
    AxiomMerkleRegistry, AxiomRegistryHTTPServer, AxiomRemoteRegistryClient,
    RegistryIntegrityError, RegistryVerificationError,
)
from axiomc.replay import (
    ExecutionTape, ReplayDivergenceError, ReplayIntegrityError,
    record_execution, replay_execution,
)
from axiomc.static_analyzer import analyze_program_static
from axiomc.swarm import CallableSwarmWorker
from axiomc.ucan import (
    Caveat, UCANSecurityError, UCANToken, attenuate_ucan, mint_root_ucan, verify_ucan_chain,
)
from axiomc.wasm_vm import AxiomWasmVM


class TestAxiomPhase11RegistryNetReplay(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p11_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp_dir, "cache"), **operator_cache_kwargs())
        self.reg = AxiomMerkleRegistry(os.path.join(self.tmp_dir, "reg"), policy=operator_policy())

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_merkle_import_hygiene_proof_before_publish_and_linking(self):
        # 1) Mutable paths/names in @import MUST be rejected by LL(1) parser!
        with self.assertRaises(SyntaxErrorAxiom):
            parse_l1('!AXIOM v0.1 @core\n@import ./utils.ax\n@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = VAL x\n    RET %0\n')

        # 2) Proof-Before-Publish: buggy SMT capsule MUST be rejected on publish!
        buggy_lib = """!AXIOM v0.1 @verified
@node #bad_fee
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE:  x >= 0
    POST: OUT >= 10
  BODY:
    %0 = VAL x
    RET %0
"""
        with self.assertRaises(RegistryVerificationError):
            self.reg.publish(buggy_lib)

        # 3) Publish valid lib -> transitive @import #h_... AS #alias -> link -> C11 === Wasm!
        good_lib = """!AXIOM v0.1 @core
@node #tax_10pct
  IN: [net: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms, Mem<=4KB]
  SPEC:
    PRE:  net >= 100 AND net <= 50000
    POST: OUT >= 10 AND OUT <= 5000
    TEST: [3500] => 350
  BODY:
    %0 = DIV [net, 10]
    RET %0
"""
        pmeta, cmetas = self.reg.publish(good_lib)
        h_tax = cmetas[0].merkle_hash

        app_src = f"""!AXIOM v0.1 @core
@import {h_tax} AS #ext_tax

@node #gross_total
  IN: [net: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms, Mem<=4KB]
  SPEC:
    PRE:  net >= 100 AND net <= 50000
    POST: OUT >= 110 AND OUT <= 55000
  BODY:
    %0 = CALL #ext_tax [net]
    %1 = ADD [net, %0]
    RET %1
"""
        # Unlinked @import MUST fail-closed in static analyzer!
        self.assertTrue(any("MERKLE_IMPORT_UNRESOLVED" in e for e in analyze_program_static(parse_l1(app_src))))

        linked = self.reg.link_program(app_src)
        rc, _, _, _ = self.cache.invoke_node(linked, int_args=[3500])
        rw = AxiomWasmVM(generate_wasm_module(linked).wasm_bytes).invoke("#gross_total", [3500])
        self.assertEqual((rc.tag, rc.val), (0, 3850))
        self.assertEqual((rw.tag, rw.val), (0, 3850))
        print(f"\n  [P11 REGISTRY] Proof-Before-Publish + Transitive @import ({h_tax} -> {pmeta.package_id}) C11===Wasm=3850 ✓")

    def test_02_registry_http_sync_and_1bit_tamper_detection(self):
        srv_reg = AxiomMerkleRegistry(os.path.join(self.tmp_dir, "srv_reg"), policy=operator_policy())
        cli_reg = AxiomMerkleRegistry(os.path.join(self.tmp_dir, "cli_reg"), policy=operator_policy())
        http_srv = AxiomRegistryHTTPServer(srv_reg)
        url = http_srv.start()
        try:
            client = AxiomRemoteRegistryClient(url, local_cache=cli_reg)
            with open(os.path.join(REPO_ROOT, "examples/distributed_swarm_replay/shared_fee_lib.ax"), encoding="utf-8") as f:
                lib_src = f.read()
            pub = client.publish_source(lib_src)
            self.assertEqual(pub["status"], "PUBLISHED")
            h_cap = pub["capsules"][0]["merkle_hash"]

            pulled = client.pull_capsule(h_cap)
            self.assertEqual(len(pulled.nodes), 1)
            self.assertEqual(cli_reg.verify_all(), (1, 1))

            # Flip 1 bit in stored L0 capsule file -> MUST raise RegistryIntegrityError!
            cap_path = os.path.join(cli_reg.cap_dir, f"{h_cap[1:]}.l0")
            with open(cap_path, "rb") as _rf: raw = bytearray(_rf.read())
            raw[-1] ^= 0x01
            with open(cap_path, "wb") as _wf: _wf.write(raw)
            with self.assertRaises(RegistryIntegrityError):
                cli_reg.fetch_capsule(h_cap)
        finally:
            http_srv.stop()
        print("  [P11 HTTP+INT] HTTP Registry publish/pull + 1-bit L0 corruption blocked fail-closed ✓")

    def test_03_ucan_macaroon_keyless_attenuation_and_escalation_blocks(self):
        root_key = b"master-hmac-secret-2026"
        now_i = int(time.time())
        root_cav = Caveat(
            caps=["#EscrowVault", "#AuditLog"],
            allow=["ReleaseEscrow", "LogAudit"],
            deny=["DeleteVault"],
            budget={"Latency": 40, "Calls": 2, "Mem": 16384},
            target_holes=["#calc_vip_rebate", "#commit_payout"],
            exp=now_i + 600,
        )
        t0 = mint_root_ucan(root_key, iss="did:arch", aud="did:relay", caveat=root_cav, iat=now_i)

        # Valid keyless monotonic attenuation (drops #EscrowVault & ReleaseEscrow, adds deny, shrinks budget & TTL)
        att_cav = Caveat(
            caps=["#AuditLog"],
            allow=["LogAudit"],
            deny=["DeleteVault", "ReleaseEscrow"],
            budget={"Latency": 10, "Calls": 1, "Mem": 4096},
            target_holes=["#calc_vip_rebate"],
            exp=now_i + 120,
        )
        t1 = attenuate_ucan(t0, delegated_aud="did:worker-edge", restriction=att_cav, signer_key=root_key)
        eff = verify_ucan_chain(UCANToken.decode_wire(t1.encode_wire()), root_key, expected_aud="did:worker-edge", now_ts=now_i)
        self.assertEqual(eff.caps, ["#AuditLog"])
        self.assertEqual(eff.allow, ["LogAudit"])
        self.assertEqual(eff.budget["Latency"], 10)

        # 1) Wrong audience replay blocked
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(t1, root_key, expected_aud="did:other-worker", now_ts=now_i)
        # 2) Stripping attenuation step breaks Macaroon HMAC chain
        t_strip = UCANToken.from_dict(t1.to_dict()); t_strip.attenuations = []
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(t_strip, root_key, now_ts=now_i)
        # 3) Capability escalation blocked
        esc_cap = attenuate_ucan(t1, "did:evil", Caveat(caps=["#EscrowVault"], allow=["LogAudit"], deny=["DeleteVault", "ReleaseEscrow"], budget={"Latency": 5}, target_holes=["#calc_vip_rebate"], exp=now_i + 60), signer_key=root_key)
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(esc_cap, root_key, expected_aud="did:evil", now_ts=now_i)
        # 4) Budget escalation blocked
        esc_bud = attenuate_ucan(t1, "did:evil", Caveat(caps=["#AuditLog"], allow=["LogAudit"], deny=["DeleteVault", "ReleaseEscrow"], budget={"Latency": 99}, target_holes=["#calc_vip_rebate"], exp=now_i + 60), signer_key=root_key)
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(esc_bud, root_key, expected_aud="did:evil", now_ts=now_i)
        # 5) TTL extension blocked & expiration enforced
        esc_ttl = attenuate_ucan(t1, "did:evil", Caveat(caps=["#AuditLog"], allow=["LogAudit"], deny=["DeleteVault", "ReleaseEscrow"], budget={"Latency": 5}, target_holes=["#calc_vip_rebate"], exp=now_i + 999), signer_key=root_key)
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(esc_ttl, root_key, expected_aud="did:evil", now_ts=now_i)
        with self.assertRaises(UCANSecurityError):
            verify_ucan_chain(t1, root_key, expected_aud="did:worker-edge", now_ts=now_i + 500)
        print("  [P11 UCAN] Keyless Macaroon HMAC chain verified; replay, strip, TTL, cap & budget escalations blocked ✓")

    def test_04_axiom_msg_wire_protocol_and_distributed_tcp_swarm_convergence(self):
        # 1) Verify 1-bit wire corruption detection on !AXIOM-MSG framing
        raw = bytearray(encode_axiom_msg(MSG_HELLO, {"ping": 1}))
        raw[-1] ^= 0x01
        s1, s2 = socket.socketpair()
        try:
            s1.sendall(raw)
            with self.assertRaises(AxiomMsgProtocolError):
                recv_axiom_msg(s2)
        finally:
            s1.close(); s2.close()

        # 2) Two real TCP Worker nodes solving escrow_architect.ax over !AXIOM-MSG
        with open(os.path.join(REPO_ROOT, "examples/zero_trust_swarm/escrow_architect.ax"), encoding="utf-8") as f:
            arch_src = f.read()
        from examples.zero_trust_swarm.run_showcase import build_showcase_workers
        ws = build_showcase_workers()
        srv1 = AxiomWorkerNodeServer("did:node-1", {"#calc_platform_fee": ws["#calc_platform_fee"], "#calc_vip_rebate": ws["#calc_vip_rebate"]}, root_key=b"tcp-swarm-secret")
        srv2 = AxiomWorkerNodeServer("did:node-2", {"#net_escrow_settlement": ws["#net_escrow_settlement"]}, root_key=b"tcp-swarm-secret")
        h1, p1 = srv1.start(); h2, p2 = srv2.start()
        try:
            client = AxiomDistributedSwarmClient(
                architect_did="did:architect",
                root_key=b"tcp-swarm-secret",
                routes={
                    "#calc_platform_fee": RemoteWorkerRoute(h1, p1, "did:node-1"),
                    "#calc_vip_rebate": RemoteWorkerRoute(h1, p1, "did:node-1"),
                    "#net_escrow_settlement": RemoteWorkerRoute(h2, p2, "did:node-2"),
                },
                cache=self.cache, policy=operator_policy(),
            )
            rep = client.execute_distributed(arch_src, compile_native=True)
            self.assertTrue(rep.all_holes_resolved)
            self.assertEqual(rep.holes_resolved, 3)
            self.assertEqual(rep.initial_rejections_caught, 2)
            self.assertEqual(rep.auto_repairs_succeeded, 2)
            res, _, _, _ = self.cache.invoke_node(rep.merged_program, int_args=[10000, 150], str_arg="confirmed delivery")
            self.assertEqual(res.val, 9900)
            print(f"  [P11 !AXIOM-MSG] 2 TCP Worker Nodes converged (frames={client.wire_frames_sent}tx/{client.wire_frames_received}rx, 2 attacks/bugs repaired, exec=9900) ✓")
        finally:
            srv1.stop(); srv2.stop()

    def test_05_p2p_capsule_sync_and_network_ucan_tamper_rejection(self):
        reg_a = AxiomMerkleRegistry(os.path.join(self.tmp_dir, "p2p_a"), policy=operator_policy())
        reg_b = AxiomMerkleRegistry(os.path.join(self.tmp_dir, "p2p_b"), policy=operator_policy())
        with open(os.path.join(REPO_ROOT, "examples/distributed_swarm_replay/shared_fee_lib.ax"), encoding="utf-8") as f:
            lib_src = f.read()
        _, cmetas = reg_a.publish(lib_src)
        h_fee = cmetas[0].merkle_hash

        # Worker tampers with its UCAN token on attempt 1, behaves honestly on attempt 2!
        def tamper_once(h_name, attempt, ucan_wire):
            return (ucan_wire[:-4] + "AAAA") if attempt == 1 else ucan_wire

        def w_honest(hole, sl, delta, attempt):
            return "@fill #calc_platform_fee BY Agent[TamperThenHonest]\n  BODY:\n    %0 = CONST 100\n    RET %0\n"

        srv_a = AxiomWorkerNodeServer("did:p2p-a", {"#calc_platform_fee": CallableSwarmWorker("Agent[TamperThenHonest]", w_honest)}, registry=reg_a, token_tamper_hook=tamper_once, root_key=b"k-tamper")
        srv_b = AxiomWorkerNodeServer("did:p2p-b", {}, registry=reg_b, root_key=b"k-tamper")
        ha, pa = srv_a.start(); hb, pb = srv_b.start()
        try:
            _reg_cav = Caveat(caps=[], allow=[], deny=[], budget={}, target_holes=[], exp=int(time.time()) + 300)
            _pull_tok = mint_root_ucan(b"k-tamper", iss="did:arch", aud="did:p2p-a", caveat=_reg_cav).encode_wire()
            _push_tok = mint_root_ucan(b"k-tamper", iss="did:arch", aud="did:p2p-b", caveat=_reg_cav).encode_wire()
            blob = p2p_pull_l0(ha, pa, h_fee, ucan_token=_pull_tok)
            resp = p2p_push_l0(hb, pb, blob, ucan_token=_push_tok)
            self.assertEqual(resp["status"], "STORED")
            self.assertEqual(reg_b.verify_all(), (1, 1))

            mini_arch = """!AXIOM v0.1 @core
?hole #calc_platform_fee
  IN: [gross: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE:  gross >= 1000
    POST: OUT >= 0 AND OUT <= 500
@node #app
  IN: [gross: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  SPEC:
    PRE:  gross >= 1000
    POST: OUT >= 0 AND OUT <= 500
  BODY:
    %0 = HOLE #calc_platform_fee [gross]
    RET %0
"""
            cli = AxiomDistributedSwarmClient("did:arch", b"k-tamper", {"#calc_platform_fee": RemoteWorkerRoute(ha, pa, "did:p2p-a")}, cache=self.cache, policy=operator_policy())
            rep = cli.execute_distributed(mini_arch, compile_native=False)
            self.assertTrue(rep.all_holes_resolved)
            self.assertEqual(cli.ucan_attacks_blocked, 1)
            self.assertEqual(rep.resolutions["#calc_platform_fee"].attempts[0].stage, "UCAN_MACAROON_CRYPTO_CHECK")
            print("  [P11 P2P+TAMPER] P2P L0 capsule replication + forged UCAN token rejected over TCP & recovered ✓")
        finally:
            srv_a.stop(); srv_b.stop()

    def test_06_deterministic_record_and_offline_replay_c11_wasm_and_tamper_check(self):
        with open(os.path.join(REPO_ROOT, "examples/capability_ffi_sqlite/ledger_ffi.ax"), encoding="utf-8") as f:
            ffi_src = f.read()
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER NOT NULL)")
        conn.execute("INSERT INTO accounts VALUES (1, 40000), (2, -777)")
        conn.commit()
        handlers = {
            "#sqlite_read_balance": lambda aid: int(conn.execute("SELECT balance FROM accounts WHERE id=?", (aid,)).fetchone()[0]),
            "#sqlite_commit_debit": lambda aid, nb: int(conn.execute("UPDATE accounts SET balance=? WHERE id=?", (nb, aid)).rowcount),
        }
        tape_ok = record_execution(ffi_src, int_args=[1, 2500], extern_handlers=handlers, cache=self.cache, policy=operator_policy())
        tape_rej = record_execution(ffi_src, int_args=[2, 100], extern_handlers=handlers, cache=self.cache, policy=operator_policy())
        conn.close()  # Zero live DB during replay!

        tape_path = os.path.join(self.tmp_dir, "ok.axtape.json")
        tape_ok.save(tape_path)
        loaded_ok = ExecutionTape.load(tape_path)

        r_ok = replay_execution(loaded_ok, targets=("c11", "wasm"), cache=self.cache, policy=operator_policy())
        self.assertEqual((r_ok.status, r_ok.outcome["val"], r_ok.targets_verified), ("VERIFIED_DETERMINISTIC", 37500, ["c11", "wasm"]))

        r_rej = replay_execution(tape_rej, targets=("c11", "wasm"), cache=self.cache, policy=operator_policy())
        self.assertEqual((r_rej.status, r_rej.outcome["tag"], r_rej.outcome["val"]), ("VERIFIED_DETERMINISTIC", 2, -777))

        # Tampering with a recorded event value MUST trigger ReplayIntegrityError!
        tampered = ExecutionTape.from_dict(loaded_ok.to_dict())
        tampered.events[0].output["ret_val"] = 999999
        with self.assertRaises(ReplayIntegrityError):
            replay_execution(tampered, targets=("c11",), cache=self.cache, policy=operator_policy())
        print("  [P11 REPLAY] Offline SQLite FFI replay (approved=37500 & GATE-rejected=-777) C11===Wasm + tamper blocked ✓")

    def test_07_cli_pkg_record_replay_and_mcp_12_tools_e2e(self):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        reg_dir = os.path.join(self.tmp_dir, "cli_reg")
        lib_ax = os.path.join(REPO_ROOT, "examples/distributed_swarm_replay/shared_fee_lib.ax")

        p_pub = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "pkg", "publish", lib_ax, "--registry", reg_dir, "--json"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        pub_j = json.loads(p_pub.stdout)
        self.assertEqual(pub_j["status"], "PUBLISHED")
        h_fee = pub_j["capsules"][0]

        p_ver = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "pkg", "verify", "--registry", reg_dir, "--json"], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(p_ver.stdout)["status"], "VERIFIED")

        # Consumer using @import + --registry via CLI record & replay!
        consumer_ax = os.path.join(self.tmp_dir, "consumer.ax")
        tape_file = os.path.join(self.tmp_dir, "consumer.axtape.json")
        with open(consumer_ax, "w", encoding="utf-8") as f:
            f.write(f"!AXIOM v0.1 @core\n@import {h_fee} AS #fee\n@node #net\n  IN: [g: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: g >= 1000 AND g <= 50000\n    POST: OUT >= 500\n  BODY:\n    %0 = CALL #fee [g]\n    %1 = SUB [g, %0]\n    RET %1\n")

        subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "record", consumer_ax, "--registry", reg_dir, "--ints=10000", "-o", tape_file], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        r_rep = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "replay", tape_file], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
        self.assertIn("VERIFIED_DETERMINISTIC ✓", r_rep.stdout)
        self.assertIn("OK(val=9900, err=NONE)", r_rep.stdout)

        # MCP 12 tools: axiom_pkg_publish & axiom_replay_verify
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp_dir, "mcp_p11"))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        self.assertGreaterEqual(len(tools), 12)
        with open(lib_ax, encoding="utf-8") as _lf: lib_txt = _lf.read()
        with open(tape_file, encoding="utf-8") as _tf: tape_txt = _tf.read()
        mpub = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "axiom_pkg_publish", "arguments": {"source": lib_txt, "registry_dir": os.path.join(self.tmp_dir, "mcp_reg")}}})["result"]["structuredContent"]
        self.assertEqual(mpub["status"], "PUBLISHED")
        mrep = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "axiom_replay_verify", "arguments": {"tape_json": tape_txt}}})["result"]["structuredContent"]
        self.assertEqual((mrep["status"], mrep["outcome"]["val"]), ("VERIFIED_DETERMINISTIC", 9900))
        print("  [P11 CLI+MCP] `axiom pkg/record/replay` + `--registry` & MCP 12 tools (`axiom_pkg_publish`, `axiom_replay_verify`) ✓")

    def test_08_phase11_showcase_and_asan_ubsan_linked_binary(self):
        from examples.distributed_swarm_replay.run_phase11_showcase import run_showcase
        res = run_showcase()
        self.assertEqual(res["escrow_val"], 10050)
        self.assertEqual(res["ffi_val"], 42500)
        self.assertEqual(res["ucan_blocks"], 1)
        self.assertEqual(res["repairs"], 2)

        # Compile linked @import program under GCC ASan + UBSan!
        with open(os.path.join(REPO_ROOT, "examples/distributed_swarm_replay/shared_fee_lib.ax"), encoding="utf-8") as f:
            _, cmetas = self.reg.publish(f.read())
        linked = self.reg.link_program(f"!AXIOM v0.1 @core\n@import {cmetas[0].merkle_hash} AS #fee\n@node #net\n  IN: [g: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: g >= 1000 AND g <= 50000\n    POST: OUT >= 500\n  BODY:\n    %0 = CALL #fee [g]\n    %1 = SUB [g, %0]\n    RET %1\n")
        out_bin = os.path.join(self.tmp_dir, "linked_asan")
        build_standalone_elf(linked, out_bin, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"], policy=operator_policy())
        r_run = subprocess.run([out_bin, "10000"], capture_output=True, text=True, check=True)
        self.assertIn("OK(val=9900, err=0)", r_run.stdout)
        self.assertEqual(r_run.stderr.strip(), "")
        print("  [P11 SHOW+ASAN] Full Phase 11 showcase + ASan/UBSan linked ELF (val=9900, 0 sanitizer errors) ✓")


if __name__ == "__main__":
    unittest.main()
