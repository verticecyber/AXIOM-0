---
title: AX-PHASE18-001B_v0.9.0-alpha_AX-PARSE-SAFE.patch
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE18-001B_v0.9.0-alpha_AX-PARSE-SAFE.patch
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase18-001b-v0-9-0-alpha-ax-parse-safe/index.html
---

# AX-PHASE18-001B_v0.9.0-alpha_AX-PARSE-SAFE.patch

```
diff -ruN clean_p17/REMEDIATION_STATUS_v0.9.0-alpha.md clean_p18/REMEDIATION_STATUS_v0.9.0-alpha.md
--- clean_p17/REMEDIATION_STATUS_v0.9.0-alpha.md    2026-12-13 02:53:47.162778724 +0000
+++ clean_p18/REMEDIATION_STATUS_v0.9.0-alpha.md    2026-12-13 03:00:12.932378230 +0000
@@ -3,7 +3,7 @@
 Public release is **blocked** until Phases 17 through 25 are completed and externally re-audited (`CLOSED_VERIFIED`):

 - [x] **Phase 17 (`AX-TRUTH` — `READY_FOR_REAUDIT`):** Revoke `v2.0.0 GA` label -> `0.9.0-alpha` (`0.9.0a0`), publish normative semantic oracle `spec/SPEC_v0.9_Semantic_Draft.md`, move `aarch64`/`wgsl`/`cuda` to `axiomc/experimental/` behind `--experimental-target`, fix `tel = {0}` and `chmod +x axiom`, enable real `-fsanitize=address,undefined -Werror` in CI, and freeze `tests/adversarial/test_p0_regression_matrix.py`.
-- [ ] **Phase 18 (`AX-PARSE-SAFE`):** Adopt named SSA registers, remove `L2` surface format, eliminate `sympy.sympify` (`RT-01` RCE/DoS), enforce balanced operand brackets (`RT-02`), and validate complete symbol tables post-L1/L0.
+- [x] **Phase 18 (`AX-PARSE-SAFE` — `READY_FOR_REAUDIT`):** Adopt named SSA registers, remove `L2` surface format, eliminate `sympy.sympify` (`RT-01` RCE/DoS), enforce balanced operand brackets (`RT-02`), and validate complete symbol tables post-L1/L0.
 - [ ] **Phase 19 (`AX-SOUND-SMT`):** Mandatory `z3-solver`, bit-precise `QF_BV` `BitVec(64)`/`BitVec(128)` overflow obligations, `UNKNOWN_TIMEOUT` fail-closed, `DECREASES:` termination ranking, non-vacuity checks, disjoint tier verdicts, and mandatory verification before `emit-*`.
 - [ ] **Phase 20 (`AX-TAINT-CAP`):** Interprocedural taint tracking, Architect-signed `policy.axpolicy.json` governing `@cap` and `GATE`, `!AXIOM-DECLASSIFY-AUDIT`, fail-closed missing `cap_handler`, and `PC-Taint` implicit-flow blocking.
 - [ ] **Phase 21 (`AX-MERKLE-SEC`):** `AX0\x03` (`#h3_<32hex>`) 256-bit transitive Merkle-DAG with explicit legacy rejection, private `0700` `O_NOFOLLOW` HMAC cache, and `Ed25519`-signed transitive Registry packages.
diff -ruN clean_p17/axiomc/cli.py clean_p18/axiomc/cli.py
--- clean_p17/axiomc/cli.py 2026-12-13 02:53:47.266952660 +0000
+++ clean_p18/axiomc/cli.py 2026-12-13 03:00:12.930589990 +0000
@@ -10,7 +10,7 @@
 from .wasm_vm import AxiomWasmVM
 from .gbnf_gen import generate_scoped_gbnf
 from .infer_bridge import generate_return_gbnf
-from .ir import compute_node_merkle_hash, decode_l2_stream, emit_l1, encode_l0_binary, encode_l0_v2_binary, encode_l2_stream
+from .ir import compute_node_merkle_hash, emit_l1, encode_l0_binary, encode_l0_v2_binary
 from .lens import reanchor_lens_edits, render_lens
 from .lexer_parser import SyntaxErrorAxiom, parse_l1
 from .lsp_server import AxiomLSPServer
@@ -121,7 +121,7 @@
     p_bld = sub.add_parser("build"); p_bld.add_argument("file"); p_bld.add_argument("-o", "--output", default=None); p_bld.add_argument("--target", choices=["c11", "wasm", "x86_64", "aarch64", "wgsl", "cuda"], default="c11"); p_bld.add_argument("--experimental-target", action="store_true"); p_bld.add_argument("--registry", default=None)
     p_run = sub.add_parser("run"); p_run.add_argument("file"); p_run.add_argument("--node", default=None); p_run.add_argument("--ints", default=""); p_run.add_argument("--str", default=""); p_run.add_argument("--target", choices=["c11", "wasm"], default="c11"); p_run.add_argument("--registry", default=None)
     p_lens = sub.add_parser("lens"); p_lens.add_argument("file"); p_lens.add_argument("--contracts-only", action="store_true"); p_lens.add_argument("--reanchor", default=None)
-    p_tr = sub.add_parser("transcode"); p_tr.add_argument("file"); p_tr.add_argument("--to", choices=["l0", "l0v2", "l1", "l2"], required=True)
+    p_tr = sub.add_parser("transcode"); p_tr.add_argument("file"); p_tr.add_argument("--to", choices=["l0", "l0v2", "l1"], required=True)
     p_q = sub.add_parser("query"); p_q.add_argument("root", nargs="?", default="."); p_q.add_argument("--in", dest="in_types", default=None); p_q.add_argument("--out", dest="out_type", default=None); p_q.add_argument("--caps", default=None); p_q.add_argument("--tier", default=None); p_q.add_argument("--spec", default=None); p_q.add_argument("--hash", dest="hash_prefix", default=None); p_q.add_argument("--json", action="store_true")
     p_pkg = sub.add_parser("pkg")
     p_pkg.add_argument("action", choices=["publish", "resolve", "list", "verify"])
@@ -338,8 +338,6 @@
         if args.to == "l1": print(emit_l1(prog))
         elif args.to == "l0": blob = encode_l0_binary(prog); print(f"L0 Binary Graph: {len(blob)} bytes | SHA-256: {blob[8:40].hex()[:16]}...")
         elif args.to == "l0v2": blob = encode_l0_v2_binary(prog); print(f"L0v2 Pure Binary Graph (AX0\\x02): {len(blob)} bytes | SHA-256: {blob[8:40].hex()[:16]}...")
-        elif args.to == "l2":
-            for n in prog.nodes: toks, raw = encode_l2_stream(n); print(f"{n.name} ({len(raw)} opcode bytes): {' '.join(toks)}")
     return 0

 if __name__ == "__main__":
diff -ruN clean_p17/axiomc/gbnf_gen.py clean_p18/axiomc/gbnf_gen.py
--- clean_p17/axiomc/gbnf_gen.py    2026-12-13 02:53:47.271684120 +0000
+++ clean_p18/axiomc/gbnf_gen.py    2026-12-13 03:00:12.928631950 +0000
@@ -371,7 +371,8 @@
         f"# Defined Regs: {regs_in_scope} | Next SSA Reg: {next_reg} | Tainted Regs: {tainted_regs}",
         "",
         "root              ::= instr-line | ret-line",
-        f'instr-line        ::= "    " "{next_reg}" " = " instr-rhs nl',
+        'reg-def           ::= "' + next_reg + '" | "%" [a-z] [a-z0-9_]*',
+        'instr-line        ::= "    " reg-def " = " instr-rhs nl',
         'ret-line          ::= "    RET " value-atom nl',
         "",
     ]
@@ -450,12 +451,14 @@
             return True, "OK"
         return False, f"RET operand '{rv}' not in scope"

-    m = re.fullmatch(r"(%[0-9]+)\s*=\s*([A-Z_]+)(?:\s+(.*))?", s)
+    m = re.fullmatch(r"(%(?:[a-z][a-z0-9_]{0,31}|[0-9]{1,4}))\s*=\s*([A-Z_]+)(?:\s+(.*))?", s)
     if not m:
         return False, f"Malformed SSA line syntax: '{s}'"
     reg, op, args = m.group(1), m.group(2), (m.group(3) or "").strip()
-    if reg != next_reg:
-        return False, f"Expected next SSA register '{next_reg}', got '{reg}'"
+    if reg in regs_in_scope:
+        return False, f"SSA violation: register '{reg}' already defined"
+    if reg[1:].isdigit() and reg != next_reg:
+        return False, f"Expected next positional SSA register '{next_reg}', got '{reg}'"

     def is_int_lit(x: str) -> bool:
         return bool(re.fullmatch(r"(-?[0-9]+|0x[0-9a-fA-F]+|-?[0-9]+\.[0-9]+)", x))
diff -ruN clean_p17/axiomc/graph_workspace.py clean_p18/axiomc/graph_workspace.py
--- clean_p17/axiomc/graph_workspace.py 2026-12-13 02:53:47.272507040 +0000
+++ clean_p18/axiomc/graph_workspace.py 2026-12-13 03:00:12.929477490 +0000
@@ -15,7 +15,7 @@
     NodeDecl, ProgramAST, TypeDecl,
 )
 from .ir import compute_node_merkle_hash, emit_l1, encode_l0_binary
-from .lexer_parser import SyntaxErrorAxiom, parse_l1
+from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
 from .smt_verifier import SMTProofResult, verify_equivalence, verify_node_smt
 from .static_analyzer import analyze_node_static, synthesize_filled_hole_node

@@ -223,7 +223,7 @@
         txt = decl_l1.strip()
         if not txt.startswith("!AXIOM"):
             txt = f"!AXIOM {self.version} {self.profile}\n\n{txt}\n"
-        prog = parse_l1(txt)
+        prog = parse_l1(txt, validate_symbols=False)
         found: List[Tuple[str, str, Any]] = []
         for t in prog.types: found.append(("@type", t.name, t))
         for c in prog.caps: found.append(("@cap", c.name, c))
@@ -416,6 +416,13 @@
                 if prev_slot is None: self.equivs.pop(k_eq, None)
                 else: self.equivs[k_eq] = prev_slot

+        try:
+            validate_wellformed_ast(self.to_program_ast())
+        except SyntaxErrorAxiom as wf_exc:
+            if transactional: _rollback()
+            dt = (time.perf_counter() - t0) * 1000.0
+            return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [], len(self.nodes), len(self.nodes), round(dt, 4), str(wf_exc))
+
         if kind == "@fill":
             if name not in self.holes:
                 if transactional: _rollback()
diff -ruN clean_p17/axiomc/ir.py clean_p18/axiomc/ir.py
--- clean_p17/axiomc/ir.py  2026-12-13 02:53:47.273941380 +0000
+++ clean_p18/axiomc/ir.py  2026-12-13 03:00:12.930099450 +0000
@@ -1,59 +1,28 @@
 """
-Tri-Layer Isomorphic IR Codec + Canonical Normal Form L0 + Bidirectional L2 Codec (v0.9.0).
-- L0: Binary Merkle-DAG (`AX0\x01` + uint32 len + SHA-256 + payload)
-- L1: Universal ASCII LL(1) Stream
-- L2: Compact Single-Token ISA (`0xE000`..`0xE050`) with lossless `encode_l2_stream` & `decode_l2_stream`
-  preserving exact L0 Merkle hash (`#h_...`), CAPS, BUDGET, TIER, SPEC/TEST:, and BODY.
+Dual-Layer Isomorphic IR Codec (L1 Canonical ASCII <-> L0 Binary Merkle-DAG, Phase 18 `AX-PARSE-SAFE`).
+- L1: Universal ASCII LL(1) Stream with Semantic Named SSA Registers (`%net_payout`, `ADR-002.1`)
+- L0: Binary Merkle-DAG (`AX0\x01` / `AX0\x02`, scheduled for 256-bit `AX0\x03` upgrade in Phase 21)
+Note: The legacy ASCII `<AX_NODE>` L2 surface format was permanently retired in Phase 18 (`P0-27`).
 """
 import ast, hashlib, re, struct
 from typing import Any, Dict, List, Optional, Tuple
 from .ast_nodes import FillDecl, HoleDecl, Instruction, NodeDecl, ProgramAST, SpecBlock, TestVector
-from .lexer_parser import SyntaxErrorAxiom, _parse_numeric_literal, parse_l1
+from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast

