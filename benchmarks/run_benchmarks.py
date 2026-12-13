#!/usr/bin/env python3
"""AXIOM-0 Reproducible Benchmark Suite."""
import argparse, os, re, shutil, sys, tempfile
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from axiomc.ir import emit_l1, encode_l0_v2_binary
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache

def estimate_bpe_tokens(code: str) -> int:
    return len(re.findall(r" |\t|\n|[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+|==|!=|<=|>=|->|=>|[^\sA-Za-z0-9]", code))


RUST_REF = """pub enum SettlementOut { Approved(i64), Rejected(&'static str) }
pub fn settle_transaction<'a>(amount: i64, fee: i64, discount: i64, raw_note: &'a str, model: &dyn FraudModel, ledger: &mut dyn LedgerAccess) -> SettlementOut {
    if amount <= 0 || amount > 20_000 { return SettlementOut::Rejected("OUT_OF_LIMIT"); }
    let _pred = match model.infer_fraud_risk(raw_note, 35) { Ok(p) if p.confidence >= 0.95 && p.risk_score <= 80 => p, _ => return SettlementOut::Rejected("UNVERIFIED_OR_HIGH_RISK") };
    let diff = amount - fee - discount;
    let net_payout = if diff < 0 { 0 } else { diff };
    ledger.commit_payout(net_payout);
    SettlementOut::Approved(net_payout)
}"""

AXIOM_REF = """!AXIOM v0.1 @stochastic
@cap #Ledger
  ALLOW: [Commit]
  DENY: [NetworkExternal]
@infer #fraud_slm
  IN: [note: Str<Origin:External>]
  OUT: Int64<Origin:Model, Conf>=0.95>
  MODEL: Capability[Fraud] & Latency<=35ms
  BUDGET: [Latency<=35ms, Tokens<=64]
  PROMPT: "Score fraud risk 0..100"
  VERIFY: OUT >= 0 AND OUT <= 100
  FALLBACK: Return(Err.Risk)
@node #settle_tx
  IN: [amount: Int64, fee: Int64, discount: Int64, note: Str<Origin:External>, ledger: @cap#Ledger]
  OUT: Union[Approved: Int64, Rejected: Enum[Limit, Risk]]
  CAPS: [#Ledger]
  BUDGET: [Latency<=40ms, Mem<=64KB]
  SPEC:
    PRE: amount > 0 AND fee >= 0 AND discount >= 0
    POST: (OUT is Approved(v)) => (v >= 0 AND v <= 20000)
  BODY:
    %0 = GUARD (amount > 0 AND amount <= 20000) ELSE RET Rejected.Limit
    %1 = INFER #fraud_slm [note]
    %2 = GATE %1 REQUIRE (Conf>=0.95 AND risk >= 0 AND risk <= 80) ELSE RET Rejected.Risk
    %3 = VAL max(0, amount - fee - discount)
    %4 = CALL ledger.Commit [%3]
    RET Approved(%3)
"""

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true"); ap.parse_args()
    prog = parse_l1(AXIOM_REF); l1_canon = emit_l1(prog); l0v2_raw = encode_l0_v2_binary(prog)
    rs_t, ax_l1_t = estimate_bpe_tokens(RUST_REF), estimate_bpe_tokens(l1_canon)
    print(f"=== 1. L1 TOKEN & L0v2 BINARY DENSITY ===\n  Rust: {rs_t} est. tokens | AXIOM-0 L1 (with contracts): {ax_l1_t} est. tokens | L0v2 binary: {len(l0v2_raw)} bytes")
    tmp_c = tempfile.mkdtemp(prefix="axiom_bench_")
    try:
        cold = AxiomMerkleCache(cache_dir=tmp_c).build_verified(AXIOM_REF)
        renamed = AXIOM_REF.replace("#settle_tx", "#other_agent").replace("amount", "val_x").replace("%3", "%9")
        warm = AxiomMerkleCache(cache_dir=tmp_c).build_verified(renamed)
        print(f"=== 2. O(1) MERKLE CACHE ===\n  Cold: {cold.build_ms:.2f} ms | Cross-Agent Disk Hit: {warm.build_ms:.3f} ms")
    finally: shutil.rmtree(tmp_c, ignore_errors=True)
    return 0

if __name__ == "__main__": sys.exit(main())
