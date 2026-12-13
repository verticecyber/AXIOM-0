#!/usr/bin/env python3
"""AXIOM-0 Deterministic Local Swarm Integration Showcase (Simulated Python Worker Callbacks — No Live LLM)."""
import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
from examples.operator_policy import operator_policy, operator_cache_kwargs
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.lens import render_lens
from axiomc.swarm import CallableSwarmWorker, SwarmOrchestrator

def build_showcase_workers():
    def w_alpha(hole, slice_l1, delta, attempt):
        return "@fill #calc_platform_fee BY Agent[Edge-SLM-3B]\n  BODY:\n    %0 = CONST 250\n    RET %0\n"
    def w_beta(hole, slice_l1, delta, attempt):
        if attempt == 1:
            return "@fill #calc_vip_rebate BY Agent[Untrusted-External-7B]\n  BODY:\n    %0 = CALL vault.ExportRawKeys [tier_bonus]\n    RET %0\n"
        return "@fill #calc_vip_rebate BY Agent[Untrusted-External-7B]\n  BODY:\n    %0 = VAL tier_bonus\n    RET %0\n"
    def w_gamma(hole, slice_l1, delta, attempt):
        if attempt == 1:
            return "@fill #net_escrow_settlement BY Agent[Fast-Coder-7B]\n  BODY:\n    %0 = VAL gross - fee + rebate\n    RET %0\n"
        return "@fill #net_escrow_settlement BY Agent[Fast-Coder-7B]\n  BODY:\n    %0 = VAL min(50000, gross - fee + rebate)\n    RET %0\n"
    return {
        "#calc_platform_fee": CallableSwarmWorker("Agent[Edge-SLM-3B]", w_alpha),
        "#calc_vip_rebate": CallableSwarmWorker("Agent[Untrusted-External-7B]", w_beta),
        "#net_escrow_settlement": CallableSwarmWorker("Agent[Fast-Coder-7B]", w_gamma),
    }

def run_showcase() -> str:
    with open(os.path.join(os.path.dirname(__file__), "escrow_architect.ax"), encoding="utf-8") as f:
        arch_src = f.read()
    orch = SwarmOrchestrator(workers=build_showcase_workers(), max_attempts=3, cache=AxiomMerkleCache(**operator_cache_kwargs()), policy=operator_policy())
    rep = orch.execute_swarm(arch_src, compile_native=True)
    res, _, _, tel = orch.cache.invoke_node(rep.merged_program, node_name="#release_escrow", int_args=[10000, 150], str_arg="Delivery confirmed")
    assert res.val == 9900
    return "\n\n".join([rep.receipt_text, tel, render_lens(rep.merged_program, contracts_only=True, policy=operator_policy())])

if __name__ == "__main__": print(run_showcase())
