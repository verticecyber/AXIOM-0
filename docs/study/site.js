const INDEX = [{"slug":"overview","group":"Start","title":"What AXIOM-0 is","lede":"A small language whose client is a language model: contracts first, a verifier second, effects only through named capabilities.","body":"AXIOM-0 is not a general-purpose language. It is a capsule language for the places models fail in ways reviewers miss: boundary arithmetic, untrusted data reaching a privileged action, and confidence invented to fill a gap. The unit of work is a capsule. A capsule declares inputs, an output, the effects it may perform, a resource budget, and a contract ( PRE , POST , optional TEST ). The body is flat SSA. A verifier accepts or rejects the capsule. Weaker checks never borrow the word PROVED . The client The design premise is FUBU — for us, by us. Indentation, nested braces, and multi-file mutable state are friction for an autoregressive model. A line-oriented grammar, a contract glued to the body, and a structured rejection are not. Capsules, not directory trees, are the unit you emit and review. Uncertainty is a type ( Origin:External , Origin:Model ), not a comment. Effects require a capability. There is no ambient authority. A model that does not know can return Escalated instead of a fabricated value. What it is not It is not a replacement for Python, Rust, or C++. The 0.9.x series has no debugger, no REPL, no broad standard library, and no ambient I/O. Side channels are outside the threat model. Current evals are fault-injection fixtures, not live multi-model benchmarks. This manual is a study path. The repository still publishes the full AX-* archive, phase reports, and re-audit prompts. Those pages are evidence, not the way to learn the language. This /study/ manual is the canonical agent route. The complete Portuguese archive lives at /documentacao/ ; neither surface is a hosted proof service — check capsules with a local axiom check ."},{"slug":"status","group":"Start","title":"Status","lede":"Research preview v0.9.0-alpha. Phases close only when an external auditor re-runs the attack matrix.","body":"# Status Research preview v0.9.0-alpha. Phases close only when an external auditor re-runs the attack matrix. An earlier internal baseline carried a GA label it had not earned. An external red-team quarantined it. The project is rebuilt phase by phase. The implementer may mark a phase `READY_FOR_REAUDIT`. Only an external re-execution may mark it `CLOSED_VERIFIED`. | Phase | Scope | Audited commit | Closed | State | | --- | --- | --- | --- | --- | | 17 · AX-TRUTH | Quarantine and honest status | `—` | 2026-12-14* | Closed (Verified) | | 18 · AX-PARSE-SAFE | Parser safety, no silent truncation | `—` | 2026-12-14* | Closed (Verified) | | 19 · AX-SOUND-SMT | Bit-precise proof, no vacuous PRE | `—` | 2026-12-14* | Closed (Verified) | | 20 · AX-TAINT-CAP | Taint lattice, GATE, capability policy | `c89b6b7` | 2026-12-13 | Closed (Verified), Round 4 | | 21 · AX-MERKLE-SEC | Content-addressed identity | `65d479f` | 2026-12-14 | Closed (Verified) | | 22 · AX-NATIVE-SAFE | Native compiler memory safety | `71eab72` | 2026-12-14 | Closed (Verified), Round 2 | | 23 · AX-BACKEND-PARITY | C11, Wasm, x86_64 differentials | `3d03410` | 2026-12-14 | Closed (Verified) | | 24 · AX-PROTO-ZERO-TRUST | Authenticated inter-agent protocol | `794aeed` | 2026-12-14 | Closed (Verified), Round 2 | | 25 · AX-EVAL-REAL | Live models, real token accounting | `8103b9c` | 2026-12-14 | Closed (Verified), Round 2 — live runs still pending external execution (fail-closed unavailable; does not reopen the phase) | | 26 · AX-TIER-FIDELITY | Tier fidelity across MCP, graph, registry, LSP, equivalence | `72d9a296` | 2026-12-17 | Closed (Verified) | | 27 · AX-FUZZ-PROPERTY | Fuzz requires an output property | `24abd7e9` | 2026-12-17 | Closed (Verified) | | 28 · AX-FIRST-CONTACT | Executable quickstart, typed receipts | `7338103d` | 2026-12-17 | Closed (Verified) | | 29 · AX-DIAGNOSTICS | Localized LSP diagnostics | `c9be9b4f` | 2026-12-19 | Closed (Verified) | | 30 · AX-CONTEXT-JOURNAL | Deterministic context briefing, signed journal, unified v1.0 header | `1ed7f85e` | 2026-12-19 | Closed (Verified) | | 31 · AX-EDIT-ALGEBRA | Surgical edit algebra, semantic diff, shadow execution | `6164fcd7` | 2026-12-19 | Closed (Verified) | | 32 · AX-NEGOTIATE | Z3-assisted typed negotiation protocol | `69a8cb89` | 2026-12-20 | Closed (Verified) | | 33 · AX-TRANSPORT-REAL | Real mTLS transport and real MCP client | `4c30ed3b` | 2026-12-20 | Closed (Verified) | | 34 · AX-NEGOTIATE-MP | Real multi-process negotiation over mTLS | `5c2fda96` | 2026-12-20 | Closed (Verified) | | 35 · AX-DOC-EXAMPLES | Complete documentation and thirty real use cases | `348685d2` | 2026-12-21 | Closed (Verified) | | 36 · AX-SITE-TRUTH-AND-AI-FIRST | Single truth on the live site, AI-only surface, post-F35 hardening | `87422bc9` | 2026-12-21 | Closed (Verified) | | 37 · AX-AGENT-MODE | Agent-first documentation surfaces and clean Markdown mirrors | `59123bd4` | 2026-12-22 | Closed (Verified) | | 38 · AX-ADOPTION | Adoption and reproducible path | `5b2c4083` | 2026-12-23 | Closed (Verified) | | 39 · AX-LOCAL-ORACLE | Local agent loop and proof provenance | `125a3c0d` | 2026-12-25 | Closed (Verified) | | 40 · AX-WORKSPACE | Workspace composition and upgrades | `b692956f` | 2026-12-25 | Closed (Verified) | | 41 · AX-HOST-ABI | Host capabilities, structured execution and recoverable state | `20439b94` | 2026-12-27 | Closed (Verified) | | 42 · AX-STDLIB-RELEASE | Minimal standard library, installation and release candidate | `217ffcf4` | 2026-12-28 | Closed (Verified) | | 43 · AX-VERIFY-SERVICE | Private verification pilot and separately admitted live evaluation | `641c200b` | 2026-12-29 | Closed (Verified) | | 44 · F44 | Local dogfood and v1 technical decision | `4b54b1c8` | 2026-12-30 | Closed (Verified) | Status (v1.0.0rc1): Phases 17–39 are CLOSED_VERIFIED; Phase 40 is CLOSED_VERIFIED. Phase 41 is CLOSED_VERIFIED. Phase 42 is CLOSED_VERIFIED. Phase 43 is CLOSED_VERIFIED on 641c200b with operator acceptance and an explicit live-evidence waiver. Phase 44 is CLOSED_VERIFIED. Phase 44 closed on 4b54b1c8. Commits above are the independently re-audited HEADs recorded by the peer verdicts (*Phases 17–19 closed with the first remediation cycle on 2026-12-14; no per-phase commit was recorded for them). Phase 20 closed on c89b6b7 after rounds 1–3 were rejected. Phases 21–25 closed by peer re-audit on 2026-12-14. Phases 26–38 closed sequentially by independent peer re-audits (Phase 26 after the R15 gate fix on 72d9a296; Phase 37 on 59123bd4, R2, with the mandatory AGENTS.md correction; Phase 38 on 5b2c4083, peer R4/R5, candidate c15ddfd0 published byte-identical). Live LLM runs under AX-EVAL-PROTO-001 are still pending and fail closed. The names zero-trust and bit-for-bit parity belong to closed phases and mean only the verdicts those phases recorded. ## How to read a claim - Normative — the rule the 0.9.0-alpha toolchain is supposed to enforce. - Evidence — a report of what an auditor actually ran. - Plan — intention. Not a capability. - Historical — the quarantined v2.0.0 baseline. Do not treat it as current."},{"slug":"quickstart","group":"Start","title":"Quickstart","lede":"Install the toolchain, write your first capsule, and see what the proof guarantees.","body":"# Quickstart Install the toolchain, write your first capsule, and see what the proof guarantees. ## Install the toolchain Use Python 3.11 or newer (`requires-python >=3.11`) and a POSIX shell, such as Bash on Linux or WSL. A shallow checkout is enough for the lesson. If you already have the checkout you want to study, start at virtual environment creation. ``` git clone --depth 1 https://github.com/verticecyber/AXIOM-0.git cd AXIOM-0 python3 -m venv .venv . .venv/bin/activate python -m pip install -e \".[smt]\" ``` ## Write your first capsule Each batch earns eight credits and each loose unit earns one. Save this source as `creditos.ax`. `PRE` defines allowed inputs. `POST` describes the result for those inputs. `TEST` gives executable examples. The body computes an intermediate value and returns the sum without effects (`CAPS: []`). ``` cat > creditos.ax <<'AXIOM' !AXIOM v0.1 @verified @node #creditos_oficina IN: [lotes: Int64, avulsos: Int64] OUT: Int64 CAPS: [] BUDGET: [Steps<=16] SPEC: PRE: lotes >= 0 AND lotes <= 50 AND avulsos >= 0 AND avulsos <= 7 POST: OUT == lotes * 8 + avulsos AND OUT <= 407 TEST: [2, 3] => 19 TEST: [0, 0] => 0 TEST: [50, 7] => 407 BODY: %em_lotes = MUL [lotes, 8] %total = ADD [%em_lotes, avulsos] RET %total AXIOM ``` ``` axiom check creditos.ax axiom check creditos.ax --json axiom run creditos.ax --ints \"2,3\" axiom run creditos.ax --ints \"50,7\" ``` The check exits 0 and prints `PROVED`, with five obligations and three passing tests. In JSON, `status` is `PROVED`, `assurance_kind` is `formal`, and `capsules[0].tests_passed` is `3`. The values in the two `OUTCOME` lines are `19` and `407`. Pass the two arguments in `IN` order, separated by a comma. Try an input outside PRE. The input `51,0` is outside the domain. Here `run` still exits 0 with `OK(value=408, raw=408, err=NONE)`. That `OK` means execution returned a value. The proof of `POST` applies only under `PRE`. Check the domain in the caller before invoking the capsule. ``` axiom run creditos.ax --ints \"51,0\" ``` Ask for a proof that must fail. Save a separate copy with its output bound lowered to 406, keeping the implementation unchanged. ``` sed 's/OUT <= 407/OUT <= 406/' creditos.ax > creditos-incorreto.ax axiom check creditos-incorreto.ax ``` The check exits 1 and prints `REJECTED`. The delta identifies `POST[0]`, with witness `lotes=50, avulsos=7` and `OUT=407`. The input satisfies `PRE` and violates the new bound. ## Documentation gate for maintainers Use a separate checkout with full Git history to reproduce sitemap dates and verify ancestry of the reference commit. Put Node.js 22 on `PATH` and use CPython 3.12 on Linux x86-64, as in the full CI profile. For CPython 3.11, use `python3.11` and `requirements-f38-linux-x86_64-py311.lock`. ``` python3.12 -m venv .venv . .venv/bin/activate python -m pip install --require-hashes -r requirements-f38-linux-x86_64-py312.lock python -m pip install --no-build-isolation --no-deps -e . python -m pip check bash scripts/check_documentacao.sh ``` The gate runs the strict builder and suites F26, F36, and F37. The F37 portion reports `Ran 23 tests` and `OK`. The shallow installation above is enough to learn and run the first capsule. ## What to read next `axiom primer` prints a short boot card: header, capsule shape, and the rule that tainted data does not reach a capability without a `GATE`. It is a map, not the ISA. The grammar the sampler would enforce lives in `spec/axiom0_v0.1.gbnf` and `axiom grammar --scoped`. `axiom mcp` exposes check, run, scoped grammars, and constant synthesis to an agent loop. Proof still happens in the toolchain. This website never prints `PROVED`. ## Reference outputs These reference outputs were measured at `fc2d7e128b4e4f55d87d07bb8e231e7b2a772811`. Run the commands on your own checkout. Hashes may differ. Proof runs in the local toolchain; the browser playground validates shape. Success exits 0: ``` python3 -m axiomc.cli check examples/numeric_fuel_domains/finance_settlement.ax PROVED ✓ #settle_vat_invoice (#h3_c4b00b0e19df3036759cccef34b15343) [SMT_PROVED/Z3-QF_BV-Decimal128, 5 obligations, 2 TESTs] ``` ``` python3 -m axiomc.cli run examples/numeric_fuel_domains/finance_settlement.ax --ints=100.00 !AXIOM-TELEMETRY v0.1 TARGET: @node #settle_vat_invoice (#h3_c4b00b0e19df3036759cccef34b15343) OUTCOME: OK(value=115.00, raw=11500, err=NONE) ``` A correct rejection exits 1 and carries a structured witness delta: ``` python3 -m axiomc.cli check examples/casos_de_uso/08_soma_transbordante_rejeitada.ax REJECTED ✓ #soma_transbordante (#h3_23109711b7934501e05655e15a10c400) [SMT_PROVED/Z3-QF_BV, 2 obligations, 0 TESTs] !AXIOM-DELTA v0.2 STATUS: REJECTED TARGET: @node #soma_transbordante (#h3_23109711b7934501e05655e15a10c400) STAGE: SMT_ARITH_OVERFLOW_CHECK (Z3-QF_BV) VIOLATED: Int64 ADD overflow reachable (trap 1005) AT_REG: %soma = ADD [a, b] WITNESS: {'a': 6899514627776313310, 'b': 6953558821021546021} ``` Primer and MCP (measured at the commit above): ``` python3 -m axiomc.cli primer !AXIOM-PRIMER v0.1 (Zero-Shot Cognitive Bootloader) — AUTO-GENERATED from compiler tables; spec/AXIOM_PRIMER.txt is a regeneration of axiomc.resources.generate_primer_text(), do not edit by hand. AXIOM-0 is a flat, total, capability-isolated SSA language (LL(1), no braces, no nulls, no exceptions, no hidden mutation outside CAPS). ``` ``` printf '%s\\n' '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{}}' | python3 -m axiomc.cli mcp {\"jsonrpc\": \"2.0\", \"id\": 1, \"result\": {\"protocolVersion\": \"2024-11-05\", \"capabilities\": {\"tools\": {}, \"resources\": {}}, \"serverInfo\": {\"name\": \"axiom-mcp\", \"version\": \"1.0.0rc1\"}}} ```"},{"slug":"capsule","group":"Language","title":"Anatomy of a capsule","lede":"One header, one node, a contract, a flat body, a single return. That is the whole surface you need before opcodes.","body":"increment.ax !AXIOM v0.1 @verified @node #increment IN: [x: Int64] OUT: Int64 CAPS: [] BUDGET: [Steps<=16] SPEC: PRE: x >= 0 AND x < 1000000 POST: OUT == x + 1 BODY: %next = ADD [x, 1] RET %next Line by line Line Role !AXIOM v0.1 @verified Grammar version and module profile. v0.1 is frozen across this series. @node #increment Capsule name. Hash identifiers, not file paths. IN / OUT Types of the arguments and the result. CAPS: [] No effects. A pure capsule. BUDGET Resource ceiling. Steps is the one the verifier actually counts. PRE / POST The contract. Both are required for a non-vacuous proof. BODY Single-assignment instructions. A register is defined once. RET The value the postcondition talks about as OUT. Names, not numbers Registers may be semantic ( %next , %gross_after_fee ) or positional ( %0 ). The canonical hash is alpha-normal. Prefer names. Positional registers are easy to swap after a handful of lines, which is exactly the error this syntax was meant to avoid. Indentation has no meaning. The leading keyword of each line is the parse decision. Comments start with // ."},{"slug":"contracts","group":"Language","title":"Contracts","lede":"PRE, POST, INV, and TEST are the specification. The body is an implementation someone else — or you, later — must not silently weaken.","body":"PRE — what the caller guarantees. It must be satisfiable. x > 0 AND x < 0 is rejected, not proved. POST — what the capsule guarantees about OUT (and, where declared, about effects). INV — a loop or state invariant. Fuel-bounded loops are the only loops. TEST — a concrete vector. It blocks the trick of returning a constant that happens to type-check. Three statuses, one word reserved Tier Means May print PROVED SMT_PROVED Bit-precise check of POST under a satisfiable PRE Yes FUZZ_BOUNDED Sampled inputs inside a declared box No RUNTIME_CHECKED Checks deferred to execution No If you omit POST , or write a contradictory PRE , the real verifier rejects the capsule. The structural checker on the home page imitates only that shape check. It is not a proof."},{"slug":"proof","group":"Proof","title":"What PROVED means","lede":"After phase 19, PROVED is a bit-vector fact about Int64, not a fact about mathematical integers.","body":"Int64 is BitVec(64) in Z3. Addition, subtraction, multiplication, division, and shifts are the machine operations, including overflow. A postcondition that is true on unbounded integers and false at 2^63-1 is not proved. The obligations The precondition is satisfiable. Vacuous truth is a rejection. Every input satisfying PRE satisfies POST, in bit-vector arithmetic. Division by zero and out-of-range shifts are rejected unless a guard makes them unreachable. Concrete TEST vectors, if present, match the body. Code is not emitted, and a cache hit is not taken, before those checks pass. The standalone axiom-native binary is a smaller, experimental checker. Phase 22 closed its memory-safety gate. It is still not the oracle that prints PROVED for the reference toolchain. Do not treat its verdict as the language verdict. When it fails A rejection is a delta: the clause that failed, a witness input, and the register chain that produced the bad output. That is the object an agent should repair, not a prose stack trace."},{"slug":"taint","group":"Trust","title":"Taint","lede":"Origin rides with the value. A helper return, a channel, a record field, and a type alias do not wash it off.","body":"Two origins matter. Origin:External is data from outside the capsule ( @extern , I/O). Origin:Model is data a neural step produced ( @infer ), and it carries a confidence floor. Arithmetic, projection, send/receive, and calls propagate both the origin and the floor. External is not overwritten by Model when they meet; the floor is the maximum of the floors involved. GATE is a proof, not a phrase a gate that must be proved %raw = CALL #read_balance [account] %ok = GATE %raw REQUIRE (val >= 0 AND val <= 1000000) ELSE RET Rejected(0) %paid = CALL v.Pay [%ok] REQUIRE (1 == 1) does not declassify. The predicate has to constrain the value. Conf>=0.0 does not satisfy a model floor of 0.95. The text of the gate is not scanned for a substring. A gate that the solver cannot parse fails closed. The width of the interval a gate reveals is bounded by policy ( max_declassify_width ). One-sided bounds are not enough. Paths that used to launder Returning an extern read from a helper whose OUT is plain Int64 used to look clean to the caller. So did sending a tainted value through a channel and receiving it back, loading it from persistence, or hiding it in a record field or a union arm. Phase 20 treats those as the same value. A capability call still sees the origin."},{"slug":"effects","group":"Trust","title":"Capabilities","lede":"An effect is a name on a policy the operator signed. The capsule does not grant itself that policy.","body":"policy, not a second declaration @cap #Vault ALLOW: [Read] DENY: [ExportRawKeys] @node #settle IN: [id: Int64, v: @cap#Vault] OUT: Int64 CAPS: [#Vault] BUDGET: [Calls<=1] SPEC: PRE: id >= 0 BODY: %bal = CALL v.Read [id] RET %bal ALLOW and DENY come from the operator policy, not from a second @cap later in the file. A duplicate capability is a parse error. DENY wins. An operation in both lists is denied. Without a host handler, the call is denied. There is no default-allow. A capsule cannot sign its own authority. MCP tools reject authority passed in the call arguments. Latency budgets are declared, and some tests measure them, but a millisecond ceiling is not a proof. Steps, calls, and memory are the bounds the language can actually refuse."},{"slug":"abstention","group":"Trust","title":"Abstention","lede":"If the model does not know, the type should say so. A scalar OUT cannot smuggle an Escalated result.","body":"Escalated and Union[Ok, Uncertain] exist so a capsule can refuse. They are not a side door around POST . Returning Escalated from a capsule whose output is a plain Int64 is rejected. Using a union as if it were a scalar, without an exhaustive MATCH , is rejected. Program-counter taint matters too. A return that sits under a tainted condition, or a hole that requests capabilities under a tainted condition, is not a pure result. The condition is part of the flow."},{"slug":"backends","group":"Machine","title":"Backends","lede":"One reference runtime. Everything else is labeled by how much of it has actually executed.","body":"Target In 0.9.0-alpha Do not assume C11 + axiom_rt.h Primary. Checked 64-bit arithmetic, bounded arena. A second silent semantics. x86_64 ELF64 Active scalar subset, local calls. Differential parity closed in phase 23. Bit-for-bit identity with C11 beyond that evidence. WebAssembly Active. Int64 overflow and div-by-zero trap like C11. Bit-for-bit parity. One documented DDIV case fails closed when an intermediate leaves Int64. axiom-native Experimental 22-opcode subset. Phase 22 closed its memory-safety gate. That its check equals axiomc. It is not the oracle. aarch64, WGSL, CUDA Quarantined behind --experimental-target. Silicon. Phase 21 (AX-MERKLE-SEC) closed content-addressed identity on 65d479f. Callers should bind to the callee's digest, not to the spelling of its name. A shared short digest is not a proof that two capsules behave the same, and this page is not a verifier."},{"slug":"agents","group":"Machine","title":"Agents","lede":"Write a capsule, check its contract, and read the result. Use the CLI first or call the same verifier from an MCP client.","body":"First pass Write a complete capsule, starting with the input types and contract. Use this accepted example (PT) as a template. Run axiom check or call the same verifier via MCP. The Quickstart shows the commands and MCP handshake. If rejected, read the delta: identify the failed clause, witness and register chain. The overflow example (PT) shows what to look for. Scoped GBNF can restrict generated syntax when the operator loads it in the sampler. Verification still runs in the toolchain. Holes ?hole is an unimplemented contract. @fill is a body offered against it. A fill received over the network is authenticated only when the worker verifies its axucan2 token (Ed25519 delegation chain, single-use jti ) before execution; unauthenticated dispatches are refused fail-closed. Legacy HMAC macaroons (axucan1.) verify for compatibility only and grant no public-key delegation. Prefer a file plus axiom check over any message envelope. Read the reported tier and verdict. The delta explains a rejection."},{"slug":"governance","group":"Project","title":"How a phase closes","lede":"The person who writes the patch does not grade it. That rule is the only reason the status table is worth reading.","body":"The executor delivers a commit, a patch, and a report, at most READY_FOR_REAUDIT . An external auditor re-runs the previous bypasses and writes new ones against the structure of the fix. Any surviving bypass keeps the phase rejected. The next phase stays blocked. Approval names the commit. Claims in READMEs that race ahead of that commit are historical. Phase 20 is the example. Three rounds failed in public: tautological gates, confidence floors lowered by arithmetic and channels, authority smuggled through tool arguments. Round 4 on c89b6b7 is the published close. The verdict file in the repository is the record; this page is the summary."},{"slug":"limits","group":"Project","title":"Limits of 0.9.x","lede":"Read this before you design a system on top of the language.","body":"Small, contract-critical capsules: policy checks, bounded arithmetic, fixed-point kernels, the boundary where a model meets a host. Not application servers, not CRUD, not a standard library. No ambient filesystem, network, or clock. Those are @extern handlers the host supplies. No claim of constant-time, cache, or power resistance. No published pass@k on live models. Phase 25 closed the protocol; live-endpoint runs are still pending and fail closed. No hosted playground that proves: the browser playground on the landing page validates capsule shape only and never prints PROVED ; real proof runs in a local toolchain ( axiom check ). No stable published package: 0.9.0-alpha is a research preview. Install from a repository checkout ( pip install -e . ); syntax, CLI and APIs may change between 0.9.x revisions. No general-purpose I/O: there is no ambient filesystem, network, clock or standard library. Every effect crosses an explicit @extern / @cap handler supplied by the host. GitHub Pages hosts this English manual at /study/ — the canonical agent route — and a generated Portuguese archive at /documentacao/ , built from the same sources by scripts/build_documentacao.py . Read the archive as the filing cabinet and this manual as the course; canonical per-phase status is the Status page (version, audited commit, closing date and state per phase)."}];
const PROFILES = new Set(["core","edge","stochastic","verified","systems","tensor","finance","async","multitheory"]);