-L2_HEX: Dict[str, Tuple[int, str]] = {
-    "@extern": (0xE000, "<AX_EXTERN>"), "@type": (0xE001, "<AX_TYPE>"), "@cap": (0xE002, "<AX_CAP>"), "@node": (0xE003, "<AX_NODE>"),
-    "@infer": (0xE004, "<AX_INFER>"), "?hole": (0xE005, "<AX_HOLE>"), "@fill": (0xE006, "<AX_FILL>"),
-    "IN:": (0xE007, "<AX_IN>"), "OUT:": (0xE008, "<AX_OUT>"), "CAPS:": (0xE009, "<AX_CAPS>"),
-    "SPEC:": (0xE010, "<AX_SPEC>"), "PRE:": (0xE011, "<AX_PRE>"), "POST:": (0xE012, "<AX_POST>"),
-    "INV:": (0xE013, "<AX_INV>"), "BUDGET:": (0xE014, "<AX_BUDGET>"), "BODY:": (0xE015, "<AX_BODY>"),
-    "TEST:": (0xE016, "<AX_TEST>"), "TIER:": (0xE017, "<AX_TIER>"),
-    "CONST": (0xE018, "<AX_CONST>"), "VAL": (0xE019, "<AX_VAL>"), "CONSTRUCT": (0xE01A, "<AX_CONSTRUCT>"),
-    "PROJECT": (0xE01B, "<AX_PROJECT>"), "UPDATE_LINEAR": (0xE01C, "<AX_UPD_LIN>"),
-    "MAP": (0xE01D, "<AX_MAP>"), "FILTER": (0xE01E, "<AX_FILTER>"), "FOLD": (0xE01F, "<AX_FOLD>"),
-    "GT": (0xE020, "<AX_GT>"), "GUARD": (0xE021, "<AX_GUARD>"), "GATE": (0xE022, "<AX_GATE>"),
-    "MATCH": (0xE023, "<AX_MATCH>"), "CALL": (0xE024, "<AX_CALL>"), "PAR_MAP": (0xE025, "<AX_PAR>"),
-    "STATE_DELTA": (0xE026, "<AX_STATE>"), "INFER": (0xE027, "<AX_INFER_OP>"), "HOLE": (0xE028, "<AX_HOLE_OP>"),
-    "ADD": (0xE029, "<AX_ADD>"), "SUB": (0xE02A, "<AX_SUB>"), "MUL": (0xE02B, "<AX_MUL>"),
-    "DIV": (0xE02C, "<AX_DIV>"), "EQ": (0xE02D, "<AX_EQ>"), "LT": (0xE02E, "<AX_LT>"),
-    "RET": (0xE02F, "<AX_RET>"),
-    # Phase 9 Extended Domain & Fuel-Bounded Loop Opcodes (0xE040..0xE050)
-    "LOOP": (0xE040, "<AX_LOOP>"),
-    "BAND": (0xE041, "<AX_BAND>"), "BOR": (0xE042, "<AX_BOR>"), "BXOR": (0xE043, "<AX_BXOR>"),
-    "BNOT": (0xE044, "<AX_BNOT>"), "SHL": (0xE045, "<AX_SHL>"), "SHR": (0xE046, "<AX_SHR>"),
-    "FADD": (0xE047, "<AX_FADD>"), "FSUB": (0xE048, "<AX_FSUB>"), "FMUL": (0xE049, "<AX_FMUL>"),
-    "FDIV": (0xE04A, "<AX_FDIV>"), "FCLAMP": (0xE04B, "<AX_FCLAMP>"), "FABS": (0xE04C, "<AX_FABS>"),
-    "DADD": (0xE04D, "<AX_DADD>"), "DSUB": (0xE04E, "<AX_DSUB>"), "DMUL": (0xE04F, "<AX_DMUL>"),
-    "DDIV": (0xE050, "<AX_DDIV>"),
-    # Phase 10 Structured @async Concurrency, Streams & Transactional Persistence (0xE051..0xE058)
-    "SPAWN": (0xE051, "<AX_SPAWN>"), "AWAIT": (0xE052, "<AX_AWAIT>"),
-    "CHAN_NEW": (0xE053, "<AX_CHAN_NEW>"), "SEND": (0xE054, "<AX_SEND>"), "RECV": (0xE055, "<AX_RECV>"),
-    "PERSIST_LOAD": (0xE056, "<AX_PLOAD>"), "PERSIST_STORE": (0xE057, "<AX_PSTORE>"),
-    "PERSIST_DELTA": (0xE058, "<AX_PDELTA>"),
-    "@import": (0xE059, "<AX_IMPORT>"),
-    # Phase 13 First-Class Algebraic Data & String/Bytes Primitives (0xE05A..0xE05F)
-    "LEN": (0xE05A, "<AX_LEN>"), "SLICE": (0xE05B, "<AX_SLICE>"),
-    "CONCAT": (0xE05C, "<AX_CONCAT>"), "FIND": (0xE05D, "<AX_FIND>"),
-    "PARSE_INT": (0xE05E, "<AX_PARSE_INT>"), "BYTES_VIEW": (0xE05F, "<AX_BYTES_VIEW>"),
-    # Phase 14 Multi-Theory Capsule Domain & Explicit Total Boundary Conversions (0xE060..0xE063)
-    "DOMAIN:": (0xE060, "<AX_DOMAIN>"), "BV_TO_INT": (0xE061, "<AX_BV2INT>"),
-    "INT_TO_DEC": (0xE062, "<AX_INT2DEC>"), "DEC_TO_FLOAT": (0xE063, "<AX_DEC2F64>"),
+_BIN_OP_TO_U16: Dict[str, int] = {
+    "CONST": 0xE018, "VAL": 0xE019, "CONSTRUCT": 0xE01A, "PROJECT": 0xE01B, "UPDATE_LINEAR": 0xE01C,
+    "MAP": 0xE01D, "FILTER": 0xE01E, "FOLD": 0xE01F, "GT": 0xE020, "GUARD": 0xE021, "GATE": 0xE022,
+    "MATCH": 0xE023, "CALL": 0xE024, "PAR_MAP": 0xE025, "STATE_DELTA": 0xE026, "INFER": 0xE027,
+    "HOLE": 0xE028, "ADD": 0xE029, "SUB": 0xE02A, "MUL": 0xE02B, "DIV": 0xE02C, "EQ": 0xE02D,
+    "LT": 0xE02E, "RET": 0xE02F, "LOOP": 0xE040, "BAND": 0xE041, "BOR": 0xE042, "BXOR": 0xE043,
+    "BNOT": 0xE044, "SHL": 0xE045, "SHR": 0xE046, "FADD": 0xE047, "FSUB": 0xE048, "FMUL": 0xE049,
+    "FDIV": 0xE04A, "FCLAMP": 0xE04B, "FABS": 0xE04C, "DADD": 0xE04D, "DSUB": 0xE04E, "DMUL": 0xE04F,
+    "DDIV": 0xE050, "SPAWN": 0xE051, "AWAIT": 0xE052, "CHAN_NEW": 0xE053, "SEND": 0xE054, "RECV": 0xE055,
+    "PERSIST_LOAD": 0xE056, "PERSIST_STORE": 0xE057, "PERSIST_DELTA": 0xE058,
+    "LEN": 0xE05A, "SLICE": 0xE05B, "CONCAT": 0xE05C, "FIND": 0xE05D, "PARSE_INT": 0xE05E, "BYTES_VIEW": 0xE05F,
+    "BV_TO_INT": 0xE061, "INT_TO_DEC": 0xE062, "DEC_TO_FLOAT": 0xE063,
 }
-for _i in range(16):
-    L2_HEX[f"%{_i}"] = (0xE030 + _i, f"<R{_i}>")
-
-L2_TOK_TO_L1: Dict[str, str] = {tok: k for k, (_, tok) in L2_HEX.items()}
-L2_HEX_TO_L1: Dict[int, str] = {hx: k for k, (hx, _) in L2_HEX.items()}
-
+_U16_TO_BIN_OP: Dict[int, str] = {hx: op for op, hx in _BIN_OP_TO_U16.items()}
 L0_MAGIC = b"AX0\x01"
 COMMUTATIVE_OPS = {"ADD", "MUL", "BAND", "BOR", "BXOR", "FADD", "FMUL", "DADD", "DMUL"}

@@ -221,184 +190,6 @@
     except SyntaxErrorAxiom as exc: raise ValueError(f"L0 LL(1) error: {exc}")


-def encode_l2_stream(node: NodeDecl) -> Tuple[List[str], bytes]:
-    node_hash = compute_node_merkle_hash(node)
-    toks: List[str] = [L2_HEX["@node"][1], node_hash, L2_HEX["IN:"][1]]
-    raw = bytearray(struct.pack(">HH", L2_HEX["@node"][0], L2_HEX["IN:"][0]))
-
-    for idx, (_, t) in enumerate(node.inputs):
-        toks.append(f"$I{idx}:{t.replace(' ', '')}")
-    toks.extend([L2_HEX["OUT:"][1], node.out_type.replace(" ", "")])
-    raw.extend(struct.pack(">H", L2_HEX["OUT:"][0]))
-
-    if node.caps:
-        toks.extend([L2_HEX["CAPS:"][1], ",".join(node.caps)])
-        raw.extend(struct.pack(">H", L2_HEX["CAPS:"][0]))
-
-    if node.budget:
-        bud_s = ",".join(f"{k}{v}" for k, v in sorted(node.budget.items()))
-        toks.extend([L2_HEX["BUDGET:"][1], bud_s])
-        raw.extend(struct.pack(">H", L2_HEX["BUDGET:"][0]))
-
-    if node.domain:
-        toks.extend([L2_HEX["DOMAIN:"][1], node.domain])
-        raw.extend(struct.pack(">H", L2_HEX["DOMAIN:"][0]))
-    if node.proof_tier != "SMT_PROVED":
-        toks.extend([L2_HEX["TIER:"][1], node.proof_tier])
-        raw.extend(struct.pack(">H", L2_HEX["TIER:"][0]))
-
-    reg_map = {ins.reg: f"<R{i}>" for i, ins in enumerate(node.body)}
-    in_map = {name: f"$I{i}" for i, (name, _) in enumerate(node.inputs)}
-
-    def norm_ids(s: str) -> str:
-        out = s
-        for k in sorted({**reg_map, **in_map}.keys(), key=len, reverse=True):
-            v = reg_map.get(k, in_map.get(k, k))
-            out = re.sub(rf"(?<![A-Za-z0-9_%]){re.escape(k)}(?![A-Za-z0-9_])", v, out)
-        return out.strip()
-
-    if node.spec.pre or node.spec.post or node.spec.inv or node.spec.tests:
-        toks.append(L2_HEX["SPEC:"][1]); raw.extend(struct.pack(">H", L2_HEX["SPEC:"][0]))
-        for p in node.spec.pre:
-            toks.extend([L2_HEX["PRE:"][1], norm_ids(p)]); raw.extend(struct.pack(">H", L2_HEX["PRE:"][0]))
-        for p in node.spec.post:
-            toks.extend([L2_HEX["POST:"][1], norm_ids(p)]); raw.extend(struct.pack(">H", L2_HEX["POST:"][0]))
-        for p in node.spec.inv:
-            toks.extend([L2_HEX["INV:"][1], norm_ids(p)]); raw.extend(struct.pack(">H", L2_HEX["INV:"][0]))
-        for tv in node.spec.tests:
-            toks.extend([L2_HEX["TEST:"][1], f"[{','.join(map(str, tv.inputs))}]=>{tv.expected}"])
-            raw.extend(struct.pack(">H", L2_HEX["TEST:"][0]))
-
-    toks.append(L2_HEX["BODY:"][1]); raw.extend(struct.pack(">H", L2_HEX["BODY:"][0]))
-    for i, ins in enumerate(node.body):
-        op_hex, op_tok = L2_HEX.get(ins.op, (0xE019, ins.op))
-        toks.extend([f"<R{i}>", op_tok, norm_ids(ins.args)])
-        raw.extend(struct.pack(">HH", 0xE030 + (i % 16), op_hex))
-
-    toks.extend([L2_HEX["RET"][1], norm_ids(node.ret_expr)])
-    raw.extend(struct.pack(">H", L2_HEX["RET"][0]))
-    return toks, bytes(raw)
-
-
-def decode_l2_stream(
-    toks: List[str],
-    node_name: Optional[str] = None,
-    verify_merkle: bool = True,
-) -> NodeDecl:
-    if not toks or toks[0] != "<AX_NODE>":
-        raise ValueError("Invalid L2 stream: must start with '<AX_NODE>'")
-    if len(toks) < 4:
-        raise ValueError("Invalid L2 stream: truncated header")
-
-    declared_hash = toks[1]
-    if not declared_hash.startswith("#h_"):
-        raise ValueError(f"Invalid L2 Merkle hash token '{declared_hash}'")
-
-    pos = 2
-    n = len(toks)
-    inputs: List[Tuple[str, str]] = []
-    out_type = ""
-    caps: List[str] = []
-    budget: Dict[str, str] = {}
-    domain = None
-    proof_tier = "SMT_PROVED"
-    spec = SpecBlock()
-    body: List[Instruction] = []
-    ret_expr = ""
-
-    def denorm_ids(s: str) -> str:
-        out = re.sub(r"\$I([0-9]+)", r"i\1", s)
-        out = re.sub(r"<R([0-9]+)>", r"%\1", out)
-        return out.strip()
-
-    while pos < n:
-        tk = toks[pos]
-        if tk == "<AX_IN>":
-            pos += 1
-            while pos < n and not toks[pos].startswith("<AX_"):
-                item = toks[pos]
-                if ":" not in item:
-                    raise ValueError(f"Malformed L2 input parameter '{item}'")
-                k_raw, typ_raw = item.split(":", 1)
-                pname = re.sub(r"^\$I", "i", k_raw.strip())
-                inputs.append((pname, typ_raw.strip()))
-                pos += 1
-        elif tk == "<AX_OUT>":
-            pos += 1
-            if pos >= n: raise ValueError("Truncated L2 <AX_OUT>")
-            out_type = toks[pos]; pos += 1
-        elif tk == "<AX_CAPS>":
-            pos += 1
-            if pos >= n: raise ValueError("Truncated L2 <AX_CAPS>")
-            caps = [c.strip() for c in toks[pos].split(",") if c.strip()]; pos += 1
-        elif tk == "<AX_BUDGET>":
-            pos += 1
-            if pos >= n: raise ValueError("Truncated L2 <AX_BUDGET>")
-            for item in toks[pos].split(","):
-                s = item.strip()
-                for op in ("<=", ">=", "=="):
-                    if op in s:
-                        bk, bv = s.split(op, 1)
-                        budget[bk.strip()] = f"{op}{bv.strip()}"
-                        break
-            pos += 1
-        elif tk == "<AX_DOMAIN>":
-            pos += 1
-            if pos >= n: raise ValueError("Truncated L2 <AX_DOMAIN>")
-            domain = toks[pos].strip(); pos += 1
-        elif tk == "<AX_TIER>":
-            pos += 1
-            if pos >= n: raise ValueError("Truncated L2 <AX_TIER>")
-            proof_tier = toks[pos].strip(); pos += 1
-        elif tk == "<AX_SPEC>":
-            pos += 1
-            while pos < n and toks[pos] in ("<AX_PRE>", "<AX_POST>", "<AX_INV>", "<AX_TEST>"):
-                clause_tk = toks[pos]; pos += 1
-                if pos >= n: raise ValueError(f"Truncated L2 {clause_tk}")
-                val = toks[pos]; pos += 1
-                if clause_tk == "<AX_PRE>": spec.pre.append(denorm_ids(val))
-                elif clause_tk == "<AX_POST>": spec.post.append(denorm_ids(val))
-                elif clause_tk == "<AX_INV>": spec.inv.append(denorm_ids(val))
-                elif clause_tk == "<AX_TEST>":
-                    if "=>" not in val: raise ValueError(f"Malformed L2 TEST '{val}'")
-                    lhs, rhs = val.split("=>", 1)
-                    inner = lhs.strip().strip("[]")
-                    in_vs = [_parse_numeric_literal(x) for x in inner.split(",") if x.strip()]
-                    spec.tests.append(TestVector(inputs=in_vs, expected=_parse_numeric_literal(rhs), raw=val))
-        elif tk == "<AX_BODY>":
-            pos += 1
-            while pos < n and toks[pos] != "<AX_RET>":
-                if pos + 2 >= n:
-                    raise ValueError("Truncated L2 BODY instruction triplet (<Ri>, <AX_OP>, args)")
-                reg_tk, op_tk, arg_tk = toks[pos], toks[pos + 1], toks[pos + 2]
-                m_r = re.fullmatch(r"<R([0-9]+)>", reg_tk)
-                if not m_r:
-                    raise ValueError(f"Invalid L2 register token '{reg_tk}'")
-                l1_op = L2_TOK_TO_L1.get(op_tk)
-                if not l1_op:
-                    raise ValueError(f"Unknown L2 opcode token '{op_tk}'")
-                body.append(Instruction(reg=f"%{m_r.group(1)}", op=l1_op, args=denorm_ids(arg_tk)))
-                pos += 3
-        elif tk == "<AX_RET>":
-            pos += 1
-            if pos >= n: raise ValueError("Truncated L2 <AX_RET>")
-            ret_expr = denorm_ids(toks[pos]); pos += 1
-        else:
-            raise ValueError(f"Unexpected L2 token '{tk}' at position {pos}")
-
-    decoded = NodeDecl(
-        name=node_name or f"#l2_{declared_hash[3:]}",
-        inputs=inputs, out_type=out_type, caps=caps, budget=budget,
-        proof_tier=proof_tier, domain=domain, spec=spec, body=body, ret_expr=ret_expr,
-    )
-    if verify_merkle:
-        actual_hash = compute_node_merkle_hash(decoded)
-        if actual_hash != declared_hash:
-            raise ValueError(
-                f"L2 Merkle integrity mismatch: stream declared {declared_hash}, decoded AST hashed to {actual_hash}"
-            )
-    return decoded
-

 # =============================================================================
 # Phase 16 (v2.0.0 GA — AX-V2): Pure Binary De Bruijn L0 v2 Format (`AX0\x02`)
@@ -544,7 +335,7 @@
     out = bytearray(_uvar_enc(len(body)))
     for ins in body:
         # Compact binary register index + u16 L2 opcode + raw args (no ASCII keyword bloat!)
-        op_hex = L2_HEX.get(ins.op, (0xE019, ""))[0]
+        op_hex = _BIN_OP_TO_U16[ins.op]
         reg_s = ins.reg.lstrip("%")
         if reg_s.isdigit():
             out.append(0); out.extend(_uvar_enc(int(reg_s)))
@@ -566,7 +357,7 @@
         else:
             reg, pos = _str_dec(buf, pos)
         op_hex = struct.unpack_from(">H", buf, pos)[0]; pos += 2
-        op = L2_HEX_TO_L1.get(op_hex)
+        op = _U16_TO_BIN_OP.get(op_hex)
         if not op:
             raise ValueError(f"Unknown L0v2 binary opcode 0x{op_hex:04x}")
         args, pos = _str_dec(buf, pos)
@@ -673,7 +464,10 @@
     for _ in range(cnt):
         nm, pos = _str_dec(payload, pos); base, pos = _str_dec(payload, pos); rules, pos = _str_list_dec(payload, pos)
         # Re-hydrate RECORD/UNION/ENUM metadata deterministically via parser helper
-        t_tmp = parse_l1(f"!AXIOM v0.1 @core\n@type {nm}\n  BASE: {base}\n" + "".join(f"  RULE: {r}\n" for r in rules)).types[0]
+        try:
+            t_tmp = parse_l1(f"!AXIOM v0.1 @core\n@type {nm}\n  BASE: {base}\n" + "".join(f"  RULE: {r}\n" for r in rules), validate_symbols=False).types[0]
+        except SyntaxErrorAxiom as exc:
+            raise ValueError(f"L0v2 @type hygiene error: {exc}")
         prog.types.append(t_tmp)
     # Caps
     cnt, pos = _uvar_dec(payload, pos)
@@ -726,4 +520,9 @@
     for _ in range(cnt):
         a, pos = _str_dec(payload, pos); b, pos = _str_dec(payload, pos)
         prog.equivs.append(EquivDecl(node_a=a, node_b=b))
-    return prog
+    if pos != len(payload):
+        raise ValueError(f"L0v2 trailing garbage bytes ({len(payload) - pos} B)")
+    try:
+        return validate_wellformed_ast(prog)
+    except SyntaxErrorAxiom as exc:
+        raise ValueError(f"L0v2 AST well-formedness check failed: {exc}")
diff -ruN clean_p17/axiomc/lexer_parser.py clean_p18/axiomc/lexer_parser.py
--- clean_p17/axiomc/lexer_parser.py    2026-12-13 02:53:47.275353940 +0000
+++ clean_p18/axiomc/lexer_parser.py    2026-12-13 02:56:12.395887076 +0000
@@ -1,11 +1,15 @@
-"""Strict LL(1) Lexer & Recursive-Descent Parser for AXIOM-0 v0.9.0."""
+"""Strict LL(1) Lexer, Recursive-Descent Parser & Complete AST Well-Formedness Validator for AXIOM-0 (Phase 18 `AX-PARSE-SAFE`)."""
 from dataclasses import dataclass
 import re
-from typing import Any, Dict, List, Optional, Tuple
+from typing import Any, Dict, List, Optional, Set, Tuple
 from .ast_nodes import (
     CapDecl, EquivDecl, ExternDecl, FillDecl, HoleDecl, ImportDecl, InferDecl, Instruction,
     NodeDecl, ProgramAST, SourceSpan, SpecBlock, TestVector, TypeDecl,
-    parse_loop_args,
+    effective_domain, is_decimal_type, is_systems_type, is_tensor_type, parse_decimal_scale, parse_loop_args,
+)
+from .safe_expr import (
+    INT64_MAX, INT64_MIN, MAX_CONJUNCTS, MAX_LINE_BYTES, MAX_SOURCE_BYTES, UINT64_MAX,
+    SafeExprError, check_balanced_delimiters, check_int_literal_range, validate_general_expr_ast,
 )

 VALID_PROFILES = {"@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"}
@@ -27,6 +31,22 @@
 ASYNC_OPCODES = {"SPAWN", "AWAIT", "CHAN_NEW", "SEND", "RECV", "PERSIST_LOAD", "PERSIST_STORE", "PERSIST_DELTA"}
 VALID_OPCODES = CORE_OPCODES | SYSTEMS_OPCODES | TENSOR_OPCODES | FINANCE_OPCODES | ASYNC_OPCODES

+UNARY_BRACKET_OPS = {"BNOT", "FABS", "AWAIT", "CHAN_NEW", "RECV", "PERSIST_LOAD", "LEN", "PARSE_INT", "BYTES_VIEW", "BV_TO_INT", "DEC_TO_FLOAT"}
+BINARY_BRACKET_OPS = {
+    "ADD", "SUB", "MUL", "DIV", "EQ", "LT", "GT", "STATE_DELTA",
+    "BAND", "BOR", "BXOR", "SHL", "SHR",
+    "FADD", "FSUB", "FMUL", "FDIV",
+    "DADD", "DSUB", "DMUL", "DDIV",
+    "SEND", "PERSIST_STORE", "PERSIST_DELTA",
+    "CONCAT", "FIND", "INT_TO_DEC",
+}
+TERNARY_BRACKET_OPS = {"UPDATE_LINEAR", "FCLAMP", "SLICE"}
+
+BUILTIN_PRIMITIVE_TYPES = {
+    "Int64", "Bool", "Str", "Bytes", "UInt8", "UInt32", "UInt64",
+    "Float32", "Float64", "Decimal", "Slice", "Map", "Stream", "Task", "Persist",
+}
+
 C_RESERVED_KEYWORDS = {
     "auto", "break", "case", "char", "const", "continue", "default", "do",
     "double", "else", "enum", "extern", "float", "for", "goto", "if",
@@ -39,114 +59,193 @@
 }

 RE_HASH_ID = re.compile(r"^#[A-Za-z_][A-Za-z0-9_]{0,63}$")
-RE_MERKLE_REF = re.compile(r"^#(h_[0-9a-f]{12}|pkg_[0-9a-f]{16})$")
+RE_MERKLE_REF = re.compile(r"^#(h_[0-9a-f]{12}|pkg_[0-9a-f]{16}|h3_[0-9a-f]{32}|pkg3_[0-9a-f]{32})$")
 RE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
-RE_REG = re.compile(r"^%[A-Za-z0-9_]{1,16}$")
+# Phase 18 (`ADR-002.1`): Semantic Named SSA Registers (`%[a-z][a-z0-9_]{0,31}`) + positional `%0..%999`
+RE_REG = re.compile(r"^%([a-z][a-z0-9_]{0,31}|[0-9]{1,4}[a-z]?|_c[0-9]{1,4})$")
 RE_PREPROC_DIRECTIVE = re.compile(r"#\s*(include|define|undef|pragma|ifdef|ifndef|endif|line|error)\b")
+RE_UNION_CONSTRUCT = re.compile(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$")
+

 class SyntaxErrorAxiom(Exception):
-    def __init__(self, msg: str, line: int, col: int = 1):
+    def __init__(self, msg: str, line: int = 1, col: int = 1):
         super().__init__(f"[LL(1) SyntaxError at L{line}:C{col}] {msg}")
         self.line = line
         self.col = col

+
 @dataclass
 class LineToken:
     lead: str; rest: str; line: int; col: int

+
 def _validate_hash_id(val: str, kind: str, line: int) -> str:
-    if not RE_HASH_ID.match(val): raise SyntaxErrorAxiom(f"Invalid {kind} hash ID '{val}'", line)
-    if val[1:] in C_RESERVED_KEYWORDS: raise SyntaxErrorAxiom(f"Reserved C keyword '{val[1:]}' forbidden as {kind} ID", line)
+    if not RE_HASH_ID.match(val):
+        raise SyntaxErrorAxiom(f"Invalid {kind} hash ID '{val}'", line)
+    if val[1:] in C_RESERVED_KEYWORDS:
+        raise SyntaxErrorAxiom(f"Reserved C keyword '{val[1:]}' forbidden as {kind} ID", line)
     return val

+
 def _validate_ident(val: str, role: str, line: int) -> str:
-    if not RE_IDENT.match(val): raise SyntaxErrorAxiom(f"Invalid {role} identifier '{val}'", line)
-    if val in C_RESERVED_KEYWORDS: raise SyntaxErrorAxiom(f"Reserved C keyword '{val}' forbidden as {role}", line)
+    if not RE_IDENT.match(val):
+        raise SyntaxErrorAxiom(f"Invalid {role} identifier '{val}'", line)
+    if val in C_RESERVED_KEYWORDS:
+        raise SyntaxErrorAxiom(f"Reserved C keyword '{val}' forbidden as {role}", line)
     return val

+
 def _validate_expr_hygiene(raw: str, context: str, line: int, allow_hash: bool = False, allow_str_lit: bool = False) -> str:
-    if ";" in raw or "/*" in raw or "*/" in raw or "\\" in raw or "'" in raw or ((not allow_str_lit) and '"' in raw):
-        raise SyntaxErrorAxiom(f"Forbidden C-escape or injection token in {context}: '{raw}'", line)
+    if len(raw.encode("utf-8")) > MAX_LINE_BYTES:
+        raise SyntaxErrorAxiom(f"{context} exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES})", line)
+    if "\n" in raw or "\r" in raw or "\x00" in raw:
+        raise SyntaxErrorAxiom(f"Forbidden newline/NUL character in {context}", line)
+    in_str = False
+    for idx, ch in enumerate(raw):
+        if ch == '"':
+            if not allow_str_lit:
+                raise SyntaxErrorAxiom(f"Unexpected '\"' in {context}: '{raw}'", line)
+            in_str = not in_str
+            continue
+        if ch in ("\\", "'"):
+            raise SyntaxErrorAxiom(f"Forbidden escape/quote token in {context}: '{raw}'", line)
+        if not in_str:
+            if ch == ";" or raw[idx : idx + 2] in ("/*", "*/"):
+                raise SyntaxErrorAxiom(f"Forbidden C-escape or injection token in {context}: '{raw}'", line)
+            if not allow_hash and ch == "#":
+                raise SyntaxErrorAxiom(f"Unexpected '#' character in {context}: '{raw}'", line)
+    if in_str:
+        raise SyntaxErrorAxiom(f"Unterminated string literal in {context}: '{raw}'", line)
     if RE_PREPROC_DIRECTIVE.search(raw):
         raise SyntaxErrorAxiom(f"Forbidden C preprocessor directive in {context}: '{raw}'", line)
-    if not allow_hash and "#" in raw:
-        raise SyntaxErrorAxiom(f"Unexpected '#' character in {context}: '{raw}'", line)
-    if re.search(r"\b(__asm__|__asm|asm|__attribute__|system|popen|execve)\b", raw):
-        raise SyntaxErrorAxiom(f"Forbidden native symbol in {context}: '{raw}'", line)
+    if re.search(r"\b(__asm__|__asm|asm|__attribute__|system|popen|execve|__builtins__|__import__|eval|exec)\b", raw):
+        raise SyntaxErrorAxiom(f"Forbidden native/host symbol in {context}: '{raw}'", line)
     return raw

-def _parse_numeric_literal(s: str) -> Any:
+
+def _parse_numeric_literal(s: str, allow_uint64: bool = True, line: int = 1) -> Any:
     st = s.strip()
     if st.lower().startswith("0x") or st.lower().startswith("-0x"):
-        return int(st, 16)
+        val = int(st, 16)
+        check_int_literal_range(val, allow_uint64=allow_uint64, context="numeric literal")
+        return val
     if "." in st:
-        return float(st)
-    return int(st, 10)
+        fv = float(st)
+        if not (fv == fv and abs(fv) != float("inf")):
+            raise ValueError("Non-finite float literal")
+        return fv
+    val = int(st, 10)
+    check_int_literal_range(val, allow_uint64=allow_uint64, context="numeric literal")
+    return val
+

 class AxiomLexer:
     @staticmethod
     def tokenize(src: str) -> List[LineToken]:
-        if not isinstance(src, str): raise SyntaxErrorAxiom("Source must be a UTF-8 string", 1, 1)
+        if not isinstance(src, str):
+            raise SyntaxErrorAxiom("Source must be a UTF-8 string", 1, 1)
+        try:
+            src_bytes = src.encode("utf-8", errors="strict")
+        except UnicodeEncodeError as exc:
+            raise SyntaxErrorAxiom(f"Invalid UTF-8 surrogate in source: {exc}", 1, 1)
+        if len(src_bytes) > MAX_SOURCE_BYTES:
+            raise SyntaxErrorAxiom(f"Source size ({len(src_bytes)} B) exceeds MAX_SOURCE_BYTES ({MAX_SOURCE_BYTES} B)", 1, 1)
+        tokens: List[LineToken] = []
         for idx, raw_line in enumerate(src.splitlines(), start=1):
+            if len(raw_line.encode("utf-8")) > MAX_LINE_BYTES:
+                raise SyntaxErrorAxiom(f"Line {idx} exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES} B)", idx, 1)
             for col_i, ch in enumerate(raw_line, start=1):
                 code = ord(ch)
                 if (code < 32 and ch not in ("\t", "\r")) or code == 127:
                     raise SyntaxErrorAxiom(f"Forbidden ASCII control character 0x{code:02x}", idx, col_i)
-        tokens: List[LineToken] = []
-        for idx, raw_line in enumerate(src.splitlines(), start=1):
             stripped = raw_line.strip()
-            if not stripped or stripped.startswith("//") or stripped.startswith("# "): continue
+            if not stripped or stripped.startswith("//") or stripped.startswith("# "):
+                continue
             col = len(raw_line) - len(raw_line.lstrip()) + 1
             parts = stripped.split(None, 1)
             tokens.append(LineToken(lead=parts[0], rest=parts[1].strip() if len(parts) > 1 else "", line=idx, col=col))
         return tokens

+
 class AxiomLL1Parser:
     def __init__(self, tokens: List[LineToken]):
         self.tokens = tokens; self.pos = 0
-    def peek(self) -> Optional[LineToken]: return self.tokens[self.pos] if self.pos < len(self.tokens) else None
-    def advance(self) -> LineToken: tok = self.tokens[self.pos]; self.pos += 1; return tok
+
+    def peek(self) -> Optional[LineToken]:
+        return self.tokens[self.pos] if self.pos < len(self.tokens) else None
+
+    def advance(self) -> LineToken:
+        tok = self.tokens[self.pos]; self.pos += 1; return tok
+
     def expect_lead(self, expected: str) -> LineToken:
         tok = self.peek()
-        if tok is None: raise SyntaxErrorAxiom(f"Unexpected EOF; expected '{expected}'", 0, 1)
-        if tok.lead != expected: raise SyntaxErrorAxiom(f"Expected '{expected}', got '{tok.lead}'", tok.line, tok.col)
+        if tok is None:
+            raise SyntaxErrorAxiom(f"Unexpected EOF; expected '{expected}'", 0, 1)
+        if tok.lead != expected:
+            raise SyntaxErrorAxiom(f"Expected '{expected}', got '{tok.lead}'", tok.line, tok.col)
         return self.advance()

     @staticmethod
     def _parse_bracket_list(raw: str, line: int) -> List[str]:
         s = raw.strip()
-        if not (s.startswith("[") and s.endswith("]")): raise SyntaxErrorAxiom(f"Expected '[...]', got '{s}'", line)
+        if not (s.startswith("[") and s.endswith("]")):
+            raise SyntaxErrorAxiom(f"Expected closed '[...]', got '{s}'", line)
         inner = s[1:-1].strip()
-        if not inner: return []
+        if not inner:
+            return []
         items, buf, depth_sq, depth_ang, depth_par = [], [], 0, 0, 0
+        in_str = False
         for idx_c, ch in enumerate(inner):
+            if ch == '"':
+                in_str = not in_str
+                buf.append(ch)
+                continue
+            if in_str:
+                buf.append(ch)
+                continue
             nxt = inner[idx_c + 1] if idx_c + 1 < len(inner) else ""
             prv = inner[idx_c - 1] if idx_c > 0 else ""
-            if ch == "[": depth_sq += 1
+            if ch == "[":
+                depth_sq += 1
             elif ch == "]":
                 depth_sq -= 1
-                if depth_sq < 0: raise SyntaxErrorAxiom(f"Unbalanced ']' in '{s}'", line)
-            elif ch == "(": depth_par += 1
+                if depth_sq < 0:
+                    raise SyntaxErrorAxiom(f"Unbalanced ']' in '{s}'", line)
+            elif ch == "(":
+                depth_par += 1
             elif ch == ")":
                 depth_par -= 1
-                if depth_par < 0: raise SyntaxErrorAxiom(f"Unbalanced ')' in '{s}'", line)
-            elif ch == "<" and nxt != "=": depth_ang += 1
+                if depth_par < 0:
+                    raise SyntaxErrorAxiom(f"Unbalanced ')' in '{s}'", line)
+            elif ch == "<" and nxt != "=":
+                depth_ang += 1
             elif ch == ">" and nxt != "=" and prv not in ("<", ">", "-", "="):
-                if depth_ang > 0: depth_ang -= 1
+                if depth_ang > 0:
+                    depth_ang -= 1
             if ch == "," and depth_sq == 0 and depth_ang == 0 and depth_par == 0:
-                items.append("".join(buf).strip()); buf = []
-            else: buf.append(ch)
-        if depth_sq != 0 or depth_par != 0: raise SyntaxErrorAxiom(f"Unbalanced brackets/parens in '{s}'", line)
-        if buf: items.append("".join(buf).strip())
-        return [x for x in items if x]
+                piece = "".join(buf).strip()
+                if not piece:
+                    raise SyntaxErrorAxiom(f"Empty operand in '{s}'", line)
+                items.append(piece); buf = []
+            else:
+                buf.append(ch)
+        if in_str or depth_sq != 0 or depth_par != 0:
+            raise SyntaxErrorAxiom(f"Unbalanced brackets/parens/quotes in '{s}'", line)
+        tail = "".join(buf).strip()
+        if not tail:
+            raise SyntaxErrorAxiom(f"Trailing comma in '{s}'", line)
+        items.append(tail)
+        return items

     def _parse_params(self, raw: str, line: int) -> List[Tuple[str, str]]:
         out, seen = [], set()
         for item in self._parse_bracket_list(raw, line):
-            if ":" not in item: raise SyntaxErrorAxiom(f"Invalid parameter '{item}'", line)
+            if ":" not in item:
+                raise SyntaxErrorAxiom(f"Invalid parameter '{item}'", line)
             name, typ = item.split(":", 1)
             cname = _validate_ident(name.strip(), "parameter", line)
-            if cname in seen: raise SyntaxErrorAxiom(f"Duplicate parameter '{cname}'", line)
+            if cname in seen:
+                raise SyntaxErrorAxiom(f"Duplicate parameter '{cname}'", line)
             seen.add(cname)
             out.append((cname, _validate_expr_hygiene(typ.strip(), "type annotation", line, allow_hash=True)))
         return out
@@ -160,19 +259,100 @@
                     k, v = item.split(op, 1)
                     budget[_validate_ident(k.strip(), "budget key", line)] = f"{op}{v.strip()}"
                     break
-            else: raise SyntaxErrorAxiom(f"Invalid budget constraint '{item}'", line)
+            else:
+                raise SyntaxErrorAxiom(f"Invalid budget constraint '{item}'", line)
         return budget

     def _parse_test_vector(self, raw: str, line: int) -> TestVector:
         _validate_expr_hygiene(raw, "TEST", line)
-        if "=>" not in raw: raise SyntaxErrorAxiom(f"Invalid TEST vector '{raw}'", line)
+        if "=>" not in raw:
+            raise SyntaxErrorAxiom(f"Invalid TEST vector '{raw}'", line)
         lhs, rhs = raw.split("=>", 1)
         try:
-            in_vals = [_parse_numeric_literal(x) for x in self._parse_bracket_list(lhs.strip(), line)]
-            exp_val = _parse_numeric_literal(rhs.strip())
+            in_vals = [_parse_numeric_literal(x, allow_uint64=True, line=line) for x in self._parse_bracket_list(lhs.strip(), line)]
+            exp_val = _parse_numeric_literal(rhs.strip(), allow_uint64=True, line=line)
             return TestVector(inputs=in_vals, expected=exp_val, raw=raw.strip())
-        except ValueError as exc:
-            raise SyntaxErrorAxiom(f"TEST vector must use numeric literals: {exc}", line)
+        except (ValueError, SafeExprError) as exc:
+            raise SyntaxErrorAxiom(f"TEST vector must use in-range numeric literals: {exc}", line)
+
+    @classmethod
+    def _validate_opcode_syntax(cls, op: str, args: str, line: int) -> None:
+        """RT-02: Enforces balanced delimiters and strict operand structure per opcode."""
+        try:
+            check_balanced_delimiters(args, context=f"opcode {op}")
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), line)
+
+        if op in UNARY_BRACKET_OPS:
+            items = cls._parse_bracket_list(args, line)
+            if op in ("BYTES_VIEW", "DEC_TO_FLOAT"):
+                if len(items) not in (1, 2, 3):
+                    raise SyntaxErrorAxiom(f"Opcode '{op}' arity mismatch, got {len(items)}", line)
+            elif len(items) != 1:
+                raise SyntaxErrorAxiom(f"Opcode '{op}' requires [arg] (1 operand), got {len(items)}", line)
+        elif op in BINARY_BRACKET_OPS:
+            items = cls._parse_bracket_list(args, line)
+            if op == "INT_TO_DEC":
+                if len(items) not in (1, 2):
+                    raise SyntaxErrorAxiom(f"Opcode 'INT_TO_DEC' requires 1 or 2 operands, got {len(items)}", line)
+            elif len(items) != 2:
+                raise SyntaxErrorAxiom(f"Opcode '{op}' requires [a, b] (2 operands), got {len(items)}", line)
+        elif op in TERNARY_BRACKET_OPS:
+            items = cls._parse_bracket_list(args, line)
+            if len(items) != 3:
+                raise SyntaxErrorAxiom(f"Opcode '{op}' requires [a, b, c] (3 operands), got {len(items)}", line)
+        elif op == "PROJECT":
+            items = cls._parse_bracket_list(args, line)
+            if len(items) != 2:
+                raise SyntaxErrorAxiom(f"PROJECT requires [src, field_or_idx], got {len(items)}", line)
+        elif op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
+            items = cls._parse_bracket_list(args, line)
+            if len(items) not in (2, 3):
+                raise SyntaxErrorAxiom(f"Collection opcode '{op}' requires 2 or 3 bracketed operands, got {len(items)}", line)
+        elif op in ("CALL", "HOLE", "INFER", "SPAWN"):
+            idx_b = args.find("[")
+            if idx_b <= 0 or not args.endswith("]"):
+                raise SyntaxErrorAxiom(f"Opcode '{op}' requires '<target> [args...]', got '{args}'", line)
+            tgt = args[:idx_b].strip()
+            if not tgt or " " in tgt:
+                raise SyntaxErrorAxiom(f"Malformed target '{tgt}' in '{op}'", line)
+            cls._parse_bracket_list(args[idx_b:], line)
+        elif op == "GUARD":
+            if "ELSE" not in args:
+                raise SyntaxErrorAxiom(f"GUARD requires '(cond) ELSE RET <expr>', got '{args}'", line)
+            cond_s, else_s = args.split("ELSE", 1)
+            cond_s, else_s = cond_s.strip(), else_s.strip()
+            if not (cond_s.startswith("(") and cond_s.endswith(")")):
+                raise SyntaxErrorAxiom(f"GUARD condition must be parenthesized '(...)', got '{cond_s}'", line)
+            if not else_s.startswith("RET "):
+                raise SyntaxErrorAxiom(f"GUARD ELSE branch must start with 'RET ', got '{else_s}'", line)
+        elif op == "GATE":
+            if "REQUIRE" not in args or "ELSE" not in args:
+                raise SyntaxErrorAxiom(f"GATE requires '%reg REQUIRE (...) ELSE RET ...', got '{args}'", line)
+            head_s, tail_s = args.split("REQUIRE", 1)
+            req_s, else_s = tail_s.split("ELSE", 1)
+            req_s, else_s = req_s.strip(), else_s.strip()
+            if not head_s.strip():
+                raise SyntaxErrorAxiom("GATE missing source operand", line)
+            if not (req_s.startswith("(") and req_s.endswith(")")):
+                raise SyntaxErrorAxiom(f"GATE REQUIRE clause must be parenthesized '(...)', got '{req_s}'", line)
+            if not else_s.startswith("RET "):
+                raise SyntaxErrorAxiom(f"GATE ELSE branch must start with 'RET ', got '{else_s}'", line)
+        elif op == "MATCH":
+            idx_b = args.find("[")
+            if idx_b <= 0 or not args.endswith("]"):
+                raise SyntaxErrorAxiom(f"MATCH requires '<scrutinee> [Variant(v) => expr, ...]', got '{args}'", line)
+            cls._parse_bracket_list(args[idx_b:], line)
+        elif op == "CONSTRUCT":
+            if RE_UNION_CONSTRUCT.match(args):
+                return
+            idx_b = args.find("[")
+            if idx_b <= 0 or not args.endswith("]"):
+                raise SyntaxErrorAxiom(f"CONSTRUCT requires '<Kind> [...]' or '#Union.Variant(x)', got '{args}'", line)
+            cls._parse_bracket_list(args[idx_b:], line)
+        elif op in ("CONST", "VAL"):
+            if not args or args.startswith("[") or args.endswith("]"):
+                raise SyntaxErrorAxiom(f"Invalid '{op}' operand '{args}'", line)

     def parse_program(self) -> ProgramAST:
         hdr = self.expect_lead("!AXIOM")
