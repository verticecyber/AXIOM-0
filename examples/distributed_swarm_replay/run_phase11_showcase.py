#!/usr/bin/env python3
"""AXIOM-0 Phase 11 Showcase: Merkle Registry P2P Sync, !AXIOM-MSG Distributed Swarm & Offline Replay."""
import os, shutil, sqlite3, sys, tempfile, time

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from examples.operator_policy import operator_policy
from axiomc.merkle_cache import AxiomMerkleCache
from examples.operator_policy import operator_cache_kwargs
from axiomc.net_swarm import (
    AxiomDistributedSwarmClient, AxiomWorkerNodeServer, RemoteWorkerRoute,
    p2p_pull_l0, p2p_push_l0,
)
from axiomc.registry import AxiomMerkleRegistry
from axiomc.replay import record_execution, replay_execution
from axiomc.swarm import CallableSwarmWorker
from axiomc.ucan import Caveat, mint_root_ucan


def run_showcase() -> dict:
    here = os.path.dirname(__file__)
    tmp = tempfile.mkdtemp(prefix="axiom_p11_show_")
    try:
        cache = AxiomMerkleCache(cache_dir=os.path.join(tmp, "cache"), **operator_cache_kwargs())
        reg_a = AxiomMerkleRegistry(os.path.join(tmp, "reg_a"), policy=operator_policy())
        reg_b = AxiomMerkleRegistry(os.path.join(tmp, "reg_b"), policy=operator_policy())

        with open(os.path.join(here, "shared_fee_lib.ax"), encoding="utf-8") as f:
            fee_src = f.read()
        pmeta, cmetas = reg_a.publish(fee_src)
        fee_hash = cmetas[0].merkle_hash

        # Remote Workers on 2 TCP nodes
        def w_rebate(hole, slice_l1, delta, attempt):
            if attempt == 1:
                return "@fill #calc_vip_rebate BY Agent[Remote-NodeA-7B]\n  BODY:\n    %0 = CALL vault.ReleaseEscrow [tier_bonus]\n    RET %0\n"
            return "@fill #calc_vip_rebate BY Agent[Remote-NodeA-7B]\n  BODY:\n    %0 = VAL tier_bonus\n    RET %0\n"

        def w_settle(hole, slice_l1, delta, attempt):
            if attempt == 1:
                return "@fill #net_escrow_settlement BY Agent[Remote-NodeB-7B]\n  BODY:\n    %0 = VAL gross - fee + rebate\n    RET %0\n"
            return "@fill #net_escrow_settlement BY Agent[Remote-NodeB-7B]\n  BODY:\n    %0 = VAL min(50000, gross - fee + rebate)\n    RET %0\n"

        srv_a = AxiomWorkerNodeServer("did:axiom:node-a", {"#calc_vip_rebate": CallableSwarmWorker("Agent[Remote-NodeA-7B]", w_rebate)}, registry=reg_a, root_key=b"axiom-phase11-root-secret-key")
        srv_b = AxiomWorkerNodeServer("did:axiom:node-b", {"#net_escrow_settlement": CallableSwarmWorker("Agent[Remote-NodeB-7B]", w_settle)}, registry=reg_b, root_key=b"axiom-phase11-root-secret-key")
        ha, pa = srv_a.start()
        hb, pb = srv_b.start()
        try:
            # 1) P2P Merkle Registry sync: Pull verified L0 capsule from Node A and push to Node B
            _reg_cav = Caveat(caps=[], allow=[], deny=[], budget={}, target_holes=[], exp=int(time.time()) + 300)
            _pull_tok = mint_root_ucan(b"axiom-phase11-root-secret-key", iss="did:axiom:architect", aud="did:axiom:node-a", caveat=_reg_cav).encode_wire()
            _push_tok = mint_root_ucan(b"axiom-phase11-root-secret-key", iss="did:axiom:architect", aud="did:axiom:node-b", caveat=_reg_cav).encode_wire()
            pulled_l0 = p2p_pull_l0(ha, pa, fee_hash, ucan_token=_pull_tok)
            p2p_push_l0(hb, pb, pulled_l0, ucan_token=_push_tok)

            # 2) Architect imports shared fee capsule by immutable Merkle hash `#h_...`
            arch_src = f"""!AXIOM v0.1 @stochastic
@import {fee_hash} AS #shared_fee

@cap #EscrowVault
  ALLOW: [ReleaseEscrow, LogAudit]
  DENY:  [ExportRawKeys, DeleteVault]

@infer #dispute_slm
  IN: [evidence: Str]
  OUT: Int64<Origin:Model, Conf>=0.95>
  MODEL: Fast
  BUDGET: [Latency<=20ms]
  PROMPT: "Score dispute risk 0..100"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: Return(Err.Risk)

?hole #calc_vip_rebate
  IN: [tier_bonus: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE:  tier_bonus >= 0 AND tier_bonus <= 200
    POST: OUT >= 0 AND OUT <= 200

?hole #net_escrow_settlement
  IN: [gross: Int64, fee: Int64, rebate: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=2ms]
  SPEC:
    PRE:  gross >= 1000 AND gross <= 50000 AND fee >= 0 AND fee <= 500 AND rebate >= 0 AND rebate <= 200
    POST: OUT >= 0 AND OUT <= 50000

@node #release_distributed_escrow
  IN: [gross: Int64, tier_bonus: Int64, evidence: Str, vault: @cap#EscrowVault]
  OUT: Int64
  CAPS: [#EscrowVault]
  BUDGET: [Latency<=40ms, Calls<=1, Mem<=16KB]
  SPEC:
    PRE:  gross >= 1000 AND gross <= 50000 AND tier_bonus >= 0 AND tier_bonus <= 200
    POST: OUT >= 0 AND OUT <= 50000
  BODY:
    %0 = INFER #dispute_slm [evidence]
    %1 = GATE %0 REQUIRE (Conf>=0.95 AND risk >= 0 AND risk <= 35) ELSE RET Rejected(0)
    %2 = CALL #shared_fee [gross]
    %3 = HOLE #calc_vip_rebate [tier_bonus]
    %4 = HOLE #net_escrow_settlement [gross, %2, %3]
    %5 = CALL vault.ReleaseEscrow [%4]
    RET %4
"""
            linked_arch = reg_b.link_program(arch_src)
            pure_att = Caveat(caps=[], allow=[], deny=["ExportRawKeys", "DeleteVault", "ReleaseEscrow"], budget={"Latency": 2}, target_holes=["#calc_vip_rebate"], exp=int(time.time()) + 120)
            client = AxiomDistributedSwarmClient(
                architect_did="did:axiom:architect",
                root_key=b"axiom-phase11-root-secret-key",
                routes={
                    "#calc_vip_rebate": RemoteWorkerRoute(ha, pa, "did:axiom:node-a", attenuated_caveat=pure_att),
                    "#net_escrow_settlement": RemoteWorkerRoute(hb, pb, "did:axiom:node-b"),
                },
                cache=cache, policy=operator_policy(),
            )
            rep = client.execute_distributed(linked_arch, compile_native=True)
            assert rep.all_holes_resolved
        finally:
            srv_a.stop()
            srv_b.stop()

        # 3) Record & Offline Replay of distributed escrow (10000 - 100 + 150 = 10050) across C11 & Wasm!
        tape_escrow = record_execution(
            rep.merged_program, node_name="#release_distributed_escrow",
            int_args=[10000, 150], str_arg="Buyer signed parcel receipt", cache=cache, policy=operator_policy(),
        )
        r_escrow = replay_execution(tape_escrow, targets=("c11", "wasm"), cache=cache, policy=operator_policy())

        # 4) Record & Offline Replay of real SQLite FFI after closing DB completely!
        with open(os.path.join(REPO_ROOT, "examples/capability_ffi_sqlite/ledger_ffi.ax"), encoding="utf-8") as f:
            ffi_src = f.read()
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER NOT NULL)")
        conn.execute("INSERT INTO accounts VALUES (1, 50000)")
        conn.commit()
        tape_ffi = record_execution(
            ffi_src, int_args=[1, 7500],
            extern_handlers={
                "#sqlite_read_balance": lambda aid: int(conn.execute("SELECT balance FROM accounts WHERE id=?", (aid,)).fetchone()[0]),
                "#sqlite_commit_debit": lambda aid, nb: int(conn.execute("UPDATE accounts SET balance=? WHERE id=?", (nb, aid)).rowcount),
            },
            cache=cache,
        )
        conn.close()
        r_ffi = replay_execution(tape_ffi, targets=("c11", "wasm"), cache=cache, policy=operator_policy())

        print("=== AXIOM-0 PHASE 11 SHOWCASE: Merkle Registry, !AXIOM-MSG Network Swarm & Offline Replay ===\n")
        print(f"1. Merkle Registry P2P Sync            : {pmeta.package_id} -> capsule {fee_hash} replicated NodeA -> NodeB")
        print(f"2. Distributed !AXIOM-MSG              : frames_tx={client.wire_frames_sent}, frames_rx={client.wire_frames_received}, UCAN_blocks={client.ucan_attacks_blocked}, repairs={rep.auto_repairs_succeeded}")
        print(f"3. Escrow Payout (10000 - 100 + 150)   : Replay C11===Wasm = {r_escrow.outcome['val']} ({r_escrow.events_replayed} boundary events)")
        print(f"4. Offline SQLite FFI Replay (DB closed): Replay C11===Wasm = {r_ffi.outcome['val']} ({r_ffi.events_replayed} EXTERN events)\n")
        print(rep.receipt_text)
        print("\n" + r_escrow.receipt_text)
        print("\n" + r_ffi.receipt_text)
        return {
            "fee_hash": fee_hash,
            "package_id": pmeta.package_id,
            "escrow_val": r_escrow.outcome["val"],
            "ffi_val": r_ffi.outcome["val"],
            "ucan_blocks": client.ucan_attacks_blocked,
            "repairs": rep.auto_repairs_succeeded,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_showcase()