function stripComments(src) {
  return src.split(/\r?\n/).map((line) => {
    let q = false;
    for (let i = 0; i < line.length - 1; i++) {
      const c = line[i];
      if (c === '"') q = !q;
      else if (!q && c === "/" && line[i + 1] === "/") return line.slice(0, i);
    }
    return line;
  }).join("\n");
}

function check(raw) {
  const t = stripComments(raw);
  const problems = [];
  const hm = t.match(/^!AXIOM v0\.1 @(\w+)\s*$/m);
  if (!hm) problems.push("missing !AXIOM v0.1 header");
  else if (!PROFILES.has(hm[1])) problems.push("unknown profile @" + hm[1]);
  const nodes = t.split(/^@node /m).slice(1);
  if (!nodes.length) problems.push("missing @node capsule");
  const clauses = [
    ["IN", /^\s*IN:/],
    ["OUT", /^\s*OUT:/],
    ["CAPS", /^\s*CAPS:/],
    ["BUDGET", /^\s*BUDGET:/],
    ["SPEC", /^\s*SPEC:/],
    ["BODY", /^\s*BODY:/],
    ["RET", /^\s*RET\b/],
  ];
  nodes.forEach((chunk) => {
    if (!/^#\w+/.test(chunk)) problems.push("missing @node capsule");
    const lines = chunk.split(/\r?\n/);
    for (const [name, re] of clauses) {
      if (!lines.some((l) => re.test(l))) problems.push("missing " + name);
    }
    const pres = lines.map((l) => /^\s*PRE:\s*(.*)$/.exec(l)).filter(Boolean).map((m) => m[1].trim());
    const posts = lines.map((l) => /^\s*POST:\s*(.*)$/.exec(l)).filter(Boolean).map((m) => m[1].trim());
    if (!pres.some(Boolean)) problems.push("missing PRE");
    if (!posts.some(Boolean)) problems.push("missing POST — a proof of nothing");
    const known = pres.some((p) => /\bOR\b/.test(p) || /\bNOT\b/.test(p));
    if (!known && pres.some(Boolean)) {
      const pre = pres.join("\n");
      const bounds = {};
      const applyBound = (name, op, v) => {
        const b = (bounds[name] ||= { lo: -Infinity, loStrict: false, hi: Infinity, hiStrict: false });
        if (op === ">=") { if (v > b.lo) { b.lo = v; b.loStrict = false; } }
        else if (op === ">") { if (v >= b.lo) { b.lo = v; b.loStrict = true; } }
        else if (op === "<=") { if (v < b.hi) { b.hi = v; b.hiStrict = false; } }
        else if (op === "<") { if (v <= b.hi) { b.hi = v; b.hiStrict = true; } }
        else if (op === "==") {
          if (v > b.lo) { b.lo = v; b.loStrict = false; }
          if (v < b.hi) { b.hi = v; b.hiStrict = false; }
        }
      };
      for (const m of pre.matchAll(/([A-Za-z_][A-Za-z0-9_]*)\s*(>=|<=|>|<|==)\s*(-?\d+(?:\.\d+)?)/g)) applyBound(m[1], m[2], parseFloat(m[3]));
      const flipOp = { "<": ">", ">": "<", "<=": ">=", ">=": "<=", "==": "==" };
      for (const m of pre.matchAll(/(?<![\d.])(-?\d+(?:\.\d+)?)\s*(>=|<=|>|<|==)\s*([A-Za-z_][A-Za-z0-9_]*)/g)) applyBound(m[3], flipOp[m[2]], parseFloat(m[1]));
      const neq = {};
      const noteNeq = (name, v) => { (neq[name] ||= new Set()).add(v); };
      for (const m of pre.matchAll(/([A-Za-z_][A-Za-z0-9_]*)\s*!=\s*(-?\d+(?:\.\d+)?)/g)) noteNeq(m[1], parseFloat(m[2]));
      for (const m of pre.matchAll(/(?<![\d.])(-?\d+(?:\.\d+)?)\s*!=\s*([A-Za-z_][A-Za-z0-9_]*)/g)) noteNeq(m[2], parseFloat(m[1]));
      let vacuous = false;
      for (const [name, b] of Object.entries(bounds)) {
        if (b.lo > b.hi || (b.lo === b.hi && (b.loStrict || b.hiStrict))) vacuous = true;
        const banned = neq[name];
        if (banned && b.lo === b.hi && !b.loStrict && !b.hiStrict && banned.has(b.lo)) vacuous = true;
      }
      const rel = new Map();
      for (const m of pre.matchAll(/([A-Za-z_][A-Za-z0-9_]*)\s*(>=|<=|>|<)\s*([A-Za-z_][A-Za-z0-9_]*)/g)) {
        if (m[1] === m[3]) continue;
        const prev = rel.get(m[1] + " " + m[3]);
        rel.set(m[1] + " " + m[3], prev === ">" || m[2] === ">" ? ">" : ">=");
      }
      const names = new Set();
      for (const key of rel.keys()) key.split(" ").forEach((n) => names.add(n));
      for (const a of names) {
        for (const b of names) {
          if (a >= b) continue;
          const ab = rel.get(a + " " + b);
          const ba = rel.get(b + " " + a);
          if (ab && ba && (ab === ">" || ba === ">")) vacuous = true;
        }
      }
      if (vacuous) problems.push("contradictory PRE — the toolchain rejects this as vacuous");
    }
  });
  if (problems.length) return { ok: false, text: [...new Set(problems)].join(" · ") };
  return { ok: true, text: "Shape is complete. This page does not prove it. Proof runs in axiom check, with Z3." };
}

function esc(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
}

function mount(doc) {
  const q = doc.querySelector("[data-search]");
  const hits = doc.querySelector("[data-hits]");
  const here = (doc.location ? doc.location.pathname : location.pathname).includes("/study/") ? "" : "study/";
  let active = -1;
  function options() { return hits ? [...hits.querySelectorAll('[role="option"]')] : []; }
  function paintSearch(s) {
    if (!hits) return;
    hits.innerHTML = "";
    active = -1;
    if (!s) {
      hits.hidden = true;
      if (q) q.setAttribute("aria-expanded", "false");
      return;
    }
    const found = INDEX.filter((p) => (p.title + " " + p.group + " " + p.lede + " " + p.body).toLowerCase().includes(s)).slice(0, 8);
    hits.hidden = false;
    if (q) q.setAttribute("aria-expanded", "true");
    if (!found.length) {
      hits.innerHTML = '<li class="none" role="presentation">No page matches.</li>';
      return;
    }
    hits.innerHTML = found.map((p) => '<li><a role="option" href="' + here + p.slug + '.html"><small>' + esc(p.group) + "</small>" + esc(p.title) + "</a></li>").join("");
  }
  function move(delta) {
    const opts = options();
    if (!opts.length) return;
    active = (active + delta + opts.length) % opts.length;
    opts.forEach((el, i) => el.setAttribute("aria-selected", i === active ? "true" : "false"));
    if (q) q.setAttribute("aria-activedescendant", opts[active].id || (opts[active].id = "hit-" + active));
    opts[active].scrollIntoView({ block: "nearest" });
  }
  if (q && hits) {
    q.addEventListener("input", () => paintSearch(q.value.trim().toLowerCase()));
    q.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Enter" && active >= 0) {
        const opts = options();
        if (opts[active]) { e.preventDefault(); opts[active].click(); }
      } else if (e.key === "Escape") {
        q.value = "";
        paintSearch("");
      }
    });
  }
  const openBtn = doc.querySelector("[data-open]");
  const drawer = doc.querySelector("[data-drawer]");
  let lastFocus = null;
  function closeDrawer() {
    if (!drawer) return;
    drawer.classList.remove("open");
    if (openBtn) openBtn.setAttribute("aria-expanded", "false");
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  if (openBtn && drawer) {
    openBtn.addEventListener("click", () => {
      lastFocus = doc.activeElement;
      drawer.classList.add("open");
      openBtn.setAttribute("aria-expanded", "true");
      const close = drawer.querySelector("[data-close]");
      if (close && close.focus) close.focus();
    });
    drawer.addEventListener("click", (e) => {
      if (e.target === drawer || (e.target.closest && (e.target.closest("a") || e.target.closest("[data-close]")))) closeDrawer();
    });
    drawer.addEventListener("keydown", (e) => {
      if (e.key !== "Tab") return;
      const f = [...drawer.querySelectorAll("a, button")];
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && doc.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && doc.activeElement === last) { e.preventDefault(); first.focus(); }
    });
  }
  doc.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (drawer && drawer.classList.contains("open")) { closeDrawer(); return; }
    if (q && q.value) { q.value = ""; paintSearch(""); }
  });
  const area = doc.querySelector("[data-src]");
  const go = doc.querySelector("[data-check]");
  const verdict = doc.querySelector("[data-verdict]");
  if (area && go && verdict) {
    let live = false;
    const paint = () => {
      const r = check(area.value);
      verdict.textContent = (r.ok ? "Structure OK" : "Broken") + " · " + r.text;
      verdict.className = "verdict " + (r.ok ? "ok" : "bad");
    };
    go.addEventListener("click", () => { live = true; paint(); });
    area.addEventListener("input", () => { if (live) paint(); });
    const examples = doc.querySelector("[data-examples]");
    if (examples) {
      const sample = area.defaultValue;
      const sources = {
        "no-post": sample.replace(/^\s*POST:.*\n/m, ""),
        "conflicting-pre": sample.replace(/^(\s*PRE:).*$/m, "$1 x >= 0 AND x < 0"),
        reset: sample,
      };
      for (const button of examples.querySelectorAll("[data-example]")) {
        button.addEventListener("click", () => {
          area.value = sources[button.dataset.example];
          live = true;
          paint();
        });
      }
      examples.hidden = false;
    }
  }
}

if (typeof module !== "undefined" && module.exports) module.exports = { check, mount };
if (typeof document !== "undefined") mount(document);