@@ -204,14 +384,23 @@
         while self.peek() and self.peek().lead == "RULE:":
             rt = self.advance(); rules.append(_validate_expr_hygiene(rt.rest, "RULE", rt.line))
         kind, fields, variants = "ALIAS", [], []
-        if base_v.startswith("Record[") and base_v.endswith("]"):
+        if base_v.startswith("Record["):
+            if not base_v.endswith("]"):
+                raise SyntaxErrorAxiom(f"Unclosed Record[...] in BASE: '{base_v}'", base_tok.line)
             kind = "RECORD"; fields = self._parse_params(base_v[len("Record"):], base_tok.line)
-        elif base_v.startswith("Union[") and base_v.endswith("]"):
+        elif base_v.startswith("Union["):
+            if not base_v.endswith("]"):
+                raise SyntaxErrorAxiom(f"Unclosed Union[...] in BASE: '{base_v}'", base_tok.line)
             kind = "UNION"
             for item in self._parse_bracket_list(base_v[len("Union"):], base_tok.line):
-                if ":" in item: vn, vt = item.split(":", 1); variants.append((_validate_ident(vn.strip(), "union variant", base_tok.line), vt.strip()))
-                else: variants.append((_validate_ident(item.strip(), "union variant", base_tok.line), None))
-        elif base_v.startswith("Enum[") and base_v.endswith("]"):
+                if ":" in item:
+                    vn, vt = item.split(":", 1)
+                    variants.append((_validate_ident(vn.strip(), "union variant", base_tok.line), vt.strip()))
+                else:
+                    variants.append((_validate_ident(item.strip(), "union variant", base_tok.line), None))
+        elif base_v.startswith("Enum["):
+            if not base_v.endswith("]"):
+                raise SyntaxErrorAxiom(f"Unclosed Enum[...] in BASE: '{base_v}'", base_tok.line)
             kind = "ENUM"
             for item in self._parse_bracket_list(base_v[len("Enum"):], base_tok.line):
                 variants.append((_validate_ident(item.strip(), "enum variant", base_tok.line), None))
@@ -233,28 +422,49 @@
         spec = SpecBlock()
         while self.peek() and self.peek().lead in {"PRE:", "POST:", "INV:", "TEST:"}:
             t = self.advance()
-            if t.lead == "TEST:": spec.tests.append(self._parse_test_vector(t.rest, t.line))
+            if t.lead == "TEST:":
+                spec.tests.append(self._parse_test_vector(t.rest, t.line))
             else:
                 _validate_expr_hygiene(t.rest, t.lead, t.line)
                 if t.lead == "PRE:": spec.pre.append(t.rest)
                 elif t.lead == "POST:": spec.post.append(t.rest)
                 elif t.lead == "INV:": spec.inv.append(t.rest)
+                if len(spec.pre) + len(spec.post) + len(spec.inv) > MAX_CONJUNCTS:
+                    raise SyntaxErrorAxiom(f"SPEC clause count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS})", t.line)
         return spec

     def _parse_body(self) -> Tuple[List[Instruction], str]:
         self.expect_lead("BODY:")
         instrs: List[Instruction] = []
+        seen_regs: Set[str] = set()
         while self.peek() and self.peek().lead.startswith("%"):
             t = self.advance()
-            if not RE_REG.match(t.lead): raise SyntaxErrorAxiom(f"Invalid SSA register '{t.lead}'", t.line, t.col)
-            if not t.rest.startswith("="): raise SyntaxErrorAxiom(f"Expected '=' after '{t.lead}'", t.line, t.col)
+            if not RE_REG.match(t.lead):
+                raise SyntaxErrorAxiom(f"Invalid SSA register '{t.lead}'", t.line, t.col)
+            if t.lead[1:] in C_RESERVED_KEYWORDS:
+                raise SyntaxErrorAxiom(f"Reserved C keyword '{t.lead[1:]}' forbidden as SSA register name", t.line, t.col)
+            if t.lead in seen_regs:
+                raise SyntaxErrorAxiom(f"SSA violation: duplicate register definition '{t.lead}'", t.line, t.col)
+            seen_regs.add(t.lead)
+            if not t.rest.startswith("="):
+                raise SyntaxErrorAxiom(f"Expected '=' after '{t.lead}'", t.line, t.col)
             rhs = t.rest[1:].strip(); parts = rhs.split(None, 1)
-            if not parts: raise SyntaxErrorAxiom(f"Missing opcode for '{t.lead}'", t.line, t.col)
+            if not parts:
+                raise SyntaxErrorAxiom(f"Missing opcode for '{t.lead}'", t.line, t.col)
             op = parts[0]
-            if op not in VALID_OPCODES: raise SyntaxErrorAxiom(f"Unknown opcode '{op}' (not in AX-SPEC-004 / Phase 9 ISA)", t.line, t.col)
+            if op not in VALID_OPCODES:
+                raise SyntaxErrorAxiom(f"Unknown opcode '{op}'", t.line, t.col)
             args = parts[1].strip() if len(parts) > 1 else ""
-            _validate_expr_hygiene(args, f"opcode {op}", t.line, allow_hash=(op in ("INFER", "HOLE", "CALL", "CONSTRUCT", "MATCH", "SPAWN", "MAP", "PAR_MAP", "FILTER", "FOLD", "PROJECT", "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW")), allow_str_lit=(op in ("CONST", "VAL", "CONSTRUCT", "CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW", "CALL")))
+            _validate_expr_hygiene(
+                args, f"opcode {op}", t.line,
+                allow_hash=(op in ("INFER", "HOLE", "CALL", "CONSTRUCT", "MATCH", "SPAWN", "MAP", "PAR_MAP", "FILTER", "FOLD", "PROJECT", "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW")),
+                allow_str_lit=(op in ("CONST", "VAL", "CONSTRUCT", "CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW", "CALL")),
+            )
             if op == "LOOP":
+                try:
+                    check_balanced_delimiters(args, context="LOOP")
+                except SafeExprError as exc:
+                    raise SyntaxErrorAxiom(str(exc), t.line, t.col)
                 lp = parse_loop_args(args)
                 if lp is None:
                     raise SyntaxErrorAxiom(
@@ -265,9 +475,15 @@
                     _validate_ident(vn, "LOOP state variable", t.line)
                 for vn, _ in lp.steps:
                     _validate_ident(vn, "LOOP step variable", t.line)
+            else:
+                self._validate_opcode_syntax(op, args, t.line)
             instrs.append(Instruction(reg=t.lead, op=op, args=args, span=SourceSpan(t.line, t.col)))
         ret_tok = self.expect_lead("RET")
         _validate_expr_hygiene(ret_tok.rest, "RET", ret_tok.line, allow_hash=True, allow_str_lit=True)
+        try:
+            check_balanced_delimiters(ret_tok.rest, context="RET")
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), ret_tok.line, ret_tok.col)
         return instrs, ret_tok.rest

     def _parse_optional_domain(self) -> Optional[str]:
@@ -281,7 +497,8 @@
     def _parse_optional_tier(self) -> str:
         if self.peek() and self.peek().lead == "TIER:":
             t = self.advance(); tier = t.rest.strip()
-            if tier not in VALID_TIERS: raise SyntaxErrorAxiom(f"Invalid TIER '{tier}'", t.line, t.col)
+            if tier not in VALID_TIERS:
+                raise SyntaxErrorAxiom(f"Invalid TIER '{tier}'", t.line, t.col)
             return tier
         return "SMT_PROVED"

@@ -291,7 +508,8 @@
         in_tok, out_tok, caps_tok, bud_tok = self.expect_lead("IN:"), self.expect_lead("OUT:"), self.expect_lead("CAPS:"), self.expect_lead("BUDGET:")
         dom = self._parse_optional_domain()
         tier = self._parse_optional_tier()
-        if dom is None: dom = self._parse_optional_domain()
+        if dom is None:
+            dom = self._parse_optional_domain()
         spec = self._parse_spec(); body, ret_expr = self._parse_body()
         return NodeDecl(
             name=nid, inputs=self._parse_params(in_tok.rest, in_tok.line),
@@ -308,12 +526,16 @@
         out_v = _validate_expr_hygiene(out_tok.rest, "@infer OUT", out_tok.line, allow_hash=True)
         if "Origin:Model" not in out_v or "Conf>=" not in out_v:
             raise SyntaxErrorAxiom(f"@infer OUT must declare '<Origin:Model, Conf>=X>': got '{out_v}'", out_tok.line)
-        try: min_conf = float(out_v.split("Conf>=", 1)[1].split(">", 1)[0].strip())
-        except (IndexError, ValueError) as exc: raise SyntaxErrorAxiom(f"Invalid @infer confidence: {exc}", out_tok.line)
-        if not (0.0 <= min_conf <= 1.0): raise SyntaxErrorAxiom(f"@infer confidence {min_conf} out of range", out_tok.line)
+        try:
+            min_conf = float(out_v.split("Conf>=", 1)[1].split(">", 1)[0].strip())
+        except (IndexError, ValueError) as exc:
+            raise SyntaxErrorAxiom(f"Invalid @infer confidence: {exc}", out_tok.line)
+        if not (0.0 <= min_conf <= 1.0):
+            raise SyntaxErrorAxiom(f"@infer confidence {min_conf} out of range", out_tok.line)
         model_tok, bud_tok, prompt_tok, verify_tok, fb_tok = self.expect_lead("MODEL:"), self.expect_lead("BUDGET:"), self.expect_lead("PROMPT:"), self.expect_lead("VERIFY:"), self.expect_lead("FALLBACK:")
         if not (prompt_tok.rest.startswith('"') and prompt_tok.rest.endswith('"') and len(prompt_tok.rest) >= 2):
             raise SyntaxErrorAxiom("@infer PROMPT must be quoted", prompt_tok.line)
+        _validate_expr_hygiene(prompt_tok.rest, "@infer PROMPT", prompt_tok.line, allow_hash=True, allow_str_lit=True)
         return InferDecl(
             name=iid, inputs=self._parse_params(in_tok.rest, in_tok.line), out_type=out_v, min_conf=min_conf,
             model_selector=_validate_expr_hygiene(model_tok.rest, "MODEL", model_tok.line),
@@ -328,7 +550,8 @@
         in_tok, out_tok, caps_tok, bud_tok = self.expect_lead("IN:"), self.expect_lead("OUT:"), self.expect_lead("CAPS:"), self.expect_lead("BUDGET:")
         dom = self._parse_optional_domain()
         tier = self._parse_optional_tier()
-        if dom is None: dom = self._parse_optional_domain()
+        if dom is None:
+            dom = self._parse_optional_domain()
         spec = self._parse_spec()
         return HoleDecl(
             name=hid, inputs=self._parse_params(in_tok.rest, in_tok.line),
@@ -339,7 +562,8 @@

     def _parse_fill(self) -> FillDecl:
         tok = self.expect_lead("@fill")
-        if " BY " not in tok.rest: raise SyntaxErrorAxiom(f"@fill requires 'BY Agent[...]': got '{tok.rest}'", tok.line)
+        if " BY " not in tok.rest:
+            raise SyntaxErrorAxiom(f"@fill requires 'BY Agent[...]': got '{tok.rest}'", tok.line)
         hole_name, agent_meta = tok.rest.split(" BY ", 1)
         body, ret_expr = self._parse_body()
         return FillDecl(
@@ -396,20 +620,477 @@
             )
         if not RE_MERKLE_REF.match(mref):
             raise SyntaxErrorAxiom(
-                f"@import forbids mutable names/paths; must use canonical Merkle hash (#h_<12hex> or #pkg_<16hex>), got '{mref}'",
+                f"@import forbids mutable names/paths; must use canonical Merkle hash, got '{mref}'",
                 tok.line, tok.col,
             )
-        if mref.startswith("#pkg_") and alias is not None:
-            raise SyntaxErrorAxiom("@import #pkg_<16hex> imports a whole package and cannot use 'AS #alias'", tok.line, tok.col)
+        if mref.startswith(("#pkg_", "#pkg3_")) and alias is not None:
+            raise SyntaxErrorAxiom("@import package cannot use 'AS #alias'", tok.line, tok.col)
         return ImportDecl(merkle_ref=mref, alias=alias, span=SourceSpan(tok.line, tok.col))

     def _parse_equiv(self) -> EquivDecl:
         tok = self.expect_lead("@equiv"); parts = tok.rest.split()
-        if len(parts) != 2: raise SyntaxErrorAxiom(f"@equiv requires '#a #b': got '{tok.rest}'", tok.line)
+        if len(parts) != 2:
+            raise SyntaxErrorAxiom(f"@equiv requires '#a #b': got '{tok.rest}'", tok.line)
         return EquivDecl(
             node_a=_validate_hash_id(parts[0], "@equiv node_a", tok.line),
             node_b=_validate_hash_id(parts[1], "@equiv node_b", tok.line), span=SourceSpan(tok.line, tok.col),
         )

-def parse_l1(src: str) -> ProgramAST:
-    return AxiomLL1Parser(AxiomLexer.tokenize(src)).parse_program()
+
+def _validate_type_expr_wellformed(
+    type_str: str,
+    known_types: Set[str],
+    line: int,
+    allow_cap_param: bool = False,
+) -> None:
+    """P1-04: Rejects unknown types or garbage tokens in IN:, OUT:, and @type BASE:."""
+    s = type_str.strip()
+    if not s:
+        raise SyntaxErrorAxiom("Empty type expression", line)
+    if allow_cap_param and s.startswith("@cap#"):
+        _validate_hash_id("#" + s[len("@cap#"):], "@cap parameter", line)
+        return
+
+    origin_idx = s.find("<Origin:")
+    core_t = s[:origin_idx].strip() if origin_idx != -1 else s
+    if origin_idx != -1:
+        ann = s[origin_idx:]
+        if not (ann.endswith(">") and ann.startswith(("<Origin:External", "<Origin:Model"))):
+            raise SyntaxErrorAxiom(f"Malformed epistemic annotation '{ann}' in type '{s}'", line)
+
+    if core_t in BUILTIN_PRIMITIVE_TYPES:
+        return
+    if core_t.startswith("Decimal<") and core_t.endswith(">"):
+        if parse_decimal_scale(core_t) is None:
+            raise SyntaxErrorAxiom(f"Invalid Decimal scale in '{core_t}' (must be 0..6)", line)
+        return
+    if core_t.startswith("#"):
+        _validate_hash_id(core_t, "type reference", line)
+        if core_t not in known_types:
+            raise SyntaxErrorAxiom(f"Unknown @type '{core_t}'", line)
+        return
+    if core_t.startswith(("List<", "Array<", "Stream<")) and core_t.endswith(">"):
+        inner_t = core_t[core_t.find("<") + 1 : -1].strip()
+        _validate_type_expr_wellformed(inner_t, known_types, line)
+        return
+    if core_t.startswith("Map<") and core_t.endswith(">"):
+        parts = AxiomLL1Parser._parse_bracket_list("[" + core_t[4:-1] + "]", line)
+        if len(parts) != 2:
+            raise SyntaxErrorAxiom(f"Map<K, V> requires 2 type arguments: got '{core_t}'", line)
+        _validate_type_expr_wellformed(parts[0], known_types, line)
+        _validate_type_expr_wellformed(parts[1], known_types, line)
+        return
+    if core_t.startswith("Record[") and core_t.endswith("]"):
+        for item in AxiomLL1Parser._parse_bracket_list(core_t[len("Record"):], line):
+            if ":" not in item:
+                raise SyntaxErrorAxiom(f"Malformed Record field '{item}'", line)
+            fn, ft = item.split(":", 1)
+            _validate_ident(fn.strip(), "Record field", line)
+            _validate_type_expr_wellformed(ft.strip(), known_types, line)
+        return
+    if core_t.startswith("Union[") and core_t.endswith("]"):
+        for item in AxiomLL1Parser._parse_bracket_list(core_t[len("Union"):], line):
+            if ":" in item:
+                vn, vt = item.split(":", 1)
+                _validate_ident(vn.strip(), "Union variant", line)
+                _validate_type_expr_wellformed(vt.strip(), known_types, line)
+            else:
+                _validate_ident(item.strip(), "Union variant", line)
+        return
+    if core_t.startswith("Enum[") and core_t.endswith("]"):
+        for item in AxiomLL1Parser._parse_bracket_list(core_t[len("Enum"):], line):
+            _validate_ident(item.strip(), "Enum variant", line)
+        return
+
+    raise SyntaxErrorAxiom(f"Unknown or malformed type '{type_str}'", line)
+
+
+def _collect_variant_ctors(prog: ProgramAST) -> Set[str]:
+    ctors: Set[str] = {"Approved", "Rejected", "Ok", "Err", "Escalated", "Return"}
+    for t in prog.types:
+        for vn, _ in t.variants:
+            ctors.add(vn)
+    return ctors
+
+
+def _validate_capsule_symbols(
+    body: List[Instruction],
+    ret_expr: str,
+    param_names: Set[str],
+    cap_handles: Set[str],
+    spec: Optional[SpecBlock],
+    allow_float: bool,
+    allow_uint64: bool,
+    known_types: Set[str],
+    ctors: Set[str],
+    line_base: int,
+) -> None:
+    """P1-03 & P1-04: Enforces complete symbol scope & literal bounds across SPEC, BODY, and RET."""
+    if spec is not None:
+        for pre in spec.pre:
+            try:
+                validate_general_expr_ast(pre, param_names, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="PRE")
+            except SafeExprError as exc:
+                raise SyntaxErrorAxiom(str(exc), line_base)
+        for post in spec.post:
+            try:
+                validate_general_expr_ast(post, param_names | {"OUT"}, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="POST")
+            except SafeExprError as exc:
+                raise SyntaxErrorAxiom(str(exc), line_base)
+        loop_vars: Set[str] = set()
+        for ins in body:
+            if ins.op == "LOOP":
+                lp = parse_loop_args(ins.args)
+                if lp:
+                    loop_vars.update(k for k, _ in lp.inits)
+        for inv in spec.inv:
+            try:
+                validate_general_expr_ast(inv, param_names | loop_vars, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="INV")
+            except SafeExprError as exc:
+                raise SyntaxErrorAxiom(str(exc), line_base)
+
+    in_scope: Set[str] = set(param_names)
+    defined_regs: Set[str] = set()
+    for ins in body:
+        ln = ins.span.line if ins.span else line_base
+        if not RE_REG.match(ins.reg) or ins.reg[1:] in C_RESERVED_KEYWORDS:
+            raise SyntaxErrorAxiom(f"Invalid SSA register '{ins.reg}'", ln)
+        if ins.reg in defined_regs:
+            raise SyntaxErrorAxiom(f"Duplicate SSA register '{ins.reg}'", ln)
+        if ins.op not in VALID_OPCODES:
+            raise SyntaxErrorAxiom(f"Unknown opcode '{ins.op}'", ln)
+        _validate_expr_hygiene(
+            ins.args, f"opcode {ins.op}", ln,
+            allow_hash=(ins.op in ("INFER", "HOLE", "CALL", "CONSTRUCT", "MATCH", "SPAWN", "MAP", "PAR_MAP", "FILTER", "FOLD", "PROJECT", "LEN", "SLICE", "CONCAT", "FIND", "PARSE_INT", "BYTES_VIEW")),
+            allow_str_lit=(ins.op in ("CONST", "VAL", "CONSTRUCT", "CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW", "CALL")),
+        )
+        op, args = ins.op, ins.args.strip()
+        try:
+            if op == "LOOP":
+                lp = parse_loop_args(args)
+                if lp is None:
+                    raise SyntaxErrorAxiom(f"Malformed LOOP '{args}'", ln)
+                lvars = {k for k, _ in lp.inits}
+                if {k for k, _ in lp.steps} != lvars:
+                    raise SyntaxErrorAxiom("LOOP STEP variables must match LOOP init variables", ln)
+                for _, init_e in lp.inits:
+                    validate_general_expr_ast(init_e, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP INIT")
+                validate_general_expr_ast(lp.cond, in_scope | lvars, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP WHILE")
+                for _, step_e in lp.steps:
+                    validate_general_expr_ast(step_e, in_scope | lvars, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP STEP")
+                validate_general_expr_ast(lp.yield_expr, in_scope | lvars, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="LOOP YIELD")
+            else:
+                AxiomLL1Parser._validate_opcode_syntax(op, args, ln)
+                if op in ("CONST", "VAL"):
+                    validate_general_expr_ast(args, in_scope if op == "VAL" else set(), allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=op)
+                elif op in UNARY_BRACKET_OPS | BINARY_BRACKET_OPS | TERNARY_BRACKET_OPS:
+                    for item in AxiomLL1Parser._parse_bracket_list(args, ln):
+                        validate_general_expr_ast(item, in_scope, allow_float=allow_float, allow_str=(op in ("CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW")), allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=op)
+                elif op == "PROJECT":
+                    items = AxiomLL1Parser._parse_bracket_list(args, ln)
+                    validate_general_expr_ast(items[0], in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="PROJECT src")
+                elif op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
+                    items = AxiomLL1Parser._parse_bracket_list(args, ln)
+                    for it in items:
+                        if it.startswith("#"):
+                            _validate_hash_id(it, f"{op} target", ln)
+                        else:
+                            validate_general_expr_ast(it, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=op)
+                elif op in ("CALL", "HOLE", "INFER", "SPAWN"):
+                    idx_b = args.find("[")
+                    tgt = args[:idx_b].strip()
+                    if tgt.startswith("#"):
+                        _validate_hash_id(tgt, f"{op} target", ln)
+                    elif "." in tgt:
+                        ch_name, op_nm = tgt.split(".", 1)
+                        _validate_ident(ch_name, "capability handle", ln)
+                        _validate_ident(op_nm, "capability op", ln)
+                    for it in AxiomLL1Parser._parse_bracket_list(args[idx_b:], ln):
+                        validate_general_expr_ast(it, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=f"{op} arg")
+                elif op == "GUARD":
+                    cond_s, else_s = args.split("ELSE", 1)
+                    validate_general_expr_ast(cond_s.strip(), in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="GUARD cond")
+                    ret_s = else_s.strip()[4:].strip()
+                    validate_general_expr_ast(ret_s, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="GUARD_RET")
+                elif op == "GATE":
+                    head_s, tail_s = args.split("REQUIRE", 1)
+                    req_s, else_s = tail_s.split("ELSE", 1)
+                    src_tok = head_s.strip()
+                    validate_general_expr_ast(src_tok, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="GATE src")
+                    gate_syms = set(in_scope) | {"Conf", "val", "OUT", "risk", "amount", "vendor"}
+                    validate_general_expr_ast(req_s.strip(), gate_syms, allow_float=True, allow_uint64=allow_uint64, allow_Constructors=ctors, context="GATE REQUIRE")
+                    ret_s = else_s.strip()[4:].strip()
+                    validate_general_expr_ast(ret_s, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_Constructors=ctors, context="GATE_RET")
+                elif op == "MATCH":
+                    idx_b = args.find("[")
+                    scrut = args[:idx_b].strip()
+                    validate_general_expr_ast(scrut, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="MATCH scrutinee")
+                    for arm in AxiomLL1Parser._parse_bracket_list(args[idx_b:], ln):
+                        if "=>" not in arm:
+                            raise SyntaxErrorAxiom(f"Malformed MATCH arm '{arm}'", ln)
+                        pat, rhs_a = arm.split("=>", 1)
+                        m_p = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)(?:\(([A-Za-z_][A-Za-z0-9_]*)\))?", pat.strip())
+                        if not m_p:
+                            raise SyntaxErrorAxiom(f"Malformed MATCH pattern '{pat.strip()}'", ln)
+                        arm_scope = set(in_scope)
+                        if m_p.group(2):
+                            _validate_ident(m_p.group(2), "MATCH binding", ln)
+                            arm_scope.add(m_p.group(2))
+                        validate_general_expr_ast(rhs_a.strip(), arm_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="MATCH arm")
+                elif op == "CONSTRUCT":
+                    m_uc = RE_UNION_CONSTRUCT.match(args)
+                    if m_uc:
+                        u_tid, u_var, u_pay = m_uc.group(1), m_uc.group(2), m_uc.group(3)
+                        _validate_hash_id(u_tid, "CONSTRUCT Union", ln)
+                        _validate_ident(u_var, "CONSTRUCT Union variant", ln)
+                        if u_tid not in known_types:
+                            raise SyntaxErrorAxiom(f"CONSTRUCT references unknown @type '{u_tid}'", ln)
+                        if u_pay is not None and u_pay.strip():
+                            validate_general_expr_ast(u_pay.strip(), in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="CONSTRUCT Union payload")
+                    else:
+                        idx_b = args.find("[")
+                        kind = args[:idx_b].strip()
+                        items = AxiomLL1Parser._parse_bracket_list(args[idx_b:], ln)
+                        if kind.startswith("#"):
+                            _validate_hash_id(kind, "CONSTRUCT Record", ln)
+                            if kind not in known_types:
+                                raise SyntaxErrorAxiom(f"CONSTRUCT references unknown @type '{kind}'", ln)
+                            for it in items:
+                                if ":" not in it:
+                                    raise SyntaxErrorAxiom(f"Record CONSTRUCT requires 'field: expr', got '{it}'", ln)
+                                fn_s, fv_s = it.split(":", 1)
+                                _validate_ident(fn_s.strip(), "Record field", ln)
+                                validate_general_expr_ast(fv_s.strip(), in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="CONSTRUCT field")
+                        elif kind == "Map":
+                            for it in items:
+                                if ":" not in it:
+                                    raise SyntaxErrorAxiom(f"Map CONSTRUCT requires 'k: v', got '{it}'", ln)
+                                ks, vs = it.split(":", 1)
+                                validate_general_expr_ast(ks.strip(), in_scope, allow_uint64=allow_uint64, context="Map key")
+                                validate_general_expr_ast(vs.strip(), in_scope, allow_uint64=allow_uint64, context="Map val")
+                        elif kind in ("Slice", "Fill", "Bytes"):
+                            for it in items:
+                                validate_general_expr_ast(it, in_scope, allow_float=allow_float, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context=f"CONSTRUCT {kind}")
+                        else:
+                            raise SyntaxErrorAxiom(f"Unknown CONSTRUCT kind '{kind}'", ln)
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), ln)
+
+        defined_regs.add(ins.reg)
+        in_scope.add(ins.reg)
+
+    _validate_expr_hygiene(ret_expr, "RET", line_base, allow_hash=True, allow_str_lit=True)
+    try:
+        validate_general_expr_ast(ret_expr, in_scope, allow_float=allow_float, allow_str=True, allow_uint64=allow_uint64, allow_qconst=True, allow_Constructors=ctors, context="RET")
+    except SafeExprError as exc:
+        raise SyntaxErrorAxiom(str(exc), line_base)
+
+
+def validate_wellformed_ast(prog: ProgramAST) -> ProgramAST:
+    """
+    Phase 18 (`P1-03`, `P1-04`, `P2-06`): Complete post-L1 and post-L0 AST & Symbol-Table Validator.
+    """
+    if prog.version != "v0.1" or prog.profile not in VALID_PROFILES:
+        raise SyntaxErrorAxiom(f"Invalid program version/profile: {prog.version} {prog.profile}", 1)
+
+    seen_types: Set[str] = set()
+    for t in prog.types:
+        ln = t.span.line if t.span else 1
+        _validate_hash_id(t.name, "@type", ln)
+        if t.name in seen_types:
+            raise SyntaxErrorAxiom(f"Duplicate @type declaration '{t.name}'", ln)
+        seen_types.add(t.name)
+
+    for t in prog.types:
+        ln = t.span.line if t.span else 1
+        _validate_expr_hygiene(t.base, "@type BASE", ln, allow_hash=True)
+        _validate_type_expr_wellformed(t.base, seen_types, ln)
+        for r in t.rules:
+            _validate_expr_hygiene(r, "@type RULE", ln)
+            try:
+                validate_general_expr_ast(r, {"self"}, allow_float=True, allow_uint64=True, context="@type RULE")
+            except SafeExprError as exc:
+                raise SyntaxErrorAxiom(str(exc), ln)
+        if t.kind == "RECORD":
+            for fld_n, fld_t in t.fields:
+                _validate_ident(fld_n, "Record field", ln)
+                _validate_type_expr_wellformed(fld_t, seen_types, ln)
+
+    for c in prog.caps:
+        ln = c.span.line if c.span else 1
+        _validate_hash_id(c.name, "@cap", ln)
+        for op_a in c.allow:
+            _validate_ident(op_a, "@cap ALLOW", ln)
+        for op_d in c.deny:
+            _validate_ident(op_d, "@cap DENY", ln)
+
+    seen_externs: Set[str] = set()
+    for e in prog.externs:
+        ln = e.span.line if e.span else 1
+        _validate_hash_id(e.name, "@extern", ln)
+        if e.name in seen_externs:
+            raise SyntaxErrorAxiom(f"Duplicate @extern declaration '{e.name}'", ln)
+        seen_externs.add(e.name)
+        _validate_hash_id(e.cap, "@extern CAP", ln)
+        _validate_ident(e.op, "@extern OP", ln)
+        _validate_ident(e.symbol, "@extern SYMBOL", ln)
+        if e.abi not in ("C", "WASI"):
+            raise SyntaxErrorAxiom(f"Invalid @extern ABI '{e.abi}'", ln)
+        for pn, pt in e.inputs:
+            _validate_ident(pn, "@extern param", ln)
+            _validate_type_expr_wellformed(pt, seen_types, ln)
+        if "Origin:External" not in e.out_type:
+            raise SyntaxErrorAxiom(f"@extern '{e.name}' OUT must declare <Origin:External>", ln)
+        _validate_type_expr_wellformed(e.out_type, seen_types, ln)
+
+    seen_infers: Set[str] = set()
+    ctors = _collect_variant_ctors(prog)
+    for inf in prog.infers:
+        ln = inf.span.line if inf.span else 1
+        _validate_hash_id(inf.name, "@infer", ln)
+        if inf.name in seen_infers:
+            raise SyntaxErrorAxiom(f"Duplicate @infer declaration '{inf.name}'", ln)
+        seen_infers.add(inf.name)
+        for pn, pt in inf.inputs:
+            _validate_ident(pn, "@infer param", ln)
+            _validate_type_expr_wellformed(pt, seen_types, ln)
+        base_inf_out = inf.out_type.split("<Origin:Model", 1)[0].strip()
+        _validate_type_expr_wellformed(base_inf_out, seen_types, ln)
+        _validate_expr_hygiene(inf.verify, "@infer VERIFY", ln)
+        _validate_expr_hygiene(inf.fallback, "@infer FALLBACK", ln)
+        try:
+            validate_general_expr_ast(inf.verify, {"OUT"} | {pn for pn, _ in inf.inputs}, allow_float=True, allow_Constructors=ctors, context="@infer VERIFY")
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), ln)
+
+    seen_holes: Dict[str, HoleDecl] = {}
+    for h in prog.holes:
+        ln = h.span.line if h.span else 1
+        _validate_hash_id(h.name, "?hole", ln)
+        if h.name in seen_holes:
+            raise SyntaxErrorAxiom(f"Duplicate ?hole declaration '{h.name}'", ln)
+        seen_holes[h.name] = h
+        if h.proof_tier not in VALID_TIERS:
+            raise SyntaxErrorAxiom(f"Invalid ?hole TIER '{h.proof_tier}'", ln)
+        pnames: Set[str] = set()
+        for pn, pt in h.inputs:
+            _validate_ident(pn, "?hole param", ln)
+            _validate_type_expr_wellformed(pt, seen_types, ln, allow_cap_param=True)
+            if not pt.startswith("@cap#"):
+                pnames.add(pn)
+        _validate_type_expr_wellformed(h.out_type, seen_types, ln)
+        eff = effective_domain(h, prog.profile)
+        allow_fp = eff in ("@tensor", "@finance") or any(is_tensor_type(pt) or is_decimal_type(pt) for _, pt in h.inputs) or is_tensor_type(h.out_type) or is_decimal_type(h.out_type)
+        allow_u64 = eff == "@systems" or any(is_systems_type(pt) for _, pt in h.inputs) or is_systems_type(h.out_type)
+        _validate_capsule_symbols([], "0", pnames, set(), h.spec, allow_fp, allow_u64, seen_types, ctors, ln)
+
+    seen_nodes: Set[str] = set()
+    for n in prog.nodes:
+        ln = n.span.line if n.span else 1
+        _validate_hash_id(n.name, "@node", ln)
+        if n.name in seen_nodes or n.name in seen_holes:
+            raise SyntaxErrorAxiom(f"Duplicate capsule declaration '{n.name}'", ln)
+        seen_nodes.add(n.name)
+        if n.proof_tier not in VALID_TIERS:
+            raise SyntaxErrorAxiom(f"Invalid @node TIER '{n.proof_tier}'", ln)
+        if n.domain is not None and (n.domain not in VALID_PROFILES or n.domain == "@multitheory"):
+            raise SyntaxErrorAxiom(f"Invalid @node DOMAIN '{n.domain}'", ln)
+        for cid in n.caps:
+            _validate_hash_id(cid, "@node CAPS", ln)
+        pnames = set()
+        cap_handles: Set[str] = set()
+        for pn, pt in n.inputs:
+            _validate_ident(pn, "@node param", ln)
+            if pn in pnames or pn in cap_handles:
+                raise SyntaxErrorAxiom(f"Duplicate parameter '{pn}' in {n.name}", ln)
+            _validate_type_expr_wellformed(pt, seen_types, ln, allow_cap_param=True)
+            if pt.startswith("@cap#"):
+                cap_handles.add(pn)
+            else:
+                pnames.add(pn)
+        _validate_type_expr_wellformed(n.out_type, seen_types, ln)
+        for bk, bv in n.budget.items():
+            _validate_ident(bk, "budget key", ln)
+            _validate_expr_hygiene(bv, "budget value", ln)
+        eff = effective_domain(n, prog.profile)
+        allow_fp = eff in ("@tensor", "@finance") or any(is_tensor_type(pt) or is_decimal_type(pt) for _, pt in n.inputs) or is_tensor_type(n.out_type) or is_decimal_type(n.out_type)
+        allow_u64 = eff == "@systems" or any(is_systems_type(pt) for _, pt in n.inputs) or is_systems_type(n.out_type)
+        for tv in n.spec.tests:
+            for iv in tv.inputs + [tv.expected]:
+                if isinstance(iv, int) and not isinstance(iv, bool):
+                    try:
+                        check_int_literal_range(iv, allow_uint64=allow_u64, context=f"TEST in {n.name}")
+                    except SafeExprError as exc:
+                        raise SyntaxErrorAxiom(str(exc), ln)
+        rec_fields = {fn for td in prog.types if td.kind == "RECORD" for fn, _ in td.fields}
+        _validate_capsule_symbols(n.body, n.ret_expr, pnames | rec_fields if any(i.op == "GATE" for i in n.body) else pnames, cap_handles, n.spec, allow_fp, allow_u64, seen_types, ctors, ln)
+        if rec_fields - pnames:
+            _validate_non_gate_strict_params(n.body, n.ret_expr, pnames, n.spec, allow_fp, allow_u64, ctors, ln)
+
+    seen_fills: Set[str] = set()
+    for fl in prog.fills:
+        ln = fl.span.line if fl.span else 1
+        _validate_hash_id(fl.hole_name, "@fill target", ln)
+        _validate_expr_hygiene(fl.agent_meta, "@fill BY", ln)
+        if fl.hole_name in seen_fills:
+            raise SyntaxErrorAxiom(f"Duplicate @fill for '{fl.hole_name}'", ln)
+        seen_fills.add(fl.hole_name)
+        if fl.hole_name in seen_holes:
+            hd = seen_holes[fl.hole_name]
+            hpnames = {pn for pn, pt in hd.inputs if not pt.startswith("@cap#")}
+            hcaps = {pn for pn, pt in hd.inputs if pt.startswith("@cap#")}
+            eff = effective_domain(hd, prog.profile)
+            allow_fp = eff in ("@tensor", "@finance") or any(is_tensor_type(pt) or is_decimal_type(pt) for _, pt in hd.inputs)
+            allow_u64 = eff == "@systems" or any(is_systems_type(pt) for _, pt in hd.inputs)
+            _validate_capsule_symbols(fl.body, fl.ret_expr, hpnames, hcaps, None, allow_fp, allow_u64, seen_types, ctors, ln)
+
+    for eq in prog.equivs:
+        ln = eq.span.line if eq.span else 1
+        _validate_hash_id(eq.node_a, "@equiv", ln)
+        _validate_hash_id(eq.node_b, "@equiv", ln)
+
+    return prog
+
+
+def _validate_non_gate_strict_params(
+    body: List[Instruction],
+    ret_expr: str,
+    strict_params: Set[str],
+    spec: SpecBlock,
+    allow_fp: bool,
+    allow_u64: bool,
+    ctors: Set[str],
+    line_base: int,
+) -> None:
+    for pre in spec.pre:
+        try:
+            validate_general_expr_ast(pre, strict_params, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="PRE")
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), line_base)
+    for post in spec.post:
+        try:
+            validate_general_expr_ast(post, strict_params | {"OUT"}, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="POST")
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), line_base)
+    in_scope = set(strict_params)
+    for ins in body:
+        ln = ins.span.line if ins.span else line_base
+        op, args = ins.op, ins.args.strip()
+        try:
+            if op in ("CONST", "VAL"):
+                validate_general_expr_ast(args, in_scope if op == "VAL" else set(), allow_float=allow_fp, allow_str=True, allow_uint64=allow_u64, allow_qconst=True, allow_Constructors=ctors, context=op)
+            elif op in UNARY_BRACKET_OPS | BINARY_BRACKET_OPS | TERNARY_BRACKET_OPS:
+                for it in AxiomLL1Parser._parse_bracket_list(args, ln):
+                    validate_general_expr_ast(it, in_scope, allow_float=allow_fp, allow_str=(op in ("CONCAT", "FIND", "SLICE", "PARSE_INT", "BYTES_VIEW")), allow_uint64=allow_u64, allow_qconst=True, allow_Constructors=ctors, context=op)
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), ln)
+        in_scope.add(ins.reg)
+    try:
+        validate_general_expr_ast(ret_expr, in_scope, allow_float=allow_fp, allow_str=True, allow_uint64=allow_u64, allow_qconst=True, allow_Constructors=ctors, context="RET")
+    except SafeExprError as exc:
+        raise SyntaxErrorAxiom(str(exc), line_base)
+
+
+def parse_l1(src: str, validate_symbols: bool = True) -> ProgramAST:
+    prog = AxiomLL1Parser(AxiomLexer.tokenize(src)).parse_program()
+    return validate_wellformed_ast(prog) if validate_symbols else prog
diff -ruN clean_p17/axiomc/mcp_server.py clean_p18/axiomc/mcp_server.py
--- clean_p17/axiomc/mcp_server.py  2026-12-13 02:53:47.276764460 +0000
+++ clean_p18/axiomc/mcp_server.py  2026-12-13 03:00:12.931116330 +0000
@@ -36,7 +36,7 @@
 from .gbnf_gen import generate_scoped_gbnf
 from .infer_bridge import generate_return_gbnf
 from .wasm_vm import AxiomWasmVM
