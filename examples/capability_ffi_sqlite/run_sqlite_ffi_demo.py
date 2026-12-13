#!/usr/bin/env python3
"""
AXIOM-0 Phase 8 Showcase: Real SQLite 3 Capability-FFI (`@extern @cap`) Executed Identically
on BOTH Native C11 Zero-GC (`gcc -O3`) AND W3C WebAssembly 1.0 (`.wasm` + WASI `.wit`).
"""
import os, shutil, sqlite3, sys, tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from axiomc.codegen_wasm import generate_wasm_module
from examples.operator_policy import operator_cache_kwargs
from axiomc.lexer_parser import parse_l1
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.wasm_vm import AxiomWasmVM


def _init_sqlite_ledger() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, balance INTEGER NOT NULL)")
    conn.execute("INSERT INTO accounts (id, balance) VALUES (1, 50000), (2, -999)")
    conn.commit()
    return conn


def _make_db_handlers(conn: sqlite3.Connection):
    def read_balance(account_id: int) -> int:
        row = conn.execute("SELECT balance FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise ValueError("Account not found")
        return int(row[0])

    def commit_debit(account_id: int, new_balance: int) -> int:
        cur = conn.execute("UPDATE accounts SET balance = ? WHERE id = ?", (new_balance, account_id))
        conn.commit()
        return int(cur.rowcount)

    return read_balance, commit_debit


def run_demo() -> str:
    ax_path = os.path.join(os.path.dirname(__file__), "ledger_ffi.ax")
    with open(ax_path, "r", encoding="utf-8") as f:
        src = f.read()

    conn_c11 = _init_sqlite_ledger()
    r_c11, w_c11 = _make_db_handlers(conn_c11)
    tmp_cache = tempfile.mkdtemp(prefix="axiom_ffi_demo_")
    try:
        cache = AxiomMerkleCache(cache_dir=tmp_cache, **operator_cache_kwargs())
        c_res_ok, c_tel_ok, _, c_receipt = cache.invoke_node(
            src, int_args=[1, 7500],
            extern_handlers={"#sqlite_read_balance": r_c11, "#sqlite_commit_debit": w_c11},
        )
        c_bal_after = conn_c11.execute("SELECT balance FROM accounts WHERE id = 1").fetchone()[0]
        c_res_bad, _, _, _ = cache.invoke_node(
            src, int_args=[2, 100],
            extern_handlers={"#sqlite_read_balance": r_c11, "#sqlite_commit_debit": w_c11},
        )
    finally:
        shutil.rmtree(tmp_cache, ignore_errors=True)
        conn_c11.close()

    conn_wasm = _init_sqlite_ledger()
    r_w, w_w = _make_db_handlers(conn_wasm)
    wart = generate_wasm_module(parse_l1(src))
    vm = AxiomWasmVM(
        wart.wasm_bytes,
        host_imports={
            ("axiom:LocalDB", "ax_sqlite_read_balance"): r_w,
            ("axiom:LocalDB", "ax_sqlite_commit_debit"): w_w,
        },
    )
    w_res_ok = vm.invoke("safe_withdraw", [1, 7500])
    w_bal_after = conn_wasm.execute("SELECT balance FROM accounts WHERE id = 1").fetchone()[0]
    w_res_bad = vm.invoke("safe_withdraw", [2, 100])
    conn_wasm.close()

    assert c_res_ok.tag == w_res_ok.tag == 0
    assert c_res_ok.val == w_res_ok.val == 42500
    assert c_bal_after == w_bal_after == 42500
    assert c_res_bad.tag == w_res_bad.tag == 2

    return "\n\n".join([
        "=== AXIOM-0 PHASE 8 SHOWCASE: SQLite 3 Capability-FFI (C11 Native === WebAssembly 1.0) ===",
        f"Verified Withdrawal (50000 - 7500): C11={c_res_ok.val} | Wasm={w_res_ok.val} | SQLite DB={c_bal_after}",
        f"Corrupted DB Row (-999) Blocked by GATE: C11 tag={c_res_bad.tag} | Wasm tag={w_res_bad.tag}",
        f"Wasm 1.0 Binary Size: {len(wart.wasm_bytes)} bytes | SHA-256: {wart.sha256[:16]}...",
        c_receipt,
        w_res_ok.telemetry_text,
        "--- WASI Component Model (.wit) ---\n" + wart.wit_text.strip(),
    ])


if __name__ == "__main__":
    print(run_demo())
