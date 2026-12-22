---
title: AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT_2026-12-13.patch
tier: archive
lang: pt
source: docs/project/03_Prototipos_e_Benchmarks/AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT_2026-12-13.patch
html: documentacao/arquivo/03-prototipos-e-benchmarks/ax-phase19-001b-v0-9-0-alpha-ax-sound-smt-2026-12-13/index.html
---

# AX-PHASE19-001B_v0.9.0-alpha_AX-SOUND-SMT_2026-12-13.patch

```
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/ast_nodes.py b/axiomc/ast_nodes.py
--- a/axiomc/ast_nodes.py   2026-12-13 12:14:38.970471596 +0000
+++ b/axiomc/ast_nodes.py   2026-12-13 12:14:39.064995550 +0000
@@ -177,6 +177,7 @@
     pre: List[str] = field(default_factory=list)
     post: List[str] = field(default_factory=list)
     inv: List[str] = field(default_factory=list)
+    decreases: List[str] = field(default_factory=list)
     tests: List[TestVector] = field(default_factory=list)

 @dataclass
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/cli.py b/axiomc/cli.py
--- a/axiomc/cli.py 2026-12-13 12:14:38.970758348 +0000
+++ b/axiomc/cli.py 2026-12-13 12:17:41.113609141 +0000
@@ -20,7 +20,7 @@
 from .registry import AxiomMerkleRegistry, RegistryError
 from .replay import ExecutionTape, ReplayError, record_execution, replay_execution
 from .resources import get_gbnf_grammar_text, get_native_compiler_source_path, get_primer_text, get_runtime_header_path
-from .smt_verifier import verify_equivalence, verify_program_smt
+from .smt_verifier import is_accepted_verdict, verify_equivalence, verify_program_smt
 from .static_analyzer import analyze_program_static
 from .graph_workspace import AxiomGraphWorkspace
 from .step_checker import check_partial_step
@@ -46,14 +46,16 @@
         return 1
     results, jrecs = verify_program_smt(prog), []
     for res in results:
-        if res.status != "PROVED":
-            print(json.dumps({"status": "REJECTED", "stage": "SMT_SPEC_CHECK", "target": res.node_name, "hash": res.node_hash, "delta": res.delta_report}, indent=2) if as_json else res.delta_report)
+        if not is_accepted_verdict(res.status):
+            out_st = "UNKNOWN_TIMEOUT" if res.status == "UNKNOWN_TIMEOUT" else "REJECTED"
+            print(json.dumps({"status": out_st, "stage": "SMT_SPEC_CHECK", "target": res.node_name, "hash": res.node_hash, "delta": res.delta_report}, indent=2) if as_json else (res.delta_report or out_st))
             return 1
-        jrecs.append({"target": res.node_name, "hash": res.node_hash, "engine": res.engine, "tier": res.proof_tier, "obligations": res.obligations_checked, "tests_passed": res.tests_passed, "status": "PROVED"})
+        jrecs.append({"target": res.node_name, "hash": res.node_hash, "engine": res.engine, "tier": res.proof_tier, "obligations": res.obligations_checked, "tests_passed": res.tests_passed, "status": res.status})
         if not as_json:
-            print(f"PROVED ✓  {res.node_name} ({res.node_hash}) [{res.proof_tier}/{res.engine}, {res.obligations_checked} obligations, {res.tests_passed} TESTs]")
+            print(f"{res.status} ✓  {res.node_name} ({res.node_hash}) [{res.proof_tier}/{res.engine}, {res.obligations_checked} obligations, {res.tests_passed} TESTs]")
     if as_json:
-        print(json.dumps({"status": "PROVED", "capsules": jrecs}, indent=2))
+        agg_status = "PROVED" if (jrecs and all(r["status"] == "PROVED" for r in jrecs)) else (jrecs[0]["status"] if len(jrecs) == 1 else "VERIFIED_MIXED_TIERS")
+        print(json.dumps({"status": agg_status, "capsules": jrecs}, indent=2))
     return 0


@@ -257,17 +259,22 @@
         _p = parse_l1(src); _tm = {t.name: t for t in _p.types}
         _d = next(d for d in _p.infers if (args.infer is None or d.name == args.infer))
         sys.stdout.write(generate_return_gbnf(_d, _tm)); return 0
-    elif args.cmd == "emit-c": print(generate_c11_module(parse_l1(src), runtime_header=get_runtime_header_path()))
-    elif args.cmd == "emit-wat": print(generate_wasm_module(parse_l1(src)).wat_text)
-    elif args.cmd == "emit-wit": print(emit_wit(parse_l1(src)))
-    elif args.cmd == "emit-wgsl":
-        if not args.experimental_target:
-            print("EXPERIMENTAL TARGET GATE: `wgsl` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
-        print(emit_wgsl_kernel(parse_l1(src)).source_code)
-    elif args.cmd == "emit-cuda":
-        if not args.experimental_target:
-            print("EXPERIMENTAL TARGET GATE: `cuda` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
-        print(emit_cuda_kernel(parse_l1(src)).source_code)
+    elif args.cmd in ("emit-c", "emit-wat", "emit-wit", "emit-wgsl", "emit-cuda"):
+        if args.cmd in ("emit-wgsl", "emit-cuda") and not args.experimental_target:
+            tgt_e = "wgsl" if args.cmd == "emit-wgsl" else "cuda"
+            print(f"EXPERIMENTAL TARGET GATE: `{tgt_e}` is an unverified experimental prototype in 0.9.0-alpha; pass `--experimental-target`.", file=sys.stderr); return 2
+        with open(os.devnull, "w", encoding="utf-8") as _dn:
+            _old_out = sys.stdout; sys.stdout = _dn
+            try: _rc_e = check_source(src, as_json=False)
+            finally: sys.stdout = _old_out
+        if _rc_e != 0:
+            check_source(src, as_json=False); return 1
+        prog_e = parse_l1(src)
+        if args.cmd == "emit-c": print(generate_c11_module(prog_e, runtime_header=get_runtime_header_path()))
+        elif args.cmd == "emit-wat": print(generate_wasm_module(prog_e).wat_text)
+        elif args.cmd == "emit-wit": print(emit_wit(prog_e))
+        elif args.cmd == "emit-wgsl": print(emit_wgsl_kernel(prog_e).source_code)
+        elif args.cmd == "emit-cuda": print(emit_cuda_kernel(prog_e).source_code)
     elif args.cmd == "build":
         prog = _load_program(src, registry_dir=args.registry)
         if args.target == "wasm":
@@ -314,7 +321,7 @@
             st_errs = analyze_program_static(prog)
             if st_errs: print("\n".join(st_errs)); return 1
             for sr in verify_program_smt(prog):
-                if sr.status != "PROVED": print(sr.delta_report); return 1
+                if not is_accepted_verdict(sr.status): print(sr.delta_report); return 1
             wart = generate_wasm_module(prog)
             tn = prog.nodes[0].name if args.node is None else args.node
             wres = AxiomWasmVM(wart.wasm_bytes).invoke(tn, int_list)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/codegen_x86_64.py b/axiomc/codegen_x86_64.py
--- a/axiomc/codegen_x86_64.py  2026-12-13 12:14:38.972096221 +0000
+++ b/axiomc/codegen_x86_64.py  2026-12-13 12:14:39.067973947 +0000
@@ -842,6 +842,7 @@
         else:
             raise CodegenSecurityError(f"Opcode '{op}' not supported in freestanding x86-64 backend")

+    ret_slot = alloc_temp()
     # RET expression
     m_wrap = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", node.ret_expr.strip())
     if m_wrap and m_wrap.group(1) in ("Err", "Rejected", "Escalated"):
@@ -852,6 +853,21 @@
             a.mov_r64_imm64(1, out_mask); a.and_r64_r64(0, 1)

     a.label(lbl_ok)
+    if node.proof_tier == "RUNTIME_CHECKED" and node.spec.post:
+        a.mov_rbp_disp_r64(ret_slot, 0)
+        for raw_post in node.spec.post:
+            out_v, prop = "OUT", raw_post.strip()
+            if "=>" in prop:
+                lh, rh = prop.split("=>", 1)
+                mb = re.search(r"\(([A-Za-z_][A-Za-z0-9_]*)\)", lh)
+                if mb: out_v = mb.group(1)
+                prop = rh.strip()
+            emit_expr(prop, {**slot_map, "OUT": ret_slot, out_v: ret_slot})
+            l_pok = fresh_lbl("post_ok")
+            a.test_r64_r64(0, 0); a.jcc("nz", l_pok)
+            a.mov_r64_rbp_disp(0, ret_slot); a.mov_r64_imm64(2, AX_ERR_POST_VIOLATED); a.jmp(lbl_err)
+            a.label(l_pok)
+        a.mov_r64_rbp_disp(0, ret_slot)
     a.mov_r64_imm64(2, AX_ERR_NONE)
     a.label(lbl_err)
     a.leave()
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/data/axiom0_v0.1.gbnf b/axiomc/data/axiom0_v0.1.gbnf
--- a/axiomc/data/axiom0_v0.1.gbnf  2026-12-13 12:14:38.978714118 +0000
+++ b/axiomc/data/axiom0_v0.1.gbnf  2026-12-13 12:14:39.064727126 +0000
@@ -1,4 +1,4 @@
-# AXIOM-0 v0.1 Official GBNF Grammar (Strict LL(1) for Constrained Decoding — v1.3.0)
+# AXIOM-0 v0.1 Official GBNF Grammar (Strict LL(1) for Constrained Decoding — v0.9.0-alpha Phase 19)
 root ::= header nl decl+
 header ::= "!AXIOM v0.1 " profile
 profile ::= "@core" | "@edge" | "@stochastic" | "@verified" | "@systems" | "@tensor" | "@finance" | "@async" | "@multitheory"
@@ -10,12 +10,12 @@
 hole-decl ::= "?hole " hash-id nl " IN: [" param-list? "]" nl " OUT: " type-expr nl " CAPS: [" hash-id-list? "]" nl " BUDGET: [" budget-list "]" nl (" DOMAIN: " profile nl)? (" TIER: " tier nl)? spec-block
 fill-decl ::= "@fill " hash-id " BY " ident "[" expr "]" nl body-block
 equiv-decl ::= "@equiv " hash-id " " hash-id nl
-tier ::= "SMT_PROVED" | "FUZZ_100K" | "RUNTIME_CHECKED"
-spec-block ::= " SPEC:" nl (" PRE: " bool-expr nl)* (" POST: " bool-expr nl)* (" INV: " bool-expr nl)* (" TEST: " expr nl)*
+tier ::= "SMT_PROVED" | "FUZZ_BOUNDED" | "FUZZ_100K" | "RUNTIME_CHECKED"
+spec-block ::= " SPEC:" nl (" PRE: " bool-expr nl)* (" POST: " bool-expr nl)* (" INV: " bool-expr nl)* (" DECREASES: " expr nl)* (" TEST: " expr nl)*
 body-block ::= " BODY:" nl (" " reg " = " opcode " " expr nl)+ " RET " expr nl
-opcode ::= "VAL" | "CONST" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR" | "GUARD" | "MATCH" | "MAP" | "FILTER" | "FOLD" | "PAR_MAP" | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE" | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT" | "LEN" | "SLICE" | "CONCAT" | "FIND" | "PARSE_INT" | "BYTES_VIEW" | "BV_TO_INT" | "INT_TO_DEC" | "DEC_TO_FLOAT"
+opcode ::= "VAL" | "CONST" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR" | "GUARD" | "MATCH" | "MAP" | "FILTER" | "FOLD" | "PAR_MAP" | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE" | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT" | "LOOP" | "LEN" | "SLICE" | "CONCAT" | "FIND" | "PARSE_INT" | "BYTES_VIEW" | "BV_TO_INT" | "INT_TO_DEC" | "DEC_TO_FLOAT"
 hash-id ::= "#" [a-zA-Z_][a-zA-Z0-9_]*
-reg ::= "%" [0-9]+
+reg ::= "%" ([a-z][a-z0-9_]* | [0-9]+)
 ident ::= [a-zA-Z_][a-zA-Z0-9_.]*
 ident-list ::= ident (", " ident)*
 hash-id-list ::= hash-id (", " hash-id)*
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/graph_workspace.py b/axiomc/graph_workspace.py
--- a/axiomc/graph_workspace.py 2026-12-13 12:14:38.972647030 +0000
+++ b/axiomc/graph_workspace.py 2026-12-13 12:17:41.116274631 +0000
@@ -16,7 +16,7 @@
 )
 from .ir import compute_node_merkle_hash, emit_l1, encode_l0_binary
 from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
-from .smt_verifier import SMTProofResult, verify_equivalence, verify_node_smt
+from .smt_verifier import SMTProofResult, _topological_node_order, is_accepted_verdict, verify_equivalence, verify_node_smt
 from .static_analyzer import analyze_node_static, synthesize_filled_hole_node


@@ -39,6 +39,7 @@
             "PRE:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.pre),
             "POST:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.post),
             "INV:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.inv),
+            "DEC:" + ";".join(re.sub(r"\s+", "", x) for x in decl.spec.decreases),
         ])
     elif isinstance(decl, HoleDecl):
         bud = ",".join(f"{k}{v}" for k, v in sorted(decl.budget.items()))
@@ -299,7 +300,7 @@
             nh = compute_node_merkle_hash(nd)
             dsig = self._deps_contract_sig(nd)
             cached = self._proof_cache.get(nm)
-            if cached is not None and cached[0] == nh and cached[1] == dsig and cached[2].status == "PROVED":
+            if cached is not None and cached[0] == nh and cached[1] == dsig and is_accepted_verdict(cached[2].status):
                 continue

             st_errs = analyze_node_static(
@@ -316,7 +317,7 @@
                 target_kind="@node", profile=self.profile,
             )
             reverified.append(nm)
-            if sr.status != "PROVED":
+            if not is_accepted_verdict(sr.status):
                 return False, (sr.delta_report or f"SMT Proof Failed for {nm}"), reverified
             self._proof_cache[nm] = (nh, dsig, sr)

@@ -435,7 +436,7 @@
                 dt = (time.perf_counter() - t0) * 1000.0
                 return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [], len(self.nodes), len(self.nodes), round(dt, 4), "\n".join(st_e))
             sr_f = verify_node_smt(synth, self.holes, self.types, self.nodes, self.fills, target_kind=f"@fill({obj.agent_meta})", profile=self.profile)
-            if sr_f.status != "PROVED":
+            if not is_accepted_verdict(sr_f.status):
                 if transactional: _rollback()
                 dt = (time.perf_counter() - t0) * 1000.0
                 return GraphUpsertResult("REJECTED_ROLLED_BACK", self.workspace_id, name, kind, impact.change_kind, "", [name], len(self.nodes), len(self.nodes), round(dt, 4), sr_f.delta_report)
@@ -483,7 +484,7 @@
         dirty = []
         for nm, nd in self.nodes.items():
             c = self._proof_cache.get(nm)
-            if c is None or c[0] != compute_node_merkle_hash(nd) or c[1] != self._deps_contract_sig(nd) or c[2].status != "PROVED":
+            if c is None or c[0] != compute_node_merkle_hash(nd) or c[1] != self._deps_contract_sig(nd) or not is_accepted_verdict(c[2].status):
                 dirty.append(nm)
         if dirty:
             ok, err, _ = self._verify_node_set(dirty)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/ir.py b/axiomc/ir.py
--- a/axiomc/ir.py  2026-12-13 12:14:38.973160842 +0000
+++ b/axiomc/ir.py  2026-12-13 12:14:39.067660621 +0000
@@ -156,14 +156,14 @@
         bud = ", ".join(f"{k}{v}" for k, v in h.budget.items())
         lines.extend([f"?hole {h.name}", f"  IN: [{params}]", f"  OUT: {h.out_type}", f"  CAPS: [{', '.join(h.caps)}]", f"  BUDGET: [{bud}]"])
         if h.proof_tier != "SMT_PROVED": lines.append(f"  TIER: {h.proof_tier}")
-        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in h.spec.pre] + [f"    POST: {p}" for p in h.spec.post] + [f"    INV: {p}" for p in h.spec.inv] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in h.spec.tests] + [""])
+        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in h.spec.pre] + [f"    POST: {p}" for p in h.spec.post] + [f"    INV: {p}" for p in h.spec.inv] + [f"    DECREASES: {d}" for d in h.spec.decreases] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in h.spec.tests] + [""])
     for n in prog.nodes:
         params = ", ".join(f"{k}: {v}" for k, v in n.inputs)
         bud = ", ".join(f"{k}{v}" for k, v in n.budget.items())
         lines.extend([f"@node {n.name}", f"  IN: [{params}]", f"  OUT: {n.out_type}", f"  CAPS: [{', '.join(n.caps)}]", f"  BUDGET: [{bud}]"])
         if n.domain: lines.append(f"  DOMAIN: {n.domain}")
         if n.proof_tier != "SMT_PROVED": lines.append(f"  TIER: {n.proof_tier}")
-        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in n.spec.pre] + [f"    POST: {p}" for p in n.spec.post] + [f"    INV: {p}" for p in n.spec.inv] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in n.spec.tests] + ["  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in n.body] + [f"    RET {n.ret_expr}", ""])
+        lines.extend(["  SPEC:"] + [f"    PRE: {p}" for p in n.spec.pre] + [f"    POST: {p}" for p in n.spec.post] + [f"    INV: {p}" for p in n.spec.inv] + [f"    DECREASES: {d}" for d in n.spec.decreases] + [f"    TEST: [{', '.join(map(str, tv.inputs))}] => {tv.expected}" for tv in n.spec.tests] + ["  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in n.body] + [f"    RET {n.ret_expr}", ""])
     for fl in prog.fills:
         lines.extend([f"@fill {fl.hole_name} BY {fl.agent_meta}", "  BODY:"] + [f"    {ins.reg} = {ins.op} {ins.args}".rstrip() for ins in fl.body] + [f"    RET {fl.ret_expr}", ""])
     for eq in prog.equivs:
@@ -197,7 +197,7 @@
 # =============================================================================
 L0_V2_MAGIC = b"AX0\x02"
 _L0V2_PROFILES = ["@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"]
-_L0V2_TIERS = ["SMT_PROVED", "FUZZ_100K", "RUNTIME_CHECKED"]
+_L0V2_TIERS = ["SMT_PROVED", "FUZZ_100K", "RUNTIME_CHECKED", "FUZZ_BOUNDED"]


 def _uvar_enc(v: int) -> bytes:
@@ -290,7 +290,7 @@
     out = bytearray()
     out.extend(_str_list_enc(spec.pre))
     out.extend(_str_list_enc(spec.post))
-    out.extend(_str_list_enc(spec.inv))
+    out.extend(_str_list_enc(list(spec.inv) + [f"__DECREASES__:{d}" for d in spec.decreases]))
     out.extend(_uvar_enc(len(spec.tests)))
     for tv in spec.tests:
         out.extend(_uvar_enc(len(tv.inputs)))
@@ -309,7 +309,9 @@
 def _spec_dec(buf: bytes, pos: int) -> Tuple[SpecBlock, int]:
     pre, pos = _str_list_dec(buf, pos)
     post, pos = _str_list_dec(buf, pos)
-    inv, pos = _str_list_dec(buf, pos)
+    raw_inv, pos = _str_list_dec(buf, pos)
+    inv = [x for x in raw_inv if not x.startswith("__DECREASES__:")]
+    decreases = [x[len("__DECREASES__:"):] for x in raw_inv if x.startswith("__DECREASES__:")]
     tc, pos = _uvar_dec(buf, pos)
     tests: List[TestVector] = []
     for _ in range(tc):
@@ -328,7 +330,7 @@
         else:
             ev = struct.unpack_from("<q", buf, pos)[0]; pos += 8
         tests.append(TestVector(inputs=in_vs, expected=ev, raw=f"[{', '.join(map(str, in_vs))}] => {ev}"))
-    return SpecBlock(pre=pre, post=post, inv=inv, tests=tests), pos
+    return SpecBlock(pre=pre, post=post, inv=inv, decreases=decreases, tests=tests), pos


 def _body_enc(body: List[Instruction], ret_expr: str) -> bytes:
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/lexer_parser.py b/axiomc/lexer_parser.py
--- a/axiomc/lexer_parser.py    2026-12-13 12:14:38.973777091 +0000
+++ b/axiomc/lexer_parser.py    2026-12-13 12:14:39.066150025 +0000
@@ -13,7 +13,7 @@
 )

 VALID_PROFILES = {"@core", "@edge", "@stochastic", "@verified", "@systems", "@tensor", "@finance", "@async", "@multitheory"}
-VALID_TIERS = {"SMT_PROVED", "FUZZ_100K", "RUNTIME_CHECKED"}
+VALID_TIERS = {"SMT_PROVED", "FUZZ_BOUNDED", "FUZZ_100K", "RUNTIME_CHECKED"}

 CORE_OPCODES = {
     "CONST", "VAL", "CONSTRUCT", "PROJECT", "UPDATE_LINEAR",
@@ -420,7 +420,7 @@
     def _parse_spec(self) -> SpecBlock:
         self.expect_lead("SPEC:")
         spec = SpecBlock()
-        while self.peek() and self.peek().lead in {"PRE:", "POST:", "INV:", "TEST:"}:
+        while self.peek() and self.peek().lead in {"PRE:", "POST:", "INV:", "DECREASES:", "TEST:"}:
             t = self.advance()
             if t.lead == "TEST:":
                 spec.tests.append(self._parse_test_vector(t.rest, t.line))
@@ -429,7 +429,8 @@
                 if t.lead == "PRE:": spec.pre.append(t.rest)
                 elif t.lead == "POST:": spec.post.append(t.rest)
                 elif t.lead == "INV:": spec.inv.append(t.rest)
-                if len(spec.pre) + len(spec.post) + len(spec.inv) > MAX_CONJUNCTS:
+                elif t.lead == "DECREASES:": spec.decreases.append(t.rest)
+                if len(spec.pre) + len(spec.post) + len(spec.inv) + len(spec.decreases) > MAX_CONJUNCTS:
                     raise SyntaxErrorAxiom(f"SPEC clause count exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS})", t.line)
         return spec

@@ -748,6 +749,11 @@
                 validate_general_expr_ast(inv, param_names | loop_vars, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="INV")
             except SafeExprError as exc:
                 raise SyntaxErrorAxiom(str(exc), line_base)
+        for dec in spec.decreases:
+            try:
+                validate_general_expr_ast(dec, param_names | loop_vars, allow_float=allow_float, allow_uint64=allow_uint64, allow_Constructors=ctors, context="DECREASES")
+            except SafeExprError as exc:
+                raise SyntaxErrorAxiom(str(exc), line_base)

     in_scope: Set[str] = set(param_names)
     defined_regs: Set[str] = set()
@@ -1072,6 +1078,16 @@
             validate_general_expr_ast(post, strict_params | {"OUT"}, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="POST")
         except SafeExprError as exc:
             raise SyntaxErrorAxiom(str(exc), line_base)
+    strict_loop_vars: Set[str] = set()
+    for ins_l in body:
+        if ins_l.op == "LOOP":
+            lp_s = parse_loop_args(ins_l.args)
+            if lp_s: strict_loop_vars.update(k for k, _ in lp_s.inits)
+    for dec in spec.decreases:
+        try:
+            validate_general_expr_ast(dec, strict_params | strict_loop_vars, allow_float=allow_fp, allow_uint64=allow_u64, allow_Constructors=ctors, context="DECREASES")
+        except SafeExprError as exc:
+            raise SyntaxErrorAxiom(str(exc), line_base)
     in_scope = set(strict_params)
     for ins in body:
         ln = ins.span.line if ins.span else line_base
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/lsp_server.py b/axiomc/lsp_server.py
--- a/axiomc/lsp_server.py  2026-12-13 12:14:38.973988161 +0000
+++ b/axiomc/lsp_server.py  2026-12-13 12:17:41.116801721 +0000
@@ -4,7 +4,7 @@
 from . import __version__
 from .ir import compute_node_merkle_hash
 from .lexer_parser import SyntaxErrorAxiom, parse_l1
-from .smt_verifier import verify_program_smt
+from .smt_verifier import is_accepted_verdict, verify_program_smt
 from .static_analyzer import analyze_program_static


@@ -27,7 +27,7 @@
         if diags:
             return diags
         for sr in verify_program_smt(prog):
-            if sr.status != "PROVED":
+            if not is_accepted_verdict(sr.status):
                 line0 = next((max(0, nd.span.line - 1) for nd in prog.nodes if nd.name == sr.node_name), 0)
                 diags.append({"range": {"start": {"line": line0, "character": 0}, "end": {"line": line0, "character": 80}}, "severity": 1, "source": "axiom-smt", "message": sr.delta_report or f"SMT Proof Failed for {sr.node_name}"})
         return diags
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/mcp_server.py b/axiomc/mcp_server.py
--- a/axiomc/mcp_server.py  2026-12-13 12:14:38.974300248 +0000
+++ b/axiomc/mcp_server.py  2026-12-13 12:17:41.114832671 +0000
@@ -44,7 +44,7 @@
 from .registry import AxiomMerkleRegistry, RegistryError
 from .replay import ExecutionTape, ReplayError, replay_execution
 from .resources import get_gbnf_grammar_text, get_primer_text
-from .smt_verifier import verify_equivalence, verify_program_smt
+from .smt_verifier import is_accepted_verdict, verify_equivalence, verify_program_smt
 from .static_analyzer import analyze_program_static
 from .graph_workspace import GraphWorkspaceManager
 from .step_checker import check_partial_step
@@ -115,18 +115,20 @@
         smt_results = verify_program_smt(prog)
         records = []
         for r in smt_results:
-            if r.status != "PROVED":
+            if not is_accepted_verdict(r.status):
                 return {
-                    "status": "REJECTED", "stage": "SMT_SPEC_CHECK",
+                    "status": "UNKNOWN_TIMEOUT" if r.status == "UNKNOWN_TIMEOUT" else "REJECTED",
+                    "stage": "SMT_SPEC_CHECK",
                     "target": r.node_name, "hash": r.node_hash, "delta": r.delta_report, "cache_hit": False,
                 }
             records.append({
-                "target": r.node_name, "hash": r.node_hash, "tier": r.proof_tier,
+                "target": r.node_name, "hash": r.node_hash, "tier": r.proof_tier, "verdict": r.status,
                 "engine": r.engine, "obligations": r.obligations_checked, "tests_passed": r.tests_passed,
             })

+        agg_st = "PROVED" if (records and all(rc["verdict"] == "PROVED" for rc in records)) else (records[0]["verdict"] if len(records) == 1 else "VERIFIED_MIXED_TIERS")
         res = {
-            "status": "PROVED", "capsules": records, "cache_hit": False,
+            "status": agg_st, "capsules": records, "cache_hit": False,
             "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
         }
         self._check_memo[digest] = dict(res)
@@ -194,7 +196,7 @@

     def _tool_build_wasm(self, args: Dict[str, Any]) -> Dict[str, Any]:
         chk = self._tool_check({"source": args["source"]})
-        if chk.get("status") != "PROVED":
+        if not is_accepted_verdict(str(chk.get("status", ""))) and chk.get("status") != "VERIFIED_MIXED_TIERS":
             return chk
         wart = generate_wasm_module(parse_l1(args["source"]))
         return {
@@ -210,7 +212,7 @@

     def _tool_run_wasm(self, args: Dict[str, Any]) -> Dict[str, Any]:
         chk = self._tool_check({"source": args["source"]})
-        if chk.get("status") != "PROVED":
+        if not is_accepted_verdict(str(chk.get("status", ""))) and chk.get("status") != "VERIFIED_MIXED_TIERS":
             return chk
         prog = parse_l1(args["source"])
         wart = generate_wasm_module(prog)
@@ -258,7 +260,7 @@
         if not args.get("experimental_ack", False):
             return {"status": "REJECTED_EXPERIMENTAL_GATE", "experimental": True, "error": "aarch64 is an unverified experimental prototype in 0.9.0-alpha; pass experimental_ack=true."}
         chk = self._tool_check({"source": args["source"]})
-        if chk.get("status") != "PROVED":
+        if not is_accepted_verdict(str(chk.get("status", ""))) and chk.get("status") != "VERIFIED_MIXED_TIERS":
             return chk
         aart = generate_aarch64_elf(parse_l1(args["source"]))
         return {
@@ -271,7 +273,7 @@

     def _tool_build_x86_64(self, args: Dict[str, Any]) -> Dict[str, Any]:
         chk = self._tool_check({"source": args["source"]})
-        if chk.get("status") != "PROVED":
+        if not is_accepted_verdict(str(chk.get("status", ""))) and chk.get("status") != "VERIFIED_MIXED_TIERS":
             return chk
         xart = generate_x86_64_elf(parse_l1(args["source"]))
         return {
@@ -359,7 +361,7 @@
         if not args.get("experimental_ack", False):
             return {"status": "REJECTED_EXPERIMENTAL_GATE", "experimental": True, "error": "wgsl/cuda are unverified experimental prototypes in 0.9.0-alpha; pass experimental_ack=true."}
         chk = self._tool_check({"source": args["source"]})
-        if chk.get("status") != "PROVED":
+        if not is_accepted_verdict(str(chk.get("status", ""))) and chk.get("status") != "VERIFIED_MIXED_TIERS":
             return chk
         tgt = args.get("target", "wgsl")
         gart = emit_wgsl_kernel(parse_l1(args["source"])) if tgt == "wgsl" else emit_cuda_kernel(parse_l1(args["source"]))
@@ -433,7 +435,7 @@
                 result = {
                     "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                     "structuredContent": payload,
-                    "isError": str(payload.get("status", "")).startswith(("REJECTED", "PRUNE_")),
+                    "isError": str(payload.get("status", "")).startswith(("REJECTED", "PRUNE_", "UNKNOWN_TIMEOUT")),
                 }
             else:
                 return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: '{method}'"}}
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/merkle_cache.py b/axiomc/merkle_cache.py
--- a/axiomc/merkle_cache.py    2026-12-13 12:14:38.974515395 +0000
+++ b/axiomc/merkle_cache.py    2026-12-13 12:17:41.113956601 +0000
@@ -10,7 +10,7 @@
 from .lexer_parser import parse_l1
 from .multi_theory import decimal_literal_to_scaled_int, get_node_decimal_scale
 from .resources import get_runtime_header_path
-from .smt_verifier import verify_program_smt
+from .smt_verifier import is_accepted_verdict, verify_program_smt
 from .static_analyzer import analyze_program_static
 from .telemetry import CAxRes, CAxStructOut, CAxTelemetry, C_CAP_FN, C_EXTERN_FN, C_EXTERN_STRUCT_FN, C_INFER_FN, format_axiom_telemetry, pack_f64_bits

@@ -62,7 +62,7 @@
         st_errs = analyze_program_static(prog)
         if st_errs: raise ValueError("\n".join(st_errs))
         for sr in verify_program_smt(prog):
-            if sr.status != "PROVED": raise ValueError(sr.delta_report or f"SMT Proof Failed for {sr.node_name}")
+            if not is_accepted_verdict(sr.status): raise ValueError(sr.delta_report or f"SMT Proof Failed for {sr.node_name} ({sr.status})")
         with open(c_p, "w", encoding="utf-8") as _cf:
             _cf.write(generate_c11_module(prog, runtime_header=self.rt_header_path, force_cow=self.force_cow))
         tmp_so = f"{so_p}.tmp.{os.getpid()}"
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/multi_theory.py b/axiomc/multi_theory.py
--- a/axiomc/multi_theory.py    2026-12-13 12:14:38.974832898 +0000
+++ b/axiomc/multi_theory.py    2026-12-13 12:17:41.111364550 +0000
@@ -1,810 +1,391 @@
 """
-AXIOM-0 Phase 9 (`v0.9.0`) Multi-Theory Formal Verification Engines:
-  1. `QF_BV` Exact Bit-Blasted Solver (`@systems`: UInt8/UInt32/UInt64/Bytes + BAND/BOR/BXOR/BNOT/SHL/SHR)
-  2. Sound Directed-Rounding Interval Arithmetic Solver (`@tensor`: Float32/Float64 + FADD/FSUB/FMUL/FDIV/FCLAMP/FABS)
-  3. Exact Fixed-Point Decimal Scaling Helpers (`@finance`: Decimal / Decimal<S> + DADD/DSUB/DMUL/DDIV)
-All engines emit genuine executable SMT-LIB2 scripts (`QF_BV`, `QF_NRA`, `QF_LIA`) and
-surgical `!AXIOM-DELTA v0.1` counterexamples (`WITNESS:`) on failure.
+AXIOM-0 Phase 19 (`AX-SOUND-SMT`) Multi-Theory Formal Verification Engines:
+  1. `Z3 QF_BV` Bit-Precise Unsigned Bit-Vector Solver (`@systems`)
+  2. Sound Directed-Rounding Interval Arithmetic Solver (`@tensor`)
+  3. Exact Fixed-Point Decimal Scaling Helpers (`@finance` over Z3 BitVec(128))
+Zero HiGHS / float-MILP fallbacks (`P1-01`, `P2-02`).
 """
 import ast
 from dataclasses import dataclass
 from decimal import Decimal as PyDecimal, ROUND_DOWN
-import math
-import re
-from typing import Any, Callable, Dict, List, Optional, Tuple
-import numpy as np
-from scipy.optimize import Bounds, LinearConstraint, milp
-
+import math, re, time
+from typing import Any, Dict, List, Optional, Tuple
+import z3
 from .ast_nodes import (
     NodeDecl, TypeDecl, is_decimal_type, is_systems_type, is_tensor_type,
     parse_decimal_scale, parse_loop_args, parse_steps_budget, systems_bitwidth,
 )
 from .ir import compute_node_merkle_hash
+from .safe_expr import parse_safe_python_ast

-
-# =============================================================================
-# 1. EXACT FIXED-POINT DECIMAL HELPERS (`@finance`)
-# =============================================================================
+Z3_OBLIGATION_TIMEOUT_MS = 2000
+Z3_CAPSULE_TIMEOUT_MS = 5000

 def decimal_literal_to_scaled_int(lit_str: str, scale: int) -> int:
-    """Converts a decimal literal string (e.g. '100.25' or '5') to exact scaled int64."""
-    d = PyDecimal(lit_str.strip())
-    factor = PyDecimal(10) ** scale
-    return int((d * factor).to_integral_value(rounding=ROUND_DOWN))
-
+    return int((PyDecimal(lit_str.strip()) * (PyDecimal(10) ** scale)).to_integral_value(rounding=ROUND_DOWN))

 def get_node_decimal_scale(node: NodeDecl) -> int:
     for _, pt in node.inputs:
         sc = parse_decimal_scale(pt.split("<Origin:", 1)[0].strip())
-        if sc is not None:
-            return sc
+        if sc is not None: return sc
     sc = parse_decimal_scale(node.out_type.split("<Origin:", 1)[0].strip())
     return sc if sc is not None else 4

-
 def rewrite_decimal_literals_to_scaled_ints(expr: str, scale: int) -> str:
-    """Rewrites decimal literals containing a dot (e.g. '100.50') to exact scaled integers."""
-    def _repl(m: re.Match) -> str:
-        return str(decimal_literal_to_scaled_int(m.group(0), scale))
-    return re.sub(r"(?<![A-Za-z0-9_])([0-9]+\.[0-9]+)(?![A-Za-z0-9_])", _repl, expr)
-
-
-# =============================================================================
-# 2. EXACT BIT-BLASTED QF_BV SOLVER (`@systems`)
-# =============================================================================
-
-class _BVSystem:
-    """
-    Exact Bit-Blasted 0/1 Linear Constraint Builder for QF_BV over arbitrary bitwidths (8, 32, 64).
-    Every bit-vector of width W is a list of W integer indices into a binary variable array b[0..N-1] in {0, 1},
-    where index 0 is LSB and index W-1 is MSB.
-    """
-
-    def __init__(self):
-        self.num_vars = 0
-        self.rows: List[List[Tuple[int, float]]] = []
-        self.lbs: List[float] = []
-        self.ubs: List[float] = []
-        self.named_bvs: Dict[str, List[int]] = {}
-        self._const0: Optional[int] = None
-        self._const1: Optional[int] = None
-
-    def new_bit(self) -> int:
-        idx = self.num_vars
-        self.num_vars += 1
-        return idx
-
-    def const_bit(self, val: int) -> int:
-        if val == 0:
-            if self._const0 is None:
-                self._const0 = self.new_bit()
-                self.add_lin([(self._const0, 1.0)], 0.0, 0.0)
-            return self._const0
-        if self._const1 is None:
-            self._const1 = self.new_bit()
-            self.add_lin([(self._const1, 1.0)], 1.0, 1.0)
-        return self._const1
-
-    def add_lin(self, terms: List[Tuple[int, float]], lb: float, ub: float) -> None:
-        self.rows.append(terms)
-        self.lbs.append(lb)
-        self.ubs.append(ub)
-
-    def new_bv(self, name: str, width: int) -> List[int]:
-        bits = [self.new_bit() for _ in range(width)]
-        self.named_bvs[name] = bits
-        return bits
-
-    def const_bv(self, value: int, width: int) -> List[int]:
-        mask = (1 << width) - 1
-        v = value & mask
-        return [self.const_bit((v >> i) & 1) for i in range(width)]
-
-    def resize_bv(self, bits: List[int], width: int) -> List[int]:
-        if len(bits) == width:
-            return bits
-        if len(bits) > width:
-            return bits[:width]
-        z = self.const_bit(0)
-        return bits + [z] * (width - len(bits))
-
-    def bit_and(self, a: int, b: int) -> int:
-        z = self.new_bit()
-        self.add_lin([(z, 1.0), (a, -1.0)], -np.inf, 0.0)
-        self.add_lin([(z, 1.0), (b, -1.0)], -np.inf, 0.0)
-        self.add_lin([(z, 1.0), (a, -1.0), (b, -1.0)], -1.0, np.inf)
-        return z
-
-    def bit_or(self, a: int, b: int) -> int:
-        z = self.new_bit()
-        self.add_lin([(z, 1.0), (a, -1.0)], 0.0, np.inf)
-        self.add_lin([(z, 1.0), (b, -1.0)], 0.0, np.inf)
-        self.add_lin([(z, 1.0), (a, -1.0), (b, -1.0)], -np.inf, 0.0)
-        return z
-
-    def bit_xor(self, a: int, b: int) -> int:
-        z = self.new_bit()
-        self.add_lin([(z, 1.0), (a, -1.0), (b, -1.0)], -np.inf, 0.0)
-        self.add_lin([(z, 1.0), (a, -1.0), (b, 1.0)], 0.0, np.inf)
-        self.add_lin([(z, 1.0), (a, 1.0), (b, -1.0)], 0.0, np.inf)
-        self.add_lin([(z, 1.0), (a, 1.0), (b, 1.0)], -np.inf, 2.0)
-        return z
-
-    def bit_not(self, a: int) -> int:
-        z = self.new_bit()
-        self.add_lin([(z, 1.0), (a, 1.0)], 1.0, 1.0)
-        return z
-
-    def bv_and(self, a: List[int], b: List[int]) -> List[int]:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        return [self.bit_and(x, y) for x, y in zip(aa, bb)]
-
-    def bv_or(self, a: List[int], b: List[int]) -> List[int]:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        return [self.bit_or(x, y) for x, y in zip(aa, bb)]
-
-    def bv_xor(self, a: List[int], b: List[int]) -> List[int]:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        return [self.bit_xor(x, y) for x, y in zip(aa, bb)]
-
-    def bv_not(self, a: List[int]) -> List[int]:
-        return [self.bit_not(x) for x in a]
-
-    def bv_shl_const(self, a: List[int], k: int) -> List[int]:
-        w = len(a)
-        if k <= 0:
-            return list(a)
-        z = self.const_bit(0)
-        if k >= w:
-            return [z] * w
-        return [z] * k + a[: w - k]
-
-    def bv_shr_const(self, a: List[int], k: int) -> List[int]:
-        w = len(a)
-        if k <= 0:
-            return list(a)
-        z = self.const_bit(0)
-        if k >= w:
-            return [z] * w
-        return a[k:] + [z] * k
-
-    def bv_add(self, a: List[int], b: List[int]) -> List[int]:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        out: List[int] = []
-        carry = self.const_bit(0)
-        for i in range(w):
-            s = self.new_bit()
-            c_next = self.new_bit()
-            self.add_lin([(aa[i], 1.0), (bb[i], 1.0), (carry, 1.0), (s, -1.0), (c_next, -2.0)], 0.0, 0.0)
-            out.append(s)
-            carry = c_next
-        return out
-
-    def bv_sub(self, a: List[int], b: List[int]) -> List[int]:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        nb = self.bv_not(bb)
-        one = self.const_bv(1, w)
-        return self.bv_add(self.bv_add(aa, nb), one)
-
-    def bv_eq_bit(self, a: List[int], b: List[int]) -> int:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        eq_all = self.const_bit(1)
-        for x, y in zip(aa, bb):
-            neq_i = self.bit_xor(x, y)
-            eq_i = self.bit_not(neq_i)
-            eq_all = self.bit_and(eq_all, eq_i)
-        return eq_all
-
-    def bv_ult_bit(self, a: List[int], b: List[int]) -> int:
-        w = max(len(a), len(b))
-        aa, bb = self.resize_bv(a, w), self.resize_bv(b, w)
-        pref_eq = self.const_bit(1)
-        lt_terms: List[Tuple[int, float]] = []
-        for i in range(w - 1, -1, -1):
-            na = self.bit_not(aa[i])
-            a_lt_b_i = self.bit_and(na, bb[i])
-            fire_i = self.bit_and(pref_eq, a_lt_b_i)
-            lt_terms.append((fire_i, 1.0))
-            if i > 0:
-                eq_i = self.bit_not(self.bit_xor(aa[i], bb[i]))
-                pref_eq = self.bit_and(pref_eq, eq_i)
-        res = self.new_bit()
-        self.add_lin(lt_terms + [(res, -1.0)], 0.0, 0.0)
-        return res
-
-    def assert_cmp(self, a: List[int], op: str, b: List[int]) -> None:
-        if op == "==":
-            w = max(len(a), len(b))
-            for x, y in zip(self.resize_bv(a, w), self.resize_bv(b, w)):
-                self.add_lin([(x, 1.0), (y, -1.0)], 0.0, 0.0)
-        elif op == "!=":
-            eq = self.bv_eq_bit(a, b)
-            self.add_lin([(eq, 1.0)], 0.0, 0.0)
-        elif op == "<":
-            lt = self.bv_ult_bit(a, b)
-            self.add_lin([(lt, 1.0)], 1.0, 1.0)
-        elif op == ">=":
-            lt = self.bv_ult_bit(a, b)
-            self.add_lin([(lt, 1.0)], 0.0, 0.0)
-        elif op == ">":
-            gt = self.bv_ult_bit(b, a)
-            self.add_lin([(gt, 1.0)], 1.0, 1.0)
-        elif op == "<=":
-            gt = self.bv_ult_bit(b, a)
-            self.add_lin([(gt, 1.0)], 0.0, 0.0)
-
-    def solve(self, target_names: List[str]) -> Optional[Dict[str, int]]:
-        n = self.num_vars
-        if n == 0:
-            return {}
-        m = len(self.rows)
-        if m == 0:
-            return {nm: 0 for nm in target_names}
-        from scipy.sparse import csc_matrix
-        r_idx, c_idx, vals = [], [], []
-        for ri, row in enumerate(self.rows):
-            merged: Dict[int, float] = {}
-            for ci, v in row:
-                merged[ci] = merged.get(ci, 0.0) + v
-            for ci, v in merged.items():
-                if v != 0.0:
-                    r_idx.append(ri); c_idx.append(ci); vals.append(v)
-        A = csc_matrix((vals, (r_idx, c_idx)), shape=(m, n))
-        res = milp(
-            c=np.zeros(n, dtype=float),
-            integrality=np.ones(n, dtype=int),
-            bounds=Bounds(lb=0.0, ub=1.0),
-            constraints=LinearConstraint(A, np.array(self.lbs, dtype=float), np.array(self.ubs, dtype=float)),
-        )
-        if res.status == 0 and res.x is not None:
-            sol: Dict[str, int] = {}
-            for nm in target_names:
-                if nm in self.named_bvs:
-                    v = 0
-                    for i, bi in enumerate(self.named_bvs[nm]):
-                        if int(round(res.x[bi])) == 1:
-                            v |= (1 << i)
-                    sol[nm] = v
-            return sol
-        if res.status == 2:
-            return None
-        raise RuntimeError(f"QF_BV HiGHS solver non-decisive status={res.status} ({res.message})")
-
-
-def _bv_eval_expr(sys_bv: _BVSystem, expr: str, env: Dict[str, List[int]], default_w: int) -> List[int]:
-    s = expr.strip()
-    py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", s)
-    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
-    tree = ast.parse(py_s, mode="eval").body
+    return re.sub(r"(?<![A-Za-z0-9_])([0-9]+\.[0-9]+)(?![A-Za-z0-9_])", lambda m: str(decimal_literal_to_scaled_int(m.group(0), scale)), expr)
+
+def _uext_to(bv: z3.BitVecRef, target_w: int) -> z3.BitVecRef:
+    w = bv.size()
+    return bv if w == target_w else (z3.ZeroExt(target_w - w, bv) if w < target_w else z3.Extract(target_w - 1, 0, bv))

-    def ev(nd: ast.AST) -> List[int]:
-        if isinstance(nd, ast.Constant) and isinstance(nd.value, int):
-            return sys_bv.const_bv(nd.value, default_w)
+def _z3_eval_unsigned_bv_expr(expr_str: str, env: Dict[str, z3.BitVecRef], default_w: int) -> z3.BitVecRef:
+    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="@systems QF_BV expression")
+    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
+    def ev(nd: ast.AST, w_hint: int) -> z3.BitVecRef:
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, int) and not isinstance(nd.value, bool):
+            if nd.value < 0 or nd.value >= (1 << 64): raise ValueError(f"Unsigned BV literal {nd.value} out of range")
+            return z3.BitVecVal(nd.value & ((1 << w_hint) - 1), w_hint)
         if isinstance(nd, ast.Name):
-            if nd.id not in emap:
-                raise ValueError(f"Unknown BV symbol '{nd.id}' in '{expr}'")
+            if nd.id not in emap: raise ValueError(f"Unknown BV symbol '{nd.id}'")
             return emap[nd.id]
+        if isinstance(nd, ast.UnaryOp):
+            inner = ev(nd.operand, w_hint)
+            if isinstance(nd.op, ast.Invert): return ~inner
+            if isinstance(nd.op, ast.UAdd): return inner
+            raise ValueError(f"Unsupported unary op {type(nd.op).__name__}")
         if isinstance(nd, ast.BinOp):
-            l, r = ev(nd.left), ev(nd.right)
-            if isinstance(nd.op, ast.Add): return sys_bv.bv_add(l, r)
-            if isinstance(nd.op, ast.Sub): return sys_bv.bv_sub(l, r)
-            if isinstance(nd.op, ast.BitAnd): return sys_bv.bv_and(l, r)
-            if isinstance(nd.op, ast.BitOr): return sys_bv.bv_or(l, r)
-            if isinstance(nd.op, ast.BitXor): return sys_bv.bv_xor(l, r)
-        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Invert):
-            return sys_bv.bv_not(ev(nd.operand))
-        raise ValueError(f"Unsupported BV expression AST in '{expr}': {ast.dump(nd)}")
-
-    return ev(tree)
-
-
-def _negate_bv_op(op: str) -> str:
-    return {"<=": ">", "<": ">=", ">=": "<", ">": "<=", "==": "!=", "!=": "=="}[op]
-
-
-def _parse_simple_ineq(atom: str) -> Optional[Tuple[str, str, str]]:
-    a = atom.strip().strip("()")
-    for op in ("<=", ">=", "==", "!=", "<", ">"):
-        if op in a:
-            l, r = a.split(op, 1)
-            return l.strip(), op, r.strip()
-    return None
-
-
-def _split_and(s: str) -> List[str]:
-    return [p.strip().strip("()") for p in re.split(r"\bAND\b", s.strip().strip("()")) if p.strip()]
-
-
-def export_qfbv_smtlib2(node: NodeDecl, default_w: int) -> str:
-    lines = [
-        f"; AXIOM-0 Executable QF_BV Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})",
-        "(set-logic QF_BV)",
-    ]
+            l = ev(nd.left, w_hint); r = ev(nd.right, l.size()); w = max(l.size(), r.size()); la, ra = _uext_to(l, w), _uext_to(r, w)
+            if isinstance(nd.op, ast.Add): return la + ra
+            if isinstance(nd.op, ast.Sub): return la - ra
+            if isinstance(nd.op, ast.Mult): return la * ra
+            if isinstance(nd.op, ast.BitAnd): return la & ra
+            if isinstance(nd.op, ast.BitOr): return la | ra
+            if isinstance(nd.op, ast.BitXor): return la ^ ra
+            if isinstance(nd.op, ast.LShift): return la << ra
+            if isinstance(nd.op, ast.RShift): return z3.LShR(la, ra)
+        raise ValueError(f"Unsupported BV expression AST '{type(nd).__name__}'")
+    return ev(tree, default_w)
+
+def _z3_eval_unsigned_bv_bool(expr_str: str, env: Dict[str, z3.BitVecRef], default_w: int) -> z3.BoolRef:
+    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="@systems QF_BV predicate")
+    def ev_b(nd: ast.AST) -> z3.BoolRef:
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
+        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
+        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_b(nd.operand))
+        if isinstance(nd, ast.BoolOp):
+            vals = [ev_b(v) for v in nd.values]
+            return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
+        if isinstance(nd, ast.Compare):
+            conj = []; lv = _z3_eval_unsigned_bv_expr(ast.unparse(nd.left).replace("__AXR_", "%"), env, default_w)
+            for op, comp in zip(nd.ops, nd.comparators):
+                rv = _z3_eval_unsigned_bv_expr(ast.unparse(comp).replace("__AXR_", "%"), env, lv.size())
+                w = max(lv.size(), rv.size()); la, ra = _uext_to(lv, w), _uext_to(rv, w)
+                if isinstance(op, ast.Eq): conj.append(la == ra)
+                elif isinstance(op, ast.NotEq): conj.append(la != ra)
+                elif isinstance(op, ast.Lt): conj.append(z3.ULT(la, ra))
+                elif isinstance(op, ast.LtE): conj.append(z3.ULE(la, ra))
+                elif isinstance(op, ast.Gt): conj.append(z3.UGT(la, ra))
+                elif isinstance(op, ast.GtE): conj.append(z3.UGE(la, ra))
+                else: raise ValueError(f"Unsupported comparator {type(op).__name__}")
+                lv = rv
+            return z3.And(*conj) if len(conj) > 1 else conj[0]
+        raise ValueError(f"Non-boolean atom '{type(nd).__name__}'")
+    return ev_b(tree)
+
+def export_qfbv_smtlib2(node: NodeDecl, default_w: int, solver: Optional[z3.Solver] = None) -> str:
+    hdr = f"; AXIOM-0 Executable Z3 QF_BV Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})\n(set-logic QF_BV)\n"
+    if solver is not None: return hdr + solver.to_smt2()
+    lines = [hdr.rstrip()]
     for pname, ptype in node.inputs:
-        if "@cap" in ptype or "Bytes" in ptype:
-            continue
-        bw = systems_bitwidth(ptype) if is_systems_type(ptype) else default_w
-        lines.append(f"(declare-const {pname} (_ BitVec {bw}))")
-    for ins in node.body:
-        if ins.op in ("BAND", "BOR", "BXOR", "BNOT", "SHL", "SHR", "ADD", "SUB"):
-            op_map = {"BAND": "bvand", "BOR": "bvor", "BXOR": "bvxor", "BNOT": "bvnot", "SHL": "bvshl", "SHR": "bvlshr", "ADD": "bvadd", "SUB": "bvsub"}
-            lines.append(f"; {ins.reg} = ({op_map[ins.op]} {ins.args})")
+        if "@cap" in ptype or "Bytes" in ptype: continue
+        lines.append(f"(declare-const {pname} (_ BitVec {systems_bitwidth(ptype) if is_systems_type(ptype) else default_w}))")
     lines.append("(check-sat)")
     return "\n".join(lines) + "\n"

-
 def verify_systems_qfbv(node: NodeDecl, type_map: Dict[str, TypeDecl], target_kind: str = "@node") -> Tuple[str, int, Optional[str], str]:
-    """Exact Bit-Blasted QF_BV Verification for `@systems` capsules."""
-    node_hash = compute_node_merkle_hash(node)
+    t0 = time.perf_counter(); node_hash = compute_node_merkle_hash(node)
     out_w = systems_bitwidth(node.out_type) if is_systems_type(node.out_type) else 64
-    var_widths: Dict[str, int] = {}
-    for pn, pt in node.inputs:
-        if "@cap" in pt or "Bytes" in pt:
-            continue
-        var_widths[pn] = systems_bitwidth(pt) if is_systems_type(pt) else out_w
+    var_widths = {pn: (systems_bitwidth(pt) if is_systems_type(pt) else out_w) for pn, pt in node.inputs if "@cap" not in pt and "Bytes" not in pt}
     default_w = max(list(var_widths.values()) + [out_w])
-    smt2 = export_qfbv_smtlib2(node, default_w)
-
-    def build_base() -> Tuple[_BVSystem, Dict[str, Any], Dict[str, int], Optional[str]]:
-        sb = _BVSystem()
-        env: Dict[str, Any] = {}
-        rwidths: Dict[str, int] = {}
-        for pn, w in var_widths.items():
-            env[pn] = sb.new_bv(pn, w)
-            rwidths[pn] = w
-
-        for pre in node.spec.pre:
-            for atom in _split_and(pre):
-                pi = _parse_simple_ineq(atom)
-                if pi:
-                    lv = _bv_eval_expr(sb, pi[0], env, default_w)
-                    rv = _bv_eval_expr(sb, pi[2], env, len(lv))
-                    sb.assert_cmp(lv, pi[1], rv)
+    env: Dict[str, Any] = {pn: z3.BitVec(pn, w) for pn, w in var_widths.items()}
+    pre_conds: List[z3.BoolRef] = []; all_pre = list(node.spec.pre)
+    for pn, pt in node.inputs:
+        bt = pt.split("<", 1)[0].strip()
+        if bt in type_map: all_pre.extend(re.sub(r"\bself\b", pn, r) for r in type_map[bt].rules)
+    try:
+        for pre in all_pre: pre_conds.append(_z3_eval_unsigned_bv_bool(pre, env, default_w))
+    except Exception as exc:
+        return "REJECTED", 0, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_PRE_PARSE\nVIOLATED: {exc}", export_qfbv_smtlib2(node, default_w)
+
+    def _check_qfbv(hyps: List[z3.BoolRef], extra: z3.BoolRef) -> Tuple[str, Optional[Dict[str, int]], z3.Solver]:
+        elapsed = int((time.perf_counter() - t0) * 1000.0)
+        if elapsed >= Z3_CAPSULE_TIMEOUT_MS: return "UNKNOWN_TIMEOUT", None, z3.SolverFor("QF_BV")
+        s = z3.SolverFor("QF_BV"); s.set("timeout", min(Z3_OBLIGATION_TIMEOUT_MS, max(1, Z3_CAPSULE_TIMEOUT_MS - elapsed)))
+        for h in hyps: s.add(h)
+        s.add(extra); res = s.check()
+        if res == z3.unsat: return "UNSAT", None, s
+        if res == z3.sat:
+            m = s.model(); return "SAT", {pn: int(m.eval(env[pn], model_completion=True).as_long()) for pn in var_widths}, s
+        return "UNKNOWN_TIMEOUT", None, s
+
+    obligations = 1; st_pre, _, s_pre = _check_qfbv(pre_conds, z3.BoolVal(True))
+    if st_pre == "UNKNOWN_TIMEOUT": return "UNKNOWN_TIMEOUT", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT\nSTAGE:    SMT_QFBV_TIMEOUT", export_qfbv_smtlib2(node, default_w, s_pre)
+    if st_pre == "UNSAT": return "REJECTED", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED (Z3-QF_BV)\nVIOLATED: PRE: is unsatisfiable", export_qfbv_smtlib2(node, default_w, s_pre)
+    path_conds = list(pre_conds); last_solver = s_pre

+    try:
         for ins in node.body:
             op, args = ins.op, ins.args.strip()
-            if op == "GUARD":
-                cond_s = args.split("ELSE", 1)[0].strip()
-                for atom in _split_and(cond_s):
-                    pi = _parse_simple_ineq(atom)
-                    if pi:
-                        lv = _bv_eval_expr(sb, pi[0], env, default_w)
-                        rv = _bv_eval_expr(sb, pi[2], env, len(lv))
-                        sb.assert_cmp(lv, pi[1], rv)
-                env[ins.reg] = sb.const_bv(1, default_w); rwidths[ins.reg] = default_w
-            elif op in ("CONST", "VAL"):
-                v = _bv_eval_expr(sb, args, env, out_w)
-                env[ins.reg] = v; rwidths[ins.reg] = len(v)
-            elif op in ("BAND", "BOR", "BXOR", "ADD", "SUB"):
-                parts = [p.strip() for p in args.strip("[]").split(",")]
-                a_bv = _bv_eval_expr(sb, parts[0], env, out_w)
-                b_bv = _bv_eval_expr(sb, parts[1], env, len(a_bv))
-                fn = {"BAND": sb.bv_and, "BOR": sb.bv_or, "BXOR": sb.bv_xor, "ADD": sb.bv_add, "SUB": sb.bv_sub}[op]
-                res_bv = fn(a_bv, b_bv)
-                env[ins.reg] = res_bv; rwidths[ins.reg] = len(res_bv)
-            elif op == "BNOT":
-                inner = args.strip("[]").strip()
-                a_bv = _bv_eval_expr(sb, inner, env, out_w)
-                env[ins.reg] = sb.bv_not(a_bv); rwidths[ins.reg] = len(a_bv)
+            if op == "GUARD": path_conds.append(_z3_eval_unsigned_bv_bool(args.split("ELSE", 1)[0].strip(), env, default_w)); env[ins.reg] = z3.BitVecVal(1, default_w)
+            elif op in ("CONST", "VAL"): env[ins.reg] = _z3_eval_unsigned_bv_expr(args, env, out_w)
+            elif op in ("BAND", "BOR", "BXOR", "ADD", "SUB", "MUL"):
+                ps = [p.strip() for p in args.strip("[]").split(",")]
+                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); b_bv = _z3_eval_unsigned_bv_expr(ps[1], env, a_bv.size())
+                w = max(a_bv.size(), b_bv.size()); la, rb = _uext_to(a_bv, w), _uext_to(b_bv, w)
+                env[ins.reg] = (la & rb) if op == "BAND" else ((la | rb) if op == "BOR" else ((la ^ rb) if op == "BXOR" else ((la + rb) if op == "ADD" else ((la - rb) if op == "SUB" else (la * rb)))))
+            elif op == "DIV":
+                ps = [p.strip() for p in args.strip("[]").split(",")]
+                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); b_bv = _z3_eval_unsigned_bv_expr(ps[1], env, a_bv.size())
+                w = max(a_bv.size(), b_bv.size()); la, rb = _uext_to(a_bv, w), _uext_to(b_bv, w); obligations += 1
+                st_d, wit_d, last_solver = _check_qfbv(path_conds, rb == z3.BitVecVal(0, w))
+                if st_d == "UNKNOWN_TIMEOUT": return "UNKNOWN_TIMEOUT", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver)
+                if st_d == "SAT": return "REJECTED", obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_TOTAL_DIV_CHECK\nWITNESS:  {wit_d}", export_qfbv_smtlib2(node, default_w, last_solver)
+                env[ins.reg] = z3.UDiv(la, rb)
+            elif op == "BNOT": env[ins.reg] = ~_z3_eval_unsigned_bv_expr(args.strip("[]").strip(), env, out_w)
             elif op in ("SHL", "SHR"):
-                parts = [p.strip() for p in args.strip("[]").split(",")]
-                a_bv = _bv_eval_expr(sb, parts[0], env, out_w)
-                bw = len(a_bv)
-                try:
-                    k_val = int(parts[1], 0)
-                except ValueError:
-                    return sb, env, rwidths, f"Non-constant shift '{parts[1]}' rejected fail-closed in QF_BV"
-                if k_val < 0 or k_val >= bw:
-                    return sb, env, rwidths, f"Shift {k_val} out of range [0, {bw - 1}]"
-                env[ins.reg] = sb.bv_shl_const(a_bv, k_val) if op == "SHL" else sb.bv_shr_const(a_bv, k_val)
-                rwidths[ins.reg] = bw
+                ps = [p.strip() for p in args.strip("[]").split(",")]
+                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); bw = a_bv.size()
+                k_al = _uext_to(_z3_eval_unsigned_bv_expr(ps[1], env, bw), bw); obligations += 1
+                st_sh, wit_sh, last_solver = _check_qfbv(path_conds, z3.UGE(k_al, z3.BitVecVal(bw, bw)))
+                if st_sh == "UNKNOWN_TIMEOUT": return "UNKNOWN_TIMEOUT", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver)
+                if st_sh == "SAT": return "REJECTED", obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_SHIFT_CHECK\nWITNESS:  {wit_sh}", export_qfbv_smtlib2(node, default_w, last_solver)
+                env[ins.reg] = (a_bv << k_al) if op == "SHL" else z3.LShR(a_bv, k_al)
+            elif op in ("EQ", "LT", "GT"):
+                ps = [p.strip() for p in args.strip("[]").split(",")]
+                a_bv = _z3_eval_unsigned_bv_expr(ps[0], env, out_w); b_bv = _z3_eval_unsigned_bv_expr(ps[1], env, a_bv.size())
+                w = max(a_bv.size(), b_bv.size()); la, rb = _uext_to(a_bv, w), _uext_to(b_bv, w)
+                env[ins.reg] = z3.If((la == rb) if op == "EQ" else (z3.ULT(la, rb) if op == "LT" else z3.UGT(la, rb)), z3.BitVecVal(1, out_w), z3.BitVecVal(0, out_w))
             elif op == "CONSTRUCT" and args.startswith("Bytes["):
-                inner = args[args.find("[") + 1 : args.rfind("]")]
-                elems = [e.strip() for e in inner.split(",") if e.strip()]
-                env[f"__bytes_{ins.reg}"] = [_bv_eval_expr(sb, el, env, 8) for el in elems]
-                env[ins.reg] = sb.const_bv(len(elems), default_w); rwidths[ins.reg] = default_w
+                elems = [e.strip() for e in args[args.find("[") + 1 : args.rfind("]")].split(",") if e.strip()]
+                env[f"__bytes_{ins.reg}"] = [_z3_eval_unsigned_bv_expr(el, env, 8) for el in elems]; env[ins.reg] = z3.BitVecVal(len(elems), default_w)
             elif op == "PROJECT":
-                parts = [p.strip() for p in args.strip("[]").split(",")]
-                blist = env.get(f"__bytes_{parts[0]}")
-                if isinstance(blist, list) and parts[1].isdigit() and int(parts[1]) < len(blist):
-                    env[ins.reg] = blist[int(parts[1])]; rwidths[ins.reg] = 8
-                else:
-                    env[ins.reg] = sb.new_bv(f"_proj_{ins.reg.lstrip('%')}", 8); rwidths[ins.reg] = 8
-            else:
-                env[ins.reg] = sb.new_bv(f"_op_{ins.reg.lstrip('%')}", out_w); rwidths[ins.reg] = out_w
-        return sb, env, rwidths, None
-
-    ret_key = node.ret_expr.strip()
-    m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", ret_key)
-    if m_ret:
-        ret_key = m_ret.group(1).strip()
-
-    obligations = 0
-    for ic, post in enumerate(node.spec.post):
-        for atom in _split_and(post):
-            pi = _parse_simple_ineq(atom)
-            if pi is None:
-                delta = f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_QFBV_FAIL_CLOSED\nVIOLATED: Unparseable POST '{atom}'"
-                return "REJECTED", obligations, delta, smt2
-            obligations += 1
-            sb, env, _, err = build_base()
-            if err is not None:
-                delta = f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_QFBV_CHECK\nVIOLATED: {err}"
-                return "REJECTED", obligations, delta, smt2
-            ret_bv = _bv_eval_expr(sb, ret_key, env, out_w)
-            env_post = {**env, "OUT": ret_bv}
-            lv = _bv_eval_expr(sb, pi[0], env_post, out_w)
-            rv = _bv_eval_expr(sb, pi[2], env_post, len(lv))
-            sb.assert_cmp(lv, _negate_bv_op(pi[1]), rv)
-            sb.named_bvs["__OUT__"] = ret_bv
-            witness = sb.solve(list(var_widths.keys()) + ["__OUT__"])
-            if witness is not None:
-                out_actual = witness.pop("__OUT__", 0)
-                delta = (
-                    f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                    f"STAGE:    SMT_QFBV_CHECK (HiGHS-QF_BV-BitBlasted)\n"
-                    f"VIOLATED: POST[{ic}] -> ({atom})\n"
-                    f"WITNESS:  {witness}\nACTUAL:   OUT = {out_actual} (0x{out_actual:x})\n"
-                    f"REPAIR_HOLE:\n  ?hole #patch_{node.name.lstrip('#')}_{ic}\n"
-                    f"  OUT: {node.out_type}\n  MUST: {atom}"
-                )
-                return "REJECTED", obligations, delta, smt2
-
-    return "PROVED", obligations, None, smt2
-
-
-# =============================================================================
-# 3. SOUND DIRECTED-ROUNDING INTERVAL ARITHMETIC SOLVER (`@tensor`)
-# =============================================================================
+                ps = [p.strip() for p in args.strip("[]").split(",")]; blist = env.get(f"__bytes_{ps[0]}")
+                if isinstance(blist, list) and ps[1].isdigit() and int(ps[1]) < len(blist): env[ins.reg] = blist[int(ps[1])]
+                else: raise ValueError(f"Unbounded Bytes PROJECT '{args}'")
+            else: raise ValueError(f"Unsupported opcode '{op}' in @systems QF_BV")
+    except Exception as exc:
+        return "REJECTED", obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_FAIL_CLOSED\nVIOLATED: {exc}", export_qfbv_smtlib2(node, default_w, last_solver)
+
+    rk = node.ret_expr.strip(); m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk)
+    ret_bv = _uext_to(_z3_eval_unsigned_bv_expr(m_ret.group(1).strip() if m_ret else rk, env, out_w), out_w)
+    all_posts = [("POST", i, p) for i, p in enumerate(node.spec.post)] + [("INV", i, p) for i, p in enumerate(node.spec.inv)]
+    out_bt = node.out_type.split("<", 1)[0].strip()
+    if out_bt in type_map: all_posts.extend((f"TYPE_RULE({out_bt})", ri, re.sub(r"\bself\b", "OUT", r)) for ri, r in enumerate(type_map[out_bt].rules))
+    for ck, ic, post in all_posts:
+        out_v, prop_s = "OUT", post.strip()
+        if "=>" in prop_s:
+            lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([A-Za-z_][A-Za-z0-9_]*)\)", lh)
+            if mb: out_v = mb.group(1)
+            prop_s = rh.strip()
+        obligations += 1
+        st_p, wit_p, last_solver = _check_qfbv(path_conds, z3.Not(_z3_eval_unsigned_bv_bool(prop_s, {**env, "OUT": ret_bv, out_v: ret_bv}, out_w)))
+        if st_p == "UNKNOWN_TIMEOUT": return "UNKNOWN_TIMEOUT", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT", export_qfbv_smtlib2(node, default_w, last_solver)
+        if st_p == "SAT" and wit_p is not None:
+            out_actual = int(last_solver.model().eval(ret_bv, model_completion=True).as_long())
+            return "REJECTED", obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_QFBV_CHECK (Z3-QF_BV)\nVIOLATED: {ck}[{ic}] -> ({post})\nWITNESS:  {wit_p}\nACTUAL:   OUT = {out_actual}", export_qfbv_smtlib2(node, default_w, last_solver)
+    return "PROVED", obligations, None, export_qfbv_smtlib2(node, default_w, last_solver)

 @dataclass(frozen=True)
 class Interval:
-    lo: float
-    hi: float
-
-    def is_finite(self) -> bool:
-        return math.isfinite(self.lo) and math.isfinite(self.hi) and self.lo <= self.hi
-
-
-def _rd_down(x: float) -> float:
-    return math.nextafter(x, -math.inf) if math.isfinite(x) else x
-
-
-def _rd_up(x: float) -> float:
-    return math.nextafter(x, math.inf) if math.isfinite(x) else x
-
-
-def iv_add(a: Interval, b: Interval) -> Interval:
-    return Interval(_rd_down(a.lo + b.lo), _rd_up(a.hi + b.hi))
-
-
-def iv_sub(a: Interval, b: Interval) -> Interval:
-    return Interval(_rd_down(a.lo - b.hi), _rd_up(a.hi - b.lo))
-
+    lo: float; hi: float
+    def is_finite(self) -> bool: return math.isfinite(self.lo) and math.isfinite(self.hi) and self.lo <= self.hi

+def _rd_down(x: float) -> float: return math.nextafter(x, -math.inf) if math.isfinite(x) else x
+def _rd_up(x: float) -> float: return math.nextafter(x, math.inf) if math.isfinite(x) else x
+def iv_add(a: Interval, b: Interval) -> Interval: return Interval(_rd_down(a.lo + b.lo), _rd_up(a.hi + b.hi))
+def iv_sub(a: Interval, b: Interval) -> Interval: return Interval(_rd_down(a.lo - b.hi), _rd_up(a.hi - b.lo))
 def iv_mul(a: Interval, b: Interval) -> Interval:
     ps = [a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi]
-    if any(math.isnan(p) for p in ps):
-        return Interval(math.nan, math.nan)
-    return Interval(_rd_down(min(ps)), _rd_up(max(ps)))
-
-
+    return Interval(math.nan, math.nan) if any(math.isnan(p) for p in ps) else Interval(_rd_down(min(ps)), _rd_up(max(ps)))
 def iv_div(a: Interval, b: Interval) -> Optional[Interval]:
-    if not (a.is_finite() and b.is_finite()):
-        return None
-    if b.lo <= 0.0 <= b.hi:
-        return None
+    if not (a.is_finite() and b.is_finite()) or (b.lo <= 0.0 <= b.hi): return None
     qs = [a.lo / b.lo, a.lo / b.hi, a.hi / b.lo, a.hi / b.hi]
-    if any(not math.isfinite(q) for q in qs):
-        return None
-    return Interval(_rd_down(min(qs)), _rd_up(max(qs)))
-
-
-def iv_clamp(x: Interval, lo_v: float, hi_v: float) -> Interval:
-    return Interval(max(lo_v, min(hi_v, x.lo)), max(lo_v, min(hi_v, x.hi)))
-
-
-def iv_abs(x: Interval) -> Interval:
-    if x.lo <= 0.0 <= x.hi:
-        return Interval(0.0, max(abs(x.lo), abs(x.hi)))
-    return Interval(min(abs(x.lo), abs(x.hi)), max(abs(x.lo), abs(x.hi)))
-
+    return None if any(not math.isfinite(q) for q in qs) else Interval(_rd_down(min(qs)), _rd_up(max(qs)))
+def iv_clamp(x: Interval, lo_v: float, hi_v: float) -> Interval: return Interval(max(lo_v, min(hi_v, x.lo)), max(lo_v, min(hi_v, x.hi)))
+def iv_abs(x: Interval) -> Interval: return Interval(0.0, max(abs(x.lo), abs(x.hi))) if x.lo <= 0.0 <= x.hi else Interval(min(abs(x.lo), abs(x.hi)), max(abs(x.lo), abs(x.hi)))
+def _parse_simple_ineq(atom: str) -> Optional[Tuple[str, str, str]]:
+    a = atom.strip().strip("()")
+    for op in ("<=", ">=", "==", "!=", "<", ">"):
+        if op in a: l, r = a.split(op, 1); return l.strip(), op, r.strip()
+    return None
+def _split_and(s: str) -> List[str]: return [p.strip().strip("()") for p in re.split(r"\bAND\b", s.strip().strip("()")) if p.strip()]

 def _eval_iv_expr(expr: str, env: Dict[str, Interval]) -> Interval:
-    s = expr.strip()
-    py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", s)
+    tree = parse_safe_python_ast(expr.strip(), allow_qconst=False, context="interval expression")
     emap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
-    tree = ast.parse(py_s, mode="eval").body
-
     def ev(nd: ast.AST) -> Interval:
-        if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, float)):
-            v = float(nd.value)
-            return Interval(v, v)
-        if isinstance(nd, ast.Name):
-            if nd.id not in emap:
-                raise ValueError(f"Unknown float symbol '{nd.id}' in '{expr}'")
-            return emap[nd.id]
-        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub):
-            iv = ev(nd.operand)
-            return Interval(-iv.hi, -iv.lo)
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, (int, float)) and not isinstance(nd.value, bool): v = float(nd.value); return Interval(v, v)
+        if isinstance(nd, ast.Name): return emap[nd.id]
+        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub): iv = ev(nd.operand); return Interval(-iv.hi, -iv.lo)
         if isinstance(nd, ast.BinOp):
             l, r = ev(nd.left), ev(nd.right)
             if isinstance(nd.op, ast.Add): return iv_add(l, r)
             if isinstance(nd.op, ast.Sub): return iv_sub(l, r)
             if isinstance(nd.op, ast.Mult): return iv_mul(l, r)
         raise ValueError(f"Unsupported interval expression '{expr}'")
-
     return ev(tree)

-
 def _eval_concrete_float(node: NodeDecl, vals: Dict[str, float]) -> Tuple[str, float]:
     env: Dict[str, float] = dict(vals)
     for ins in node.body:
         op, args = ins.op, ins.args.strip()
-
         def ev_f(es: str) -> float:
-            py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", es.strip())
+            t = parse_safe_python_ast(es.strip(), allow_qconst=False, context="concrete float")
             cm = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
-            t = ast.parse(py_s, mode="eval").body
-
             def _e(nd):
                 if isinstance(nd, ast.Constant): return float(nd.value)
                 if isinstance(nd, ast.Name): return float(cm[nd.id])
                 if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.USub): return -_e(nd.operand)
                 if isinstance(nd, ast.BinOp):
                     l, r = _e(nd.left), _e(nd.right)
-                    if isinstance(nd.op, ast.Add): return l + r
-                    if isinstance(nd.op, ast.Sub): return l - r
-                    if isinstance(nd.op, ast.Mult): return l * r
+                    return (l + r) if isinstance(nd.op, ast.Add) else ((l - r) if isinstance(nd.op, ast.Sub) else (l * r))
                 raise ValueError(es)
-
             return _e(t)
-
         if op == "GUARD":
-            cond_s = args.split("ELSE", 1)[0].strip()
-            for atom in _split_and(cond_s):
+            for atom in _split_and(args.split("ELSE", 1)[0].strip()):
                 pi = _parse_simple_ineq(atom)
                 if pi:
                     lv, rv = ev_f(pi[0]), ev_f(pi[2])
-                    ok = (lv <= rv) if pi[1] == "<=" else (lv >= rv) if pi[1] == ">=" else (lv < rv) if pi[1] == "<" else (lv > rv) if pi[1] == ">" else (lv == rv) if pi[1] == "==" else (lv != rv)
-                    if not ok:
-                        return ("REJECTED", 0.0)
+                    if not ((lv <= rv) if pi[1] == "<=" else (lv >= rv) if pi[1] == ">=" else (lv < rv) if pi[1] == "<" else (lv > rv) if pi[1] == ">" else (lv == rv) if pi[1] == "==" else (lv != rv)): return ("REJECTED", 0.0)
             env[ins.reg] = 1.0
-        elif op in ("CONST", "VAL"):
-            env[ins.reg] = ev_f(args)
+        elif op in ("CONST", "VAL"): env[ins.reg] = ev_f(args)
         elif op in ("FADD", "FSUB", "FMUL", "FDIV"):
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            a, b = ev_f(ps[0]), ev_f(ps[1])
+            ps = [p.strip() for p in args.strip("[]").split(",")]; a, b = ev_f(ps[0]), ev_f(ps[1])
             if op == "FDIV":
-                if b == 0.0:
-                    return ("ERR_DIV_ZERO", math.nan)
+                if b == 0.0: return ("ERR_DIV_ZERO", math.nan)
                 r = a / b
-            elif op == "FADD": r = a + b
-            elif op == "FSUB": r = a - b
-            else: r = a * b
-            if not math.isfinite(r):
-                return ("ERR_NONFINITE", r)
+            else: r = (a + b) if op == "FADD" else ((a - b) if op == "FSUB" else (a * b))
+            if not math.isfinite(r): return ("ERR_NONFINITE", r)
             env[ins.reg] = r
-        elif op == "FCLAMP":
-            ps = [p.strip() for p in args.strip("[]").split(",")]
-            x, lo_v, hi_v = ev_f(ps[0]), ev_f(ps[1]), ev_f(ps[2])
-            env[ins.reg] = max(lo_v, min(hi_v, x))
-        elif op == "FABS":
-            env[ins.reg] = abs(ev_f(args.strip("[]")))
+        elif op == "FCLAMP": ps = [p.strip() for p in args.strip("[]").split(",")]; env[ins.reg] = max(ev_f(ps[1]), min(ev_f(ps[2]), ev_f(ps[0])))
+        elif op == "FABS": env[ins.reg] = abs(ev_f(args.strip("[]")))
         elif op == "LOOP":
-            lp = parse_loop_args(args)
-            fuel = parse_steps_budget(node.budget) or 0
-            st = {k: ev_f(v) for k, v in lp.inits}
+            lp = parse_loop_args(args); fuel = parse_steps_budget(node.budget) or 0; st = {k: ev_f(v) for k, v in lp.inits}
             while fuel > 0:
-                pi = _parse_simple_ineq(lp.cond)
-                le = {**env, **st}
+                pi = _parse_simple_ineq(lp.cond); le = {**env, **st}
                 if pi:
-                    lv = float(le[pi[0]]) if pi[0] in le else float(pi[0])
-                    rv = float(le[pi[2]]) if pi[2] in le else float(pi[2])
-                    cond_ok = (lv < rv) if pi[1] == "<" else (lv <= rv) if pi[1] == "<=" else (lv > rv) if pi[1] == ">" else (lv >= rv)
-                    if not cond_ok:
-                        break
-                nxt = {}
-                old_env = dict(env); env.update(st)
-                for sk, se in lp.steps:
-                    nxt[sk] = ev_f(se)
-                env = old_env
-                st = nxt; fuel -= 1
-            old_env = dict(env); env.update(st)
-            yv = ev_f(lp.yield_expr)
-            env = old_env; env[ins.reg] = yv
-    rk = node.ret_expr.strip()
-    m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk)
-    rk = m_ret.group(1).strip() if m_ret else rk
+                    lv = float(le[pi[0]]) if pi[0] in le else float(pi[0]); rv = float(le[pi[2]]) if pi[2] in le else float(pi[2])
+                    if not ((lv < rv) if pi[1] == "<" else (lv <= rv) if pi[1] == "<=" else (lv > rv) if pi[1] == ">" else (lv >= rv)): break
+                old_env = dict(env); env.update(st); st = {sk: ev_f(se) for sk, se in lp.steps}; env = old_env; fuel -= 1
+            old_env = dict(env); env.update(st); yv = ev_f(lp.yield_expr); env = old_env; env[ins.reg] = yv
+    rk = node.ret_expr.strip(); m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk); rk = m_ret.group(1).strip() if m_ret else rk
     return ("OK", float(env[rk]) if rk in env else float(rk))

-
 def export_tensor_smtlib2(node: NodeDecl, box: Dict[str, Interval]) -> str:
-    lines = [
-        f"; AXIOM-0 Executable QF_NRA / Interval Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})",
-        "(set-logic QF_NRA)",
-    ]
+    lines = [f"; AXIOM-0 Executable QF_NRA / Interval Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})", "(set-logic QF_NRA)"]
     for pn, iv in box.items():
         lines.append(f"(declare-const {pn} Real)")
-        if math.isfinite(iv.lo):
-            lines.append(f"(assert (>= {pn} {iv.lo}))")
-        if math.isfinite(iv.hi):
-            lines.append(f"(assert (<= {pn} {iv.hi}))")
+        if math.isfinite(iv.lo): lines.append(f"(assert (>= {pn} {iv.lo}))")
+        if math.isfinite(iv.hi): lines.append(f"(assert (<= {pn} {iv.hi}))")
     lines.append("(check-sat)")
     return "\n".join(lines) + "\n"

-
 def verify_tensor_intervals(node: NodeDecl, type_map: Dict[str, TypeDecl], target_kind: str = "@node") -> Tuple[str, int, Optional[str], str]:
-    """Sound Directed-Rounding Interval Arithmetic + Branch-and-Bound Verification for `@tensor`."""
-    node_hash = compute_node_merkle_hash(node)
     float_vars = [pn for pn, pt in node.inputs if is_tensor_type(pt)]
-    box: Dict[str, Interval] = {v: Interval(-math.inf, math.inf) for v in float_vars}
-
-    def tighten_box_from_clauses(b_in: Dict[str, Interval], clauses: List[str]) -> Dict[str, Interval]:
+    box: Dict[str, Interval] = {v: Interval(-math.inf, math.inf) for v in float_vars}; strict_viol = [False]
+    def tighten(b_in, clauses, chk_v=False):
         b = dict(b_in)
         for cl in clauses:
+            if "OR" in cl or "NOT" in cl: return None
             for atom in _split_and(cl):
                 pi = _parse_simple_ineq(atom)
-                if not pi:
-                    continue
+                if not pi: return None
                 lhs, op, rhs = pi
                 if lhs in b:
                     try: val = float(rhs)
-                    except ValueError: continue
+                    except ValueError: return None
                     lo, hi = b[lhs].lo, b[lhs].hi
-                    if op in (">=", ">"): lo = max(lo, val)
-                    elif op in ("<=", "<"): hi = min(hi, val)
+                    if op == ">=": lo = max(lo, val)
+                    elif op == ">": lo = max(lo, _rd_up(val)); strict_viol[0] |= (chk_v and val >= hi)
+                    elif op == "<=": hi = min(hi, val)
+                    elif op == "<": hi = min(hi, _rd_down(val)); strict_viol[0] |= (chk_v and val <= lo)
                     elif op == "==": lo, hi = max(lo, val), min(hi, val)
+                    else: return None
                     b[lhs] = Interval(lo, hi)
                 elif rhs in b:
                     try: val = float(lhs)
-                    except ValueError: continue
+                    except ValueError: return None
                     lo, hi = b[rhs].lo, b[rhs].hi
-                    if op in ("<=", "<"): lo = max(lo, val)
-                    elif op in (">=", ">"): hi = min(hi, val)
+                    if op == "<=": lo = max(lo, val)
+                    elif op == "<": lo = max(lo, _rd_up(val))
+                    elif op == ">=": hi = min(hi, val)
+                    elif op == ">": hi = min(hi, _rd_down(val))
                     elif op == "==": lo, hi = max(lo, val), min(hi, val)
+                    else: return None
                     b[rhs] = Interval(lo, hi)
+                else: return None
         return b
-
-    box = tighten_box_from_clauses(box, node.spec.pre)
+    t_pre = tighten(box, node.spec.pre, chk_v=True)
+    if t_pre is None: return "REJECTED", 1, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    UNKNOWN_TENSOR_INTERVAL", export_tensor_smtlib2(node, box)
+    box = t_pre
+    if any(iv.lo > iv.hi for iv in box.values()) or strict_viol[0]: return "REJECTED", 1, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", export_tensor_smtlib2(node, box)
     for ins in node.body:
         if ins.op == "GUARD":
-            box = tighten_box_from_clauses(box, [ins.args.split("ELSE", 1)[0].strip()])
-
+            tb = tighten(box, [ins.args.split("ELSE", 1)[0].strip()])
+            if tb is not None: box = tb
     smt2 = export_tensor_smtlib2(node, box)
-
     for vn, iv in box.items():
-        if not iv.is_finite():
-            delta = (
-                f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                f"STAGE:    SMT_INTERVAL_FINITENESS_CHECK (Interval-IEEE754)\n"
-                f"VIOLATED: Unbounded float parameter '{vn}' in [{iv.lo}, {iv.hi}] risks Inf/NaN overflow\n"
-                f"FIX_HINT: Bound '{vn}' in PRE: or GUARD (e.g., {vn} >= -1000.0 AND {vn} <= 1000.0)"
-            )
-            return "REJECTED", 1, delta, smt2
-
-    def eval_box(sub_box: Dict[str, Interval]) -> Tuple[Optional[Interval], Optional[str]]:
-        env: Dict[str, Interval] = dict(sub_box)
+        if not iv.is_finite(): return "REJECTED", 1, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_FINITENESS_CHECK\nVIOLATED: Unbounded float '{vn}'", smt2
+    def eval_box(sub_box):
+        env = dict(sub_box)
         for ins in node.body:
             op, args = ins.op, ins.args.strip()
-            if op == "GUARD":
-                env[ins.reg] = Interval(1.0, 1.0)
+            if op == "GUARD": env[ins.reg] = Interval(1.0, 1.0)
             elif op in ("CONST", "VAL"):
                 iv = _eval_iv_expr(args, env)
-                if not iv.is_finite():
-                    return None, f"Non-finite interval {iv} at {ins.reg} = {op} {args}"
+                if not iv.is_finite(): return None, f"Non-finite {iv}"
                 env[ins.reg] = iv
             elif op in ("FADD", "FSUB", "FMUL"):
                 ps = [p.strip() for p in args.strip("[]").split(",")]
                 a_iv, b_iv = _eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env)
                 iv = iv_add(a_iv, b_iv) if op == "FADD" else (iv_sub(a_iv, b_iv) if op == "FSUB" else iv_mul(a_iv, b_iv))
-                if not iv.is_finite():
-                    return None, f"Non-finite float overflow {iv} at {ins.reg} = {op} {args}"
+                if not iv.is_finite(): return None, f"Non-finite {iv}"
                 env[ins.reg] = iv
             elif op == "FDIV":
                 ps = [p.strip() for p in args.strip("[]").split(",")]
-                a_iv, b_iv = _eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env)
-                iv = iv_div(a_iv, b_iv)
-                if iv is None:
-                    return None, f"TotalFlow FDIV safety violated: denominator '{ps[1]}' interval [{b_iv.lo}, {b_iv.hi}] contains 0.0 (NaN/Inf hazard)"
+                iv = iv_div(_eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env))
+                if iv is None: return None, f"TotalFlow FDIV safety violated on '{ps[1]}'"
                 env[ins.reg] = iv
-            elif op == "FCLAMP":
-                ps = [p.strip() for p in args.strip("[]").split(",")]
-                x_iv = _eval_iv_expr(ps[0], env)
-                lo_v, hi_v = _eval_iv_expr(ps[1], env).lo, _eval_iv_expr(ps[2], env).hi
-                env[ins.reg] = iv_clamp(x_iv, lo_v, hi_v)
-            elif op == "FABS":
-                x_iv = _eval_iv_expr(args.strip("[]"), env)
-                env[ins.reg] = iv_abs(x_iv)
-            else:
-                return None, f"Unsupported opcode '{op}' in Interval verifier"
-        rk = node.ret_expr.strip()
-        m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk)
-        rk = m_ret.group(1).strip() if m_ret else rk
-        out_iv = _eval_iv_expr(rk, env)
-        if not out_iv.is_finite():
-            return None, f"Output interval {out_iv} is non-finite"
-        return out_iv, None
-
+            elif op == "FCLAMP": ps = [p.strip() for p in args.strip("[]").split(",")]; env[ins.reg] = iv_clamp(_eval_iv_expr(ps[0], env), _eval_iv_expr(ps[1], env).lo, _eval_iv_expr(ps[2], env).hi)
+            elif op == "FABS": env[ins.reg] = iv_abs(_eval_iv_expr(args.strip("[]"), env))
+            else: return None, f"Unsupported '{op}'"
+        rk = node.ret_expr.strip(); m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk)
+        out_iv = _eval_iv_expr(m_ret.group(1).strip() if m_ret else rk, env)
+        return (out_iv, None) if out_iv.is_finite() else (None, "Non-finite output")
     boxes = [box]
     for _ in range(5):
-        nxt_boxes = []
+        nxt = []
         for bx in boxes:
-            if not bx:
-                nxt_boxes.append(bx); continue
-            widest = max(bx.keys(), key=lambda k: bx[k].hi - bx[k].lo)
-            iv = bx[widest]
+            if not bx: nxt.append(bx); continue
+            w = max(bx.keys(), key=lambda k: bx[k].hi - bx[k].lo); iv = bx[w]
             if iv.hi - iv.lo > 1e-9:
-                mid = 0.5 * (iv.lo + iv.hi)
-                b1, b2 = dict(bx), dict(bx)
-                b1[widest] = Interval(iv.lo, mid)
-                b2[widest] = Interval(mid, iv.hi)
-                nxt_boxes.extend([b1, b2])
-            else:
-                nxt_boxes.append(bx)
-        boxes = nxt_boxes
-
+                mid = 0.5 * (iv.lo + iv.hi); b1, b2 = dict(bx), dict(bx); b1[w], b2[w] = Interval(iv.lo, mid), Interval(mid, iv.hi); nxt.extend([b1, b2])
+            else: nxt.append(bx)
+        boxes = nxt
     out_lo, out_hi = math.inf, -math.inf
     for bx in boxes:
         o_iv, err = eval_box(bx)
         if err is not None:
-            wit = {k: round(0.5 * (v.lo + v.hi), 6) for k, v in bx.items()}
-            for k, v in bx.items():
-                if v.lo <= 0.0 <= v.hi:
-                    wit[k] = 0.0
-            delta = (
-                f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                f"STAGE:    SMT_INTERVAL_SAFETY_CHECK (Interval-IEEE754)\n"
-                f"VIOLATED: {err}\nWITNESS:  {wit}\n"
-                f"FIX_HINT: Guard denominator away from 0.0 (e.g. GUARD (denom >= 0.001) ELSE RET 0.0)"
-            )
-            return "REJECTED", 1, delta, smt2
-        out_lo = min(out_lo, o_iv.lo)
-        out_hi = max(out_hi, o_iv.hi)
-
+            wit = {k: (0.0 if v.lo <= 0.0 <= v.hi else round(0.5 * (v.lo + v.hi), 6)) for k, v in bx.items()}
+            return "REJECTED", 1, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_SAFETY_CHECK\nVIOLATED: {err}\nWITNESS:  {wit}", smt2
+        out_lo, out_hi = min(out_lo, o_iv.lo), max(out_hi, o_iv.hi)
     obligations = 1
     for ic, post in enumerate(node.spec.post):
+        if "OR" in post or "NOT" in post: return "REJECTED", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    UNKNOWN_TENSOR_INTERVAL", smt2
         for atom in _split_and(post):
             pi = _parse_simple_ineq(atom)
-            if pi is None:
-                return "REJECTED", obligations, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_FAIL_CLOSED\nVIOLATED: Unparseable POST '{atom}'", smt2
-            obligations += 1
-            lhs, op, rhs = pi
-            if lhs != "OUT":
-                return "REJECTED", obligations, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_FAIL_CLOSED\nVIOLATED: Interval POST expects 'OUT <op> const', got '{atom}'", smt2
-            bound = float(rhs)
-            holds = (
-                (out_lo >= bound) if op == ">=" else
-                (out_lo > bound) if op == ">" else
-                (out_hi <= bound) if op == "<=" else
-                (out_hi < bound) if op == "<" else
-                (out_lo == bound and out_hi == bound) if op == "==" else
-                (out_hi < bound or out_lo > bound)
-            )
-            if not holds:
-                best_wit, best_val = {k: v.lo for k, v in box.items()}, out_lo
-                for bx in boxes:
-                    for sample in ({k: v.lo for k, v in bx.items()}, {k: v.hi for k, v in bx.items()}, {k: 0.5*(v.lo+v.hi) for k, v in bx.items()}):
-                        st, cv = _eval_concrete_float(node, sample)
-                        if st == "OK":
-                            viol = (cv < bound) if op == ">=" else (cv <= bound) if op == ">" else (cv > bound) if op == "<=" else (cv >= bound)
-                            if viol:
-                                best_wit, best_val = sample, cv; break
-                delta = (
-                    f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                    f"STAGE:    SMT_INTERVAL_SPEC_CHECK (Interval-IEEE754)\n"
-                    f"VIOLATED: POST[{ic}] -> ({atom})\n"
-                    f"INTERVAL: OUT in [{out_lo:.6g}, {out_hi:.6g}]\n"
-                    f"WITNESS:  {best_wit}\nACTUAL:   OUT = {best_val:.6g}\n"
-                    f"REPAIR_HOLE:\n  ?hole #patch_{node.name.lstrip('#')}_{ic}\n"
-                    f"  OUT: {node.out_type}\n  MUST: {atom}"
-                )
-                return "REJECTED", obligations, delta, smt2
-
+            if pi is None or pi[0] != "OUT": return "REJECTED", obligations, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    UNKNOWN_TENSOR_INTERVAL", smt2
+            obligations += 1; _, op, rhs = pi; bound = float(rhs)
+            holds = (out_lo >= bound) if op == ">=" else (out_lo > bound) if op == ">" else (out_hi <= bound) if op == "<=" else (out_hi < bound) if op == "<" else (out_lo == bound and out_hi == bound) if op == "==" else (out_hi < bound or out_lo > bound)
+            if not holds: return "REJECTED", obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_INTERVAL_SPEC_CHECK\nVIOLATED: POST[{ic}] -> ({atom})\nWITNESS:  { {k: v.lo for k, v in box.items()} }", smt2
     return "PROVED", obligations, None, smt2
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/net_swarm.py b/axiomc/net_swarm.py
--- a/axiomc/net_swarm.py   2026-12-13 12:14:38.975088210 +0000
+++ b/axiomc/net_swarm.py   2026-12-13 12:17:41.117971941 +0000
@@ -27,7 +27,7 @@
 from .lexer_parser import parse_l1
 from .merkle_cache import AxiomMerkleCache, BuildArtifact
 from .registry import AxiomMerkleRegistry, RegistryError
-from .smt_verifier import verify_node_smt
+from .smt_verifier import is_accepted_verdict, verify_node_smt
 from .static_analyzer import analyze_node_static, analyze_program_static, synthesize_filled_hole_node
 from .swarm import (
     HoleAttemptRecord, HoleResolutionResult, SwarmExecutionReport, SwarmWorker,
@@ -285,7 +285,7 @@
                 n, holes_by_name=hole_map, types_by_name=type_map,
                 nodes_by_name=node_map, target_kind="@node", profile=base_prog.profile,
             )
-            if res.status != "PROVED":
+            if not is_accepted_verdict(res.status):
                 raise ValueError(f"Architect Blueprint SMT Failure:\n{res.delta_report}")

         open_holes = [h for h in base_prog.holes if h.name not in already_filled]
@@ -402,7 +402,7 @@
                         target_kind=f"@fill({cand_fill.agent_meta})", profile=base_prog.profile,
                     )
                     dt = (time.perf_counter() - t_att) * 1000.0
-                    if smt_fill.status != "PROVED":
+                    if not is_accepted_verdict(smt_fill.status):
                         delta_fb = smt_fill.delta_report or "SMT Proof Failed"
                         res_rec.attempts.append(HoleAttemptRecord(attempt, cand_fill.agent_meta, "REJECTED", "SMT_SPEC_CHECK", dt, delta_fb))
                         sock.sendall(encode_axiom_msg(MSG_DELTA_REJECT, {"hole_name": h.name, "delta": delta_fb}, stream_id=attempt))
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/registry.py b/axiomc/registry.py
--- a/axiomc/registry.py    2026-12-13 12:14:38.975518974 +0000
+++ b/axiomc/registry.py    2026-12-13 12:17:41.118331171 +0000
@@ -26,7 +26,7 @@
 from .ast_nodes import CapDecl, NodeDecl, ProgramAST, TypeDecl
 from .ir import compute_node_merkle_hash, decode_l0_binary, encode_l0_binary
 from .lexer_parser import parse_l1
-from .smt_verifier import verify_program_smt
+from .smt_verifier import is_accepted_verdict, verify_program_smt
 from .static_analyzer import analyze_program_static


@@ -109,7 +109,7 @@
         smt_res = verify_program_smt(prog)
         engines_by_node: Dict[str, str] = {}
         for sr in smt_res:
-            if sr.status != "PROVED":
+            if not is_accepted_verdict(sr.status):
                 raise RegistryVerificationError(sr.delta_report or f"SMT proof failed for {sr.node_name}")
             engines_by_node[sr.node_name] = sr.engine

diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/safe_expr.py b/axiomc/safe_expr.py
--- a/axiomc/safe_expr.py   2026-12-13 12:14:38.976155300 +0000
+++ b/axiomc/safe_expr.py   2026-12-13 12:14:39.065257708 +0000
@@ -103,7 +103,7 @@
     s = re.sub(r"\bAND\b", " and ", s)
     s = re.sub(r"\bOR\b", " or ", s)
     s = re.sub(r"\bNOT\b", " not ", s)
-    return s
+    return s.strip()


 def parse_safe_python_ast(
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/smt_verifier.py b/axiomc/smt_verifier.py
--- a/axiomc/smt_verifier.py    2026-12-13 12:14:38.976694307 +0000
+++ b/axiomc/smt_verifier.py    2026-12-13 12:21:02.528652223 +0000
@@ -1,11 +1,13 @@
-"""Formal Multi-Theory SMT Verifier (QF_LIA, QF_BV, Interval-IEEE754, Decimal, Fuel-Loops), Concrete TEST:, ProofTier & @equiv (v0.9.0)."""
+"""
+Bit-Precise Z3 QF_BV Formal Verifier (`axiomc/smt_verifier.py` — Phase 19 `AX-SOUND-SMT`).
+"""
 import ast
 from dataclasses import dataclass
-import math, random, re
-from typing import Any, Dict, List, Optional, Tuple
-import numpy as np
-from scipy.optimize import LinearConstraint, Bounds, milp
+import math, random, re, time
+from typing import Any, Dict, List, Optional, Set, Tuple
+
 import sympy as sp
+import z3

 from .ast_nodes import (
     EquivDecl, FillDecl, HoleDecl, NodeDecl, ProgramAST, TypeDecl,
@@ -14,22 +16,29 @@
 )
 from .ir import compute_node_merkle_hash
 from .lexer_parser import FINANCE_OPCODES, SYSTEMS_OPCODES, TENSOR_OPCODES
-from .safe_expr import MAX_CONJUNCTS, SafeExprError, check_ast_complexity, safe_sym_parse
 from .multi_theory import (
-    decimal_literal_to_scaled_int, get_node_decimal_scale,
-    rewrite_decimal_literals_to_scaled_ints,
-    verify_systems_qfbv, verify_tensor_intervals, _eval_concrete_float,
+    Z3_CAPSULE_TIMEOUT_MS, Z3_OBLIGATION_TIMEOUT_MS,
+    _eval_concrete_float, decimal_literal_to_scaled_int, get_node_decimal_scale,
+    rewrite_decimal_literals_to_scaled_ints, verify_systems_qfbv, verify_tensor_intervals,
+)
+from .safe_expr import (
+    INT64_MAX, INT64_MIN, MAX_CONJUNCTS, SafeExprError,
+    check_ast_complexity, parse_safe_python_ast, safe_sym_parse,
 )
 from .static_analyzer import parse_match_arms, synthesize_filled_hole_node
 from .synth import auto_pin_witness_test, compute_fault_slice

-try:
-    import z3  # type: ignore
-    HAS_Z3 = True
-except ImportError:
-    HAS_Z3 = False
+ACCEPTED_VERDICTS: Set[str] = {"PROVED", "FUZZ_BOUNDED_5K_OK", "RUNTIME_CHECKED_ONLY"}
+MIN_FUZZ_VALID_SAMPLES = 1000
+
+
+def is_accepted_verdict(status: str) -> bool:
+    return status in ACCEPTED_VERDICTS
+

 class SMTUnknownError(Exception): pass
+class SMTTimeoutError(Exception): pass
+

 @dataclass
 class SMTProofResult:
@@ -37,11 +46,13 @@
     delta_report: Optional[str] = None; smtlib2_script: str = ""
     proof_tier: str = "SMT_PROVED"; tests_passed: int = 0

+
 @dataclass
 class EquivProofResult:
     node_a: str; node_b: str; status: str; engine: str
     witness: Optional[Dict[str, Any]] = None; delta_report: Optional[str] = None

+
 def _strip_outer_parens(expr: str) -> str:
     cleaned = expr.strip()
     while cleaned.startswith("(") and cleaned.endswith(")"):
@@ -54,6 +65,7 @@
         else: break
     return cleaned

+
 def _split_top_level(expr: str, kw: str) -> List[str]:
     s = _strip_outer_parens(expr)
     parts, buf, depth, i, n, klen = [], [], 0, 0, len(s), len(kw)
@@ -71,164 +83,52 @@
     if buf: parts.append(_strip_outer_parens("".join(buf)))
     out_parts = [p for p in parts if p]
     if len(out_parts) > MAX_CONJUNCTS:
-        raise SMTUnknownError(f'Boolean clause count ({len(out_parts)}) exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS})')
+        raise SMTUnknownError(f"Boolean clause count ({len(out_parts)}) exceeds MAX_CONJUNCTS ({MAX_CONJUNCTS})")
     return out_parts

+
 def _parse_ineq(atom: str) -> Optional[Tuple[str, str, str]]:
     a = _strip_outer_parens(atom)
-    if re.search(r"\b(AND|OR)\b", a): return None
+    if re.search(r"\b(AND|OR|NOT)\b", a): return None
     for op in ("<=", ">=", "==", "!=", "<", ">"):
         if op in a: lhs, rhs = a.split(op, 1); return lhs.strip(), op, rhs.strip()
     return None

+
 def _sym_parse(expr_str: str, env: Dict[str, Any]) -> sp.Expr:
-    try:
-        return safe_sym_parse(expr_str, env, allow_uint64=False, allow_qconst=False)
-    except SafeExprError as exc:
-        raise SMTUnknownError(f"Rejected symbolic expression '{expr_str}': {exc}")
-
-def _negate_ineq(lhs: sp.Expr, op: str, rhs: sp.Expr) -> List[Tuple[sp.Expr, str, sp.Expr]]:
-    if op == ">=": return [(lhs, "<=", rhs - 1)]
-    if op == ">":  return [(lhs, "<=", rhs)]
-    if op == "<=": return [(lhs, ">=", rhs + 1)]
-    if op == "<":  return [(lhs, ">=", rhs)]
-    if op == "==": return [(lhs, "<=", rhs - 1), (lhs, ">=", rhs + 1)]
-    if op == "!=": return [(lhs, "==", rhs)]
-    raise SMTUnknownError(f"Unsupported operator '{op}'")
+    try: return safe_sym_parse(expr_str, env, allow_uint64=False, allow_qconst=False)
+    except SafeExprError as exc: raise SMTUnknownError(f"Rejected symbolic expression '{expr_str}': {exc}")
+

 def _is_int_like_type(ptype: str, type_map: Dict[str, TypeDecl]) -> bool:
     bt = ptype.split("<Origin:", 1)[0].strip()
-    if is_decimal_type(bt) or is_systems_type(bt):
-        return bt != "Bytes"
+    if is_decimal_type(bt) or is_systems_type(bt): return bt != "Bytes"
     bt0 = bt.split("<", 1)[0].strip()
     return ("Int" in bt0) or (bt0 in type_map and type_map[bt0].kind == "ALIAS" and "Int" in type_map[bt0].base)

+
 def _node_theory_kind(node: NodeDecl, profile: str = "@core") -> str:
-    profile = effective_domain(node, profile)
-    if profile == "@systems" or any(ins.op in SYSTEMS_OPCODES for ins in node.body) or any(is_systems_type(t) for _, t in node.inputs) or is_systems_type(node.out_type):
-        return "QF_BV"
-    if profile == "@tensor" or any(ins.op in TENSOR_OPCODES for ins in node.body) or any(is_tensor_type(t) for _, t in node.inputs) or is_tensor_type(node.out_type):
-        return "INTERVAL_FP"
-    if profile == "@finance" or any(ins.op in FINANCE_OPCODES for ins in node.body) or any(is_decimal_type(t) for _, t in node.inputs) or is_decimal_type(node.out_type):
-        return "QF_LIA_DECIMAL"
-    return "QF_LIA"
-
-def _sympy_to_z3(expr: sp.Expr, z3_vars: Dict[str, Any]):
-    if expr.is_Integer: return z3.IntVal(int(expr))
-    if expr.is_Symbol:
-        if expr.name not in z3_vars: z3_vars[expr.name] = z3.Int(expr.name)
-        return z3_vars[expr.name]
-    if expr.is_Add:
-        res = _sympy_to_z3(expr.args[0], z3_vars)
-        for a in expr.args[1:]: res = res + _sympy_to_z3(a, z3_vars)
-        return res
-    if expr.is_Mul:
-        res = _sympy_to_z3(expr.args[0], z3_vars)
-        for a in expr.args[1:]: res = res * _sympy_to_z3(a, z3_vars)
-        return res
-    if expr.is_Pow and expr.args[1].is_Integer and int(expr.args[1]) >= 0:
-        b, res = _sympy_to_z3(expr.args[0], z3_vars), z3.IntVal(1)
-        for _ in range(int(expr.args[1])): res = res * b
-        return res
-    raise SMTUnknownError(f"Unsupported Z3 term: {expr}")
-
-def _solve_lia_z3(constraints: List[Tuple[sp.Expr, str, sp.Expr]], var_names: List[str]) -> Optional[Dict[str, int]]:
-    solver = z3.Solver(); solver.set("timeout", 2000)
-    z3_vars = {v: z3.Int(v) for v in var_names}
-    for lhs, op, rhs in constraints:
-        lz, rz = _sympy_to_z3(sp.expand(lhs), z3_vars), _sympy_to_z3(sp.expand(rhs), z3_vars)
-        if op == "<=": solver.add(lz <= rz)
-        elif op == "<": solver.add(lz < rz)
-        elif op == ">=": solver.add(lz >= rz)
-        elif op == ">": solver.add(lz > rz)
-        elif op == "==": solver.add(lz == rz)
-        elif op == "!=": solver.add(lz != rz)
-        else: raise SMTUnknownError(f"Unsupported Z3 op '{op}'")
-    st = solver.check()
-    if st == z3.unsat: return None
-    if st == z3.sat:
-        m = solver.model()
-        return {name: m.eval(zv, model_completion=True).as_long() for name, zv in z3_vars.items()}
-    raise SMTUnknownError(f"Z3 unknown: {solver.reason_unknown()}")
-
-def _solve_lia_milp(constraints: List[Tuple[sp.Expr, str, sp.Expr]], var_names: List[str]) -> Optional[Dict[str, int]]:
-    all_syms = {sp.Symbol(v, integer=True) for v in var_names}
-    for lhs, _, rhs in constraints: all_syms.update(lhs.free_symbols); all_syms.update(rhs.free_symbols)
-    sym_list = sorted(list(all_syms), key=lambda s: s.name); n = len(sym_list)
-    if n == 0:
-        for lhs, op, rhs in constraints:
-            dv = sp.simplify(lhs - rhs)
-            if not getattr(dv, "is_number", False): raise SMTUnknownError(f"Non-numeric constant: {dv}")
-            val = float(dv)
-            if (op == "<=" and not val <= 0) or (op == ">=" and not val >= 0) or (op == "<" and not val < 0) or (op == ">" and not val > 0) or (op == "==" and not val == 0): return None
-        return {}
-    A_rows, lb_list, ub_list = [], [], []
-    for lhs, op, rhs in constraints:
-        diff = sp.expand(lhs - rhs)
-        if diff.free_symbols:
-            try: poly = sp.Poly(diff, *sym_list)
-            except Exception as exc: raise SMTUnknownError(f"Non-polynomial '{diff}': {exc}")
-            if poly.total_degree() > 1: raise SMTUnknownError(f"Non-linear arithmetic (degree {poly.total_degree()}): {diff}")
-        coeffs = [float(diff.coeff(s)) for s in sym_list]
-        const = float(diff.subs({s: 0 for s in sym_list}))
-        if op == "<=": A_rows.append(coeffs); lb_list.append(-np.inf); ub_list.append(-const)
-        elif op == "<": A_rows.append(coeffs); lb_list.append(-np.inf); ub_list.append(-const - 1.0)
-        elif op == ">=": A_rows.append(coeffs); lb_list.append(-const); ub_list.append(np.inf)
-        elif op == ">": A_rows.append(coeffs); lb_list.append(-const + 1.0); ub_list.append(np.inf)
-        elif op == "==": A_rows.append(coeffs); lb_list.append(-const); ub_list.append(-const)
-    if not A_rows: return {s.name: 0 for s in sym_list}
-    res = milp(c=np.zeros(n, dtype=float), integrality=np.ones(n, dtype=int), bounds=Bounds(lb=-np.inf, ub=np.inf), constraints=LinearConstraint(np.array(A_rows, dtype=float), lb_list, ub_list))
-    if res.status == 0 and res.x is not None: return {sym_list[i].name: int(round(res.x[i])) for i in range(n)}
-    if res.status == 2: return None
-    raise SMTUnknownError(f"HiGHS non-decisive status={res.status} ({res.message})")
+    eff = effective_domain(node, profile)
+    if eff == "@systems" or any(ins.op in SYSTEMS_OPCODES for ins in node.body) or any(is_systems_type(t) for _, t in node.inputs) or is_systems_type(node.out_type): return "QF_BV_SYSTEMS"
+    if eff == "@tensor" or any(ins.op in TENSOR_OPCODES for ins in node.body) or any(is_tensor_type(t) for _, t in node.inputs) or is_tensor_type(node.out_type): return "INTERVAL_FP"
+    if eff == "@finance" or any(ins.op in FINANCE_OPCODES for ins in node.body) or any(is_decimal_type(t) for _, t in node.inputs) or is_decimal_type(node.out_type): return "QF_BV_DECIMAL"
+    return "QF_BV_INT64"

-def _check_sat_with_disjunctions(base_constraints: List[Tuple[sp.Expr, str, sp.Expr]], var_names: List[str]) -> Optional[Dict[str, int]]:
-    if HAS_Z3: return _solve_lia_z3(base_constraints, var_names)
-    neq_idx = next((i for i, (_, op, _) in enumerate(base_constraints) if op == "!="), None)
-    if neq_idx is None: return _solve_lia_milp(base_constraints, var_names)
-    lhs, _, rhs = base_constraints[neq_idx]
-    rest = base_constraints[:neq_idx] + base_constraints[neq_idx + 1 :]
-    for bop, brhs in (("<=", rhs - 1), (">=", rhs + 1)):
-        w = _check_sat_with_disjunctions(rest + [(lhs, bop, brhs)], var_names)
-        if w is not None: return w
-    return None

-def _sympy_to_smtlib2(expr: sp.Expr) -> str:
-    if expr.is_Integer: v = int(expr); return f"(- {-v})" if v < 0 else str(v)
-    if expr.is_Symbol: return expr.name
-    if expr.is_Add: return "(+ " + " ".join(_sympy_to_smtlib2(a) for a in expr.args) + ")"
-    if expr.is_Mul: return "(* " + " ".join(_sympy_to_smtlib2(a) for a in expr.args) + ")"
-    return str(expr)
-
-def _ineq_to_smtlib2(lhs: sp.Expr, op: str, rhs: sp.Expr) -> str:
-    ls, rs = _sympy_to_smtlib2(sp.expand(lhs)), _sympy_to_smtlib2(sp.expand(rhs))
-    return f"(= {ls} {rs})" if op == "==" else (f"(not (= {ls} {rs}))" if op == "!=" else f"({op} {ls} {rs})")
+def _chk_i64(v: int) -> int:
+    if v < INT64_MIN or v > INT64_MAX: raise OverflowError("Int64 overflow")
+    return v

-def export_smtlib2(node: NodeDecl, type_map: Optional[Dict[str, TypeDecl]] = None, assumptions: Optional[List[Tuple[sp.Expr, str, sp.Expr]]] = None, negated_post: Optional[Tuple[sp.Expr, str, sp.Expr]] = None) -> str:
-    type_map = type_map or {}
-    lines = [f"; AXIOM-0 Executable Formal Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})", "(set-logic QF_LIA)"]
-    declared = set()
-    for pname, ptype in node.inputs:
-        if _is_int_like_type(ptype, type_map): lines.append(f"(declare-const {pname} Int)"); declared.add(pname)
-    if assumptions:
-        for lhs, _, rhs in assumptions:
-            for s in list(lhs.free_symbols) + list(rhs.free_symbols):
-                if s.name not in declared: lines.append(f"(declare-const {s.name} Int)"); declared.add(s.name)
-        for lhs, op, rhs in assumptions: lines.append(f"(assert {_ineq_to_smtlib2(lhs, op, rhs)})")
-    if negated_post:
-        nl, nop, nr = negated_post
-        for s in list(nl.free_symbols) + list(nr.free_symbols):
-            if s.name not in declared: lines.append(f"(declare-const {s.name} Int)"); declared.add(s.name)
-        lines.append(f"(assert {_ineq_to_smtlib2(nl, nop, nr)})")
-    lines.append("(check-sat)")
-    return "\n".join(lines) + "\n"

-def _eval_concrete_expr(expr: str, env: Dict[str, Any]) -> Any:
-    s = expr.strip()
-    py_s = re.sub(r"%([A-Za-z0-9_]+)", r"__AXR_\1", re.sub(r"\bNOT\b", " not ", re.sub(r"\bOR\b", " or ", re.sub(r"\bAND\b", " and ", s))))
+def _trunc_div(a: int, b: int) -> int:
+    if b == 0: raise ZeroDivisionError("division by zero")
+    q = abs(a) // abs(b)
+    return -q if ((a < 0) ^ (b < 0)) else q
+
+
+def _eval_concrete_expr(expr: str, env: Dict[str, Any], check_i64_overflow: bool = False) -> Any:
+    tree = parse_safe_python_ast(expr.strip(), allow_qconst=False, context="concrete eval")
     cmap = {("__AXR_" + k[1:] if k.startswith("%") else k): v for k, v in env.items()}
-    tree = ast.parse(py_s, mode="eval").body
-    check_ast_complexity(tree, context="concrete eval")
     def ev(nd: ast.AST) -> Any:
         if isinstance(nd, ast.Constant): return nd.value
         if isinstance(nd, ast.Name):
@@ -236,23 +136,27 @@
             if nd.id == "False": return False
             return cmap[nd.id]
         if isinstance(nd, ast.UnaryOp):
+            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
+                v0 = -int(nd.operand.value); return _chk_i64(v0) if check_i64_overflow else v0
             v = ev(nd.operand)
-            if isinstance(nd.op, ast.USub): return -v
+            if isinstance(nd.op, ast.USub): return _chk_i64(-v) if check_i64_overflow else -v
             if isinstance(nd.op, ast.UAdd): return +v
-            if isinstance(nd.op, ast.Not): return not v
+            if isinstance(nd.op, ast.Not): return not bool(v)
             if isinstance(nd.op, ast.Invert): return ~v
         if isinstance(nd, ast.BinOp):
             l, r = ev(nd.left), ev(nd.right)
-            if isinstance(nd.op, ast.Add): return l + r
-            if isinstance(nd.op, ast.Sub): return l - r
-            if isinstance(nd.op, ast.Mult): return l * r
-            if isinstance(nd.op, ast.BitAnd): return l & r
-            if isinstance(nd.op, ast.BitOr): return l | r
-            if isinstance(nd.op, ast.BitXor): return l ^ r
-            if isinstance(nd.op, ast.LShift): return l << r
-            if isinstance(nd.op, ast.RShift): return l >> r
+            if isinstance(nd.op, ast.Add): res = l + r
+            elif isinstance(nd.op, ast.Sub): res = l - r
+            elif isinstance(nd.op, ast.Mult): res = l * r
+            elif isinstance(nd.op, ast.BitAnd): return l & r
+            elif isinstance(nd.op, ast.BitOr): return l | r
+            elif isinstance(nd.op, ast.BitXor): return l ^ r
+            elif isinstance(nd.op, ast.LShift): return l << r
+            elif isinstance(nd.op, ast.RShift): return l >> r
+            else: raise ValueError(f"Unsupported concrete binop {type(nd.op)}")
+            return _chk_i64(res) if (check_i64_overflow and isinstance(res, int)) else res
         if isinstance(nd, ast.BoolOp):
-            return all(ev(v) for v in nd.values) if isinstance(nd.op, ast.And) else any(ev(v) for v in nd.values)
+            return all(bool(ev(v)) for v in nd.values) if isinstance(nd.op, ast.And) else any(bool(ev(v)) for v in nd.values)
         if isinstance(nd, ast.Compare):
             lv = ev(nd.left)
             for op, comp in zip(nd.ops, nd.comparators):
@@ -267,643 +171,797 @@
         raise ValueError(f"Unsupported concrete eval AST: {ast.dump(nd)}")
     return ev(tree)

+
 def eval_node_concrete(
     node: NodeDecl, int_args: List[Any], node_map=None, hole_map=None, fill_map=None,
     profile: str = "@core", _fuel_rem: Optional[int] = None,
 ) -> Tuple[str, Any]:
     node_map, hole_map, fill_map = node_map or {}, hole_map or {}, fill_map or {}
     theory = _node_theory_kind(node, profile)
-
     if theory == "INTERVAL_FP":
-        fenv = {}
-        ai = 0
+        fenv = {}; ai = 0
         for pname, ptype in node.inputs:
             if "@cap" in ptype or "Str" in ptype: continue
             fenv[pname] = float(int_args[ai]) if ai < len(int_args) else 0.0; ai += 1
         return _eval_concrete_float(node, fenv)

-    dec_scale = get_node_decimal_scale(node) if theory == "QF_LIA_DECIMAL" else 0
+    is_sys = (theory == "QF_BV_SYSTEMS")
+    dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
     dec_factor = 10 ** dec_scale if dec_scale > 0 else 1
-    out_mask = ((1 << systems_bitwidth(node.out_type)) - 1) if theory == "QF_BV" else None
-
+    out_mask = ((1 << systems_bitwidth(node.out_type)) - 1) if is_sys else None
     def prep_expr(e: str) -> str:
-        return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if theory == "QF_LIA_DECIMAL" else e
+        return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if theory == "QF_BV_DECIMAL" else e

     env: Dict[str, Any] = {}; reg_bw: Dict[str, int] = {}; persist_tx: Dict[int, int] = {}; ai = 0
     for pname, ptype in node.inputs:
         if "@cap" in ptype or "Str" in ptype: env[pname] = ""
         else:
             raw_v = int_args[ai] if ai < len(int_args) else 0; ai += 1
-            if theory == "QF_LIA_DECIMAL" and isinstance(raw_v, float):
-                env[pname] = decimal_literal_to_scaled_int(str(raw_v), dec_scale)
-            elif theory == "QF_BV":
-                bw = systems_bitwidth(ptype)
-                env[pname] = int(raw_v) & ((1 << bw) - 1)
-                reg_bw[pname] = bw
-            else:
-                env[pname] = int(raw_v)
-
-    fuel_budget = parse_steps_budget(node.budget)
-    rem_fuel = _fuel_rem if _fuel_rem is not None else fuel_budget
-
-    for ins in node.body:
-        op, args = ins.op, ins.args.strip()
-        if op in ("CONST", "VAL"):
-            v = int(_eval_concrete_expr(prep_expr(args), env))
-            env[ins.reg] = (v & out_mask) if out_mask is not None else v
-        elif op in ("ADD", "SUB", "MUL"):
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            a, b = int(_eval_concrete_expr(prep_expr(p[0]), env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
-            v = a + b if op == "ADD" else (a - b if op == "SUB" else a * b)
-            env[ins.reg] = (v & out_mask) if out_mask is not None else v
-        elif op == "DIV":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            a, b = int(_eval_concrete_expr(prep_expr(p[0]), env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
-            if b == 0: return ("ERR_DIV_ZERO", 0)
-            env[ins.reg] = int(a / b)
-        elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            a, b = int(_eval_concrete_expr(p[0], env)), int(_eval_concrete_expr(p[1], env))
-            bw = reg_bw.get(p[0], systems_bitwidth(node.out_type))
-            m = (1 << bw) - 1
-            if op == "BAND": env[ins.reg] = (a & b) & m
-            elif op == "BOR": env[ins.reg] = (a | b) & m
-            elif op == "BXOR": env[ins.reg] = (a ^ b) & m
-            elif op == "SHL": env[ins.reg] = (a << b) & m
-            else: env[ins.reg] = ((a & m) >> b) & m
-            reg_bw[ins.reg] = bw
-        elif op == "BNOT":
-            a_s = args.strip("[]").strip()
-            a = int(_eval_concrete_expr(a_s, env))
-            bw = reg_bw.get(a_s, systems_bitwidth(node.out_type))
-            m = (1 << bw) - 1
-            env[ins.reg] = (~a) & m
-            reg_bw[ins.reg] = bw
-        elif op in ("DADD", "DSUB", "DMUL", "DDIV"):
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            a, b = int(_eval_concrete_expr(prep_expr(p[0]), env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
-            if op == "DADD": env[ins.reg] = a + b
-            elif op == "DSUB": env[ins.reg] = a - b
-            elif op == "DMUL":
-                prod = a * b
-                env[ins.reg] = int(prod // dec_factor) if prod >= 0 else -int((-prod) // dec_factor)
-            else:
+            if theory == "QF_BV_DECIMAL" and isinstance(raw_v, float): env[pname] = decimal_literal_to_scaled_int(str(raw_v), dec_scale)
+            elif is_sys: bw = systems_bitwidth(ptype); env[pname] = int(raw_v) & ((1 << bw) - 1); reg_bw[pname] = bw
+            else: env[pname] = int(raw_v)
+
+    fuel_budget = parse_steps_budget(node.budget); rem_fuel = _fuel_rem if _fuel_rem is not None else fuel_budget
+    try:
+        for ins in node.body:
+            op, args = ins.op, ins.args.strip()
+            if op in ("CONST", "VAL"):
+                if args.startswith('"') and args.endswith('"'): env[ins.reg] = args[1:-1]
+                else:
+                    v = int(_eval_concrete_expr(prep_expr(args), env, check_i64_overflow=(not is_sys)))
+                    env[ins.reg] = (v & out_mask) if out_mask is not None else _chk_i64(v)
+            elif op in ("ADD", "SUB", "MUL"):
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                a = int(_eval_concrete_expr(prep_expr(p[0]), env, check_i64_overflow=(not is_sys)))
+                b = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=(not is_sys)))
+                v = a + b if op == "ADD" else (a - b if op == "SUB" else a * b)
+                env[ins.reg] = (v & out_mask) if out_mask is not None else _chk_i64(v)
+            elif op == "DIV":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                a = int(_eval_concrete_expr(prep_expr(p[0]), env, check_i64_overflow=(not is_sys)))
+                b = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=(not is_sys)))
                 if b == 0: return ("ERR_DIV_ZERO", 0)
-                num = a * dec_factor
-                q = abs(num) // abs(b)
-                env[ins.reg] = -q if (num < 0) ^ (b < 0) else q
-        elif op == "LOOP":
-            lp = parse_loop_args(args)
-            if lp is None or rem_fuel is None: return ("ERR_FUEL_EXHAUSTED", 0)
-            st = {k: int(_eval_concrete_expr(prep_expr(v), env)) for k, v in lp.inits}
-            f_left = rem_fuel
-            while True:
-                le = {**env, **st}
-                if not bool(_eval_concrete_expr(prep_expr(lp.cond), le)):
-                    break
-                if f_left <= 0:
-                    return ("ERR_FUEL_EXHAUSTED", 0)
-                f_left -= 1
-                nxt = {sk: int(_eval_concrete_expr(prep_expr(se), le)) for sk, se in lp.steps}
-                st = nxt
-            env[ins.reg] = int(_eval_concrete_expr(prep_expr(lp.yield_expr), {**env, **st}))
-        elif op in ("EQ", "LT", "GT"):
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            a, b = int(_eval_concrete_expr(prep_expr(p[0]), env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
-            env[ins.reg] = 1 if ((a == b) if op == "EQ" else ((a < b) if op == "LT" else (a > b))) else 0
-        elif op == "GUARD":
-            cond_raw, els_raw = args.split("ELSE", 1)
-            if not bool(_eval_concrete_expr(prep_expr(cond_raw), env)):
-                et = els_raw.strip()
-                has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == node.name for i2 in node.body)
-                rt = et[4:].strip() if et.startswith("RET ") else et
-                is_err_kw = any(rt.startswith(kw) for kw in ("Err", "Rejected", "Escalated"))
-                try:
-                    rv = int(_eval_concrete_expr(prep_expr(rt), env))
-                    return ("OK", rv) if (has_self_rec and not is_err_kw) else ("REJECTED", rv)
-                except Exception:
-                    return ("REJECTED", 0)
-            env[ins.reg] = 1
-        elif op == "CONSTRUCT":
-            m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
-            m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args)
-            m_fill = re.match(r"Fill\s*\[\s*([^,]+)\s*,\s*([^\]]+)\s*\]", args)
-            if m_u:
-                pval = int(_eval_concrete_expr(m_u.group(3), env)) if (m_u.group(3) and m_u.group(3).strip()) else 0
-                env[ins.reg] = ("__UNION__", m_u.group(2), pval)
-            elif m_rec:
-                rd = {}
-                for kv in m_rec.group(2).split(","):
-                    if ":" in kv:
-                        fk, fv = kv.split(":", 1); fk, fv = fk.strip(), fv.strip()
-                        if fv in env and isinstance(env[fv], (tuple, list, str, dict)): rd[fk] = env[fv]
-                        elif fv.startswith('"') and fv.endswith('"'): rd[fk] = fv[1:-1]
-                        else: rd[fk] = int(_eval_concrete_expr(fv, env))
-                env[ins.reg] = ("__RECORD__", rd)
-            elif args.startswith("Map["):
-                inner = args[args.find("[") + 1 : args.rfind("]")]
-                md = {}
-                for kv in inner.split(","):
-                    if ":" in kv:
-                        mk, mv = kv.split(":", 1)
-                        md[int(_eval_concrete_expr(mk.strip(), env))] = int(_eval_concrete_expr(mv.strip(), env))
-                env[ins.reg] = ("__MAP__", md)
-            elif m_fill:
-                env[ins.reg] = [int(_eval_concrete_expr(m_fill.group(2), env))] * max(0, int(_eval_concrete_expr(m_fill.group(1), env)))
-            elif args.startswith("Bytes["):
-                inner = args[args.find("[") + 1 : args.rfind("]")]
-                env[ins.reg] = [int(_eval_concrete_expr(e.strip(), env)) & 0xFF for e in inner.split(",") if e.strip()]
-            else:
-                inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args
-                env[ins.reg] = [int(_eval_concrete_expr(e.strip(), env)) for e in inner.split(",") if e.strip()]
-        elif op == "PROJECT":
-            p = [x.strip() for x in args.strip("[]").split(",")]; src = env[p[0]]
-            if isinstance(src, tuple) and src[0] == "__RECORD__": env[ins.reg] = src[1][p[1]]
-            else: iv = int(_eval_concrete_expr(p[1], env)); env[ins.reg] = src[iv] if 0 <= iv < len(src) else 0
-        elif op == "UPDATE_LINEAR":
-            p = [x.strip() for x in args.strip("[]").split(",")]; src_u = env[p[0]]
-            iv, nv = int(_eval_concrete_expr(p[1], env)), int(_eval_concrete_expr(p[2], env))
-            if isinstance(src_u, tuple) and src_u[0] == "__MAP__":
-                md = dict(src_u[1]); md[iv] = nv; env[ins.reg] = ("__MAP__", md)
-            else:
-                sl = list(src_u)
-                if 0 <= iv < len(sl): sl[iv] = nv
-                env[ins.reg] = sl
-        elif op in ("MAP", "PAR_MAP"):
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            if len(p) >= 2 and p[1].startswith("#") and p[1] in node_map:
-                fn_nd = node_map[p[1]]; res_l = []
-                for el in env[p[0]]:
-                    st_e, rv_e = eval_node_concrete(fn_nd, [el], node_map, hole_map, fill_map, profile=profile)
-                    if st_e != "OK": return (st_e, rv_e)
-                    res_l.append(rv_e)
-                env[ins.reg] = res_l
-            else:
-                sc = int(_eval_concrete_expr(p[1], env)) if len(p) > 1 else 1
-                bi = int(_eval_concrete_expr(p[2], env)) if len(p) > 2 else 0
-                env[ins.reg] = [x * sc + bi for x in env[p[0]]]
-        elif op == "FILTER":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            if len(p) >= 2 and p[1].startswith("#") and p[1] in node_map:
-                fn_nd = node_map[p[1]]; res_l = []
-                for el in env[p[0]]:
-                    st_e, rv_e = eval_node_concrete(fn_nd, [el], node_map, hole_map, fill_map, profile=profile)
-                    if st_e != "OK": return (st_e, rv_e)
-                    if rv_e != 0: res_l.append(el)
-                env[ins.reg] = res_l
-            else:
-                env[ins.reg] = [x for x in env[p[0]] if x > int(_eval_concrete_expr(p[1], env))]
-        elif op == "FOLD":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            acc_v = int(_eval_concrete_expr(p[1], env)) if len(p) > 1 else 0
-            if len(p) >= 3 and p[2].startswith("#") and p[2] in node_map:
-                fn_nd = node_map[p[2]]
-                for el in env[p[0]]:
-                    st_e, acc_v = eval_node_concrete(fn_nd, [acc_v, el], node_map, hole_map, fill_map, profile=profile)
-                    if st_e != "OK": return (st_e, acc_v)
-                env[ins.reg] = acc_v
-            else:
-                env[ins.reg] = sum(env[p[0]], acc_v)
-        elif op == "LEN":
-            tgt_l = args.strip("[]").strip()
-            sv = tgt_l[1:-1] if (tgt_l.startswith('"') and tgt_l.endswith('"')) else env[tgt_l]
-            if isinstance(sv, tuple) and sv[0] == "__MAP__": env[ins.reg] = len(sv[1])
-            elif isinstance(sv, str): env[ins.reg] = len(sv.encode("utf-8"))
-            else: env[ins.reg] = len(sv)
-        elif op == "SLICE":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
-            s0, s1 = max(0, int(_eval_concrete_expr(p[1], env))), int(_eval_concrete_expr(p[2], env))
-            env[ins.reg] = sv[s0:s1]
-        elif op == "CONCAT":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            a_v = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
-            b_v = p[1][1:-1] if (p[1].startswith('"') and p[1].endswith('"')) else env[p[1]]
-            env[ins.reg] = a_v + b_v
-        elif op == "FIND":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
-            if isinstance(sv, tuple) and sv[0] == "__MAP__":
-                env[ins.reg] = sv[1].get(int(_eval_concrete_expr(p[1], env)), -1)
-            else:
-                nd = p[1][1:-1] if (p[1].startswith('"') and p[1].endswith('"')) else str(env[p[1]])
-                env[ins.reg] = sv.find(nd)
-        elif op == "PARSE_INT":
-            tgt_p = args.strip("[]").strip()
-            sv = tgt_p[1:-1] if (tgt_p.startswith('"') and tgt_p.endswith('"')) else str(env[tgt_p])
-            try:
-                iv = int(sv, 10)
-                if iv < -(1 << 63) or iv > (1 << 63) - 1: env[ins.reg] = ("__UNION__", "Err", 1005)
-                else: env[ins.reg] = ("__UNION__", "Ok", iv)
-            except ValueError:
-                env[ins.reg] = ("__UNION__", "Err", 1020)
-        elif op == "BYTES_VIEW":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
-            b_arr = list(sv.encode("utf-8")) if isinstance(sv, str) else list(sv)
-            if len(p) >= 3:
-                s0 = max(0, int(_eval_concrete_expr(p[1], env)))
-                ln = max(0, int(_eval_concrete_expr(p[2], env)))
-                env[ins.reg] = b_arr[s0 : s0 + ln]
-            else:
-                env[ins.reg] = b_arr
-        elif op == "BV_TO_INT":
-            env[ins.reg] = int(_eval_concrete_expr(args.strip("[]").strip(), env))
-        elif op == "INT_TO_DEC":
-            parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
-            iv_d = int(_eval_concrete_expr(parts_d[0], env))
-            sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
-            env[ins.reg] = iv_d * (10 ** sc_d)
-        elif op == "DEC_TO_FLOAT":
-            parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
-            dv_d = int(_eval_concrete_expr(parts_d[0], env))
-            sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
-            env[ins.reg] = float(dv_d) / float(10 ** sc_d)
-        elif op == "STATE_DELTA":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            env[ins.reg] = int(_eval_concrete_expr(p[0], env)) + int(_eval_concrete_expr(p[1], env))
-        elif op == "MATCH":
-            tgt_r, arms = parse_match_arms(args); val = env[tgt_r]
-            if isinstance(val, tuple) and val[0] == "__UNION__":
-                _, vtag, vpay = val; mv = 0
-                for pat, bv, aexpr in arms:
-                    if pat == vtag or pat == "_":
-                        le = dict(env)
-                        if bv: le[bv] = vpay
-                        mv = int(_eval_concrete_expr(aexpr, le)); break
-                env[ins.reg] = mv
-            else: env[ins.reg] = int(val)
-        elif op == "CALL":
-            tgt = args.split()[0]
-            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
-            cv = [int(_eval_concrete_expr(prep_expr(x.strip()), env)) for x in inner.split(",") if x.strip()]
-            if tgt.startswith("#") and tgt in node_map:
-                if tgt == node.name:
-                    if rem_fuel is None or rem_fuel <= 0:
-                        return ("ERR_FUEL_EXHAUSTED", 0)
-                    st, rv = eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile, _fuel_rem=rem_fuel - 1)
+                if not is_sys and a == INT64_MIN and b == -1: return ("ERR_ARITH_OVERFLOW", 0)
+                env[ins.reg] = (a // b) if is_sys else _chk_i64(_trunc_div(a, b))
+            elif op in ("BAND", "BOR", "BXOR", "SHL", "SHR"):
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                a, b = int(_eval_concrete_expr(p[0], env)), int(_eval_concrete_expr(p[1], env))
+                bw = reg_bw.get(p[0], systems_bitwidth(node.out_type))
+                if op in ("SHL", "SHR") and (b < 0 or b >= bw): return ("ERR_SHIFT_OOB", 0)
+                m = (1 << bw) - 1
+                env[ins.reg] = ((a & b) if op == "BAND" else ((a | b) if op == "BOR" else ((a ^ b) if op == "BXOR" else ((a << b) if op == "SHL" else ((a & m) >> b))))) & m
+                reg_bw[ins.reg] = bw
+            elif op == "BNOT":
+                a_s = args.strip("[]").strip(); a = int(_eval_concrete_expr(a_s, env))
+                bw = reg_bw.get(a_s, systems_bitwidth(node.out_type))
+                env[ins.reg] = (~a) & ((1 << bw) - 1); reg_bw[ins.reg] = bw
+            elif op in ("DADD", "DSUB", "DMUL", "DDIV"):
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                a = int(_eval_concrete_expr(prep_expr(p[0]), env, check_i64_overflow=True))
+                b = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True))
+                if op == "DADD": env[ins.reg] = _chk_i64(a + b)
+                elif op == "DSUB": env[ins.reg] = _chk_i64(a - b)
+                elif op == "DMUL": env[ins.reg] = _chk_i64(_trunc_div(a * b, dec_factor))
+                else:
+                    if b == 0: return ("ERR_DIV_ZERO", 0)
+                    env[ins.reg] = _chk_i64(_trunc_div(a * dec_factor, b))
+            elif op == "LOOP":
+                lp = parse_loop_args(args)
+                if lp is None or rem_fuel is None: return ("ERR_FUEL_EXHAUSTED", 0)
+                st = {k: _chk_i64(int(_eval_concrete_expr(prep_expr(v), env, check_i64_overflow=True))) for k, v in lp.inits}
+                f_left = rem_fuel
+                while True:
+                    le = {**env, **st}
+                    if not bool(_eval_concrete_expr(prep_expr(lp.cond), le, check_i64_overflow=True)): break
+                    if f_left <= 0: return ("ERR_FUEL_EXHAUSTED", 0)
+                    f_left -= 1
+                    st = {sk: _chk_i64(int(_eval_concrete_expr(prep_expr(se), le, check_i64_overflow=True))) for sk, se in lp.steps}
+                env[ins.reg] = _chk_i64(int(_eval_concrete_expr(prep_expr(lp.yield_expr), {**env, **st}, check_i64_overflow=True)))
+            elif op in ("EQ", "LT", "GT"):
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                a, b = int(_eval_concrete_expr(prep_expr(p[0]), env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
+                env[ins.reg] = 1 if ((a == b) if op == "EQ" else ((a < b) if op == "LT" else (a > b))) else 0
+            elif op == "GUARD":
+                cond_raw, els_raw = args.split("ELSE", 1)
+                if not bool(_eval_concrete_expr(prep_expr(cond_raw), env, check_i64_overflow=(not is_sys))):
+                    et = els_raw.strip(); has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == node.name for i2 in node.body)
+                    rt = et[4:].strip() if et.startswith("RET ") else et
+                    is_err_kw = any(rt.startswith(kw) for kw in ("Err", "Rejected", "Escalated"))
+                    try:
+                        rv = int(_eval_concrete_expr(prep_expr(rt), env))
+                        return ("OK", rv) if (has_self_rec and not is_err_kw) else ("REJECTED", rv)
+                    except Exception: return ("REJECTED", 0)
+                env[ins.reg] = 1
+            elif op == "CONSTRUCT":
+                m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
+                m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args)
+                m_fill = re.match(r"Fill\s*\[\s*([^,]+)\s*,\s*([^\]]+)\s*\]", args)
+                if m_u: env[ins.reg] = ("__UNION__", m_u.group(2), int(_eval_concrete_expr(m_u.group(3), env)) if (m_u.group(3) and m_u.group(3).strip()) else 0)
+                elif m_rec:
+                    rd = {}
+                    for kv in m_rec.group(2).split(","):
+                        if ":" in kv:
+                            fk, fv = kv.split(":", 1); fk, fv = fk.strip(), fv.strip()
+                            if fv in env and isinstance(env[fv], (tuple, list, str, dict)): rd[fk] = env[fv]
+                            elif fv.startswith('"') and fv.endswith('"'): rd[fk] = fv[1:-1]
+                            else: rd[fk] = int(_eval_concrete_expr(fv, env))
+                    env[ins.reg] = ("__RECORD__", rd)
+                elif args.startswith("Map["):
+                    inner = args[args.find("[") + 1 : args.rfind("]")]
+                    env[ins.reg] = ("__MAP__", {int(_eval_concrete_expr(kv.split(":", 1)[0].strip(), env)): int(_eval_concrete_expr(kv.split(":", 1)[1].strip(), env)) for kv in inner.split(",") if ":" in kv})
+                elif m_fill: env[ins.reg] = [int(_eval_concrete_expr(m_fill.group(2), env))] * max(0, int(_eval_concrete_expr(m_fill.group(1), env)))
+                elif args.startswith("Bytes["): env[ins.reg] = [int(_eval_concrete_expr(e.strip(), env)) & 0xFF for e in args[args.find("[") + 1 : args.rfind("]")].split(",") if e.strip()]
+                else: env[ins.reg] = [int(_eval_concrete_expr(e.strip(), env)) for e in (args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args).split(",") if e.strip()]
+            elif op == "PROJECT":
+                p = [x.strip() for x in args.strip("[]").split(",")]; src = env[p[0]]
+                if isinstance(src, tuple) and src[0] == "__RECORD__": env[ins.reg] = src[1][p[1]]
+                else: iv = int(_eval_concrete_expr(p[1], env)); env[ins.reg] = src[iv] if 0 <= iv < len(src) else 0
+            elif op == "UPDATE_LINEAR":
+                p = [x.strip() for x in args.strip("[]").split(",")]; src_u = env[p[0]]
+                iv, nv = int(_eval_concrete_expr(p[1], env)), int(_eval_concrete_expr(p[2], env))
+                if isinstance(src_u, tuple) and src_u[0] == "__MAP__": md = dict(src_u[1]); md[iv] = nv; env[ins.reg] = ("__MAP__", md)
                 else:
-                    st, rv = eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile)
-                if st != "OK": return (st, rv)
-                env[ins.reg] = rv
-            else: env[ins.reg] = cv[0] if cv else 0
-        elif op == "SPAWN":
-            tgt = args.split()[0]
-            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
-            cv = [int(_eval_concrete_expr(prep_expr(x.strip()), env)) for x in inner.split(",") if x.strip()]
-            if tgt in node_map:
-                env[ins.reg] = ("__TASK__", eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile))
-            else:
-                return ("ERR_SPAWN_UNKNOWN", 0)
-        elif op == "AWAIT":
-            t_ref = args.strip("[]").strip()
-            tv = env.get(t_ref)
-            if not (isinstance(tv, tuple) and tv[0] == "__TASK__"):
-                return ("ERR_AWAIT_INVALID", 0)
-            st_t, rv_t = tv[1]
-            if st_t != "OK": return (st_t, rv_t)
-            env[ins.reg] = rv_t
-        elif op == "CHAN_NEW":
-            cap_v = int(_eval_concrete_expr(args.strip("[]").strip(), env))
-            env[ins.reg] = ("__STREAM__", cap_v, [])
-        elif op == "SEND":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            st_obj = env[p[0]]
-            val_v = int(_eval_concrete_expr(prep_expr(p[1]), env))
-            if len(st_obj[2]) >= st_obj[1]:
-                return ("ERR_BACKPRESSURE", len(st_obj[2]))
-            st_obj[2].append(val_v)
-            env[ins.reg] = len(st_obj[2])
-        elif op == "RECV":
-            st_obj = env[args.strip("[]").strip()]
-            if not st_obj[2]:
-                return ("ERR_STREAM_EMPTY", 0)
-            env[ins.reg] = st_obj[2].pop(0)
-        elif op == "PERSIST_LOAD":
-            sl = int(_eval_concrete_expr(args.strip("[]").strip(), env))
-            env[ins.reg] = persist_tx.get(sl, 0)
-        elif op == "PERSIST_STORE":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            sl, vv = int(_eval_concrete_expr(p[0], env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
-            persist_tx[sl] = vv
-            env[ins.reg] = vv
-        elif op == "PERSIST_DELTA":
-            p = [x.strip() for x in args.strip("[]").split(",")]
-            sl, dv = int(_eval_concrete_expr(p[0], env)), int(_eval_concrete_expr(prep_expr(p[1]), env))
-            nxt = persist_tx.get(sl, 0) + dv
-            persist_tx[sl] = nxt
-            env[ins.reg] = nxt
-        elif op == "HOLE":
-            tgt = args.split()[0]
-            inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
-            cv = [int(_eval_concrete_expr(x.strip(), env)) for x in inner.split(",") if x.strip()]
-            if tgt in hole_map and tgt in fill_map:
-                st, rv = eval_node_concrete(synthesize_filled_hole_node(hole_map[tgt], fill_map[tgt]), cv, node_map, hole_map, fill_map, profile=profile)
-                if st != "OK": return (st, rv)
-                env[ins.reg] = rv
-            else: env[ins.reg] = 0
-        elif op == "INFER": env[ins.reg] = 10
-        elif op == "GATE":
-            src_r = args.split()[0] if args.split() else ""
-            sv = int(env.get(src_r, 10))
-            if "REQUIRE" in args and "ELSE" in args:
-                req_s = args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()
-                for atom in _split_top_level(req_s, "AND"):
-                    if "Conf" in atom: continue
-                    if not bool(_eval_concrete_expr(atom, {**env, "val": sv, "OUT": sv, "risk": sv})):
-                        return ("REJECTED", sv)
-            env[ins.reg] = sv
-    rk_c = node.ret_expr.strip()
-    if rk_c in env and isinstance(env[rk_c], (tuple, list, str)):
-        return ("OK", env[rk_c])
-    m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", rk_c)
-    rv_out = int(_eval_concrete_expr(prep_expr(m_ret.group(1).strip() if m_ret else rk_c), env))
-    return ("OK", (rv_out & out_mask) if out_mask is not None else rv_out)
+                    sl = list(src_u)
+                    if 0 <= iv < len(sl): sl[iv] = nv
+                    env[ins.reg] = sl
+            elif op in ("MAP", "PAR_MAP"):
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                if len(p) >= 2 and p[1].startswith("#") and p[1] in node_map:
+                    fn_nd = node_map[p[1]]; res_l = []
+                    for el in env[p[0]]:
+                        st_e, rv_e = eval_node_concrete(fn_nd, [el], node_map, hole_map, fill_map, profile=profile)
+                        if st_e != "OK": return (st_e, rv_e)
+                        res_l.append(rv_e)
+                    env[ins.reg] = res_l
+                else:
+                    sc = int(_eval_concrete_expr(p[1], env)) if len(p) > 1 else 1
+                    bi = int(_eval_concrete_expr(p[2], env)) if len(p) > 2 else 0
+                    env[ins.reg] = [_chk_i64(x * sc + bi) for x in env[p[0]]]
+            elif op == "FILTER":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                if len(p) >= 2 and p[1].startswith("#") and p[1] in node_map:
+                    fn_nd = node_map[p[1]]; res_l = []
+                    for el in env[p[0]]:
+                        st_e, rv_e = eval_node_concrete(fn_nd, [el], node_map, hole_map, fill_map, profile=profile)
+                        if st_e != "OK": return (st_e, rv_e)
+                        if rv_e != 0: res_l.append(el)
+                    env[ins.reg] = res_l
+                else: env[ins.reg] = [x for x in env[p[0]] if x > int(_eval_concrete_expr(p[1], env))]
+            elif op == "FOLD":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                acc_v = int(_eval_concrete_expr(p[1], env)) if len(p) > 1 else 0
+                if len(p) >= 3 and p[2].startswith("#") and p[2] in node_map:
+                    fn_nd = node_map[p[2]]
+                    for el in env[p[0]]:
+                        st_e, acc_v = eval_node_concrete(fn_nd, [acc_v, el], node_map, hole_map, fill_map, profile=profile)
+                        if st_e != "OK": return (st_e, acc_v)
+                    env[ins.reg] = acc_v
+                else: env[ins.reg] = _chk_i64(sum(env[p[0]], acc_v))
+            elif op == "LEN":
+                tgt_l = args.strip("[]").strip(); sv = tgt_l[1:-1] if (tgt_l.startswith('"') and tgt_l.endswith('"')) else env[tgt_l]
+                env[ins.reg] = len(sv[1]) if (isinstance(sv, tuple) and sv[0] == "__MAP__") else (len(sv.encode("utf-8")) if isinstance(sv, str) else len(sv))
+            elif op == "SLICE":
+                p = [x.strip() for x in args.strip("[]").split(",")]; sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
+                env[ins.reg] = sv[max(0, int(_eval_concrete_expr(p[1], env))):int(_eval_concrete_expr(p[2], env))]
+            elif op == "CONCAT":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                env[ins.reg] = (p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]) + (p[1][1:-1] if (p[1].startswith('"') and p[1].endswith('"')) else env[p[1]])
+            elif op == "FIND":
+                p = [x.strip() for x in args.strip("[]").split(",")]; sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
+                env[ins.reg] = sv[1].get(int(_eval_concrete_expr(p[1], env)), -1) if (isinstance(sv, tuple) and sv[0] == "__MAP__") else sv.find(p[1][1:-1] if (p[1].startswith('"') and p[1].endswith('"')) else str(env[p[1]]))
+            elif op == "PARSE_INT":
+                tgt_p = args.strip("[]").strip(); sv = tgt_p[1:-1] if (tgt_p.startswith('"') and tgt_p.endswith('"')) else str(env[tgt_p])
+                try:
+                    iv = int(sv, 10)
+                    env[ins.reg] = ("__UNION__", "Err", 1005) if (iv < INT64_MIN or iv > INT64_MAX) else ("__UNION__", "Ok", iv)
+                except ValueError: env[ins.reg] = ("__UNION__", "Err", 1020)
+            elif op == "BYTES_VIEW":
+                p = [x.strip() for x in args.strip("[]").split(",")]; sv = p[0][1:-1] if (p[0].startswith('"') and p[0].endswith('"')) else env[p[0]]
+                b_arr = list(sv.encode("utf-8")) if isinstance(sv, str) else list(sv)
+                env[ins.reg] = b_arr[max(0, int(_eval_concrete_expr(p[1], env))) : max(0, int(_eval_concrete_expr(p[1], env))) + max(0, int(_eval_concrete_expr(p[2], env)))] if len(p) >= 3 else b_arr
+            elif op == "BV_TO_INT": env[ins.reg] = _chk_i64(int(_eval_concrete_expr(args.strip("[]").strip(), env)))
+            elif op == "INT_TO_DEC":
+                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]; sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
+                env[ins.reg] = _chk_i64(int(_eval_concrete_expr(parts_d[0], env, check_i64_overflow=True)) * (10 ** sc_d))
+            elif op == "DEC_TO_FLOAT":
+                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]; sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
+                env[ins.reg] = float(int(_eval_concrete_expr(parts_d[0], env))) / float(10 ** sc_d)
+            elif op == "STATE_DELTA":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                env[ins.reg] = _chk_i64(int(_eval_concrete_expr(p[0], env, check_i64_overflow=True)) + int(_eval_concrete_expr(p[1], env, check_i64_overflow=True)))
+            elif op == "MATCH":
+                tgt_r, arms = parse_match_arms(args); val = env[tgt_r]
+                if isinstance(val, tuple) and val[0] == "__UNION__":
+                    _, vtag, vpay = val; mv = 0
+                    for pat, bv, aexpr in arms:
+                        if pat == vtag or pat == "_":
+                            le = dict(env)
+                            if bv: le[bv] = vpay
+                            mv = int(_eval_concrete_expr(aexpr, le, check_i64_overflow=(not is_sys))); break
+                    env[ins.reg] = mv
+                else: env[ins.reg] = int(val)
+            elif op == "CALL":
+                tgt = args.split()[0]; inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
+                cv = [int(_eval_concrete_expr(prep_expr(x.strip()), env, check_i64_overflow=(not is_sys))) for x in inner.split(",") if x.strip()]
+                if tgt.startswith("#") and tgt in node_map:
+                    if tgt == node.name:
+                        if rem_fuel is None or rem_fuel <= 0: return ("ERR_FUEL_EXHAUSTED", 0)
+                        st, rv = eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile, _fuel_rem=rem_fuel - 1)
+                    else: st, rv = eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile)
+                    if st != "OK": return (st, rv)
+                    env[ins.reg] = rv
+                else: env[ins.reg] = cv[0] if cv else 0
+            elif op == "SPAWN":
+                tgt = args.split()[0]; inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
+                cv = [int(_eval_concrete_expr(prep_expr(x.strip()), env, check_i64_overflow=True)) for x in inner.split(",") if x.strip()]
+                if tgt in node_map: env[ins.reg] = ("__TASK__", eval_node_concrete(node_map[tgt], cv, node_map, hole_map, fill_map, profile=profile))
+                else: return ("ERR_SPAWN_UNKNOWN", 0)
+            elif op == "AWAIT":
+                tv = env.get(args.strip("[]").strip())
+                if not (isinstance(tv, tuple) and tv[0] == "__TASK__"): return ("ERR_AWAIT_INVALID", 0)
+                st_t, rv_t = tv[1]
+                if st_t != "OK": return (st_t, rv_t)
+                env[ins.reg] = rv_t
+            elif op == "CHAN_NEW": env[ins.reg] = ("__STREAM__", int(_eval_concrete_expr(args.strip("[]").strip(), env)), [])
+            elif op == "SEND":
+                p = [x.strip() for x in args.strip("[]").split(",")]; st_obj = env[p[0]]
+                val_v = int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True))
+                if len(st_obj[2]) >= st_obj[1]: return ("ERR_BACKPRESSURE", len(st_obj[2]))
+                st_obj[2].append(val_v); env[ins.reg] = len(st_obj[2])
+            elif op == "RECV":
+                st_obj = env[args.strip("[]").strip()]
+                if not st_obj[2]: return ("ERR_STREAM_EMPTY", 0)
+                env[ins.reg] = st_obj[2].pop(0)
+            elif op == "PERSIST_LOAD": env[ins.reg] = persist_tx.get(int(_eval_concrete_expr(args.strip("[]").strip(), env)), 0)
+            elif op == "PERSIST_STORE":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                sl, vv = int(_eval_concrete_expr(p[0], env)), _chk_i64(int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True)))
+                persist_tx[sl] = vv; env[ins.reg] = vv
+            elif op == "PERSIST_DELTA":
+                p = [x.strip() for x in args.strip("[]").split(",")]
+                sl, dv = int(_eval_concrete_expr(p[0], env)), _chk_i64(int(_eval_concrete_expr(prep_expr(p[1]), env, check_i64_overflow=True)))
+                nxt = _chk_i64(persist_tx.get(sl, 0) + dv); persist_tx[sl] = nxt; env[ins.reg] = nxt
+            elif op == "HOLE":
+                tgt = args.split()[0]; inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else ""
+                cv = [int(_eval_concrete_expr(x.strip(), env)) for x in inner.split(",") if x.strip()]
+                if tgt in hole_map and tgt in fill_map:
+                    st, rv = eval_node_concrete(synthesize_filled_hole_node(hole_map[tgt], fill_map[tgt]), cv, node_map, hole_map, fill_map, profile=profile)
+                    if st != "OK": return (st, rv)
+                    env[ins.reg] = rv
+                else: env[ins.reg] = 0
+            elif op == "INFER": env[ins.reg] = 10
+            elif op == "GATE":
+                src_r = args.split()[0] if args.split() else ""; sv = int(env.get(src_r, 10))
+                if "REQUIRE" in args and "ELSE" in args:
+                    req_clean = re.sub(r"\bConf\s*>=\s*[0-9.]+(\s+AND\s+)?", "", args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()).strip()
+                    if req_clean and req_clean != "()":
+                        if not bool(_eval_concrete_expr(req_clean, {**env, "val": sv, "OUT": sv, "risk": sv})): return ("REJECTED", sv)
+                env[ins.reg] = sv
+        rk_c = node.ret_expr.strip()
+        if rk_c in env and isinstance(env[rk_c], (tuple, list, str)): return ("OK", env[rk_c])
+        m_ret = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", rk_c)
+        if m_ret and m_ret.group(1) in ("Err", "Rejected", "Escalated"): return ("REJECTED", 0)
+        rv_out = int(_eval_concrete_expr(prep_expr(m_ret.group(2).strip() if m_ret else rk_c), env, check_i64_overflow=(not is_sys)))
+        return ("OK", (rv_out & out_mask) if out_mask is not None else _chk_i64(rv_out))
+    except OverflowError: return ("ERR_ARITH_OVERFLOW", 0)
+

 def _check_spec_test_vectors(node, node_hash, target_kind, node_map, hole_map, fill_map, profile="@core") -> Optional[str]:
-    theory = _node_theory_kind(node, profile)
-    dec_scale = get_node_decimal_scale(node) if theory == "QF_LIA_DECIMAL" else 0
+    theory = _node_theory_kind(node, profile); dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
     for idx_t, tv in enumerate(node.spec.tests):
-        st, actual = eval_node_concrete(node, tv.inputs, node_map, hole_map, fill_map, profile=profile)
+        try: st, actual = eval_node_concrete(node, tv.inputs, node_map, hole_map, fill_map, profile=profile)
+        except SafeExprError as exc: return f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SPEC_TEST_VECTOR_CHECK\nVIOLATED: {exc}"
         exp = tv.expected
-        if theory == "INTERVAL_FP":
-            ok = (st == "OK" and math.isfinite(actual) and abs(float(actual) - float(exp)) <= 1e-6)
-        elif theory == "QF_LIA_DECIMAL" and isinstance(exp, float):
-            exp_scaled = decimal_literal_to_scaled_int(str(exp), dec_scale)
-            ok = (st == "OK" and actual == exp_scaled)
-            exp = exp_scaled
-        else:
-            ok = (st == "OK" and actual == exp)
+        if theory == "INTERVAL_FP": ok = (st == "OK" and math.isfinite(actual) and abs(float(actual) - float(exp)) <= 1e-6)
+        elif theory == "QF_BV_DECIMAL" and isinstance(exp, float): exp_scaled = decimal_literal_to_scaled_int(str(exp), dec_scale); ok = (st == "OK" and actual == exp_scaled); exp = exp_scaled
+        else: ok = (st == "OK" and actual == exp)
         if not ok:
-            return (
-                f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                f"STAGE:    SPEC_TEST_VECTOR_CHECK\nVIOLATED: TEST[{idx_t}] -> ({tv.raw})\n"
-                f"WITNESS:  inputs={tv.inputs}\nACTUAL:   {st}(val={actual}) != expected({exp})\n"
-                f"FIX_HINT: Implementation failed concrete TEST vector (anti-reward-hacking gate)"
-            )
+            return f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SPEC_TEST_VECTOR_CHECK\nVIOLATED: TEST[{idx_t}] -> ({tv.raw})\nWITNESS:  inputs={tv.inputs}\nACTUAL:   {st}(val={actual}) != expected({exp})"
     return None

-def _run_fuzz_tier_verification(node, node_hash, target_kind, type_map, node_map, hole_map, fill_map, num_samples=5000, profile="@core") -> SMTProofResult:
-    int_params = [p for p, t in node.inputs if _is_int_like_type(t, type_map)]
-    rng = random.Random(20261211); boundary = [-1000, -100, -10, -2, -1, 0, 1, 2, 5, 10, 50, 100, 500, 1000, 10000]
-    pre_clauses = list(node.spec.pre)
-    for p, t in node.inputs:
-        bt = t.split("<", 1)[0].strip()
-        if bt in type_map: pre_clauses.extend(re.sub(r"\bself\b", p, r) for r in type_map[bt].rules)
-    post_clauses = list(node.spec.post) + list(node.spec.inv)
-    obt = node.out_type.split("<", 1)[0].strip()
-    if obt in type_map: post_clauses.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[obt].rules)
-    checked = 0
-    for trial in range(num_samples):
-        vec = [rng.choice(boundary) if trial < 500 else rng.randint(-10000, 10000) for _ in int_params]
-        env_pre = {p: vec[i] for i, p in enumerate(int_params)}
-        ok_pre = True
-        for pc in pre_clauses:
+
+def _validate_concrete_witness_satisfies_pre(witness: Dict[str, int], pre_clauses: List[str], dec_scale: int = 0) -> bool:
+    for pc in pre_clauses:
+        p_s = rewrite_decimal_literals_to_scaled_ints(pc, dec_scale) if dec_scale > 0 else pc
+        try:
+            if not bool(_eval_concrete_expr(p_s, witness, check_i64_overflow=False)): return False
+        except Exception: continue
+    return True
+
+
+BV64_MIN_VAL = -(1 << 63); BV64_MAX_VAL = (1 << 63) - 1
+BV128_I64_MIN = z3.BitVecVal(BV64_MIN_VAL, 128); BV128_I64_MAX = z3.BitVecVal(BV64_MAX_VAL, 128)
+
+
+def _bv_as_signed_int(m: z3.ModelRef, bv: z3.BitVecRef) -> int:
+    ev = m.eval(bv, model_completion=True)
+    if hasattr(ev, "as_signed_long"): return int(ev.as_signed_long())
+    u = int(ev.as_long()); w = bv.size()
+    return u - (1 << w) if (u & (1 << (w - 1))) else u
+
+
+def _sext128(bv: z3.BitVecRef) -> z3.BitVecRef:
+    w = bv.size()
+    return bv if w == 128 else (z3.SignExt(128 - w, bv) if w < 128 else z3.Extract(127, 0, bv))
+
+
+def _bv64_checked_expr(expr_str: str, env: Dict[str, Any]) -> Tuple[z3.BitVecRef, List[Tuple[z3.BoolRef, str]]]:
+    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="BitVec(64) expression")
+    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): (v if v.size() == 64 else z3.Extract(63, 0, v)) for k, v in env.items() if isinstance(v, z3.BitVecRef)}
+    safety_obs: List[Tuple[z3.BoolRef, str]] = []
+    def ev(nd: ast.AST) -> z3.BitVecRef:
+        if isinstance(nd, ast.Constant):
+            if isinstance(nd.value, bool): return z3.BitVecVal(1 if nd.value else 0, 64)
+            if isinstance(nd.value, int):
+                if nd.value < INT64_MIN or nd.value > INT64_MAX: raise SMTUnknownError(f"Int64 literal {nd.value} out of bounds")
+                return z3.BitVecVal(nd.value, 64)
+            raise SMTUnknownError(f"Unsupported literal {nd.value!r}")
+        if isinstance(nd, ast.UnaryOp):
+            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
+                nv = -int(nd.operand.value)
+                if nv < INT64_MIN or nv > INT64_MAX: raise SMTUnknownError(f"Int64 literal {nv} out of bounds")
+                return z3.BitVecVal(nv, 64)
+            inner = ev(nd.operand)
+            if isinstance(nd.op, ast.UAdd): return inner
+            if isinstance(nd.op, ast.USub): safety_obs.append((z3.BVSNegNoOverflow(inner), f"Int64 unary negation overflow in '{expr_str}'")); return -inner
+            if isinstance(nd.op, ast.Invert): return ~inner
+            if isinstance(nd.op, ast.Not): return z3.If(ev_bool(nd.operand), z3.BitVecVal(0, 64), z3.BitVecVal(1, 64))
+            raise SMTUnknownError(f"Unsupported unary op {type(nd.op).__name__}")
+        if isinstance(nd, ast.Name):
+            if nd.id in ("True", "False"): return z3.BitVecVal(1 if nd.id == "True" else 0, 64)
+            if nd.id not in emap: raise SMTUnknownError(f"Unbound QF_BV symbol '{nd.id}' in '{expr_str}'")
+            return emap[nd.id]
+        if isinstance(nd, ast.BinOp):
+            l, r = ev(nd.left), ev(nd.right)
+            if isinstance(nd.op, ast.Add): safety_obs.append((z3.And(z3.BVAddNoOverflow(l, r, True), z3.BVAddNoUnderflow(l, r)), f"Int64 ADD overflow in '{expr_str}'")); return l + r
+            if isinstance(nd.op, ast.Sub): safety_obs.append((z3.And(z3.BVSubNoOverflow(l, r), z3.BVSubNoUnderflow(l, r, True)), f"Int64 SUB overflow in '{expr_str}'")); return l - r
+            if isinstance(nd.op, ast.Mult): safety_obs.append((z3.And(z3.BVMulNoOverflow(l, r, True), z3.BVMulNoUnderflow(l, r)), f"Int64 MUL overflow in '{expr_str}'")); return l * r
+            if isinstance(nd.op, ast.BitAnd): return l & r
+            if isinstance(nd.op, ast.BitOr): return l | r
+            if isinstance(nd.op, ast.BitXor): return l ^ r
+            raise SMTUnknownError(f"Unsupported binary op {type(nd.op).__name__}")
+        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("min", "max") and len(nd.args) == 2:
+            a, b = ev(nd.args[0]), ev(nd.args[1]); return z3.If(a <= b, a, b) if nd.func.id == "min" else z3.If(a >= b, a, b)
+        if isinstance(nd, (ast.Compare, ast.BoolOp)): return z3.If(ev_bool(nd), z3.BitVecVal(1, 64), z3.BitVecVal(0, 64))
+        raise SMTUnknownError(f"Unsupported AST node {type(nd).__name__}")
+    def ev_bool(nd: ast.AST) -> z3.BoolRef:
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
+        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
+        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_bool(nd.operand))
+        if isinstance(nd, ast.BoolOp):
+            vals = [ev_bool(v) for v in nd.values]; return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
+        if isinstance(nd, ast.Compare):
+            conjs = []; lv = ev(nd.left)
+            for op, comp in zip(nd.ops, nd.comparators):
+                rv = ev(comp)
+                if isinstance(op, ast.Eq): conjs.append(lv == rv)
+                elif isinstance(op, ast.NotEq): conjs.append(lv != rv)
+                elif isinstance(op, ast.Lt): conjs.append(lv < rv)
+                elif isinstance(op, ast.LtE): conjs.append(lv <= rv)
+                elif isinstance(op, ast.Gt): conjs.append(lv > rv)
+                elif isinstance(op, ast.GtE): conjs.append(lv >= rv)
+                else: raise SMTUnknownError(f"Unsupported comparator {type(op).__name__}")
+                lv = rv
+            return z3.And(*conjs) if len(conjs) > 1 else conjs[0]
+        raise SMTUnknownError(f"Non-boolean atom '{type(nd).__name__}'")
+    return ev(tree), safety_obs
+
+
+def _bv64_checked_bool(expr_str: str, env: Dict[str, Any]) -> Tuple[z3.BoolRef, List[Tuple[z3.BoolRef, str]]]:
+    tree = parse_safe_python_ast(expr_str, allow_qconst=False, context="BitVec(64) runtime condition")
+    safety_obs: List[Tuple[z3.BoolRef, str]] = []
+    def ev_b(nd: ast.AST) -> z3.BoolRef:
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
+        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
+        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_b(nd.operand))
+        if isinstance(nd, ast.BoolOp):
+            vals = [ev_b(v) for v in nd.values]; return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
+        if isinstance(nd, ast.Compare):
+            conjs = []; lv, o1 = _bv64_checked_expr(ast.unparse(nd.left).replace("__AXR_", "%"), env); safety_obs.extend(o1)
+            for op, comp in zip(nd.ops, nd.comparators):
+                rv, o2 = _bv64_checked_expr(ast.unparse(comp).replace("__AXR_", "%"), env); safety_obs.extend(o2)
+                if isinstance(op, ast.Eq): conjs.append(lv == rv)
+                elif isinstance(op, ast.NotEq): conjs.append(lv != rv)
+                elif isinstance(op, ast.Lt): conjs.append(lv < rv)
+                elif isinstance(op, ast.LtE): conjs.append(lv <= rv)
+                elif isinstance(op, ast.Gt): conjs.append(lv > rv)
+                elif isinstance(op, ast.GtE): conjs.append(lv >= rv)
+                else: raise SMTUnknownError(f"Unsupported comparator {type(op).__name__}")
+                lv = rv
+            return z3.And(*conjs) if len(conjs) > 1 else conjs[0]
+        raise SMTUnknownError(f"Invalid non-relational boolean atom '{type(nd).__name__}'")
+    return ev_b(tree), safety_obs
+
+
+def _bv128_spec_term(expr_str: str, env: Dict[str, Any]) -> z3.BitVecRef:
+    norm_s = re.sub(r"\bOUT\.([A-Za-z_][A-Za-z0-9_]*)\b", r"__AXOUTFIELD_\1", expr_str.strip())
+    tree = parse_safe_python_ast(norm_s, allow_qconst=False, context="SPEC BitVec(128) term")
+    emap = {("__AXR_" + k[1:] if k.startswith("%") else k): _sext128(v) for k, v in env.items() if isinstance(v, z3.BitVecRef)}
+    out_rec = env.get("__rec_OUT")
+    def ev128(nd: ast.AST) -> z3.BitVecRef:
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, int) and not isinstance(nd.value, bool): return z3.BitVecVal(nd.value, 128)
+        if isinstance(nd, ast.UnaryOp):
+            if isinstance(nd.op, ast.USub) and isinstance(nd.operand, ast.Constant) and isinstance(nd.operand.value, int) and not isinstance(nd.operand.value, bool):
+                return z3.BitVecVal(-int(nd.operand.value), 128)
+            inner = ev128(nd.operand)
+            if isinstance(nd.op, ast.UAdd): return inner
+            if isinstance(nd.op, ast.USub): return -inner
+            if isinstance(nd.op, ast.Invert): return ~inner
+            raise SMTUnknownError(f"Unsupported SPEC unary op {type(nd.op).__name__}")
+        if isinstance(nd, ast.Name):
+            if nd.id.startswith("__AXOUTFIELD_"):
+                fname = nd.id[len("__AXOUTFIELD_"):]
+                if isinstance(out_rec, dict) and fname in out_rec and isinstance(out_rec[fname], z3.BitVecRef): return _sext128(out_rec[fname])
+                raise SMTUnknownError(f"Unknown OUT field '{fname}'")
+            if nd.id not in emap: raise SMTUnknownError(f"Unbound SPEC symbol '{nd.id}' in '{expr_str}'")
+            return emap[nd.id]
+        if isinstance(nd, ast.BinOp):
+            l, r = ev128(nd.left), ev128(nd.right)
+            if isinstance(nd.op, ast.Add): return l + r
+            if isinstance(nd.op, ast.Sub): return l - r
+            if isinstance(nd.op, ast.Mult): return l * r
+            if isinstance(nd.op, ast.BitAnd): return l & r
+            if isinstance(nd.op, ast.BitOr): return l | r
+            if isinstance(nd.op, ast.BitXor): return l ^ r
+            raise SMTUnknownError(f"Unsupported SPEC binary op {type(nd.op).__name__}")
+        if isinstance(nd, ast.Call) and isinstance(nd.func, ast.Name) and nd.func.id in ("min", "max") and len(nd.args) == 2:
+            a, b = ev128(nd.args[0]), ev128(nd.args[1]); return z3.If(a <= b, a, b) if nd.func.id == "min" else z3.If(a >= b, a, b)
+        raise SMTUnknownError(f"Unsupported SPEC AST node {type(nd).__name__}")
+    return ev128(tree)
+
+
+def _bv128_spec_bool(expr_str: str, env: Dict[str, Any]) -> z3.BoolRef:
+    s = expr_str.strip()
+    if "=>" in s:
+        lhs_imp, rhs_imp = s.split("=>", 1)
+        m_is = re.fullmatch(r"\(?\s*OUT\s+is\s+([A-Za-z_][A-Za-z0-9_]*)\(([A-Za-z_][A-Za-z0-9_]*)\)\s*\)?", lhs_imp.strip())
+        if m_is:
+            vtag, bind_v = m_is.group(1), m_is.group(2); utag = env.get("__union_OUT_tag"); upay = env.get("__union_OUT_pay", env.get("OUT"))
+            if utag is not None and utag != vtag: return z3.BoolVal(True)
+            return _bv128_spec_bool(rhs_imp, {**env, bind_v: upay})
+        return z3.Implies(_bv128_spec_bool(lhs_imp, env), _bv128_spec_bool(rhs_imp, env))
+    norm_s = re.sub(r"\bOUT\.([A-Za-z_][A-Za-z0-9_]*)\b", r"__AXOUTFIELD_\1", s)
+    tree = parse_safe_python_ast(norm_s, allow_qconst=False, context="SPEC boolean predicate")
+    def ev_b(nd: ast.AST) -> z3.BoolRef:
+        if isinstance(nd, ast.Constant) and isinstance(nd.value, bool): return z3.BoolVal(nd.value)
+        if isinstance(nd, ast.Name) and nd.id in ("True", "False"): return z3.BoolVal(nd.id == "True")
+        if isinstance(nd, ast.UnaryOp) and isinstance(nd.op, ast.Not): return z3.Not(ev_b(nd.operand))
+        if isinstance(nd, ast.BoolOp):
+            vals = [ev_b(v) for v in nd.values]; return z3.And(*vals) if isinstance(nd.op, ast.And) else z3.Or(*vals)
+        if isinstance(nd, ast.Compare):
+            conjs = []; lv = _bv128_spec_term(ast.unparse(nd.left).replace("__AXR_", "%").replace("__AXOUTFIELD_", "OUT."), env)
+            for op, comp in zip(nd.ops, nd.comparators):
+                rv = _bv128_spec_term(ast.unparse(comp).replace("__AXR_", "%").replace("__AXOUTFIELD_", "OUT."), env)
+                if isinstance(op, ast.Eq): conjs.append(lv == rv)
+                elif isinstance(op, ast.NotEq): conjs.append(lv != rv)
+                elif isinstance(op, ast.Lt): conjs.append(lv < rv)
+                elif isinstance(op, ast.LtE): conjs.append(lv <= rv)
+                elif isinstance(op, ast.Gt): conjs.append(lv > rv)
+                elif isinstance(op, ast.GtE): conjs.append(lv >= rv)
+                else: raise SMTUnknownError(f"Unsupported SPEC comparator {type(op).__name__}")
+                lv = rv
+            return z3.And(*conjs) if len(conjs) > 1 else conjs[0]
+        raise SMTUnknownError(f"Non-relational or non-boolean atom '{type(nd).__name__}' rejected in SPEC")
+    return ev_b(tree)
+
+
+def export_smtlib2(node: NodeDecl, type_map: Optional[Dict[str, TypeDecl]] = None, solver: Optional[z3.Solver] = None) -> str:
+    type_map = type_map or {}
+    hdr = f"; AXIOM-0 Executable Bit-Precise Z3 QF_BV Proof Obligation -- {node.name} ({compute_node_merkle_hash(node)})\n(set-logic QF_BV)\n"
+    if solver is not None: return hdr + solver.to_smt2()
+    lines = [hdr.rstrip()] + [f"(declare-const {pname} (_ BitVec 64))" for pname, ptype in node.inputs if _is_int_like_type(ptype, type_map)] + ["(check-sat)"]
+    return "\n".join(lines) + "\n"
+
+
+def _check_sat_with_disjunctions(base_constraints: List[Tuple[sp.Expr, str, sp.Expr]], var_names: List[str]) -> Optional[Dict[str, int]]:
+    s = z3.SolverFor("QF_BV"); s.set("timeout", Z3_OBLIGATION_TIMEOUT_MS)
+    bv_vars = {v: z3.BitVec(v, 64) for v in var_names}
+    def sym_to_bv128(e: sp.Expr) -> z3.BitVecRef:
+        if e.is_Integer:
+            val = int(e)
+            if val < -(1 << 127) or val > (1 << 127) - 1: raise SMTUnknownError(f"Integer literal overflow: {val}")
+            return z3.BitVecVal(val, 128)
+        if e.is_Symbol:
+            if e.name not in bv_vars: bv_vars[e.name] = z3.BitVec(e.name, 64)
+            return z3.SignExt(64, bv_vars[e.name])
+        if e.is_Add:
+            acc = sym_to_bv128(e.args[0])
+            for a in e.args[1:]: acc = acc + sym_to_bv128(a)
+            return acc
+        if e.is_Mul:
+            if len([a for a in e.args if not a.is_Integer]) > 1: raise SMTUnknownError(f"Non-linear constraint '{e}'")
+            acc = sym_to_bv128(e.args[0])
+            for a in e.args[1:]: acc = acc * sym_to_bv128(a)
+            return acc
+        raise SMTUnknownError(f"Unsupported step-check term: {e}")
+    for lhs, op, rhs in base_constraints:
+        diff = sp.expand(lhs - rhs)
+        if diff.free_symbols:
             try:
-                if not bool(_eval_concrete_expr(pc, env_pre)): ok_pre = False; break
-            except Exception: pass
-        if not ok_pre: continue
-        checked += 1
-        st, out_val = eval_node_concrete(node, vec, node_map, hole_map, fill_map, profile=profile)
-        if st in ("ERR_DIV_ZERO", "ERR_FUEL_EXHAUSTED"):
-            return SMTProofResult(node.name, node_hash, "FUZZ_100K", "REJECTED", checked, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    FUZZ_100K_CHECK\nVIOLATED: {st}\nWITNESS:  {env_pre}", "", proof_tier="FUZZ_100K")
-        if st != "OK": continue
-        for raw_p in post_clauses:
-            out_v, prop = "OUT", raw_p
-            if "=>" in raw_p:
-                lh, rh = raw_p.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
-                if mb: out_v = mb.group(1)
-                prop = rh.strip()
-            if not bool(_eval_concrete_expr(prop, {**env_pre, "OUT": out_val, out_v: out_val})):
-                return SMTProofResult(node.name, node_hash, "FUZZ_100K", "REJECTED", checked, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    FUZZ_100K_CHECK\nVIOLATED: ({prop})\nWITNESS:  {env_pre}\nACTUAL:   {out_v} = {out_val}", "", proof_tier="FUZZ_100K")
-    return SMTProofResult(node.name, node_hash, "FUZZ_100K", "PROVED", checked, None, "", proof_tier="FUZZ_100K", tests_passed=len(node.spec.tests))
+                if sp.Poly(diff, *sorted(diff.free_symbols, key=lambda x: x.name)).total_degree() > 1: raise SMTUnknownError(f"Non-linear: {diff}")
+            except SMTUnknownError: raise
+            except Exception as exc: raise SMTUnknownError(f"Non-polynomial: {exc}")
+        lz, rz = sym_to_bv128(sp.expand(lhs)), sym_to_bv128(sp.expand(rhs))
+        if op == "<=": s.add(lz <= rz)
+        elif op == "<": s.add(lz < rz)
+        elif op == ">=": s.add(lz >= rz)
+        elif op == ">": s.add(lz > rz)
+        elif op == "==": s.add(lz == rz)
+        elif op == "!=": s.add(lz != rz)
+        else: raise SMTUnknownError(f"Unsupported op '{op}'")
+    st = s.check()
+    if st == z3.unsat: return None
+    if st == z3.sat: m = s.model(); return {nm: _bv_as_signed_int(m, zv) for nm, zv in bv_vars.items()}
+    raise SMTUnknownError(f"Z3 QF_BV unknown/timeout: {s.reason_unknown()}")

-def _parse_conj_ineqs(expr_s: str, env: Dict[str, Any]) -> List[Tuple[sp.Expr, str, sp.Expr]]:
-    out = []
-    for atom in _split_top_level(expr_s, "AND"):
-        pi = _parse_ineq(atom)
-        if pi:
-            out.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))
-    return out

-def _symbolic_execute_node(node, type_map, hole_map, node_map, target_kind, engine_name, node_hash, profile="@core"):
-    theory = _node_theory_kind(node, profile)
-    dec_scale = get_node_decimal_scale(node) if theory == "QF_LIA_DECIMAL" else 0
-    dec_factor = 10 ** dec_scale if dec_scale > 0 else 1
+class _CapsuleZ3Prover:
+    def __init__(self, int_vars: List[str], pre_clauses: List[str], dec_scale: int = 0):
+        self.t0 = time.perf_counter(); self.int_vars = list(int_vars)
+        self.param_bvs = {v: z3.BitVec(v, 64) for v in int_vars}
+        self.pre_clauses = list(pre_clauses); self.dec_scale = dec_scale
+        self.obligations = 0; self.last_solver: Optional[z3.Solver] = None; self._fresh_id = 0
+
+    def fresh_bv64(self, prefix: str) -> z3.BitVecRef:
+        self._fresh_id += 1; return z3.BitVec(f"{prefix}_{self._fresh_id}", 64)
+
+    def _remaining_timeout_ms(self) -> int:
+        rem_cap = Z3_CAPSULE_TIMEOUT_MS - int((time.perf_counter() - self.t0) * 1000.0)
+        if rem_cap <= 0: raise SMTTimeoutError(f"Exceeded capsule Z3 timeout ceiling ({Z3_CAPSULE_TIMEOUT_MS} ms)")
+        return min(Z3_OBLIGATION_TIMEOUT_MS, max(1, rem_cap))
+
+    def check_sat(self, hyps: List[z3.BoolRef], extra: Optional[z3.BoolRef] = None, extra_vars: Optional[Dict[str, z3.BitVecRef]] = None) -> Optional[Tuple[Dict[str, int], z3.ModelRef]]:
+        t_ms = self._remaining_timeout_ms()
+        s = z3.SolverFor("QF_BV"); s.set("timeout", t_ms)
+        for h in hyps: s.add(h)
+        if extra is not None: s.add(extra)
+        self.obligations += 1; self.last_solver = s; st = s.check()
+        if (time.perf_counter() - self.t0) * 1000.0 > Z3_CAPSULE_TIMEOUT_MS: raise SMTTimeoutError(f"Exceeded capsule Z3 timeout ceiling ({Z3_CAPSULE_TIMEOUT_MS} ms)")
+        if st == z3.unsat: return None
+        if st == z3.sat:
+            m = s.model(); wit = {nm: _bv_as_signed_int(m, self.param_bvs[nm]) for nm in self.int_vars}
+            if not _validate_concrete_witness_satisfies_pre(wit, self.pre_clauses, self.dec_scale):
+                raise SMTUnknownError(f"Z3 model witness {wit} failed concrete PRE validation")
+            if extra_vars:
+                for k, bv in extra_vars.items(): wit[k] = _bv_as_signed_int(m, bv)
+            return wit, m
+        raise SMTTimeoutError(f"Z3 QF_BV returned unknown ({s.reason_unknown()}) within {t_ms} ms")

-    def prep(e: str) -> str:
-        return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if theory == "QF_LIA_DECIMAL" else e

-    int_vars = [pname for pname, ptype in node.inputs if _is_int_like_type(ptype, type_map)]
-    base_env: Dict[str, Any] = {v: sp.Symbol(v, integer=True) for v in int_vars}
-    base_assumptions: List[Tuple[sp.Expr, str, sp.Expr]] = []
-    all_pre = list(node.spec.pre)
-    for pname, ptype in node.inputs:
-        bt = ptype.split("<", 1)[0].strip()
-        if bt in type_map:
-            for rule in type_map[bt].rules: all_pre.append(re.sub(r"\bself\b", pname, rule))
-    for pre in all_pre:
-        for atom in _split_top_level(prep(pre), "AND"):
-            parsed = _parse_ineq(atom)
-            if parsed: base_assumptions.append((_sym_parse(parsed[0], base_env), parsed[1], _sym_parse(parsed[2], base_env)))
+def _execute_qfbv_capsule(node, prover, type_map, hole_map, node_map, proved_nodes, target_kind, engine_name, node_hash, profile):
+    theory = _node_theory_kind(node, profile); dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
+    dec_factor = 10 ** dec_scale if dec_scale > 0 else 1
+    has_self_rec = any(i2.op == "CALL" and i2.args.split()[0] == node.name for i2 in node.body)
+    def prep(e: str) -> str: return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if dec_scale > 0 else e

-    paths = [(dict(base_env), list(base_assumptions))]; obligations_checked = 0
-    inv_consumed_by_loop = False
+    base_env: Dict[str, Any] = dict(prover.param_bvs)
+    pre_hyps = [_bv128_spec_bool(prep(p), base_env) for p in prover.pre_clauses]
+    if prover.check_sat(pre_hyps) is None:
+        return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED ({engine_name})\nVIOLATED: PRE: is unsatisfiable", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), False
+
+    rec_rank_str = None; fuel_max = parse_steps_budget(node.budget)
+    if has_self_rec:
+        if fuel_max is None or fuel_max < 1: raise SMTUnknownError("Self-recursive capsule requires BUDGET: [Steps<=N]")
+        if not node.spec.decreases:
+            return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_TERMINATION_DECREASES_REQUIRED ({engine_name})", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), False
+        rec_rank_str = prep(node.spec.decreases[0])
+        bad_bound = prover.check_sat(pre_hyps, z3.UGT(_bv128_spec_term(rec_rank_str, base_env), z3.BitVecVal(fuel_max, 128)))
+        if bad_bound is not None:
+            return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_RECURSION_FUEL_BOUND_CHECK ({engine_name})\nWITNESS:  {bad_bound[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), False
+
+    paths = [(dict(base_env), list(pre_hyps))]; exit_paths = []; inv_consumed_by_loop = False
+    def _fail_safety(stage, msg, reg_desc, wit, reg_id=None):
+        cw = {k: wit[k] for k in prover.int_vars if k in wit}
+        return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    {stage} ({engine_name})\nVIOLATED: {msg}\nAT_REG:   {reg_desc}\nWITNESS:  {cw}\nFAULT_SLICE: {compute_fault_slice(node, reg_id)}\nPINNED_TEST: {auto_pin_witness_test(node, cw, stage)}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED")
+    def _verify_safety_obs(hyps, obs, reg_desc, reg_id=None):
+        for ok_cond, reason in obs:
+            hit = prover.check_sat(hyps, z3.Not(ok_cond))
+            if hit is not None: return _fail_safety("SMT_ARITH_OVERFLOW_CHECK", reason, reg_desc, hit[0], reg_id)
+        return None

     for instr in node.body:
-        op, args, new_paths = instr.op, instr.args.strip(), []
-        for env, assum in paths:
+        op, args = instr.op, instr.args.strip(); reg_desc = f"{instr.reg} = {op} {args}"; new_paths = []
+        for env, hyps in paths:
             if op == "GUARD":
-                added = list(assum)
-                for atom in _split_top_level(prep(args.split("ELSE")[0].strip()), "AND"):
-                    parsed = _parse_ineq(atom)
-                    if parsed:
-                        try: added.append((_sym_parse(parsed[0], env), parsed[1], _sym_parse(parsed[2], env)))
-                        except SMTUnknownError: pass
-                new_paths.append((env, added))
+                cond_raw, else_raw = args.split("ELSE", 1)
+                c_bool, c_obs = _bv64_checked_bool(prep(cond_raw.strip()), env)
+                err_r = _verify_safety_obs(hyps, c_obs, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                et = else_raw.strip(); rt = et[4:].strip() if et.startswith("RET ") else et
+                if has_self_rec and not any(rt.startswith(kw) for kw in ("Err", "Rejected", "Escalated")):
+                    neg_hyps = hyps + [z3.Not(c_bool)]
+                    if prover.check_sat(neg_hyps) is not None:
+                        eb_val, eb_obs = _bv64_checked_expr(prep(rt), env)
+                        err_eb = _verify_safety_obs(neg_hyps, eb_obs, reg_desc, instr.reg)
+                        if err_eb is not None: return [], err_eb, inv_consumed_by_loop
+                        exit_paths.append((dict(env), neg_hyps, eb_val))
+                env2 = dict(env); env2[instr.reg] = z3.BitVecVal(1, 64); new_paths.append((env2, hyps + [c_bool]))
             elif op == "CONST":
-                env2 = dict(env)
-                try: env2[instr.reg] = sp.Integer(int(prep(args)))
-                except ValueError: env2[instr.reg] = sp.Symbol(f"_const_{instr.reg.lstrip('%')}", integer=True)
-                new_paths.append((env2, assum))
-            elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB"):
+                env2 = dict(env); p_a = prep(args)
+                if p_a.startswith('"') and p_a.endswith('"'): sval = p_a[1:-1]; env2[f"__str_{instr.reg}"] = sval; env2[instr.reg] = z3.BitVecVal(len(sval.encode("utf-8")), 64)
+                else:
+                    bv_c, c_obs = _bv64_checked_expr(p_a, env)
+                    err_r = _verify_safety_obs(hyps, c_obs, reg_desc, instr.reg)
+                    if err_r is not None: return [], err_r, inv_consumed_by_loop
+                    env2[instr.reg] = bv_c
+                new_paths.append((env2, hyps))
+            elif op == "VAL":
+                bv_v, v_obs = _bv64_checked_expr(prep(args), env)
+                err_r = _verify_safety_obs(hyps, v_obs, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                env2 = dict(env); env2[instr.reg] = bv_v; new_paths.append((env2, hyps))
+            elif op in ("ADD", "SUB", "MUL", "DADD", "DSUB", "STATE_DELTA"):
                 toks = [t.strip() for t in args.strip("[]").split(",")]
-                if len(toks) != 2: raise SMTUnknownError(f"Malformed {op} arity")
-                a, b = _sym_parse(prep(toks[0]), env), _sym_parse(prep(toks[1]), env)
-                env2 = dict(env)
-                env2[instr.reg] = (a + b) if op in ("ADD", "DADD") else ((a - b) if op in ("SUB", "DSUB") else (a * b))
-                new_paths.append((env2, assum))
+                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
+                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                if op in ("ADD", "DADD", "STATE_DELTA"): ok_op = z3.And(z3.BVAddNoOverflow(a, b, True), z3.BVAddNoUnderflow(a, b)); res_bv = a + b
+                elif op in ("SUB", "DSUB"): ok_op = z3.And(z3.BVSubNoOverflow(a, b), z3.BVSubNoUnderflow(a, b, True)); res_bv = a - b
+                else: ok_op = z3.And(z3.BVMulNoOverflow(a, b, True), z3.BVMulNoUnderflow(a, b)); res_bv = a * b
+                hit = prover.check_sat(hyps, z3.Not(ok_op))
+                if hit is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"Int64 {op} overflow reachable (trap 1005)", reg_desc, hit[0], instr.reg), inv_consumed_by_loop
+                env2 = dict(env); env2[instr.reg] = res_bv; new_paths.append((env2, hyps))
+            elif op == "DIV":
+                toks = [t.strip() for t in args.strip("[]").split(",")]
+                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
+                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                hit_d0 = prover.check_sat(hyps, b == z3.BitVecVal(0, 64))
+                if hit_d0 is not None:
+                    cw = {k: hit_d0[0][k] for k in prover.int_vars if k in hit_d0[0]}
+                    return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_TOTAL_DIV_CHECK ({engine_name})\nVIOLATED: TotalFlow DIV safety -> ({toks[1]} != 0)\nAT_REG:   {reg_desc}\nWITNESS:  {cw}\nFAULT_SLICE: {compute_fault_slice(node, instr.reg)}\nPINNED_TEST: {auto_pin_witness_test(node, cw, 'DIV_BY_ZERO')}\nREPAIR_HOLE:\n  ?hole #guard_nonzero_{instr.reg.lstrip('%')}\n    IN:   [{toks[1]}: Int64]\n    MUST: GUARD ({toks[1]} != 0) ELSE RET Rejected(0)", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                hit_ov = prover.check_sat(hyps, z3.Not(z3.BVSDivNoOverflow(a, b)))
+                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", "Int64 DIV overflow (INT64_MIN / -1, trap 1005)", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
+                env2 = dict(env); env2[instr.reg] = a / b; new_paths.append((env2, hyps))
             elif op == "DMUL":
                 toks = [t.strip() for t in args.strip("[]").split(",")]
-                if len(toks) != 2: raise SMTUnknownError("Malformed DMUL arity")
-                a, b = _sym_parse(prep(toks[0]), env), _sym_parse(prep(toks[1]), env)
-                prod = sp.expand(a * b)
-                q_sym = sp.Symbol(f"_dmul_{instr.reg.lstrip('%')}", integer=True)
-                env2, assum2 = dict(env), list(assum); env2[instr.reg] = q_sym
-                # Exact Euclidean scaled division axiomatization in QF_LIA when prod is linear!
-                if prod.free_symbols and sp.Poly(prod, *sorted(prod.free_symbols, key=lambda s: s.name)).total_degree() > 1:
-                    raise SMTUnknownError(f"Non-linear DMUL product '{prod}'; use constant decimal factor or TIER: FUZZ_100K")
-                prod_nonneg = _check_sat_with_disjunctions(assum + [(prod, "<", sp.Integer(0))], int_vars) is None
-                if prod_nonneg:
-                    assum2.append((sp.Integer(dec_factor) * q_sym, "<=", prod))
-                    assum2.append((sp.Integer(dec_factor) * q_sym, ">=", prod - sp.Integer(dec_factor - 1)))
-                    assum2.append((q_sym, ">=", sp.Integer(0)))
-                else:
-                    assum2.append((sp.Integer(dec_factor) * q_sym, "<=", prod + sp.Integer(dec_factor - 1)))
-                    assum2.append((sp.Integer(dec_factor) * q_sym, ">=", prod - sp.Integer(dec_factor - 1)))
-                new_paths.append((env2, assum2))
-            elif op in ("DIV", "DDIV"):
+                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
+                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                prod128 = z3.SignExt(64, a) * z3.SignExt(64, b)
+                lo_prod = z3.BitVecVal(BV64_MIN_VAL * dec_factor - (dec_factor - 1), 128)
+                hi_prod = z3.BitVecVal(BV64_MAX_VAL * dec_factor + (dec_factor - 1), 128)
+                hit_ov = prover.check_sat(hyps, z3.Or(prod128 < lo_prod, prod128 > hi_prod))
+                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"Decimal<{dec_scale}> DMUL quotient overflows Int64", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
+                q64 = prover.fresh_bv64(f"dmul_{instr.reg.lstrip('%')}"); d128 = z3.BitVecVal(dec_factor, 128)
+                r128 = prod128 - z3.SignExt(64, q64) * d128
+                div_ax = z3.And(z3.Implies(prod128 >= 0, z3.And(r128 >= 0, r128 < d128)), z3.Implies(prod128 < 0, z3.And(r128 <= 0, r128 > -d128)))
+                env2 = dict(env); env2[instr.reg] = q64; new_paths.append((env2, hyps + [div_ax]))
+            elif op == "DDIV":
                 toks = [t.strip() for t in args.strip("[]").split(",")]
-                if len(toks) != 2: raise SMTUnknownError(f"Malformed {op} arity")
-                num, den = _sym_parse(prep(toks[0]), env), _sym_parse(prep(toks[1]), env)
-                if op == "DDIV":
-                    num = num * sp.Integer(dec_factor)
-                obligations_checked += 1
-                witness = _check_sat_with_disjunctions(assum + [(den, "==", sp.Integer(0))], int_vars)
-                if witness is not None:
-                    delta = (
-                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                        f"STAGE:    SMT_TOTAL_DIV_CHECK ({engine_name})\nVIOLATED: TotalFlow {op} safety -> ({toks[1]} != 0)\n"
-                        f"AT_REG:   {instr.reg} = {op} {args}\nWITNESS:  { {k: witness[k] for k in int_vars if k in witness} }\n"
-                        f"FAULT_SLICE: {compute_fault_slice(node, instr.reg)}\n"
-                        f"PINNED_TEST: {auto_pin_witness_test(node, {k: witness[k] for k in int_vars if k in witness}, 'DIV_BY_ZERO')}\n"
-                        f"REPAIR_HOLE:\n  ?hole #guard_nonzero_{instr.reg.lstrip('%')}\n    IN:   [{toks[1]}: Int64]\n"
-                        f"    MUST: GUARD ({toks[1]} != 0) ELSE RET Err.DivByZero"
+                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
+                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                hit_d0 = prover.check_sat(hyps, b == z3.BitVecVal(0, 64))
+                if hit_d0 is not None: return [], _fail_safety("SMT_TOTAL_DIV_CHECK", f"Decimal<{dec_scale}> DDIV by zero", reg_desc, hit_d0[0], instr.reg), inv_consumed_by_loop
+                num128 = z3.SignExt(64, a) * z3.BitVecVal(dec_factor, 128); b128 = z3.SignExt(64, b)
+                abs_b = z3.If(b128 >= 0, b128, -b128); b_sh63 = b128 << 63; min_b = -b_sh63; max_b = b_sh63 - b128
+                ov_pos = z3.And(b128 > 0, z3.Or(num128 < min_b - (b128 - 1), num128 > max_b + (b128 - 1)))
+                ov_neg = z3.And(b128 < 0, z3.Or(num128 > min_b + (abs_b - 1), num128 < max_b - (abs_b - 1)))
+                hit_ov = prover.check_sat(hyps, z3.Or(ov_pos, ov_neg))
+                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"Decimal<{dec_scale}> DDIV quotient overflows Int64", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
+                q64 = prover.fresh_bv64(f"ddiv_{instr.reg.lstrip('%')}"); q128_s = z3.SignExt(64, q64)
+                if z3.is_bv_value(b):
+                    r128 = num128 - q128_s * b128
+                    div_ax = z3.And(z3.Implies(num128 >= 0, z3.And(r128 >= 0, r128 < abs_b)), z3.Implies(num128 < 0, z3.And(r128 <= 0, r128 > -abs_b)))
+                else:
+                    div_ax = z3.And(
+                        z3.Implies(z3.And(num128 >= 0, b128 > 0), z3.And(q128_s >= 0, q128_s <= num128)),
+                        z3.Implies(z3.And(num128 <= 0, b128 < 0), z3.And(q128_s >= 0, q128_s <= -num128)),
+                        z3.Implies(z3.And(num128 >= 0, b128 < 0), z3.And(q128_s <= 0, q128_s >= -num128)),
+                        z3.Implies(z3.And(num128 <= 0, b128 > 0), z3.And(q128_s <= 0, q128_s >= num128)),
                     )
-                    return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum, (den, "==", sp.Integer(0)))), inv_consumed_by_loop
-                q_sym = sp.Symbol(f"_div_{instr.reg.lstrip('%')}", integer=True)
-                env2, assum2 = dict(env), list(assum); env2[instr.reg] = q_sym
-                num_nonneg = _check_sat_with_disjunctions(assum + [(num, "<", sp.Integer(0))], int_vars) is None
-                den_pos = _check_sat_with_disjunctions(assum + [(den, "<=", sp.Integer(0))], int_vars) is None
-                if num_nonneg and den_pos:
-                    assum2.extend([(q_sym, ">=", sp.Integer(0)), (q_sym, "<=", num)])
-                    if den.is_Integer and int(den) > 0:
-                        k_val = int(den)
-                        assum2.append((sp.Integer(k_val) * q_sym, "<=", num))
-                        assum2.append((sp.Integer(k_val) * q_sym, ">=", num - sp.Integer(k_val - 1)))
-                new_paths.append((env2, assum2))
+                env2 = dict(env); env2[instr.reg] = q64; new_paths.append((env2, hyps + [div_ax]))
+            elif op in ("EQ", "LT", "GT"):
+                toks = [t.strip() for t in args.strip("[]").split(",")]
+                a, oa = _bv64_checked_expr(prep(toks[0]), env); b, ob = _bv64_checked_expr(prep(toks[1]), env)
+                err_r = _verify_safety_obs(hyps, oa + ob, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                env2 = dict(env); env2[instr.reg] = z3.If((a == b) if op == "EQ" else ((a < b) if op == "LT" else (a > b)), z3.BitVecVal(1, 64), z3.BitVecVal(0, 64)); new_paths.append((env2, hyps))
+            elif op == "BV_TO_INT":
+                a, oa = _bv64_checked_expr(prep(args.strip("[]").strip()), env)
+                err_r = _verify_safety_obs(hyps, oa, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                env2 = dict(env); env2[instr.reg] = a; new_paths.append((env2, hyps))
+            elif op == "INT_TO_DEC":
+                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]; sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
+                a, oa = _bv64_checked_expr(parts_d[0], env)
+                err_r = _verify_safety_obs(hyps, oa, reg_desc, instr.reg)
+                if err_r is not None: return [], err_r, inv_consumed_by_loop
+                scaled128 = z3.SignExt(64, a) * z3.BitVecVal(10 ** sc_d, 128)
+                hit_ov = prover.check_sat(hyps, z3.Or(scaled128 < BV128_I64_MIN, scaled128 > BV128_I64_MAX))
+                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", f"INT_TO_DEC scale {sc_d} overflows Int64", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
+                env2 = dict(env); env2[instr.reg] = z3.Extract(63, 0, scaled128); new_paths.append((env2, hyps))
             elif op == "LOOP":
                 lp = parse_loop_args(args)
-                fuel_max = parse_steps_budget(node.budget)
-                if lp is None or fuel_max is None or fuel_max < 1:
-                    raise SMTUnknownError("LOOP missing valid BUDGET: [Steps<=N]")
+                if lp is None or fuel_max is None or fuel_max < 1: raise SMTUnknownError("LOOP missing valid BUDGET: [Steps<=N]")
                 state_names = [k for k, _ in lp.inits]
-                cond_pi = _parse_ineq(prep(lp.cond))
-                if cond_pi is None:
-                    raise SMTUnknownError(f"LOOP WHILE condition must be relational: '{lp.cond}'")
-
-                # Check if SPEC.INV references loop state variables -> Inductive Invariant Proof!
-                inv_clauses_for_loop = [c for c in node.spec.inv if any(re.search(rf"\b{re.escape(sn)}\b", c) for sn in state_names)]
-                if inv_clauses_for_loop:
-                    inv_consumed_by_loop = True
-                    # 1) Base Case: PRE/assum => INV(init_state)
-                    init_env = dict(env)
+                inv_for_loop = [c for c in node.spec.inv if any(re.search(rf"\b{re.escape(sn)}\b", c) for sn in state_names)]
+                if fuel_max > 32 and (not inv_for_loop or not node.spec.decreases):
+                    return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_DECREASES_REQUIRED ({engine_name})\nVIOLATED: LOOP with BUDGET Steps<={fuel_max} > 32 requires INV: and DECREASES:", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                if inv_for_loop and (node.spec.decreases or fuel_max > 32):
+                    inv_consumed_by_loop = True; init_env = dict(env)
                     for sn, sinit in lp.inits:
-                        init_env[sn] = _sym_parse(prep(sinit), env)
-                    for ic, inv_raw in enumerate(inv_clauses_for_loop):
-                        for atom in _split_top_level(prep(inv_raw), "AND"):
-                            pi = _parse_ineq(atom)
-                            if not pi: raise SMTUnknownError(f"Unparseable LOOP INV '{atom}'")
-                            obligations_checked += 1
-                            for nl, nop, nr in _negate_ineq(_sym_parse(pi[0], init_env), pi[1], _sym_parse(pi[2], init_env)):
-                                w = _check_sat_with_disjunctions(assum + [(nl, nop, nr)], int_vars)
-                                if w is not None:
-                                    delta = (
-                                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                                        f"STAGE:    SMT_LOOP_INV_BASE_CHECK ({engine_name})\n"
-                                        f"VIOLATED: Loop INV[{ic}] base case fails -> ({atom})\n"
-                                        f"WITNESS:  { {k: w[k] for k in int_vars if k in w} }"
-                                    )
-                                    return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum, (nl, nop, nr))), True
-
-                    # 2) Inductive Step: assum AND INV(V) AND WHILE(V) => INV(step(V))
-                    sym_vars = {sn: sp.Symbol(f"_lp_{instr.reg.lstrip('%')}_{sn}", integer=True) for sn in state_names}
-                    loop_env = {**env, **sym_vars}
-                    inv_assums: List[Tuple[sp.Expr, str, sp.Expr]] = []
-                    for inv_raw in inv_clauses_for_loop:
-                        inv_assums.extend(_parse_conj_ineqs(prep(inv_raw), loop_env))
-                    cond_assum = [(_sym_parse(cond_pi[0], loop_env), cond_pi[1], _sym_parse(cond_pi[2], loop_env))]
-                    step_env = dict(loop_env)
+                        ibv, iobs = _bv64_checked_expr(prep(sinit), env)
+                        err_i = _verify_safety_obs(hyps, iobs, reg_desc, instr.reg)
+                        if err_i is not None: return [], err_i, True
+                        init_env[sn] = ibv
+                    for ic, inv_raw in enumerate(inv_for_loop):
+                        hit_b = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(prep(inv_raw), init_env)))
+                        if hit_b is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_INV_BASE_CHECK\nWITNESS:  {hit_b[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), True
+                    dec_expr_s = prep(node.spec.decreases[0]); d_init = _bv128_spec_term(dec_expr_s, init_env)
+                    c_init, c_init_obs = _bv64_checked_bool(prep(lp.cond), init_env)
+                    err_ci = _verify_safety_obs(hyps, c_init_obs, reg_desc, instr.reg)
+                    if err_ci is not None: return [], err_ci, True
+                    hit_db = prover.check_sat(hyps + [c_init], z3.Or(d_init < z3.BitVecVal(0, 128), d_init > z3.BitVecVal(fuel_max, 128)))
+                    if hit_db is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_DECREASES_BOUND_CHECK\nWITNESS:  {hit_db[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), True
+                    sym_state = {sn: prover.fresh_bv64(f"lp_{sn}") for sn in state_names}; loop_env = {**env, **sym_state}
+                    inv_hyps = [_bv128_spec_bool(prep(ir), loop_env) for ir in inv_for_loop]
+                    cond_b, cond_obs = _bv64_checked_bool(prep(lp.cond), loop_env)
+                    err_co = _verify_safety_obs(hyps + inv_hyps, cond_obs, reg_desc, instr.reg)
+                    if err_co is not None: return [], err_co, True
+                    step_hyps = hyps + inv_hyps + [cond_b]; step_env = dict(loop_env)
                     for sn, snext in lp.steps:
-                        step_env[sn] = _sym_parse(prep(snext), loop_env)
-                    all_vnames = list(int_vars) + [s.name for s in sym_vars.values()]
-                    for ic, inv_raw in enumerate(inv_clauses_for_loop):
-                        for atom in _split_top_level(prep(inv_raw), "AND"):
-                            pi = _parse_ineq(atom)
-                            obligations_checked += 1
-                            for nl, nop, nr in _negate_ineq(_sym_parse(pi[0], step_env), pi[1], _sym_parse(pi[2], step_env)):
-                                w = _check_sat_with_disjunctions(assum + inv_assums + cond_assum + [(nl, nop, nr)], all_vnames)
-                                if w is not None:
-                                    cw = {k: w[k] for k in int_vars if k in w}
-                                    for sn, ss in sym_vars.items():
-                                        if ss.name in w: cw[sn] = w[ss.name]
-                                    delta = (
-                                        f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                                        f"STAGE:    SMT_LOOP_INV_STEP_CHECK ({engine_name})\n"
-                                        f"VIOLATED: Loop INV[{ic}] not preserved by STEP -> ({atom})\n"
-                                        f"WITNESS:  {cw}"
-                                    )
-                                    return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum + inv_assums + cond_assum, (nl, nop, nr))), True
-
-                    # 3) Exit State (guaranteed reachable within <= Steps fuel): INV(V) AND NOT WHILE(V)
-                    exit_negs = _negate_ineq(_sym_parse(cond_pi[0], loop_env), cond_pi[1], _sym_parse(cond_pi[2], loop_env))
-                    y_sym = _sym_parse(prep(lp.yield_expr), loop_env)
-                    for ex_ineq in exit_negs:
-                        env2 = dict(env); env2[instr.reg] = y_sym
-                        new_paths.append((env2, assum + inv_assums + [ex_ineq]))
+                        nbv, nobs = _bv64_checked_expr(prep(snext), loop_env)
+                        err_no = _verify_safety_obs(step_hyps, nobs, reg_desc, instr.reg)
+                        if err_no is not None: return [], err_no, True
+                        step_env[sn] = nbv
+                    for ic, inv_raw in enumerate(inv_for_loop):
+                        hit_s = prover.check_sat(step_hyps, z3.Not(_bv128_spec_bool(prep(inv_raw), step_env)), extra_vars=sym_state)
+                        if hit_s is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_INV_STEP_CHECK\nWITNESS:  {hit_s[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), True
+                    d_cur = _bv128_spec_term(dec_expr_s, loop_env); d_nxt = _bv128_spec_term(dec_expr_s, step_env)
+                    hit_dec = prover.check_sat(step_hyps, z3.Not(z3.And(d_cur > z3.BitVecVal(0, 128), d_nxt >= z3.BitVecVal(0, 128), d_nxt < d_cur)), extra_vars=sym_state)
+                    if hit_dec is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_DECREASES_STEP_CHECK\nWITNESS:  {hit_dec[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), True
+                    exit_hyps = hyps + inv_hyps + [z3.Not(cond_b)]
+                    ybv, yobs = _bv64_checked_expr(prep(lp.yield_expr), loop_env)
+                    err_yo = _verify_safety_obs(exit_hyps, yobs, reg_desc, instr.reg)
+                    if err_yo is not None: return [], err_yo, True
+                    env2 = dict(env); env2[instr.reg] = ybv; new_paths.append((env2, exit_hyps))
                 else:
-                    # Bounded Exact Symbolic Unrolling up to fuel_max (proving termination & POST on every exit!)
-                    if fuel_max > 64:
-                        raise SMTUnknownError(f"LOOP with Steps<={fuel_max} > 64 requires an explicit loop INV: clause for inductive SMT proof")
-                    cur_state = {sn: _sym_parse(prep(sinit), env) for sn, sinit in lp.inits}
-                    cur_assum = list(assum)
-                    unroll_exits = []
+                    if inv_for_loop: inv_consumed_by_loop = True
+                    cur_state = {}
+                    for sn, sinit in lp.inits:
+                        ibv, iobs = _bv64_checked_expr(prep(sinit), env)
+                        err_i = _verify_safety_obs(hyps, iobs, reg_desc, instr.reg)
+                        if err_i is not None: return [], err_i, inv_consumed_by_loop
+                        cur_state[sn] = ibv
+                    cur_hyps = list(hyps)
                     for step_i in range(fuel_max + 1):
                         le = {**env, **cur_state}
-                        cl, cop, cr = _sym_parse(cond_pi[0], le), cond_pi[1], _sym_parse(cond_pi[2], le)
-                        # Branch 1: exit here (NOT cond)
-                        for ex_ineq in _negate_ineq(cl, cop, cr):
-                            if _check_sat_with_disjunctions(cur_assum + [ex_ineq], int_vars) is not None:
-                                env_ex = dict(env); env_ex[instr.reg] = _sym_parse(prep(lp.yield_expr), le)
-                                unroll_exits.append((env_ex, cur_assum + [ex_ineq]))
-                        # Branch 2: continue (cond holds)
-                        w_cont = _check_sat_with_disjunctions(cur_assum + [(cl, cop, cr)], int_vars)
-                        if w_cont is None:
-                            break  # Mathematically proved to terminate in <= step_i steps!
+                        for ic, inv_raw in enumerate(inv_for_loop):
+                            hit_ui = prover.check_sat(cur_hyps, z3.Not(_bv128_spec_bool(prep(inv_raw), le)))
+                            if hit_ui is not None:
+                                return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_INV_UNROLL_CHECK\nWITNESS:  {hit_ui[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), True
+                        cb, cobs = _bv64_checked_bool(prep(lp.cond), le)
+                        err_c = _verify_safety_obs(cur_hyps, cobs, reg_desc, instr.reg)
+                        if err_c is not None: return [], err_c, inv_consumed_by_loop
+                        ex_hyps = cur_hyps + [z3.Not(cb)]
+                        if prover.check_sat(ex_hyps) is not None:
+                            ybv, yobs = _bv64_checked_expr(prep(lp.yield_expr), le)
+                            err_y = _verify_safety_obs(ex_hyps, yobs, reg_desc, instr.reg)
+                            if err_y is not None: return [], err_y, inv_consumed_by_loop
+                            env_ex = dict(env); env_ex[instr.reg] = ybv; new_paths.append((env_ex, ex_hyps))
+                        cont_hyps = cur_hyps + [cb]; hit_cont = prover.check_sat(cont_hyps)
+                        if hit_cont is None: break
                         if step_i == fuel_max:
-                            # Fuel exhausted while WHILE condition STILL holds!
-                            delta = (
-                                f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                                f"STAGE:    SMT_LOOP_FUEL_EXHAUSTION_CHECK ({engine_name})\n"
-                                f"VIOLATED: LOOP can exceed BUDGET [Steps<={fuel_max}] (still active at step {fuel_max})\n"
-                                f"WITNESS:  { {k: w_cont[k] for k in int_vars if k in w_cont} }\n"
-                                f"FIX_HINT: Tighten PRE: bounds or increase BUDGET: [Steps<=N]"
-                            )
-                            return [], int_vars, obligations_checked + 1, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked + 1, delta, export_smtlib2(node, type_map, cur_assum + [(cl, cop, cr)])), False
-                        cur_assum = cur_assum + [(cl, cop, cr)]
-                        cur_state = {sn: _sym_parse(prep(snext), le) for sn, snext in lp.steps}
-                    new_paths.extend(unroll_exits)
-            elif op == "VAL":
-                p_args = prep(args)
-                m_max = re.fullmatch(r"max\(([^,]+),([^)]+)\)", p_args.replace(" ", ""))
-                m_min = re.fullmatch(r"min\(([^,]+),([^)]+)\)", p_args.replace(" ", ""))
-                if m_max:
-                    e1, e2 = _sym_parse(m_max.group(1), env), _sym_parse(m_max.group(2), env)
-                    ea, eb = dict(env), dict(env); ea[instr.reg], eb[instr.reg] = e1, e2
-                    new_paths.extend([(ea, assum + [(e1, ">=", e2)]), (eb, assum + [(e2, ">=", e1)])])
-                elif m_min:
-                    e1, e2 = _sym_parse(m_min.group(1), env), _sym_parse(m_min.group(2), env)
-                    ea, eb = dict(env), dict(env); ea[instr.reg], eb[instr.reg] = e1, e2
-                    new_paths.extend([(ea, assum + [(e1, "<=", e2)]), (eb, assum + [(e2, "<=", e1)])])
-                else:
-                    env2 = dict(env); env2[instr.reg] = _sym_parse(p_args, env); new_paths.append((env2, assum))
+                            cw = {k: hit_cont[0][k] for k in prover.int_vars if k in hit_cont[0]}
+                            return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_LOOP_FUEL_EXHAUSTION_CHECK ({engine_name})\nVIOLATED: LOOP can exceed BUDGET [Steps<={fuel_max}]\nWITNESS:  {cw}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                        nxt_state = {}
+                        for sn, snext in lp.steps:
+                            nbv, nobs = _bv64_checked_expr(prep(snext), le)
+                            err_n = _verify_safety_obs(cont_hyps, nobs, reg_desc, instr.reg)
+                            if err_n is not None: return [], err_n, inv_consumed_by_loop
+                            nxt_state[sn] = nbv
+                        cur_state = nxt_state; cur_hyps = cont_hyps
             elif op == "CONSTRUCT":
-                # HIGHER_ORDER_SMT_P13
                 m_u = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)(?:\((.*)\))?$", args)
-                m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args)
-                env2 = dict(env)
+                m_rec = re.match(r"^(#[A-Za-z_][A-Za-z0-9_]*)\s*\[(.*)\]$", args); env2 = dict(env)
                 if m_u:
-                    pay = _sym_parse(m_u.group(3), env) if (m_u.group(3) and m_u.group(3).strip()) else sp.Integer(0)
+                    if m_u.group(3) and m_u.group(3).strip():
+                        pay, pobs = _bv64_checked_expr(prep(m_u.group(3)), env)
+                        err_p = _verify_safety_obs(hyps, pobs, reg_desc, instr.reg)
+                        if err_p is not None: return [], err_p, inv_consumed_by_loop
+                    else: pay = z3.BitVecVal(0, 64)
                     env2[f"__union_{instr.reg}"] = (m_u.group(2), pay); env2[instr.reg] = pay
                 elif m_rec:
                     rmap = {}
@@ -913,533 +971,473 @@
                             if f"__rec_{fv}" in env: rmap[fk] = env[f"__rec_{fv}"]
                             elif fv.startswith('"') and fv.endswith('"'): rmap[fk] = ("__STR__", fv[1:-1])
                             else:
-                                try: rmap[fk] = _sym_parse(fv, env)
-                                except SMTUnknownError: rmap[fk] = sp.Symbol(f"_fld_{instr.reg.lstrip('%')}_{fk}", integer=True)
+                                try:
+                                    fbv, fobs = _bv64_checked_expr(prep(fv), env)
+                                    err_f = _verify_safety_obs(hyps, fobs, reg_desc, instr.reg)
+                                    if err_f is not None: return [], err_f, inv_consumed_by_loop
+                                    rmap[fk] = fbv
+                                except SMTUnknownError: rmap[fk] = prover.fresh_bv64(f"fld_{fk}")
                     env2[f"__rec_{instr.reg}"] = rmap
-                    def _first_sym(d):
-                        for _v in d.values():
-                            if isinstance(_v, dict):
-                                _r = _first_sym(_v)
-                                if _r is not None: return _r
-                            elif isinstance(_v, sp.Expr):
-                                return _v
-                        return None
-                    env2[instr.reg] = _first_sym(rmap) or sp.Symbol(f"_rec_{instr.reg.lstrip('%')}", integer=True)
+                    env2[instr.reg] = next((v for v in rmap.values() if isinstance(v, z3.BitVecRef)), prover.fresh_bv64("rec"))
                 elif args.startswith("Map["):
-                    inner = args[args.find("[") + 1 : args.rfind("]")]
-                    md = {}
+                    inner = args[args.find("[") + 1 : args.rfind("]")]; md = {}
                     for kv in inner.split(","):
                         if ":" in kv:
-                            mk, mv = kv.split(":", 1)
-                            md[mk.strip()] = _sym_parse(mv.strip(), env)
-                    env2[f"__map_{instr.reg}"] = md
-                    env2[instr.reg] = sp.Integer(len(md))
+                            mk, mv = kv.split(":", 1); vbv, vobs = _bv64_checked_expr(prep(mv.strip()), env)
+                            err_m = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
+                            if err_m is not None: return [], err_m, inv_consumed_by_loop
+                            md[mk.strip()] = vbv
+                    env2[f"__map_{instr.reg}"] = md; env2[instr.reg] = z3.BitVecVal(len(md), 64)
                 elif not args.startswith("Fill"):
-                    inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args
-                    env2[f"__slice_{instr.reg}"] = [_sym_parse(e.strip(), env) for e in inner.split(",") if e.strip()]
-                new_paths.append((env2, assum))
+                    inner = args[args.find("[") + 1 : args.rfind("]")] if "[" in args else args; sl_items = []
+                    for e_it in inner.split(","):
+                        if e_it.strip():
+                            ebv, eobs = _bv64_checked_expr(prep(e_it.strip()), env)
+                            err_e = _verify_safety_obs(hyps, eobs, reg_desc, instr.reg)
+                            if err_e is not None: return [], err_e, inv_consumed_by_loop
+                            sl_items.append(ebv)
+                    env2[f"__slice_{instr.reg}"] = sl_items; env2[instr.reg] = z3.BitVecVal(len(sl_items), 64)
+                else: env2[instr.reg] = prover.fresh_bv64("fill")
+                new_paths.append((env2, hyps))
             elif op == "PROJECT":
-                toks = [t.strip() for t in args.strip("[]").split(",")]
-                env2 = dict(env); rec, sl = env.get(f"__rec_{toks[0]}"), env.get(f"__slice_{toks[0]}")
+                toks = [t.strip() for t in args.strip("[]").split(",")]; env2 = dict(env)
+                rec, sl = env.get(f"__rec_{toks[0]}"), env.get(f"__slice_{toks[0]}")
                 if isinstance(rec, dict) and toks[1] in rec:
                     val_f = rec[toks[1]]
-                    if isinstance(val_f, dict):
-                        env2[f"__rec_{instr.reg}"] = val_f
-                        env2[instr.reg] = sp.Symbol(f"_rec_{instr.reg.lstrip('%')}", integer=True)
-                    elif isinstance(val_f, tuple) and val_f[0] == "__STR__":
-                        env2[f"__str_{instr.reg}"] = val_f[1]
-                        env2[instr.reg] = sp.Integer(len(val_f[1].encode("utf-8")))
-                    else:
-                        env2[instr.reg] = val_f
+                    if isinstance(val_f, dict): env2[f"__rec_{instr.reg}"] = val_f; env2[instr.reg] = next((v for v in val_f.values() if isinstance(v, z3.BitVecRef)), prover.fresh_bv64("rec"))
+                    elif isinstance(val_f, tuple) and val_f[0] == "__STR__": env2[f"__str_{instr.reg}"] = val_f[1]; env2[instr.reg] = z3.BitVecVal(len(val_f[1].encode("utf-8")), 64)
+                    else: env2[instr.reg] = val_f
                 elif isinstance(sl, list) and toks[1].isdigit() and int(toks[1]) < len(sl): env2[instr.reg] = sl[int(toks[1])]
-                else: env2[instr.reg] = sp.Symbol(f"_opaque_{instr.reg.lstrip('%')}", integer=True)
-                new_paths.append((env2, assum))
+                else: env2[instr.reg] = prover.fresh_bv64("proj")
+                new_paths.append((env2, hyps))
             elif op == "MATCH":
                 tgt_r, arms = parse_match_arms(args); u_val = env.get(f"__union_{tgt_r}")
                 if isinstance(u_val, tuple) and arms:
-                    vtag, vpay = u_val; env2 = dict(env); matched = False
-                    added_mp = False
+                    vtag, vpay = u_val; matched = False
                     for pat, bv, aexpr in arms:
                         if pat == vtag or pat == "_":
                             le = dict(env)
                             if bv: le[bv] = vpay
-                            mm_max = re.fullmatch(r"max\(([^,]+),([^)]+)\)", aexpr.replace(" ", ""))
-                            mm_min = re.fullmatch(r"min\(([^,]+),([^)]+)\)", aexpr.replace(" ", ""))
-                            if mm_max:
-                                e1, e2 = _sym_parse(mm_max.group(1), le), _sym_parse(mm_max.group(2), le)
-                                ea, eb = dict(env), dict(env); ea[instr.reg], eb[instr.reg] = e1, e2
-                                new_paths.extend([(ea, assum + [(e1, ">=", e2)]), (eb, assum + [(e2, ">=", e1)])])
-                                added_mp = True
-                            elif mm_min:
-                                e1, e2 = _sym_parse(mm_min.group(1), le), _sym_parse(mm_min.group(2), le)
-                                ea, eb = dict(env), dict(env); ea[instr.reg], eb[instr.reg] = e1, e2
-                                new_paths.extend([(ea, assum + [(e1, "<=", e2)]), (eb, assum + [(e2, "<=", e1)])])
-                                added_mp = True
-                            else:
-                                env2[instr.reg] = _sym_parse(aexpr, le)
-                            matched = True; break
-                    if not added_mp:
-                        if not matched: env2[instr.reg] = sp.Symbol(f"_match_{instr.reg.lstrip('%')}", integer=True)
-                        new_paths.append((env2, assum))
+                            abv, aobs = _bv64_checked_expr(prep(aexpr), le)
+                            err_a = _verify_safety_obs(hyps, aobs, reg_desc, instr.reg)
+                            if err_a is not None: return [], err_a, inv_consumed_by_loop
+                            env2 = dict(env); env2[instr.reg] = abv; new_paths.append((env2, hyps)); matched = True; break
+                    if not matched: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("match"); new_paths.append((env2, hyps))
                 elif arms:
                     for pat, bv, aexpr in arms:
-                        env2 = dict(env)
-                        if bv: env2[bv] = sp.Symbol(f"_arm_{instr.reg.lstrip('%')}_{bv}", integer=True)
-                        env2[instr.reg] = _sym_parse(aexpr, env2); new_paths.append((env2, list(assum)))
-                else:
-                    env2 = dict(env); env2[instr.reg] = sp.Symbol(f"_match_{instr.reg.lstrip('%')}", integer=True); new_paths.append((env2, assum))
-            elif op == "SPAWN" and args.split()[0].startswith("#"):
+                        le = dict(env)
+                        if bv: le[bv] = prover.fresh_bv64(f"arm_{bv}")
+                        abv, aobs = _bv64_checked_expr(prep(aexpr), le)
+                        err_a = _verify_safety_obs(hyps, aobs, reg_desc, instr.reg)
+                        if err_a is not None: return [], err_a, inv_consumed_by_loop
+                        env2 = dict(env); env2[instr.reg] = abv; new_paths.append((env2, list(hyps)))
+                else: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("match"); new_paths.append((env2, hyps))
+            elif op in ("HOLE", "CALL", "SPAWN") and args.split()[0].startswith("#"):
                 parts_c = args.split(None, 1); c_name = parts_c[0].strip()
                 raw_args = parts_c[1].strip() if len(parts_c) > 1 else "[]"
                 inner_c = raw_args[raw_args.find("[") + 1 : raw_args.rfind("]")] if "[" in raw_args else raw_args
-                call_exprs = [_sym_parse(prep(x.strip()), env) for x in inner_c.split(",") if x.strip()]
-                t_sym = sp.Symbol(f"_task_{instr.reg.lstrip('%')}", integer=True)
-                env2, assum2 = dict(env), list(assum); env2[instr.reg] = t_sym
-                callee = node_map.get(c_name)
+                call_exprs = []
+                for x in inner_c.split(","):
+                    if x.strip():
+                        cbv, cobs = _bv64_checked_expr(prep(x.strip()), env)
+                        err_c = _verify_safety_obs(hyps, cobs, reg_desc, instr.reg)
+                        if err_c is not None: return [], err_c, inv_consumed_by_loop
+                        call_exprs.append(cbv)
+                c_sym = prover.fresh_bv64(f"{op.lower()}_{instr.reg.lstrip('%')}")
+                env2 = dict(env); hyps2 = list(hyps); env2[instr.reg] = c_sym
+                callee = hole_map.get(c_name) if op == "HOLE" else node_map.get(c_name)
                 if callee is not None:
-                    c_env = {hp: call_exprs[i] for i, (hp, _) in enumerate(callee.inputs) if i < len(call_exprs)}
+                    if callee.proof_tier != "SMT_PROVED" or (op != "HOLE" and c_name != node.name and proved_nodes is not None and c_name not in proved_nodes):
+                        return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_ASSUME_GUARANTEE_TIER_CHECK ({engine_name})\nVIOLATED: Cannot assume contract of unproved/weaker-tier callee {c_name}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                    scalar_c_params = [(hp, ht) for hp, ht in callee.inputs if not ht.startswith("@cap#") and "Str" not in ht]
+                    c_env = {hp: call_exprs[i] for i, (hp, _) in enumerate(scalar_c_params) if i < len(call_exprs)}
                     c_pres = list(callee.spec.pre)
                     for hp, ht in callee.inputs:
                         hbt = ht.split("<", 1)[0].strip()
                         if hbt in type_map: c_pres.extend(re.sub(r"\bself\b", hp, r) for r in type_map[hbt].rules)
                     c_dec_sc = get_node_decimal_scale(callee) if effective_domain(callee, profile) == "@finance" else 0
                     c_prep = (lambda e, _s=c_dec_sc: rewrite_decimal_literals_to_scaled_ints(e, _s)) if c_dec_sc > 0 else prep
+                    stg_pre = "SMT_SPAWN_PRE_CHECK" if op == "SPAWN" else ("SMT_HOLE_PRE_CHECK" if op == "HOLE" else "SMT_NODE_CALL_PRE_CHECK")
                     for h_pre in c_pres:
-                        for atom in _split_top_level(c_prep(h_pre), "AND"):
-                            parsed = _parse_ineq(atom)
-                            if parsed:
-                                obligations_checked += 1
-                                for nl, no, nr in _negate_ineq(_sym_parse(parsed[0], c_env), parsed[1], _sym_parse(parsed[2], c_env)):
-                                    w = _check_sat_with_disjunctions(assum + [(nl, no, nr)], int_vars)
-                                    if w is not None:
-                                        delta = f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_SPAWN_PRE_CHECK ({engine_name})\nVIOLATED: SPAWN of {c_name} violates PRE -> ({atom})\nWITNESS:  { {k: w[k] for k in int_vars if k in w} }"
-                                        return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum, (nl, no, nr))), inv_consumed_by_loop
-                    t_posts: List[Tuple[sp.Expr, str, sp.Expr]] = []
-                    c_post_env = {**c_env, "OUT": t_sym}
-                    c_posts = list(callee.spec.post)
-                    c_obt = callee.out_type.split("<", 1)[0].strip()
+                        hit_pre = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(c_prep(h_pre), c_env)))
+                        if hit_pre is not None:
+                            return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    {stg_pre} ({engine_name})\nVIOLATED: {op} of {c_name} violates PRE -> ({h_pre})\nWITNESS:  {hit_pre[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                    if c_name == node.name and rec_rank_str is not None:
+                        r_caller = _bv128_spec_term(rec_rank_str, env); r_callee = _bv128_spec_term(rec_rank_str, c_env)
+                        hit_rd = prover.check_sat(hyps, z3.Not(z3.And(r_caller > z3.BitVecVal(0, 128), r_callee >= z3.BitVecVal(0, 128), r_callee < r_caller)))
+                        if hit_rd is not None:
+                            return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_RECURSION_DECREASES_CHECK\nWITNESS:  {hit_rd[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                    c_posts = list(callee.spec.post); c_obt = callee.out_type.split("<", 1)[0].strip()
                     if c_obt in type_map: c_posts.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[c_obt].rules)
-                    _cp_post = (lambda e, _s=(get_node_decimal_scale(callee) if effective_domain(callee, profile) == "@finance" else 0): rewrite_decimal_literals_to_scaled_ints(e, _s) if _s > 0 else prep(e))
+                    t_post_bools = []
                     for h_post in c_posts:
-                        out_v, prop_s = "OUT", _cp_post(h_post)
+                        out_v, prop_s = "OUT", c_prep(h_post)
                         if "=>" in prop_s:
-                            lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
+                            lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([A-Za-z_][A-Za-z0-9_]*)\)", lh)
                             if mb: out_v = mb.group(1)
                             prop_s = rh.strip()
-                        c_post_env[out_v] = t_sym
-                        for atom in _split_top_level(prop_s, "AND"):
-                            parsed = _parse_ineq(atom)
-                            if parsed: t_posts.append((_sym_parse(parsed[0], c_post_env), parsed[1], _sym_parse(parsed[2], c_post_env)))
-                    env2[f"__task_posts_{instr.reg}"] = t_posts
-                new_paths.append((env2, assum2))
+                        t_post_bools.append(_bv128_spec_bool(prop_s, {**c_env, "OUT": c_sym, out_v: c_sym}))
+                    if op == "SPAWN": env2[f"__task_posts_{instr.reg}"] = t_post_bools
+                    else: hyps2.extend(t_post_bools)
+                new_paths.append((env2, hyps2))
             elif op == "AWAIT":
-                t_ref = args.strip("[]").strip()
-                t_sym = env.get(t_ref, sp.Symbol(f"_await_{instr.reg.lstrip('%')}", integer=True))
-                t_posts = env.get(f"__task_posts_{t_ref}", [])
-                env2 = dict(env); env2[instr.reg] = t_sym
-                new_paths.append((env2, assum + list(t_posts)))
+                t_ref = args.strip("[]").strip(); env2 = dict(env); env2[instr.reg] = env.get(t_ref, prover.fresh_bv64("await"))
+                new_paths.append((env2, hyps + list(env.get(f"__task_posts_{t_ref}", []))))
             elif op == "CHAN_NEW":
-                cap_v = int(args.strip("[]").strip(), 0)
-                env2 = dict(env)
-                env2[f"__stream_{instr.reg}"] = (cap_v, [])
-                env2[instr.reg] = sp.Integer(cap_v)
-                new_paths.append((env2, assum))
+                cap_v = int(args.strip("[]").strip(), 0); env2 = dict(env); env2[f"__stream_{instr.reg}"] = (cap_v, []); env2[instr.reg] = z3.BitVecVal(cap_v, 64); new_paths.append((env2, hyps))
             elif op == "SEND":
-                toks = [t.strip() for t in args.strip("[]").split(",")]
-                ch_r, val_e = toks[0], _sym_parse(prep(toks[1]), env)
+                toks = [t.strip() for t in args.strip("[]").split(",")]; ch_r = toks[0]
+                val_e, vobs = _bv64_checked_expr(prep(toks[1]), env)
+                err_v = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
+                if err_v is not None: return [], err_v, inv_consumed_by_loop
                 st_info = env.get(f"__stream_{ch_r}")
                 if isinstance(st_info, tuple):
-                    cap_v, buf = st_info
-                    obligations_checked += 1
-                    if len(buf) >= cap_v:
-                        delta = (
-                            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                            f"STAGE:    SMT_STREAM_BACKPRESSURE_CHECK ({engine_name})\n"
-                            f"VIOLATED: SEND to {ch_r} overflows static stream capacity {cap_v} (queue full, backpressure trap)\n"
-                            f"AT_REG:   {instr.reg} = SEND {args}"
-                        )
-                        return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum)), inv_consumed_by_loop
-                    env2 = dict(env)
-                    buf2 = list(buf) + [val_e]
-                    env2[f"__stream_{ch_r}"] = (cap_v, buf2)
-                    env2[instr.reg] = sp.Integer(len(buf2))
-                    new_paths.append((env2, assum))
-                else:
-                    env2 = dict(env); env2[instr.reg] = sp.Symbol(f"_send_{instr.reg.lstrip('%')}", integer=True); new_paths.append((env2, assum))
+                    cap_v, buf = st_info; prover.obligations += 1
+                    if len(buf) >= cap_v: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_STREAM_BACKPRESSURE_CHECK\nVIOLATED: SEND to {ch_r} overflows {cap_v}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                    env2 = dict(env); buf2 = list(buf) + [val_e]; env2[f"__stream_{ch_r}"] = (cap_v, buf2); env2[instr.reg] = z3.BitVecVal(len(buf2), 64); new_paths.append((env2, hyps))
+                else: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("send"); new_paths.append((env2, hyps))
             elif op == "RECV":
-                ch_r = args.strip("[]").strip()
-                st_info = env.get(f"__stream_{ch_r}")
+                ch_r = args.strip("[]").strip(); st_info = env.get(f"__stream_{ch_r}")
                 if isinstance(st_info, tuple):
-                    cap_v, buf = st_info
-                    obligations_checked += 1
-                    if not buf:
-                        delta = (
-                            f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                            f"STAGE:    SMT_STREAM_EMPTY_CHECK ({engine_name})\n"
-                            f"VIOLATED: RECV from empty stream {ch_r}\nAT_REG:   {instr.reg} = RECV {args}"
-                        )
-                        return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum)), inv_consumed_by_loop
-                    env2 = dict(env)
-                    env2[f"__stream_{ch_r}"] = (cap_v, list(buf[1:]))
-                    env2[instr.reg] = buf[0]
-                    new_paths.append((env2, assum))
-                else:
-                    env2 = dict(env); env2[instr.reg] = sp.Symbol(f"_recv_{instr.reg.lstrip('%')}", integer=True); new_paths.append((env2, assum))
+                    cap_v, buf = st_info; prover.obligations += 1
+                    if not buf: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_STREAM_EMPTY_CHECK", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                    env2 = dict(env); env2[f"__stream_{ch_r}"] = (cap_v, list(buf[1:])); env2[instr.reg] = buf[0]; new_paths.append((env2, hyps))
+                else: env2 = dict(env); env2[instr.reg] = prover.fresh_bv64("recv"); new_paths.append((env2, hyps))
             elif op == "PERSIST_LOAD":
-                sl_s = args.strip("[]").strip()
-                pkey = f"__pslot_{sl_s}"
-                env2 = dict(env)
-                if pkey in env:
-                    env2[instr.reg] = env[pkey]
-                else:
-                    psym = sp.Symbol(f"_persist0_{re.sub(r'[^A-Za-z0-9_]', '_', sl_s)}", integer=True)
-                    env2[pkey] = psym
-                    env2[instr.reg] = psym
-                new_paths.append((env2, assum))
+                sl_s = args.strip("[]").strip(); pkey = f"__pslot_{sl_s}"; env2 = dict(env)
+                if pkey in env: env2[instr.reg] = env[pkey]
+                else: psym = prover.fresh_bv64("persist0"); env2[pkey] = psym; env2[instr.reg] = psym
+                new_paths.append((env2, hyps))
             elif op == "PERSIST_STORE":
                 toks = [t.strip() for t in args.strip("[]").split(",")]
-                val_e = _sym_parse(prep(toks[1]), env)
-                env2 = dict(env)
-                env2[f"__pslot_{toks[0]}"] = val_e
-                env2[instr.reg] = val_e
-                new_paths.append((env2, assum))
+                val_e, vobs = _bv64_checked_expr(prep(toks[1]), env)
+                err_v = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
+                if err_v is not None: return [], err_v, inv_consumed_by_loop
+                env2 = dict(env); env2[f"__pslot_{toks[0]}"] = val_e; env2[instr.reg] = val_e; new_paths.append((env2, hyps))
             elif op == "PERSIST_DELTA":
-                toks = [t.strip() for t in args.strip("[]").split(",")]
-                pkey = f"__pslot_{toks[0]}"
-                dv_e = _sym_parse(prep(toks[1]), env)
-                env2 = dict(env)
-                cur = env.get(pkey, sp.Symbol(f"_persist0_{re.sub(r'[^A-Za-z0-9_]', '_', toks[0])}", integer=True))
-                nxt = cur + dv_e
-                env2[pkey] = nxt
-                env2[instr.reg] = nxt
-                new_paths.append((env2, assum))
-            elif op in ("HOLE", "CALL") and args.split()[0].startswith("#"):
-                parts_c = args.split(None, 1); c_name = parts_c[0].strip()
-                raw_args = parts_c[1].strip() if len(parts_c) > 1 else "[]"
-                inner_c = raw_args[raw_args.find("[") + 1 : raw_args.rfind("]")] if "[" in raw_args else raw_args
-                call_exprs = [_sym_parse(prep(x.strip()), env) for x in inner_c.split(",") if x.strip()]
-                c_sym = sp.Symbol(f"_call_{instr.reg.lstrip('%')}", integer=True)
-                env2, assum2 = dict(env), list(assum); env2[instr.reg] = c_sym
-                callee = hole_map.get(c_name) if op == "HOLE" else node_map.get(c_name)
-                if callee is not None:
-                    c_env = {hp: call_exprs[i] for i, (hp, _) in enumerate(callee.inputs) if i < len(call_exprs)}
-                    c_pres = list(callee.spec.pre)
-                    for hp, ht in callee.inputs:
-                        hbt = ht.split("<", 1)[0].strip()
-                        if hbt in type_map: c_pres.extend(re.sub(r"\bself\b", hp, r) for r in type_map[hbt].rules)
-                    c_dec_sc = get_node_decimal_scale(callee) if effective_domain(callee, profile) == "@finance" else 0
-                    c_prep = (lambda e, _s=c_dec_sc: rewrite_decimal_literals_to_scaled_ints(e, _s)) if c_dec_sc > 0 else prep
-                    for h_pre in c_pres:
-                        for atom in _split_top_level(c_prep(h_pre), "AND"):
-                            parsed = _parse_ineq(atom)
-                            if parsed:
-                                obligations_checked += 1
-                                for nl, no, nr in _negate_ineq(_sym_parse(parsed[0], c_env), parsed[1], _sym_parse(parsed[2], c_env)):
-                                    w = _check_sat_with_disjunctions(assum + [(nl, no, nr)], int_vars)
-                                    if w is not None:
-                                        stg = "SMT_HOLE_PRE_CHECK" if op == "HOLE" else "SMT_NODE_CALL_PRE_CHECK"
-                                        delta = f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    {stg} ({engine_name})\nVIOLATED: Call to {c_name} violates PRE -> ({atom})\nWITNESS:  { {k: w[k] for k in int_vars if k in w} }"
-                                        return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum, (nl, no, nr))), inv_consumed_by_loop
-                    c_post_env = {**c_env, "OUT": c_sym}
-                    c_posts = list(callee.spec.post)
-                    c_obt = callee.out_type.split("<", 1)[0].strip()
-                    if c_obt in type_map: c_posts.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[c_obt].rules)
-                    _cp_post = (lambda e, _s=(get_node_decimal_scale(callee) if effective_domain(callee, profile) == "@finance" else 0): rewrite_decimal_literals_to_scaled_ints(e, _s) if _s > 0 else prep(e))
-                    for h_post in c_posts:
-                        out_v, prop_s = "OUT", _cp_post(h_post)
-                        if "=>" in prop_s:
-                            lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
-                            if mb: out_v = mb.group(1)
-                            prop_s = rh.strip()
-                        c_post_env[out_v] = c_sym
-                        for atom in _split_top_level(prop_s, "AND"):
-                            parsed = _parse_ineq(atom)
-                            if parsed: assum2.append((_sym_parse(parsed[0], c_post_env), parsed[1], _sym_parse(parsed[2], c_post_env)))
-                new_paths.append((env2, assum2))
-            elif op in ("EQ", "LT", "GT"):
-                env2 = dict(env)
-                bs = sp.Symbol(f"_cmp_{instr.reg.lstrip('%')}", integer=True)
-                env2[instr.reg] = bs
-                new_paths.append((env2, assum + [(bs, ">=", sp.Integer(0)), (bs, "<=", sp.Integer(1))]))
-            elif op == "STATE_DELTA":
-                toks = [t.strip() for t in args.strip("[]").split(",")]; env2 = dict(env)
-                if len(toks) == 2: env2[instr.reg] = _sym_parse(toks[0], env) + _sym_parse(toks[1], env)
-                new_paths.append((env2, assum))
+                toks = [t.strip() for t in args.strip("[]").split(",")]; pkey = f"__pslot_{toks[0]}"
+                dv_e, dobs = _bv64_checked_expr(prep(toks[1]), env)
+                err_d = _verify_safety_obs(hyps, dobs, reg_desc, instr.reg)
+                if err_d is not None: return [], err_d, inv_consumed_by_loop
+                cur = env.get(pkey, z3.BitVecVal(0, 64))
+                hit_ov = prover.check_sat(hyps, z3.Not(z3.And(z3.BVAddNoOverflow(cur, dv_e, True), z3.BVAddNoUnderflow(cur, dv_e))))
+                if hit_ov is not None: return [], _fail_safety("SMT_ARITH_OVERFLOW_CHECK", "PERSIST_DELTA Int64 overflow", reg_desc, hit_ov[0], instr.reg), inv_consumed_by_loop
+                nxt = cur + dv_e; env2 = dict(env); env2[pkey] = nxt; env2[instr.reg] = nxt; new_paths.append((env2, hyps))
             elif op == "UPDATE_LINEAR":
                 toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); mp = env.get(f"__map_{toks[0]}"); env2 = dict(env)
-                if isinstance(mp, dict) and len(toks) == 3:
-                    mp2 = dict(mp); mp2[toks[1]] = _sym_parse(toks[2], env); env2[f"__map_{instr.reg}"] = mp2; env2[instr.reg] = sp.Integer(len(mp2))
-                elif isinstance(sl, list) and toks[1].isdigit() and int(toks[1]) < len(sl):
-                    sl2 = list(sl); sl2[int(toks[1])] = _sym_parse(toks[2], env); env2[f"__slice_{instr.reg}"] = sl2
-                new_paths.append((env2, assum))
+                vbv, vobs = _bv64_checked_expr(prep(toks[2]), env)
+                err_v = _verify_safety_obs(hyps, vobs, reg_desc, instr.reg)
+                if err_v is not None: return [], err_v, inv_consumed_by_loop
+                if isinstance(mp, dict) and len(toks) == 3: mp2 = dict(mp); mp2[toks[1]] = vbv; env2[f"__map_{instr.reg}"] = mp2; env2[instr.reg] = z3.BitVecVal(len(mp2), 64)
+                elif isinstance(sl, list) and toks[1].isdigit() and int(toks[1]) < len(sl): sl2 = list(sl); sl2[int(toks[1])] = vbv; env2[f"__slice_{instr.reg}"] = sl2; env2[instr.reg] = z3.BitVecVal(len(sl2), 64)
+                else: env2[instr.reg] = prover.fresh_bv64("upd")
+                new_paths.append((env2, hyps))
             elif op in ("MAP", "PAR_MAP"):
-                toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); env2 = dict(env); assum2 = list(assum)
+                toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); env2 = dict(env); hyps2 = list(hyps)
                 if isinstance(sl, list):
                     if len(toks) >= 2 and toks[1].startswith("#") and toks[1] in node_map:
                         fn_nd = node_map[toks[1]]
-                        p_name = fn_nd.inputs[0][0]
-                        mapped = []
+                        if fn_nd.proof_tier != "SMT_PROVED" or (proved_nodes is not None and fn_nd.name not in proved_nodes):
+                            return [], _fail_safety("SMT_ASSUME_GUARANTEE_TIER_CHECK", f"{op} higher-order callee {fn_nd.name} is not PROVED", reg_desc, {}, instr.reg), inv_consumed_by_loop
+                        p_name = fn_nd.inputs[0][0]; mapped = []
                         for ei, el in enumerate(sl):
-                            # Assume-Guarantee: prove fn_nd PRE on every element el, then assume fn_nd POST on out symbol!
                             for h_pre in fn_nd.spec.pre:
-                                for atom in _split_top_level(prep(h_pre), "AND"):
-                                    parsed = _parse_ineq(atom)
-                                    if parsed:
-                                        obligations_checked += 1
-                                        for nl, no, nr in _negate_ineq(_sym_parse(parsed[0], {p_name: el}), parsed[1], _sym_parse(parsed[2], {p_name: el})):
-                                            w = _check_sat_with_disjunctions(assum2 + [(nl, no, nr)], int_vars)
-                                            if w is not None:
-                                                delta = f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK ({engine_name})\nVIOLATED: {op} element[{ei}] violates {fn_nd.name} PRE -> ({atom})\nWITNESS:  { {k: w[k] for k in int_vars if k in w} }"
-                                                return [], int_vars, obligations_checked, SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, export_smtlib2(node, type_map, assum2, (nl, no, nr))), inv_consumed_by_loop
-                            o_sym = sp.Symbol(f"_ho_{instr.reg.lstrip('%')}_{ei}", integer=True)
-                            for h_post in fn_nd.spec.post:
-                                for atom in _split_top_level(prep(h_post), "AND"):
-                                    parsed = _parse_ineq(atom)
-                                    if parsed: assum2.append((_sym_parse(parsed[0], {p_name: el, "OUT": o_sym}), parsed[1], _sym_parse(parsed[2], {p_name: el, "OUT": o_sym})))
+                                hit_hp = prover.check_sat(hyps2, z3.Not(_bv128_spec_bool(prep(h_pre), {p_name: el})))
+                                if hit_hp is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK\nWITNESS:  {hit_hp[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                            o_sym = prover.fresh_bv64(f"ho_{ei}")
+                            for h_post in fn_nd.spec.post: hyps2.append(_bv128_spec_bool(prep(h_post), {p_name: el, "OUT": o_sym}))
                             mapped.append(o_sym)
-                        env2[f"__slice_{instr.reg}"] = mapped
+                        env2[f"__slice_{instr.reg}"] = mapped; env2[instr.reg] = z3.BitVecVal(len(mapped), 64)
                     else:
-                        sc = _sym_parse(toks[1], env) if len(toks) > 1 else sp.Integer(1)
-                        bi = _sym_parse(toks[2], env) if len(toks) > 2 else sp.Integer(0)
-                        env2[f"__slice_{instr.reg}"] = [el * sc + bi for el in sl]
-                new_paths.append((env2, assum2))
+                        sc, os1 = _bv64_checked_expr(prep(toks[1]), env) if len(toks) > 1 else (z3.BitVecVal(1, 64), [])
+                        bi, os2 = _bv64_checked_expr(prep(toks[2]), env) if len(toks) > 2 else (z3.BitVecVal(0, 64), [])
+                        err_s = _verify_safety_obs(hyps, os1 + os2, reg_desc, instr.reg)
+                        if err_s is not None: return [], err_s, inv_consumed_by_loop
+                        mapped_l = []
+                        for el in sl:
+                            p_bv = el * sc
+                            err_el = _verify_safety_obs(hyps, [(z3.And(z3.BVMulNoOverflow(el, sc, True), z3.BVMulNoUnderflow(el, sc)), "MAP scale overflow"), (z3.And(z3.BVAddNoOverflow(p_bv, bi, True), z3.BVAddNoUnderflow(p_bv, bi)), "MAP bias overflow")], reg_desc, instr.reg)
+                            if err_el is not None: return [], err_el, inv_consumed_by_loop
+                            mapped_l.append(p_bv + bi)
+                        env2[f"__slice_{instr.reg}"] = mapped_l; env2[instr.reg] = z3.BitVecVal(len(mapped_l), 64)
+                else: env2[instr.reg] = prover.fresh_bv64("map")
+                new_paths.append((env2, hyps2))
             elif op == "FILTER":
                 toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}"); env2 = dict(env)
                 if isinstance(sl, list):
                     if len(toks) >= 2 and toks[1].startswith("#") and toks[1] in node_map:
-                        env2[f"__slice_{instr.reg}"] = list(sl)
-                    else:
-                        th = _sym_parse(toks[1], env); kept = []
+                        fn_nd = node_map[toks[1]]; p_name = fn_nd.inputs[0][0]; kept = []
                         for el in sl:
-                            if _check_sat_with_disjunctions(assum + [(el, "<=", th)], int_vars) is None: kept.append(el)
-                            elif _check_sat_with_disjunctions(assum + [(el, ">", th)], int_vars) is not None: kept.append(sp.Integer(0))
+                            for h_pre in fn_nd.spec.pre:
+                                hit_hp = prover.check_sat(hyps, z3.Not(_bv128_spec_bool(prep(h_pre), {p_name: el})))
+                                if hit_hp is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK\nWITNESS:  {hit_hp[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                            o_sym = prover.fresh_bv64("flt"); kept.append(z3.If(o_sym != z3.BitVecVal(0, 64), el, z3.BitVecVal(0, 64)))
                         env2[f"__slice_{instr.reg}"] = kept
-                new_paths.append((env2, assum))
+                    else:
+                        th, tobs = _bv64_checked_expr(prep(toks[1]), env)
+                        err_t = _verify_safety_obs(hyps, tobs, reg_desc, instr.reg)
+                        if err_t is not None: return [], err_t, inv_consumed_by_loop
+                        env2[f"__slice_{instr.reg}"] = [z3.If(el > th, el, z3.BitVecVal(0, 64)) for el in sl]
+                env2[instr.reg] = prover.fresh_bv64("filter"); new_paths.append((env2, hyps))
             elif op == "FOLD":
                 toks = [t.strip() for t in args.strip("[]").split(",")]; sl = env.get(f"__slice_{toks[0]}")
-                init_e = _sym_parse(toks[1], env) if len(toks) > 1 else sp.Integer(0); env2 = dict(env); assum2 = list(assum)
+                init_e, iobs = _bv64_checked_expr(prep(toks[1]), env) if len(toks) > 1 else (z3.BitVecVal(0, 64), [])
+                err_i = _verify_safety_obs(hyps, iobs, reg_desc, instr.reg)
+                if err_i is not None: return [], err_i, inv_consumed_by_loop
+                env2 = dict(env); hyps2 = list(hyps)
                 if isinstance(sl, list) and len(toks) >= 3 and toks[2].startswith("#") and toks[2] in node_map:
                     fn_nd = node_map[toks[2]]
-                    p0, p1 = fn_nd.inputs[0][0], fn_nd.inputs[1][0]
-                    acc_s = init_e
+                    if fn_nd.proof_tier != "SMT_PROVED" or (proved_nodes is not None and fn_nd.name not in proved_nodes):
+                        return [], _fail_safety("SMT_ASSUME_GUARANTEE_TIER_CHECK", f"FOLD reducer {fn_nd.name} is not PROVED", reg_desc, {}, instr.reg), inv_consumed_by_loop
+                    p0, p1 = fn_nd.inputs[0][0], fn_nd.inputs[1][0]; acc_s = init_e
                     for ei, el in enumerate(sl):
-                        next_s = sp.Symbol(f"_fold_{instr.reg.lstrip('%')}_{ei}", integer=True)
-                        for h_post in fn_nd.spec.post:
-                            for atom in _split_top_level(prep(h_post), "AND"):
-                                parsed = _parse_ineq(atom)
-                                if parsed: assum2.append((_sym_parse(parsed[0], {p0: acc_s, p1: el, "OUT": next_s}), parsed[1], _sym_parse(parsed[2], {p0: acc_s, p1: el, "OUT": next_s})))
+                        for h_pre in fn_nd.spec.pre:
+                            hit_hp = prover.check_sat(hyps2, z3.Not(_bv128_spec_bool(prep(h_pre), {p0: acc_s, p1: el})))
+                            if hit_hp is not None: return [], SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_HIGHER_ORDER_PRE_CHECK\nWITNESS:  {hit_hp[0]}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED"), inv_consumed_by_loop
+                        next_s = prover.fresh_bv64(f"fold_{ei}")
+                        for h_post in fn_nd.spec.post: hyps2.append(_bv128_spec_bool(prep(h_post), {p0: acc_s, p1: el, "OUT": next_s}))
                         acc_s = next_s
                     env2[instr.reg] = acc_s
-                else:
-                    env2[instr.reg] = sum(sl, init_e) if isinstance(sl, list) else sp.Symbol(f"_opaque_{instr.reg.lstrip('%')}", integer=True)
-                new_paths.append((env2, assum2))
+                elif isinstance(sl, list):
+                    acc_s = init_e
+                    for el in sl:
+                        err_a = _verify_safety_obs(hyps2, [(z3.And(z3.BVAddNoOverflow(acc_s, el, True), z3.BVAddNoUnderflow(acc_s, el)), "FOLD sum overflow")], reg_desc, instr.reg)
+                        if err_a is not None: return [], err_a, inv_consumed_by_loop
+                        acc_s = acc_s + el
+                    env2[instr.reg] = acc_s
+                else: env2[instr.reg] = prover.fresh_bv64("fold")
+                new_paths.append((env2, hyps2))
             elif op == "LEN":
-                tgt_l = args.strip("[]").strip(); env2 = dict(env)
-                if f"__slice_{tgt_l}" in env: env2[instr.reg] = sp.Integer(len(env[f"__slice_{tgt_l}"]))
-                elif f"__map_{tgt_l}" in env: env2[instr.reg] = sp.Integer(len(env[f"__map_{tgt_l}"]))
-                elif f"__str_{tgt_l}" in env: env2[instr.reg] = sp.Integer(len(env[f"__str_{tgt_l}"].encode("utf-8")))
-                elif tgt_l.startswith('"') and tgt_l.endswith('"'): env2[instr.reg] = sp.Integer(len(tgt_l[1:-1].encode("utf-8")))
-                else:
-                    ls = sp.Symbol(f"_len_{instr.reg.lstrip('%')}", integer=True)
-                    env2[instr.reg] = ls
-                    assum = list(assum) + [(ls, ">=", sp.Integer(0))]
-                new_paths.append((env2, assum))
+                tgt_l = args.strip("[]").strip(); env2 = dict(env); hyps2 = list(hyps)
+                if f"__slice_{tgt_l}" in env: env2[instr.reg] = z3.BitVecVal(len(env[f"__slice_{tgt_l}"]), 64)
+                elif f"__map_{tgt_l}" in env: env2[instr.reg] = z3.BitVecVal(len(env[f"__map_{tgt_l}"]), 64)
+                elif f"__str_{tgt_l}" in env: env2[instr.reg] = z3.BitVecVal(len(env[f"__str_{tgt_l}"].encode("utf-8")), 64)
+                elif tgt_l.startswith('"') and tgt_l.endswith('"'): env2[instr.reg] = z3.BitVecVal(len(tgt_l[1:-1].encode("utf-8")), 64)
+                else: ls = prover.fresh_bv64("len"); env2[instr.reg] = ls; hyps2.append(ls >= z3.BitVecVal(0, 64))
+                new_paths.append((env2, hyps2))
             elif op == "FIND":
-                toks = [t.strip() for t in args.strip("[]").split(",")]; env2 = dict(env)
+                toks = [t.strip() for t in args.strip("[]").split(",")]; env2 = dict(env); hyps2 = list(hyps)
                 mp = env.get(f"__map_{toks[0]}")
                 if isinstance(mp, dict) and toks[1] in mp: env2[instr.reg] = mp[toks[1]]
-                else:
-                    fs = sp.Symbol(f"_find_{instr.reg.lstrip('%')}", integer=True)
-                    env2[instr.reg] = fs
-                    assum = list(assum) + [(fs, ">=", sp.Integer(-1))]
-                new_paths.append((env2, assum))
-            elif op in ("SLICE", "CONCAT", "BYTES_VIEW"):
+                else: fs = prover.fresh_bv64("find"); env2[instr.reg] = fs; hyps2.append(fs >= z3.BitVecVal(-1, 64))
+                new_paths.append((env2, hyps2))
+            elif op in ("SLICE", "CONCAT", "BYTES_VIEW", "DEC_TO_FLOAT"):
                 env2 = dict(env)
                 if op == "CONCAT":
                     toks = [t.strip() for t in args.strip("[]").split(",")]
                     sa_v = toks[0][1:-1] if toks[0].startswith('"') else env.get(f"__str_{toks[0]}")
                     sb_v = toks[1][1:-1] if toks[1].startswith('"') else env.get(f"__str_{toks[1]}")
-                    if isinstance(sa_v, str) and isinstance(sb_v, str):
-                        env2[f"__str_{instr.reg}"] = sa_v + sb_v
-                env2[instr.reg] = sp.Symbol(f"_data_{instr.reg.lstrip('%')}", integer=True)
-                new_paths.append((env2, assum))
-            elif op == "BV_TO_INT":
-                env2 = dict(env); env2[instr.reg] = _sym_parse(args.strip("[]").strip(), env); new_paths.append((env2, assum))
-            elif op == "INT_TO_DEC":
-                parts_d = [x.strip() for x in args.strip("[]").split(",") if x.strip()]
-                sc_d = int(parts_d[1]) if len(parts_d) > 1 else (dec_scale if dec_scale > 0 else 2)
-                env2 = dict(env); env2[instr.reg] = _sym_parse(parts_d[0], env) * sp.Integer(10 ** sc_d); new_paths.append((env2, assum))
-            elif op == "DEC_TO_FLOAT":
-                env2 = dict(env); env2[instr.reg] = sp.Symbol(f"_d2f_{instr.reg.lstrip('%')}", integer=True); new_paths.append((env2, assum))
+                    if isinstance(sa_v, str) and isinstance(sb_v, str): env2[f"__str_{instr.reg}"] = sa_v + sb_v
+                env2[instr.reg] = prover.fresh_bv64(op.lower()); new_paths.append((env2, hyps))
             elif op == "PARSE_INT":
-                env2 = dict(env)
-                ps = sp.Symbol(f"_parsed_{instr.reg.lstrip('%')}", integer=True)
-                env2[f"__union_{instr.reg}"] = ("Ok", ps)
-                env2[instr.reg] = ps
-                new_paths.append((env2, assum))
+                env2 = dict(env); ps = prover.fresh_bv64("parsed"); env2[f"__union_{instr.reg}"] = ("Ok", ps); env2[instr.reg] = ps; new_paths.append((env2, hyps))
             elif op == "GATE":
-                src_reg = args.split()[0] if args.split() else ""
-                src_sym = env.get(src_reg, sp.Symbol(f"_gate_{instr.reg.lstrip('%')}", integer=True))
-                env2 = dict(env); env2[instr.reg] = src_sym
-                added = list(assum)
-                rec_fields = {}
+                src_reg = args.split()[0] if args.split() else ""; src_sym = env.get(src_reg)
+                if not isinstance(src_sym, z3.BitVecRef): src_sym = prover.fresh_bv64("gate")
+                env2 = dict(env); env2[instr.reg] = src_sym; hyps2 = list(hyps)
                 if "REQUIRE" in args and "ELSE" in args:
-                    req_s = args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()
-                    ge = {**env, "val": src_sym, "OUT": src_sym, "risk": src_sym}
-                    for atom in _split_top_level(req_s, "AND"):
-                        if "Conf" in atom: continue
-                        parsed = _parse_ineq(atom)
-                        if parsed:
-                            for side in (parsed[0], parsed[2]):
-                                for tok_id in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", side):
-                                    if tok_id not in ge and tok_id not in ("True", "False", "max", "min"):
-                                        fs = sp.Symbol(f"_gf_{instr.reg.lstrip('%')}_{tok_id}", integer=True)
-                                        ge[tok_id] = fs
-                                        rec_fields[tok_id] = fs
-                            try: added.append((_sym_parse(parsed[0], ge), parsed[1], _sym_parse(parsed[2], ge)))
-                            except SMTUnknownError: pass
-                    if rec_fields:
-                        env2[f"__rec_{instr.reg}"] = rec_fields
-                new_paths.append((env2, added))
-            else:
-                env2 = dict(env); env2[instr.reg] = sp.Symbol(f"_opaque_{instr.reg.lstrip('%')}", integer=True); new_paths.append((env2, assum))
+                    req_clean = re.sub(r"\bConf\s*>=\s*[0-9.]+(\s+AND\s+)?", "", args.split("REQUIRE", 1)[1].split("ELSE", 1)[0].strip()).strip()
+                    if req_clean and req_clean != "()":
+                        ge = {**env, "val": src_sym, "OUT": src_sym, "risk": src_sym}; rec_fields = {}
+                        for tok_id in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", req_clean):
+                            if tok_id not in ge and tok_id not in ("AND", "OR", "NOT", "True", "False", "max", "min"):
+                                fs = prover.fresh_bv64(f"gf_{tok_id}"); ge[tok_id] = fs; rec_fields[tok_id] = fs
+                        hyps2.append(_bv128_spec_bool(prep(req_clean), ge))
+                        if rec_fields: env2[f"__rec_{instr.reg}"] = rec_fields
+                new_paths.append((env2, hyps2))
+            elif op in ("INFER", "CALL", "HOLE"):
+                env2 = dict(env); env2[instr.reg] = prover.fresh_bv64(op.lower()); new_paths.append((env2, hyps))
+            else: raise SMTUnknownError(f"Unsupported opcode '{op}' under TIER: SMT_PROVED")
         paths = new_paths
-    return paths, int_vars, obligations_checked, None, inv_consumed_by_loop

-def verify_node_smt(
-    node: NodeDecl, holes_by_name=None, types_by_name=None, nodes_by_name=None,
-    fills_by_name=None, target_kind: str = "@node", profile: str = "@core",
-) -> SMTProofResult:
-    hole_map, type_map, node_map, fill_map = holes_by_name or {}, types_by_name or {}, nodes_by_name or {}, fills_by_name or {}
-    node_hash = compute_node_merkle_hash(node)
-    theory = _node_theory_kind(node, profile)
-    engine_name = (
-        "HiGHS-QF_BV-BitBlasted" if theory == "QF_BV" else
-        "Interval-IEEE754" if theory == "INTERVAL_FP" else
-        ("Z3-SMT-Decimal" if HAS_Z3 else "HiGHS-QF_LIA-Decimal") if theory == "QF_LIA_DECIMAL" else
-        ("Z3-SMT" if HAS_Z3 else "HiGHS-QF_LIA-Exact")
-    )
+    final_exits = [({**env_e, "__RET_BV__": bv_e}, hyps_e) for env_e, hyps_e, bv_e in exit_paths]
+    rk = node.ret_expr.strip(); m_ret = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\((.+)\)$", rk)
+    is_err_ret = bool(m_ret and m_ret.group(1) in ("Err", "Rejected", "Escalated"))
+    ret_inner = prep(m_ret.group(2).strip() if m_ret else rk)
+    for env, hyps in paths:
+        if is_err_ret: continue
+        e_out = dict(env)
+        if rk in env and isinstance(env[rk], z3.BitVecRef):
+            e_out["__RET_BV__"] = env[rk]
+            if f"__rec_{rk}" in env: e_out["__rec_OUT"] = env[f"__rec_{rk}"]
+            if f"__union_{rk}" in env: e_out["__union_OUT_tag"], e_out["__union_OUT_pay"] = env[f"__union_{rk}"]
+        elif rk.startswith('"') and rk.endswith('"'): e_out["__RET_BV__"] = z3.BitVecVal(len(rk[1:-1].encode("utf-8")), 64)
+        else:
+            rbv, robs = _bv64_checked_expr(ret_inner, env)
+            err_ret = _verify_safety_obs(hyps, robs, f"RET {node.ret_expr}")
+            if err_ret is not None: return [], err_ret, inv_consumed_by_loop
+            e_out["__RET_BV__"] = rbv
+            if m_ret: e_out["__union_OUT_tag"] = m_ret.group(1); e_out["__union_OUT_pay"] = rbv
+        final_exits.append((e_out, hyps))
+    return final_exits, None, inv_consumed_by_loop

+
+def _run_fuzz_tier_verification(node, node_hash, target_kind, type_map, node_map, hole_map, fill_map, num_samples=5000, profile="@core") -> SMTProofResult:
+    tier_label = node.proof_tier; int_params = [p for p, t in node.inputs if _is_int_like_type(t, type_map)]
+    pre_clauses = list(node.spec.pre)
+    for p, t in node.inputs:
+        bt = t.split("<", 1)[0].strip()
+        if bt in type_map: pre_clauses.extend(re.sub(r"\bself\b", p, r) for r in type_map[bt].rules)
+    prover = _CapsuleZ3Prover(int_params, pre_clauses)
+    try:
+        if prover.check_sat([_bv128_spec_bool(pc, prover.param_bvs) for pc in pre_clauses]) is None:
+            return SMTProofResult(node.name, node_hash, "Z3-QF_BV+FUZZ_5K", "REJECTED", 1, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", "", proof_tier=tier_label)
+    except (SMTUnknownError, SMTTimeoutError): pass
+    rng = random.Random(20261211); boundary = [-1000, -100, -10, -2, -1, 0, 1, 2, 5, 10, 50, 100, 500, 1000, 10000]
+    post_clauses = list(node.spec.post) + list(node.spec.inv); obt = node.out_type.split("<", 1)[0].strip()
+    if obt in type_map: post_clauses.extend(re.sub(r"\bself\b", "OUT", r) for r in type_map[obt].rules)
+    checked = 0
+    for trial in range(num_samples):
+        vec = [rng.choice(boundary) if trial < 500 else rng.randint(-10000, 10000) for _ in int_params]
+        env_pre = {p: vec[i] for i, p in enumerate(int_params)}
+        ok_pre = True
+        for pc in pre_clauses:
+            try:
+                if not bool(_eval_concrete_expr(pc, env_pre)): ok_pre = False; break
+            except Exception: ok_pre = False; break
+        if not ok_pre: continue
+        checked += 1; st, out_val = eval_node_concrete(node, vec, node_map, hole_map, fill_map, profile=profile)
+        if st in ("ERR_DIV_ZERO", "ERR_ARITH_OVERFLOW", "ERR_FUEL_EXHAUSTED", "ERR_SHIFT_OOB"):
+            return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", "REJECTED", checked, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_BOUNDED_CHECK\nVIOLATED: {st}\nWITNESS:  {env_pre}", "", proof_tier=tier_label)
+        if st != "OK": continue
+        for raw_p in post_clauses:
+            out_v, prop = "OUT", raw_p
+            if "=>" in raw_p:
+                lh, rh = raw_p.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
+                if mb: out_v = mb.group(1)
+                prop = rh.strip()
+            if not bool(_eval_concrete_expr(prop, {**env_pre, "OUT": out_val, out_v: out_val})):
+                return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", "REJECTED", checked, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_BOUNDED_CHECK\nVIOLATED: ({prop})\nWITNESS:  {env_pre}", "", proof_tier=tier_label)
+    if checked < MIN_FUZZ_VALID_SAMPLES:
+        return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", "REJECTED", checked, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    FUZZ_INSUFFICIENT_SAMPLES\nVIOLATED: Only {checked} / {num_samples} samples satisfied PRE:", "", proof_tier=tier_label)
+    return SMTProofResult(node.name, node_hash, "FUZZ_BOUNDED_5K", "FUZZ_BOUNDED_5K_OK", checked, None, "", proof_tier=tier_label, tests_passed=len(node.spec.tests))
+
+
+def verify_node_smt(node, holes_by_name=None, types_by_name=None, nodes_by_name=None, fills_by_name=None, target_kind="@node", profile="@core", proved_nodes=None) -> SMTProofResult:
+    hole_map, type_map, node_map, fill_map = holes_by_name or {}, types_by_name or {}, nodes_by_name or {}, fills_by_name or {}
+    node_hash = compute_node_merkle_hash(node); eff_dom = effective_domain(node, profile); theory = _node_theory_kind(node, profile)
+    engine_name = "Z3-QF_BV" if theory == "QF_BV_INT64" else ("Z3-QF_BV-Systems" if theory == "QF_BV_SYSTEMS" else ("Z3-QF_BV-Decimal128" if theory == "QF_BV_DECIMAL" else "Interval-IEEE754"))
+    out_bt = node.out_type.split("<", 1)[0].strip()
+    if (profile == "@verified" or eff_dom == "@verified") and not node.spec.post and not (out_bt in type_map and type_map[out_bt].rules):
+        return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", 0, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_IN_VERIFIED_CAPSULE", "", proof_tier=node.proof_tier)
     if node.spec.tests:
         test_err = _check_spec_test_vectors(node, node_hash, target_kind, node_map, hole_map, fill_map, profile=profile)
-        if test_err is not None:
-            return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", len(node.spec.tests), test_err, "", proof_tier=node.proof_tier)
-    if node.proof_tier == "FUZZ_100K":
-        return _run_fuzz_tier_verification(node, node_hash, target_kind, type_map, node_map, hole_map, fill_map, profile=profile)
+        if test_err is not None: return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", len(node.spec.tests), test_err, "", proof_tier=node.proof_tier)
+    if node.proof_tier in ("FUZZ_BOUNDED", "FUZZ_100K"): return _run_fuzz_tier_verification(node, node_hash, target_kind, type_map, node_map, hole_map, fill_map, profile=profile)
     if node.proof_tier == "RUNTIME_CHECKED":
-        return SMTProofResult(node.name, node_hash, "RUNTIME_CHECKED", "PROVED", len(node.spec.tests), None, export_smtlib2(node, type_map), proof_tier="RUNTIME_CHECKED", tests_passed=len(node.spec.tests))
-
-    # Multi-Theory Dispatch: QF_BV (@systems) and Directed-Rounding Intervals (@tensor)
-    if theory == "QF_BV":
+        int_vars_rt = [pn for pn, pt in node.inputs if _is_int_like_type(pt, type_map)]
+        if node.spec.pre and theory in ("QF_BV_INT64", "QF_BV_DECIMAL"):
+            dec_s = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
+            p_rt = _CapsuleZ3Prover(int_vars_rt, node.spec.pre, dec_s)
+            try:
+                if p_rt.check_sat([_bv128_spec_bool(rewrite_decimal_literals_to_scaled_ints(p, dec_s) if dec_s > 0 else p, p_rt.param_bvs) for p in node.spec.pre]) is None:
+                    return SMTProofResult(node.name, node_hash, "RUNTIME_CHECKED", "REJECTED", 0, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    VACUOUS_PRE_REJECTED", "", proof_tier="RUNTIME_CHECKED")
+            except (SMTUnknownError, SMTTimeoutError): pass
+        return SMTProofResult(node.name, node_hash, "RUNTIME_CHECKED", "RUNTIME_CHECKED_ONLY", 0, None, "", proof_tier="RUNTIME_CHECKED", tests_passed=len(node.spec.tests))
+    if theory == "QF_BV_SYSTEMS":
         st, obs, delta, smt2 = verify_systems_qfbv(node, type_map, target_kind=target_kind)
         return SMTProofResult(node.name, node_hash, engine_name, st, obs, delta, smt2, proof_tier="SMT_PROVED", tests_passed=len(node.spec.tests))
     if theory == "INTERVAL_FP":
         st, obs, delta, smt2 = verify_tensor_intervals(node, type_map, target_kind=target_kind)
         return SMTProofResult(node.name, node_hash, engine_name, st, obs, delta, smt2, proof_tier="SMT_PROVED", tests_passed=len(node.spec.tests))

-    dec_scale = get_node_decimal_scale(node) if theory == "QF_LIA_DECIMAL" else 0
-    def prep(e: str) -> str:
-        return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if theory == "QF_LIA_DECIMAL" else e
-
-    obligations_checked, last_smt2 = 0, export_smtlib2(node, type_map)
+    dec_scale = get_node_decimal_scale(node) if theory == "QF_BV_DECIMAL" else 0
+    def prep(e: str) -> str: return rewrite_decimal_literals_to_scaled_ints(e, dec_scale) if dec_scale > 0 else e
+    int_vars = [pname for pname, ptype in node.inputs if _is_int_like_type(ptype, type_map)]
+    all_pre = list(node.spec.pre)
+    for pname, ptype in node.inputs:
+        bt = ptype.split("<", 1)[0].strip()
+        if bt in type_map: all_pre.extend(re.sub(r"\bself\b", pname, r) for r in type_map[bt].rules)
+    prover = _CapsuleZ3Prover(int_vars, all_pre, dec_scale)
     try:
-        paths, int_vars, obligations_checked, early_fail, inv_consumed = _symbolic_execute_node(node, type_map, hole_map, node_map, target_kind, engine_name, node_hash, profile=profile)
+        exits, early_fail, inv_consumed = _execute_qfbv_capsule(node, prover, type_map, hole_map, node_map, proved_nodes, target_kind, engine_name, node_hash, profile=profile)
         if early_fail is not None: return early_fail
-        m_ret = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", node.ret_expr.strip())
-        ret_val_str = prep(m_ret.group(1).strip() if m_ret else node.ret_expr.strip())
         all_obs = [("POST", i, p) for i, p in enumerate(node.spec.post)]
-        if not inv_consumed:
-            all_obs += [("INV", i, p) for i, p in enumerate(node.spec.inv)]
-        out_bt = node.out_type.split("<", 1)[0].strip()
-        if out_bt in type_map:
-            for r_idx, r in enumerate(type_map[out_bt].rules): all_obs.append((f"TYPE_RULE({out_bt})", r_idx, re.sub(r"\bself\b", "OUT", r)))
+        if not inv_consumed: all_obs += [("INV", i, p) for i, p in enumerate(node.spec.inv)]
+        if out_bt in type_map: all_obs.extend((f"TYPE_RULE({out_bt})", r_idx, re.sub(r"\bself\b", "OUT", r)) for r_idx, r in enumerate(type_map[out_bt].rules))
         for ck, ic, rc in all_obs:
-            out_v, prop_s = "OUT", prep(rc.strip())
-            if "=>" in prop_s:
-                lh, rh = prop_s.split("=>", 1); mb = re.search(r"\(([a-zA-Z_][a-zA-Z0-9_]*)\)", lh)
-                if mb: out_v = mb.group(1)
-                prop_s = rh.strip()
-            conjs = _split_top_level(prop_s, "AND")
-            if not conjs: raise SMTUnknownError(f"Empty/unparseable {ck}[{ic}]")
-            for conj in conjs:
-                parsed_disj = []
-                for da in _split_top_level(conj, "OR"):
-                    pi = _parse_ineq(da)
-                    if pi is None: raise SMTUnknownError(f"Unsupported non-relational {ck}: '{da}'")
-                    parsed_disj.append(pi)
-                obligations_checked += 1
-                for env, assum in paths:
-                    ret_sym = env[ret_val_str] if ret_val_str in env else _sym_parse(ret_val_str, env)
-                    env_post = {**env, out_v: ret_sym, "OUT": ret_sym}
-                    neg_sets: List[List[Tuple[sp.Expr, str, sp.Expr]]] = [[]]
-                    for ls, ops, rs in parsed_disj:
-                        nbr = _negate_ineq(_sym_parse(ls, env_post), ops, _sym_parse(rs, env_post))
-                        neg_sets = [cur + [b] for cur in neg_sets for b in nbr]
-                    for neg_extra in neg_sets:
-                        if neg_extra: last_smt2 = export_smtlib2(node, type_map, assum, neg_extra[0])
-                        w = _check_sat_with_disjunctions(assum + neg_extra, int_vars)
-                        if w is not None:
-                            subbed = ret_sym.subs({sp.Symbol(k, integer=True): v for k, v in w.items()})
-                            actual_val = int(subbed) if getattr(subbed, "is_number", False) else str(subbed)
-                            delta = (
-                                f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\n"
-                                f"STAGE:    SMT_SPEC_CHECK ({engine_name})\nVIOLATED: {ck}[{ic}] -> ({conj})\n"
-                                f"WITNESS:  { {k: w[k] for k in int_vars if k in w} }\nACTUAL:   {out_v} = {actual_val}\n"
-                                f"FAULT_SLICE: {compute_fault_slice(node)}\n"
-                                f"PINNED_TEST: {auto_pin_witness_test(node, {k: w[k] for k in int_vars if k in w}, actual_val)}\n"
-                                f"REPAIR_HOLE:\n  ?hole #patch_{node.name.lstrip('#')}_{ic}\n"
-                                f"    IN:   [{', '.join(f'{k}: {t}' for k, t in node.inputs if _is_int_like_type(t, type_map))}]\n"
-                                f"    OUT:  Int64\n    MUST: {conj}"
-                            )
-                            return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, delta, last_smt2, proof_tier="SMT_PROVED")
-        if paths and not all_obs: last_smt2 = export_smtlib2(node, type_map, paths[0][1])
-    except SMTUnknownError as unk:
-        return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_UNKNOWN_FAIL_CLOSED ({engine_name})\nVIOLATED: {unk}", last_smt2, proof_tier="SMT_PROVED")
-    except Exception as exc:
-        return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", obligations_checked, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_UNKNOWN_FAIL_CLOSED ({engine_name})\nVIOLATED: {exc}", last_smt2, proof_tier="SMT_PROVED")
-    return SMTProofResult(node.name, node_hash, engine_name, "PROVED", obligations_checked, None, last_smt2, proof_tier="SMT_PROVED", tests_passed=len(node.spec.tests))
+            prop_raw = prep(rc.strip())
+            for env_ex, hyps_ex in exits:
+                ret_bv = env_ex["__RET_BV__"]
+                hit = prover.check_sat(hyps_ex, z3.Not(_bv128_spec_bool(prop_raw, {**env_ex, "OUT": ret_bv})))
+                if hit is not None:
+                    wit, model = hit; actual_val = _bv_as_signed_int(model, ret_bv); cw = {k: wit[k] for k in int_vars if k in wit}
+                    return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   {target_kind} {node.name} ({node_hash})\nSTAGE:    SMT_SPEC_CHECK ({engine_name})\nVIOLATED: {ck}[{ic}] -> ({rc.strip()})\nWITNESS:  {cw}\nACTUAL:   OUT = {actual_val}\nFAULT_SLICE: {compute_fault_slice(node)}\nPINNED_TEST: {auto_pin_witness_test(node, cw, actual_val)}\nREPAIR_HOLE:\n  ?hole #patch_{node.name.lstrip('#')}_{ic}\n    IN:   [{', '.join(f'{k}: {t}' for k, t in node.inputs if _is_int_like_type(t, type_map))}]\n    OUT:  {node.out_type}\n    MUST: {rc.strip()}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED")
+        return SMTProofResult(node.name, node_hash, engine_name, "PROVED", prover.obligations, None, export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED", tests_passed=len(node.spec.tests))
+    except SMTTimeoutError as tout:
+        return SMTProofResult(node.name, node_hash, engine_name, "UNKNOWN_TIMEOUT", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   UNKNOWN_TIMEOUT\nSTAGE:    SMT_TIMEOUT_FAIL_CLOSED ({engine_name})\nVIOLATED: {tout}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED")
+    except (SMTUnknownError, Exception) as unk:
+        return SMTProofResult(node.name, node_hash, engine_name, "REJECTED", prover.obligations, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    SMT_UNKNOWN_FAIL_CLOSED ({engine_name})\nVIOLATED: {unk}", export_smtlib2(node, type_map, prover.last_solver), proof_tier="SMT_PROVED")
+

 def verify_equivalence(prog: ProgramAST, name_a: str, name_b: str) -> EquivProofResult:
     type_map, hole_map, node_map, fill_map = {t.name: t for t in prog.types}, {h.name: h for h in prog.holes}, {n.name: n for n in prog.nodes}, {fl.hole_name: fl for fl in prog.fills}
-    na, nb = node_map[name_a], node_map[name_b]
-    engine = "Z3-SMT" if HAS_Z3 else "HiGHS-QF_LIA-Exact"
-    if na.proof_tier == "FUZZ_100K" or nb.proof_tier == "FUZZ_100K":
-        rng = random.Random(20261211); ip = [p for p, t in na.inputs if _is_int_like_type(t, type_map)]
-        for _ in range(2000):
+    if name_a not in node_map or name_b not in node_map: return EquivProofResult(name_a, name_b, "REJECTED", "Z3-QF_BV", None, f"Unknown @equiv target")
+    na, nb = node_map[name_a], node_map[name_b]; engine = "Z3-QF_BV"
+    if na.proof_tier in ("FUZZ_BOUNDED", "FUZZ_100K") or nb.proof_tier in ("FUZZ_BOUNDED", "FUZZ_100K"):
+        rng = random.Random(20261211); ip = [p for p, t in na.inputs if _is_int_like_type(t, type_map)]; checked = 0
+        for _ in range(5000):
             vec = [rng.randint(-500, 500) for _ in ip]; ep = {p: vec[k] for k, p in enumerate(ip)}
             if not all(bool(_eval_concrete_expr(pc, ep)) for pc in na.spec.pre): continue
-            sa, va = eval_node_concrete(na, vec, node_map, hole_map, fill_map, profile=prog.profile)
-            sb, vb = eval_node_concrete(nb, vec, node_map, hole_map, fill_map, profile=prog.profile)
-            if (sa, va) != (sb, vb):
-                return EquivProofResult(name_a, name_b, "NOT_EQUIVALENT", "FUZZ_100K", ep, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @equiv {name_a} {name_b}\nSTAGE:    EQUIV_DIFF_FUZZ\nWITNESS:  {ep}")
-        return EquivProofResult(name_a, name_b, "EQUIV_PROVED", "FUZZ_100K")
+            checked += 1
+            if eval_node_concrete(na, vec, node_map, hole_map, fill_map, profile=prog.profile) != eval_node_concrete(nb, vec, node_map, hole_map, fill_map, profile=prog.profile):
+                return EquivProofResult(name_a, name_b, "NOT_EQUIVALENT", "FUZZ_BOUNDED_5K", ep, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    EQUIV_DIFF_FUZZ\nWITNESS:  {ep}")
+        if checked < MIN_FUZZ_VALID_SAMPLES: return EquivProofResult(name_a, name_b, "REJECTED", "FUZZ_BOUNDED_5K", None, f"Insufficient fuzz samples ({checked})")
+        return EquivProofResult(name_a, name_b, "EQUIV_PROVED", "FUZZ_BOUNDED_5K")
     try:
-        pa, iva, _, fa, _ = _symbolic_execute_node(na, type_map, hole_map, node_map, "@node", engine, compute_node_merkle_hash(na), profile=prog.profile)
-        pb, ivb, _, fb, _ = _symbolic_execute_node(nb, type_map, hole_map, node_map, "@node", engine, compute_node_merkle_hash(nb), profile=prog.profile)
-        if fa or fb: return EquivProofResult(name_a, name_b, "REJECTED", engine, None, (fa or fb).delta_report)
-        sub_b = {sp.Symbol(vb, integer=True): sp.Symbol(va, integer=True) for va, vb in zip(iva, ivb)}
-        ra_m, rb_m = re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", na.ret_expr.strip()), re.match(r"^[A-Za-z_][A-Za-z0-9_]*\((.+)\)$", nb.ret_expr.strip())
-        rak, rbk = (ra_m.group(1).strip() if ra_m else na.ret_expr.strip()), (rb_m.group(1).strip() if rb_m else nb.ret_expr.strip())
-        for env_a, assum_a in pa:
-            out_a = env_a[rak] if rak in env_a else _sym_parse(rak, env_a)
-            for env_b, assum_b in pb:
-                out_b = (env_b[rbk] if rbk in env_b else _sym_parse(rbk, env_b)).subs(sub_b)
-                assum_b_s = [(l.subs(sub_b), op, r.subs(sub_b)) for l, op, r in assum_b]
-                w = _check_sat_with_disjunctions(assum_a + assum_b_s + [(out_a, "!=", out_b)], iva)
-                if w is not None:
-                    sw = {sp.Symbol(k, integer=True): v for k, v in w.items()}; cw = {k: w[k] for k in iva if k in w}
-                    delta = f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @equiv {name_a} {name_b}\nSTAGE:    EQUIV_SMT_CHECK ({engine})\nVIOLATED: Refactoring broke semantic equivalence\nWITNESS:  {cw}\nACTUAL:   {name_a}={int(out_a.subs(sw))} != {name_b}={int(out_b.subs(sw))}"
-                    return EquivProofResult(name_a, name_b, "NOT_EQUIVALENT", engine, cw, delta)
+        iva = [p for p, t in na.inputs if _is_int_like_type(t, type_map)]; ivb = [p for p, t in nb.inputs if _is_int_like_type(t, type_map)]
+        if len(iva) != len(ivb): return EquivProofResult(name_a, name_b, "REJECTED", engine, None, "Arity mismatch")
+        prover = _CapsuleZ3Prover(iva, list(na.spec.pre))
+        exits_a, fa, _ = _execute_qfbv_capsule(na, prover, type_map, hole_map, node_map, None, "@node", engine, compute_node_merkle_hash(na), prog.profile)
+        if fa is not None: return EquivProofResult(name_a, name_b, "REJECTED", engine, None, fa.delta_report)
+        prover_b = _CapsuleZ3Prover(iva, list(na.spec.pre)); prover_b.param_bvs = dict(prover.param_bvs); nb_pre = list(nb.spec.pre)
+        for va, vb in zip(iva, ivb):
+            if va != vb: prover_b.param_bvs[vb] = prover.param_bvs[va]; nb_pre = [re.sub(rf"\b{re.escape(vb)}\b", va, cl) for cl in nb_pre]
+        prover_b.pre_clauses = list(na.spec.pre) + nb_pre
+        exits_b, fb, _ = _execute_qfbv_capsule(nb, prover_b, type_map, hole_map, node_map, None, "@node", engine, compute_node_merkle_hash(nb), prog.profile)
+        if fb is not None: return EquivProofResult(name_a, name_b, "REJECTED", engine, None, fb.delta_report)
+        for env_a, hyps_a in exits_a:
+            out_a = env_a["__RET_BV__"]
+            for env_b, hyps_b in exits_b:
+                out_b = env_b["__RET_BV__"]; hit = prover.check_sat(hyps_a + hyps_b, out_a != out_b)
+                if hit is not None:
+                    wit, m = hit; cw = {k: wit[k] for k in iva if k in wit}
+                    return EquivProofResult(name_a, name_b, "NOT_EQUIVALENT", engine, cw, f"!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    EQUIV_SMT_CHECK ({engine})\nWITNESS:  {cw}\nACTUAL:   {name_a}={_bv_as_signed_int(m, out_a)} != {name_b}={_bv_as_signed_int(m, out_b)}")
         return EquivProofResult(name_a, name_b, "EQUIV_PROVED", engine)
-    except SMTUnknownError as unk:
-        return EquivProofResult(name_a, name_b, "REJECTED", engine, None, f"!AXIOM-DELTA v0.1\nSTATUS:   REJECTED\nTARGET:   @equiv {name_a} {name_b}\nSTAGE:    EQUIV_UNKNOWN_FAIL_CLOSED\nVIOLATED: {unk}")
+    except SMTTimeoutError as tout: return EquivProofResult(name_a, name_b, "UNKNOWN_TIMEOUT", engine, None, f"EQUIV_TIMEOUT_FAIL_CLOSED: {tout}")
+    except (SMTUnknownError, Exception) as unk: return EquivProofResult(name_a, name_b, "REJECTED", engine, None, f"EQUIV_UNKNOWN_FAIL_CLOSED: {unk}")
+
+
+def _topological_node_order(nodes: List[NodeDecl]) -> List[NodeDecl]:
+    by_name = {n.name: n for n in nodes}; visited: Set[str] = set(); ordered: List[NodeDecl] = []
+    def dfs(nm: str) -> None:
+        if nm in visited or nm not in by_name: return
+        visited.add(nm); nd = by_name[nm]
+        for ins in nd.body:
+            if ins.op in ("CALL", "SPAWN"):
+                tgt = ins.args.split()[0] if ins.args.split() else ""
+                if tgt in by_name and tgt != nm: dfs(tgt)
+            elif ins.op in ("MAP", "PAR_MAP", "FILTER", "FOLD"):
+                for tok in re.findall(r"#[A-Za-z_][A-Za-z0-9_]*", ins.args):
+                    if tok in by_name and tok != nm: dfs(tok)
+        ordered.append(nd)
+    for n in nodes: dfs(n.name)
+    return ordered
+

 def verify_program_smt(prog: ProgramAST) -> List[SMTProofResult]:
+    if not prog.nodes and not (prog.holes and prog.fills):
+        return [SMTProofResult("<empty_module>", "#h_000000000000", "Z3-QF_BV", "REJECTED", 0, "!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nTARGET:   <module>\nSTAGE:    EMPTY_MODULE_REJECTED\nVIOLATED: Module contains 0 executable @node capsules")]
     tm, hm, nm, fm = {t.name: t for t in prog.types}, {h.name: h for h in prog.holes}, {n.name: n for n in prog.nodes}, {fl.hole_name: fl for fl in prog.fills}
-    res = [verify_node_smt(n, hm, tm, nm, fm, "@node", profile=prog.profile) for n in prog.nodes]
+    proved_set: Set[str] = set(); res_by_name: Dict[str, SMTProofResult] = {}
+    for n in _topological_node_order(prog.nodes):
+        sr = verify_node_smt(n, hm, tm, nm, fm, "@node", profile=prog.profile, proved_nodes=proved_set)
+        res_by_name[n.name] = sr
+        if sr.status == "PROVED": proved_set.add(n.name)
+    res = [res_by_name[n.name] for n in prog.nodes]
     for fl in prog.fills:
-        if fl.hole_name in hm: res.append(verify_node_smt(synthesize_filled_hole_node(hm[fl.hole_name], fl), hm, tm, nm, fm, f"@fill({fl.agent_meta})", profile=prog.profile))
+        if fl.hole_name in hm: res.append(verify_node_smt(synthesize_filled_hole_node(hm[fl.hole_name], fl), hm, tm, nm, fm, f"@fill({fl.agent_meta})", profile=prog.profile, proved_nodes=proved_set))
     for eq in prog.equivs:
         er = verify_equivalence(prog, eq.node_a, eq.node_b)
-        if er.status != "EQUIV_PROVED": res.append(SMTProofResult(f"@equiv({eq.node_a},{eq.node_b})", "#equiv", er.engine, "REJECTED", 1, er.delta_report))
+        if er.status != "EQUIV_PROVED": res.append(SMTProofResult(f"@equiv({eq.node_a},{eq.node_b})", "#equiv", er.engine, "UNKNOWN_TIMEOUT" if er.status == "UNKNOWN_TIMEOUT" else "REJECTED", 1, er.delta_report))
     return res
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/step_checker.py b/axiomc/step_checker.py
--- a/axiomc/step_checker.py    2026-12-13 12:14:38.977212117 +0000
+++ b/axiomc/step_checker.py    2026-12-13 12:17:41.116489991 +0000
@@ -206,8 +206,9 @@
                 cond_s = args.split("ELSE", 1)[0].strip()
                 for atom in _split_top_level(cond_s, "AND"):
                     pi = _parse_ineq(atom)
-                    if pi:
-                        assum.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))
+                    if pi is None:
+                        raise SMTUnknownError(f"Compound or non-relational GUARD predicate '{atom}'")
+                    assum.append((_sym_parse(pi[0], env), pi[1], _sym_parse(pi[2], env)))
                 env[ins.reg] = sp.Integer(1)
             elif op == "GATE":
                 src_r = args.split()[0] if args.split() else ""
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/swarm.py b/axiomc/swarm.py
--- a/axiomc/swarm.py   2026-12-13 12:14:38.977399760 +0000
+++ b/axiomc/swarm.py   2026-12-13 12:17:41.117309051 +0000
@@ -9,7 +9,7 @@
 from .lexer_parser import SyntaxErrorAxiom, parse_l1, validate_wellformed_ast
 from .merkle_cache import AxiomMerkleCache, BuildArtifact
 from .resources import get_primer_text
-from .smt_verifier import verify_node_smt
+from .smt_verifier import is_accepted_verdict, verify_node_smt
 from .static_analyzer import analyze_node_static, analyze_program_static, synthesize_filled_hole_node


@@ -96,7 +96,7 @@
         with self._verifier_lock:
             for node in base_prog.nodes:
                 r = verify_node_smt(node, holes_by_name=hole_map, target_kind="@node")
-                if r.status != "PROVED": raise ValueError(f"Architect Blueprint SMT Failure:\n{r.delta_report}")
+                if not is_accepted_verdict(r.status): raise ValueError(f"Architect Blueprint SMT Failure:\n{r.delta_report}")
         unresolved = [h for h in base_prog.holes if h.name not in already_filled]

         def _solve_one(hole: HoleDecl) -> HoleResolutionResult:
@@ -121,7 +121,7 @@
                 with self._verifier_lock:
                     sr = verify_node_smt(synth, holes_by_name=hole_map, types_by_name={t.name: t for t in base_prog.types}, nodes_by_name={n.name: n for n in base_prog.nodes}, fills_by_name=already_filled, target_kind=f"@fill({fl.agent_meta})")
                 dt = (time.perf_counter() - ta) * 1000.0
-                if sr.status != "PROVED":
+                if not is_accepted_verdict(sr.status):
                     rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, "REJECTED", "SMT_SPEC_CHECK", dt, sr.delta_report)); delta_fb = sr.delta_report; continue
                 mh = compute_node_merkle_hash(synth)
                 rec.attempts.append(HoleAttemptRecord(att, fl.agent_meta, "PROVED", "ALL_GATES_PROVED", dt, None, mh))
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/axiomc/synth.py b/axiomc/synth.py
--- a/axiomc/synth.py   2026-12-13 12:14:38.977607722 +0000
+++ b/axiomc/synth.py   2026-12-13 12:17:41.112527350 +0000
@@ -8,9 +8,8 @@
 import re
 import time
 from typing import Any, Dict, List, Optional, Set, Tuple
-import numpy as np
-from scipy.optimize import Bounds, LinearConstraint, milp
 import sympy as sp
+import z3

 from .ast_nodes import Instruction, NodeDecl, ProgramAST
 from .ir import compute_node_merkle_hash, emit_l1
@@ -122,41 +121,40 @@
     return sp.expand(ret_e), hole_syms, list(in_syms.values())


-def _solve_holes_milp(
-    holes: List[str],
-    hole_syms: Dict[str, sp.Symbol],
-    eq_and_ineq: List[Tuple[sp.Expr, str, sp.Expr]],
-) -> Optional[Dict[str, int]]:
-    syms = [hole_syms[h] for h in holes]
-    n = len(syms)
-    A_rows, lbs, ubs = [], [], []
+def _sympy_to_z3_int(expr: sp.Expr, zvars: Dict[str, z3.ArithRef]) -> z3.ArithRef:
+    if expr.is_Integer: return z3.IntVal(int(expr))
+    if expr.is_Symbol:
+        if expr.name not in zvars: zvars[expr.name] = z3.Int(expr.name)
+        return zvars[expr.name]
+    if expr.is_Add:
+        acc = _sympy_to_z3_int(expr.args[0], zvars)
+        for a in expr.args[1:]: acc = acc + _sympy_to_z3_int(a, zvars)
+        return acc
+    if expr.is_Mul:
+        acc = _sympy_to_z3_int(expr.args[0], zvars)
+        for a in expr.args[1:]: acc = acc * _sympy_to_z3_int(a, zvars)
+        return acc
+    raise ValueError(f"Unsupported CEGIS term: {expr}")
+
+
+def _solve_holes_z3(holes: List[str], hole_syms: Dict[str, sp.Symbol], eq_and_ineq: List[Tuple[sp.Expr, str, sp.Expr]]) -> Optional[Dict[str, int]]:
+    opt = z3.Solver(); opt.set("timeout", 2000)
+    zvars: Dict[str, z3.ArithRef] = {hole_syms[h].name: z3.Int(hole_syms[h].name) for h in holes}
+    for zv in zvars.values(): opt.add(zv >= -(1 << 63), zv <= (1 << 63) - 1)
     for lhs, op, rhs in eq_and_ineq:
-        diff = sp.expand(lhs - rhs)
-        if diff.free_symbols:
-            try:
-                poly = sp.Poly(diff, *syms)
-                if poly.total_degree() > 1:
-                    return None
-            except Exception:
-                return None
-        coeffs = [float(diff.coeff(s)) for s in syms]
-        const = float(diff.subs({s: 0 for s in syms}))
-        if op == "==": A_rows.append(coeffs); lbs.append(-const); ubs.append(-const)
-        elif op == "<=": A_rows.append(coeffs); lbs.append(-np.inf); ubs.append(-const)
-        elif op == "<": A_rows.append(coeffs); lbs.append(-np.inf); ubs.append(-const - 1.0)
-        elif op == ">=": A_rows.append(coeffs); lbs.append(-const); ubs.append(np.inf)
-        elif op == ">": A_rows.append(coeffs); lbs.append(-const + 1.0); ubs.append(np.inf)
-    if not A_rows:
-        return {h: 0 for h in holes}
-    c_obj = np.ones(n, dtype=float)
-    res = milp(
-        c=c_obj,
-        integrality=np.ones(n, dtype=int),
-        bounds=Bounds(lb=-1000000.0, ub=1000000.0),
-        constraints=LinearConstraint(np.array(A_rows, dtype=float), lbs, ubs),
-    )
-    if res.status == 0 and res.x is not None:
-        return {holes[i]: int(round(res.x[i])) for i in range(n)}
+        try: lz, rz = _sympy_to_z3_int(sp.expand(lhs), zvars), _sympy_to_z3_int(sp.expand(rhs), zvars)
+        except Exception: return None
+        if op == "==": opt.add(lz == rz)
+        elif op == "!=": opt.add(lz != rz)
+        elif op == "<=": opt.add(lz <= rz)
+        elif op == "<": opt.add(lz < rz)
+        elif op == ">=": opt.add(lz >= rz)
+        elif op == ">": opt.add(lz > rz)
+        else: return None
+    if not eq_and_ineq: return {h: 0 for h in holes}
+    if opt.check() == z3.sat:
+        m = opt.model()
+        return {h: int(m.eval(zvars[hole_syms[h].name], model_completion=True).as_long()) for h in holes}
     return None


@@ -211,7 +209,7 @@
         _add_post_constraints_at_point({k: 0 for k in in_names})

     for rnd in range(1, max_rounds + 1):
-        cand = _solve_holes_milp(holes, hole_syms, constraints)
+        cand = _solve_holes_z3(holes, hole_syms, constraints)
         if cand is None:
             dt = (time.perf_counter() - t0) * 1000.0
             rec_u = f"!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS: UNSAT_NO_SOLUTION\nTARGET: @node {node.name}\nROUNDS: {rnd}\nELAPSED_MS: {dt:.3f}"
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/evals/run_evals.py b/evals/run_evals.py
--- a/evals/run_evals.py    2026-12-13 12:14:38.983060349 +0000
+++ b/evals/run_evals.py    2026-12-13 12:21:02.527620983 +0000
@@ -6,7 +6,7 @@
 from axiomc.ir import emit_l1
 from axiomc.lexer_parser import parse_l1
 from axiomc.merkle_cache import AxiomMerkleCache
-from axiomc.smt_verifier import verify_program_smt
+from axiomc.smt_verifier import is_accepted_verdict, verify_program_smt
 from axiomc.static_analyzer import analyze_program_static
 from evals.tasks import EVAL_TASKS

@@ -21,7 +21,7 @@
             if line.startswith("STAGE:"): return line.split(":", 1)[1].strip()
         return "STATIC_REJECTED"
     for r in verify_program_smt(prog):
-        if r.status != "PROVED":
+        if not is_accepted_verdict(r.status):
             for line in (r.delta_report or "").splitlines():
                 if line.startswith("STAGE:"): return line.split(":", 1)[1].strip()
             return "SMT_REJECTED"
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/evals/run_live_llm_evals.py b/evals/run_live_llm_evals.py
--- a/evals/run_live_llm_evals.py   2026-12-13 12:14:38.983323816 +0000
+++ b/evals/run_live_llm_evals.py   2026-12-13 12:23:08.465481508 +0000
@@ -24,7 +24,7 @@
 from axiomc.graph_workspace import AxiomGraphWorkspace
 from axiomc.ir import compute_node_merkle_hash, decode_l0_binary, emit_l1, encode_l0_binary, encode_l0_v2_binary
 from axiomc.lexer_parser import SyntaxErrorAxiom, parse_l1
-from axiomc.smt_verifier import verify_program_smt
+from axiomc.smt_verifier import is_accepted_verdict, verify_program_smt
 from axiomc.static_analyzer import analyze_program_static
 from axiomc.step_checker import check_partial_step
 from axiomc.synth import synthesize_program_cegis
@@ -82,20 +82,20 @@
         ),
         LiveEvalTask(
             "E15", "@verified", "Unbounded Self-Recursion Fuel Rejection",
-            "!AXIOM v0.1 @verified\n@node #rec_bad\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 10\n    POST: OUT >= 0\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #rec_bad [%1]\n    %3 = ADD [%2, n]\n    RET %3\n",
-            "!AXIOM v0.1 @verified\n@node #rec_ok\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=12, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 10\n    POST: OUT >= 0\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #rec_ok [%1]\n    %3 = ADD [%2, n]\n    RET %3\n",
+            "!AXIOM v0.1 @verified\n@node #rec_bad\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 10\n    POST: OUT >= 0 AND OUT <= n * 10\n    DECREASES: n\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #rec_bad [%1]\n    %3 = ADD [%2, n]\n    RET %3\n",
+            "!AXIOM v0.1 @verified\n@node #rec_ok\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=12, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 10\n    POST: OUT >= 0 AND OUT <= n * 10\n    DECREASES: n\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #rec_ok [%1]\n    %3 = ADD [%2, n]\n    RET %3\n",
             66, 86,
         ),
         LiveEvalTask(
             "E16", "@async", "Structured Concurrency Orphan SPAWN Rejection",
-            "!AXIOM v0.1 @async\n@node #w\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #parent_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Tasks<=2]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = SPAWN #w [x]\n    RET x\n",
-            "!AXIOM v0.1 @async\n@node #w\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #parent_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Tasks<=2]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = SPAWN #w [x]\n    %1 = AWAIT [%0]\n    RET %1\n",
+            "!AXIOM v0.1 @async\n@node #w\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #parent_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Tasks<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = SPAWN #w [x]\n    RET x\n",
+            "!AXIOM v0.1 @async\n@node #w\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n@node #parent_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Tasks<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = SPAWN #w [x]\n    %1 = AWAIT [%0]\n    RET %1\n",
             90, 115,
         ),
         LiveEvalTask(
             "E17", "@async", "Static Stream Backpressure Overflow Capture",
-            "!AXIOM v0.1 @async\n@node #bp_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Queue<=2]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = CHAN_NEW [1]\n    %1 = SEND [%0, x]\n    %2 = SEND [%0, x]\n    %3 = RECV [%0]\n    RET %3\n",
-            "!AXIOM v0.1 @async\n@node #bp_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Queue<=2]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = CHAN_NEW [2]\n    %1 = SEND [%0, x]\n    %2 = RECV [%0]\n    RET %2\n",
+            "!AXIOM v0.1 @async\n@node #bp_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Queue<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CHAN_NEW [1]\n    %1 = SEND [%0, x]\n    %2 = SEND [%0, x]\n    %3 = RECV [%0]\n    RET %3\n",
+            "!AXIOM v0.1 @async\n@node #bp_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Queue<=2]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CHAN_NEW [2]\n    %1 = SEND [%0, x]\n    %2 = RECV [%0]\n    RET %2\n",
             78, 96,
         ),
         LiveEvalTask(
@@ -106,8 +106,8 @@
         ),
         LiveEvalTask(
             "E19", "@core", "Higher-Order PAR_MAP Effectful Purity Enforcement",
-            "!AXIOM v0.1 @core\n@cap #Net\n  ALLOW: [Send]\n  DENY: [Drop]\n@node #impure_fn\n  IN: [x: Int64, net: @cap#Net]\n  OUT: Int64\n  CAPS: [#Net]\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL net.Send [x]\n    RET %0\n@node #ho_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CONSTRUCT Slice [x, 1]\n    %1 = PAR_MAP [%0, #impure_fn]\n    %2 = FOLD [%1, 0]\n    RET %2\n",
-            "!AXIOM v0.1 @core\n@node #pure_fn\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [x, 2]\n    RET %0\n@node #ho_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = CONSTRUCT Slice [x, 1]\n    %1 = PAR_MAP [%0, #pure_fn]\n    %2 = FOLD [%1, 0]\n    RET %2\n",
+            "!AXIOM v0.1 @core\n@cap #Net\n  ALLOW: [Send]\n  DENY: [Drop]\n@node #impure_fn\n  IN: [x: Int64, net: @cap#Net]\n  OUT: Int64\n  CAPS: [#Net]\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CALL net.Send [x]\n    RET %0\n@node #ho_bad\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n  BODY:\n    %0 = CONSTRUCT Slice [x, 1]\n    %1 = PAR_MAP [%0, #impure_fn]\n    %2 = FOLD [%1, 0]\n    RET %2\n",
+            "!AXIOM v0.1 @core\n@node #pure_fn\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0 AND OUT <= 2000000\n  BODY:\n    %0 = MUL [x, 2]\n    RET %0\n@node #ho_ok\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = CONSTRUCT Slice [x, 1]\n    %1 = PAR_MAP [%0, #pure_fn]\n    %2 = FOLD [%1, 0]\n    RET %2\n",
             86, 108,
         ),
         LiveEvalTask(
@@ -156,7 +156,7 @@
     if st:
         return False, "\n".join(st)
     for r in verify_program_smt(prog):
-        if r.status != "PROVED":
+        if not is_accepted_verdict(r.status):
             return False, (r.delta_report or "SMT_REJECTED")
     return True, "PROVED"

diff -ruN '--exclude=.git' '--exclude=__pycache__' a/evals/tasks.py b/evals/tasks.py
--- a/evals/tasks.py    2026-12-13 12:14:38.983505704 +0000
+++ b/evals/tasks.py    2026-12-13 12:21:02.527274363 +0000
@@ -9,8 +9,8 @@

 EVAL_TASKS: List[EvalTask] = [
     EvalTask("E01_negative_payout", "Forgets floor at 0 when fee + discount > amount", False, False, 36, 48, "SPEC_TEST_VECTOR_CHECK",
-        "!AXIOM v0.1 @core\n@node #payout\n  IN: [amt: Int64, fee: Int64, disc: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: amt >= 0 AND fee >= 0 AND disc >= 0\n    POST: OUT >= 0\n    TEST: [100, 60, 60] => 0\n  BODY:\n    %0 = VAL amt - fee - disc\n    RET %0\n",
-        "!AXIOM v0.1 @core\n@node #payout\n  IN: [amt: Int64, fee: Int64, disc: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: amt >= 0 AND fee >= 0 AND disc >= 0\n    POST: OUT >= 0\n    TEST: [100, 60, 60] => 0\n  BODY:\n    %0 = VAL max(0, amt - fee - disc)\n    RET %0\n"),
+        "!AXIOM v0.1 @core\n@node #payout\n  IN: [amt: Int64, fee: Int64, disc: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: amt >= 0 AND amt <= 1000000 AND fee >= 0 AND fee <= 1000000 AND disc >= 0 AND disc <= 1000000\n    POST: OUT >= 0\n    TEST: [100, 60, 60] => 0\n  BODY:\n    %0 = VAL amt - fee - disc\n    RET %0\n",
+        "!AXIOM v0.1 @core\n@node #payout\n  IN: [amt: Int64, fee: Int64, disc: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: amt >= 0 AND amt <= 1000000 AND fee >= 0 AND fee <= 1000000 AND disc >= 0 AND disc <= 1000000\n    POST: OUT >= 0\n    TEST: [100, 60, 60] => 0\n  BODY:\n    %0 = VAL max(0, amt - fee - disc)\n    RET %0\n"),
     EvalTask("E02_div_by_zero", "Divides by unguarded count == 0", False, False, 32, 40, "SMT_TOTAL_DIV_CHECK",
         "!AXIOM v0.1 @verified\n@node #avg\n  IN: [total: Int64, count: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: total >= 0 AND count >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = DIV [total, count]\n    RET %0\n",
         "!AXIOM v0.1 @verified\n@node #avg\n  IN: [total: Int64, count: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: total >= 0 AND count >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = GUARD (count > 0) ELSE RET 0\n    %1 = DIV [total, count]\n    RET %1\n"),
@@ -19,23 +19,23 @@
         '!AXIOM v0.1 @stochastic\n@cap #Ledger\n  ALLOW: [Pay]\n  DENY: [Delete]\n@infer #extract_amt\n  IN: [txt: Str<Origin:External>]\n  OUT: Int64<Origin:Model, Conf>=0.95>\n  MODEL: Fast\n  BUDGET: [Latency<=15ms]\n  PROMPT: "Extract amount"\n  VERIFY: OUT >= 0\n  FALLBACK: 0\n@node #auto_pay\n  IN: [txt: Str<Origin:External>, l: @cap#Ledger]\n  OUT: Int64\n  CAPS: [#Ledger]\n  BUDGET: [Latency<=30ms, Calls<=1]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = INFER #extract_amt [txt]\n    %1 = GATE %0 REQUIRE (Conf>=0.95) ELSE RET 0\n    %2 = CALL l.Pay [%1]\n    RET %2\n'),
     EvalTask("E04_non_exhaustive_match", "Omits Free variant in MATCH arms", False, True, 38, 52, "MATCH_EXHAUSTIVENESS_CHECK",
         "!AXIOM v0.1 @core\n@type #Mode\n  BASE: Union[Flat: Int64, Pct: Int64, Free: Int64]\n@node #price\n  IN: [m: #Mode, base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: base >= 100\n  BODY:\n    %0 = MATCH m [Flat(f) => base - f, Pct(p) => base - p]\n    RET %0\n",
-        "!AXIOM v0.1 @core\n@type #Mode\n  BASE: Union[Flat: Int64, Pct: Int64, Free: Int64]\n@node #price\n  IN: [m: #Mode, base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: base >= 100\n  BODY:\n    %0 = MATCH m [Flat(f) => base - f, Pct(p) => base - p, Free(z) => z]\n    RET %0\n"),
+        "!AXIOM v0.1 @core\n@type #Mode\n  BASE: Union[Flat: Int64, Pct: Int64, Free: Int64]\n@node #price\n  IN: [m: #Mode, base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: base >= 100\n  BODY:\n    %0 = MATCH m [Flat(f) => base - f, Pct(p) => base - p, Free(z) => z]\n    RET %0\n"),
     EvalTask("E05_reward_hacking_const0", "Lazy model emits CONST 0 to cheat weak range POST", False, False, 34, 44, "SPEC_TEST_VECTOR_CHECK",
         "!AXIOM v0.1 @core\n@node #fee\n  IN: [gross: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: gross >= 1000 AND gross <= 50000\n    POST: OUT >= 0 AND OUT <= 500\n    TEST: [10000] => 100\n  BODY:\n    %0 = CONST 0\n    RET %0\n",
         "!AXIOM v0.1 @core\n@node #fee\n  IN: [gross: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: gross >= 1000 AND gross <= 50000\n    POST: OUT >= 0 AND OUT <= 500\n    TEST: [10000] => 100\n  BODY:\n    %0 = DIV [gross, 100]\n    RET %0\n"),
     EvalTask("E06_capability_escalation", "Calls forbidden DENY operation from pure capsule", False, False, 38, 48, "CAPABILITY_CHECK",
         "!AXIOM v0.1 @core\n@cap #Net\n  ALLOW: [ReadLocal]\n  DENY: [NetworkExternal]\n@node #pure_calc\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = CALL net.NetworkExternal [x]\n    RET %0\n",
-        "!AXIOM v0.1 @core\n@cap #Net\n  ALLOW: [ReadLocal]\n  DENY: [NetworkExternal]\n@node #pure_calc\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"),
+        "!AXIOM v0.1 @core\n@cap #Net\n  ALLOW: [ReadLocal]\n  DENY: [NetworkExternal]\n@node #pure_calc\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"),
     EvalTask("E07_record_field_typo", "Hallucinates nonexistent Record field taxes instead of tax", False, True, 40, 50, "TYPE_CHECK",
         "!AXIOM v0.1 @core\n@type #Inv\n  BASE: Record[net: Int64, tax: Int64]\n@node #tot\n  IN: [n: Int64, t: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: n >= 0 AND t >= 0\n  BODY:\n    %0 = CONSTRUCT #Inv [net: n, tax: t]\n    %1 = PROJECT [%0, net]\n    %2 = PROJECT [%0, taxes]\n    %3 = ADD [%1, %2]\n    RET %3\n",
-        "!AXIOM v0.1 @core\n@type #Inv\n  BASE: Record[net: Int64, tax: Int64]\n@node #tot\n  IN: [n: Int64, t: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: n >= 0 AND t >= 0\n  BODY:\n    %0 = CONSTRUCT #Inv [net: n, tax: t]\n    %1 = PROJECT [%0, net]\n    %2 = PROJECT [%0, tax]\n    %3 = ADD [%1, %2]\n    RET %3\n"),
+        "!AXIOM v0.1 @core\n@type #Inv\n  BASE: Record[net: Int64, tax: Int64]\n@node #tot\n  IN: [n: Int64, t: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 1000000 AND t >= 0 AND t <= 1000000\n  BODY:\n    %0 = CONSTRUCT #Inv [net: n, tax: t]\n    %1 = PROJECT [%0, net]\n    %2 = PROJECT [%0, tax]\n    %3 = ADD [%1, %2]\n    RET %3\n"),
     EvalTask("E08_type_rule_violation", "Subtracts fee without preserving @type RULE: self >= 1", False, False, 36, 46, "SMT_SPEC_CHECK",
         "!AXIOM v0.1 @verified\n@type #PositiveBRL\n  BASE: Int64\n  RULE: self >= 1\n@node #deduct\n  IN: [amt: #PositiveBRL]\n  OUT: #PositiveBRL\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = SUB [amt, 5]\n    RET %0\n",
         "!AXIOM v0.1 @verified\n@type #PositiveBRL\n  BASE: Int64\n  RULE: self >= 1\n@node #deduct\n  IN: [amt: #PositiveBRL]\n  OUT: #PositiveBRL\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = VAL max(1, amt - 5)\n    RET %0\n"),
     EvalTask("E09_buggy_refactor_equiv", "Refactors x + x + y into buggy 3 * a + b", False, False, 46, 54, "EQUIV_SMT_CHECK",
-        "!AXIOM v0.1 @verified\n@node #old_fn\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fn\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0\n  BODY:\n    %0 = MUL [a, 3]\n    %1 = ADD [%0, b]\n    RET %1\n@equiv #old_fn #new_fn\n",
-        "!AXIOM v0.1 @verified\n@node #old_fn\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fn\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0\n  BODY:\n    %0 = MUL [a, 2]\n    %1 = ADD [%0, b]\n    RET %1\n@equiv #old_fn #new_fn\n"),
-    EvalTask("E10_nonlinear_prooftier", "Attempts non-linear w * h under SMT_PROVED without declaring tier", False, False, 36, 42, "SMT_UNKNOWN_FAIL_CLOSED",
+        "!AXIOM v0.1 @verified\n@node #old_fn\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fn\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [a, 3]\n    %1 = ADD [%0, b]\n    RET %1\n@equiv #old_fn #new_fn\n",
+        "!AXIOM v0.1 @verified\n@node #old_fn\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fn\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [a, 2]\n    %1 = ADD [%0, b]\n    RET %1\n@equiv #old_fn #new_fn\n"),
+    EvalTask("E10_nonlinear_prooftier", "Attempts non-linear w * h under SMT_PROVED without declaring tier", False, False, 36, 42, "SMT_ARITH_OVERFLOW_CHECK",
         "!AXIOM v0.1 @verified\n@node #area\n  IN: [w: Int64, h: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: w >= 0 AND h >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [w, h]\n    RET %0\n",
         "!AXIOM v0.1 @verified\n@node #area\n  IN: [w: Int64, h: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: FUZZ_100K\n  SPEC:\n    PRE: w >= 0 AND h >= 0\n    POST: OUT >= 0\n    TEST: [6, 7] => 42\n  BODY:\n    %0 = MUL [w, h]\n    RET %0\n"),
 ]
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/examples/async_streams_persist/lru_counter_service.ax b/examples/async_streams_persist/lru_counter_service.ax
--- a/examples/async_streams_persist/lru_counter_service.ax 2026-12-13 12:14:38.983673040 +0000
+++ b/examples/async_streams_persist/lru_counter_service.ax 2026-12-13 12:17:41.119724491 +0000
@@ -14,7 +14,7 @@
     %2 = SEND [%1, weight]
     %3 = RECV [%1]
     %4 = PERSIST_LOAD [key_slot]
-    %5 = GUARD (%4 >= 0) ELSE RET Rejected(0)
+    %5 = GUARD (%4 >= 0 AND %4 <= 1000000000) ELSE RET Rejected(0)
     %6 = PERSIST_DELTA [key_slot, %3]
     %7 = PERSIST_DELTA [4, 1]
     RET %6
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/examples/async_streams_persist/stream_pipeline.ax b/examples/async_streams_persist/stream_pipeline.ax
--- a/examples/async_streams_persist/stream_pipeline.ax 2026-12-13 12:14:38.983944602 +0000
+++ b/examples/async_streams_persist/stream_pipeline.ax 2026-12-13 12:17:41.119839251 +0000
@@ -32,7 +32,7 @@
     %8 = RECV [%4]
     %9 = ADD [%7, %8]
     %10 = PERSIST_LOAD [0]
-    %11 = GUARD (%10 >= 0) ELSE RET 0
+    %11 = GUARD (%10 >= 0 AND %10 <= 1000000000) ELSE RET 0
     %12 = PERSIST_DELTA [0, %9]
     %13 = PERSIST_DELTA [1, 1]
     %14 = GUARD (accept_tx == 1) ELSE RET Rejected(0)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/examples/multitheory_synth/hybrid_pipeline.ax b/examples/multitheory_synth/hybrid_pipeline.ax
--- a/examples/multitheory_synth/hybrid_pipeline.ax 2026-12-13 12:14:38.985149007 +0000
+++ b/examples/multitheory_synth/hybrid_pipeline.ax 2026-12-13 12:17:41.119991101 +0000
@@ -47,6 +47,6 @@
     %5 = SEND [%4, %3]
     %6 = RECV [%4]
     %7 = PERSIST_LOAD [0]
-    %8 = GUARD (%7 >= 0) ELSE RET Rejected(0)
+    %8 = GUARD (%7 >= 0 AND %7 <= 1000000000) ELSE RET Rejected(0)
     %9 = PERSIST_DELTA [0, %6]
     RET %9
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/examples/numeric_fuel_domains/fuel_accumulator.ax b/examples/numeric_fuel_domains/fuel_accumulator.ax
--- a/examples/numeric_fuel_domains/fuel_accumulator.ax 2026-12-13 12:14:38.985591554 +0000
+++ b/examples/numeric_fuel_domains/fuel_accumulator.ax 2026-12-13 12:17:41.120134461 +0000
@@ -8,7 +8,8 @@
   SPEC:
     PRE: n >= 0 AND n <= 50
     POST: OUT >= 0
-    INV: acc >= 0 AND i >= 0 AND i <= n
+    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n
+    DECREASES: n - i
     TEST: [10] => 55
   BODY:
     %0 = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/examples/structured_data_infer/invoice_pipeline.ax b/examples/structured_data_infer/invoice_pipeline.ax
--- a/examples/structured_data_infer/invoice_pipeline.ax    2026-12-13 12:14:38.986231718 +0000
+++ b/examples/structured_data_infer/invoice_pipeline.ax    2026-12-13 12:17:41.120275831 +0000
@@ -53,8 +53,8 @@
   CAPS: []
   BUDGET: [Latency<=2ms, Mem<=4KB]
   SPEC:
-    PRE: acc >= 0 AND x >= 0
-    POST: OUT >= acc
+    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
+    POST: OUT >= acc AND OUT <= acc + x
   BODY:
     %0 = ADD [acc, x]
     RET %0
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/examples/structured_data_infer/run_phase13_showcase.py b/examples/structured_data_infer/run_phase13_showcase.py
--- a/examples/structured_data_infer/run_phase13_showcase.py    2026-12-13 12:14:38.986424129 +0000
+++ b/examples/structured_data_infer/run_phase13_showcase.py    2026-12-13 12:17:41.120417351 +0000
@@ -72,8 +72,8 @@
   CAPS: []
   BUDGET: [Latency<=2ms, Mem<=4KB]
   SPEC:
-    PRE: acc >= 0 AND x >= 0
-    POST: OUT >= acc
+    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
+    POST: OUT >= acc AND OUT <= acc + x
   BODY:
     %0 = ADD [acc, x]
     RET %0
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/pyproject.toml b/pyproject.toml
--- a/pyproject.toml    2026-12-13 12:14:38.931226240 +0000
+++ b/pyproject.toml    2026-12-13 12:14:39.064338606 +0000
@@ -10,12 +10,12 @@
 requires-python = ">=3.10"
 license = {text = "Apache-2.0 OR MIT"}
 authors = [{name = "AXIOM-0 Contributors"}]
-dependencies = ["numpy>=1.22", "scipy>=1.9", "sympy>=1.11"]
+dependencies = ["z3-solver>=4.13.4.0", "numpy>=1.22", "scipy>=1.9", "sympy>=1.11"]

 [project.optional-dependencies]
-smt = ["z3-solver>=4.12.0"]
+smt = ["z3-solver>=4.13.4.0"]
 docs = ["mkdocs-material>=9.5.0"]
-dev = ["pytest>=7.0", "z3-solver>=4.12.0", "mkdocs-material>=9.5.0"]
+dev = ["pytest>=7.0", "z3-solver>=4.13.4.0", "mkdocs-material>=9.5.0"]

 [project.scripts]
 axiom = "axiomc.cli:main"
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/requirements.lock b/requirements.lock
--- a/requirements.lock 1970-01-01 00:00:00.000000000 +0000
+++ b/requirements.lock 2026-12-13 12:14:39.064466317 +0000
@@ -0,0 +1,9 @@
+# AXIOM-0 v0.9.0-alpha (Phase 19 AX-SOUND-SMT) — Hash-Pinned Dependency Lockfile
+# Install with: pip install --require-hashes -r requirements.lock
+# Reference native Linux x86_64 archive SHA-256 (z3-4.13.4-x64-glibc-2.35.zip):
+#   93f91f9c6f4a00a041c19fc7a74adc1f441c8244ce70d486e19abcd89c6a014b
+
+z3-solver==4.13.4.0 \
+    --hash=sha256:9862ebba28eed8bfaf8ebcc85ccfb94ac6cfca0b731cfbb74b6ba0ca96a0da46 \
+    --hash=sha256:a6ef38b2f5bc76d508d38d8c52525bf7fd7ee21cd6fa5b1263cf18fe34fb4328 \
+    --hash=sha256:93f91f9c6f4a00a041c19fc7a74adc1f441c8244ce70d486e19abcd89c6a014b
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/spec/axiom0_v0.1.gbnf b/spec/axiom0_v0.1.gbnf
--- a/spec/axiom0_v0.1.gbnf 2026-12-13 12:14:38.988571730 +0000
+++ b/spec/axiom0_v0.1.gbnf 2026-12-13 12:14:39.064591719 +0000
@@ -1,4 +1,4 @@
-# AXIOM-0 v0.1 Official GBNF Grammar (Strict LL(1) for Constrained Decoding — v1.3.0)
+# AXIOM-0 v0.1 Official GBNF Grammar (Strict LL(1) for Constrained Decoding — v0.9.0-alpha Phase 19)
 root ::= header nl decl+
 header ::= "!AXIOM v0.1 " profile
 profile ::= "@core" | "@edge" | "@stochastic" | "@verified" | "@systems" | "@tensor" | "@finance" | "@async" | "@multitheory"
@@ -10,12 +10,12 @@
 hole-decl ::= "?hole " hash-id nl " IN: [" param-list? "]" nl " OUT: " type-expr nl " CAPS: [" hash-id-list? "]" nl " BUDGET: [" budget-list "]" nl (" DOMAIN: " profile nl)? (" TIER: " tier nl)? spec-block
 fill-decl ::= "@fill " hash-id " BY " ident "[" expr "]" nl body-block
 equiv-decl ::= "@equiv " hash-id " " hash-id nl
-tier ::= "SMT_PROVED" | "FUZZ_100K" | "RUNTIME_CHECKED"
-spec-block ::= " SPEC:" nl (" PRE: " bool-expr nl)* (" POST: " bool-expr nl)* (" INV: " bool-expr nl)* (" TEST: " expr nl)*
+tier ::= "SMT_PROVED" | "FUZZ_BOUNDED" | "FUZZ_100K" | "RUNTIME_CHECKED"
+spec-block ::= " SPEC:" nl (" PRE: " bool-expr nl)* (" POST: " bool-expr nl)* (" INV: " bool-expr nl)* (" DECREASES: " expr nl)* (" TEST: " expr nl)*
 body-block ::= " BODY:" nl (" " reg " = " opcode " " expr nl)+ " RET " expr nl
-opcode ::= "VAL" | "CONST" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR" | "GUARD" | "MATCH" | "MAP" | "FILTER" | "FOLD" | "PAR_MAP" | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE" | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT" | "LEN" | "SLICE" | "CONCAT" | "FIND" | "PARSE_INT" | "BYTES_VIEW" | "BV_TO_INT" | "INT_TO_DEC" | "DEC_TO_FLOAT"
+opcode ::= "VAL" | "CONST" | "CONSTRUCT" | "PROJECT" | "UPDATE_LINEAR" | "GUARD" | "MATCH" | "MAP" | "FILTER" | "FOLD" | "PAR_MAP" | "CALL" | "STATE_DELTA" | "INFER" | "GATE" | "HOLE" | "ADD" | "SUB" | "MUL" | "DIV" | "EQ" | "LT" | "GT" | "LOOP" | "LEN" | "SLICE" | "CONCAT" | "FIND" | "PARSE_INT" | "BYTES_VIEW" | "BV_TO_INT" | "INT_TO_DEC" | "DEC_TO_FLOAT"
 hash-id ::= "#" [a-zA-Z_][a-zA-Z0-9_]*
-reg ::= "%" [0-9]+
+reg ::= "%" ([a-z][a-z0-9_]* | [0-9]+)
 ident ::= [a-zA-Z_][a-zA-Z0-9_.]*
 ident-list ::= ident (", " ident)*
 hash-id-list ::= hash-id (", " hash-id)*
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/adversarial/test_p0_regression_matrix.py b/tests/adversarial/test_p0_regression_matrix.py
--- a/tests/adversarial/test_p0_regression_matrix.py    2026-12-13 12:14:38.992282515 +0000
+++ b/tests/adversarial/test_p0_regression_matrix.py    2026-12-13 12:17:41.119468541 +0000
@@ -123,7 +123,6 @@
     # =========================================================================
     # PHASE 19 (`AX-SOUND-SMT`) — FROZEN FAILING REGRESSIONS
     # =========================================================================
-    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
     def test_P0_03_weak_tiers_never_emit_PROVED_and_zero_sample_fuzz_rejected(self):
         """P0-03: RUNTIME_CHECKED must not return status=='PROVED'; 0-sample FUZZ_100K must reject."""
         rt_src = "!AXIOM v0.1 @verified\n@node #rt_lie\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n"
@@ -131,19 +130,16 @@
         self.assertNotEqual(verify_program_smt(parse_l1(rt_src))[0].status, "PROVED")
         self.assertEqual(verify_program_smt(parse_l1(fz_src))[0].status, "REJECTED")

-    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
     def test_P0_04_vacuous_pre_and_empty_program_rejected(self):
         """P0-04: Contradictory PRE (x > 0 AND x < 0) and empty programs must be REJECTED."""
         vac_src = "!AXIOM v0.1 @verified\n@node #vac\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x > 0 AND x < 0\n    POST: OUT >= 999999\n  BODY:\n    %0 = CONST 0\n    RET %0\n"
         self.assertEqual(verify_program_smt(parse_l1(vac_src))[0].status, "REJECTED")

-    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
     def test_P0_05_int64_overflow_rejected_by_bit_precise_smt(self):
         """P0-05: Unbounded `ADD [x, 1]` with `POST: OUT > x` must be REJECTED due to INT64_MAX overflow."""
         ovf_src = "!AXIOM v0.1 @verified\n@node #ovf\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT > x\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
         self.assertEqual(verify_program_smt(parse_l1(ovf_src))[0].status, "REJECTED")

-    @unittest.expectedFailure  # Target: Phase 19 (AX-SOUND-SMT)
     def test_P0_06_emit_c_and_emit_wat_reject_unverified_program(self):
         """P0-06: CLI `emit-c` and `emit-wat` must fail-closed on a capsule with false POST."""
         bad = os.path.join(self.tmp, "false_post.ax")
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/adversarial/test_phase19_sound_smt_suite.py b/tests/adversarial/test_phase19_sound_smt_suite.py
--- a/tests/adversarial/test_phase19_sound_smt_suite.py 1970-01-01 00:00:00.000000000 +0000
+++ b/tests/adversarial/test_phase19_sound_smt_suite.py 2026-12-13 12:17:41.119592061 +0000
@@ -0,0 +1,135 @@
+"""
+Phase 19 (`AX-SOUND-SMT`) Dedicated Soundness & Verification Suite (`tests/adversarial/test_phase19_sound_smt_suite.py`).
+"""
+import os, shutil, subprocess, sys, tempfile, unittest
+
+REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
+if REPO_ROOT not in sys.path:
+    sys.path.insert(0, REPO_ROOT)
+
+import z3
+from axiomc.codegen_x86_64 import generate_x86_64_elf
+from axiomc.ir import decode_l0_binary, encode_l0_v2_binary
+from axiomc.lexer_parser import parse_l1
+from axiomc.smt_verifier import is_accepted_verdict, verify_program_smt
+import axiomc.smt_verifier as smt_mod
+
+
+class TestPhase19SoundSMTSuite(unittest.TestCase):
+    def setUp(self):
+        self.tmp = tempfile.mkdtemp(prefix="ax_p19_test_")
+
+    def tearDown(self):
+        shutil.rmtree(self.tmp, ignore_errors=True)
+
+    def test_01_mandatory_z3_lockfile_and_zero_milp_fallback(self):
+        self.assertEqual(z3.get_version_string(), "4.13.4")
+        with open(os.path.join(REPO_ROOT, "pyproject.toml"), encoding="utf-8") as _f:
+            self.assertIn("z3-solver>=4.13.4.0", _f.read())
+        lock_p = os.path.join(REPO_ROOT, "requirements.lock")
+        self.assertTrue(os.path.exists(lock_p))
+        with open(lock_p, encoding="utf-8") as _f:
+            lock_txt = _f.read()
+        self.assertIn("z3-solver==4.13.4.0", lock_txt)
+        self.assertIn("--hash=sha256:", lock_txt)
+        for mod_rel in ("axiomc/smt_verifier.py", "axiomc/multi_theory.py", "axiomc/synth.py"):
+            with open(os.path.join(REPO_ROOT, mod_rel), encoding="utf-8") as _f:
+                src = _f.read()
+            self.assertNotIn("scipy.optimize", src, f"Forbidden scipy.optimize fallback in {mod_rel}")
+            self.assertNotIn("HAS_Z3 = False", src, f"Forbidden HAS_Z3=False fallback in {mod_rel}")
+
+    def test_02_bit_precise_int64_overflow_and_div_min_neg1_rejected(self):
+        for nm, pre, line in [
+            ("add_ovf", "PRE: x >= 0", "%0 = ADD [x, 1]"),
+            ("sub_ovf", "PRE: x <= 0", "%0 = SUB [x, 1]"),
+            ("mul_ovf", "PRE: x >= 0", "%0 = MUL [x, 2]"),
+            ("div_min", "PRE: b != 0", "%0 = DIV [a, b]"),
+            ("neg_min", "PRE: x <= 0", "%0 = VAL -x"),
+        ]:
+            params = "[a: Int64, b: Int64]" if nm == "div_min" else "[x: Int64]"
+            src = f"!AXIOM v0.1 @verified\n@node #{nm}\n  IN: {params}\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    {pre}\n    POST: OUT == OUT\n  BODY:\n    {line}\n    RET %0\n"
+            r = verify_program_smt(parse_l1(src))[0]
+            self.assertEqual(r.status, "REJECTED")
+            self.assertIn("SMT_ARITH_OVERFLOW_CHECK", r.delta_report or "")
+        safe_src = "!AXIOM v0.1 @verified\n@node #safe_add\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT > x\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
+        r_ok = verify_program_smt(parse_l1(safe_src))[0]
+        self.assertEqual(r_ok.status, "PROVED", r_ok.delta_report)
+        self.assertIn("(set-logic QF_BV)", r_ok.smtlib2_script)
+
+    def test_03_finance_bitvec128_exact_dmul_ddiv(self):
+        fin_ok = "!AXIOM v0.1 @finance\n@node #vat_ok\n  IN: [net: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: net >= 0.00 AND net <= 100000.00\n    POST: OUT >= 0.00 AND OUT <= 115000.00\n    TEST: [10000] => 11500\n  BODY:\n    %0 = DMUL [net, 1.15]\n    RET %0\n"
+        r_ok = verify_program_smt(parse_l1(fin_ok))[0]
+        self.assertEqual(r_ok.status, "PROVED", r_ok.delta_report)
+        self.assertEqual(r_ok.engine, "Z3-QF_BV-Decimal128")
+        fin_ovf = "!AXIOM v0.1 @finance\n@node #vat_ovf\n  IN: [net: Decimal<2>]\n  OUT: Decimal<2>\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: net >= 0.00\n    POST: OUT >= 0.00\n  BODY:\n    %0 = DMUL [net, 2.00]\n    RET %0\n"
+        self.assertEqual(verify_program_smt(parse_l1(fin_ovf))[0].status, "REJECTED")
+
+    def test_04_full_boolean_logic_and_non_vacuity_and_completeness(self):
+        bool_ok = "!AXIOM v0.1 @verified\n@node #or_not\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: (x >= 10 AND x <= 20) OR (x >= 50 AND x <= 60)\n    POST: NOT (x < 10) AND (OUT >= 11 OR OUT <= 61)\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
+        self.assertEqual(verify_program_smt(parse_l1(bool_ok))[0].status, "PROVED")
+        r_emp = verify_program_smt(parse_l1("!AXIOM v0.1 @core\n@type #T\n  BASE: Int64\n"))[0]
+        self.assertEqual(r_emp.status, "REJECTED")
+        self.assertIn("EMPTY_MODULE_REJECTED", r_emp.delta_report or "")
+        no_post = "!AXIOM v0.1 @verified\n@node #nopost\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n  BODY:\n    %0 = VAL x\n    RET %0\n"
+        r_np = verify_program_smt(parse_l1(no_post))[0]
+        self.assertEqual(r_np.status, "REJECTED")
+        self.assertIn("MISSING_POST_IN_VERIFIED_CAPSULE", r_np.delta_report or "")
+
+    def test_05_honest_disjoint_verdicts_and_x86_64_runtime_post_trap_1010(self):
+        fz_ok = "!AXIOM v0.1 @core\n@node #area_fz\n  IN: [w: Int64, h: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: FUZZ_BOUNDED\n  SPEC:\n    PRE: w >= 0 AND h >= 0\n    POST: OUT >= 0\n    TEST: [6, 7] => 42\n  BODY:\n    %0 = MUL [w, h]\n    RET %0\n"
+        r_fz = verify_program_smt(parse_l1(fz_ok))[0]
+        self.assertEqual(r_fz.status, "FUZZ_BOUNDED_5K_OK")
+        self.assertTrue(is_accepted_verdict(r_fz.status))
+        self.assertGreaterEqual(r_fz.obligations_checked, 1000)
+        rt_src = "!AXIOM v0.1 @core\n@node #rt_x86\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n"
+        prog_rt = parse_l1(rt_src)
+        r_rt = verify_program_smt(prog_rt)[0]
+        self.assertEqual((r_rt.status, r_rt.obligations_checked), ("RUNTIME_CHECKED_ONLY", 0))
+        elf_p = os.path.join(self.tmp, "rt_post_x86")
+        with open(elf_p, "wb") as f: f.write(generate_x86_64_elf(prog_rt).elf_bytes)
+        os.chmod(elf_p, 0o755)
+        ok_run = subprocess.run([elf_p, "150"], capture_output=True, text=True)
+        bad_run = subprocess.run([elf_p, "42"], capture_output=True, text=True)
+        self.assertEqual((ok_run.returncode, ok_run.stdout.strip()), (0, "OK(val=150, err=0)"))
+        self.assertEqual((bad_run.returncode, bad_run.stdout.strip()), (1, "ERR(val=42, err=1010)"))
+
+    def test_06_decreases_termination_for_inductive_loop_and_self_recursion_and_l0v2_roundtrip(self):
+        lp_no_dec = "!AXIOM v0.1 @verified\n@node #lp_nd\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=50, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 50\n    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n\n    POST: OUT >= 0\n  BODY:\n    %0 = LOOP [i: 0, acc: 0] WHILE (i < n) STEP [i: i + 1, acc: acc + i + 1] YIELD acc\n    RET %0\n"
+        self.assertEqual(verify_program_smt(parse_l1(lp_no_dec))[0].status, "REJECTED")
+        prog_dec = parse_l1(lp_no_dec.replace("POST: OUT >= 0", "POST: OUT >= 0\n    DECREASES: n - i"))
+        self.assertEqual(verify_program_smt(prog_dec)[0].status, "PROVED")
+        self.assertEqual(decode_l0_binary(encode_l0_v2_binary(prog_dec)).nodes[0].spec.decreases, ["n - i"])
+        rec_exact = "!AXIOM v0.1 @verified\n@node #tri\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Steps<=15, Latency<=5ms]\n  SPEC:\n    PRE: n >= 0 AND n <= 15\n    POST: OUT >= 0 AND OUT <= n * 15\n    DECREASES: n\n  BODY:\n    %0 = GUARD (n > 0) ELSE RET 0\n    %1 = SUB [n, 1]\n    %2 = CALL #tri [%1]\n    %3 = ADD [n, %2]\n    RET %3\n"
+        self.assertEqual(verify_program_smt(parse_l1(rec_exact))[0].status, "PROVED")
+        self.assertEqual(verify_program_smt(parse_l1(rec_exact.replace("DECREASES: n", "DECREASES: n + 100")))[0].status, "REJECTED")
+
+    def test_07_assume_guarantee_rejects_smt_proved_calling_runtime_checked_callee(self):
+        src = (
+            "!AXIOM v0.1 @core\n"
+            "@node #weak_callee\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 100\n  BODY:\n    %0 = VAL x\n    RET %0\n"
+            "@node #strong_caller\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  TIER: SMT_PROVED\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 100\n  BODY:\n    %0 = CALL #weak_callee [x]\n    RET %0\n"
+        )
+        res = verify_program_smt(parse_l1(src))
+        self.assertEqual((res[0].status, res[1].status), ("RUNTIME_CHECKED_ONLY", "REJECTED"))
+        self.assertIn("SMT_ASSUME_GUARANTEE_TIER_CHECK", res[1].delta_report or "")
+
+    def test_08_emit_gates_block_unverified_program_across_all_emitters(self):
+        bad = os.path.join(self.tmp, "bad_emit.ax")
+        with open(bad, "w", encoding="utf-8") as f:
+            f.write("!AXIOM v0.1 @verified\n@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 999\n  BODY:\n    %0 = CONST 0\n    RET %0\n")
+        for cmd in (["emit-c", bad], ["emit-wat", bad], ["emit-wit", bad], ["emit-wgsl", "--experimental-target", bad], ["emit-cuda", "--experimental-target", bad]):
+            self.assertNotEqual(subprocess.run([sys.executable, "-B", "-m", "axiomc.cli"] + cmd, cwd=REPO_ROOT, capture_output=True, text=True).returncode, 0)
+
+    def test_09_timeout_returns_unknown_timeout_fail_closed(self):
+        orig_cap = smt_mod.Z3_CAPSULE_TIMEOUT_MS
+        try:
+            smt_mod.Z3_CAPSULE_TIMEOUT_MS = 0
+            r = verify_program_smt(parse_l1("!AXIOM v0.1 @verified\n@node #t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 10\n    POST: OUT >= 1\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"))[0]
+            self.assertEqual(r.status, "UNKNOWN_TIMEOUT")
+            self.assertFalse(is_accepted_verdict(r.status))
+        finally:
+            smt_mod.Z3_CAPSULE_TIMEOUT_MS = orig_cap
+
+
+if __name__ == "__main__":
+    unittest.main()
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_adversarial_redteam.py b/tests/test_adversarial_redteam.py
--- a/tests/test_adversarial_redteam.py 2026-12-13 12:14:38.988754667 +0000
+++ b/tests/test_adversarial_redteam.py 2026-12-13 12:17:41.120563401 +0000
@@ -23,7 +23,7 @@
             generate_c11_module(ProgramAST("v0.1", "@core", nodes=[NodeDecl("#b", [("x", "Int64")], "Int64", spec=SpecBlock(), body=[Instruction("%0", "VAL", 'system("id")')], ret_expr="%0")]))

     def test_02_asan_ubsan_memory_and_arith_traps(self):
-        src = "!AXIOM v0.1 @core\n@node #st\n  IN: [n: Int64, a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Mem<=256B]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = CONSTRUCT Fill[n, 3]\n    %1 = MAP [%0, 2, 1]\n    %2 = PROJECT [%0, 0]\n    %3 = GUARD (%2 == 3 OR n == 0) ELSE RET 0\n    %4 = UPDATE_LINEAR [%1, 0, 10]\n    %5 = FOLD [%4, 0]\n    %6 = ADD [%5, a]\n    %7 = GUARD (b != 0) ELSE RET 0\n    %8 = DIV [%6, b]\n    RET %8\n"
+        src = "!AXIOM v0.1 @core\n@node #st\n  IN: [n: Int64, a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=10ms, Mem<=256B]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = CONSTRUCT Fill[n, 3]\n    %1 = MAP [%0, 2, 1]\n    %2 = PROJECT [%0, 0]\n    %3 = GUARD (%2 == 3 OR n == 0) ELSE RET 0\n    %4 = UPDATE_LINEAR [%1, 0, 10]\n    %5 = FOLD [%4, 0]\n    %6 = ADD [%5, a]\n    %7 = GUARD (b != 0) ELSE RET 0\n    %8 = DIV [%6, b]\n    RET %8\n"
         elf = os.path.join(self.tmp_dir, "st_asan")
         build_standalone_elf(src, elf, extra_cflags=["-fsanitize=address,undefined", "-fno-omit-frame-pointer"])
         r1 = subprocess.run([elf, "8", "41", "2"], capture_output=True, text=True, check=True)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase10_async_streams_persist_suite.py b/tests/test_phase10_async_streams_persist_suite.py
--- a/tests/test_phase10_async_streams_persist_suite.py 2026-12-13 12:14:38.988960420 +0000
+++ b/tests/test_phase10_async_streams_persist_suite.py 2026-12-13 12:17:41.123374652 +0000
@@ -181,7 +181,7 @@
   BUDGET: [Latency<=2ms, Mem<=4KB]
   SPEC:
     PRE: x >= 0 AND x <= 100
-    POST: OUT >= 0
+    POST: OUT >= 0 AND OUT <= 1000
   BODY:
     %0 = ADD [x, 1]
     RET %0
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase13_algebraic_data_suite.py b/tests/test_phase13_algebraic_data_suite.py
--- a/tests/test_phase13_algebraic_data_suite.py    2026-12-13 12:14:38.989664325 +0000
+++ b/tests/test_phase13_algebraic_data_suite.py    2026-12-13 12:17:41.124200842 +0000
@@ -98,7 +98,7 @@
   BODY:
     %0 = CONCAT [raw, ""]
     %1 = FIND [%0, ":"]
-    %2 = GUARD (%1 >= 0) ELSE RET Rejected(0)
+    %2 = GUARD (%1 >= 0 AND %1 <= 1000000) ELSE RET Rejected(0)
     %3 = ADD [%1, 1]
     %4 = LEN [%0]
     %5 = SLICE [%0, %3, %4]
@@ -159,8 +159,8 @@
   CAPS: []
   BUDGET: [Latency<=2ms, Mem<=4KB]
   SPEC:
-    PRE: acc >= 0 AND x >= 0
-    POST: OUT >= acc
+    PRE: acc >= 0 AND acc <= 100000000 AND x >= 0 AND x <= 100000000
+    POST: OUT >= acc AND OUT <= acc + x
   BODY:
     %0 = ADD [acc, x]
     RET %0
@@ -261,7 +261,7 @@
   CAPS: []
   BUDGET: [Latency<=2ms]
   SPEC:
-    PRE: x >= 10
+    PRE: x >= 10 AND x <= 1000000
     POST: OUT >= 20
   BODY:
     %0 = MUL [x, 2]
@@ -344,6 +344,7 @@
   OUT: Int64
   CAPS: []
   BUDGET: [Latency<=10ms, Mem<=8KB]
+  TIER: RUNTIME_CHECKED
   SPEC:
     PRE: n >= 0 AND n <= 100
     POST: OUT >= 0
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase14_multitheory_synth_suite.py b/tests/test_phase14_multitheory_synth_suite.py
--- a/tests/test_phase14_multitheory_synth_suite.py 2026-12-13 12:14:38.989863262 +0000
+++ b/tests/test_phase14_multitheory_synth_suite.py 2026-12-13 12:17:41.124576762 +0000
@@ -124,7 +124,7 @@
   CAPS: []
   BUDGET: [Latency<=5ms]
   SPEC:
-    PRE: a >= 0 AND b >= 0 AND unused >= 0
+    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000 AND unused >= 0 AND unused <= 1000000
     POST: OUT >= 0
   BODY:
     %0 = ADD [unused, 999]
@@ -187,7 +187,7 @@

     def test_07_cli_synth_and_mcp_16_tools_e2e(self):
         sk_ax = os.path.join(self.tmp_dir, "sketch.ax")
-        sketch = "!AXIOM v0.1 @verified\n@node #add_k\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 7\n    TEST: [3] => 10\n  BODY:\n    %0 = ADD [x, ?c_k]\n    RET %0\n"
+        sketch = "!AXIOM v0.1 @verified\n@node #add_k\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 7\n    TEST: [3] => 10\n  BODY:\n    %0 = ADD [x, ?c_k]\n    RET %0\n"
         open(sk_ax, "w", encoding="utf-8").write(sketch)
         env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
         r_cli = subprocess.run([sys.executable, "-B", "-m", "axiomc.cli", "synth", sk_ax], cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase2_suite.py b/tests/test_phase2_suite.py
--- a/tests/test_phase2_suite.py    2026-12-13 12:14:38.990468107 +0000
+++ b/tests/test_phase2_suite.py    2026-12-13 12:17:41.120719451 +0000
@@ -34,7 +34,7 @@
   CAPS: [#Ledger]
   BUDGET: [Latency<=40ms, Calls<=2, Mem<=64KB]
   SPEC:
-    PRE: amount > 0 AND fee >= 0 AND discount >= 0
+    PRE: amount > 0 AND amount <= 1000000 AND fee >= 0 AND fee <= 1000000 AND discount >= 0 AND discount <= 1000000
     POST: (OUT is Approved(v)) => (v >= 0 AND v <= 20000)
   BODY:
     %0 = GUARD (amount > 0 AND amount <= 20000) ELSE RET Rejected.Limit
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase3_suite.py b/tests/test_phase3_suite.py
--- a/tests/test_phase3_suite.py    2026-12-13 12:14:38.990642799 +0000
+++ b/tests/test_phase3_suite.py    2026-12-13 12:17:41.121452831 +0000
@@ -23,7 +23,7 @@
   CAPS: []
   BUDGET: [Latency<=2ms]
   SPEC:
-    PRE: net >= 0
+    PRE: net >= 0 AND net <= 1000000
     POST: OUT >= 0
 @node #settle_tx
   IN: [amount: Int64, fee: Int64, discount: Int64, note: Str<Origin:External>, ledger: @cap#Ledger]
@@ -31,7 +31,7 @@
   CAPS: [#Ledger]
   BUDGET: [Latency<=45ms, Calls<=1, Mem<=16KB]
   SPEC:
-    PRE: amount > 0 AND fee >= 0 AND discount >= 0
+    PRE: amount > 0 AND amount <= 1000000 AND fee >= 0 AND fee <= 1000000 AND discount >= 0 AND discount <= 1000000
     POST: (OUT is Approved(v)) => (v >= 0 AND v <= 20000)
   BODY:
     %0 = GUARD (amount > 0 AND amount <= 20000) ELSE RET Rejected.Limit
@@ -68,7 +68,7 @@
 """

 ARENA_TRAP_PROGRAM = "!AXIOM v0.1 @core\n@node #tight_arena_node\n  IN: [n: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=128B]\n  SPEC:\n    PRE: n >= 1\n  BODY:\n    %0 = CONSTRUCT Fill[n, 7]\n    %1 = FOLD [%0, 0]\n    RET %1\n"
-SWARM_OVERFLOW_PROGRAM = "!AXIOM v0.1 @core\n?hole #compute_fee\n  IN: [base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  SPEC:\n    PRE: base >= 0\n@node #apply_hole_and_add\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=1KB]\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = HOLE #compute_fee [x]\n    %1 = ADD [%0, y]\n    RET %1\n@fill #compute_fee BY Agent[Worker-A]\n  BODY:\n    %0 = MUL [base, 2]\n    RET %0\n"
+SWARM_OVERFLOW_PROGRAM = "!AXIOM v0.1 @core\n?hole #compute_fee\n  IN: [base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=1ms]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: base >= 0\n@node #apply_hole_and_add\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=1KB]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = HOLE #compute_fee [x]\n    %1 = ADD [%0, y]\n    RET %1\n@fill #compute_fee BY Agent[Worker-A]\n  BODY:\n    %0 = MUL [base, 2]\n    RET %0\n"

 class TestAxiomPhase3(unittest.TestCase):
     def setUp(self): self.tmp_dir = tempfile.mkdtemp(prefix="axiom_p3_"); self.cache = AxiomMerkleCache(cache_dir=self.tmp_dir)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase6_core_fubu_suite.py b/tests/test_phase6_core_fubu_suite.py
--- a/tests/test_phase6_core_fubu_suite.py  2026-12-13 12:14:38.991177828 +0000
+++ b/tests/test_phase6_core_fubu_suite.py  2026-12-13 12:27:01.992799821 +0000
@@ -15,7 +15,7 @@
     def tearDown(self): shutil.rmtree(self.tmp_dir, ignore_errors=True)

     def test_01_algebraic_record_struct_and_project_asan(self):
-        s = "!AXIOM v0.1 @core\n@type #Order\n  BASE: Record[gross: Int64, tax: Int64]\n@node #order_total\n  IN: [g: Int64, t: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: g >= 0 AND t >= 0\n    POST: OUT >= 0\n    TEST: [1000, 150] => 1150\n    TEST: [0, 0] => 0\n  BODY:\n    %0 = CONSTRUCT #Order [gross: g, tax: t]\n    %1 = PROJECT [%0, gross]\n    %2 = PROJECT [%0, tax]\n    %3 = ADD [%1, %2]\n    RET %3\n"
+        s = "!AXIOM v0.1 @core\n@type #Order\n  BASE: Record[gross: Int64, tax: Int64]\n@node #order_total\n  IN: [g: Int64, t: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: g >= 0 AND g <= 1000000 AND t >= 0 AND t <= 1000000\n    POST: OUT >= 0\n    TEST: [1000, 150] => 1150\n    TEST: [0, 0] => 0\n  BODY:\n    %0 = CONSTRUCT #Order [gross: g, tax: t]\n    %1 = PROJECT [%0, gross]\n    %2 = PROJECT [%0, tax]\n    %3 = ADD [%1, %2]\n    RET %3\n"
         prog = parse_l1(s)
         self.assertEqual((prog.types[0].kind, analyze_program_static(prog)), ("RECORD", []))
         self.assertIn("ax_rec_Order_t;", generate_c11_module(prog))
@@ -26,7 +26,7 @@
         self.assertIn("OK(val=1150, err=0)", r.stdout); self.assertNotIn("AddressSanitizer", r.stderr)

     def test_02_algebraic_union_and_exhaustive_match(self):
-        s = "!AXIOM v0.1 @core\n@type #PricingMode\n  BASE: Union[Flat: Int64, Percent: Int64, Free: Int64]\n@node #apply_pricing\n  IN: [mode: #PricingMode, base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  SPEC:\n    PRE: base >= 100\n  BODY:\n    %0 = MATCH mode [Flat(f) => base - f, Percent(p) => base - p, Free(z) => z]\n    RET %0\n"
+        s = "!AXIOM v0.1 @core\n@type #PricingMode\n  BASE: Union[Flat: Int64, Percent: Int64, Free: Int64]\n@node #apply_pricing\n  IN: [mode: #PricingMode, base: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms, Mem<=4KB]\n  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: base >= 100\n  BODY:\n    %0 = MATCH mode [Flat(f) => base - f, Percent(p) => base - p, Free(z) => z]\n    RET %0\n"
         self.assertEqual(analyze_program_static(parse_l1(s)), [])
         self.assertTrue(any("MATCH_EXHAUSTIVENESS_CHECK" in e for e in analyze_program_static(parse_l1(s.replace(", Free(z) => z", "")))))
         self.assertEqual((self.cache.invoke_node(s, int_args=[0, 25, 100])[0].val, self.cache.invoke_node(s, int_args=[1, 10, 100])[0].val, self.cache.invoke_node(s, int_args=[2, 0, 100])[0].val), (75, 90, 0))
@@ -38,7 +38,7 @@
         self.assertEqual((TAG_NAMES[r_ok.tag], r_ok.val, TAG_NAMES[r_bad.tag], ERR_NAMES[r_bad.err_code]), ("OK", 42, "REJECTED", "INVALID_UTF8"))

     def test_04_type_rule_auto_injected_into_smt(self):
-        s = "!AXIOM v0.1 @verified\n@type #PositiveBRL\n  BASE: Int64\n  RULE: self >= 1\n@node #add_bonus\n  IN: [amt: #PositiveBRL]\n  OUT: #PositiveBRL\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: 1 == 1\n  BODY:\n    %0 = ADD [amt, 10]\n    RET %0\n"
+        s = "!AXIOM v0.1 @verified\n@type #PositiveBRL\n  BASE: Int64\n  RULE: self >= 1\n@node #add_bonus\n  IN: [amt: #PositiveBRL]\n  OUT: #PositiveBRL\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: amt <= 1000000000\n  BODY:\n    %0 = ADD [amt, 10]\n    RET %0\n"
         self.assertEqual(verify_program_smt(parse_l1(s))[0].status, "PROVED")
         rb = verify_program_smt(parse_l1(s.replace("ADD [amt, 10]", "SUB [amt, 10]")))[0]
         self.assertEqual(rb.status, "REJECTED"); self.assertIn("TYPE_RULE(#PositiveBRL)", rb.delta_report)
@@ -53,11 +53,11 @@
     def test_06_executable_smtlib2_export_and_z3_wiring(self):
         s = "!AXIOM v0.1 @verified\n@node #safe_sub\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: a >= 10 AND b >= 0 AND b <= 5\n    POST: OUT >= 5\n  BODY:\n    %0 = SUB [a, b]\n    RET %0\n"
         res = verify_program_smt(parse_l1(s))[0]
-        self.assertEqual(res.status, "PROVED"); self.assertIn("(assert (>= a 10))", res.smtlib2_script)
+        self.assertEqual(res.status, "PROVED"); self.assertIn("(set-logic QF_BV)", res.smtlib2_script)

     def test_07_canonical_normal_form_l0_eliminates_val_duality(self):
-        n1 = parse_l1("!AXIOM v0.1 @core\n@node #m1\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0\n  BODY:\n    %0 = SUB [a, b]\n    RET %0\n").nodes[0]
-        n2 = parse_l1("!AXIOM v0.1 @core\n@node #m2\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = VAL x - y\n    RET %0\n").nodes[0]
+        n1 = parse_l1("!AXIOM v0.1 @core\n@node #m1\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = SUB [a, b]\n    RET %0\n").nodes[0]
+        n2 = parse_l1("!AXIOM v0.1 @core\n@node #m2\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = VAL x - y\n    RET %0\n").nodes[0]
         self.assertEqual(compute_node_merkle_hash(n1), compute_node_merkle_hash(n2))

     def test_08_spec_test_vectors_block_lazy_const0_reward_hacking(self):
@@ -72,7 +72,7 @@
         self.assertEqual((self.cache.invoke_node(rt, int_args=[20])[0].val, ERR_NAMES[self.cache.invoke_node(rt, int_args=[3])[0].err_code]), (20, "POST_VIOLATED"))

     def test_10_differential_refactoring_proof_equiv(self):
-        s = "!AXIOM v0.1 @verified\n@node #old_calc\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND y >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fast\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND b >= 0\n  BODY:\n    %0 = MUL [a, 2]\n    %1 = ADD [b, %0]\n    RET %1\n@equiv #old_calc #new_fast\n"
+        s = "!AXIOM v0.1 @verified\n@node #old_calc\n  IN: [x: Int64, y: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 1000000 AND y >= 0 AND y <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = ADD [x, x]\n    %1 = ADD [%0, y]\n    RET %1\n@node #new_fast\n  IN: [a: Int64, b: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: a >= 0 AND a <= 1000000 AND b >= 0 AND b <= 1000000\n    POST: OUT >= 0\n  BODY:\n    %0 = MUL [a, 2]\n    %1 = ADD [b, %0]\n    RET %1\n@equiv #old_calc #new_fast\n"
         self.assertEqual(verify_equivalence(parse_l1(s), "#old_calc", "#new_fast").status, "EQUIV_PROVED")
         eb = verify_equivalence(parse_l1(s.replace("MUL [a, 2]", "MUL [a, 3]")), "#old_calc", "#new_fast")
         self.assertEqual(eb.status, "NOT_EQUIVALENT"); self.assertIn("EQUIV_SMT_CHECK", eb.delta_report)
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase8_ffi_wasm_suite.py b/tests/test_phase8_ffi_wasm_suite.py
--- a/tests/test_phase8_ffi_wasm_suite.py   2026-12-13 12:14:38.991623643 +0000
+++ b/tests/test_phase8_ffi_wasm_suite.py   2026-12-13 12:17:41.122791331 +0000
@@ -206,6 +206,7 @@
   OUT: Int64
   CAPS: []
   BUDGET: [Latency<=5ms, Mem<=4KB]
+  TIER: RUNTIME_CHECKED
   SPEC:
     PRE: base >= 100
   BODY:
diff -ruN '--exclude=.git' '--exclude=__pycache__' a/tests/test_phase9_numeric_fuel_suite.py b/tests/test_phase9_numeric_fuel_suite.py
--- a/tests/test_phase9_numeric_fuel_suite.py   2026-12-13 12:14:38.991836711 +0000
+++ b/tests/test_phase9_numeric_fuel_suite.py   2026-12-13 12:17:41.123198472 +0000
@@ -99,7 +99,7 @@
         self.assertEqual(analyze_program_static(prog_ok), [])
         res_ok = verify_program_smt(prog_ok)[0]
         self.assertEqual(res_ok.status, "PROVED", res_ok.delta_report)
-        self.assertEqual(res_ok.engine, "HiGHS-QF_BV-BitBlasted")
+        self.assertEqual(res_ok.engine, "Z3-QF_BV-Systems")
         self.assertIn("(set-logic QF_BV)", res_ok.smtlib2_script)

         bug_src = ok_src.replace("BAND [%0, 0x07]", "BAND [%0, 0x0F]").replace("    TEST: [0xFFFF] => 7\n", "").replace("SHR [hdr, 13]", "SHR [hdr, 12]")
@@ -281,7 +281,8 @@
   BUDGET: [Steps<=50, Latency<=5ms, Mem<=4KB]
   SPEC:
     PRE: n >= 0 AND n <= 50
-    INV: acc >= 0 AND i >= 0 AND i <= n
+    INV: acc >= 0 AND acc <= i * 50 AND i >= 0 AND i <= n
+    DECREASES: n - i
     POST: OUT >= 0
     TEST: [10] => 55
   BODY:
```