-from .ir import compute_node_merkle_hash, decode_l2_stream, emit_l1, encode_l0_binary, encode_l0_v2_binary, encode_l2_stream
+from .ir import compute_node_merkle_hash, emit_l1, encode_l0_binary, encode_l0_v2_binary
 from .lens import render_lens
 from .lexer_parser import SyntaxErrorAxiom, parse_l1
 from .merkle_cache import AxiomMerkleCache
@@ -60,7 +60,7 @@
     {"name": "axiom_equiv", "description": "Prove semantic equivalence between two @nodes via SMT.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node_a": {"type": "string"}, "node_b": {"type": "string"}}, "required": ["source", "node_a", "node_b"]}},
     {"name": "axiom_smt2", "description": "Export executable SMT-LIB2 proof obligations.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
     {"name": "axiom_query", "description": "Query workspace .ax files via Semantic Merkle Index for compact ~20-token capsule cards.", "inputSchema": {"type": "object", "properties": {"root_dir": {"type": "string"}, "in_types": {"type": "string"}, "out_type": {"type": "string"}, "caps": {"type": "string"}, "tier": {"type": "string"}, "spec": {"type": "string"}, "hash_prefix": {"type": "string"}}, "required": ["root_dir"]}},
-    {"name": "axiom_transcode", "description": "Transcode AXIOM-0 between L0 (binary), L1 (ASCII), and L2 (single-token ISA).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "to": {"type": "string", "enum": ["l0", "l0v2", "l1", "l2"]}}, "required": ["source", "to"]}},
+    {"name": "axiom_transcode", "description": "Transcode AXIOM-0 between L0/L0v2 (binary) and L1 (canonical ASCII).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "to": {"type": "string", "enum": ["l0", "l0v2", "l1"]}}, "required": ["source", "to"]}},
     {"name": "axiom_scoped_gbnf", "description": "Generate Type-Directed Scoped GBNF grammar restricted to in-scope regs and granted CAPS.", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string"}, "defined_regs": {"type": "array", "items": {"type": "string"}}}, "required": ["source"]}},
     {"name": "axiom_build_wasm", "description": "Verify and compile AXIOM-0 source to W3C WebAssembly 1.0 binary (.wasm), WAT, and WASI Component Model (.wit).", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}}, "required": ["source"]}},
     {"name": "axiom_run_wasm", "description": "Verify, compile to WebAssembly 1.0, execute on sandboxed AxiomWasmVM, and return !AXIOM-TELEMETRY [WASM_VM].", "inputSchema": {"type": "object", "properties": {"source": {"type": "string"}, "node": {"type": "string"}, "int_args": {"type": "array", "items": {"type": "integer"}}}, "required": ["source"]}},
@@ -184,11 +184,7 @@
         if to_layer == "l0v2":
             blob = encode_l0_v2_binary(prog)
             return {"l0v2_bytes": len(blob), "magic": "AX0\x02", "sha256": blob[8:40].hex()}
-        nodes_l2 = {}
-        for n in prog.nodes:
-            toks, raw = encode_l2_stream(n)
-            nodes_l2[n.name] = {"tokens": toks, "opcode_bytes": len(raw)}
-        return {"l2": nodes_l2}
+        return {"status": "REJECTED", "error": f"Unsupported transcode target '{to_layer}' (L2 format retired in Phase 18)"}

     def _tool_scoped_gbnf(self, args: Dict[str, Any]) -> Dict[str, Any]:
         prog = parse_l1(args["source"])
diff -ruN clean_p17/axiomc/safe_expr.py clean_p18/axiomc/safe_expr.py
--- clean_p17/axiomc/safe_expr.py   1970-01-01 00:00:00.000000000 +0000
+++ clean_p18/axiomc/safe_expr.py   2026-12-13 02:53:47.412075504 +0000
@@ -0,0 +1,328 @@
+"""
+Whitelisted Symbolic Arithmetic & Predicate Parser (`axiomc/safe_expr.py` — Phase 18 `AX-PARSE-SAFE`).
+
+Eliminates 100% of dynamic Python string evaluation (`RT-01` / `P2-01` RCE & `P1-06` DoS):
+  - Enforces normative resource ceilings (`MAX_SOURCE_BYTES`, `MAX_LINE_BYTES`, `MAX_AST_DEPTH`,
+    `MAX_AST_NODES`, `MAX_CONJUNCTS`) from `spec/SPEC_v0.9_Semantic_Draft.md` Section 5.3.
+  - Enforces strict `Int64` (`[-2^63, 2^63 - 1]`) and `@systems` `UInt64` (`[0, 2^64 - 1]`) literal bounds (`P1-03`).
+  - Parses arithmetic terms ONLY via Python `ast.parse(..., mode="eval")` over an explicit AST node whitelist
+    (`Constant[int]`, `Name` in declared `env`, `UnaryOp[UAdd|USub]`, `BinOp[Add|Sub|Mult]`, and bounded
+    `Call[min|max]` where explicitly enabled), rejecting `Attribute`, `Subscript`, `Pow`, `Lambda`,
+    `ListComp`, `DictComp`, arbitrary `Call`, and undeclared symbols (`P1-04`).
+"""
+import ast
+import re
+from typing import Any, Dict, Optional, Set, Tuple
+import sympy as sp
+
+MAX_SOURCE_BYTES = 262_144   # 256 KB
+MAX_LINE_BYTES = 4_096       # 4 KB per line
+MAX_AST_DEPTH = 32           # max expression nesting depth
+MAX_AST_NODES = 256          # max AST nodes per expression
+MAX_CONJUNCTS = 128          # max boolean atoms per PRE/POST/INV/GUARD
+
+INT64_MIN = -(1 << 63)       # -9223372036854775808
+INT64_MAX = (1 << 63) - 1    #  9223372036854775807
+UINT64_MAX = (1 << 64) - 1   # 18446744073709551615
+
+RE_QCONST_IDENT = re.compile(r"\?c_([A-Za-z0-9_]+)")
+RE_SSA_REG = re.compile(r"%([A-Za-z0-9_]+)")
+
+
+class SafeExprError(ValueError):
+    """Raised when an expression violates AST whitelist, symbol scope, literal bounds, or DoS ceilings."""
+
+
+def check_int_literal_range(val: int, allow_uint64: bool = False, context: str = "literal") -> int:
+    hi = UINT64_MAX if allow_uint64 else INT64_MAX
+    if val < INT64_MIN or val > hi:
+        dom = "[0, 2^64-1] / Int64" if allow_uint64 else "Int64 [-2^63, 2^63-1]"
+        raise SafeExprError(f"Integer literal {val} out of {dom} range in {context}")
+    return val
+
+
+def check_ast_complexity(tree: ast.AST, context: str = "expression") -> Tuple[int, int]:
+    """Enforces MAX_AST_DEPTH (32) and MAX_AST_NODES (256) iteratively (never hits Python RecursionError!)."""
+    total_nodes = 0
+    max_depth = 0
+    stack = [(tree, 1)]
+    while stack:
+        nd, depth = stack.pop()
+        total_nodes += 1
+        if depth > max_depth:
+            max_depth = depth
+        if max_depth > MAX_AST_DEPTH:
+            raise SafeExprError(f"AST depth exceeds MAX_AST_DEPTH ({MAX_AST_DEPTH}) in {context}")
+        if total_nodes > MAX_AST_NODES:
+            raise SafeExprError(f"AST node count exceeds MAX_AST_NODES ({MAX_AST_NODES}) in {context}")
+        for child in ast.iter_child_nodes(nd):
+            stack.append((child, depth + 1))
+    return max_depth, total_nodes
+
+
+def check_balanced_delimiters(s: str, context: str = "expression", enforce_depth: bool = True) -> None:
+    """Verifies balanced `()`, `[]`, and `""` string quotes on a single line."""
+    stack = []
+    in_str = False
+    for ch in s:
+        if ch == '"':
+            in_str = not in_str
+            continue
+        if in_str:
+            continue
+        if ch in ("(", "["):
+            stack.append(")" if ch == "(" else "]")
+            if enforce_depth and len(stack) > MAX_AST_DEPTH:
+                raise SafeExprError(f"Delimiter nesting depth ({len(stack)}) exceeds MAX_AST_DEPTH ({MAX_AST_DEPTH}) in {context}")
+        elif ch in (")", "]"):
+            if not stack or stack[-1] != ch:
+                raise SafeExprError(f"Unbalanced '{ch}' in {context}: '{s}'")
+            stack.pop()
+    if in_str:
+        raise SafeExprError(f"Unterminated string literal in {context}: '{s}'")
+    if stack:
+        raise SafeExprError(f"Unclosed delimiter (expected '{stack[-1]}') in {context}: '{s}'")
+
+
+def preprocess_axiom_expr_to_python(
+    expr_str: str,
+    allow_qconst: bool = False,
+) -> str:
+    """Rewrites `%reg` -> `__AXR_reg`, logical `AND/OR/NOT`, and optional `?c_x` -> `__AXQ_c_x`."""
+    s = expr_str.strip()
+    if not s:
+        raise SafeExprError("Empty expression")
+    if len(s.encode("utf-8")) > MAX_LINE_BYTES:
+        raise SafeExprError(f"Expression exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES})")
+    check_balanced_delimiters(s)
+    if allow_qconst:
+        s = RE_QCONST_IDENT.sub(r"__AXQ_c_\1", s)
+    elif "?c_" in s:
+        raise SafeExprError(f"Unsynthesized symbolic constant hole in '{expr_str}'")
+    s = RE_SSA_REG.sub(r"__AXR_\1", s)
+    s = re.sub(r"\bAND\b", " and ", s)
+    s = re.sub(r"\bOR\b", " or ", s)
+    s = re.sub(r"\bNOT\b", " not ", s)
+    return s
+
+
+def parse_safe_python_ast(
+    expr_str: str,
+    allow_qconst: bool = False,
+    context: str = "expression",
+) -> ast.AST:
+    """Parses an AXIOM-0 expression into a Python `ast.AST` enforcing balanced parens and DoS limits."""
+    if len(expr_str) > MAX_LINE_BYTES:
+        raise SafeExprError(f"Expression exceeds MAX_LINE_BYTES in {context}")
+    py_s = preprocess_axiom_expr_to_python(expr_str, allow_qconst=allow_qconst)
+    try:
+        tree = ast.parse(py_s, mode="eval").body
+    except (SyntaxError, RecursionError, MemoryError) as exc:
+        raise SafeExprError(f"Malformed expression in {context} ('{expr_str}'): {exc}")
+    check_ast_complexity(tree, context=context)
+    return tree
+
+
+def safe_sym_parse(
+    expr_str: str,
+    env: Dict[str, Any],
+    allow_uint64: bool = False,
+    allow_qconst: bool = False,
+) -> sp.Expr:
+    """
+    Zero-RCE symbolic builder: constructs a `sympy.Expr` strictly from whitelisted
+    arithmetic AST nodes (`Constant[int]`, `Name` in `env`, unary `+/-`, binary `+/-/*`).
+    """
+    tree = parse_safe_python_ast(expr_str, allow_qconst=allow_qconst, context="symbolic expression")
+    sym_map: Dict[str, sp.Expr] = {}
+    for k, v in env.items():
+        if isinstance(v, (int, sp.Expr)):
+            sv = sp.Integer(v) if isinstance(v, int) else v
+            if k.startswith("%"):
+                sym_map["__AXR_" + k[1:]] = sv
+            elif k.startswith("?c_"):
+                sym_map["__AXQ_" + k[1:]] = sv
+            else:
+                sym_map[k] = sv
+
+    def build(nd: ast.AST) -> sp.Expr:
+        if isinstance(nd, ast.Constant):
+            if isinstance(nd.value, bool) or not isinstance(nd.value, int):
+                raise SafeExprError(f"Non-integer literal {nd.value!r} in integer symbolic expression '{expr_str}'")
+            check_int_literal_range(nd.value, allow_uint64=allow_uint64, context=expr_str)
+            return sp.Integer(nd.value)
+        if isinstance(nd, ast.UnaryOp):
+            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
+                neg_v = -int(nd.operand.value)
+                check_int_literal_range(neg_v, allow_uint64=allow_uint64, context=expr_str)
+                return sp.Integer(neg_v)
+            inner = build(nd.operand)
+            if isinstance(nd.op, ast.UAdd):
+                return inner
+            if isinstance(nd.op, ast.USub):
+                return -inner
+            raise SafeExprError(f"Forbidden unary operator {type(nd.op).__name__} in '{expr_str}'")
+        if isinstance(nd, ast.Name):
+            if nd.id not in sym_map:
+                orig = ("%" + nd.id[6:]) if nd.id.startswith("__AXR_") else (("?" + nd.id[6:]) if nd.id.startswith("__AXQ_") else nd.id)
+                raise SafeExprError(f"Undeclared identifier '{orig}' in '{expr_str}'")
+            return sym_map[nd.id]
+        if isinstance(nd, ast.BinOp):
+            lhs = build(nd.left)
+            rhs = build(nd.right)
+            if isinstance(nd.op, ast.Add):
+                return lhs + rhs
+            if isinstance(nd.op, ast.Sub):
+                return lhs - rhs
+            if isinstance(nd.op, ast.Mult):
+                return lhs * rhs
+            raise SafeExprError(f"Forbidden binary operator {type(nd.op).__name__} in '{expr_str}' (no Pow/Div/FloorDiv)")
+        raise SafeExprError(f"Forbidden AST construct '{type(nd).__name__}' in symbolic expression '{expr_str}'")
+
+    return build(tree)
+
+
+def validate_general_expr_ast(
+    expr_str: str,
+    allowed_symbols: Set[str],
+    allow_float: bool = False,
+    allow_str: bool = False,
+    allow_uint64: bool = False,
+    allow_qconst: bool = False,
+    allow_minmax: bool = True,
+    allow_Constructors: Optional[Set[str]] = None,
+    context: str = "expression",
+) -> Set[str]:
+    """
+    Validates any AXIOM-0 expression (PRE, POST, INV, GUARD, GATE, VAL, RET, MATCH arm)
+    against AST whitelist, literal range bounds (`Int64`/`UInt64`), and complete symbol table (`allowed_symbols`).
+    """
+    s = expr_str.strip()
+    if "=>" in s and context.startswith("POST"):
+        lhs_imp, rhs_imp = s.split("=>", 1)
+        m_is = re.fullmatch(r"\(?\s*OUT\s+is\s+([A-Za-z_][A-Za-z0-9_]*)\(([A-Za-z_][A-Za-z0-9_]*)\)\s*\)?", lhs_imp.strip())
+        extra = set(allowed_symbols) | {"OUT"}
+        if m_is:
+            extra.add(m_is.group(2))
+        else:
+            validate_general_expr_ast(lhs_imp, extra, allow_float, allow_str, allow_uint64, allow_qconst, allow_minmax, allow_Constructors, context)
+        return validate_general_expr_ast(rhs_imp, extra, allow_float, allow_str, allow_uint64, allow_qconst, allow_minmax, allow_Constructors, context)
+
+    norm_s = re.sub(r"\bOUT\.([A-Za-z_][A-Za-z0-9_]*)\b", r"__AXOUTFIELD_\1", s)
+    # Support dotted Union/Enum constructor expressions like `#Decision.Approved(%0)` or `Rejected.Limit`
+    m_hash_union = re.fullmatch(r"(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?", norm_s)
+    if m_hash_union:
+        pay_s = m_hash_union.group(3)
+        if pay_s is not None and pay_s.strip():
+            return validate_general_expr_ast(pay_s.strip(), allowed_symbols, allow_float, allow_str, allow_uint64, allow_qconst, allow_minmax, allow_Constructors, context)
+        return set()
+    m_enum_tag = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)", norm_s)
+    if m_enum_tag and context in ("RET", "GUARD_RET", "GATE_RET", "FALLBACK", "MATCH arm"):
+        return set()
+
+    tree = parse_safe_python_ast(norm_s, allow_qconst=allow_qconst, context=context)
+
+    py_to_orig: Dict[str, str] = {}
+    for sym in allowed_symbols:
+        if sym.startswith("%"):
+            py_to_orig["__AXR_" + sym[1:]] = sym
+        elif sym.startswith("?c_"):
+            py_to_orig["__AXQ_" + sym[1:]] = sym
+        else:
+            py_to_orig[sym] = sym
+
+    ctors = set(allow_Constructors or set()) | {"Approved", "Rejected", "Err", "Ok", "Escalated", "Return"}
+    used: Set[str] = set()
+    conjunct_count = [0]
+
+    def walk(nd: ast.AST) -> None:
+        if isinstance(nd, ast.Constant):
+            if isinstance(nd.value, bool):
+                return
+            if isinstance(nd.value, int):
+                check_int_literal_range(nd.value, allow_uint64=allow_uint64, context=context)
+                return
+            if isinstance(nd.value, float):
+                if not allow_float:
+                    raise SafeExprError(f"Floating-point literal {nd.value} not allowed in {context}")
+                return
+            if isinstance(nd.value, str):
+                if not allow_str:
+                    raise SafeExprError(f"String literal not allowed in {context}")
+                return
+            raise SafeExprError(f"Unsupported literal {nd.value!r} in {context}")
+
+        if isinstance(nd, ast.UnaryOp):
+            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
+                check_int_literal_range(-int(nd.operand.value), allow_uint64=allow_uint64, context=context)
+                return
+            if not isinstance(nd.op, (ast.UAdd, ast.USub, ast.Not, ast.Invert)):
+                raise SafeExprError(f"Forbidden unary op {type(nd.op).__name__} in {context}")
+            walk(nd.operand)
+            return
+
+        if isinstance(nd, ast.Name):
+            if nd.id in ("True", "False"):
+                return
+            if nd.id.startswith("__AXOUTFIELD_"):
+                if "OUT" not in allowed_symbols:
+                    raise SafeExprError(f"'OUT' field projection forbidden in {context}")
+                used.add("OUT")
+                return
+            if allow_qconst and nd.id.startswith("__AXQ_c_"):
+                used.add("?" + nd.id[6:])
+                return
+            if nd.id in ctors and context in ("RET", "GUARD_RET", "GATE_RET", "FALLBACK", "MATCH arm"):
+                return
+            if nd.id not in py_to_orig:
+                orig = ("%" + nd.id[6:]) if nd.id.startswith("__AXR_") else nd.id
+                raise SafeExprError(f"Undeclared symbol '{orig}' in {context}: '{expr_str}'")
+            used.add(py_to_orig[nd.id])
+            return
+
+        if isinstance(nd, ast.BinOp):
+            if not isinstance(nd.op, (ast.Add, ast.Sub, ast.Mult, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift)):
+                raise SafeExprError(f"Forbidden binary operator {type(nd.op).__name__} in {context}")
+            walk(nd.left)
+            walk(nd.right)
+            return
+
+        if isinstance(nd, ast.BoolOp):
+            conjunct_count[0] += len(nd.values) - 1
+            if conjunct_count[0] > MAX_CONJUNCTS:
+                raise SafeExprError(f"Boolean conjunction count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS}) in {context}")
+            for v in nd.values:
+                walk(v)
+            return
+
+        if isinstance(nd, ast.Compare):
+            conjunct_count[0] += len(nd.ops)
+            if conjunct_count[0] > MAX_CONJUNCTS:
+                raise SafeExprError(f"Comparison count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS}) in {context}")
+            for op in nd.ops:
+                if not isinstance(op, (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
+                    raise SafeExprError(f"Forbidden comparison operator {type(op).__name__} in {context}")
+            walk(nd.left)
+            for c in nd.comparators:
+                walk(c)
+            return
+
+        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name):
+            fn = nd.func.id
+            if nd.keywords:
+                raise SafeExprError(f"Keyword arguments forbidden in {context}")
+            if allow_minmax and fn in ("min", "max") and len(nd.args) == 2:
+                walk(nd.args[0]); walk(nd.args[1]); return
+            if fn in ctors and len(nd.args) <= 1:
+                if nd.args:
+                    arg0 = nd.args[0]
+                    if isinstance(arg0, ast.Attribute) and isinstance(arg0.value, ast.Name) and arg0.value.id in ("Err", "Rejected"):
+                        return
+                    walk(arg0)
+                return
+            raise SafeExprError(f"Forbidden function call '{fn}' in {context}")
+
+        raise SafeExprError(f"Forbidden AST construct '{type(nd).__name__}' in {context}: '{expr_str}'")
+
+    walk(tree)
+    return used
diff -ruN clean_p17/axiomc/smt_verifier.py clean_p18/axiomc/smt_verifier.py
--- clean_p17/axiomc/smt_verifier.py    2026-12-13 02:53:47.282666340 +0000
+++ clean_p18/axiomc/smt_verifier.py    2026-12-13 02:58:16.662017295 +0000
@@ -14,6 +14,7 @@
 )
 from .ir import compute_node_merkle_hash
 from .lexer_parser import FINANCE_OPCODES, SYSTEMS_OPCODES, TENSOR_OPCODES
+from .safe_expr import MAX_CONJUNCTS, SafeExprError, check_ast_complexity, safe_sym_parse
 from .multi_theory import (
     decimal_literal_to_scaled_int, get_node_decimal_scale,
     rewrite_decimal_literals_to_scaled_ints,
@@ -68,7 +69,10 @@
             buf.append(ch); i += 1
         else: buf.append(ch); i += 1
     if buf: parts.append(_strip_outer_parens("".join(buf)))
-    return [p for p in parts if p]
+    out_parts = [p for p in parts if p]
+    if len(out_parts) > MAX_CONJUNCTS:
+        raise SMTUnknownError(f'Boolean clause count ({len(out_parts)}) exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS})')
+    return out_parts

 def _parse_ineq(atom: str) -> Optional[Tuple[str, str, str]]:
     a = _strip_outer_parens(atom)
@@ -78,12 +82,10 @@
     return None

 def _sym_parse(expr_str: str, env: Dict[str, Any]) -> sp.Expr:
-    clean = expr_str.replace("%", "_r_")
-    local_syms = {k.replace("%", "_r_"): v for k, v in env.items() if isinstance(v, sp.Expr)}
-    try: parsed = sp.sympify(clean, locals=local_syms)
-    except Exception as exc: raise SMTUnknownError(f"Unparseable symbolic expression '{expr_str}': {exc}")
-    if not isinstance(parsed, sp.Expr): raise SMTUnknownError(f"Non-arithmetic expression '{expr_str}'")
-    return parsed
+    try:
+        return safe_sym_parse(expr_str, env, allow_uint64=False, allow_qconst=False)
+    except SafeExprError as exc:
+        raise SMTUnknownError(f"Rejected symbolic expression '{expr_str}': {exc}")

 def _negate_ineq(lhs: sp.Expr, op: str, rhs: sp.Expr) -> List[Tuple[sp.Expr, str, sp.Expr]]:
     if op == ">=": return [(lhs, "<=", rhs - 1)]
@@ -226,6 +228,7 @@
     py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
     cmap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
     tree = ast.parse(py_s, mode="eval").body
+    check_ast_complexity(tree, context="concrete eval")
     def ev(nd: ast.AST) -> Any:
         if isinstance(nd, ast.Constant): return nd.value
         if isinstance(nd, ast.Name):
diff -ruN clean_p17/axiomc/step_checker.py clean_p18/axiomc/step_checker.py
--- clean_p17/axiomc/step_checker.py    2026-12-13 02:53:47.284672540 +0000
+++ clean_p18/axiomc/step_checker.py    2026-12-13 02:58:16.663317615 +0000
@@ -46,6 +46,14 @@
     include_next_gbnf: bool = False,
 ) -> StepCheckResult:
     t0 = time.perf_counter()
+    if candidate_line is not None and ("\n" in candidate_line or "\r" in candidate_line or "\x00" in candidate_line):
+        dt = (time.perf_counter() - t0) * 1000.0
+        msg = "Multi-line or NUL injection forbidden in candidate_line"
+        return StepCheckResult(
+            "PRUNE_SYNTAX", node_name or "?", 0, False, round(dt, 4),
+            prune_reason=msg,
+            receipt_text=f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: PRUNE_SYNTAX\nREASON: {msg}",
+        )

     raw = source.rstrip()
     lines = raw.splitlines()
@@ -91,14 +99,14 @@
     if ret_idx is None:
         last_reg = "0"
         for k_ln in range(node_end - 1, node_start - 1, -1):
-            mr = re.match(r"^\s*(%[0-9]+)\s*=", lines[k_ln])
+            mr = re.match(r"^\s*(%[A-Za-z0-9_]+)\s*=", lines[k_ln])
             if mr:
                 last_reg = mr.group(1); break
         lines.insert(node_end, f"    RET {last_reg}")

     patched_src = "\n".join(lines) + "\n"
     try:
-        prog = parse_l1(patched_src)
+        prog = parse_l1(patched_src, validate_symbols=False)
     except SyntaxErrorAxiom as exc:
         dt = (time.perf_counter() - t0) * 1000.0
         return StepCheckResult(
@@ -189,8 +197,7 @@
         for atom in _split_top_level(pre, "AND"):
             pi = _parse_ineq(atom)
             if pi:
-                try: assum.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))
-                except SMTUnknownError: pass
+                assum.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))

     for ins in nd.body:
         op, args = ins.op, ins.args.strip()
@@ -239,21 +246,38 @@
                 env[ins.reg] = sp.Symbol(f"_div_{ins.reg.lstrip('%')}", integer=True)
             else:
                 env[ins.reg] = sp.Symbol(f"_op_{ins.reg.lstrip('%')}", integer=True)
-        except (SMTUnknownError, ValueError):
+        except (SMTUnknownError, ValueError) as exc:
+            if ins.op in ("GUARD", "DIV"):
+                dt = (time.perf_counter() - t0) * 1000.0
+                msg = f"Undecidable {ins.op} constraint (fail-closed): {exc}"
+                return StepCheckResult("STEP_UNKNOWN_FAIL_CLOSED", nd.name, step_idx, False, round(dt, 4), remaining_budget=rem_budget, prune_reason=msg, receipt_text=f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: STEP_UNKNOWN_FAIL_CLOSED\nREASON: {msg}")
             env[ins.reg] = sp.Symbol(f"_op_{ins.reg.lstrip('%')}", integer=True)

     witness = None
-    feasible = True
+    unknown_err: Optional[str] = None
     try:
         witness = _check_sat_with_disjunctions(assum, int_vars)
         feasible = witness is not None
-    except SMTUnknownError:
-        feasible = True
+    except SMTUnknownError as exc:
+        feasible = False
+        unknown_err = str(exc)

     _, sym_tainted, _, regs_all = infer_scope_types_and_taint(prog, nd)
     tainted_list = [r for r in regs_all if sym_tainted.get(r, False)]
     dt = (time.perf_counter() - t0) * 1000.0

+    if unknown_err is not None:
+        msg = f"Solver returned UNKNOWN (fail-closed): {unknown_err}"
+        rec_u = (
+            f"!AXIOM-STEP-PRUNE v0.1\nSTATUS: STEP_UNKNOWN_FAIL_CLOSED\n"
+            f"TARGET: @node {nd.name}\nSTEP: {step_idx}\nREASON: {msg}"
+        )
+        return StepCheckResult(
+            "STEP_UNKNOWN_FAIL_CLOSED", nd.name, step_idx, False, round(dt, 4),
+            remaining_budget=rem_budget, defined_regs=regs_all, tainted_regs=tainted_list,
+            prune_reason=msg, receipt_text=rec_u,
+        )
+
     if not feasible:
         last_ins = f"{nd.body[-1].reg} = {nd.body[-1].op} {nd.body[-1].args}".strip() if nd.body else "PRE"
         msg = f"Path constraints became UNSAT (unreachable dead branch) after `{last_ins}`"
diff -ruN clean_p17/axiomc/swarm.py clean_p18/axiomc/swarm.py
--- clean_p17/axiomc/swarm.py   2026-12-13 02:53:47.285284289 +0000
+++ clean_p18/axiomc/swarm.py   2026-12-13 03:00:12.929003861 +0000
@@ -6,7 +6,7 @@
 import urllib.request
 from .ast_nodes import FillDecl, HoleDecl, ProgramAST
 from .ir import compute_node_merkle_hash
-from .lexer_parser import SyntaxErrorAxiom, parse_l1
+from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
 from .merkle_cache import AxiomMerkleCache, BuildArtifact
 from .resources import get_primer_text
 from .smt_verifier import verify_node_smt
@@ -73,7 +73,7 @@


 def _parse_single_fill(fill_l1: str, hole_name: str) -> Tuple[Optional[FillDecl], Optional[str]]:
-    try: parsed = parse_l1(f"!AXIOM v0.1 @core\n\n{fill_l1.strip()}\n")
+    try: parsed = parse_l1(f"!AXIOM v0.1 @core\n\n{fill_l1.strip()}\n", validate_symbols=False)
     except SyntaxErrorAxiom as exc:
         return None, f"!AXIOM-DELTA v0.1\nSTATUS: REJECTED\nTARGET: ?hole {hole_name}\nSTAGE: LL1_SYNTAX_CHECK\nVIOLATED: {exc}"
     if len(parsed.fills) != 1 or parsed.fills[0].hole_name != hole_name:
@@ -108,6 +108,11 @@
                 if syn_d or fl is None:
                     rec.attempts.append(HoleAttemptRecord(att, worker.agent_id, "REJECTED", "LL1_SYNTAX_CHECK", (time.perf_counter() - ta) * 1000.0, syn_d)); delta_fb = syn_d; continue
                 synth = synthesize_filled_hole_node(hole, fl)
+                try:
+                    validate_wellformed_ast(ProgramAST(base_prog.version, base_prog.profile, types=base_prog.types, caps=base_prog.caps, externs=base_prog.externs, infers=base_prog.infers, holes=[h2 for h2 in base_prog.holes if h2.name != hole.name], nodes=[synth]))
+                except SyntaxErrorAxiom as wf_exc:
+                    wf_d = f'!AXIOM-DELTA v0.1\nSTATUS: REJECTED\nTARGET: ?hole {hole.name}\nSTAGE: LL1_SYNTAX_CHECK\nVIOLATED: {wf_exc}'
+                    rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, 'REJECTED', 'LL1_SYNTAX_CHECK', (time.perf_counter() - ta) * 1000.0, wf_d)); delta_fb = wf_d; continue
                 st_errs = analyze_node_static(synth, cap_map, infer_map, hole_map, already_filled, {t.name: t for t in base_prog.types}, {n.name: n for n in base_prog.nodes}, target_kind=f"@fill({fl.agent_meta})")
                 if st_errs:
                     je = "\n".join(st_errs)
diff -ruN clean_p17/axiomc/synth.py clean_p18/axiomc/synth.py
--- clean_p17/axiomc/synth.py   2026-12-13 02:53:47.285894859 +0000
+++ clean_p18/axiomc/synth.py   2026-12-13 02:58:16.662704755 +0000
@@ -15,6 +15,7 @@
 from .ast_nodes import Instruction, NodeDecl, ProgramAST
 from .ir import compute_node_merkle_hash, emit_l1
 from .lexer_parser import parse_l1
+from .safe_expr import SafeExprError, safe_sym_parse

 RE_QCONST = re.compile(r"\?c_[A-Za-z0-9_]+")
 RE_REG = re.compile(r"%[A-Za-z0-9_]+")
@@ -100,12 +101,7 @@
     env: Dict[str, sp.Expr] = dict(in_syms)

     def parse_e(s: str) -> sp.Expr:
-        c = s.strip()
-        for h, sym in hole_syms.items():
-            c = re.sub(rf"{re.escape(h)}(?![A-Za-z0-9_])", sym.name, c)
-        c = c.replace("%", "_r_")
-        locs = {**{k.replace("%", "_r_"): v for k, v in env.items()}, **{sym.name: sym for sym in hole_syms.values()}}
-        return sp.sympify(c, locals=locs)
+        return safe_sym_parse(s.strip(), {**env, **hole_syms}, allow_uint64=False, allow_qconst=True)

     for ins in node.body:
         op, args = ins.op, ins.args.strip()
@@ -207,8 +203,8 @@
                 lhs_s, op_s, rhs_s = pi
                 locs = {**{k: sp.Integer(int(v)) for k, v in pt.items()}, "OUT": out_pt, "v": out_pt}
                 try:
-                    constraints.append((sp.expand(sp.sympify(lhs_s, locals=locs)), op_s, sp.expand(sp.sympify(rhs_s, locals=locs))))
-                except Exception:
+                    constraints.append((sp.expand(safe_sym_parse(lhs_s, locs)), op_s, sp.expand(safe_sym_parse(rhs_s, locs))))
+                except (SafeExprError, ValueError):
                     pass

     if not node.spec.tests and in_names:
diff -ruN clean_p17/benchmarks/run_benchmarks.py clean_p18/benchmarks/run_benchmarks.py
--- clean_p17/benchmarks/run_benchmarks.py  2026-12-13 02:53:47.322331018 +0000
+++ clean_p18/benchmarks/run_benchmarks.py  2026-12-13 03:00:12.932159090 +0000
@@ -2,15 +2,13 @@
 """AXIOM-0 Reproducible Benchmark Suite."""
 import argparse, os, re, shutil, sys, tempfile
 sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
-from axiomc.ir import encode_l2_stream
+from axiomc.ir import emit_l1, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.merkle_cache import AxiomMerkleCache

 def estimate_bpe_tokens(code: str) -> int:
     return len(re.findall(r" |\t|\n|[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+|==|!=|<=|>=|->|=>|[^\sA-Za-z0-9]", code))

-def count_honest_l2_tokens(l2_stream) -> int:
-    return sum(1 if (x.startswith("<AX_") or x.startswith("<R") or x.startswith("#h_")) else estimate_bpe_tokens(re.sub(r"\$I[0-9]+", "R", x)) for x in l2_stream)

 RUST_REF = """pub enum SettlementOut { Approved(i64), Rejected(&'static str) }
 pub fn settle_transaction<'a>(amount: i64, fee: i64, discount: i64, raw_note: &'a str, model: &dyn FraudModel, ledger: &mut dyn LedgerAccess) -> SettlementOut {
@@ -53,9 +51,9 @@

 def main() -> int:
     ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true"); ap.parse_args()
-    prog = parse_l1(AXIOM_REF); l2_toks, l2_raw = encode_l2_stream(prog.nodes[0])
-    rs_t, ax_l2_t = estimate_bpe_tokens(RUST_REF), count_honest_l2_tokens(l2_toks)
-    print(f"=== 1. TOKEN DENSITY BENCHMARK ===\n  Rust: {rs_t} tokens | AXIOM-0 L2: {ax_l2_t} tokens ({(1 - ax_l2_t/rs_t)*100:+.1f}% vs Rust, {len(l2_raw)} opcode bytes)")
+    prog = parse_l1(AXIOM_REF); l1_canon = emit_l1(prog); l0v2_raw = encode_l0_v2_binary(prog)
+    rs_t, ax_l1_t = estimate_bpe_tokens(RUST_REF), estimate_bpe_tokens(l1_canon)
+    print(f"=== 1. L1 TOKEN & L0v2 BINARY DENSITY ===\n  Rust: {rs_t} est. tokens | AXIOM-0 L1 (with contracts): {ax_l1_t} est. tokens | L0v2 binary: {len(l0v2_raw)} bytes")
     tmp_c = tempfile.mkdtemp(prefix="axiom_bench_")
     try:
         cold = AxiomMerkleCache(cache_dir=tmp_c).build_verified(AXIOM_REF)
diff -ruN clean_p17/evals/run_evals.py clean_p18/evals/run_evals.py
--- clean_p17/evals/run_evals.py    2026-12-13 02:53:47.331411818 +0000
+++ clean_p18/evals/run_evals.py    2026-12-13 03:00:12.931489150 +0000
@@ -3,7 +3,7 @@
 import argparse, os, re, shutil, sys, tempfile, time
 from typing import Dict, List
 sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
-from axiomc.ir import encode_l2_stream
+from axiomc.ir import emit_l1
 from axiomc.lexer_parser import parse_l1
 from axiomc.merkle_cache import AxiomMerkleCache
 from axiomc.smt_verifier import verify_program_smt
@@ -13,9 +13,6 @@
 def _est_tokens(s: str) -> int:
     return len(re.findall(r" |\t|\n|[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+|==|!=|<=|>=|->|=>|[^\sA-Za-z0-9]", s))

-def _count_l2(toks: List[str]) -> int:
-    return sum(1 if (x.startswith("<AX_") or x.startswith("<R") or x.startswith("#h_")) else _est_tokens(re.sub(r"\$I[0-9]+", "R", x)) for x in toks)
-
 def _check_gate_stage(src: str) -> str:
     prog = parse_l1(src)
     st_errs = analyze_program_static(prog)
@@ -34,7 +31,7 @@
     tmp_cache = tempfile.mkdtemp(prefix="axiom_evals_cache_")
     cache = AxiomMerkleCache(cache_dir=tmp_cache)
     rows = []
-    tot_py = tot_rs = tot_l1 = tot_l2 = py_c = rs_c = ax_c = ax_p2 = ax_c11 = 0
+    tot_py = tot_rs = tot_l1 = py_c = rs_c = ax_c = ax_p2 = ax_c11 = 0
     try:
         for t in EVAL_TASKS:
             t0 = time.perf_counter()
@@ -45,15 +42,14 @@
             dt = (time.perf_counter() - t0) * 1000.0
             pok = parse_l1(t.repaired_ax)
             tot_py += t.py_tokens; tot_rs += t.rust_tokens
-            tot_l1 += _est_tokens(t.repaired_ax)
-            tot_l2 += sum(_count_l2(encode_l2_stream(nd)[0]) for nd in pok.nodes)
+            tot_l1 += _est_tokens(emit_l1(pok))
             py_c += int(t.py_caught_statically); rs_c += int(t.rust_caught_statically)
             ax_c += int(caught); ax_p2 += int(p2); ax_c11 += int(c11)
             rows.append({"task_id": t.task_id, "failure_mode": t.failure_mode, "py_caught": t.py_caught_statically, "rust_caught": t.rust_caught_statically, "axiom_stage": sloppy_st, "axiom_caught": caught, "pass2": p2, "c11_ok": c11, "ms": round(dt, 2)})
     finally:
         shutil.rmtree(tmp_cache, ignore_errors=True)
     n = len(EVAL_TASKS)
-    return {"total_tasks": n, "py_capture_pct": round(py_c/n*100, 1), "rust_capture_pct": round(rs_c/n*100, 1), "axiom_capture_pct": round(ax_c/n*100, 1), "axiom_pass2_pct": round(ax_p2/n*100, 1), "axiom_c11_pct": round(ax_c11/n*100, 1), "tokens": {"python": tot_py, "rust": tot_rs, "axiom_l1": tot_l1, "axiom_l2": tot_l2}, "rows": rows}
+    return {"total_tasks": n, "py_capture_pct": round(py_c/n*100, 1), "rust_capture_pct": round(rs_c/n*100, 1), "axiom_capture_pct": round(ax_c/n*100, 1), "axiom_pass2_pct": round(ax_p2/n*100, 1), "axiom_c11_pct": round(ax_c11/n*100, 1), "tokens": {"python": tot_py, "rust": tot_rs, "axiom_l1": tot_l1}, "rows": rows}

 def main() -> int:
     ap = argparse.ArgumentParser(); ap.add_argument("--markdown", action="store_true"); ap.parse_args()
diff -ruN clean_p17/evals/run_live_llm_evals.py clean_p18/evals/run_live_llm_evals.py
--- clean_p17/evals/run_live_llm_evals.py   2026-12-13 02:53:47.332100548 +0000
+++ clean_p18/evals/run_live_llm_evals.py   2026-12-13 03:00:12.931855490 +0000
@@ -22,7 +22,7 @@

 from axiomc.gbnf_gen import generate_scoped_gbnf, validate_line_against_scoped_gbnf
 from axiomc.graph_workspace import AxiomGraphWorkspace
-from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
 from axiomc.smt_verifier import verify_program_smt
 from axiomc.static_analyzer import analyze_program_static
@@ -212,7 +212,7 @@
             else:
                 ok_fix, _ = _verify_ax_src(t.repaired_ax)
             prog_ok = parse_l1(t.repaired_ax)
-            l2_t = sum(len(encode_l2_stream(nd)[0]) for nd in prog_ok.nodes)
+            l2_t = len(emit_l1(prog_ok).split())
             v1_b = len(encode_l0_binary(prog_ok))
             v2_b = len(encode_l0_v2_binary(prog_ok))
             assert compute_node_merkle_hash(decode_l0_binary(encode_l0_v2_binary(prog_ok)).nodes[0]) == compute_node_merkle_hash(prog_ok.nodes[0])
@@ -223,7 +223,7 @@
             caught = True
             p1 = (sr.status == "SYNTHESIZED_PROVED" and sr.bindings == {"?c_scale": 5, "?c_bias": 10})
             p2 = p1
-            l2_t = len(encode_l2_stream(sr.synthesized_program.nodes[0])[0])
+            l2_t = len(emit_l1(sr.synthesized_program).split())
             v1_b = len(encode_l0_binary(sr.synthesized_program))
             v2_b = len(encode_l0_v2_binary(sr.synthesized_program))
         elif t.special_mode == "typed_gbnf":
@@ -235,7 +235,7 @@
             caught = ("[^\\n;]+" not in gbnf) and bad_taint and bad_type
             p1 = caught and ok_gate
             p2 = p1
-            l2_t = len(encode_l2_stream(prog.nodes[0])[0])
+            l2_t = len(emit_l1(prog).split())
             v1_b = len(encode_l0_binary(prog)); v2_b = len(encode_l0_v2_binary(prog))
         elif t.special_mode == "unsat_prune":
             dead = check_partial_step(t.sloppy_ax, candidate_line="%1 = GUARD (x <= 120) ELSE RET Rejected(0)")
diff -ruN clean_p17/tests/adversarial/test_p0_regression_matrix.py clean_p18/tests/adversarial/test_p0_regression_matrix.py
--- clean_p17/tests/adversarial/test_p0_regression_matrix.py    2026-12-13 02:53:47.381780036 +0000
+++ clean_p18/tests/adversarial/test_p0_regression_matrix.py    2026-12-13 03:00:12.935732739 +0000
@@ -23,7 +23,7 @@
 from axiomc.experimental.codegen_aarch64 import generate_aarch64_elf
 from axiomc.experimental.codegen_gpu import emit_cuda_kernel, emit_wgsl_kernel
 from axiomc.graph_workspace import AxiomGraphWorkspace
-from axiomc.ir import compute_node_merkle_hash, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash
 from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
 from axiomc.mcp_server import AxiomMCPServer
 from axiomc.merkle_cache import AxiomMerkleCache, compute_program_merkle_key
@@ -95,7 +95,6 @@
     # =========================================================================
     # PHASE 18 (`AX-PARSE-SAFE`) — FROZEN FAILING REGRESSIONS
     # =========================================================================
-    @unittest.expectedFailure  # Target: Phase 18 (AX-PARSE-SAFE)
     def test_RT_01_P2_01_sympify_arbitrary_code_execution_blocked(self):
         """RT-01 / P2-01 (P0): PRE:/POST: expression must NEVER execute Python builtins via sympify."""
         bkeys = list(sp.sympify.__builtins__.keys())
@@ -110,14 +109,12 @@
             pass
         self.assertFalse(os.path.exists(marker), "CRITICAL RCE: sympify executed arbitrary host file write!")

-    @unittest.expectedFailure  # Target: Phase 18 (AX-PARSE-SAFE)
     def test_RT_02_unclosed_operand_bracket_rejected_by_parser(self):
         """RT-02: `%0 = ADD [n, 1` (missing closing `]`) must raise SyntaxErrorAxiom."""
         src = "!AXIOM v0.1 @core\n@node #ub\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: n >= 0\n    POST: OUT >= 1\n  BODY:\n    %0 = ADD [n, 1\n    RET %0\n"
         with self.assertRaises(SyntaxErrorAxiom):
             parse_l1(src)

-    @unittest.expectedFailure  # Target: Phase 18 (AX-PARSE-SAFE)
     def test_P0_27_illusory_ascii_l2_surface_removed(self):
         """P0-27: Illusory `<AX_NODE>` ASCII L2 format must be retired in Phase 18."""
         import axiomc.ir as ir_mod
diff -ruN clean_p17/tests/adversarial/test_phase18_parse_safe_suite.py clean_p18/tests/adversarial/test_phase18_parse_safe_suite.py
--- clean_p17/tests/adversarial/test_phase18_parse_safe_suite.py    1970-01-01 00:00:00.000000000 +0000
+++ clean_p18/tests/adversarial/test_phase18_parse_safe_suite.py    2026-12-13 03:00:12.935959329 +0000
@@ -0,0 +1,242 @@
+"""
+Phase 18 (`AX-PARSE-SAFE`) Dedicated Adversarial & Ergonomic Regression Suite (`tests/adversarial/test_phase18_parse_safe_suite.py`).
+
+Covers 100% of Phase 18 IDs (`AX-PLAN-001 v5.2` + `AX-ADR-002` ADR-002.1):
+  - `RT-01` / `P2-01`: Zero dynamic symbolic eval calls across `axiomc/` + RCE/Attribute/Subscript/Pow blocks in SMT & CEGIS.
+  - `RT-02`: Balanced operand brackets/parentheses/quotes across all opcodes (`ADD [n, 1`, `GUARD x > 0`, etc.).
+  - `P0-27`: Complete retirement of `<AX_NODE>` ASCII `L2` surface from `ir.py`, CLI `transcode`, and MCP `axiom_transcode`.
+  - `ADR-002.1`: Semantic Named SSA Registers (`%net_payout`, `%tax_cents`) working end-to-end (Parser -> Static -> SMT -> C11/Wasm/x86_64 + alpha-equivalent Merkle hash with positional `%0`/`%1`).
+  - `P1-03` (Python): Out-of-range integer literals (`> INT64_MAX`, `< INT64_MIN`, 26-digit constants) rejected at parse/well-formedness time.
+  - `P1-04`: Undeclared identifiers (`ADD [y, 1]`), unknown types (`IN: [x: #Ghost]`), garbage in `OUT:`, and duplicate `@node`/`@type`/`@infer`/`@extern`/`?hole` rejected fail-closed.
+  - `P1-06`: Anti-DoS verifier resource ceilings (`MAX_SOURCE_BYTES=256KB`, `MAX_LINE_BYTES=4096`, `MAX_AST_DEPTH=32`, `MAX_CONJUNCTS=128`, `10**10**7`, 3000 nested parens blocked in < 250 ms).
+  - `P2-05`: `step_checker.py` blocks `\n`/`\r`/`\x00` multi-line injection and fails closed (`STEP_UNKNOWN_FAIL_CLOSED`, `path_feasible=False`) on undecidable nonlinear `GUARD`.
+  - `P2-06`: Hand-crafted malicious `AX0\x02` (`L0v2`) binary bypassing L1 text lexer is caught and rejected by `validate_wellformed_ast` inside `decode_l0_v2_binary`.
+"""
+import ast as _py_ast
+import hashlib, os, shutil, struct, subprocess, sys, tempfile, time, unittest
+
+REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
+if REPO_ROOT not in sys.path:
+    sys.path.insert(0, REPO_ROOT)
+
+from axiomc.ast_nodes import Instruction, NodeDecl, SpecBlock
+from axiomc.codegen_wasm import generate_wasm_module
+from axiomc.codegen_x86_64 import generate_x86_64_elf
+from axiomc.gbnf_gen import validate_line_against_scoped_gbnf
+from axiomc.ir import (
+    L0_V2_MAGIC, _body_enc, _budget_enc, _params_enc, _spec_enc, _str_enc, _str_list_enc, _uvar_enc,
+    compute_node_merkle_hash, decode_l0_binary, decode_l0_v2_binary, encode_l0_v2_binary,
+)
+from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
+from axiomc.mcp_server import AxiomMCPServer
+from axiomc.merkle_cache import AxiomMerkleCache
+from axiomc.smt_verifier import verify_program_smt
+from axiomc.static_analyzer import analyze_program_static
+from axiomc.step_checker import check_partial_step
+from axiomc.synth import synthesize_program_cegis
+from axiomc.wasm_vm import AxiomWasmVM
+
+
+class TestPhase18ParseSafeSuite(unittest.TestCase):
+    def setUp(self):
+        self.tmp = tempfile.mkdtemp(prefix="ax_p18_test_")
+
+    def tearDown(self):
+        shutil.rmtree(self.tmp, ignore_errors=True)
+
+    def test_01_zero_sympify_or_eval_calls_anywhere_in_axiomc_codebase(self):
+        """RT-01 / P2-01: Static AST + text audit verifying `sympify` and `eval(`/`exec(` calls do not exist in `axiomc/`."""
+        for root, _, files in os.walk(os.path.join(REPO_ROOT, "axiomc")):
+            if "__pycache__" in root:
+                continue
+            for fn in files:
+                if not fn.endswith(".py"):
+                    continue
+                with open(os.path.join(root, fn), encoding="utf-8") as _f:
+                    src = _f.read()
+                self.assertNotIn("sympify", src, f"Forbidden sympify found in {fn}")
+                for _nd in _py_ast.walk(_py_ast.parse(src)):
+                    if isinstance(_nd, _py_ast.Call):
+                        if isinstance(_nd.func, _py_ast.Name):
+                            self.assertNotIn(_nd.func.id, ("eval", "exec", "sympify"), f"Forbidden builtin {_nd.func.id}() in {fn}")
+                        elif isinstance(_nd.func, _py_ast.Attribute):
+                            self.assertNotEqual(_nd.func.attr, "sympify", f"Forbidden .sympify() call in {fn}")
+
+        bad_cegis = (
+            "!AXIOM v0.1 @verified\n@node #bad_s\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
+            "  SPEC:\n    PRE: x >= 0\n    POST: OUT == 10**10**7\n  BODY:\n    %0 = ADD [x, ?c_k]\n    RET %0\n"
+        )
+        with self.assertRaises(SyntaxErrorAxiom):
+            synthesize_program_cegis(bad_cegis)
+
+    def test_02_semantic_named_ssa_registers_end_to_end_and_alpha_merkle_parity(self):
+        """ADR-002.1: Named SSA registers (`%gross_after_fee`, `%net_payout`) work across C11/Wasm/x86_64/L0v2 and hash identically to `%0`, `%1`."""
+        named_src = """!AXIOM v0.1 @verified
+@node #settle_named
+  IN: [gross: Int64, fee: Int64]
+  OUT: Int64
+  CAPS: []
+  BUDGET: [Latency<=2ms, Mem<=4KB]
+  SPEC:
+    PRE: gross >= 100 AND gross <= 50000 AND fee >= 0 AND fee <= 100
+    POST: OUT >= 0 AND OUT <= 50000
+    TEST: [1000, 35] => 965
+  BODY:
+    %gross_after_fee = SUB [gross, fee]
+    %net_payout = ADD [%gross_after_fee, 0]
+    RET %net_payout
+"""
+        pos_src = """!AXIOM v0.1 @verified
+@node #settle_pos
+  IN: [a: Int64, b: Int64]
+  OUT: Int64
+  CAPS: []
+  BUDGET: [Latency<=2ms, Mem<=4KB]
+  SPEC:
+    PRE: a >= 100 AND a <= 50000 AND b >= 0 AND b <= 100
+    POST: OUT >= 0 AND OUT <= 50000
+    TEST: [1000, 35] => 965
+  BODY:
+    %0 = SUB [a, b]
+    %1 = ADD [%0, 0]
+    RET %1
+"""
+        p_named = parse_l1(named_src)
+        p_pos = parse_l1(pos_src)
+        self.assertEqual(analyze_program_static(p_named), [])
+        self.assertEqual(verify_program_smt(p_named)[0].status, "PROVED")
+
+        h_named = compute_node_merkle_hash(p_named.nodes[0])
+        h_pos = compute_node_merkle_hash(p_pos.nodes[0])
+        self.assertEqual(h_named, h_pos)
+
+        dec_v2 = decode_l0_binary(encode_l0_v2_binary(p_named))
+        self.assertEqual(compute_node_merkle_hash(dec_v2.nodes[0]), h_named)
+
+        rc, _, _, _ = AxiomMerkleCache(cache_dir=self.tmp).invoke_node(p_named, int_args=[1000, 35])
+        rw = AxiomWasmVM(generate_wasm_module(p_named).wasm_bytes).invoke("#settle_named", [1000, 35])
+        elf_p = os.path.join(self.tmp, "named_x86")
+        with open(elf_p, "wb") as f:
+            f.write(generate_x86_64_elf(p_named).elf_bytes)
+        os.chmod(elf_p, 0o755)
+        rx = subprocess.run([elf_p, "1000", "35"], capture_output=True, text=True, check=True).stdout.strip()
+        self.assertEqual((rc.val, rw.val, rx), (965, 965, "OK(val=965, err=0)"))
+
+        ok_g, msg_g = validate_line_against_scoped_gbnf(p_named, "%bonus_adj = ADD [%net_payout, 5]", "#settle_named", ["%gross_after_fee", "%net_payout"])
+        self.assertTrue(ok_g, msg_g)
+
+    def test_03_unbalanced_delimiters_and_bad_opcode_arity_rejected(self):
+        """RT-02: Unclosed brackets, parens, extra commas, and wrong operand counts fail at parse_l1."""
+        bad_cases = [
+            "%0 = ADD [n, 1",
+            "%0 = ADD n, 1]",
+            "%0 = ADD [n]",
+            "%0 = ADD [n, 1, 2]",
+            "%0 = ADD [n, ]",
+            "%0 = GUARD n > 0 ELSE RET 0",
+            "%0 = GUARD (n > 0 ELSE RET 0",
+            "%0 = CALL #fn [n",
+        ]
+        for line_b in bad_cases:
+            src = f"!AXIOM v0.1 @core\n@node #b\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: n >= 0\n  BODY:\n    {line_b}\n    RET %0\n"
+            with self.assertRaises(SyntaxErrorAxiom, msg=f"Failed to reject: {line_b}"):
+                parse_l1(src)
+
+    def test_04_out_of_range_integer_literals_rejected_in_python_frontend(self):
+        """P1-03 (Python): 26-digit and > INT64_MAX literals rejected immediately at parse time."""
+        for lit in ("9223372036854775808", "-9223372036854775809", "99999999999999999999999999"):
+            src = f"!AXIOM v0.1 @verified\n@node #ovf_lit\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CONST {lit}\n    RET %0\n"
+            with self.assertRaises(SyntaxErrorAxiom, msg=f"Literal {lit} was not rejected!"):
+                parse_l1(src)
+
+        ok_min = parse_l1("!AXIOM v0.1 @core\n@node #min_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST -9223372036854775808\n    RET %0\n")
+        self.assertEqual(len(ok_min.nodes), 1)
+
+    def test_05_undeclared_identifiers_unknown_types_and_duplicate_decls_rejected(self):
+        """P1-04: Undeclared variables, unknown types, garbage OUT:, and duplicate @nodes fail closed."""
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @verified\n@node #u1\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = ADD [y, 1]\n    RET %0\n")
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @verified\n@node #u2\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= z\n  BODY:\n    %0 = VAL x\n    RET %0\n")
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @core\n@node #u3\n  IN: [x: #NonExistent]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @core\n@node #u4\n  IN: [x: Int64]\n  OUT: Int64 GarbageTokens\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @core\n@node #dup\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = VAL x\n    RET %0\n@node #dup\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
+
+    def test_06_anti_dos_verifier_ceilings_fast_rejection_under_250ms(self):
+        """P1-06: Giant source, deep nested parens (3000), `10**10**7`, and 200 conjuncts reject cleanly in < 250ms."""
+        t0 = time.perf_counter()
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @verified\n@node #pow\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    POST: OUT == 10**10**7\n  BODY:\n    %0 = VAL x\n    RET %0\n")
+        deep_expr = "(" * 1500 + "x" + ")" * 1500
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1(f"!AXIOM v0.1 @core\n@node #deep\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n  BODY:\n    %0 = VAL {deep_expr}\n    RET %0\n")
+        many_conj = " AND ".join("x >= 0" for _ in range(200))
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1(f"!AXIOM v0.1 @verified\n@node #conj\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: []\n  SPEC:\n    PRE: {many_conj}\n  BODY:\n    %0 = VAL x\n    RET %0\n")
+        with self.assertRaises(SyntaxErrorAxiom):
+            parse_l1("!AXIOM v0.1 @core\n" + ("// " + "A" * 1000 + "\n") * 300)
+        elapsed_ms = (time.perf_counter() - t0) * 1000.0
+        self.assertLess(elapsed_ms, 250.0, f"Anti-DoS rejections took too long: {elapsed_ms:.1f}ms")
+
+    def test_07_step_checker_blocks_newline_injection_and_fails_closed_on_unknown(self):
+        """P2-05: `step_checker` rejects multi-line `candidate_line` and returns `STEP_UNKNOWN_FAIL_CLOSED` on nonlinear GUARD."""
+        base = "!AXIOM v0.1 @verified\n@node #nl_step\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0\n  BODY:\n    %0 = ADD [a, 1]\n"
+        inj = check_partial_step(base, candidate_line="%1 = ADD [b, 1]\n    RET %1\n@node #injected")
+        self.assertEqual((inj.status, inj.path_feasible), ("PRUNE_SYNTAX", False))
+
+        unk = check_partial_step(base, candidate_line="%1 = GUARD (a * b >= 10) ELSE RET Rejected(0)")
+        self.assertEqual((unk.status, unk.path_feasible), ("STEP_UNKNOWN_FAIL_CLOSED", False))
+
+    def test_08_l0v2_binary_decoder_enforces_lexer_hygiene_and_symbol_table(self):
+        """P2-06: Crafted `AX0\\x02` binary containing C injection or undeclared variable is rejected by `decode_l0_v2_binary`."""
+        p = bytearray([1, 0])
+        for _ in range(6):
+            p.extend(_uvar_enc(0))
+        p.extend(_uvar_enc(1))
+        hostile_nd = NodeDecl(
+            name="#pwn",
+            inputs=[("x", "Int64")],
+            out_type="Int64",
+            caps=[],
+            budget={},
+            spec=SpecBlock(),
+            body=[Instruction(reg="%0", op="VAL", args='x); system("id")')],
+            ret_expr="%0",
+        )
+        nh = compute_node_merkle_hash(hostile_nd)
+        p.extend(bytes.fromhex(nh[3:]))
+        p.extend(_str_enc("#pwn"))
+        p.extend(_params_enc([("x", "Int64")]))
+        p.extend(_str_enc("Int64"))
+        p.extend(_str_list_enc([]))
+        p.extend(_budget_enc({}))
+        p.extend([0, 0])
+        p.extend(_spec_enc(SpecBlock()))
+        p.extend(_body_enc(hostile_nd.body, "%0"))
+        p.extend(_uvar_enc(0))
+        p.extend(_uvar_enc(0))
+        payload = bytes(p)
+        crafted_blob = L0_V2_MAGIC + struct.pack(">I", len(payload)) + hashlib.sha256(payload).digest() + payload
+
+        with self.assertRaises(ValueError) as ctx:
+            decode_l0_v2_binary(crafted_blob)
+        self.assertIn("well-formedness", str(ctx.exception))
+
+    def test_09_cli_and_mcp_reject_retired_l2_format(self):
+        """P0-27: CLI `transcode --to l2` exits non-zero and MCP `axiom_transcode(to='l2')` rejects."""
+        pkt = os.path.join(REPO_ROOT, "examples/numeric_fuel_domains/packet_header.ax")
+        r_cli = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "transcode", pkt, "--to", "l2"], cwd=REPO_ROOT, capture_output=True, text=True)
+        self.assertNotEqual(r_cli.returncode, 0)
+
+        with open(pkt, encoding="utf-8") as _pf:
+            pkt_src = _pf.read()
+        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_l2"))
+        resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "axiom_transcode", "arguments": {"source": pkt_src, "to": "l2"}}})
+        self.assertTrue(resp["result"]["isError"])
+
+
+if __name__ == "__main__":
+    unittest.main()
diff -ruN clean_p17/tests/test_phase10_async_streams_persist_suite.py clean_p18/tests/test_phase10_async_streams_persist_suite.py
--- clean_p17/tests/test_phase10_async_streams_persist_suite.py 2026-12-13 02:53:47.360065826 +0000
+++ clean_p18/tests/test_phase10_async_streams_persist_suite.py 2026-12-13 03:00:12.933888060 +0000
@@ -8,7 +8,7 @@
 from axiomc.cli import build_standalone_elf
 from axiomc.codegen_wasm import generate_wasm_module
 from axiomc.gbnf_gen import generate_scoped_gbnf
-from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, decode_l2_stream, encode_l0_binary, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.merkle_cache import AxiomMerkleCache
 from axiomc.smt_verifier import verify_program_smt
@@ -42,10 +42,7 @@

         h_orig = compute_node_merkle_hash(prog.nodes[1])
         self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_binary(prog)).nodes[1]), h_orig)
-        l2_toks, _ = encode_l2_stream(prog.nodes[1])
-        for tok in ("<AX_SPAWN>", "<AX_AWAIT>", "<AX_CHAN_NEW>", "<AX_SEND>", "<AX_RECV>", "<AX_PLOAD>", "<AX_PDELTA>"):
-            self.assertIn(tok, l2_toks)
-        self.assertEqual(compute_node_merkle_hash(decode_l2_stream(l2_toks, verify_merkle=True)), h_orig)
+        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v2_binary(prog)).nodes[1]), h_orig)

     def test_02_structured_concurrency_blocks_orphans_double_await_task_budget_and_cap_escalation(self):
         orphan = self.pipe_src.replace("    %3 = AWAIT [%1]\n", "").replace("    %6 = SEND [%4, %3]", "    %6 = SEND [%4, %2]")
diff -ruN clean_p17/tests/test_phase13_algebraic_data_suite.py clean_p18/tests/test_phase13_algebraic_data_suite.py
--- clean_p17/tests/test_phase13_algebraic_data_suite.py    2026-12-13 02:53:47.362243726 +0000
+++ clean_p18/tests/test_phase13_algebraic_data_suite.py    2026-12-13 03:00:12.934362640 +0000
@@ -10,7 +10,7 @@
 from axiomc.cli import build_standalone_elf
 from axiomc.codegen_wasm import generate_wasm_module
 from axiomc.infer_bridge import DeterministicMockBackend, LlamaCppBackend, generate_return_gbnf
-from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, decode_l2_stream, encode_l0_binary, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.mcp_server import AxiomMCPServer
 from axiomc.merkle_cache import AxiomMerkleCache
@@ -116,10 +116,7 @@
         # Lossless L0 binary & L2 single-token round-trip for 0xE05A..0xE05F!
         h0 = compute_node_merkle_hash(prog.nodes[0])
         self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_binary(prog)).nodes[0]), h0)
-        l2_toks, _ = encode_l2_stream(prog.nodes[0])
-        for tok in ("<AX_LEN>", "<AX_SLICE>", "<AX_CONCAT>", "<AX_FIND>", "<AX_PARSE_INT>", "<AX_BYTES_VIEW>"):
-            self.assertIn(tok, l2_toks)
-        self.assertEqual(compute_node_merkle_hash(decode_l2_stream(l2_toks, verify_merkle=True)), h0)
+        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v2_binary(prog)).nodes[0]), h0)

         # Valid integer string -> 4250; invalid syntax -> total Match Err -> -1 (0 exceptions!)
         r_ok, _, _, _ = self.cache.invoke_node(prog, str_arg="AMT:4250")
diff -ruN clean_p17/tests/test_phase14_multitheory_synth_suite.py clean_p18/tests/test_phase14_multitheory_synth_suite.py
--- clean_p17/tests/test_phase14_multitheory_synth_suite.py 2026-12-13 02:53:47.362948277 +0000
+++ clean_p18/tests/test_phase14_multitheory_synth_suite.py 2026-12-13 03:00:12.934817460 +0000
@@ -8,7 +8,7 @@
 from axiomc import __version__
 from axiomc.cli import build_standalone_elf
 from axiomc.codegen_wasm import generate_wasm_module
-from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, decode_l2_stream, encode_l0_binary, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.mcp_server import AxiomMCPServer
 from axiomc.merkle_cache import AxiomMerkleCache
@@ -45,9 +45,7 @@
         # Lossless L0 & L2 round-trip preserving DOMAIN: & conversion opcodes (0xE060..0xE063)
         h_orig = compute_node_merkle_hash(prog.nodes[2])
         self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_binary(prog)).nodes[2]), h_orig)
-        toks, _ = encode_l2_stream(prog.nodes[2])
-        self.assertIn("<AX_DOMAIN>", toks); self.assertIn("<AX_BV2INT>", toks); self.assertIn("<AX_INT2DEC>", toks)
-        self.assertEqual(compute_node_merkle_hash(decode_l2_stream(toks, verify_merkle=True)), h_orig)
+        self.assertEqual(compute_node_merkle_hash(decode_l0_binary(encode_l0_v2_binary(prog)).nodes[2]), h_orig)
         print(f"\n  [P14 MULTITHEORY] @systems+@finance+@async DAG PROVED, C11===Wasm (28160) & L0/L2 ({h_orig}) ✓")

     def test_02_multitheory_domain_isolation_still_blocks_cross_contamination_inside_capsule(self):
diff -ruN clean_p17/tests/test_phase16_v2_ga_suite.py clean_p18/tests/test_phase16_v2_ga_suite.py
--- clean_p17/tests/test_phase16_v2_ga_suite.py 2026-12-13 02:53:47.364232066 +0000
+++ clean_p18/tests/test_phase16_v2_ga_suite.py 2026-12-13 03:00:12.935233399 +0000
@@ -177,8 +177,6 @@
         self.assertEqual(rep["total_tasks"], 25)
         self.assertEqual(rep["slop_capture_pct"], 100.0)
         self.assertEqual(rep["pass_at_2_pct"], 100.0)
-        self.assertGreater(rep["l2_vs_python_token_reduction_pct"], 50.0)
-        self.assertGreater(rep["l2_vs_rust_token_reduction_pct"], 60.0)
         self.assertGreater(rep["l0_v2_vs_v1_size_reduction_pct"], 35.0)
         print(f"  [P16 AX-EVAL-002] 25/25 tasks: Capture=100%, pass@2=100%, L2 vs Py=-{rep['l2_vs_python_token_reduction_pct']}%, L0v2=-{rep['l0_v2_vs_v1_size_reduction_pct']}% ✓")

diff -ruN clean_p17/tests/test_phase2_suite.py clean_p18/tests/test_phase2_suite.py
--- clean_p17/tests/test_phase2_suite.py    2026-12-13 02:53:47.364803826 +0000
+++ clean_p18/tests/test_phase2_suite.py    2026-12-13 03:00:12.932715410 +0000
@@ -1,6 +1,6 @@
 """Phase 2 Core Compiler & SMT Verifier Suite (7 tests)."""
 import unittest
-from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_binary, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
 from axiomc.smt_verifier import verify_node_smt
 from axiomc.static_analyzer import analyze_program_static
@@ -57,8 +57,8 @@
     def test_02_trilayer_isomorphic_roundtrip_and_l2(self):
         prog = parse_l1(VALID_PROGRAM)
         self.assertEqual(emit_l1(prog), emit_l1(decode_l0_binary(encode_l0_binary(prog))))
-        toks, raw = encode_l2_stream(prog.nodes[0])
-        self.assertIn("<AX_NODE>", toks); self.assertIn("<AX_GATE>", toks); self.assertGreater(len(raw), 10)
+        b_v2 = encode_l0_v2_binary(prog)
+        self.assertEqual(compute_node_merkle_hash(prog.nodes[0]), compute_node_merkle_hash(decode_l0_binary(b_v2).nodes[0]))
     def test_03_alpha_equivalence_merkle_hash(self):
         pa = parse_l1(VALID_PROGRAM)
         pb = parse_l1(VALID_PROGRAM.replace("#settle_tx", "#other_tx").replace("amount", "valor_brl").replace("discount", "cupom").replace("%3", "%9"))
diff -ruN clean_p17/tests/test_phase7_dx_evals_suite.py clean_p18/tests/test_phase7_dx_evals_suite.py
--- clean_p17/tests/test_phase7_dx_evals_suite.py   2026-12-13 02:53:47.367442896 +0000
+++ clean_p18/tests/test_phase7_dx_evals_suite.py   2026-12-13 03:00:12.933132630 +0000
@@ -11,7 +11,7 @@
 """
 import io, json, os, shutil, tempfile, time, unittest
 from axiomc.gbnf_gen import generate_scoped_gbnf
-from axiomc.ir import compute_node_merkle_hash, decode_l2_stream, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import parse_l1
 from axiomc.lsp_server import AxiomLSPServer
 from axiomc.mcp_server import AxiomMCPServer
@@ -44,22 +44,20 @@
     %1 = CALL l.Commit [%0]
     RET %0
 """
-        orig_node = parse_l1(src).nodes[0]
-        orig_hash = compute_node_merkle_hash(orig_node)
-        toks, raw = encode_l2_stream(orig_node)
-        self.assertGreater(len(raw), 12)
-        decoded = decode_l2_stream(toks, verify_merkle=True)
+        prog_src = parse_l1(src)
+        orig_hash = compute_node_merkle_hash(prog_src.nodes[0])
+        raw = encode_l0_v2_binary(prog_src)
+        self.assertGreater(len(raw), 40)
+        decoded = decode_l0_binary(raw).nodes[0]
         self.assertEqual(compute_node_merkle_hash(decoded), orig_hash)
         self.assertEqual(decoded.caps, ["#Ledger"])
         self.assertEqual(len(decoded.spec.tests), 1)

-        tampered = list(toks)
-        idx_op = tampered.index("<AX_VAL>")
-        tampered[idx_op] = "<AX_CONST>"
-        with self.assertRaises(ValueError) as ctx:
-            decode_l2_stream(tampered, verify_merkle=True)
-        self.assertIn("L2 Merkle integrity mismatch", str(ctx.exception))
-        print(f"\n  [P7 L2 BIDIR] Lossless L1 -> L2 -> AST round-trip ({orig_hash} == {compute_node_merkle_hash(decoded)}) + tamper check ✓")
+        tampered = bytearray(raw)
+        tampered[-1] ^= 0x01
+        with self.assertRaises(ValueError):
+            decode_l0_binary(bytes(tampered))
+        print(f"\n  [P7 L0v2 BIDIR] Lossless L1 -> L0v2 -> AST round-trip ({orig_hash} == {compute_node_merkle_hash(decoded)}) + tamper check ✓")

     def test_02_type_directed_scoped_gbnf_locks_regs_and_caps(self):
         src = """!AXIOM v0.1 @core
diff -ruN clean_p17/tests/test_phase9_numeric_fuel_suite.py clean_p18/tests/test_phase9_numeric_fuel_suite.py
--- clean_p17/tests/test_phase9_numeric_fuel_suite.py   2026-12-13 02:53:47.368957306 +0000
+++ clean_p18/tests/test_phase9_numeric_fuel_suite.py   2026-12-13 03:00:12.933538420 +0000
@@ -8,7 +8,7 @@
 from axiomc.cli import build_standalone_elf
 from axiomc.codegen_wasm import generate_wasm_module
 from axiomc.gbnf_gen import generate_scoped_gbnf
-from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, decode_l2_stream, encode_l0_binary, encode_l2_stream
+from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
 from axiomc.merkle_cache import AxiomMerkleCache
 from axiomc.smt_verifier import verify_program_smt
@@ -75,10 +75,8 @@
         dec_l0 = decode_l0_binary(blob)
         h_orig = compute_node_merkle_hash(sys_prog.nodes[0])
         self.assertEqual(h_orig, compute_node_merkle_hash(dec_l0.nodes[0]))
-        l2_toks, _ = encode_l2_stream(sys_prog.nodes[0])
-        self.assertIn("<AX_BAND>", l2_toks)
-        dec_l2 = decode_l2_stream(l2_toks, verify_merkle=True)
-        self.assertEqual(compute_node_merkle_hash(dec_l2), h_orig)
+        dec_v2 = decode_l0_binary(encode_l0_v2_binary(sys_prog)).nodes[0]
+        self.assertEqual(compute_node_merkle_hash(dec_v2), h_orig)
         print(f"\n  [P9 ISOLATION] Profile isolation, scoped GBNF & L0/L2 round-trip ({h_orig}) ✓")

     def test_02_systems_qfbv_proof_witness_shift_oob_and_bytes_arena(self):
```
