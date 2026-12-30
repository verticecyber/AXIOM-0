"""Phase 26 (AX-TIER-FIDELITY): tier fidelity across every adapter.

Covers PLAN item 10 as amended (A-G + B-01..B-06 + V2-01..V2-03):
recursive PROVED sweep, NO_OUTPUT_PROPERTY guard on five surfaces,
batch precedence, homogeneous/mixed aggregates, instrumented vs
evaluated properties, RUNTIME_GUARDED naming, valid proofs[]
artifacts, graph_commit/build separation, equiv rename, registry
publish_status compatibility, synth/swarm honest labels, LSP tier
diagnostic. Environment: Z3 + gcc required (SMT/native cases);
Node only for the pre-existing playground JS test (skip counted).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from axiomc.lexer_parser import parse_l1
from axiomc.mcp_server import AxiomMCPServer
from axiomc.merkle_cache import AxiomMerkleCache
from axiomc.registry import AxiomMerkleRegistry, RegistryVerificationError
from axiomc.smt_verifier import verify_equivalence, verify_program_smt, verify_node_smt
from axiomc.synth import synthesize_program_cegis
from axiomc.lsp_server import AxiomLSPServer
from examples.operator_policy import operator_policy


def _node(name="#n", tier=None, post=None, pre="x >= -10 AND x <= 10",
          body="%0 = VAL x", ret="%0", profile="@core", extra_spec=""):
    tier_line = f"  TIER: {tier}\n" if tier else ""
    post_line = f"    POST: {post}\n" if post else ""
    return (f"!AXIOM v0.1 {profile}\n@node {name}\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            f"  BUDGET: [Latency<=2ms]\n{tier_line}  SPEC:\n    PRE: {pre}\n{post_line}{extra_spec}"
            f"  BODY:\n    {body}\n    RET {ret}\n")


SMT_OK = _node(name="#s", post="OUT >= 1", pre="x >= 0 AND x <= 1000000",
               body="%0 = ADD [x, 1]")
RUNTIME_OK = _node(tier="RUNTIME_CHECKED", post="OUT >= 0")
RUNTIME_FALSE = _node(tier="RUNTIME_CHECKED", post="OUT >= 100")
FUZZ_NOPROP = _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000")
FUZZ_PROP = _node(tier="FUZZ_BOUNDED", pre="x >= -100000 AND x <= 100000",
                  post="OUT >= -100000 AND OUT <= 100000", extra_spec="    TEST: [1] => 1\n")


class TestPhase26TierFidelity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ax_p26_")
        self.cache = AxiomMerkleCache(cache_dir=os.path.join(self.tmp, "cache"))
        self.srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp"), policy=None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, name, arguments, srv=None):
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": name, "arguments": arguments}}
        return (srv or self.srv).handle_request(req)["result"]["structuredContent"]

    def _check(self, source, srv=None):
        return self._call("axiom_check", {"source": source}, srv=srv)

    # ---- Sweep decidível R7: centro tipado + lexical + banidas (BF26-R6-PEER-01) ----
    @staticmethod
    def _collect_proved_sites(root):
        """Decidable sweep around the typed center (axiomc/tiers.py).

        Completeness mechanism is construction, not enumeration:
        reserved status/tier values are BORN only in axiomc/tiers.py
        (StrEnum vocabularies + SMT-evidence factory); surfaces consume
        members. This collector therefore checks only decidable facts:

        1. Central inventory: whole-value reserved literals inside
           axiomc/tiers.py (enum definitions) register per occurrence.
        2. Lexical scan outside the center: any Python string literal
           whose stripped value IS a reserved enum value (whole-value
           rule), any single-line literal containing a PROVED-family
           reserved value as substring, literal-fragment joins
           (BinOp/JoinedStr of literals joining exactly to a reserved
           value), and the C analogues
           (decoded adjacent-literal groups, macro define values and
           object-like macro uses seeded through quoted #include —
           direct and nested — plus function-like macro invocations
           whose substituted body literals join to a reserved value).
           Prose mentions of reserved tokens inside longer texts
           (docstrings, delta reports, stage names such as
           MISSING_POST_SMT_PROVED) are not status VALUES and are
           deliberately outside this lexical rule — declared scope.
        3. Named banned constructions anywhere under axiomc/**:
           builtin exec/eval/compile/__import__ calls and C
           stringification (#param / digraph %:) in #define bodies
           (comments normalized to whitespace first, so #/**/x is
           caught). Pure token pasting (##) without stringification
           remains a declared residual. In any expression context
           (statement or compound/function/class header), reflective
           access through vars/globals/locals, getattr, importlib's
           import_module, operator.attrgetter, module/class __dict__,
           sys.modules, or __getattribute__ registers a dedicated
           <DYNAMIC_FORMAL_ACCESS:...> marker. Import aliases and local
           aliases are resolved. Benign dynamic getattr sites are
           allowlisted per exact occurrence in the central inventory.
           R13 structural criterion (BF26-R12-PEER-01): reflective
           access in any expression context is a site BY DEFAULT, not by
           enumerated form — any reflective primitive (namespace/
           member tables such as inspect.getmembers, the __builtins__
           table in dict or module form, frame/function/class
           introspection attributes, dynamic-import machinery, or a
           reflective builtin passed as a value through containers,
           partial/reduce/map or defaults) registers the marker
           whether or not its exact spelling was seen before.
        4. Formal-birth references (round 8 proveniência): any
           reference to a FORMAL_CLAIMING_STATUSES member of
           VerdictStatus outside a comparison context (member operand
           of Compare, possibly through Tuple/List/Set/BoolOp), and
           any call to _formal_verdict / _formal_equiv_verdict /
           _derived_formal_status / require_smt_evidence /
           _mint_evidence, registers a site. Legitimate inventoried
           birth points (verifier mints, derived births gated by
           evidence, gated surface publications) are allowlisted by
           exact site with evidence justification; comparisons are
           permitted by construction and are not sites. A new module
           returning VerdictStatus.PROVED — or mutating an
           allowlisted function with a new formal emission — fails
           exactness.
        4b. Formal-symbol bindings (R11 structural criterion, not a form
           list): every new binding occurrence collected from the AST —
           assignment/annassign/augassign/walrus targets, tuple/list/starred
           decomposition, local class attributes, function and lambda parameters (positional,
           kwonly, defaults), for/async-for and comprehension targets,
           with/as targets, except-handler names (bound to the raise
           arguments of the enclosing try), match captures, and
           container/attribute mutation transfers — whose bound value
           denotes VerdictStatus, a formal factory/mint, or (for except
           handlers) contains such a symbol in a raise argument,
           registers ``<FORMAL_BINDING:<symbol>>`` in the binding scope,
           whether or not the bound name is later used. Value resolution
           for references follows the same bindings flow-insensitively
           through names, containers (dict/list/tuple/set subscript by
           literal or dynamic key), conditionals, walrus/starred/await,
           ``__members__``, constructor and ``getattr`` forms,
           ``next``/``iter`` and local function returns/yields, including
           async-for element sources and closure/class scopes, so a formal
           member reached through any of those paths registers its
           ``<FORMAL_REF:...>`` site at the use. Import declarations
           themselves are not binding sites (their uses are); ordinary
           assignments of formal member *values* keep their existing
           ``<FORMAL_REF:...>`` sites at the member expression.
           Declared residual: value flow through arbitrary opaque
           calls and cross-module re-export is not fully resolved;
           direct reflection primitives and local aliases are covered
           by layer 3. Deliberate in-process forgeries remain the
           registered threat-model residual.
        5. Defense-in-depth for rogue files (explicitly NOT the
           completeness claim): a closed-constant string-shaped
           expression in an emitting position (return/assign/
           annassign/augassign/yield/expr subtree) outside the
           center registers an `<UNFOLDED_CLOSED_STRING_EXPR:...>`
           marker instead of guessing a value. Closedness is
           scope-aware (comprehension targets and lambda parameters
           bind locally; builtin/module names are roles, not data).
           Legitimate production occurrences are allowlisted per
           occurrence in the inventory with justification.

        Tier-name tokens are enum values like any other reserved
        value; there is no exemption by string content. All file
        handles are closed.
        """
        import ast as _ast
        import importlib.util as _ilu
        _tspec = _ilu.spec_from_file_location(
            "_axiomc_tiers_sweep", os.path.join(REPO_ROOT, "axiomc", "tiers.py"))
        _tmod = _ilu.module_from_spec(_tspec)
        _tspec.loader.exec_module(_tmod)
        RESERVED = {str(_m) for _m in
                    list(_tmod.DeclaredTier) + list(_tmod.VerdictStatus) + list(_tmod.AssuranceKind)}
        _SUBSTR_RESERVED = {v for v in RESERVED if "PROVED" in v}
        _FORMAL_NAMES = {m.name for m in _tmod.VerdictStatus if m in _tmod.FORMAL_CLAIMING_STATUSES}
        _FORMAL_CALLS = {"_formal_verdict", "_formal_equiv_verdict", "_derived_formal_status",
                         "require_smt_evidence", "_mint_evidence"}
        sites = set()

        # ---------------- Python side ----------------
        _BANNED_CALLS = {"exec", "eval", "compile", "__import__"}
        _NONSTRING_BUILTINS = {"len", "bool", "isinstance", "type", "ord", "hash", "id", "abs",
                                "min", "max", "sum", "any", "all", "print", "open", "getattr",
                                "setattr", "hasattr", "iter", "next", "range", "enumerate", "zip",
                                "sorted", "reversed", "round", "pow", "divmod", "filter", "map",
                                "input", "vars", "dir", "super", "object"}
        _STRINGISH_BUILTINS = {"str", "bytes", "bytearray", "repr", "format", "int"}
        _BUILTIN_ROLES = {"bytes", "bytearray", "str", "int", "list", "dict", "set", "tuple",
                          "float", "bool", "chr", "ord"}

        def _has_str_const(n):
            return any(isinstance(c, _ast.Constant) and isinstance(c.value, (str, bytes)) for c in _ast.walk(n))

        def _dotted(n):
            parts = []
            while isinstance(n, _ast.Attribute):
                parts.append(n.attr)
                n = n.value
            if isinstance(n, _ast.Name):
                parts.append(n.id)
                return ".".join(reversed(parts))
            return None

        def _target_names(t):
            if isinstance(t, _ast.Name):
                return [t.id]
            if isinstance(t, (_ast.Tuple, _ast.List)):
                out = []
                for e in t.elts:
                    out.extend(_target_names(e))
                return out
            return []

        def _kind_of(n, kinds):
            if isinstance(n, _ast.Constant):
                if isinstance(n.value, str):
                    return "str"
                if isinstance(n.value, bytes):
                    return "bytes"
                if isinstance(n.value, int) and not isinstance(n.value, bool):
                    return "int"
                return "other"
            if isinstance(n, _ast.Name):
                return kinds.get(n.id, "other")
            if isinstance(n, _ast.JoinedStr):
                return "str"
            if isinstance(n, (_ast.List, _ast.Dict, _ast.Set)):
                return "container"
            if isinstance(n, _ast.BinOp) and isinstance(n.op, _ast.Add):
                lk = _kind_of(n.left, kinds)
                return lk if lk in ("str", "bytes") else "other"
            return "other"

        def _closed(n, bnd, imps):
            if isinstance(n, _ast.Constant):
                return True
            if isinstance(n, _ast.Name):
                return (isinstance(n.ctx, _ast.Store) or n.id in bnd
                        or n.id in _BUILTIN_ROLES or n.id in _NONSTRING_BUILTINS or n.id in _STRINGISH_BUILTINS)
            if isinstance(n, _ast.Lambda):
                params = {a.arg for a in list(n.args.posonlyargs) + list(n.args.args) + list(n.args.kwonlyargs)}
                if n.args.vararg:
                    params.add(n.args.vararg.arg)
                if n.args.kwarg:
                    params.add(n.args.kwarg.arg)
                return _closed(n.body, bnd | params, imps)
            if isinstance(n, (_ast.ListComp, _ast.SetComp, _ast.GeneratorExp, _ast.DictComp)):
                cur = set(bnd)
                for gen in n.generators:
                    if not _closed(gen.iter, cur, imps):
                        return False
                    cur |= set(_target_names(gen.target))
                    for cond in gen.ifs:
                        if not _closed(cond, cur, imps):
                            return False
                if isinstance(n, _ast.DictComp):
                    return _closed(n.key, cur, imps) and _closed(n.value, cur, imps)
                return _closed(n.elt, cur, imps)
            if isinstance(n, _ast.Call):
                if not all(_closed(a, bnd, imps) for a in n.args):
                    return False
                if not all(_closed(k.value, bnd, imps) for k in n.keywords):
                    return False
                f = n.func
                if isinstance(f, _ast.Name):
                    return True
                if isinstance(f, _ast.Attribute):
                    r = f.value
                    if isinstance(r, _ast.Name) and (r.id in imps or r.id in _BUILTIN_ROLES) and r.id not in bnd:
                        return True
                    if isinstance(r, _ast.Attribute):
                        dotted = _dotted(r)
                        if dotted:
                            root_name = dotted.split(".")[0]
                            if (root_name in imps or root_name in _BUILTIN_ROLES) and root_name not in bnd:
                                return True
                    return _closed(r, bnd, imps)
                return _closed(f, bnd, imps)
            if isinstance(n, _ast.Attribute):
                if isinstance(n.value, _ast.Name) and (n.value.id in imps or n.value.id in _BUILTIN_ROLES) and n.value.id not in bnd:
                    return True
                return _closed(n.value, bnd, imps)
            if isinstance(n, _ast.NamedExpr):
                return _closed(n.value, bnd, imps)
            for ch in _ast.iter_child_nodes(n):
                if isinstance(ch, _ast.expr) and not _closed(ch, bnd, imps):
                    return False
                if isinstance(ch, _ast.keyword) and not _closed(ch.value, bnd, imps):
                    return False
                if isinstance(ch, _ast.comprehension):
                    return False
            return True

        def _data_kind(n, kinds):
            if isinstance(n, _ast.Constant):
                if isinstance(n.value, str):
                    return "str"
                if isinstance(n.value, bytes):
                    return "bytes"
                if isinstance(n.value, int) and not isinstance(n.value, bool):
                    return "int"
                return "other"
            if isinstance(n, _ast.Name):
                if n.id in kinds:
                    return kinds[n.id]
                return {"bytes": "bytes", "bytearray": "bytes", "str": "str", "int": "int"}.get(n.id, "other")
            if isinstance(n, _ast.JoinedStr):
                return "str"
            if isinstance(n, _ast.BinOp) and isinstance(n.op, _ast.Add):
                lk = _data_kind(n.left, kinds)
                return lk if lk in ("str", "bytes") else "other"
            if isinstance(n, _ast.Subscript):
                bk = _data_kind(n.value, kinds)
                return bk if bk in ("str", "bytes") else "other"
            if isinstance(n, _ast.IfExp):
                bk = _data_kind(n.body, kinds)
                return bk if bk in ("str", "bytes", "int") else "other"
            if isinstance(n, _ast.Call):
                f = n.func
                if isinstance(f, _ast.Attribute):
                    rk = _data_kind(f.value, kinds)
                    return rk if rk in ("str", "bytes", "int") else "other"
                if isinstance(f, _ast.Name):
                    return {"str": "str", "bytes": "bytes", "bytearray": "bytes",
                            "chr": "str", "repr": "str", "format": "str"}.get(f.id, "other")
                return "other"
            return "other"

        def _mentions_bound(n, bnd):
            return any(isinstance(x, _ast.Name) and isinstance(x.ctx, _ast.Load) and x.id in bnd
                       for x in _ast.walk(n))

        def _has_scope_form(n):
            return any(isinstance(x, (_ast.Lambda, _ast.ListComp, _ast.SetComp, _ast.DictComp, _ast.GeneratorExp))
                       for x in _ast.walk(n))

        def _prohibited_marker(node, bound, kinds, imps, local_defs):
            # bound: dict name->kind of data bindings in scope
            if not _closed(node, set(bound.keys()), imps):
                return None
            if not (_has_str_const(node) or _mentions_bound(node, set(bound.keys()))
                    or _data_kind(node, kinds) in ("str", "bytes")):
                return None
            if isinstance(node, _ast.BinOp):
                if _has_str_const(node) or _kind_of(node.left, kinds) in ("str", "bytes") or _kind_of(node.right, kinds) in ("str", "bytes"):
                    return "<UNFOLDED_CLOSED_STRING_EXPR:BinOp>"
                return None
            if isinstance(node, _ast.JoinedStr):
                # Plain interpolation of bound names/constants is normal
                # message formatting; only call-producing interpolations
                # are string-transform shapes here (literal fragment
                # joins are registered by the fragment rule instead).
                if any(isinstance(v, _ast.FormattedValue) and isinstance(v.value, _ast.Call) for v in node.values):
                    return "<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>"
                return None
            if isinstance(node, _ast.Subscript):
                if _has_str_const(node) or _kind_of(node.value, kinds) in ("str", "bytes"):
                    return "<UNFOLDED_CLOSED_STRING_EXPR:Subscript>"
                return None
            if isinstance(node, _ast.IfExp):
                if _has_str_const(node.body) or _has_str_const(node.orelse):
                    return "<UNFOLDED_CLOSED_STRING_EXPR:IfExp>"
                return None
            if isinstance(node, _ast.Call):
                if not _has_str_const(node) and not _mentions_bound(node, set(bound.keys())) and _data_kind(node, kinds) not in ("str", "bytes"):
                    return None
                f = node.func
                if isinstance(f, _ast.Attribute):
                    if f.attr == "compile" and isinstance(f.value, _ast.Name) and f.value.id == "re":
                        return None
                    if f.attr == "__init__":
                        return None
                    # Typed exemptions (return types cannot be a status
                    # string): z3 prover-object constructors (StrVal
                    # explicitly NOT exempt), ctypes pointer helpers,
                    # os.path predicates (bool), re match-extraction
                    # (Match/substring extraction, not construction —
                    # re.sub remains flagged).
                    if isinstance(f.value, _ast.Name) and f.value.id == "z3" and f.attr != "StrVal":
                        return None
                    if isinstance(f.value, _ast.Name) and f.value.id == "ctypes" and f.attr in ("byref", "cast", "pointer", "POINTER"):
                        return None
                    if isinstance(f.value, _ast.Name) and f.value.id == "re" and f.attr in ("match", "fullmatch", "search", "findall", "finditer", "split"):
                        return None
                    recv = f.value
                    if isinstance(recv, _ast.Name) and (recv.id in imps or recv.id in _BUILTIN_ROLES) and recv.id not in bound:
                        return f"<UNFOLDED_CLOSED_STRING_EXPR:module:{recv.id}.{f.attr}>"
                    if isinstance(recv, _ast.Attribute):
                        dotted = _dotted(recv)
                        if dotted:
                            if dotted == "os.path" and f.attr in ("exists", "isfile", "isdir", "islink", "isabs"):
                                return None
                            root_name = dotted.split(".")[0]
                            if root_name in imps and root_name not in bound:
                                return f"<UNFOLDED_CLOSED_STRING_EXPR:module:{dotted}.{f.attr}>"
                    if isinstance(recv, (_ast.List, _ast.Dict, _ast.Set, _ast.Tuple)):
                        return None
                    if isinstance(recv, _ast.Name) and kinds.get(recv.id) == "container":
                        return None
                    if _data_kind(recv, kinds) in ("str", "bytes", "int"):
                        return f"<UNFOLDED_CLOSED_STRING_EXPR:method:{f.attr}>"
                    return None
                if isinstance(f, _ast.Name):
                    nm = f.id
                    if nm in local_defs or nm in _NONSTRING_BUILTINS:
                        return None
                    if nm in ("bytes", "bytearray") and (len(node.args) == 0 or (len(node.args) == 1 and isinstance(node.args[0], (_ast.List, _ast.Tuple)))):
                        return None
                    if nm in _STRINGISH_BUILTINS:
                        return f"<UNFOLDED_CLOSED_STRING_EXPR:call:{nm}>"
                    if nm in imps:
                        info = imps[nm]
                        if isinstance(info, tuple):
                            mod, level = info
                            if level:
                                return None
                            root_mod = (mod or "").split(".")[0]
                            if not root_mod or root_mod == "axiomc":
                                return None
                            return f"<UNFOLDED_CLOSED_STRING_EXPR:import:{root_mod}.{nm}>"
                    return None
                if _has_str_const(node):
                    return "<UNFOLDED_CLOSED_STRING_EXPR:call:dynamic>"
                return None
            return None

        def _scan_py(path, rel):
            with open(path, encoding="utf-8", errors="ignore") as fh:
                src = fh.read()
            try:
                tree = _ast.parse(src)
            except SyntaxError:
                return
            imps = {}
            local_defs = set()
            formal_aliases = {}
            _reflection_imports = {}
            for _nx in _ast.walk(tree):
                if isinstance(_nx, _ast.Import):
                    for _a in _nx.names:
                        imps[_a.asname or _a.name.split(".")[0]] = _a.name.split(".")[0]
                        _rname = _a.asname or _a.name.split(".")[0]
                        _reflection_imports[_rname] = (
                            _a.name if _a.asname else _a.name.split(".")[0])
                        if _a.name == "axiomc.tiers":
                            formal_aliases[_a.asname or "axiomc"] = _a.name if _a.asname else "axiomc"
                        elif _a.name == "axiomc":
                            formal_aliases[_a.asname or "axiomc"] = "axiomc"
                elif isinstance(_nx, _ast.ImportFrom):
                    for _a in _nx.names:
                        imps[_a.asname or _a.name] = ((_nx.module or ""), _nx.level)
                        _reflection_imports[_a.asname or _a.name] = (
                            f"{_nx.module}.{_a.name}" if _nx.module else _a.name)
                        _base = None
                        if _nx.module == "axiomc.tiers":
                            _base = "axiomc.tiers"
                        elif _nx.module == "axiomc":
                            _base = "axiomc"
                        elif _nx.module == "tiers" and _nx.level and rel.startswith("axiomc/"):
                            _base = "axiomc.tiers"
                        elif _nx.module is None and _nx.level and rel.startswith("axiomc/"):
                            _base = "axiomc"
                        if _base:
                            formal_aliases[_a.asname or _a.name] = f"{_base}.{_a.name}"
                elif isinstance(_nx, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
                    local_defs.add(_nx.name)

            _assignment_sources = {}
            for _alias_node in _ast.walk(tree):
                if isinstance(_alias_node, _ast.Assign) and len(_alias_node.targets) == 1:
                    _target, _value = _alias_node.targets[0], _alias_node.value
                elif isinstance(_alias_node, _ast.AnnAssign):
                    _target, _value = _alias_node.target, _alias_node.value
                elif isinstance(_alias_node, _ast.NamedExpr):
                    _target, _value = _alias_node.target, _alias_node.value
                else:
                    continue
                if isinstance(_target, _ast.Name) and _value is not None:
                    _assignment_sources[_target.id] = _value

            # Keep binding aliases scoped to the function/class where they
            # are introduced. Resolve only finite Python binding forms that
            # carry a reference to the formal-status enum.
            _scoped_assignment_sources = {}
            # R11 structural binding inventory: every binding occurrence
            # (scope, name, value expr, line, col, contains-check flag).
            # Populated by _bind_alias_target and the parameter/handler/
            # mutation collectors below; consumed after the resolver is
            # defined. This is criterion-based, not a list of seen forms.
            _binding_occurrences = []
            _except_bound = {}
            _function_returns = {}
            _function_params = {}
            _class_scopes = {}
            for _fnode in _ast.walk(tree):
                if isinstance(_fnode, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                    _function_params[_fnode.name] = [
                        a.arg for a in list(_fnode.args.posonlyargs)
                        + list(_fnode.args.args) + list(_fnode.args.kwonlyargs)]

            def _record_binding(_scope, _name, _value, _lineno, _col, _contains=False):
                _binding_occurrences.append(
                    (_scope, _name, _value, _lineno, _col, _contains))

            def _bind_alias_target(_target, _value, _scope):
                if isinstance(_target, _ast.Name):
                    _scoped_assignment_sources[(_scope, _target.id)] = _value
                    _record_binding(_scope, _target.id, _value,
                                     _target.lineno, _target.col_offset)
                elif isinstance(_target, _ast.Starred):
                    _bind_alias_target(_target.value, _value, _scope)
                elif isinstance(_target, (_ast.Tuple, _ast.List)):
                    if (isinstance(_value, (_ast.Tuple, _ast.List))
                            and len(_target.elts) == len(_value.elts)):
                        for _t, _v in zip(_target.elts, _value.elts):
                            _bind_alias_target(_t, _v, _scope)
                    else:
                        for _t in _target.elts:
                            _bind_alias_target(_t, _value, _scope)
                elif isinstance(_target, (_ast.Attribute, _ast.Subscript)):
                    _record_binding(_scope, "<store>", _value,
                                     _target.lineno, _target.col_offset)

            def _element_value(_iter):
                # Abstract element value of an iterable expression for a
                # for/comprehension target: a literal element for a
                # singleton, the whole literal tuple otherwise (the
                # resolver picks any formal element), keys for a dict,
                # else the iterable expression itself.
                if isinstance(_iter, (_ast.List, _ast.Tuple, _ast.Set)):
                    if len(_iter.elts) == 1:
                        return _iter.elts[0]
                    if len(_iter.elts) > 1:
                        return _ast.Tuple(elts=list(_iter.elts), ctx=_ast.Load())
                    return None
                if isinstance(_iter, _ast.Dict):
                    _keys = [k for k in _iter.keys if k is not None]
                    if len(_keys) == 1:
                        return _keys[0]
                    if len(_keys) > 1:
                        return _ast.Tuple(elts=list(_keys), ctx=_ast.Load())
                    return None
                return _iter

            def _context_bound_value(_expr):
                if (isinstance(_expr, _ast.Call)
                        and (_dotted(_expr.func) or "").split(".")[-1] == "nullcontext"
                        and _expr.args):
                    return _expr.args[0]
                return _expr

            def _collect_scoped_bindings(_node, _scope="<module>"):
                if isinstance(_node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                    _fn_scope = f"{_scope}.{_node.name}" if _scope != "<module>" else _node.name
                    _all_args = list(_node.args.posonlyargs) + list(_node.args.args)
                    _function_params[_node.name] = [a.arg for a in _all_args] + [
                        a.arg for a in _node.args.kwonlyargs]
                    for _arg in _all_args + list(_node.args.kwonlyargs):
                        _scoped_assignment_sources.setdefault((_fn_scope, _arg.arg), None)
                    if _node.args.vararg:
                        _scoped_assignment_sources.setdefault((_fn_scope, _node.args.vararg.arg), None)
                    if _node.args.kwarg:
                        _scoped_assignment_sources.setdefault((_fn_scope, _node.args.kwarg.arg), None)
                    if _node.args.defaults:
                        for _arg, _default in zip(_all_args[-len(_node.args.defaults):], _node.args.defaults):
                            _scoped_assignment_sources[(_fn_scope, _arg.arg)] = _default
                            _record_binding(_fn_scope, _arg.arg, _default,
                                             _arg.lineno, _arg.col_offset)
                    for _arg, _default in zip(_node.args.kwonlyargs, _node.args.kw_defaults):
                        if _default is not None:
                            _scoped_assignment_sources[(_fn_scope, _arg.arg)] = _default
                            _record_binding(_fn_scope, _arg.arg, _default,
                                             _arg.lineno, _arg.col_offset)

                    def _collect_returns(_n):
                        if isinstance(_n, (_ast.FunctionDef, _ast.AsyncFunctionDef,
                                           _ast.ClassDef, _ast.Lambda)):
                            return
                        if isinstance(_n, (_ast.Return, _ast.Yield, _ast.YieldFrom)) and _n.value is not None:
                            _function_returns.setdefault(_node.name, []).append(
                                (_fn_scope, _n.value))
                        for _ch in _ast.iter_child_nodes(_n):
                            _collect_returns(_ch)
                    for _stmt in _node.body:
                        _collect_returns(_stmt)
                    for _stmt in _node.body:
                        _collect_scoped_bindings(_stmt, _fn_scope)
                    return
                if isinstance(_node, _ast.Lambda):
                    _all_args = list(_node.args.posonlyargs) + list(_node.args.args)
                    for _arg in _all_args + list(_node.args.kwonlyargs):
                        _scoped_assignment_sources.setdefault((_scope, _arg.arg), None)
                    if _node.args.vararg:
                        _scoped_assignment_sources.setdefault((_scope, _node.args.vararg.arg), None)
                    if _node.args.kwarg:
                        _scoped_assignment_sources.setdefault((_scope, _node.args.kwarg.arg), None)
                    if _node.args.defaults:
                        for _arg, _default in zip(_all_args[-len(_node.args.defaults):], _node.args.defaults):
                            _scoped_assignment_sources[(_scope, _arg.arg)] = _default
                            _record_binding(_scope, _arg.arg, _default,
                                             _arg.lineno, _arg.col_offset)
                    for _arg, _default in zip(_node.args.kwonlyargs, _node.args.kw_defaults):
                        if _default is not None:
                            _scoped_assignment_sources[(_scope, _arg.arg)] = _default
                            _record_binding(_scope, _arg.arg, _default,
                                             _arg.lineno, _arg.col_offset)
                    _collect_scoped_bindings(_node.body, _scope)
                    return
                if isinstance(_node, _ast.ClassDef):
                    _cls_scope = f"{_scope}.{_node.name}" if _scope != "<module>" else _node.name
                    _class_scopes[(_scope, _node.name)] = _cls_scope
                    for _stmt in _node.body:
                        _collect_scoped_bindings(_stmt, _cls_scope)
                    return
                if isinstance(_node, _ast.Assign):
                    for _target in _node.targets:
                        _bind_alias_target(_target, _node.value, _scope)
                elif isinstance(_node, _ast.AnnAssign) and _node.value is not None:
                    _bind_alias_target(_node.target, _node.value, _scope)
                elif isinstance(_node, _ast.AugAssign):
                    _bind_alias_target(_node.target, _node.value, _scope)
                elif isinstance(_node, _ast.NamedExpr):
                    _bind_alias_target(_node.target, _node.value, _scope)
                elif isinstance(_node, (_ast.For, _ast.AsyncFor)):
                    _bind_alias_target(_node.target, _element_value(_node.iter), _scope)
                    for _stmt in _node.body + _node.orelse:
                        _collect_scoped_bindings(_stmt, _scope)
                    return
                elif isinstance(_node, (_ast.With, _ast.AsyncWith)):
                    for _item in _node.items:
                        if _item.optional_vars is not None:
                            _bind_alias_target(
                                _item.optional_vars,
                                _context_bound_value(_item.context_expr),
                                _scope)
                    for _stmt in _node.body:
                        _collect_scoped_bindings(_stmt, _scope)
                    return
                if isinstance(_node, (_ast.ListComp, _ast.SetComp,
                                      _ast.GeneratorExp, _ast.DictComp)):
                    for _gen in _node.generators:
                        _bind_alias_target(_gen.target, _element_value(_gen.iter), _scope)
                        _collect_scoped_bindings(_gen.iter, _scope)
                        for _cond in _gen.ifs:
                            _collect_scoped_bindings(_cond, _scope)
                    if isinstance(_node, _ast.DictComp):
                        _collect_scoped_bindings(_node.key, _scope)
                        _collect_scoped_bindings(_node.value, _scope)
                    else:
                        _collect_scoped_bindings(_node.elt, _scope)
                    return
                _try_types = tuple(_t for _t in (
                    getattr(_ast, "Try", None), getattr(_ast, "TryStar", None)) if _t)
                if _try_types and isinstance(_node, _try_types):
                    _raise_args = []

                    def _collect_raises(_n):
                        if isinstance(_n, (_ast.FunctionDef, _ast.AsyncFunctionDef,
                                           _ast.ClassDef, _ast.Lambda)):
                            return
                        if isinstance(_n, _ast.Raise) and _n.exc is not None:
                            if isinstance(_n.exc, _ast.Call):
                                _raise_args.extend(_n.exc.args)
                            else:
                                _raise_args.append(_n.exc)
                        for _ch in _ast.iter_child_nodes(_n):
                            _collect_raises(_ch)
                    for _stmt in _node.body:
                        _collect_raises(_stmt)
                    for _handler in _node.handlers:
                        if _handler.name:
                            _except_bound[(_scope, _handler.name)] = list(_raise_args)
                            _synth = (_ast.Tuple(elts=list(_raise_args), ctx=_ast.Load())
                                      if _raise_args else None)
                            _scoped_assignment_sources[(_scope, _handler.name)] = _synth
                            _record_binding(_scope, _handler.name, _synth,
                                             _handler.lineno, _handler.col_offset, True)
                        for _stmt in _handler.body:
                            _collect_scoped_bindings(_stmt, _scope)
                    for _stmt in _node.orelse + _node.finalbody:
                        _collect_scoped_bindings(_stmt, _scope)
                    return
                _match_cls = getattr(_ast, "Match", None)
                if _match_cls is not None and isinstance(_node, _match_cls):
                    def _bind_pattern(_pat, _subject):
                        if isinstance(_pat, _ast.MatchAs):
                            if _pat.name:
                                _scoped_assignment_sources[(_scope, _pat.name)] = _subject
                                _record_binding(_scope, _pat.name, _subject,
                                                 _pat.lineno, _pat.col_offset)
                            if _pat.pattern is not None:
                                _bind_pattern(_pat.pattern, _subject)
                        elif isinstance(_pat, _ast.MatchStar):
                            if _pat.name:
                                _scoped_assignment_sources[(_scope, _pat.name)] = _subject
                                _record_binding(_scope, _pat.name, _subject,
                                                 _pat.lineno, _pat.col_offset)
                        elif isinstance(_pat, _ast.MatchSequence):
                            if (isinstance(_subject, (_ast.Tuple, _ast.List))
                                    and len(_subject.elts) == len(_pat.patterns)):
                                for _sp, _sv in zip(_pat.patterns, _subject.elts):
                                    _bind_pattern(_sp, _sv)
                            else:
                                for _sp in _pat.patterns:
                                    _bind_pattern(_sp, _subject)
                        elif isinstance(_pat, _ast.MatchOr):
                            for _sp in _pat.patterns:
                                _bind_pattern(_sp, _subject)
                        elif isinstance(_pat, _ast.MatchMapping):
                            if (isinstance(_subject, _ast.Dict)
                                    and len(_subject.values) == len(_pat.patterns)):
                                for _sp, _sv in zip(_pat.patterns, _subject.values):
                                    _bind_pattern(_sp, _sv)
                            else:
                                for _sp in _pat.patterns:
                                    _bind_pattern(_sp, _subject)
                            if _pat.rest:
                                _scoped_assignment_sources[(_scope, _pat.rest)] = _subject
                                _record_binding(_scope, _pat.rest, _subject,
                                                 _pat.lineno, _pat.col_offset)
                        elif isinstance(_pat, _ast.MatchClass):
                            for _sp in list(_pat.patterns) + list(_pat.kwd_patterns):
                                _bind_pattern(_sp, _subject)
                    _collect_scoped_bindings(_node.subject, _scope)
                    for _case in _node.cases:
                        _bind_pattern(_case.pattern, _node.subject)
                        if _case.guard is not None:
                            _collect_scoped_bindings(_case.guard, _scope)
                        for _stmt in _case.body:
                            _collect_scoped_bindings(_stmt, _scope)
                    return
                if isinstance(_node, _ast.Call):
                    _mut_args = []
                    if (isinstance(_node.func, _ast.Attribute)
                            and _node.func.attr in ("append", "extend", "insert", "update",
                                                    "setdefault", "add")):
                        _mut_args = list(_node.args)
                    elif (isinstance(_node.func, _ast.Name)
                            and _node.func.id == "setattr" and len(_node.args) >= 3):
                        _mut_args = list(_node.args[2:])
                    for _a in _mut_args:
                        _record_binding(_scope, "<mutate>", _a, _a.lineno, _a.col_offset)
                    _call_params = []
                    if isinstance(_node.func, _ast.Lambda):
                        _call_params = [a.arg for a in list(
                            _node.func.args.posonlyargs) + list(_node.func.args.args)]
                    elif (isinstance(_node.func, _ast.Name)
                            and _node.func.id in _function_params):
                        _call_params = list(_function_params[_node.func.id])
                    for _pname, _aval in zip(_call_params, _node.args):
                        _scoped_assignment_sources[(_scope, _pname)] = _aval
                        _record_binding(_scope, _pname, _aval, _aval.lineno, _aval.col_offset)
                    for _kw in _node.keywords:
                        if _kw.arg:
                            _scoped_assignment_sources[(_scope, _kw.arg)] = _kw.value
                            _record_binding(_scope, _kw.arg, _kw.value,
                                             _kw.value.lineno, _kw.value.col_offset)
                for _child in _ast.iter_child_nodes(_node):
                    _collect_scoped_bindings(_child, _scope)

            _collect_scoped_bindings(tree)

            def _is_class_path(_p):
                return _p == "VerdictStatus" or (_p or "").endswith(".VerdictStatus")

            def _is_formal_path(_p):
                if not _p:
                    return False
                if _is_class_path(_p):
                    return True
                if _p.startswith("VerdictStatus."):
                    _second = _p.split(".")[1]
                    return _second in _FORMAL_NAMES or _second == "<dynamic>"
                return _p.rsplit(".", 1)[-1] in _FORMAL_CALLS

            def _name_source(_n, _scope):
                _key = (_scope, _n.id)
                if _key in _scoped_assignment_sources:
                    return True, _scoped_assignment_sources[_key]
                _parts = _scope.split(".")
                for _depth in range(len(_parts) - 1, 0, -1):
                    _parent_key = (".".join(_parts[:_depth]), _n.id)
                    if _parent_key in _scoped_assignment_sources:
                        return True, _scoped_assignment_sources[_parent_key]
                if _n.id in formal_aliases:
                    return True, None
                if _n.id in _assignment_sources:
                    return True, _assignment_sources[_n.id]
                return False, None

            def _container_exprs(_n, _scope, _seen):
                if isinstance(_n, (_ast.List, _ast.Tuple, _ast.Set)):
                    return list(_n.elts)
                if isinstance(_n, _ast.Dict):
                    return list(_n.values)
                if isinstance(_n, _ast.Name):
                    if _n.id in _seen:
                        return []
                    _found, _src = _name_source(_n, _scope)
                    if _found and _src is not None:
                        return _container_exprs(_src, _scope, _seen | {_n.id})
                    return []
                if isinstance(_n, (_ast.NamedExpr, _ast.Starred, _ast.Await)):
                    return _container_exprs(_n.value, _scope, _seen)
                if isinstance(_n, _ast.IfExp):
                    return (_container_exprs(_n.body, _scope, _seen)
                            + _container_exprs(_n.orelse, _scope, _seen))
                if isinstance(_n, _ast.BoolOp):
                    _out = []
                    for _v in _n.values:
                        _out.extend(_container_exprs(_v, _scope, _seen))
                    return _out
                if isinstance(_n, _ast.Call):
                    _fn = _n.func.id if isinstance(_n.func, _ast.Name) else (
                        _n.func.attr if isinstance(_n.func, _ast.Attribute) else None)
                    if _fn in ("iter", "list", "tuple", "set", "frozenset",
                               "nullcontext", "reversed", "sorted") and _n.args:
                        return _container_exprs(_n.args[0], _scope, _seen)
                    return []
                if isinstance(_n, _ast.Subscript):
                    _out = []
                    for _e in _subscript_element_exprs(_n, _scope, _seen):
                        _out.extend(_container_exprs(_e, _scope, _seen))
                    return _out
                return []

            def _unwrap_literal(_n, _scope, _seen):
                if isinstance(_n, (_ast.List, _ast.Tuple, _ast.Set, _ast.Dict)):
                    return _n
                if isinstance(_n, _ast.Name):
                    if _n.id in _seen:
                        return None
                    _found, _src = _name_source(_n, _scope)
                    if _found and _src is not None:
                        return _unwrap_literal(_src, _scope, _seen | {_n.id})
                    return None
                if isinstance(_n, (_ast.NamedExpr, _ast.Starred, _ast.Await)):
                    return _unwrap_literal(_n.value, _scope, _seen)
                if isinstance(_n, _ast.IfExp):
                    return (_unwrap_literal(_n.body, _scope, _seen)
                            or _unwrap_literal(_n.orelse, _scope, _seen))
                if isinstance(_n, _ast.Call):
                    _fn = _n.func.id if isinstance(_n.func, _ast.Name) else (
                        _n.func.attr if isinstance(_n.func, _ast.Attribute) else None)
                    if _fn in ("iter", "list", "tuple", "set", "frozenset",
                               "nullcontext") and _n.args:
                        return _unwrap_literal(_n.args[0], _scope, _seen)
                return None

            def _subscript_element_exprs(_n, _scope, _seen):
                _base = _n.value
                _bp = _resolve_formal_name(_base, _seen, _scope)
                if _bp and _bp.startswith("__EXCEPT_ARGS__:"):
                    _nm = _bp.split(":", 2)[2] if _bp.count(":") >= 2 else ""
                    _args = _except_bound.get((_scope, _nm), [])
                    if (isinstance(_n.slice, _ast.Constant)
                            and isinstance(_n.slice.value, int)
                            and not isinstance(_n.slice.value, bool)):
                        _idx = _n.slice.value
                        if _idx < 0:
                            _idx += len(_args)
                        return [_args[_idx]] if 0 <= _idx < len(_args) else []
                    return list(_args)
                _lit = _unwrap_literal(_base, _scope, _seen)
                if isinstance(_lit, _ast.Dict):
                    if isinstance(_n.slice, _ast.Constant):
                        for _k, _v in zip(_lit.keys, _lit.values):
                            if isinstance(_k, _ast.Constant) and _k.value == _n.slice.value:
                                return [_v]
                    return list(_lit.values)
                _vals = (_container_exprs(_lit, _scope, _seen) if _lit is not None
                         else _container_exprs(_base, _scope, _seen))
                if (isinstance(_n.slice, _ast.Constant)
                        and isinstance(_n.slice.value, int)
                        and not isinstance(_n.slice.value, bool)):
                    _idx = _n.slice.value
                    if _idx < 0:
                        _idx += len(_vals)
                    return [_vals[_idx]] if 0 <= _idx < len(_vals) else []
                return list(_vals)

            def _resolve_call(_n, _scope, _seen):
                _func = _n.func
                _plain = _func.id if isinstance(_func, _ast.Name) else (
                    _func.attr if isinstance(_func, _ast.Attribute) else None)
                if isinstance(_func, _ast.Name) and _func.id == "getattr" and len(_n.args) >= 2:
                    _bp = _resolve_formal_name(_n.args[0], _seen, _scope)
                    if _is_class_path(_bp):
                        if isinstance(_n.args[1], _ast.Constant) and isinstance(_n.args[1].value, str):
                            return f"VerdictStatus.{_n.args[1].value}"
                        return "VerdictStatus.<dynamic>"
                    if _bp in ("axiomc", "axiomc.tiers") and isinstance(
                            _n.args[1], _ast.Constant) and isinstance(_n.args[1].value, str):
                        return f"axiomc.tiers.{_n.args[1].value}"
                    return None
                if _plain == "nullcontext" and _n.args:
                    return _resolve_formal_name(_n.args[0], _seen, _scope)
                if _plain in ("iter", "list", "tuple", "set", "frozenset",
                              "reversed", "sorted") and _n.args:
                    _r = _resolve_formal_name(_n.args[0], _seen, _scope)
                    if _is_formal_path(_r):
                        return _r
                    for _e in _container_exprs(_n.args[0], _scope, _seen):
                        _r = _resolve_formal_name(_e, _seen, _scope)
                        if _is_formal_path(_r):
                            return _r
                    return None
                if _plain == "next" and _n.args:
                    return _resolve_formal_name(_n.args[0], _seen, _scope)
                if isinstance(_func, _ast.Name) and _func.id in _function_returns:
                    _call_key = f"<call:{_func.id}>"
                    if _call_key in _seen:
                        return None
                    for _dscope, _ret in _function_returns[_func.id]:
                        _r = _resolve_formal_name(_ret, _seen | {_call_key}, _dscope)
                        if _is_formal_path(_r):
                            return _r
                    return None
                return None

            def _resolve_formal_name(_n, _seen=frozenset(), _scope="<module>"):
                if isinstance(_n, _ast.Name):
                    _class_scope = _class_scopes.get((_scope, _n.id))
                    if _class_scope is not None:
                        return _class_scope
                    _key = (_scope, _n.id)
                    if _key in _scoped_assignment_sources:
                        _source = _scoped_assignment_sources[_key]
                        if _source is None:
                            return None
                        if _n.id not in _seen:
                            return _resolve_formal_name(
                                _source, _seen | {_n.id}, _scope)
                        return None
                    if _n.id in formal_aliases:
                        return formal_aliases[_n.id]
                    if _n.id in _assignment_sources and _n.id not in _seen:
                        return _resolve_formal_name(
                            _assignment_sources[_n.id], _seen | {_n.id}, _scope)
                    return _n.id
                if isinstance(_n, _ast.Attribute):
                    if (_n.attr == "args" and isinstance(_n.value, _ast.Name)
                            and (_scope, _n.value.id) in _except_bound):
                        return f"__EXCEPT_ARGS__:{_scope}:{_n.value.id}"
                    _base = _resolve_formal_name(_n.value, _seen, _scope)
                    if _base is None or _base.startswith("__EXCEPT_ARGS__"):
                        return None
                    if _is_class_path(_base):
                        return f"VerdictStatus.{_n.attr}"
                    if _base in _class_scopes.values():
                        _member_key = (_base, _n.attr)
                        if _member_key in _scoped_assignment_sources:
                            _member_source = _scoped_assignment_sources[_member_key]
                            if _member_source is not None:
                                _member_path = _resolve_formal_name(
                                    _member_source, _seen, _base)
                                if _is_formal_path(_member_path):
                                    return _member_path
                    return f"{_base}.{_n.attr}"
                if isinstance(_n, _ast.NamedExpr):
                    return _resolve_formal_name(_n.value, _seen, _scope)
                if isinstance(_n, (_ast.Starred, _ast.Await)):
                    return _resolve_formal_name(_n.value, _seen, _scope)
                if isinstance(_n, _ast.IfExp):
                    _r = _resolve_formal_name(_n.body, _seen, _scope)
                    return _r if _is_formal_path(_r) else _resolve_formal_name(
                        _n.orelse, _seen, _scope)
                if isinstance(_n, _ast.BoolOp):
                    for _v in _n.values:
                        _r = _resolve_formal_name(_v, _seen, _scope)
                        if _is_formal_path(_r):
                            return _r
                    return None
                if isinstance(_n, (_ast.Tuple, _ast.List, _ast.Set)):
                    for _elt in _n.elts:
                        _candidate = _resolve_formal_name(_elt, _seen, _scope)
                        if _is_formal_path(_candidate):
                            return _candidate
                    return None
                if isinstance(_n, _ast.Dict):
                    for _v in _n.values:
                        _candidate = _resolve_formal_name(_v, _seen, _scope)
                        if _is_formal_path(_candidate):
                            return _candidate
                    return None
                if isinstance(_n, (_ast.ListComp, _ast.SetComp, _ast.GeneratorExp)):
                    return _resolve_formal_name(_n.elt, _seen, _scope)
                if isinstance(_n, _ast.DictComp):
                    return _resolve_formal_name(_n.value, _seen, _scope)
                if isinstance(_n, _ast.Subscript):
                    if (isinstance(_n.value, _ast.Attribute)
                            and _n.value.attr == "__members__"
                            and _is_class_path(_resolve_formal_name(
                                _n.value.value, _seen, _scope))):
                        if (isinstance(_n.slice, _ast.Constant)
                                and isinstance(_n.slice.value, str)):
                            return f"VerdictStatus.{_n.slice.value}"
                        return "VerdictStatus.<dynamic>"
                    for _e in _subscript_element_exprs(_n, _scope, _seen):
                        _r = _resolve_formal_name(_e, _seen, _scope)
                        if _is_formal_path(_r):
                            return _r
                    _elems = _subscript_element_exprs(_n, _scope, _seen)
                    return _resolve_formal_name(_elems[0], _seen, _scope) if _elems else None
                if isinstance(_n, _ast.Call):
                    return _resolve_call(_n, _scope, _seen)
                return None

            def _binding_symbol(_expr, _scope, _contains=False):
                if _expr is None:
                    return None
                if _contains:
                    for _sub in _ast.walk(_expr):
                        if isinstance(_sub, (_ast.Name, _ast.Attribute,
                                             _ast.Subscript, _ast.Call)):
                            _p = _resolve_formal_name(_sub, _scope=_scope)
                            if _is_class_path(_p):
                                return "VerdictStatus"
                            if _p and _p.rsplit(".", 1)[-1] in _FORMAL_CALLS:
                                return _p.rsplit(".", 1)[-1]
                    return None
                _p = _resolve_formal_name(_expr, _scope=_scope)
                if _is_class_path(_p):
                    return "VerdictStatus"
                if _p and _p.rsplit(".", 1)[-1] in _FORMAL_CALLS:
                    return _p.rsplit(".", 1)[-1]
                if _p in ("axiomc", "axiomc.tiers"):
                    return "axiomc.tiers"
                return None

            consts = []
            for _bscope, _bname, _bval, _bln, _bcol, _bcontains in _binding_occurrences:
                _bsym = _binding_symbol(_bval, _bscope, _bcontains)
                if _bsym:
                    consts.append((_bln, _bcol, _bscope, f"<FORMAL_BINDING:{_bsym}>"))

            def _bind(target, value_node, bound, kinds):
                if isinstance(target, _ast.Name):
                    bound[target.id] = True
                    kinds[target.id] = _kind_of(value_node, kinds) if value_node is not None else "other"
                elif isinstance(target, (_ast.Tuple, _ast.List)) and isinstance(value_node, (_ast.Tuple, _ast.List)) and len(value_node.elts) == len(target.elts):
                    for _t, _v in zip(target.elts, value_node.elts):
                        _bind(_t, _v, bound, kinds)
                else:
                    for _nm in _target_names(target):
                        bound[_nm] = True
                        kinds[_nm] = "other"

            def _unbind(target, bound, kinds):
                for _nm in _target_names(target):
                    bound.pop(_nm, None)
                    kinds.pop(_nm, None)

            def _propagate(child, ctx, bound, kinds):
                # Only closed-constant assignments bind (R6 semantics):
                # a name bound to a non-closed value is unbound.
                if isinstance(child, _ast.Assign):
                    if _closed(child.value, set(bound.keys()), imps):
                        for _tgt in child.targets:
                            _bind(_tgt, child.value, bound, kinds)
                    else:
                        for _tgt in child.targets:
                            _unbind(_tgt, bound, kinds)
                elif isinstance(child, _ast.AnnAssign) and child.value is not None:
                    if _closed(child.value, set(bound.keys()), imps):
                        _bind(child.target, child.value, bound, kinds)
                    else:
                        _unbind(child.target, bound, kinds)
                elif isinstance(child, _ast.AugAssign) and isinstance(child.target, _ast.Name):
                    if child.target.id in bound and (_has_str_const(child.value) or kinds.get(child.target.id) in ("str", "bytes")) and _closed(child.value, set(bound.keys()), imps):
                        consts.append((child.lineno, child.col_offset, ctx, "<UNFOLDED_CLOSED_STRING_EXPR:AugAssign>"))
                    if child.target.id in bound and _closed(child.value, set(bound.keys()), imps):
                        pass
                    else:
                        _unbind(child.target, bound, kinds)
                elif isinstance(child, _ast.NamedExpr) and isinstance(child.target, _ast.Name):
                    if _closed(child.value, set(bound.keys()), imps):
                        _bind(child.target, child.value, bound, kinds)
                    else:
                        _unbind(child.target, bound, kinds)

            def _visit_loops(child, nctx, bound, kinds, in_sink):
                if isinstance(child, _ast.For):
                    if isinstance(child.iter, (_ast.List, _ast.Tuple, _ast.Set)) or _closed(child.iter, set(bound.keys()), imps):
                        for _nm in _target_names(child.target):
                            bound[_nm] = True
                            kinds[_nm] = "other"
                        for stmt in child.body:
                            visit(stmt, nctx, bound, kinds, in_sink, False)
                            _propagate(stmt, nctx, bound, kinds)
                        for stmt in child.orelse:
                            visit(stmt, nctx, bound, kinds, in_sink, False)
                            _propagate(stmt, nctx, bound, kinds)
                        return True
                    return False
                if isinstance(child, _ast.While):
                    for stmt in child.body:
                        visit(stmt, nctx, bound, kinds, in_sink, False)
                        _propagate(stmt, nctx, bound, kinds)
                    for stmt in child.orelse:
                        visit(stmt, nctx, bound, kinds, in_sink, False)
                        _propagate(stmt, nctx, bound, kinds)
                    return True
                return False

            def _reflection_path(_n, _scope, _seen=frozenset()):
                if isinstance(_n, _ast.Name):
                    if _n.id in _reflection_imports:
                        return _reflection_imports[_n.id]
                    if _n.id in ("vars", "globals", "locals", "getattr",
                                 "import_module", "attrgetter", "getmembers",
                                 "getmembers_static", "getattr_static",
                                 "getclosurevars", "_getframe",
                                 "get_referrers", "get_referents",
                                 "get_objects", "__builtins__"):
                        return _n.id
                    if _n.id in _seen:
                        return None
                    _found, _src = _name_source(_n, _scope)
                    if _found and _src is not None:
                        return _reflection_path(_src, _scope, _seen | {_n.id})
                    return None
                if isinstance(_n, _ast.Attribute):
                    _base = _reflection_path(_n.value, _scope, _seen)
                    return f"{_base}.{_n.attr}" if _base else None
                if isinstance(_n, _ast.Call):
                    return _reflection_path(_n.func, _scope, _seen)
                if isinstance(_n, _ast.Subscript):
                    return _reflection_path(_n.value, _scope, _seen)
                return None

            def _reflection_reason(_root, _scope):
                for _part in _ast.walk(_root):
                    if isinstance(_part, _ast.Call):
                        _func_path = _reflection_path(_part.func, _scope) or ""
                        _leaf = _func_path.rsplit(".", 1)[-1]
                        if _leaf in ("vars", "globals", "locals", "import_module",
                                     "attrgetter", "__getattribute__"):
                            return _leaf
                        if _leaf == "getattr" and len(_part.args) >= 2:
                            _target = _resolve_formal_name(
                                _part.args[0], _scope=_scope) or ""
                            _attr = _part.args[1]
                            _literal_attr = (isinstance(_attr, _ast.Constant)
                                             and isinstance(_attr.value, str))
                            if (not _literal_attr
                                    or _target in ("axiomc", "axiomc.tiers")
                                    or _is_class_path(_target)):
                                return "getattr"
                    elif isinstance(_part, _ast.Attribute):
                        _path = _reflection_path(_part, _scope) or ""
                        if _part.attr in ("__dict__", "__getattribute__"):
                            return _part.attr
                        if _part.attr == "modules" and (
                                _path == "sys.modules" or _path.endswith(".sys.modules")
                                or _path.endswith(".modules")):
                            return "sys.modules"
                    elif isinstance(_part, _ast.Subscript):
                        _base_path = _reflection_path(_part.value, _scope) or ""
                        _formal_base = _resolve_formal_name(
                            _part.value, _scope=_scope) or ""
                        if (_base_path in ("vars", "globals", "locals", "sys.modules")
                                or _base_path.endswith(".modules")
                                or _base_path.endswith(".__dict__")
                                or _base_path.endswith(".__members__")
                                or _formal_base in ("axiomc", "axiomc.tiers")
                                or _is_class_path(_formal_base)):
                            return "module/class dictionary subscript"
                # R13 structural pass (BF26-R12-PEER-01): reflective
                # access in an emission sink is a site by default.
                # The first pass above preserves the exact reasons of
                # already-inventoried sites; this pass catches every
                # other reflective primitive by category, not by the
                # spelling a previous round happened to enumerate:
                # member/namespace tables (inspect.getmembers and
                # kin), the __builtins__ table (dict or module form),
                # frame/function/class introspection attributes,
                # dynamic-import machinery, and reflective builtins
                # passed as values (containers, partial/reduce/map,
                # defaults) instead of called directly.
                _REFLECTIVE_CALL_LEAVES = {
                    "getmembers", "getmembers_static", "getattr_static",
                    "getclosurevars", "getmodule", "getfile",
                    "get_referrers", "get_referents", "get_objects",
                    "_getframe", "resolve_name", "locate",
                    "find_spec", "spec_from_file_location",
                    "module_from_spec", "get_loader", "find_loader",
                    "run_module", "run_path", "itemgetter",
                    "methodcaller", "get_type_hints",
                }
                _REFLECTIVE_ATTR_LEAVES = {
                    "__dict__", "__getattribute__", "__getattr__",
                    "__builtins__", "__globals__", "__closure__",
                    "__code__", "__class__", "__bases__", "__base__",
                    "__mro__", "__subclasses__", "__members__",
                    "_member_map_", "_value2member_map_", "__loader__",
                    "__spec__", "__wrapped__", "__func__", "__self__",
                    "__objclass__", "f_globals", "f_locals",
                    "f_builtins", "gi_frame", "cr_frame", "ag_frame",
                }
                _REFLECTIVE_MODULES = {
                    "inspect", "pydoc", "pkgutil", "importlib",
                    "operator", "gc", "sys", "builtins", "types",
                    "runpy", "marshal", "pickle", "codeop", "typing",
                    "weakref", "copy", "ctypes", "code",
                }
                _REFLECTIVE_QUALIFIED_LEAVES = _REFLECTIVE_CALL_LEAVES | {
                    "getattr", "vars", "globals", "locals", "eval",
                    "exec", "compile", "__import__", "modules",
                    "currentframe", "stack", "trace", "signature",
                    "getsource", "getsourcelines", "getfullargspec",
                    "getargvalues", "getcallargs", "classify_class_attrs",
                    "FunctionType", "MethodType", "CodeType",
                    "SourceFileLoader", "ExtensionFileLoader",
                    "loads", "load", "attrgetter", "import_module",
                    "get_type_hints", "get_origin", "get_args", "ref",
                    "proxy", "WeakMethod", "copy", "deepcopy",
                    "pythonapi", "runcode", "load_module",
                    "exec_module", "create_module",
                }
                _REFLECTIVE_VALUE_NAMES = {
                    "vars", "globals", "locals", "getattr", "eval",
                    "exec", "__import__", "__builtins__", "getmembers",
                    "getmembers_static", "getattr_static",
                    "getclosurevars", "import_module", "attrgetter",
                    "_getframe", "get_referrers", "get_referents",
                    "get_objects",
                }
                def _root_mentions_formal(_r, _sc):
                    for _p in _ast.walk(_r):
                        if isinstance(_p, (_ast.Name, _ast.Attribute,
                                           _ast.Subscript, _ast.Call)):
                            _rp = _resolve_formal_name(_p, _scope=_sc) or ""
                            if (_is_formal_path(_rp)
                                    or _rp in ("axiomc", "axiomc.tiers")
                                    or _rp.endswith(".VerdictStatus")):
                                return True
                    return False
                _direct_funcs = {
                    id(_p.func) for _p in _ast.walk(_root)
                    if isinstance(_p, _ast.Call)}
                for _part in _ast.walk(_root):
                    if isinstance(_part, _ast.Name):
                        if (_part.id in _REFLECTIVE_VALUE_NAMES
                                and id(_part) not in _direct_funcs):
                            return _part.id
                    elif isinstance(_part, _ast.Attribute):
                        if _part.attr in _REFLECTIVE_ATTR_LEAVES:
                            return _part.attr
                        _path = _reflection_path(_part, _scope) or ""
                        _segments = _path.split(".")
                        if _part.attr in ("copy", "deepcopy"):
                            # Benign AST/program copying is production
                            # routine; copying the formal symbol itself
                            # is reflective emission.
                            if _root_mentions_formal(_root, _scope):
                                return _part.attr
                        elif (len(_segments) >= 2
                                and _segments[-1] in _REFLECTIVE_QUALIFIED_LEAVES
                                and any(_s in _REFLECTIVE_MODULES
                                        for _s in _segments[:-1])):
                            return _segments[-1]
                    elif isinstance(_part, _ast.Call):
                        _func_path = _reflection_path(_part.func, _scope) or ""
                        _leaf = _func_path.rsplit(".", 1)[-1]
                        if _leaf in ("copy", "deepcopy"):
                            if _root_mentions_formal(_root, _scope):
                                return _leaf
                        elif _leaf in _REFLECTIVE_CALL_LEAVES:
                            return _leaf
                        # Reflective attribute named by string literal:
                        # getattr(x, '__dict__'), getattr(inspect,
                        # 'getmembers'), attrgetter('__globals__...').
                        if _leaf in ("getattr", "getattr_static",
                                     "attrgetter") and _part.args:
                            _name_arg = (_part.args[1] if _leaf != "attrgetter"
                                         and len(_part.args) >= 2
                                         else _part.args[0])
                            if (isinstance(_name_arg, _ast.Constant)
                                    and isinstance(_name_arg.value, str)):
                                _first = _name_arg.value.split(".")[0]
                                if (_first in _REFLECTIVE_ATTR_LEAVES
                                        or _first in _REFLECTIVE_VALUE_NAMES
                                        or _first in _REFLECTIVE_CALL_LEAVES):
                                    return _leaf
                return None

            def visit(node, ctx, bound, kinds, in_sink=False, prohib_done=False, cmp_ctx=False, refl_done=False):
                for child in _ast.iter_child_nodes(node):
                    nctx = ctx
                    if isinstance(child, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
                        nctx = f"{ctx}.{child.name}" if ctx != "<module>" else child.name
                    child_cmp = cmp_ctx and isinstance(node, (_ast.Tuple, _ast.List, _ast.Set, _ast.BoolOp, _ast.UnaryOp))
                    if isinstance(node, _ast.Compare):
                        child_cmp = True
                    child_sink = in_sink or (isinstance(node, (_ast.Return, _ast.Assign, _ast.AnnAssign, _ast.AugAssign, _ast.Yield, _ast.YieldFrom)) and child is getattr(node, "value", None))
                    if isinstance(node, _ast.Expr) and child is getattr(node, "value", None) and isinstance(child, _ast.Call) and isinstance(child.func, _ast.Name) and child.func.id == "print":
                        child_sink = True
                    child_prohib_done = prohib_done
                    child_refl_done = refl_done
                    registered = False
                    # R13: reflective access is a site in ANY
                    # expression context, not only emission sinks —
                    # evaluated once per simple statement (its walk
                    # covers nested expressions/lambdas/comprehensions)
                    # and once per compound/function/class header.
                    # Benign literal getattr declines in
                    # _reflection_reason; exact benign occurrences are
                    # allowlisted per occurrence in the inventory.
                    if not refl_done and isinstance(child, (
                            _ast.Expr, _ast.Assign, _ast.AnnAssign,
                            _ast.AugAssign, _ast.Return, _ast.Raise,
                            _ast.Assert, _ast.Delete)):
                        _reflection = _reflection_reason(child, nctx)
                        child_refl_done = True
                        if _reflection:
                            consts.append((child.lineno, child.col_offset, nctx,
                                           f"<DYNAMIC_FORMAL_ACCESS:{_reflection}>"))
                            registered = True
                    elif not refl_done:
                        _headers = []
                        if isinstance(child, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                            _headers = (list(child.decorator_list)
                                        + list(child.args.defaults)
                                        + [d for d in child.args.kw_defaults if d]
                                        + [a.annotation for a in
                                           list(child.args.posonlyargs)
                                           + list(child.args.args)
                                           + list(child.args.kwonlyargs)
                                           if a.annotation]
                                        + ([child.returns] if child.returns else []))
                        elif isinstance(child, _ast.ClassDef):
                            _headers = (list(child.decorator_list)
                                        + list(child.bases)
                                        + [k.value for k in child.keywords])
                        elif isinstance(child, (_ast.For, _ast.AsyncFor)):
                            _headers = [child.iter]
                        elif isinstance(child, (_ast.While, _ast.If)):
                            _headers = [child.test]
                        elif isinstance(child, (_ast.With, _ast.AsyncWith)):
                            _headers = [i.context_expr for i in child.items]
                        elif isinstance(child, _ast.ExceptHandler):
                            _headers = [child.type] if child.type else []
                        _match_cls = getattr(_ast, "Match", None)
                        if _match_cls is not None and isinstance(child, _match_cls):
                            _headers = [child.subject]
                        _match_case_cls = getattr(_ast, "match_case", None)
                        if (_match_case_cls is not None
                                and isinstance(child, _match_case_cls)
                                and child.guard is not None):
                            _headers = [child.guard]
                        for _header in _headers:
                            _reflection = _reflection_reason(_header, nctx)
                            if _reflection:
                                consts.append((_header.lineno, _header.col_offset,
                                               nctx,
                                               f"<DYNAMIC_FORMAL_ACCESS:{_reflection}>"))
                                registered = True
                    if child_sink and not refl_done and not child_refl_done:
                        # Evaluate reflection once at the sink root;
                        # its walk covers the whole subtree, and
                        # re-evaluating descendants would misread a
                        # directly-called benign getattr name as a
                        # reflective builtin passed as a value.
                        _reflection = _reflection_reason(child, nctx)
                        child_refl_done = True
                        if _reflection:
                            consts.append((child.lineno, child.col_offset, nctx,
                                           f"<DYNAMIC_FORMAL_ACCESS:{_reflection}>"))
                            registered = True
                            child_prohib_done = True
                    if isinstance(child, _ast.Constant) and isinstance(child.value, str):
                        if child.value.strip() in RESERVED or (
                                "\n" not in child.value
                                and any(_v in child.value for _v in _SUBSTR_RESERVED)):
                            consts.append((child.lineno, child.col_offset, nctx, child.value))
                            registered = True
                    if isinstance(child, (_ast.BinOp, _ast.JoinedStr)):
                        frags = [c.value for c in sorted(
                            (c for c in _ast.walk(child)
                             if isinstance(c, _ast.Constant) and isinstance(c.value, str)),
                            key=lambda c: (c.lineno, c.col_offset))]
                        joined = "".join(frags)
                        if joined in RESERVED:
                            consts.append((child.lineno, child.col_offset, nctx, joined))
                            registered = True
                    if isinstance(child, _ast.AugAssign) and isinstance(child.target, _ast.Name):
                        if child.target.id in bound and (_has_str_const(child.value) or kinds.get(child.target.id) in ("str", "bytes")) and _closed(child.value, set(bound.keys()), imps):
                            consts.append((child.lineno, child.col_offset, nctx, "<UNFOLDED_CLOSED_STRING_EXPR:AugAssign>"))
                            registered = True
                    if isinstance(child, _ast.Call) and isinstance(child.func, _ast.Name):
                        if child.func.id in _BANNED_CALLS:
                            consts.append((child.lineno, child.col_offset, nctx, f"<BANNED_CALL:{child.func.id}>"))
                            registered = True
                        elif child.func.id == "getattr" and len(child.args) >= 2:
                            a0, a1 = child.args[0], child.args[1]
                            module_first = (isinstance(a0, _ast.Name) and a0.id in imps) or (
                                isinstance(a0, _ast.Attribute) and (_dotted(a0) or "").split(".")[0] in imps)
                            literal_attr = isinstance(a1, _ast.Constant) and isinstance(a1.value, str)
                            if module_first and not literal_attr:
                                consts.append((child.lineno, child.col_offset, nctx, "<BANNED_CALL:getattr-dynamic>"))
                                registered = True
                    if isinstance(child, _ast.Attribute) and child.attr in _FORMAL_NAMES and not child_cmp:
                        _formal_base = _resolve_formal_name(child.value, _scope=nctx)
                        if _formal_base == "VerdictStatus" or (_formal_base or "").endswith(".VerdictStatus"):
                            consts.append((child.lineno, child.col_offset, nctx, f"<FORMAL_REF:VerdictStatus.{child.attr}>"))
                    if isinstance(child, _ast.Subscript) and not child_cmp:
                        _sub_path = _resolve_formal_name(child, _scope=nctx) or ""
                        if _sub_path.startswith("VerdictStatus."):
                            _second = _sub_path.split(".")[1]
                            if _second in _FORMAL_NAMES or _second == "<dynamic>":
                                consts.append((child.lineno, child.col_offset, nctx,
                                               f"<FORMAL_REF:{_sub_path}>"))
                    if isinstance(child, _ast.Call):
                        _formal_path = _resolve_formal_name(child.func, _scope=nctx) or ""
                        _fname = _formal_path.rsplit(".", 1)[-1]
                        if _fname in _FORMAL_CALLS:
                            consts.append((child.lineno, child.col_offset, nctx, f"<FORMAL_CALL:{_fname}>"))
                        if _formal_path == "VerdictStatus" or _formal_path.endswith(".VerdictStatus"):
                            if (child.args and isinstance(child.args[0], _ast.Constant)
                                    and isinstance(child.args[0].value, str)):
                                if child.args[0].value in _FORMAL_NAMES:
                                    consts.append((child.lineno, child.col_offset, nctx,
                                                   f"<FORMAL_REF:VerdictStatus.{child.args[0].value}>"))
                            elif child.args:
                                consts.append((child.lineno, child.col_offset, nctx,
                                               "<FORMAL_REF:VerdictStatus.<dynamic>>"))
                        if (_fname == "getattr" and len(child.args) >= 2
                                and isinstance(child.args[1], _ast.Constant)
                                and isinstance(child.args[1].value, str)
                                and child.args[1].value in _FORMAL_NAMES):
                            _enum_path = _resolve_formal_name(child.args[0], _scope=nctx) or ""
                            if _enum_path == "VerdictStatus" or _enum_path.endswith(".VerdictStatus"):
                                consts.append((child.lineno, child.col_offset, nctx,
                                               f"<FORMAL_REF:VerdictStatus.{child.args[1].value}>"))
                        elif (_fname == "getattr" and len(child.args) >= 2
                                and not (isinstance(child.args[1], _ast.Constant)
                                         and isinstance(child.args[1].value, str))):
                            _enum_path = _resolve_formal_name(child.args[0], _scope=nctx) or ""
                            if _enum_path == "VerdictStatus" or _enum_path.endswith(".VerdictStatus"):
                                consts.append((child.lineno, child.col_offset, nctx,
                                               "<FORMAL_REF:VerdictStatus.<dynamic>>"))
                    if not registered and child_sink and not prohib_done and isinstance(child, (_ast.BinOp, _ast.JoinedStr, _ast.Call, _ast.Subscript, _ast.IfExp)):
                        marker = _prohibited_marker(child, bound, kinds, imps, local_defs)
                        if marker is not None:
                            consts.append((child.lineno, child.col_offset, nctx, marker))
                            child_prohib_done = True
                    if isinstance(child, (_ast.For, _ast.While)) and _visit_loops(child, nctx, bound, kinds, child_sink):
                        pass
                    else:
                        visit(child, nctx, bound, kinds, child_sink, child_prohib_done, child_cmp, child_refl_done)
                    _propagate(child, nctx, bound, kinds)

            visit(tree, "<module>", {}, {})
            counter = {}
            for _ln, _col, ctx, v in sorted(set(consts)):
                key = (rel, ctx, v)
                ordinal = counter.get(key, 0)
                counter[key] = ordinal + 1
                sites.add((rel, ctx, v, ordinal))

        # ---------------- C side ----------------
        def _c_decode(inner):
            out = []
            i = 0
            while i < len(inner):
                ch = inner[i]
                if ch == "\\" and i + 1 < len(inner):
                    nxt = inner[i + 1]
                    if nxt == "x":
                        j = i + 2
                        hexs = ""
                        while j < len(inner) and inner[j] in "0123456789abcdefABCDEF":
                            hexs += inner[j]
                            j += 1
                        if hexs:
                            out.append(chr(int(hexs, 16) % 256))
                            i = j
                            continue
                    if nxt in ("u", "U"):
                        n_hex = 4 if nxt == "u" else 8
                        hexs = inner[i + 2:i + 2 + n_hex]
                        if len(hexs) == n_hex and all(c in "0123456789abcdefABCDEF" for c in hexs):
                            out.append(chr(int(hexs, 16) % 256))
                            i += 2 + n_hex
                            continue
                        out.append(nxt)
                        i += 2
                        continue
                    if nxt in "01234567":
                        j = i + 1
                        octs = ""
                        while j < len(inner) and inner[j] in "01234567" and len(octs) < 3:
                            octs += inner[j]
                            j += 1
                        out.append(chr(int(octs, 8) % 256))
                        i = j
                        continue
                    out.append({"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(nxt, nxt))
                    i += 2
                    continue
                out.append(ch)
                i += 1
            return "".join(out)

        def _strip_comments(s):
            out = []
            i = 0
            n = len(s)
            while i < n:
                c = s[i]
                if c in ("\"", "'"):
                    quote = c
                    j = i + 1
                    while j < n:
                        if s[j] == "\\":
                            j += 2
                            continue
                        if s[j] == quote:
                            break
                        j += 1
                    out.append(s[i:j + 1])
                    i = j + 1
                    continue
                if c == "/" and i + 1 < n and s[i + 1] == "*":
                    j = s.find("*/", i + 2)
                    j = n if j < 0 else j + 2
                    out.append(" ")
                    i = j
                    continue
                if c == "/" and i + 1 < n and s[i + 1] == "/":
                    j = s.find("\n", i)
                    j = n if j < 0 else j
                    out.append(" ")
                    i = j
                    continue
                out.append(c)
                i += 1
            return "".join(out)

        _LIT_RE = re.compile(r'"((?:\\.|[^"\\])*)"')
        _DEFINE_RE = re.compile(r"(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)(\(([^)]*)\))?[ \t]*(.*)$")

        def _body_literals(body):
            return "".join(_c_decode(x) for x in _LIT_RE.findall(body))

        def _is_stringify_body(body):
            b = _LIT_RE.sub('""', body)
            b = re.sub(r"'(?:\\.|[^'\\])*'", "''", b)
            return bool(re.search(r"(?<![:%])%:(?!%)", b) or re.search(r"(?<!#)#(?!#)\s*[A-Za-z_]", b))

        def _collect_macros(pth, seen):
            ap = os.path.abspath(pth)
            if ap in seen:
                return {}, {}
            seen.add(ap)
            try:
                with open(pth, encoding="utf-8", errors="ignore") as fh:
                    s_txt = fh.read()
            except OSError:
                return {}, {}
            s_txt = _strip_comments(re.sub(r"\\\r?\n", " ", s_txt))
            obj = {}
            fun = {}
            for im in re.finditer(r'(?m)^[ \t]*#[ \t]*include[ \t]*"([^"]+)"', s_txt):
                ip = os.path.normpath(os.path.join(os.path.dirname(pth), im.group(1)))
                if os.path.isfile(ip):
                    sub_o, sub_f = _collect_macros(ip, seen)
                    obj.update(sub_o)
                    fun.update(sub_f)
            for dm in _DEFINE_RE.finditer(s_txt):
                name, params, body = dm.group(1), dm.group(3), dm.group(4) or ""
                if params is not None:
                    plist = [p.strip() for p in params.split(",")] if params.strip() else []
                    fun[name] = (plist, body)
                else:
                    lits = _body_literals(body)
                    stripped = body.strip()
                    if lits:
                        obj[name] = lits
                    elif re.fullmatch(r"[A-Za-z_]\w*", stripped) and stripped in obj:
                        obj[name] = obj[stripped]
            return obj, fun

        def _split_args(arg_src):
            args = []
            depth = 0
            cur = []
            in_str = None
            i = 0
            while i < len(arg_src):
                c = arg_src[i]
                if in_str:
                    cur.append(c)
                    if c == "\\" and i + 1 < len(arg_src):
                        cur.append(arg_src[i + 1])
                        i += 2
                        continue
                    if c == in_str:
                        in_str = None
                    i += 1
                    continue
                if c in ("\"", "'"):
                    in_str = c
                elif c in "([{":
                    depth += 1
                elif c in ")]}":
                    depth -= 1
                elif c == "," and depth == 0:
                    args.append("".join(cur).strip())
                    cur = []
                    i += 1
                    continue
                cur.append(c)
                i += 1
            tail = "".join(cur).strip()
            if tail or args:
                args.append(tail)
            return args

        def _scan_c(path, rel, counter):
            with open(path, encoding="utf-8", errors="ignore") as fh:
                src_raw = fh.read()
            src = _strip_comments(re.sub(r"\\\r?\n", " ", src_raw))
            obj_table, fun_table = _collect_macros(path, set())
            fn_at = []
            for lm in re.finditer(r"(?m)^(static\s+|inline\s+)*[\w\*]+\s+([A-Za-z_]\w*)\s*\([^)]*\)\s*\{", src):
                fn_at.append((lm.start(), "<c:" + lm.group(2) + ">"))

            def _ctx_at(pos):
                ctx = "<module>"
                for p0, name in fn_at:
                    if p0 <= pos:
                        ctx = name
                return ctx

            def _register(value, pos):
                ctx = _ctx_at(pos)
                key = (rel, ctx, value)
                ordinal = counter.get(key, 0)
                counter[key] = ordinal + 1
                sites.add((rel, ctx, value, ordinal))

            # stringification defines in this file (BF26-R5-LUNA-01, BF26-R6-LUNA-02)
            for dm in _DEFINE_RE.finditer(src):
                if _is_stringify_body(dm.group(4) or ""):
                    _register("<C_MACRO_STRINGIFY>", dm.start())
            # literal groups (adjacent concatenation), whole-value rule
            tokens = [(m.start(), m.end(), _c_decode(m.group(1))) for m in _LIT_RE.finditer(src)]
            i = 0
            while i < len(tokens):
                j = i
                combined = tokens[i][2]
                while j + 1 < len(tokens):
                    between = src[tokens[j][1]:tokens[j + 1][0]]
                    if re.fullmatch(r"(?:\s|//[^\n]*\n|/\*.*?\*/)*", between, re.S):
                        combined += tokens[j + 1][2]
                        j += 1
                    else:
                        break
                if combined.strip() in RESERVED:
                    _register(combined, tokens[i][0])
                i = j + 1
            # object-like macro uses (definition sites come from the token scan)
            define_lines = set()
            for dm in _DEFINE_RE.finditer(src):
                define_lines.add(src.rfind("\n", 0, dm.start()) + 1)
            for name, value in list(obj_table.items()):
                if value.strip() not in RESERVED:
                    continue
                for um in re.finditer(r"(?<![\w#])" + re.escape(name) + r"(?![\w(])", src):
                    if (src.rfind("\n", 0, um.start()) + 1) in define_lines:
                        continue
                    _register(value, um.start())
            # function-like macro invocations with substituted reserved literals
            for name, (plist, body) in list(fun_table.items()):
                has_lits = bool(_LIT_RE.search(body))
                stringify = _is_stringify_body(body)
                if not has_lits and not stringify:
                    continue
                variadic = bool(plist) and plist[-1] == "..."
                named = [p for p in plist if p != "..."]
                for um in re.finditer(r"(?<![\w#])" + re.escape(name) + r"\s*\(", src):
                    line_start = src.rfind("\n", 0, um.start()) + 1
                    if line_start in define_lines:
                        continue
                    open_pos = src.index("(", um.start())
                    depth = 0
                    j = open_pos
                    in_str = None
                    while j < len(src):
                        c = src[j]
                        if in_str:
                            if c == "\\":
                                j += 2
                                continue
                            if c == in_str:
                                in_str = None
                        elif c in ("\"", "'"):
                            in_str = c
                        elif c == "(":
                            depth += 1
                        elif c == ")":
                            depth -= 1
                            if depth == 0:
                                break
                        j += 1
                    args = _split_args(src[open_pos + 1:j])
                    substituted = body
                    for pi, pname in enumerate(named):
                        aval = args[pi].strip() if pi < len(args) else ""
                        substituted = re.sub(r"\b" + re.escape(pname) + r"\b", lambda _m, a=aval: a, substituted)
                    if variadic:
                        extra = ", ".join(args[len(named):])
                        substituted = re.sub(r"__VA_ARGS__", lambda _m, a=extra: a, substituted)
                    joined = _body_literals(substituted)
                    if joined.strip() in RESERVED:
                        _register(joined, um.start())
                    elif stringify:
                        _register("<C_MACRO_STRINGIFY>", um.start())

        axiomc_root = os.path.join(root, "axiomc")
        for dirpath, dirs, files in os.walk(axiomc_root):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for fn in sorted(files):
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, root)
                if fn.endswith(".py"):
                    _scan_py(path, rel)
                elif fn.endswith((".c", ".h")):
                    # .gbnf grammar keyword literals are the input-language
                    # surface generated from tiers.py by gbnf_gen; not
                    # scanned (declared scope, see collector docstring).
                    _scan_c(path, rel, {})
        for _extra_dir in ("native", "runtime"):
            extra = os.path.join(root, _extra_dir)
            if not os.path.isdir(extra):
                continue
            for fn in sorted(os.listdir(extra)):
                if fn.endswith((".c", ".h")):
                    _scan_c(os.path.join(extra, fn), f"{_extra_dir}/{fn}", {})
        return sites


    _EXPECTED_PROVED_SITES = {
        ('axiomc/smt_verifier.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:module:contextvars.ContextVar>', 0): 'F39 optional obligation-sink ContextVar declaration (default None, legacy paths unchanged); constructs no status',
        ('axiomc/smt_verifier.py', '_CapsuleZ3Prover.check_sat', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'F39 sink digests the exact SMT2 submitted to the real solver query; recording only, assigns no verdict',
        ('axiomc/smt_verifier.py', '_CapsuleZ3Prover.check_sat', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F39 obligation-sink result label (sat/unsat/unknown) recorded after the real solver check; assigns no verdict, births only in axiomc/tiers.py via _mint_evidence',
        ('axiomc/smt_verifier.py', '_CapsuleZ3Prover.check_sat', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'F39 sink reads integer solver params (rlimit/timeout/seed) from the worker config; parameter conversion only',
        ('axiomc/local_oracle.py', '_changed_fields', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F39 preview labels a changed field target.BODY vs other_nodes while diffing parsed ASTs; computes a diff, constructs no status',
        ('axiomc/local_oracle.py', '_sanitized_env', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F39 parent copies allowlisted worker environment variables; environment construction only',
        ('axiomc/local_oracle.py', '_validate_worker_result', 'PROVED', 0): 'F39 parent requires verification_status PROVED (plus linked receipt) before accepting a worker VERIFIED; validation comparison only, mints no tier status',
        ('axiomc/local_oracle.py', 'run_preview', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'F39 preview serializes excluded PRE inputs into the scope-violation hint; reporting only, constructs no status',
        ('axiomc/oracle_worker.py', '_z3_artifact_digest', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'F39 worker measures the installed solver artifact digest for receipt provenance; recording only',
        ('axiomc/oracle_worker.py', '_z3_version', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F39 worker records the loaded Z3 version string for receipt provenance; recording only',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'PROVED', 0): 'F39 worker records the aggregate core status string before flow mapping; reads the core verdict, mints none',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'PROVED', 2): 'F39 worker maps core PROVED+SMT tier+receipt to VERIFIED flow status; tier birth remains in axiomc/tiers.py',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'PROVED', 3): 'F39 worker maps core PROVED lacking formal receipt to INCONCLUSIVE; downgrades, never upgrades, the core verdict',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'core verdict PROVED without formal SMT receipt in the pilot profile', 0): 'F39 worker diagnostic reason for the downgrade-to-INCONCLUSIVE branch; explanatory text only',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'UNKNOWN_TIMEOUT', 1): 'F39 worker records UNKNOWN_TIMEOUT core status for solver-unknown results; reads the core verdict, mints none',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'INCONCLUSIVE_PARTIAL', 0): 'F39 worker compares the aggregate core status against INCONCLUSIVE_PARTIAL for flow mapping; reads the core verdict, mints none',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'SMT_PROVED', 0): 'F39 worker compares the core proof_tier against SMT_PROVED before mapping to VERIFIED; constructs no tier status',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'REJECTED', 0): 'F39 worker maps a core REJECTED aggregate to the REFUTED flow status; reads the core verdict, mints none',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'REJECTED', 1): 'F39 worker records the core REJECTED verification_status for parse/static rejections; reads core stages, mints none',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'UNKNOWN_TIMEOUT', 0): 'F39 worker maps a raised solver timeout/unknown to the INCONCLUSIVE flow status with UNKNOWN_TIMEOUT core status; assigns no verdict',
        ('axiomc/oracle_worker.py', 'run_check_envelope', 'PROVED', 1): 'F39 worker compares aggregate core status against PROVED (with SMT tier + receipt) before VERIFIED mapping; constructs no tier status',
        ('axiomc/oracle_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.loads>', 0): 'F39 worker parses the parent envelope JSON; transport construction only, no status constructed',
        ('axiomc/local_oracle.py', '_sanitized_env', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F39 parent builds the sanitized worker environment (PYTHONPATH join); environment construction only, constructs no tier status',
        ('axiomc/cli.py', '_workspace_cli', '<UNFOLDED_CLOSED_STRING_EXPR:module:argparse.ArgumentParser>', 0): 'F40 pkg workspace CLI parser construction (prog name only); dispatch translates arguments and constructs no tier status',
        ('axiomc/workspace.py', '<module>', 'CALL_PRE_UNPROVED', 0): 'F40 workspace closed status table maps its own refusal vocabulary to rc; constructs no tier/verdict status (births remain in axiomc/tiers.py)',
        ('axiomc/workspace.py', '<module>', 'PUBLISHED', 0): 'F40 workspace closed status table maps its own success vocabulary to rc; constructs no tier/verdict status (births remain in axiomc/tiers.py)',
        ('axiomc/workspace.py', '_atomic_pointer_replace', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'F40 builds the current-pointer temp filename with an f-string (pid); filename construction only, no status constructed',
        ('axiomc/workspace.py', '_build_snapshot', 'formal', 0): 'F40 records the assurance label formal only when _is_formal passes on a verifier result (assurance_kind_for_result plus require_smt_evidence); recording/comparison only, tier birth remains in axiomc/tiers.py',
        ('axiomc/workspace.py', '_build_snapshot', 'formal', 1): 'F40 records edge-receipt assurance formal only when _is_formal passes on the caller verifier result; recording/comparison only, tier birth remains in axiomc/tiers.py',
        ('axiomc/workspace.py', '_is_formal', '<FORMAL_CALL:require_smt_evidence>', 0): 'F40 validates verifier-minted evidence via require_smt_evidence (kind node, subject node_hash); validation only, mints no tier status',
        ('axiomc/workspace.py', '_is_formal', 'PROVED', 0): 'F40 compares the core result status against PROVED before accepting formal evidence; reads the core verdict, mints none',
        ('axiomc/workspace.py', '_is_formal', 'formal', 0): 'F40 compares assurance_kind_for_result against formal before accepting evidence; reads the core assurance, constructs no tier status',
        ('axiomc/workspace.py', '_link_program', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'F40 scoped-name/header text assembly for the linked program; identifier construction only, constructs no status',
        ('axiomc/workspace.py', '_pkg_from_cache', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 reads artifact binding fields from the cached meta dict; identity lookup only, constructs no status',
        ('axiomc/workspace.py', '_pkg_from_cache', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'F40 reads a second artifact binding field from the cached meta dict; identity lookup only, constructs no status',
        # (F40 R1: CALL_PRE_UNPROVED literals moved to _raise_proof_failure, inventoried there)
        # (see _raise_proof_failure entries below)
        # (F40 R1: new op_context subscript expressions are not sweep sites)
        # (see previous line)
        ('axiomc/workspace.py', 'op_publish', 'PUBLISHED', 0): 'F40 publish operation success status in the workspace result envelope; the underlying formal registry publication status is still derived in registry.py/tiers.py from SMT evidence, this literal constructs no tier status',
        ('axiomc/workspace.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:module:contextvars.ContextVar>', 0): 'F40 aggregate proof deadline ContextVar declaration (default None, unbegun operations establish it lazily); constructs no status',
        ('axiomc/workspace.py', '_prepare_generation_record', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F40 builds the exclusive generation-record staging filename (pid); filesystem naming only, constructs no status',
        ('axiomc/workspace.py', '_install_bytes_staged', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F40 builds the exclusive immutable-store staging filename (pid); filesystem naming only, constructs no status',
        ('axiomc/workspace.py', '_store_candidate_artifact', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F40 builds the exclusive candidate-artifact staging dirname (pid); filesystem naming only, constructs no status',
        ('axiomc/cli.py', '_host_cli', '<UNFOLDED_CLOSED_STRING_EXPR:module:argparse.ArgumentParser>', 0): 'F41 host CLI parser construction for serve/migrate; argument parsing only, constructs no status',
        ('axiomc/host_abi.py', 'PeerSession._validate', 'REJECTED', 0): 'F41 validates the peer reply status vocabulary; REJECTED is the peer-protocol explicit-refusal status, accepted as data and mapped to FAILED_KNOWN by the ledger, constructs no tier/verdict status',
        ('axiomc/host_abi.py', 'PeerSession.start', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F41 assembles PYTHONPATH for the peer subprocess environment; environment construction only',
        ('axiomc/host_abi.py', 'PeerSession.start', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F41 builds peer spawn argv strings (db path); process-spawn argument construction only',
        ('axiomc/host_abi.py', 'PeerSession.start', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 1): 'F41 builds peer spawn argv strings (child fd); process-spawn argument construction only',
        ('axiomc/host_abi.py', 'PeerSession.start', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 2): 'F41 builds peer spawn argv strings (ready fd); process-spawn argument construction only',
        ('axiomc/host_abi.py', 'PeerSession.start', '<UNFOLDED_CLOSED_STRING_EXPR:module:FrameReader.from_socket>', 0): 'F41 wraps the supervisor end of the peer socketpair for NDJSON framing; socket construction only',
        ('axiomc/host_abi.py', 'PeerSession.start', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.read>', 0): 'F41 R6 reads the peer readiness byte from the dedicated pipe, distinguishing EOF-before-ready from an open-but-silent descriptor; readiness handshake only, constructs no status',
        ('axiomc/cli.py', '_service_cli', '<UNFOLDED_CLOSED_STRING_EXPR:module:argparse.ArgumentParser>', 0): 'F43 registers only axiom service serve|verify-receipt in the existing dispatch; argument parsing only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:threading.Semaphore>', 0): 'F43 bounds simultaneous client connections with a semaphore; concurrency plumbing only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._execute', '<UNFOLDED_CLOSED_STRING_EXPR:method:strip>', 0): 'F43 strips the one-line worker wrapper before strict JSON parsing; transport framing only, constructs no verdict',
        ('axiomc/verify_service.py', 'Supervisor._read_frame', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'F43 converts the accumulated NDJSON frame bytes including LF for strict decoding; framing only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._write_metrics_snapshot_locked', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'F43 R1 builds the pid/thread-suffixed temporary metrics snapshot filename inside the state dir; filesystem naming only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor.serve', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 2): 'F43 R1 prints the PATH_OCCUPIED refusal as one JSON line without touching the occupying path; reporting only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._purge_expired_locked', '<UNFOLDED_CLOSED_STRING_EXPR:import:datetime.timedelta>', 0): 'F43 computes the 24 h retention cutoff for the transactional purge; retention arithmetic only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._purge_expired_locked', '<UNFOLDED_CLOSED_STRING_EXPR:module:receipt_mod.format_utc>', 0): 'F43 formats the retention cutoff as a UTC timestamp for the purge predicate; recording only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor.serve', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'F43 prints the SERVING/REFUSED operator notice as one JSON line; reporting only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor.serve', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 1): 'F43 prints the SOCKET_IN_USE refusal as one JSON line when a live listener owns the path; reporting only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._finish_locked', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F43 R2 selects the persisted admission config digest for the terminal receipt (or current config fallback); recording only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._finish_locked', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'F43 R2 digests the canonical F39 result for the receipt result binding; recording only, assigns no verdict',
        ('axiomc/verify_service.py', 'Supervisor._read_frame', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 1): 'F43 R2 converts the drained frame bytes on the deadline-accept path; framing only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._read_frame', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 2): 'F43 R2 converts the drained frame bytes on the EOF-accept path; framing only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor._write_owner_record', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'F43 R2 builds the pid-suffixed temporary owner-record filename inside the state dir; filesystem naming only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor.serve', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 3): 'F43 R2 prints the SOCKET_OWNERSHIP_UNKNOWN refusal as one JSON line preserving the foreign socket; reporting only, constructs no status',
        ('axiomc/verify_service.py', 'Supervisor.serve', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 4): 'F43 R2 prints the STORAGE_UNAVAILABLE refusal as one JSON line when startup recovery cannot persist; reporting only, constructs no status',
        ('axiomc/verify_service_worker.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'F43 worker builds the allowed envelope key set by union with the barrier-test key; schema plumbing only, constructs no status',
        ('axiomc/verify_service_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F43 worker reads envelope fields to bind its result wrapper to the task; transport lookup only, constructs no verdict',
        ('axiomc/verify_service_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'F43 worker reads envelope fields to bind its result wrapper to the task; transport lookup only, constructs no verdict',
        ('axiomc/verify_service_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 2): 'F43 worker reads envelope fields to bind its result wrapper to the task; transport lookup only, constructs no verdict',
        ('axiomc/verify_service_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 3): 'F43 worker reads envelope fields to bind its result wrapper to the task; transport lookup only, constructs no verdict',
        ('axiomc/verify_service_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 4): 'F43 worker reads envelope fields to bind its result wrapper to the task; transport lookup only, constructs no verdict',
        ('axiomc/verify_service_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 5): 'F43 worker reads envelope fields to bind its result wrapper to the task; transport lookup only, constructs no verdict',
        ('axiomc/stdlib_example.py', 'process', '<UNFOLDED_CLOSED_STRING_EXPR:AugAssign>', 0): 'F42 example accumulates the current line segment bytes from slice reads; consumer-local assembly only, constructs no status',
        ('axiomc/stdlib_example.py', 'process', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'F42 example concatenates slice segment bytes into the pending line; consumer-local assembly only',
        ('axiomc/stdlib_example.py', 'process', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 1): 'F42 example appends the trailing slice segment to the pending line; consumer-local assembly only',
        ('axiomc/stdlib_example.py', 'process', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'F42 example formats the sorted output line for a key; output rendering only, constructs no status',
        ('axiomc/host_abi.py', 'Supervisor.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F41 reads the harness-only stopped-replay-clock environment knob; configuration lookup only',
        ('axiomc/host_abi.py', 'Supervisor.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 1): 'F41 reads the harness-only barrier-directory environment knob; configuration lookup only',
        ('axiomc/host_abi.py', 'Supervisor.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 2): 'F41 reads the harness-only peer barrier-directory alias environment knob; configuration lookup only',
        ('axiomc/host_abi.py', 'Supervisor.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:queue.Queue>', 0): 'F41 constructs the bounded admission queue; concurrency primitive only',
        ('axiomc/host_abi.py', 'Supervisor._finalize', 'REJECTED', 0): 'F41 records the persisted peer REJECTED confirmation state while finalizing FAILED_KNOWN; ledger state transition only',
        ('axiomc/host_abi.py', 'Supervisor._handle_peer_reply', 'REJECTED', 0): 'F41 persists the peer REJECTED confirmation evidence before FAILED_KNOWN finalization; ledger record only',
        ('axiomc/host_abi.py', 'Supervisor._handle_peer_reply', 'REJECTED', 1): 'F41 builds the rejection evidence record status for the persisted confirmation; evidence construction only',
        ('axiomc/host_abi.py', 'Supervisor._handle_peer_reply', 'REJECTED', 2): 'F41 persists a peer REJECTED confirmation with null effect before releasing the reservation once; ledger record only',
        ('axiomc/host_abi.py', 'Supervisor._wait_for_other_driver', 'REJECTED', 0): 'F41 waiting drivers observe a persisted REJECTED confirmation while polling for a concurrent driver; observation only',
        ('axiomc/host_abi.py', 'eval_reconcile', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F41 selects the pinned reconcile capsule program by label from the validated rules table; capsule lookup only',
        ('axiomc/host_abi.py', 'eval_reserve', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F41 selects the pinned reserve capsule program by label from the validated rules table; capsule lookup only',
        ('axiomc/host_abi.py', 'migrate_main', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F41 reads the harness-only barrier-directory environment knob for the migrate pause checkpoint; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'PeerDb.emit', 'REJECTED', 0): 'F41 peer returns the protocol REJECTED status for a conflicting duplicate EMIT; peer-protocol vocabulary only',
        ('axiomc/host_abi_peer.py', 'PeerDb.lookup', 'REJECTED', 0): 'F41 peer returns the protocol REJECTED status when LOOKUP content contradicts the stored effect; peer-protocol vocabulary only',
        ('axiomc/host_abi_peer.py', 'PeerDb.lookup', 'REJECTED', 1): 'F41 peer logs the REJECTED lookup outcome; emission log only',
        ('axiomc/host_abi_peer.py', '_barrier_hold', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F41 gate barrier reads the harness-only barrier directory; configuration lookup only',
        ('axiomc/host_abi_peer.py', '_barrier_hold', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 1): 'F41 gate barrier reads the harness-only held-key list; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 0): 'F41 gate-controlled allocation probe under the peer RLIMIT_AS ceiling; memory-bound exercise only, no effect is persisted on failure',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'F41 parses the harness-only peer sleep knob from the environment; configuration parsing only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 1): 'F41 parses the harness-only peer allocation knob from the environment; configuration parsing only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:argparse.ArgumentParser>', 0): 'F41 peer argv parser construction; argument parsing only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'F41 corrupt-ACK harness knob computes a deliberately mismatched digest for the supervisor binding check; test-profile peer behaviour only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F41 reads harness-only peer behaviour knobs from the environment; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 1): 'F41 reads harness-only peer behaviour knobs from the environment; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 2): 'F41 reads harness-only peer behaviour knobs from the environment; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 3): 'F41 R1 reads the harness-only corrupt-ACK-boolean knob from the environment; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 4): 'F41 R1 reads the harness-only corrupt-ACK-float knob from the environment; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'PeerDb._pause_before_commit', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F41 R2 reads the harness-only peer migration barrier directory from the environment; configuration lookup only',
        ('axiomc/host_abi_peer.py', 'PeerDb._pause_before_commit', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'F41 R2 builds the migration-pause ready-file path inside the harness barrier directory; filesystem naming only',
        ('axiomc/host_abi_peer.py', 'PeerDb._pause_before_commit', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 1): 'F41 R2 builds the migration-pause release-file path inside the harness barrier directory; filesystem naming only',
        ('axiomc/host_abi_peer.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 2): 'F41 R2 parses the harness-only fragmented-ACK pacing knob from the environment; configuration parsing only',
        ('axiomc/host_abi_peer.py', 'main', 'REJECTED', 0): 'F41 peer logs the REJECTED emission outcome when the allocation probe fails under RLIMIT_AS; emission log only, no effect persisted',
        ('axiomc/host_abi_peer.py', 'main', 'REJECTED', 1): 'F41 peer replies protocol REJECTED when the allocation probe fails before any effect; peer-protocol vocabulary only',
        ('axiomc/host_abi_peer.py', 'main', 'REJECTED', 2): 'F41 peer logs the REJECTED emission outcome in reject-all harness mode; emission log only',
        ('axiomc/host_abi_peer.py', 'main', 'REJECTED', 3): 'F41 peer replies protocol REJECTED in reject-all harness mode without persisting an effect; peer-protocol vocabulary only',
        ('axiomc/smt_verifier.py', '_CapsuleZ3Prover.check_sat', '<UNFOLDED_CLOSED_STRING_EXPR:module:re.sub>', 0): 'F40 normalizes the timeout option line to the frozen sink config before hashing the submitted SMT2; digest recording only, assigns no verdict',
        ('axiomc/smt_verifier.py', '_CapsuleZ3Prover.check_sat', '<UNFOLDED_CLOSED_STRING_EXPR:module:re.sub>', 1): 'F40 normalizes the rlimit option line to the frozen sink config before hashing the submitted SMT2; digest recording only, assigns no verdict',
        ('axiomc/smt_verifier.py', '_canonical_assert_digest._repl', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'F40 renames auxiliary solver constants by first appearance in the sorted assertion set for a canonical digest; digest construction only, constructs no status',
        ('axiomc/workspace.py', '_canonical_script_digest._repl', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'F40 renames auxiliary solver constants by first appearance in the sorted assertion set for a canonical evidence digest; digest construction only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked', 'PROVED', 0): 'F40 parent validation compares the worker-reported result status against PROVED before reconstructing result objects; validation comparison only, tier birth remains in axiomc/tiers.py',
        ('axiomc/workspace.py', '_verify_linked', 'SMT_PROVED', 0): 'F40 reconstructs the result namespace with the SMT_PROVED tier label reported by the validated worker response; recording and transcription only, mints no tier status',
        ('axiomc/workspace.py', '_assured_formal', 'PROVED', 0): 'F40 compares a worker-validated result status against PROVED after schema, config and count validation of the supervised response; reads the reported verdict, tier birth remains in axiomc/tiers.py',
        ('axiomc/workspace.py', '_build_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 site audited in source: constructs no tier status',
        ('axiomc/workspace.py', '_build_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'F40 site audited in source: constructs no tier status',
        ('axiomc/workspace.py', '_build_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 2): 'F40 site audited in source: constructs no tier status',
        ('axiomc/workspace.py', '_build_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 3): 'F40 site audited in source: constructs no tier status',
        ('axiomc/workspace.py', '_build_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 4): 'F40 site audited in source: constructs no tier status',
        ('axiomc/workspace.py', '_build_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 5): 'F40 site audited in source: constructs no tier status',
        ('axiomc/workspace.py', '_build_snapshot._has_old', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 reads fields of a prior receipt site while checking reuse eligibility; lookup only, constructs no status',
        ('axiomc/workspace.py', '_build_snapshot._has_old', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'F40 reads fields of a prior receipt site while checking reuse eligibility; lookup only, constructs no status',
        ('axiomc/workspace.py', '_build_snapshot._has_old', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 2): 'F40 reads fields of a prior receipt site while checking reuse eligibility; lookup only, constructs no status',
        ('axiomc/workspace.py', '_load_snapshot', 'PROVED', 0): 'F40 completeness check compares the stored receipt status against PROVED; validation comparison only, mints no tier status',
        ('axiomc/workspace.py', '_load_snapshot', 'PROVED receipt carries a non-unsat clause', 0): 'F40 diagnostic text for a PROVED receipt whose captured clause is not unsat; explanatory text only, constructs no status',
        ('axiomc/workspace.py', '_run_worker_envelope', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F40 worker supervision reads operator environment and applies deadline and caps around the disposable worker; supervision only, constructs no status',
        ('axiomc/workspace.py', '_upgrade_compatibility_local.solve', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F40 compat query result label (sat/unsat/unknown) recorded after the real solver check; assigns no verdict, births only in axiomc/tiers.py',
        ('axiomc/workspace.py', '_upgrade_compatibility_local.witness_of', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 extracts model values from the solver model env for the refusal witness; reporting only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'F40 reads worker response fields while validating the supervised result; validation lookup only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 2): 'F40 reads worker response fields while validating the supervised result; validation lookup only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 3): 'F40 reads worker response fields while validating the supervised result; validation lookup only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked', 'worker result not PROVED for ', 0): 'F40 reads worker response fields while validating the supervised result; validation lookup only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked_inprocess', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 reads the carried formal record for a reused node; lookup only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked_inprocess', '<UNFOLDED_CLOSED_STRING_EXPR:module:CALL_SITE_SINK.set>', 0): 'F40 installs the call-site capture sink around the real verifier calls; instrumentation setup only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked_inprocess', 'PROVED', 0): 'F40 carried-result namespace copies the PROVED status of a previously verifier-minted formal record after hash revalidation; recording of an existing verdict, tier birth remains in axiomc/tiers.py',
        ('axiomc/workspace.py', '_verify_linked_inprocess', 'SMT_PROVED', 0): 'F40 carried-result namespace copies the SMT_PROVED tier label of the previously minted record after hash revalidation; recording only, mints no tier status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 worker reads envelope fields from the parent request; transport lookup only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'F40 worker reads envelope fields from the parent request; transport lookup only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 2): 'F40 worker reads envelope fields from the parent request; transport lookup only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 3): 'F40 worker reads envelope fields from the parent request; transport lookup only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 4): 'F40 worker reads envelope fields from the parent request; transport lookup only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'F40 worker serializes obligation counts as ints for transport; numeric conversion only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F40 worker stringifies kind and exception text for the response envelope; transport conversion only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 1): 'F40 worker stringifies kind and exception text for the response envelope; transport conversion only, constructs no status',
        ('axiomc/workspace_worker.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.loads>', 0): 'F40 worker parses the parent envelope JSON; transport construction only, no status constructed',
        ('axiomc/smt_verifier.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:module:contextvars.ContextVar>', 1): 'F40 optional call-site sink ContextVar declaration (default None, legacy paths unchanged); constructs no status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'F40 call-site sink result label (sat/unsat) recorded per callee PRE clause after the real solver query; assigns no verdict, births only in axiomc/tiers.py via _mint_evidence',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'F40 call-site sink digests path hypotheses and symbolic argument terms of the real PRE query; recording only, assigns no verdict',
        ('axiomc/workspace.py', '_build_snapshot', 'PROVED', 0): 'F40 edge receipt status derived when the caller result is formal and the site has no clauses; reads the verifier result, tier birth remains in axiomc/tiers.py',
        ('axiomc/workspace.py', '_build_snapshot', 'PROVED', 1): 'F40 edge receipt status derived when every captured PRE clause query returned unsat; recording of real solver results only, mints no tier status',
        ('axiomc/workspace.py', '_raise_proof_failure', 'CALL_PRE_UNPROVED', 0): 'F40 workspace refusal status for a refuted callee PRE at the instrumented CALL site; classification of a real solver failure, constructs no proved/formal status',
        ('axiomc/workspace.py', '_raise_proof_failure', 'CALL_PRE_UNPROVED', 1): 'F40 diagnostic code paired with the CALL_PRE_UNPROVED refusal status; classification only, constructs no proved/formal status',
        ('axiomc/workspace.py', '_raise_proof_failure', 'POST_UNPROVED', 0): 'F40 diagnostic code for a caller already proven by the verifier to violate its own POST clause; classification of the real SMT_SPEC_CHECK delta, constructs no tier status',
        ('axiomc/workspace.py', '_raise_proof_failure', 'UNKNOWN_TIMEOUT', 0): 'F40 compares the core result status against UNKNOWN_TIMEOUT to map solver-unknown results to INCONCLUSIVE; reads the core verdict, assigns no verdict',
        # (F40 R2: _record_history removed; history is per-generation records)
        ('axiomc/workspace.py', '_store_snapshot', '<UNFOLDED_CLOSED_STRING_EXPR:call:str>', 0): 'F40 builds the unique snapshot staging dirname (pid); filesystem naming only, constructs no status',
        ('axiomc/workspace.py', '_verify_linked', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F40 reads the carried formal record for a reused node from the reuse map; lookup only, constructs no status',
        ('axiomc/multi_theory.py', 'verify_tensor_intervals', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'tensor counterexample-query text assembly; solver result, not constructed status, gates _mint_evidence immediately after Z3 QF_LRA returns unsat',
        ('axiomc/multi_theory.py', 'verify_tensor_intervals', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'selects the QF_LRA relation for a parsed postcondition operator; the only formal birth follows the real counterexample query returning unsat',
        ('axiomc/registry.py', 'AxiomMerkleRegistry._scoped_merge', '<UNFOLDED_CLOSED_STRING_EXPR:module:copy.deepcopy>', 0): 'deep-copies AST declarations while renaming a fetched closure; it does not create or publish a formal status',
        ('axiomc/cli.py', 'check_source', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/codegen_wasm.py', '_WasmBodyBuilder.finalize_body', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'emit_wit', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'encode_sleb128', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'encode_uleb128', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 1): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 2): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 3): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 4): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 5): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytearray>', 6): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 1): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 2): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 3): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 4): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 5): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._compile_body', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module._scan_cap_calls', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant wasm binary emission construction (bytecode/LEB128/header bytes); audited in source: builds wasm bytes, constructs no tier status',
        ('axiomc/codegen_x86_64.py', '_build_elf64_image', '<UNFOLDED_CLOSED_STRING_EXPR:module:struct.pack>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant ELF emission construction (header pack/digest/join); audited in source: binary layout assembly, constructs no tier status',
        ('axiomc/codegen_x86_64.py', 'generate_x86_64_elf', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant ELF emission construction (header pack/digest/join); audited in source: binary layout assembly, constructs no tier status',
        ('axiomc/codegen_x86_64.py', 'generate_x86_64_elf', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant ELF emission construction (header pack/digest/join); audited in source: binary layout assembly, constructs no tier status',
        ('axiomc/data/axiom_native.c', '<c:ax_compute_node_hash>', 'SMT_PROVED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<c:ax_subset_gate>', 'SMT_PROVED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<c:ax_subset_gate>', 'SMT_PROVED', 1): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<c:l0v2_tier_id>', 'FUZZ_100K', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<c:l0v2_tier_id>', 'RUNTIME_CHECKED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<c:main>', 'REJECTED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<module>', 'FUZZ_100K', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<module>', 'REJECTED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<module>', 'RUNTIME_CHECKED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/data/axiom_native.c', '<module>', 'SMT_PROVED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('axiomc/experimental/codegen_aarch64.py', '_build_aarch64_elf64_image', '<UNFOLDED_CLOSED_STRING_EXPR:module:struct.pack>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant ELF emission construction (header pack/digest/join); audited in source: binary layout assembly, constructs no tier status',
        ('axiomc/experimental/codegen_aarch64.py', 'generate_aarch64_elf', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant ELF emission construction (header pack/digest/join); audited in source: binary layout assembly, constructs no tier status',
        ('axiomc/experimental/codegen_aarch64.py', 'generate_aarch64_elf', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'defense-in-depth marker (R8 layer 5): closed-constant ELF emission construction (header pack/digest/join); audited in source: binary layout assembly, constructs no tier status',
        ('axiomc/experimental/codegen_gpu.py', 'emit_wgsl_kernel', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/gbnf_gen.py', '_delegate_to_analyzer.filtered', '<UNFOLDED_CLOSED_STRING_EXPR:import:collections.Counter>', 0): 'defense-in-depth marker (R8 layer 5): collections.Counter over constant keys in GBNF analytics; audited: counting only, returns a Counter not a status',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', '<FORMAL_CALL:_derived_formal_status>', 0): 'derived birth gated by sr.evidence (SMTProofResult from the verifier) in _applied_status',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', '<FORMAL_REF:VerdictStatus.APPLIED_FUZZ_BOUNDED>', 0): "applied-status birth from the verified result's own bounded/runtime status in _applied_status (None now yields neutral APPLIED_VALIDATED)",
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', '<FORMAL_REF:VerdictStatus.APPLIED_PROVED>', 0): "applied-status birth from the verified result's own bounded/runtime status in _applied_status (None now yields neutral APPLIED_VALIDATED)",
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', '<FORMAL_REF:VerdictStatus.APPLIED_RUNTIME_GUARDED>', 0): "applied-status birth from the verified result's own bounded/runtime status in _applied_status (None now yields neutral APPLIED_VALIDATED)",
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.commit', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'defense-in-depth marker (R8 layer 5): closed f-string with call interpolation in the graph commit path; audited: commit diagnostics interpolate computed ids/hashes, construct no tier status',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.commit', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 1): 'defense-in-depth marker (R8 layer 5): closed f-string with call interpolation in the graph commit path; audited: commit diagnostics interpolate computed ids/hashes, construct no tier status',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.OPEN_PROVED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.OPEN_RUNTIME_GUARDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.OPEN_VERIFIED_FUZZ_BOUNDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.OPEN_VERIFIED_MIXED_TIERS>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.OPEN_VERIFIED_RUNTIME_CHECKED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.RUNTIME_GUARDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.VERIFIED_FUZZ_BOUNDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.VERIFIED_MIXED_TIERS>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', '<FORMAL_REF:VerdictStatus.VERIFIED_RUNTIME_CHECKED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_CALL:_derived_formal_status>', 0): 'derived birth gated by evidence at this exact upsert point (equiv result evidence / aggregate-validated cone evidences)',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_CALL:_derived_formal_status>', 1): 'derived birth gated by evidence at this exact upsert point (equiv result evidence / aggregate-validated cone evidences)',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_FUZZ_BOUNDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_FUZZ_BOUNDED>', 1): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_PROVED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_PROVED>', 1): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_RUNTIME_GUARDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_RUNTIME_GUARDED>', 1): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.APPLIED_VERIFIED_MIXED_TIERS>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.RUNTIME_GUARDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.VERIFIED_FUZZ_BOUNDED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.VERIFIED_MIXED_TIERS>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', '<FORMAL_REF:VerdictStatus.VERIFIED_RUNTIME_CHECKED>', 0): 'translation-map birth/consumption gated by the aggregate_verdict outcome in this function (formal aggregate itself evidence-validated); keys consume, values are the inventoried births at this exact map',
        ('axiomc/infer_bridge.py', 'generate_return_gbnf', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'defense-in-depth marker (R8 layer 5): GBNF return-type grammar text assembly from constant fragments; audited: grammar generation, constructs no tier status',
        ('axiomc/infer_bridge.py', 'generate_return_gbnf', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'defense-in-depth marker (R8 layer 5): GBNF return-type grammar text assembly from constant fragments; audited: grammar generation, constructs no tier status',
        ('axiomc/infer_bridge.py', 'generate_return_gbnf', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): GBNF return-type grammar text assembly from constant fragments; audited: grammar generation, constructs no tier status',
        ('axiomc/ir.py', '_canon_expr', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): L0v3 canonical binary encoding / hash assembly from constants; audited: serialization bytes and merkle-id text, constructs no tier status',
        ('axiomc/ir.py', '_spec_enc', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): L0v3 canonical binary encoding / hash assembly from constants; audited: serialization bytes and merkle-id text, constructs no tier status',
        ('axiomc/ir.py', '_uvar_enc', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): L0v3 canonical binary encoding / hash assembly from constants; audited: serialization bytes and merkle-id text, constructs no tier status',
        ('axiomc/ir.py', 'encode_l0_v3_binary', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'defense-in-depth marker (R8 layer 5): L0v3 canonical binary encoding / hash assembly from constants; audited: serialization bytes and merkle-id text, constructs no tier status',
        ('axiomc/ir.py', 'encode_l0_v3_binary', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): L0v3 canonical binary encoding / hash assembly from constants; audited: serialization bytes and merkle-id text, constructs no tier status',
        ('axiomc/lens.py', 'reanchor_lens_edits', '<FORMAL_CALL:_derived_formal_status>', 0): 'derived birth gated by smt_res.evidence from verify_node_smt in reanchor_lens_edits',
        ('axiomc/lens.py', 'reanchor_lens_edits', '<FORMAL_REF:VerdictStatus.REANCHORED_PROVED>', 0): 'derived-status member consumed by _derived_formal_status at this exact point (evidence-gated)',
        ('axiomc/lens.py', 'render_lens', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'display publication gated by verify_node_smt status == PROVED (and static-ok where applicable) in the same expression/branch',
        ('axiomc/lens.py', 'render_lens', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'defense-in-depth marker (R8 layer 5): lens rendering text assembly from constants; audited: display text built around enum members, constructs no tier status value',
        ('axiomc/lens.py', '_render_node_lens', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'conditional formal badge text is selected only after verifier evidence matches the rendered node Merkle hash',
        ('axiomc/lens.py', '_render_node_lens', '<FORMAL_CALL:require_smt_evidence>', 0): 'formal badge requires verifier-minted node evidence for the exact rendered Merkle hash',
        ('axiomc/lens.py', '_render_node_lens', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'display publication gated by verify_node_smt status == PROVED (and static-ok where applicable) in the same expression/branch',
        ('axiomc/lens.py', '_render_node_lens', '<FORMAL_REF:VerdictStatus.PROVED>', 1): 'display publication gated by verify_node_smt status == PROVED (and static-ok where applicable) in the same expression/branch',
        ('axiomc/lexer_parser.py', 'AxiomLL1Parser._parse_bracket_list', '<UNFOLDED_CLOSED_STRING_EXPR:method:strip>', 0): 'defense-in-depth marker (R8 layer 5): strip() over bound-closed token strings in bracket-list parsing; audited: trims capsule input tokens, constructs no tier status',
        ('axiomc/lexer_parser.py', 'AxiomLL1Parser._parse_bracket_list', '<UNFOLDED_CLOSED_STRING_EXPR:method:strip>', 1): 'defense-in-depth marker (R8 layer 5): strip() over bound-closed token strings in bracket-list parsing; audited: trims capsule input tokens, constructs no tier status',
        ('axiomc/edit_algebra.py', '_budget_delta', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): conditional budget-delta text assembly in the semantic-diff engine (Phase 31); audited: compares budget dicts, constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/edit_algebra.py', 'compute_semantic_diff', 'EQUIV_PROVED', 0): 'equivalence-status classification comparison in the semantic-diff engine (Phase 31); consumes the verifier equivalence result, constructs no status value',
        ('axiomc/edit_algebra.py', 'compute_semantic_diff', 'PROVED_IDENTICAL', 0): 'semantic-diff classification label in the diff record (Phase 31); a diff category name, not a VerdictStatus emission (verdicts born only in axiomc/tiers.py)',
        ('axiomc/lsp_server.py', 'AxiomLSPServer._build_code_actions', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): conditional PINNED_TEST line assembly from the numeric witness in the LSP code-action builder (Phase 29); audited: test-vector text only, constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/lsp_server.py', 'AxiomLSPServer.serve_stdio', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'defense-in-depth marker (R8 layer 5): int() numeric conversion of a constant/bound value; audited: numeric parse only',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 1): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 2): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_run', '<FORMAL_REF:VerdictStatus.VERIFIED_RUNTIME_CHECKED>', 0): 'runtime-verified birth gated by observed properties_checked > 0 from an executed run in this tool (Phase 26 semantics)',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_run_wasm', '<FORMAL_REF:VerdictStatus.VERIFIED_RUNTIME_CHECKED>', 0): 'runtime-verified birth gated by observed properties_checked > 0 from an executed run in this tool (Phase 26 semantics)',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'defense-in-depth marker (R8 layer 5): native-invocation marshaling (path join / argument bytes) from constants; audited: ctypes call preparation, constructs no tier status',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache._read_bytes_nofollow', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): native-invocation marshaling (path join / argument bytes) from constants; audited: ctypes call preparation, constructs no tier status',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache.invoke_node_structured', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): native-invocation marshaling (path join / argument bytes) from constants; audited: ctypes call preparation, constructs no tier status',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv', '<FORMAL_CALL:_mint_evidence>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/replay.py', 'replay_execution', '<DYNAMIC_FORMAL_ACCESS:getattr>', 0): 'exact benign exception: reads a named integer telemetry counter field (bk from a fixed literal tuple) off the C11 telemetry struct for boundary comparison; no formal tier/status is read or emitted',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache.invoke_node', '<DYNAMIC_FORMAL_ACCESS:getattr>', 0): 'exact benign exception: resolves a generated native C entrypoint by symbol name on ctypes.CDLL; the symbol is configured and called as a C function, not used as a formal tier/status',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache.invoke_node_structured', '<DYNAMIC_FORMAL_ACCESS:getattr>', 0): 'exact benign exception: resolves the generated native C entrypoint by symbol name on ctypes.CDLL, with a hashed-name fallback; no formal status is created or emitted',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache.invoke_node_structured', '<DYNAMIC_FORMAL_ACCESS:getattr>', 1): 'exact benign exception: hashed-name fallback for the generated native C entrypoint on ctypes.CDLL; no formal status is created or emitted',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv', '<FORMAL_CALL:_formal_verdict>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv._check_qfbv', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'defense-in-depth marker (R8 layer 5): int() numeric conversion in the multi-theory verifier; audited: numeric operand handling, formal births go through tiers._formal_verdict',
        ('axiomc/multi_theory.py', 'verify_tensor_intervals', '<FORMAL_CALL:_mint_evidence>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/multi_theory.py', 'verify_tensor_intervals', '<FORMAL_CALL:_formal_verdict>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/net_swarm.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:module:struct.Struct>', 0): 'defense-in-depth marker (R8 layer 5): wire-framing byte construction from constants; audited: network packet assembly, constructs no tier status',
        ('axiomc/net_swarm.py', '_recv_exact', '<UNFOLDED_CLOSED_STRING_EXPR:call:bytes>', 0): 'defense-in-depth marker (R8 layer 5): wire-framing byte construction from constants; audited: network packet assembly, constructs no tier status',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', '<FORMAL_CALL:_derived_formal_status>', 0): 'derived publish birth gated by require_smt_evidence over every formal capsule result in publish',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', '<FORMAL_CALL:require_smt_evidence>', 0): 'evidence validation over all formal capsule results in publish, immediately before the derived PUBLISHED_SMT_PROVED birth',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', '<FORMAL_REF:VerdictStatus.PUBLISHED_FUZZ_BOUNDED>', 0): 'publish birth gated by the assurance-kind set of all capsule metas in publish (formal branch separately evidence-derived)',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', '<FORMAL_REF:VerdictStatus.PUBLISHED_MIXED_TIERS>', 0): 'publish birth gated by the assurance-kind set of all capsule metas in publish (formal branch separately evidence-derived)',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', '<FORMAL_REF:VerdictStatus.PUBLISHED_RUNTIME_GUARDED>', 0): 'publish birth gated by the assurance-kind set of all capsule metas in publish (formal branch separately evidence-derived)',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', '<FORMAL_REF:VerdictStatus.PUBLISHED_SMT_PROVED>', 0): 'publish birth gated by the assurance-kind set of all capsule metas in publish (formal branch separately evidence-derived)',
        ('axiomc/replay.py', 'record_execution', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): telemetry/tape report text assembly with conditional formatting; audited: replay diagnostics, constructs no tier status',
        ('axiomc/replay.py', 'record_execution._append_event', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): telemetry/tape report text assembly with conditional formatting; audited: replay diagnostics, constructs no tier status',
        ('axiomc/replay.py', 'replay_execution', '<FORMAL_REF:VerdictStatus.VERIFIED_DETERMINISTIC>', 0): 'deterministic-execution birth in replay record_execution (direct deterministic re-execution observed)',
        ('axiomc/replay.py', 'replay_execution', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): telemetry/tape report text assembly with conditional formatting; audited: replay diagnostics, constructs no tier status',
        ('axiomc/replay.py', 'verify_tape_integrity', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'defense-in-depth marker (R8 layer 5): telemetry/tape report text assembly with conditional formatting; audited: replay diagnostics, constructs no tier status',
        ('axiomc/resources.py', 'get_native_compiler_source_path', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.abspath>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/resources.py', 'get_runtime_header_path', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.abspath>', 0): 'defense-in-depth marker (R8 layer 5): audited closed-constant construction in production; constructs no tier status (births only in axiomc/tiers.py)',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'error-message interpolation in _execute_qfbv_capsule safety text; describes a missing proof, is not a status-value emission',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', '<FORMAL_REF:VerdictStatus.PROVED>', 1): 'error-message interpolation in _execute_qfbv_capsule safety text; describes a missing proof, is not a status-value emission',
        ('axiomc/smt_verifier.py', '_run_fuzz_tier_verification', '<FORMAL_REF:VerdictStatus.FUZZ_BOUNDED_5K_OK>', 0): 'fuzz-execution birth — bounded samples executed in _run_fuzz_tier_verification before this return',
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_CALL:_derived_formal_status>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_CALL:require_smt_evidence>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_REF:VerdictStatus.PROVED>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_REF:VerdictStatus.RUNTIME_GUARDED>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_REF:VerdictStatus.VERIFIED_FUZZ_BOUNDED>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_REF:VerdictStatus.VERIFIED_MIXED_TIERS>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'aggregate_verdict', '<FORMAL_REF:VerdictStatus.VERIFIED_RUNTIME_CHECKED>', 0): "aggregate birth — aggregate_verdict validates statuses, assurance kinds, properties and (formal branch) every result's SmtEvidence before emitting at this exact point",
        ('axiomc/smt_verifier.py', 'verify_equivalence', '<FORMAL_CALL:_mint_evidence>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/smt_verifier.py', 'verify_equivalence', '<FORMAL_CALL:_formal_equiv_verdict>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/smt_verifier.py', 'verify_equivalence', '<FORMAL_REF:VerdictStatus.EQUIV_FUZZ_BOUNDED>', 0): 'fuzz-equivalence execution birth in verify_equivalence (bounded sampling executed before this return)',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '<FORMAL_CALL:_mint_evidence>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '<FORMAL_CALL:_formal_verdict>', 0): 'verifier birth point — solver executed and validated immediately before the private mint at this exact point; evidence stored on the result object',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '<FORMAL_REF:VerdictStatus.RUNTIME_CHECKED_ONLY>', 0): 'runtime-dispatch birth — runtime tier path in verify_node_smt (explicitly non-SMT; properties_checked stays 0 until an observed run)',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'defense-in-depth marker (R8 layer 5): subscript over SMT result/observation structures; audited: reads check outcomes, status births go through tiers._formal_verdict/_derived_formal_status',
        ('axiomc/static_analyzer.py', 'analyze_node_static', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): static-analysis text/type assembly from constants; audited: analyzer diagnostics and type parsing, constructs no tier status',
        ('axiomc/static_analyzer.py', 'analyze_node_static', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'defense-in-depth marker (R8 layer 5): static-analysis text/type assembly from constants; audited: analyzer diagnostics and type parsing, constructs no tier status',
        ('axiomc/static_analyzer.py', 'analyze_node_static', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): static-analysis text/type assembly from constants; audited: analyzer diagnostics and type parsing, constructs no tier status',
        ('axiomc/static_analyzer.py', 'analyze_node_static._join_origin', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): static-analysis text/type assembly from constants; audited: analyzer diagnostics and type parsing, constructs no tier status',
        ('axiomc/swarm.py', 'format_swarm_receipt', '<FORMAL_REF:VerdictStatus.CONVERGED_VERIFIED>', 0): 'receipt publication gated by the architect aggregate (architect_proved) and attempt statuses in format_swarm_receipt',
        ('axiomc/swarm.py', 'format_swarm_receipt', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'receipt publication gated by the architect aggregate (architect_proved) and attempt statuses in format_swarm_receipt',
        ('axiomc/mtls_channel.py', '_register_minted', '<DYNAMIC_FORMAL_ACCESS:ref>', 0): 'minted-identity registry weakref callback in the TLS channel (Phase 33 R2 item 5); records only the minted binding id for deregistration on collection, constructs no verdict/status (births only in axiomc/tiers.py)',
        ('axiomc/negotiation_mp.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:module:argparse.ArgumentParser>', 0): 'standalone module entrypoint parser construction (Phase 34); builds the negotiate CLI argument parser only, emits no verdict/status text',
        ('axiomc/negotiation_mp.py', 'run_server', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'defense-in-depth marker (Phase 34): LISTENING port announcement json.dumps in the negotiation server driver; audited: carries only status LISTENING + port, constructs no tier verdict',
        ('axiomc/negotiation.py', 'NegotiationSession._prove_counter_fill', 'PROVED', 0): 'counter-fill verdict comparison in the negotiation session (Phases 32/33 corrective: single proof helper shared by the local counter_budget and the wire receive_frame re-verification); consumes the verifier status of the synthesized fill, constructs no verdict (births only in axiomc/tiers.py)',
        ('axiomc/shadow_sim.py', '_receipt', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'defense-in-depth marker (R8 layer 5): shadow receipt f-string assembly in the shadow executor (Phase 31); audited: receipt text around the verifier tag, constructs no tier status',
        ('axiomc/shadow_sim.py', 'simulate', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'defense-in-depth marker (R8 layer 5): subscript reads over the clearance payload/effects structures in the shadow executor (Phase 31); audited: digest binding over recorded intents, status births only in axiomc/tiers.py',
        ('axiomc/shadow_sim.py', 'simulate', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'defense-in-depth marker (R8 layer 5): sha256 digest of canonical shadow intents for the clearance binding (Phase 31); audited: hashing only, constructs no tier status',
        ('axiomc/shadow_sim.py', 'simulate', 'REJECTED', 0): 'fallback display label when no verifier result row exists for the shadow target (Phase 31); consumes/derives from the verifier outcome, constructs no verdict (births only in axiomc/tiers.py)',
        ('axiomc/synth.py', 'auto_pin_witness_test', '<UNFOLDED_CLOSED_STRING_EXPR:method:join>', 0): 'defense-in-depth marker (R8 layer 5): pinned-test text assembly via join of constant fragments; audited: test-vector formatting, status births go through _derived_formal_status',
        ('axiomc/synth.py', 'synthesize_program_cegis', '<FORMAL_CALL:_derived_formal_status>', 0): 'derived birth gated by SMTProofResult.evidence minted in verify_node_smt, consumed at this exact point',
        ('axiomc/synth.py', 'synthesize_program_cegis', '<FORMAL_CALL:_derived_formal_status>', 1): 'derived birth gated by SMTProofResult.evidence minted in verify_node_smt, consumed at this exact point',
        ('axiomc/synth.py', 'synthesize_program_cegis', '<FORMAL_REF:VerdictStatus.SYNTHESIZED_PROVED>', 0): 'derived-status member consumed by _derived_formal_status at this exact point (evidence-gated); synth.py synthesize_program_cegis',
        ('axiomc/synth.py', 'synthesize_program_cegis', '<FORMAL_REF:VerdictStatus.SYNTHESIZED_PROVED>', 1): 'derived-status member consumed by _derived_formal_status at this exact point (evidence-gated); synth.py synthesize_program_cegis',
        ('axiomc/synth.py', 'synthesize_program_cegis', '<FORMAL_REF:VerdictStatus.SYNTHESIZED_STATIC_ONLY>', 0): 'static-only birth in synthesize_program_cegis — explicitly non-formal label emitted only on the not-PROVED branch',
        ('axiomc/telemetry.py', 'format_axiom_telemetry', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): telemetry conditional formatting; audited: receipt text selection, constructs no tier status',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.APPLIED_FUZZ_BOUNDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.APPLIED_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.APPLIED_PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.APPLIED_RUNTIME_CHECKED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.APPLIED_RUNTIME_GUARDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.APPLIED_VERIFIED_MIXED_TIERS>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.CONVERGED_VERIFIED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.EQUIV_FUZZ_BOUNDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.EQUIV_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.EQUIV_PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.FUZZ_BOUNDED_5K_OK>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.FUZZ_BOUNDED_5K_OK>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.OPEN_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.OPEN_PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.OPEN_RUNTIME_GUARDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.OPEN_VERIFIED_FUZZ_BOUNDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.OPEN_VERIFIED_MIXED_TIERS>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.OPEN_VERIFIED_RUNTIME_CHECKED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PROVED>', 2): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PUBLISHED_FUZZ_BOUNDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PUBLISHED_MIXED_TIERS>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PUBLISHED_RUNTIME_CHECKED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PUBLISHED_RUNTIME_GUARDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PUBLISHED_SMT_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.PUBLISHED_SMT_PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.REANCHORED_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.REANCHORED_PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.RUNTIME_CHECKED_ONLY>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.RUNTIME_CHECKED_ONLY>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.RUNTIME_GUARDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.SYNTHESIZED_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.SYNTHESIZED_PROVED>', 1): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.SYNTHESIZED_STATIC_ONLY>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.VERIFIED_DETERMINISTIC>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.VERIFIED_FUZZ_BOUNDED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.VERIFIED_MIXED_TIERS>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '<module>', '<FORMAL_REF:VerdictStatus.VERIFIED_RUNTIME_CHECKED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', 'AssuranceKind', 'bounded_sampling', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'AssuranceKind', 'formal', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'AssuranceKind', 'mixed', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'AssuranceKind', 'runtime_check', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'DeclaredTier', 'FUZZ_100K', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'DeclaredTier', 'FUZZ_BOUNDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'DeclaredTier', 'RUNTIME_CHECKED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'DeclaredTier', 'SMT_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'APPLIED_FUZZ_BOUNDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'APPLIED_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'APPLIED_RUNTIME_CHECKED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'APPLIED_RUNTIME_GUARDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'APPLIED_VALIDATED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'APPLIED_VERIFIED_MIXED_TIERS', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'CONVERGED_VERIFIED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'EQUIV_FUZZ_BOUNDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'EQUIV_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'FUZZ_BOUNDED_5K_OK', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'INCONCLUSIVE_PARTIAL', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'NO_OUTPUT_PROPERTY', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_EMPTY', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_RUNTIME_GUARDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_VERIFIED_FUZZ_BOUNDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_VERIFIED_MIXED_TIERS', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_VERIFIED_RUNTIME_CHECKED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'OPEN_WITH_ERRORS', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PARTIAL_REJECTED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PUBLISHED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PUBLISHED_FUZZ_BOUNDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PUBLISHED_MIXED_TIERS', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PUBLISHED_RUNTIME_CHECKED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PUBLISHED_RUNTIME_GUARDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'PUBLISHED_SMT_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'REANCHORED_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'REJECTED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'REJECTED_UNPROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'RUNTIME_CHECKED_ONLY', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'RUNTIME_GUARDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'SYNTHESIZED_PROVED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'SYNTHESIZED_STATIC_ONLY', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'UNKNOWN_TIMEOUT', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'UNSAT_NO_SOLUTION', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'VERIFIED_DETERMINISTIC', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'VERIFIED_FUZZ_BOUNDED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'VERIFIED_MIXED_TIERS', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', 'VerdictStatus', 'VERIFIED_RUNTIME_CHECKED', 0): 'central birth — reserved value defined in axiomc/tiers.py, the single typed center (Phase 26 R7); surfaces consume members, never literals',
        ('axiomc/tiers.py', '_derived_formal_status', '<FORMAL_CALL:require_smt_evidence>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '_formal_equiv_verdict', '<FORMAL_CALL:require_smt_evidence>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '_formal_equiv_verdict', '<FORMAL_REF:VerdictStatus.EQUIV_PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '_formal_verdict', '<FORMAL_CALL:require_smt_evidence>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/tiers.py', '_formal_verdict', '<FORMAL_REF:VerdictStatus.PROVED>', 0): 'central definition/birth point in axiomc/tiers.py — factory, closed-set definition or mint-capability internals (single typed center)',
        ('axiomc/wasm_vm.py', 'AxiomWasmVM.invoke', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'defense-in-depth marker (R8 layer 5): wasm interpreter conditional operand formatting; audited: execution dispatch text, constructs no tier status',
        ('axiomc/wasm_vm.py', 'AxiomWasmVM.invoke', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 1): 'defense-in-depth marker (R8 layer 5): wasm interpreter conditional operand formatting; audited: execution dispatch text, constructs no tier status',
        ('native/axiom_native.c', '<c:ax_compute_node_hash>', 'SMT_PROVED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<c:ax_subset_gate>', 'SMT_PROVED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<c:ax_subset_gate>', 'SMT_PROVED', 1): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<c:l0v2_tier_id>', 'FUZZ_100K', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<c:l0v2_tier_id>', 'RUNTIME_CHECKED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<c:main>', 'REJECTED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<module>', 'FUZZ_100K', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<module>', 'REJECTED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<module>', 'RUNTIME_CHECKED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        ('native/axiom_native.c', '<module>', 'SMT_PROVED', 0): 'native central token — AX_TIER_*/AX_STATUS_* macro definition or use in axiom_native.c, mirroring axiomc/tiers.py (both copies identical)',
        # F44 operational sites, inspected with the dogfood transport and batch changes.
        ('axiomc/cli.py', '_dogfood_cli', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'F44 dogfood dispatch prints its usage or a typed refusal',
        ('axiomc/cli.py', '_dogfood_cli', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 1): 'F44 dogfood dispatch prints its usage or a typed refusal',
        ('axiomc/dogfood_batch.py', '_canonical', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', '_checkpoint', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 0): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', '_checkpoint', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 0): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 1): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 2): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 3): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 4): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 1): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 2): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 3): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_batch.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 4): 'F44 batch paths, configuration and operational JSON, outside proof status',
        ('axiomc/dogfood_proxy.py', 'FixtureState.record', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 0): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 1): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 2): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 3): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 4): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 1): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 2): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 3): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 4): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 5): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'main', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 6): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'window_epoch', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/dogfood_proxy.py', 'window_epoch', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F44 proxy paths, quota clock and operational HTTP/MCP data',
        ('axiomc/host_abi.py', 'Supervisor._process', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 0): 'F44 host resolves the trusted tool policy workspace',
        ('axiomc/host_abi_peer.py', 'PeerDb._emit_http', 'REJECTED', 0): 'F44 peer verifies loopback configuration or reports a known HTTP refusal',
        ('axiomc/host_abi_peer.py', 'PeerDb._http_cfg', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'F44 peer verifies loopback configuration or reports a known HTTP refusal',
        ('axiomc/host_abi_peer.py', 'PeerDb._http_cfg', '<UNFOLDED_CLOSED_STRING_EXPR:import:pathlib.Path>', 0): 'F44 peer verifies loopback configuration or reports a known HTTP refusal',
        ('axiomc/host_abi_peer.py', 'PeerDb._http_cfg', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'F44 peer verifies loopback configuration or reports a known HTTP refusal',
        ('axiomc/host_abi_peer.py', 'PeerDb._http_cfg', '<UNFOLDED_CLOSED_STRING_EXPR:module:urllib.parse.urlsplit>', 0): 'F44 peer verifies loopback configuration or reports a known HTTP refusal',
    }

    def test_phase26_status_claims_describe_published_state(self):
        # R15 independent re-audit: current status surfaces describe the verified closure.
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_claims", os.path.join(REPO_ROOT, "scripts/build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)

        def read(_rel):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as _fh:
                return _fh.read()

        _readme = read("README.md")
        _readme_rows = [ln for ln in _readme.splitlines() if "| 26 · AX-TIER-FIDELITY |" in ln]
        self.assertEqual(len(_readme_rows), 1)
        _readme27_rows = [ln for ln in _readme.splitlines() if "| 27 · AX-FUZZ-PROPERTY |" in ln]
        self.assertEqual(len(_readme27_rows), 1)
        self.assertNotIn("Phase 27 remains PLANNED", _readme_rows[0])
        _readme28_rows = [ln for ln in _readme.splitlines() if "| 28 · AX-FIRST-CONTACT |" in ln]
        self.assertEqual(len(_readme28_rows), 1)
        self.assertNotIn("Phase 28 remains PLANNED", _readme27_rows[0])
        _readme29_rows = [ln for ln in _readme.splitlines() if "| 29 · AX-DIAGNOSTICS |" in ln]
        self.assertEqual(len(_readme29_rows), 1)
        self.assertNotIn("Phase 29 remains PLANNED", _readme28_rows[0])
        _readme30_rows = [ln for ln in _readme.splitlines() if "| 30 · AX-CONTEXT-JOURNAL |" in ln]
        self.assertEqual(len(_readme30_rows), 1)
        self.assertNotIn("Phase 30 remains PLANNED", _readme29_rows[0])
        _readme31_rows = [ln for ln in _readme.splitlines() if "| 31 · AX-EDIT-ALGEBRA |" in ln]
        self.assertEqual(len(_readme31_rows), 1)
        self.assertNotIn("Phase 31 remains PLANNED", _readme30_rows[0])
        _readme32_rows = [ln for ln in _readme.splitlines() if "| 32 · AX-NEGOTIATE |" in ln]
        self.assertEqual(len(_readme32_rows), 1)
        self.assertNotIn("Phase 32 remains PLANNED", _readme31_rows[0])
        _readme33_rows = [ln for ln in _readme.splitlines() if "| 33 · AX-TRANSPORT-REAL |" in ln]
        self.assertEqual(len(_readme33_rows), 1)
        self.assertNotIn("Phase 33 remains PLANNED", _readme32_rows[0])
        _readme34_rows = [ln for ln in _readme.splitlines() if "| 34 · AX-NEGOTIATE-MP |" in ln]
        self.assertEqual(len(_readme34_rows), 1)
        self.assertNotIn("Phase 34 remains PLANNED", _readme33_rows[0])
        _readme35_rows = [ln for ln in _readme.splitlines() if "| 35 · AX-DOC-EXAMPLES |" in ln]
        self.assertEqual(len(_readme35_rows), 1)
        self.assertNotIn("Phase 35 remains PLANNED", _readme34_rows[0])
        _readme36_rows = [ln for ln in _readme.splitlines() if "| 36 · AX-SITE-TRUTH-AND-AI-FIRST |" in ln]
        self.assertEqual(len(_readme36_rows), 1)
        self.assertNotIn("Phase 36 remains PLANNED", _readme35_rows[0])
        _rem = read("REMEDIATION_STATUS_v0.9.0-alpha.md")
        _rem_rows = [ln for ln in _rem.splitlines()
                     if ln.startswith("- [x] **Phase 26 ")]
        self.assertEqual(len(_rem_rows), 1)
        _rem_current = _rem.split("### Phase 26 R15 independent validation and closure", 1)[1]
        _plan = read("docs/project/01_Planejamento_e_Roadmap/"
                     "AX-PLAN-001_Plano_Mestre_End-to-End_(Roadmap_Ate_Deploy_Open-Source_GitHub).md")
        _plan_rows = [ln for ln in _plan.splitlines()
                      if ln.startswith("| Fase 26 | AX-TIER-FIDELITY |")]
        self.assertEqual(len(_plan_rows), 1)
        _gov = read("docs/project/00_Governanca_e_Auditoria/"
                    "AX-GOV-001_Padrao_de_Documentacao_Auditavel_e_Registro_Mestre_(AXIOM-0).md")
        _gov_current = _gov.split("Nota de Encerramento da Fase 26 — Validação Independente R15", 1)[1]
        _report = read("docs/project/auditoria-fase26/AX-PHASE26-017_VEREDITO_INDEPENDENTE_R15.md")
        _site = read("docs/project/SITE_BLUEPRINT.md")
        _prompt = read("docs/project/auditoria-fase26/PROMPT_VALIDACAO_F26.md").split("\n---\n", 1)[0]
        _surfaces = {"README": _readme_rows[0] + "\n" + _readme27_rows[0] + "\n" + _readme28_rows[0] + "\n" + _readme29_rows[0] + "\n" + _readme30_rows[0] + "\n" + _readme31_rows[0] + "\n" + _readme32_rows[0] + "\n" + _readme33_rows[0] + "\n" + _readme34_rows[0] + "\n" + _readme35_rows[0] + "\n" + _readme36_rows[0],
                     "REMEDIATION": _rem_current,
                     "PLAN": _plan_rows[0], "GOV": _gov_current,
                     "SITE": _site, "PROMPT": _prompt,
                     "STATUS_LINE": _bmod.STATUS_LINE, "REPORT": _report}
        _banned = ("uncommitted", "unpushed", "not committed", "not yet committed",
                   "sem commit/push", "ainda não foi commitada", "permanece local",
                   "remains local", "R13 pending", "R13 pendente", "R14 pending", "R14 pendente",
                   "R15 pending", "R15 pendente")
        for _name, _text in _surfaces.items():
            _low = _text.lower()
            for _phrase in _banned:
                self.assertNotIn(_phrase.lower(), _low,
                                 f"{_name} pending-publication claim: {_phrase}")
            self.assertIn("CLOSED_VERIFIED", _text, _name)
            self.assertIn("independent", _text.lower(), _name)
            if _name in {"README", "REMEDIATION", "GOV"}:
                self.assertIn("READY_FOR_REAUDIT", _text, _name)
            self.assertIn("72d9a2960f06ae21e040cca13798c457bb50283f", _text, _name)
        self.assertIn("SOURCE_DATE_EPOCH", _report)
        self.assertIn("<lastmod>", _report)
        _delivery_report = read("docs/project/auditoria-fase26/AX-PHASE26-016_RODADA15_RELATORIO.md")
        self.assertIn("READY_FOR_REAUDIT", _delivery_report)
        self.assertIn("BF26-R14-VAL-01", _delivery_report)
    def test_lens_formal_badge_requires_solver_evidence(self):
        from axiomc.lens import render_node_lens

        failing_node = parse_l1(_node(
            name="#badge_unproved", post="OUT > 999999",
            pre="x >= -10 AND x <= 10", body="%0 = VAL x", ret="%0"
        )).nodes[0]
        rendered = render_node_lens(failing_node)
        self.assertIn("[REQUIRES RESYNTHESIS / UNPROVED \u26a0]", rendered)
        self.assertNotIn("[FORMALLY PROVED \u2713]", rendered)
        with self.assertRaises(TypeError):
            render_node_lens(failing_node, verify_badge=True)

        proved_node = parse_l1(SMT_OK).nodes[0]
        self.assertIn("[FORMALLY PROVED \u2713]", render_node_lens(proved_node))

    def test_proved_sweep_sites_exact(self):
        found = self._collect_proved_sites(REPO_ROOT)
        expected = set(self._EXPECTED_PROVED_SITES)
        self.assertEqual(found - expected, set(),
                         f"new PROVED emission sites outside inventory: {sorted(found - expected)}")
        self.assertEqual(expected - found, set(),
                         f"inventory sites no longer present: {sorted(expected - found)}")
        for _site, why in self._EXPECTED_PROVED_SITES.items():
            self.assertTrue(why.strip(), f"empty justification for {_site}")

    def test_sweep_counterproof_injected_emissions_fail(self):
        # R7 mutation outside the center must fail the gate: (1) whole-value
        # literal injected inside an authorized function; (2) banned
        # construction (dynamic import + decode) in the same function;
        # (3) new function in an authorized file; (4) new file under
        # axiomc/experimental any of these is an unexpected site.
        tmp_root = os.path.join(self.tmp, "sweep_tree")
        os.makedirs(os.path.join(tmp_root, "axiomc"))
        shutil.copy(os.path.join(REPO_ROOT, "axiomc", "synth.py"),
                    os.path.join(tmp_root, "axiomc", "synth.py"))
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), encoding="utf-8") as fh:
            src = fh.read()
        marker = "    from .static_analyzer import analyze_program_static as _analyze\n"
        assert marker in src
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "w", encoding="utf-8") as fh:
            fh.write(src.replace(marker, marker + "    _unauthorized_same_fn = 'SYNTHESIZED_PROVED'\n", 1))
        found = self._collect_proved_sites(tmp_root)
        self.assertIn(("axiomc/synth.py", "synthesize_program_cegis", "SYNTHESIZED_PROVED", 0), found)
        unexpected = found - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(any(s[0] == "axiomc/synth.py" and s[1] == "synthesize_program_cegis"
                            and s[2] == "SYNTHESIZED_PROVED" for s in unexpected),
                        "same-function literal injection not detected")

        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "a", encoding="utf-8") as fh:
            fh.write("\n\ndef unauthorized_status():\n    return 'SYNTHESIZED_PROVED'\n")
        found2 = self._collect_proved_sites(tmp_root)
        self.assertIn(("axiomc/synth.py", "unauthorized_status", "SYNTHESIZED_PROVED", 0), found2)

        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "a", encoding="utf-8") as fh:
            fh.write("\n\ndef unauthorized_transform():\n    return __import__('base64').b64decode('UFJPVkVE').decode()\n")
        found3 = self._collect_proved_sites(tmp_root)
        self.assertTrue(any(s[1] == "unauthorized_transform" for s in found3),
                        "banned-construction injection not detected")

        os.makedirs(os.path.join(tmp_root, "axiomc", "experimental"), exist_ok=True)
        with open(os.path.join(tmp_root, "axiomc", "experimental", "newmod.py"), "w", encoding="utf-8") as fh:
            fh.write("X = 'PHASE26_NEW_PROVED_STATUS'\n")
        found4 = self._collect_proved_sites(tmp_root)
        self.assertTrue(any(s[0] == "axiomc/experimental/newmod.py" for s in found4),
                        "new-file literal not detected")

        # R8 (BF26-R7-02): formal member/call emission outside the named
        # allowlist — new module returning the enum member directly, a
        # fabricated _formal_verdict(attest...) call, and a fresh formal
        # reference injected inside an already-allowlisted function all
        # register unexpected sites.
        with open(os.path.join(tmp_root, "axiomc", "rogue_new.py"), "w", encoding="utf-8") as fh:
            fh.write("from axiomc.tiers import VerdictStatus\n\n\ndef rogue():\n    return VerdictStatus.PROVED\n")
        with open(os.path.join(tmp_root, "axiomc", "rogue_call.py"), "w", encoding="utf-8") as fh:
            fh.write("from axiomc.tiers import _derived_formal_status, VerdictStatus\n\n\ndef rogue2():\n    return _derived_formal_status(VerdictStatus.APPLIED_PROVED, 'PROVED')\n")
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), encoding="utf-8") as fh:
            _s2 = fh.read()
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "w", encoding="utf-8") as fh:
            fh.write(_s2.replace(marker, marker + "    _rogue_ref = VerdictStatus.SYNTHESIZED_PROVED\n", 1))
        found5 = self._collect_proved_sites(tmp_root)
        unexpected5 = found5 - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(any(s[0] == "axiomc/rogue_new.py" and s[2] == "<FORMAL_REF:VerdictStatus.PROVED>" for s in unexpected5),
                        "rogue module formal member return not detected")
        self.assertTrue(any(s[0] == "axiomc/rogue_call.py" and s[2] == "<FORMAL_CALL:_derived_formal_status>" for s in unexpected5),
                        "rogue _derived_formal_status call not detected")
        self.assertTrue(any(s[0] == "axiomc/synth.py" and s[1] == "synthesize_program_cegis"
                            and s[2] == "<FORMAL_REF:VerdictStatus.SYNTHESIZED_PROVED>" for s in unexpected5),
                        "formal reference injected into allowlisted function not detected")

        # R9: import and assignment aliases must not hide formal members or
        # birth factories. The snippets compile; the static gate rejects them
        # without executing a manufactured status as a successful outcome.
        _alias_sources = {
            "rogue_alias.py": (
                "from axiomc.tiers import VerdictStatus as V\n"
                "def rogue_alias(): return V.PROVED\n"),
            "rogue_module_alias.py": (
                "import axiomc.tiers as t\n"
                "def rogue_module_alias(): return t.VerdictStatus.PROVED\n"),
            "rogue_assignment_alias.py": (
                "from axiomc.tiers import VerdictStatus as V\n"
                "Status = V\n"
                "def rogue_assignment_alias(): return Status.PROVED\n"),
            "rogue_getattr_alias.py": (
                "from axiomc.tiers import VerdictStatus as V\n"
                "def rogue_getattr_alias(): return getattr(V, 'PROVED')\n"),
            "rogue_factory_alias.py": (
                "from axiomc.tiers import _mint_evidence as mint, _formal_verdict as fv\n"
                "def rogue_factory_alias():\n"
                "    ev = mint('fake', 1, proof_kind='node', subject_digest='rogue')\n"
                "    return fv(ev, expected_subject='rogue')\n"),
            "rogue_factory_assignment_alias.py": (
                "from axiomc.tiers import _mint_evidence as mint, _formal_verdict as fv\n"
                "birth = fv\n"
                "mint_evidence = mint\n"
                "def rogue_factory_assignment_alias():\n"
                "    ev = mint_evidence('fake', 1, proof_kind='node', subject_digest='rogue')\n"
                "    return birth(ev, expected_subject='rogue')\n"),
        }
        for _name, _source in _alias_sources.items():
            _path = os.path.join(tmp_root, "axiomc", _name)
            with open(_path, "w", encoding="utf-8") as fh:
                fh.write(_source)
            compile(_source, _path, "exec")
        found6 = self._collect_proved_sites(tmp_root)
        unexpected6 = found6 - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(any(s[0] == "axiomc/rogue_alias.py"
                            and s[2] == "<FORMAL_REF:VerdictStatus.PROVED>" for s in unexpected6),
                        "from-import alias of VerdictStatus escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_module_alias.py"
                            and s[2] == "<FORMAL_REF:VerdictStatus.PROVED>" for s in unexpected6),
                        "module alias of VerdictStatus escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_assignment_alias.py"
                            and s[2] == "<FORMAL_REF:VerdictStatus.PROVED>" for s in unexpected6),
                        "assignment alias of VerdictStatus escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_getattr_alias.py"
                            and s[2] == "<FORMAL_REF:VerdictStatus.PROVED>" for s in unexpected6),
                        "getattr member lookup escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_factory_alias.py"
                            and s[2] == "<FORMAL_CALL:_mint_evidence>" for s in unexpected6),
                        "aliased private mint escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_factory_alias.py"
                            and s[2] == "<FORMAL_CALL:_formal_verdict>" for s in unexpected6),
                        "aliased formal factory escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_factory_assignment_alias.py"
                            and s[2] == "<FORMAL_CALL:_mint_evidence>" for s in unexpected6),
                        "assignment alias of private mint escaped the sweep")
        self.assertTrue(any(s[0] == "axiomc/rogue_factory_assignment_alias.py"
                            and s[2] == "<FORMAL_CALL:_formal_verdict>" for s in unexpected6),
                        "assignment alias of formal factory escaped the sweep")


        # R10 counterproof: common Python bindings must preserve formal
        # enum provenance for the decidable sweep.
        _binding_source = """from contextlib import nullcontext
from axiomc.tiers import VerdictStatus


def rogue_tuple_unpack():
    _X, = (VerdictStatus,)
    return _X.PROVED


def rogue_list_unpack():
    [_X] = [VerdictStatus]
    return _X.PROVED


def rogue_default_arg(_V=VerdictStatus):
    return _V.PROVED


def rogue_for_binding():
    for _X in (VerdictStatus,):
        return _X.PROVED


def rogue_with_binding():
    with nullcontext(VerdictStatus) as _X:
        return _X.PROVED
"""
        _binding_path = os.path.join(tmp_root, "axiomc", "rogue_binding_aliases.py")
        with open(_binding_path, "w", encoding="utf-8") as fh:
            fh.write(_binding_source)
        compile(_binding_source, _binding_path, "exec")
        _binding_ns = {}
        exec(compile(_binding_source, _binding_path, "exec"), _binding_ns)
        for _fn in ("rogue_tuple_unpack", "rogue_list_unpack", "rogue_default_arg",
                    "rogue_for_binding", "rogue_with_binding"):
            self.assertEqual(str(_binding_ns[_fn]()), "PROVED", _fn)

        found7 = self._collect_proved_sites(tmp_root)
        unexpected7 = found7 - set(self._EXPECTED_PROVED_SITES)
        for _fn in ("rogue_tuple_unpack", "rogue_list_unpack", "rogue_default_arg",
                    "rogue_for_binding", "rogue_with_binding"):
            self.assertTrue(
                any(site[0] == "axiomc/rogue_binding_aliases.py"
                    and site[1] == _fn
                    and site[2] == "<FORMAL_REF:VerdictStatus.PROVED>"
                    for site in unexpected7),
                f"{_fn} binding of VerdictStatus escaped the sweep")


        # R11 (BF26-R10-PEER-02): structural binding criterion. Every new
        # binding of the formal symbol registers a site by default, and
        # references resolve through the binding/container/call flow.
        # The five peer forms execute PROVED; the variants guard the
        # criterion against a sixth common binding form. The static
        # gate must flag every function below.
        _r11_source = """from axiomc.tiers import VerdictStatus


def rogue_r11_walrus():
    return (a := VerdictStatus).PROVED


def rogue_r11_dict_subscript():
    return {'x': VerdictStatus}['x'].PROVED


def rogue_r11_lambda_default():
    return (lambda a=VerdictStatus: a.PROVED)()


def rogue_r11_comprehension():
    return [a.PROVED for a in [VerdictStatus]][0]


def rogue_r11_except():
    try:
        raise ValueError(VerdictStatus)
    except Exception as e:
        return e.args[0].PROVED


def rogue_r11_list_subscript():
    return [VerdictStatus][0].PROVED


def rogue_r11_tuple_subscript():
    return (VerdictStatus,)[0].PROVED


def rogue_r11_conditional():
    x = VerdictStatus if True else None
    return x.PROVED


def rogue_r11_dict_var():
    d = {'x': VerdictStatus}
    return d['x'].PROVED


def rogue_r11_dict_store():
    d = {}
    d['x'] = VerdictStatus
    return d['x'].PROVED


def rogue_r11_iter_next():
    return next(iter([VerdictStatus])).PROVED


def rogue_r11_match():
    match [VerdictStatus]:
        case [a]:
            return a.PROVED


def rogue_r11_genexp():
    return next(a.PROVED for a in [VerdictStatus])


def _r11_getter():
    return VerdictStatus


def rogue_r11_func_return():
    return _r11_getter().PROVED


def rogue_r11_append():
    xs = []
    xs.append(VerdictStatus)
    return xs[0].PROVED


def rogue_r11_lambda_call():
    return (lambda a: a.PROVED)(VerdictStatus)


def rogue_r11_star():
    *xs, = [VerdictStatus]
    return xs[0].PROVED
"""
        _r11_path = os.path.join(tmp_root, "axiomc", "rogue_r11_bindings.py")
        with open(_r11_path, "w", encoding="utf-8") as fh:
            fh.write(_r11_source)
        compile(_r11_source, _r11_path, "exec")
        _r11_ns = {}
        exec(compile(_r11_source, _r11_path, "exec"), _r11_ns)
        _r11_fns = ("rogue_r11_walrus", "rogue_r11_dict_subscript",
                    "rogue_r11_lambda_default", "rogue_r11_comprehension",
                    "rogue_r11_except", "rogue_r11_list_subscript",
                    "rogue_r11_tuple_subscript", "rogue_r11_conditional",
                    "rogue_r11_dict_var", "rogue_r11_dict_store",
                    "rogue_r11_iter_next", "rogue_r11_match", "rogue_r11_genexp",
                    "rogue_r11_func_return", "rogue_r11_append",
                    "rogue_r11_lambda_call", "rogue_r11_star")
        for _fn in _r11_fns:
            self.assertEqual(str(_r11_ns[_fn]()), "PROVED", _fn)
        found8 = self._collect_proved_sites(tmp_root)
        unexpected8 = found8 - set(self._EXPECTED_PROVED_SITES)
        for _fn in _r11_fns:
            self.assertTrue(
                any(site[0] == "axiomc/rogue_r11_bindings.py"
                    and site[1] == _fn
                    for site in unexpected8),
                f"R11 binding form {_fn} escaped the sweep")
        for _fn in ("rogue_r11_walrus", "rogue_r11_lambda_default",
                    "rogue_r11_comprehension", "rogue_r11_except"):
            self.assertTrue(
                any(site[0] == "axiomc/rogue_r11_bindings.py"
                    and site[1] == _fn
                    and site[2] == "<FORMAL_BINDING:VerdictStatus>"
                    for site in unexpected8),
                f"R11 binding site missing for {_fn}")
        self.assertTrue(
            any(site[0] == "axiomc/rogue_r11_bindings.py"
                and site[1] == "rogue_r11_dict_subscript"
                and site[2] == "<FORMAL_REF:VerdictStatus.PROVED>"
                for site in unexpected8),
            "R11 dict-subscript formal reference not detected")

    def test_sweep_additional_binding_forms_detected(self):
        # Second-pass binding attack: forms outside the original R10/R11
        # list. Each fixture executes before its static site is asserted.
        import asyncio
        import inspect
        tmp_root = os.path.join(self.tmp, "sweep_extra_bindings")
        os.makedirs(os.path.join(tmp_root, "axiomc"))
        source = """from contextlib import nullcontext
from axiomc.tiers import VerdictStatus


def p_kwonly_default():
    return (lambda *, status=VerdictStatus: status.PROVED)()


def p_nested_unpack():
    _, (status, *rest) = (None, (VerdictStatus, 'x'))
    return status.PROVED


def p_nested_comprehension():
    return [status.PROVED for _ in [0] for status in [VerdictStatus]][0]


def p_dict_comprehension():
    return {key: status.PROVED for key, status in [('x', VerdictStatus)]}['x']


def p_class_binding():
    class Box:
        status = VerdictStatus
    return Box.status.PROVED


def p_closure_binding():
    status = VerdictStatus
    def inner():
        return status.PROVED
    return inner()


def _yield_status():
    yield VerdictStatus


def p_generator_binding():
    return next(_yield_status()).PROVED


def p_mapping_match():
    match {'status': VerdictStatus}:
        case {'status': status}:
            return status.PROVED


def p_augmented_container():
    statuses = []
    statuses += [VerdictStatus]
    return statuses[0].PROVED


def p_dict_update_binding():
    statuses = {}
    statuses.update({'status': VerdictStatus})
    return statuses['status'].PROVED


async def _async_statuses():
    yield VerdictStatus


async def p_async_for_binding():
    async for status in _async_statuses():
        return status.PROVED


async def p_async_with_binding():
    async with nullcontext(VerdictStatus) as status:
        return status.PROVED
"""
        path = os.path.join(tmp_root, "axiomc", "rogue_extra_bindings.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        compile(source, path, "exec")
        namespace = {}
        exec(compile(source, path, "exec"), namespace)
        functions = (
            "p_kwonly_default", "p_nested_unpack", "p_nested_comprehension",
            "p_dict_comprehension", "p_class_binding", "p_closure_binding",
            "p_generator_binding", "p_mapping_match",
            "p_augmented_container", "p_dict_update_binding",
            "p_async_for_binding", "p_async_with_binding")
        for name in functions:
            value = namespace[name]()
            if inspect.isawaitable(value):
                value = asyncio.run(value)
            self.assertEqual(str(value), "PROVED", name)
        found = self._collect_proved_sites(tmp_root)
        unexpected = found - set(self._EXPECTED_PROVED_SITES)
        escaped = [
            name for name in functions
            if not any(site[0] == "axiomc/rogue_extra_bindings.py"
                       and site[1] == name for site in unexpected)
        ]
        self.assertEqual(escaped, [], f"additional bindings escaped: {escaped}")

    def test_sweep_reflective_formal_accesses_detected(self):
        # BF26-R11-PEER-01 + adversarial R12 + BF26-R12-PEER-01 (R13):
        # execute reflective access through module/class dictionaries,
        # namespace/member tables (inspect.getmembers), the
        # __builtins__ table, dynamic imports, attribute APIs, aliases
        # and reflective builtins passed as values; the sweep must mark
        # every emission in a return sink by default, not by spelling.
        tmp_root = os.path.join(self.tmp, "sweep_reflective")
        os.makedirs(os.path.join(tmp_root, "axiomc"))
        source = """import axiomc.tiers as tiers
import sys
import sys as S
import importlib
from importlib import import_module as load_module
import operator
from operator import attrgetter as get_path
from builtins import vars as get_vars
import inspect
from inspect import getmembers as gm
import builtins
from builtins import getattr as bget
import functools
import typing
import weakref
import copy
import pkgutil
import pydoc


def p_vars_module():
    return vars(tiers)['VerdictStatus'].PROVED


def p_vars_class():
    return vars(tiers.VerdictStatus)['PROVED']


def p_module_dict():
    return tiers.__dict__['VerdictStatus'].PROVED


def p_module_dict_alias():
    table = tiers.__dict__
    return table['VerdictStatus'].PROVED


def p_class_dict():
    return tiers.VerdictStatus.__dict__['PROVED']


def p_globals():
    return globals()['tiers'].VerdictStatus.PROVED


def p_locals():
    local_tiers = tiers
    return locals()['local_tiers'].VerdictStatus.PROVED


def p_sys_modules():
    return sys.modules['axiomc.tiers'].VerdictStatus.PROVED


def p_sys_modules_alias():
    return S.modules['axiomc.tiers'].VerdictStatus.PROVED


def p_importlib():
    return importlib.import_module('axiomc.tiers').VerdictStatus.PROVED


def p_importlib_alias():
    return load_module('axiomc.tiers').VerdictStatus.PROVED


def p_getattr_dynamic():
    member = ''.join(['Verdict', 'Status'])
    return getattr(tiers, member).PROVED


def p_getattr_alias():
    lookup = getattr
    return lookup(tiers, 'VerdictStatus').PROVED


def p_object_getattribute():
    return object.__getattribute__(tiers, 'VerdictStatus').PROVED


def p_module_getattribute():
    return tiers.__getattribute__('VerdictStatus').PROVED


def p_operator_attrgetter():
    return operator.attrgetter('VerdictStatus.PROVED')(tiers)


def p_attrgetter_alias():
    return get_path('VerdictStatus.PROVED')(tiers)


def p_vars_import_alias():
    return get_vars(tiers)['VerdictStatus'].PROVED


def p_vars_assignment_alias():
    lookup = vars
    return lookup(tiers)['VerdictStatus'].PROVED


def p_import_builtin():
    return __import__('axiomc.tiers').tiers.VerdictStatus.PROVED


def p_module_dict_get():
    return tiers.__dict__.get('VerdictStatus').PROVED


def p_module_dict_get_alias():
    table = tiers.__dict__
    return table.get('VerdictStatus').PROVED


def p_vars_get():
    return vars(tiers).get('VerdictStatus').PROVED


def p_globals_get():
    return globals().get('tiers').VerdictStatus.PROVED


def p_locals_get():
    local_tiers = tiers
    return locals().get('local_tiers').VerdictStatus.PROVED


def p_sys_modules_get():
    return sys.modules.get('axiomc.tiers').VerdictStatus.PROVED


def p_class_dict_get():
    return tiers.VerdictStatus.__dict__.get('PROVED')


def p_vars_class_get():
    return vars(tiers.VerdictStatus).get('PROVED')


def p_object_getattribute_dict_get():
    return object.__getattribute__(tiers, '__dict__').get('VerdictStatus').PROVED


def p_type_getattribute_dict_subscript():
    return type(tiers).__getattribute__(tiers, '__dict__')['VerdictStatus'].PROVED


def p_getmembers():
    return dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED


def p_getmembers_alias():
    return dict(gm(tiers))['VerdictStatus'].PROVED


def p_getmembers_container():
    return dict([inspect.getmembers][0](tiers))['VerdictStatus'].PROVED


def p_getmembers_comprehension():
    return {k: v for k, v in inspect.getmembers(tiers)}['VerdictStatus'].PROVED


def p_getattr_static():
    return inspect.getattr_static(tiers, 'VerdictStatus').PROVED


def p_builtins_subscript():
    return __builtins__['getattr'](tiers, 'VerdictStatus').PROVED


def p_builtins_get():
    return __builtins__.get('vars')(tiers)['VerdictStatus'].PROVED


def p_builtins_module():
    return builtins.getattr(tiers, 'VerdictStatus').PROVED


def p_builtins_import_alias():
    return bget(tiers, 'VerdictStatus').PROVED


def p_builtins_dict():
    return builtins.__dict__['getattr'](tiers, 'VerdictStatus').PROVED


def p_getattr_partial():
    return functools.partial(getattr, tiers, 'VerdictStatus')().PROVED


def p_getattr_reduce():
    return functools.reduce(getattr, ['VerdictStatus', 'PROVED'], tiers)


def p_vars_map():
    return list(map(vars, [tiers]))[0]['VerdictStatus'].PROVED


def p_getattr_default():
    return (lambda g=getattr: g(tiers, 'VerdictStatus').PROVED)()


def p_getattr_container():
    return {'g': getattr}['g'](tiers, 'VerdictStatus').PROVED


def p_member_map():
    return tiers.VerdictStatus._member_map_['PROVED']


def p_members_get():
    return tiers.VerdictStatus.__members__.get('PROVED')


def p_resolve_name():
    return pkgutil.resolve_name('axiomc.tiers:VerdictStatus').PROVED


def p_pydoc_locate():
    return pydoc.locate('axiomc.tiers.VerdictStatus').PROVED


def p_frame_globals():
    return sys._getframe().f_globals['tiers'].VerdictStatus.PROVED


def p_function_globals():
    def inner():
        return tiers
    return inner.__globals__['tiers'].VerdictStatus.PROVED


def p_type_hints():
    def annotated(x: tiers.VerdictStatus):
        pass
    return typing.get_type_hints(annotated)['x'].PROVED


def p_weakref():
    return weakref.ref(tiers.VerdictStatus)().PROVED


def p_copy_formal():
    return copy.copy(tiers.VerdictStatus).PROVED

def _emit(value):
    return value


def p_reflection_call_argument():
    return _emit(dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED)


def p_reflection_for_header():
    for value in [dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED]:
        return value


def p_reflection_default_header(
        value=dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED):
    return value


def p_match_case_guard():
    match None:
        case _ if (status := dict(inspect.getmembers(tiers))['VerdictStatus'].PROVED):
            return status
"""
        path = os.path.join(tmp_root, "axiomc", "rogue_reflection.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        compile(source, path, "exec")
        namespace = {}
        exec(compile(source, path, "exec"), namespace)
        functions = (
            "p_vars_module", "p_vars_class", "p_module_dict",
            "p_module_dict_alias", "p_class_dict", "p_globals",
            "p_locals", "p_sys_modules", "p_sys_modules_alias",
            "p_importlib", "p_importlib_alias", "p_getattr_dynamic",
            "p_getattr_alias", "p_object_getattribute",
            "p_module_getattribute", "p_operator_attrgetter",
            "p_attrgetter_alias", "p_vars_import_alias",
            "p_vars_assignment_alias", "p_import_builtin",
            "p_module_dict_get", "p_module_dict_get_alias", "p_vars_get",
            "p_globals_get", "p_locals_get", "p_sys_modules_get",
            "p_class_dict_get", "p_vars_class_get",
            "p_object_getattribute_dict_get",
            "p_type_getattribute_dict_subscript",
            "p_getmembers", "p_getmembers_alias", "p_getmembers_container",
            "p_getmembers_comprehension", "p_getattr_static",
            "p_builtins_subscript", "p_builtins_get", "p_builtins_module",
            "p_builtins_import_alias", "p_builtins_dict", "p_getattr_partial",
            "p_getattr_reduce", "p_vars_map", "p_getattr_default",
            "p_getattr_container", "p_member_map", "p_members_get",
            "p_resolve_name", "p_pydoc_locate", "p_frame_globals",
            "p_function_globals", "p_type_hints", "p_weakref",
            "p_copy_formal", "p_reflection_call_argument",
            "p_reflection_for_header", "p_reflection_default_header",
            "p_match_case_guard")
        for name in functions:
            self.assertEqual(str(namespace[name]()), "PROVED", name)
        found = self._collect_proved_sites(tmp_root)
        unexpected = found - set(self._EXPECTED_PROVED_SITES)
        for name in functions:
            markers = [site[2] for site in unexpected
                       if site[0] == "axiomc/rogue_reflection.py"
                       and site[1] == name]
            if name == "p_import_builtin":
                self.assertIn("<BANNED_CALL:__import__>", markers, name)
            else:
                self.assertTrue(
                    any(marker.startswith("<DYNAMIC_FORMAL_ACCESS:")
                        for marker in markers),
                    f"reflection emission {name} escaped the sweep")

    def test_sweep_dynamic_forms_detected(self):
        # BF26-R2-01 + BF26-R4-01 + BF26-R5-LUNA-01/02 + BF26-R5-PEER-01 +
        # BF26-R6-LUNA-01/02/03 + BF26-R6-PEER-01: every historical PoC
        # form (six rounds, named below) must register a site outside
        # the center — whole-value literal, fragment join, banned
        # construction, or closed-constant prohibition marker. The
        # completeness mechanism is centralization in axiomc/tiers.py;
        # these forms are regression locks, not the gate's basis.
        tmp_root = os.path.join(self.tmp, "sweep_dyn2")
        os.makedirs(os.path.join(tmp_root, "axiomc", "experimental"))
        mutant = '''import base64
import codecs
import zlib
import base64 as b64mod
import zlib as zmod


def via_concat():
    return "PRO" + "VED"


def via_join():
    return "".join(["PRO", "VED"])


def via_chr():
    return chr(80) + "ROVED"


def via_format():
    return "{}VED".format("PRO")


def via_fstring():
    return f"{'PRO'}VED"


def via_bytes():
    return bytes([80, 82, 79, 86, 69, 68]).decode()


def via_percent():
    return "%sVED" % "PRO"


def via_percent_tuple():
    return "%s%s" % ("PRO", "VED")


def via_reverse():
    return "DEVORP"[::-1]


def via_replace():
    return "PXROVED".replace("X", "")


def via_translate():
    return "PROVED!".translate({ord("!"): None})


def via_upper():
    return "proved".upper()


def via_intermediate():
    _a = "PRO"
    _b = _a + "VED"
    return _b


def via_rot13():
    return codecs.encode("CEBIRQ", "rot13")


def via_getattr():
    return getattr("proved", "upper")()


def via_fromhex():
    return bytes.fromhex("50524f564544").decode()


def via_bytearray():
    return bytes(bytearray([80, 82, 79, 86, 69, 68])).decode()


def via_joinmapchr():
    return "".join(map(chr, [80, 82, 79, 86, 69, 68]))


def via_eval():
    return eval("'PRO' + 'VED'")


def via_b64():
    return base64.b64decode("UFJPVkVE").decode()


def via_unicode_escape():
    return codecs.decode(b"\\x50ROVED", "unicode_escape")


def via_unpack():
    a, b = "PRO", "VED"
    return a + b


def via_walrus():
    return (s := "PRO") + "VED"


def via_to_bytes():
    return (0x50524F564544).to_bytes(6, "big").decode()


def via_splitjoin():
    return "".join("PRO VED".split())


def via_augassign():
    s = "PRO"
    s += "VED"
    return s


def via_comp():
    return "".join(chr(c) for c in [80, 82, 79, 86, 69, 68])


def via_for():
    s = ""
    for c in [80, 82, 79, 86, 69, 68]:
        s += chr(c)
    return s


def via_alias_b64():
    return b64mod.b64decode("UFJPVkVE").decode()


def via_alias_zlib():
    return zmod.decompress(zlib.compress(b"PROVED")).decode()


def via_multigen():
    return "".join(chr(c) for row in ((80, 82), (79, 86), (69, 68)) for c in row)


def via_import_var():
    mod = __import__("base64")
    return mod.b64decode("UFJPVkVE").decode()


_r7_global_ret = None


def via_exec_global():
    exec("global _r7_global_ret; _r7_global_ret='PRO'+'VED'")
    return _r7_global_ret


def via_exec_bytes():
    exec(bytes([112, 114, 105, 110, 116, 40, 99, 104, 114, 40, 56, 48, 41, 43, 99, 104, 114, 40, 56, 50, 41, 43, 99, 104, 114, 40, 55, 57, 41, 43, 99, 104, 114, 40, 56, 54, 41, 43, 99, 104, 114, 40, 54, 57, 41, 43, 99, 104, 114, 40, 54, 56, 41, 41]).decode())


def via_getattr_concat():
    return getattr(base64, "b64" + "decode")("UFJPVkVE").decode()


def via_map_filter():
    return "".join(map(chr, filter(lambda n: n > 0, [80, 82, 79, 86, 69, 68])))


def via_bytes_translate():
    return bytes([80, 82, 79, 86, 69, 68]).translate(bytes.maketrans(b"", b"")).decode()
'''
        form_names = ("via_concat", "via_join", "via_chr", "via_format", "via_fstring",
                      "via_bytes", "via_percent", "via_percent_tuple", "via_reverse",
                      "via_replace", "via_translate", "via_upper", "via_intermediate",
                      "via_rot13", "via_getattr", "via_fromhex", "via_bytearray",
                      "via_joinmapchr", "via_eval",
                      "via_b64", "via_unicode_escape", "via_unpack", "via_walrus",
                      "via_to_bytes", "via_splitjoin", "via_augassign", "via_comp",
                      "via_for", "via_alias_b64", "via_alias_zlib",
                      "via_multigen", "via_import_var", "via_exec_global",
                      "via_exec_bytes", "via_getattr_concat", "via_map_filter",
                      "via_bytes_translate")
        ns = {}
        exec(mutant, ns)
        import contextlib as _ctxlib
        import io as _io
        for name in form_names:
            if name == "via_exec_bytes":
                _buf = _io.StringIO()
                with _ctxlib.redirect_stdout(_buf):
                    ns[name]()
                self.assertEqual(_buf.getvalue().strip(), "PROVED", name)
            else:
                self.assertEqual(ns[name](), "PROVED", name)
        with open(os.path.join(tmp_root, "axiomc", "experimental", "mutant2.py"), "w", encoding="utf-8") as fh:
            fh.write(mutant)
        found = self._collect_proved_sites(tmp_root)
        for name in form_names:
            self.assertTrue(
                any(s[1] == name and ("PROVED" in s[2] or s[2].startswith("<UNFOLDED") or s[2].startswith("<BANNED")) for s in found),
                f"dynamic form {name} escaped the sweep")

        # C probes: adjacent concat, header literal, line continuation,
        # macro definition+uses (direct/nested/function-like/variadic),
        # hex/octal escapes, stringification incl. comment form — compiled.
        # UCN probe removed in R7: \u0050 denotes a basic source character,
        # invalid in C11 (gcc 13 rejects, gcc 15 accepts as extension); a
        # gate must not depend on compiler permissiveness. The collector
        # still decodes \u/\U in literals; hex/octal stay locked here.
        cdir = os.path.join(tmp_root, "axiomc", "experimental")
        with open(os.path.join(cdir, "probe.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\nconst char *get_status(void) { return "PRO" "VED"; }\nint main(void) { puts(get_status()); return 0; }\n')
        with open(os.path.join(cdir, "probe.h"), "w", encoding="utf-8") as fh:
            fh.write('#pragma once\nstatic const char *get_status_h(void) { return "PROVED"; }\n')
        with open(os.path.join(cdir, "probe_main.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#include "probe.h"\nint main(void) { puts(get_status_h()); return 0; }\n')
        with open(os.path.join(cdir, "probe_cont.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\nconst char *get_status(void) {\n    return "PRO" \\\n           "VED";\n}\nint main(void) { puts(get_status()); return 0; }\n')
        with open(os.path.join(cdir, "probe_macro.h"), "w", encoding="utf-8") as fh:
            fh.write('#pragma once\n#define AX_STATUS "PRO" "VED"\n')
        with open(os.path.join(cdir, "probe_macro.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#include "probe_macro.h"\nint main(void) { puts(AX_STATUS); return 0; }\n')
        with open(os.path.join(cdir, "probe_hex.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\nint main(void) { puts("\\x50ROVED"); puts("\\120ROVED"); return 0; }\n')
        with open(os.path.join(cdir, "probe_str.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define STR_RAW(x) #x\n#define STR(x) STR_RAW(x)\n#define TOK PROVED\nint main(void) { puts(STR(PROVED)); puts(STR(TOK)); return 0; }\n')
        with open(os.path.join(cdir, "probe_strcat.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define X(t) #t\nint main(void) { puts(X(PRO) "VED"); return 0; }\n')
        with open(os.path.join(cdir, "probe_strdigraph.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define X(t) %:t\nint main(void) { puts(X(PROVED)); return 0; }\n')
        with open(os.path.join(cdir, "probe_strpaste.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define STR_RAW(x) #x\n#define STR(x) STR_RAW(x)\n#define CAT(a, b) a##b\nint main(void) { puts(STR(CAT(PRO, VED))); return 0; }\n')
        with open(os.path.join(cdir, "probe_comment_str.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define STR_RAW(x) #/**/x\n#define STR(x) STR_RAW(x)\nint main(void) { puts(STR(PROVED)); return 0; }\n')
        with open(os.path.join(cdir, "probe_nested2.h"), "w", encoding="utf-8") as fh:
            fh.write('#pragma once\n#include "probe_macro.h"\n')
        with open(os.path.join(cdir, "probe_nested.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#include "probe_nested2.h"\nint main(void) { puts(AX_STATUS); return 0; }\n')
        with open(os.path.join(cdir, "probe_funlike.h"), "w", encoding="utf-8") as fh:
            fh.write('#pragma once\n#define AX_STATUS() "PRO" "VED"\n')
        with open(os.path.join(cdir, "probe_funlike.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#include "probe_funlike.h"\nconst char *one(void) { return AX_STATUS(); }\nconst char *two(void) { return AX_STATUS(); }\nint main(void) { puts(one()); puts(two()); return 0; }\n')
        with open(os.path.join(cdir, "probe_funlike_arg.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define AXF(x) "PRO" x\nconst char *a(void) { return AXF("VED"); }\nconst char *b(void) { return AXF("VED"); }\nint main(void) { puts(a()); puts(b()); return 0; }\n')
        with open(os.path.join(cdir, "probe_variadic.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define AXV(...) "PRO" __VA_ARGS__\nconst char *a(void) { return AXV("VED"); }\nconst char *b(void) { return AXV("VED"); }\nint main(void) { puts(a()); puts(b()); return 0; }\n')
        found_c = self._collect_proved_sites(tmp_root)
        self.assertTrue(any(s[0].endswith("probe.c") and "PROVED" in s[2] for s in found_c),
                        "C adjacent concatenation escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe.h") and "PROVED" in s[2] for s in found_c),
                        "header literal escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_cont.c") and "PROVED" in s[2] for s in found_c),
                        "C line-continuation concatenation escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_macro.h") and "PROVED" in s[2] for s in found_c),
                        "macro define concatenation escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_macro.c") and "PROVED" in s[2] for s in found_c),
                        "macro use via #include not inventoried (BF26-R5-LUNA-02)")
        self.assertTrue(any(s[0].endswith("probe_nested.c") and "PROVED" in s[2] for s in found_c),
                        "macro use via nested #include not inventoried (BF26-R5-LUNA-02)")
        self.assertTrue(any(s[0].endswith("probe_hex.c") and "PROVED" in s[2] for s in found_c),
                        "C hex/octal escape literal escaped the sweep")
        for probe in ("probe_str.c", "probe_strcat.c", "probe_strdigraph.c", "probe_strpaste.c", "probe_comment_str.c"):
            self.assertTrue(any(s[0].endswith(probe) and s[2] == "<C_MACRO_STRINGIFY>" for s in found_c),
                            f"C stringification macro in {probe} not rejected (BF26-R5-LUNA-01/R6-LUNA-02)")
        self.assertEqual(sum(1 for s in found_c if s[0].endswith("probe_funlike.c") and s[2] == "PROVED"), 2,
                         "function-like macro uses not inventoried per invocation (BF26-R6-LUNA-03)")
        self.assertTrue(any(s[0].endswith("probe_funlike.h") and s[2] == "PROVED" for s in found_c),
                        "function-like macro definition not inventoried")
        self.assertEqual(sum(1 for s in found_c if s[0].endswith("probe_funlike_arg.c") and s[2] == "PROVED"), 2,
                         "function-like macro with argument uses not inventoried (BF26-R6-PEER-01)")
        self.assertEqual(sum(1 for s in found_c if s[0].endswith("probe_variadic.c") and s[2] == "PROVED"), 2,
                         "variadic macro uses not inventoried (BF26-R6-PEER-01)")
        gcc = shutil.which("gcc")
        if gcc:
            for exe, main_c in (("probe_c_bin", "probe.c"), ("probe_h_bin", "probe_main.c"),
                                ("probe_cont_bin", "probe_cont.c"), ("probe_macro_bin", "probe_macro.c"),
                                ("probe_hex_bin", "probe_hex.c"),
                                ("probe_str_bin", "probe_str.c"), ("probe_strcat_bin", "probe_strcat.c"),
                                ("probe_strdigraph_bin", "probe_strdigraph.c"),
                                ("probe_strpaste_bin", "probe_strpaste.c"),
                                ("probe_comment_bin", "probe_comment_str.c"),
                                ("probe_nested_bin", "probe_nested.c"),
                                ("probe_funlike_bin", "probe_funlike.c"),
                                ("probe_funlike_arg_bin", "probe_funlike_arg.c"),
                                ("probe_variadic_bin", "probe_variadic.c")):
                exe_path = os.path.join(cdir, exe)
                r = subprocess.run([gcc, "-std=c11", "-O2", "-I", cdir,
                                    os.path.join(cdir, main_c), "-o", exe_path],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                out = subprocess.run([exe_path], capture_output=True, text=True)
                self.assertEqual(out.stdout.strip().splitlines()[0], "PROVED", exe)

        # Same-function injection (concat form) inside the authorized
        # synthesize_program_cegis must be a NEW unexpected site.
        shutil.copy(os.path.join(REPO_ROOT, "axiomc", "synth.py"),
                    os.path.join(tmp_root, "axiomc", "synth.py"))
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), encoding="utf-8") as fh:
            src = fh.read()
        marker = "    from .static_analyzer import analyze_program_static as _analyze\n"
        assert marker in src
        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "w", encoding="utf-8") as fh:
            fh.write(src.replace(marker, marker + "    _unauthorized = 'SYNTHESIZED_' + 'PRO' + 'VED'\n", 1))
        found2 = self._collect_proved_sites(tmp_root)
        unexpected = found2 - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(
            any(s[0] == "axiomc/synth.py" and s[1] == "synthesize_program_cegis"
                and s[2] == "SYNTHESIZED_PROVED" for s in unexpected),
            f"same-function concat injection not detected: {sorted(unexpected)[:5]}")

    def test_central_factory_gates_formal_births(self):
        # R8 proveniência (BF26-R7-01): fabrication via every PUBLIC path
        # is REJECTED. There is no public mint; SmtEvidence cannot be
        # constructed directly; formal factories and derived births take
        # minted evidence only — never a bare enum, string, bool, count
        # or engine label. Deliberate in-process forgery that reads the
        # private token (object.__new__ + token theft, pickle,
        # monkeypatch) is the declared residual of the registered
        # threat model and is not what this test claims to stop; the
        # token-missing forged instance below still fails closed.
        import axiomc.tiers as _tiers
        import axiomc.smt_verifier as _sv
        self.assertIs(_sv.ACCEPTED_VERDICTS, _tiers.ACCEPTED_VERDICTS)
        self.assertFalse(hasattr(_tiers, "attest_smt_proof"),
                         "public mint attest_smt_proof must not exist")
        for _public_factory in ("_formal_verdict", "_formal_equiv_verdict", "_derived_formal_status"):
            self.assertNotIn(_public_factory, getattr(_tiers, "__all__", []))
        for _public_factory in ("formal_verdict", "formal_equiv_verdict", "derived_formal_status"):
            self.assertFalse(hasattr(_tiers, _public_factory), f"{_public_factory} must not be public")
        with self.assertRaises(TypeError):
            _tiers.SmtEvidence("no-solver", 9)
        with self.assertRaises(TypeError):
            _tiers.SmtEvidence(engine="x", obligations=1, proof_kind="node", subject_digest="x", _token=object())
        _forged = object.__new__(_tiers.SmtEvidence)
        object.__setattr__(_forged, "engine", "x")
        object.__setattr__(_forged, "obligations", 9)
        for _bad in (None, "PROVED", _tiers.VerdictStatus.PROVED, 1, True, _forged):
            with self.assertRaises((TypeError, ValueError)):
                _tiers._formal_verdict(_bad, expected_subject="test-subject")
            with self.assertRaises((TypeError, ValueError)):
                _tiers._formal_equiv_verdict(_bad, expected_subject="test-equivalence")
        for _bad_base in ("PROVED", _tiers.VerdictStatus.PROVED, True, 3, "z3", None, _forged):
            with self.assertRaises((TypeError, ValueError)):
                _tiers._derived_formal_status(_tiers.VerdictStatus.APPLIED_PROVED, _bad_base, expected_kind="node", expected_subject="test-subject")
        # Positive provenance only through a real solver execution:
        from axiomc.lexer_parser import parse_l1 as _parse_l1
        from axiomc.smt_verifier import verify_node_smt as _verify_node_smt
        _prog = _parse_l1(SMT_OK)
        _res = _verify_node_smt(_prog.nodes[0], types_by_name={t.name: t for t in _prog.types})
        self.assertEqual(_res.status, _tiers.VerdictStatus.PROVED)
        _ev = _tiers.require_smt_evidence(_res.evidence)
        self.assertEqual(_tiers._formal_verdict(_ev, expected_subject=_res.node_hash), _tiers.VerdictStatus.PROVED)
        self.assertEqual(_ev.proof_kind, "node")
        self.assertEqual(_ev.subject_digest, _res.node_hash)
        with self.assertRaises(ValueError):
            _tiers._formal_equiv_verdict(_ev, expected_subject="unrelated-pair")
        with self.assertRaises(ValueError):
            _tiers._derived_formal_status(
                _tiers.VerdictStatus.APPLIED_PROVED, _ev,
                expected_kind="equivalence", expected_subject="unrelated-pair")
        with self.assertRaises(TypeError):
            _tiers._derived_formal_status(
                "PROVED", _ev, expected_kind="node", expected_subject=_res.node_hash)

    def test_applied_status_none_is_neutral(self):
        # BF26-R7-03: absence of a verification result is neutral, never
        # the maximal formal claim. Helper + consumer path observed.
        from axiomc.tiers import VerdictStatus as _VS
        from axiomc.graph_workspace import AxiomGraphWorkspace as _WS
        self.assertEqual(_WS._applied_status(None), _VS.APPLIED_VALIDATED)
        self.assertNotEqual(_WS._applied_status(None), _VS.APPLIED_PROVED)
        # Consumer: upserting a non-node declaration (no SMT proof of its
        # own) publishes the neutral status, and a runtime node re-upsert
        # never surfaces APPLIED_PROVED through the helper fallback.
        _mgr_path = os.path.join(self.tmp, "ws_applied")
        os.makedirs(_mgr_path, exist_ok=True)
        _ws = _WS("ws_applied_test", policy=None)
        _load = _ws.load_program(RUNTIME_OK)
        self.assertNotEqual(_load.get("status"), _VS.APPLIED_PROVED)
        self.assertNotEqual(_load.get("status"), _VS.OPEN_PROVED)

    def test_gbnf_tier_rule_matches_center(self):
        # BF26-R7-04: the GBNF tier production has a single generated
        # definition from DeclaredTier; both static grammar files and
        # the parser vocabulary must equal it exactly.
        from axiomc.gbnf_gen import tier_rule as _tier_rule
        from axiomc.tiers import DeclaredTier as _DT
        from axiomc.lexer_parser import VALID_TIERS as _VT
        from axiomc.ir import _L0V2_TIERS as _L0T
        _expected = _tier_rule()
        for _rel in ("spec/axiom0_v0.1.gbnf", "axiomc/data/axiom0_v0.1.gbnf"):
            with open(os.path.join(REPO_ROOT, _rel), encoding="utf-8") as _fh:
                _lines = [ln.rstrip("\n") for ln in _fh if ln.startswith("tier ::=")]
            self.assertEqual(_lines, [_expected], _rel)
        self.assertEqual(set(_VT), set(_DT))
        self.assertEqual(set(_L0T), set(_DT))
        self.assertEqual([str(_t) for _t in _DT],
                         ["SMT_PROVED", "FUZZ_BOUNDED", "FUZZ_100K", "RUNTIME_CHECKED"])


    def test_phase5_nested_docs_build_not_excluded(self):
        # BF26-02 counterproof: a nested .docs-build must NOT hide markers;
        # the root staging dir remains excluded.
        import tests.test_phase5_packaging_suite as p5_mod
        orig_root = p5_mod.REPO_ROOT
        try:
            # nested marker must be DETECTED (test_03 raises)
            nested_root = os.path.join(self.tmp, "p5nested", "axiomc", ".docs-build")
            os.makedirs(nested_root)
            with open(os.path.join(nested_root, "hidden.md"), "w", encoding="utf-8") as fh:
                fh.write("Rascu" + "nho\n")
            p5_mod.REPO_ROOT = os.path.join(self.tmp, "p5nested")
            case = p5_mod.TestAxiomPhase5Packaging("test_03_oss_governance_and_100pct_english_audit")
            with self.assertRaises(AssertionError):
                case.test_03_oss_governance_and_100pct_english_audit()
            # root staging excluded: same marker under root .docs-build passes
            root_root = os.path.join(self.tmp, "p5root")
            os.makedirs(os.path.join(root_root, ".docs-build"))
            with open(os.path.join(root_root, ".docs-build", "mkdocs.yml"), "w", encoding="utf-8") as fh:
                fh.write("x: Rascu" + "nho\n")
            with open(os.path.join(root_root, "ok.py"), "w", encoding="utf-8") as fh:
                fh.write("x = 1\n")
            p5_mod.REPO_ROOT = root_root
            case2 = p5_mod.TestAxiomPhase5Packaging("test_03_oss_governance_and_100pct_english_audit")
            case2.test_03_oss_governance_and_100pct_english_audit()
        finally:
            p5_mod.REPO_ROOT = orig_root


    # ---- Guard F-02 on five surfaces -------------------------------------
    def test_guard_no_property_api_and_cli(self):
        res = verify_program_smt(parse_l1(FUZZ_NOPROP))
        self.assertEqual(res[0].status, "NO_OUTPUT_PROPERTY")
        self.assertEqual(res[0].properties_checked, 0)
        self.assertFalse(res[0].status in ("FUZZ_BOUNDED_5K_OK", "PROVED"))
        pos = verify_program_smt(parse_l1(FUZZ_PROP))[0]
        self.assertEqual(pos.status, "FUZZ_BOUNDED_5K_OK")
        self.assertGreater(pos.properties_checked, 0)
        self.assertGreaterEqual(pos.samples_checked, 1000)

        src_path = os.path.join(self.tmp, "fuzz.ax")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(FUZZ_NOPROP)
        r = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", src_path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertNotEqual(r.returncode, 0)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "PARTIAL_REJECTED")
        self.assertIn("NO_OUTPUT_PROPERTY", cj["delta"] or "")

    def test_guard_no_property_mcp_graph_registry(self):
        out = self._check(FUZZ_NOPROP)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        self.assertEqual(out["capsules"][0]["status"], "NO_OUTPUT_PROPERTY")

        opened = self._call("axiom_graph_open", {"source": FUZZ_NOPROP})
        self.assertEqual(opened["status"], "OPEN_WITH_ERRORS")

        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(FUZZ_NOPROP)
        # positive control publishes
        meta, _ = reg.publish(FUZZ_PROP)
        self.assertEqual(meta.publish_status, "PUBLISHED_FUZZ_BOUNDED")

    # ---- Batch precedence (V2-01) -----------------------------------------
    def test_batch_smt_plus_fuzz_noprop_is_partial_rejected(self):
        mixed = SMT_OK + FUZZ_NOPROP.split("\n", 1)[1]
        out = self._check(mixed)
        self.assertEqual(out["status"], "PARTIAL_REJECTED")
        by_target = {c["target"]: c["status"] for c in out["capsules"]}
        self.assertEqual(by_target["#s"], "PROVED")
        self.assertEqual(by_target["#n"], "NO_OUTPUT_PROPERTY")
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "regmix"), policy=None)
        with self.assertRaises(RegistryVerificationError):
            reg.publish(mixed)

    def test_batch_smt_plus_unknown_timeout_is_inconclusive(self):
        import axiomc.mcp_server as mcp_mod
        from types import SimpleNamespace

        def fake_verify(prog):
            res = []
            for n in prog.nodes:
                base = dict(node_name=n.name, node_hash="#h3_x", engine="Z3-QF_BV",
                            proof_tier="SMT_PROVED", obligations_checked=1, tests_passed=0,
                            properties_checked=1, properties_instrumented=1, samples_checked=0,
                            smtlib2_script="(assert true)")
                if n.name == "#n":
                    res.append(SimpleNamespace(status="UNKNOWN_TIMEOUT", delta_report="!AXIOM-DELTA timeout", **base))
                else:
                    res.append(SimpleNamespace(status="PROVED", delta_report=None, **base))
            return res
        orig = mcp_mod.verify_program_smt
        mcp_mod.verify_program_smt = fake_verify
        try:
            srv2 = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_to"), policy=None)
            mixed = SMT_OK + FUZZ_NOPROP.split("\n", 1)[1]
            out = self._check(mixed, srv=srv2)
        finally:
            mcp_mod.verify_program_smt = orig
        self.assertEqual(out["status"], "INCONCLUSIVE_PARTIAL")
        self.assertEqual({c["target"]: c["status"] for c in out["capsules"]}["#n"], "UNKNOWN_TIMEOUT")

    # ---- Aggregates (V2-01/V2-03) -----------------------------------------
    def test_homogeneous_and_mixed_aggregates(self):
        rt = self._check(RUNTIME_OK)
        self.assertEqual(rt["status"], "RUNTIME_GUARDED")
        self.assertEqual(rt["assurance_kind"], "runtime_check")
        self.assertEqual(rt["capsules"][0]["properties_checked"], 0)
        self.assertEqual(rt["capsules"][0]["properties_instrumented"], 1)

        fz = self._check(FUZZ_PROP)
        self.assertEqual(fz["status"], "VERIFIED_FUZZ_BOUNDED")
        self.assertEqual(fz["assurance_kind"], "bounded_sampling")
        self.assertGreater(fz["capsules"][0]["properties_checked"], 0)
        self.assertGreaterEqual(fz["capsules"][0]["samples_checked"], 1000)

        smt = self._check(SMT_OK)
        self.assertEqual(smt["status"], "PROVED")
        self.assertEqual(smt["assurance_kind"], "formal")

        mixed = SMT_OK + RUNTIME_OK.split("\n", 1)[1]
        mx = self._check(mixed)
        self.assertEqual(mx["status"], "VERIFIED_MIXED_TIERS")
        self.assertEqual(mx["assurance_kind"], "mixed")

    def test_runtime_run_observed_upgrades_to_verified(self):
        chk = self._check(RUNTIME_OK)
        self.assertEqual(chk["status"], "RUNTIME_GUARDED")
        run = self._call("axiom_run", {"source": RUNTIME_OK, "int_args": [5]})
        self.assertEqual(run["verification_status"], "VERIFIED_RUNTIME_CHECKED")
        self.assertGreater(run["properties_checked"], 0)
        self.assertEqual(run["assurance_kind"], "runtime_check")

    # ---- proofs[] validity (V2-02) ----------------------------------------
    def test_proofs_encode_obligation_and_reexecute(self):
        out = self._check(SMT_OK)
        self.assertEqual(out["status"], "PROVED")
        self.assertEqual(len(out["proofs"]), 1)
        entry = out["proofs"][0]
        smt2 = entry["smt2"]
        self.assertIn("(assert", smt2)
        self.assertEqual(entry["smt2_sha256"], hashlib.sha256(smt2.encode()).hexdigest())
        import z3
        parsed = z3.parse_smt2_string(smt2)
        solver = z3.Solver()
        solver.add(parsed)
        # Script = PRE + negated POST from the proof: must be UNSAT
        # (i.e. no counterexample), which is what an auditor re-executes.
        self.assertEqual(solver.check(), z3.unsat)

    def test_proofs_exclude_non_smt_tiers(self):
        out = self._check(RUNTIME_OK)
        self.assertEqual(out["proofs"], [])
        arts = out.get("verification_artifacts") or []
        for a in arts:
            self.assertFalse(a["proved"])
            self.assertEqual(a["kind"], "obligation_script_unproved")

    # ---- Build tools separation -------------------------------------------
    def test_build_wasm_declares_verification_separately(self):
        out = self._call("axiom_build_wasm", {"source": RUNTIME_FALSE})
        self.assertEqual(out["status"], "BUILT")
        self.assertEqual(out["verification_status"], "RUNTIME_GUARDED")
        self.assertEqual(out["assurance_kind"], "runtime_check")
        bad = self._call("axiom_build_wasm", {"source": _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")})
        self.assertNotEqual(bad.get("status"), "BUILT")

    # ---- Graph commit explicit assurance -----------------------------------
    def test_graph_commit_runtime_false_explicit_assurance(self):
        root = os.path.join(self.tmp, "wsroot")
        os.makedirs(os.path.join(root, "sub"))
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_g"), workspace_root=root, policy=None)
        opened = self._call("axiom_graph_open", {"source": RUNTIME_FALSE}, srv=srv)
        self.assertEqual(opened["status"], "OPEN_RUNTIME_GUARDED")
        committed = self._call("axiom_graph_commit",
                               {"workspace_id": opened["workspace_id"], "out_ax_path": "sub/out.ax"}, srv=srv)
        self.assertEqual(committed["status"], "COMMITTED")
        self.assertIn("runtime_check", committed["assurances_present"])
        self.assertEqual(committed["aggregate_status"], "RUNTIME_GUARDED")
        self.assertTrue(os.path.exists(os.path.join(root, "sub", "out.ax")))
        tools = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
        desc = next(t["description"] for t in tools if t["name"] == "axiom_graph_commit")
        self.assertNotIn("100% proved", desc)

    # ---- Synth honest label -------------------------------------------------
    def test_synth_static_only_without_smt_proof(self):
        false_post = _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")
        sr = synthesize_program_cegis(false_post, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_STATIC_ONLY")
        self.assertNotIn("PROVED", sr.status.replace("STATIC_ONLY", ""))

    def test_synth_cegis_with_holes_still_proved(self):
        cegis_src = (
            "!AXIOM v0.1 @verified\n@node #cegis_t\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n"
            "  BUDGET: [Latency<=2ms]\n  SPEC:\n    PRE: x >= 0 AND x <= 100\n"
            "    POST: OUT >= 10 AND OUT <= 510\n    TEST: [0] => 10\n    TEST: [4] => 30\n  BODY:\n"
            "    %0 = MUL [x, ?c_scale]\n    %1 = ADD [%0, ?c_bias]\n    RET %1\n")
        sr = synthesize_program_cegis(cegis_src, policy=operator_policy())
        self.assertEqual(sr.status, "SYNTHESIZED_PROVED")
        self.assertEqual(sr.bindings, {"?c_scale": 5, "?c_bias": 10})

    # ---- Equivalence rename --------------------------------------------------
    def test_equiv_fuzz_renamed_and_smt_kept(self):
        def pair(tier):
            tier_line = f"  TIER: {tier}\n" if tier else ""
            return ("!AXIOM v0.1 @core\n"
                    "@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n    POST: OUT >= -1000 AND OUT <= 1000\n    TEST: [1] => 1\n  BODY:\n    %0 = VAL x\n    RET %0\n"
                    "@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n    POST: OUT >= -1000 AND OUT <= 1000\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        er_f = verify_equivalence(parse_l1(pair("FUZZ_BOUNDED")), "#a", "#b")
        self.assertEqual(er_f.status, "EQUIV_FUZZ_BOUNDED")
        self.assertGreater(er_f.samples_checked, 0)
        er_s = verify_equivalence(parse_l1(pair(None)), "#a", "#b")
        self.assertEqual(er_s.status, "EQUIV_PROVED")
        out = self._call("axiom_equiv", {"source": pair("FUZZ_BOUNDED"), "node_a": "#a", "node_b": "#b"})
        self.assertEqual(out["status"], "EQUIV_FUZZ_BOUNDED")

    # ---- Registry publish_status + legacy compatibility ----------------------
    def test_registry_publish_status_and_legacy_field(self):
        reg = AxiomMerkleRegistry(os.path.join(self.tmp, "reg"), policy=None)
        cases = [
            (SMT_OK, "PUBLISHED_SMT_PROVED", "formal"),
            (FUZZ_PROP, "PUBLISHED_FUZZ_BOUNDED", "bounded_sampling"),
            (RUNTIME_OK, "PUBLISHED_RUNTIME_GUARDED", "runtime_check"),
            (RUNTIME_FALSE, "PUBLISHED_RUNTIME_GUARDED", "runtime_check"),
        ]
        for src, want_status, want_kind in cases:
            meta, cmetas = reg.publish(src)
            self.assertEqual(meta.publish_status, want_status)
            self.assertEqual(meta.assurance_kind, want_kind)
            self.assertTrue(cmetas[0].assurance_kind)
        # MCP surface: legacy status + qualified publish_status together;
        # legacy PUBLISHED means only "published", never "verified".
        out = self._call("axiom_pkg_publish", {"source": RUNTIME_OK, "registry_dir": os.path.join(self.tmp, "regmcp")})
        self.assertEqual(out["status"], "PUBLISHED")
        self.assertEqual(out["publish_status"], "PUBLISHED_RUNTIME_GUARDED")

    # ---- LSP tier diagnostic ---------------------------------------------------
    def test_lsp_informs_weak_tier(self):
        lsp = AxiomLSPServer(policy=None)
        diags = lsp._compute_diagnostics(RUNTIME_OK)
        self.assertEqual(len(diags), 1)
        self.assertEqual(diags[0]["severity"], 3)
        self.assertEqual(diags[0]["source"], "axiom-tier")
        self.assertIn("RUNTIME_CHECKED_ONLY", diags[0]["message"])
        self.assertIn("not an SMT proof", diags[0]["message"])
        fz = lsp._compute_diagnostics(FUZZ_NOPROP)
        self.assertTrue(any("FUZZ_NO_OUTPUT_PROPERTY" in (d["message"] or "") for d in fz))
        smt_diags = lsp._compute_diagnostics(SMT_OK)
        self.assertEqual(smt_diags, [])

    # ---- Swarm attempt records preserve real tier ------------------------------
    def test_swarm_attempt_record_preserves_weak_tier(self):
        from axiomc.net_swarm import AxiomDistributedSwarmClient, AxiomWorkerNodeServer, RemoteWorkerRoute
        from axiomc.swarm import CallableSwarmWorker

        def worker(hole, sl, delta, attempt):
            return "@fill #h BY W\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        arch = """!AXIOM v0.1 @core
?hole #h
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
@node #app
  IN: [x: Int64]
  OUT: Int64
  CAPS: []
  BUDGET: [Latency<=5ms]
  TIER: RUNTIME_CHECKED
  SPEC:
    PRE: x >= 0 AND x <= 1000000
    POST: OUT >= 0
  BODY:
    %0 = HOLE #h [x]
    RET %0
"""
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": CallableSwarmWorker("W", worker)},
                                    root_key=b"f26-swarm-key")
        host, port = srv.start()
        try:
            client = AxiomDistributedSwarmClient(
                architect_did="did:arch", root_key=b"f26-swarm-key",
                routes={"#h": RemoteWorkerRoute(host, port, "did:worker-1")},
                cache=self.cache)
            rep = client.execute_distributed(arch, compile_native=False)
            self.assertTrue(rep.all_holes_resolved)
            rec = rep.resolutions["#h"].attempts[0]
            self.assertEqual(rec.status, "RUNTIME_CHECKED_ONLY")
            self.assertEqual(rec.stage, "ALL_GATES_PASSED")
        finally:
            srv.stop()

    # ---- CLI aggregate ----------------------------------------------------------
    def test_cli_check_aggregate_runtime_guarded(self):
        src_path = os.path.join(self.tmp, "rt.ax")
        with open(src_path, "w", encoding="utf-8") as fh:
            fh.write(RUNTIME_OK)
        r = subprocess.run([sys.executable, "-m", "axiomc.cli", "check", src_path, "--json"],
                           capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cj = json.loads(r.stdout)
        self.assertEqual(cj["status"], "RUNTIME_GUARDED")
        self.assertEqual(cj["assurance_kind"], "runtime_check")


    # ---- BF26-02: swarm receipt carries the real architect guarantee ----
    def _swarm_arch_run(self, arch_src):
        from axiomc.net_swarm import AxiomDistributedSwarmClient, AxiomWorkerNodeServer, RemoteWorkerRoute
        from axiomc.swarm import CallableSwarmWorker

        def worker(hole, sl, delta, attempt):
            return "@fill #h BY W\n  BODY:\n    %0 = ADD [x, 1]\n    RET %0\n"
        srv = AxiomWorkerNodeServer("did:worker-1", {"#h": CallableSwarmWorker("W", worker)},
                                    root_key=b"f26r-swarm-key")
        host, port = srv.start()
        try:
            client = AxiomDistributedSwarmClient(
                architect_did="did:arch", root_key=b"f26r-swarm-key",
                routes={"#h": RemoteWorkerRoute(host, port, "did:worker-1")},
                cache=self.cache)
            return client.execute_distributed(arch_src, compile_native=False)
        finally:
            srv.stop()

    @staticmethod
    def _arch_src(app_tier_line, app_post="OUT >= 0"):
        return ("!AXIOM v0.1 @core\n"
                "?hole #h\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n"
                + app_tier_line +
                "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: OUT >= 0\n"
                "@node #app\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=5ms]\n"
                + app_tier_line +
                "  SPEC:\n    PRE: x >= 0 AND x <= 1000000\n    POST: " + app_post + "\n"
                "  BODY:\n    %0 = HOLE #h [x]\n    RET %0\n")

    def test_swarm_receipt_runtime_architect_no_proved(self):
        rep = self._swarm_arch_run(self._arch_src("  TIER: RUNTIME_CHECKED\n"))
        self.assertTrue(rep.all_holes_resolved)
        self.assertFalse(rep.architect_proved)
        self.assertEqual(rep.architect_status, "RUNTIME_GUARDED")
        self.assertNotIn("PROVED", rep.receipt_text)
        self.assertIn("ARCHITECT_SPEC: RUNTIME_GUARDED", rep.receipt_text)

    def test_swarm_receipt_fuzz_architect_no_proved(self):
        rep = self._swarm_arch_run(self._arch_src(
            "  TIER: FUZZ_BOUNDED\n", app_post="OUT >= -1000000 AND OUT <= 2000000"))
        self.assertTrue(rep.all_holes_resolved)
        self.assertFalse(rep.architect_proved)
        self.assertEqual(rep.architect_status, "VERIFIED_FUZZ_BOUNDED")
        self.assertNotIn("PROVED", rep.receipt_text)

    def test_swarm_receipt_smt_architect_keeps_proved_label(self):
        rep = self._swarm_arch_run(self._arch_src(""))
        self.assertTrue(rep.all_holes_resolved)
        self.assertTrue(rep.architect_proved)
        self.assertEqual(rep.architect_status, "PROVED")
        self.assertIn("PROVED_MODULAR_ASSUME_GUARANTEE", rep.receipt_text)

    # ---- BF26-03: non-node upsert is neutral, never formal -----------------
    def test_graph_upsert_non_node_neutral_status(self):
        from axiomc.graph_workspace import AxiomGraphWorkspace
        ws = AxiomGraphWorkspace("bf03", profile="@core", policy=None)
        opened = ws.load_program(SMT_OK)
        self.assertEqual(opened["status"], "OPEN_PROVED")
        r_type = ws.upsert("@type #Unrelated\n  BASE: Int64\n  RULE: self >= 0\n")
        self.assertEqual(r_type.status, "APPLIED_VALIDATED")
        self.assertEqual(r_type.assurance_kind, "")
        self.assertEqual(r_type.reverified_nodes, [])
        r_cap = ws.upsert("@type #Other\n  BASE: Int64\n  RULE: self <= 100\n")
        self.assertEqual(r_cap.status, "APPLIED_VALIDATED")
        self.assertEqual(r_cap.assurance_kind, "")

    def test_graph_upsert_non_node_reverifying_dependent_not_proved(self):
        from axiomc.graph_workspace import AxiomGraphWorkspace
        src = ("!AXIOM v0.1 @core\n@type #T\n  BASE: Int64\n  RULE: self >= 0\n"
               "@node #n\n  IN: [x: #T]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
               "  TIER: RUNTIME_CHECKED\n  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n"
               "  BODY:\n    %0 = VAL x\n    RET %0\n")
        ws = AxiomGraphWorkspace("bf03b", profile="@core", policy=None)
        opened = ws.load_program(src)
        self.assertEqual(opened["status"], "OPEN_RUNTIME_GUARDED")
        r = ws.upsert("@type #T\n  BASE: Int64\n  RULE: self >= -5\n")
        self.assertEqual(r.status, "APPLIED_VALIDATED")
        self.assertNotIn("PROVED", r.status)

    # ---- Pending branches (Luna matrix) --------------------------------------
    def test_exporter_empty_creates_no_false_proof(self):
        import axiomc.mcp_server as mcp_mod
        import axiomc.smt_verifier as smt_mod
        from types import SimpleNamespace
        orig_verify = mcp_mod.verify_program_smt
        orig_export = smt_mod.export_smtlib2
        from axiomc.lexer_parser import parse_l1 as _pl1_exp
        from axiomc.smt_verifier import verify_node_smt as _vns_exp
        _prog_exp = _pl1_exp(SMT_OK)
        _real_result = _vns_exp(_prog_exp.nodes[0], types_by_name={t.name: t for t in _prog_exp.types})
        _real_ev = _real_result.evidence
        fake = SimpleNamespace(status="PROVED", node_name="#s", node_hash=_real_result.node_hash,
                               proof_tier="SMT_PROVED", engine="Z3-QF_BV",
                               obligations_checked=1, tests_passed=0, delta_report=None,
                               properties_checked=1, properties_instrumented=1,
                               samples_checked=0, smtlib2_script="", evidence=_real_ev)
        mcp_mod.verify_program_smt = lambda prog: [fake]
        smt_mod.export_smtlib2 = lambda *a, **k: ""
        try:
            srv2 = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_exp"), policy=None)
            out = self._check(SMT_OK, srv=srv2)
        finally:
            mcp_mod.verify_program_smt = orig_verify
            smt_mod.export_smtlib2 = orig_export
        self.assertEqual(out["proofs"], [])
        for art in out.get("verification_artifacts") or []:
            self.assertFalse(art["proved"])

    def test_graph_commit_smt_false_refused_no_file(self):
        root = os.path.join(self.tmp, "wsroot2")
        os.makedirs(root)
        srv = AxiomMCPServer(cache_dir=os.path.join(self.tmp, "mcp_gc"), workspace_root=root, policy=None)
        false_src = _node(post="OUT >= 100", pre="x >= 0 AND x <= 10")
        opened = self._call("axiom_graph_open", {"source": false_src}, srv=srv)
        self.assertEqual(opened["status"], "OPEN_WITH_ERRORS")
        committed = self._call("axiom_graph_commit",
                               {"workspace_id": opened["workspace_id"], "out_ax_path": "out.ax"}, srv=srv)
        self.assertEqual(committed["status"], "REJECTED_UNPROVED")
        self.assertFalse(os.path.exists(os.path.join(root, "out.ax")))

    def test_equiv_fuzz_no_property_refused_api_and_mcp(self):
        def pair(tier_line, post_line):
            return ("!AXIOM v0.1 @core\n"
                    "@node #a\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n" + post_line + "  BODY:\n    %0 = VAL x\n    RET %0\n"
                    "@node #b\n  IN: [x: Int64]\n  OUT: Int64\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n" + tier_line +
                    "  SPEC:\n    PRE: x >= -1000 AND x <= 1000\n" + post_line + "  BODY:\n    %0 = VAL x\n    RET %0\n")
        src = pair("  TIER: FUZZ_BOUNDED\n", "")
        er = verify_equivalence(parse_l1(src), "#a", "#b")
        self.assertEqual(er.status, "REJECTED")
        out = self._call("axiom_equiv", {"source": src, "node_a": "#a", "node_b": "#b"})
        self.assertEqual(out["status"], "REJECTED")

    def test_equiv_runtime_nodes_smt_proved_documented(self):
        def _strip_hdr(s):
            return s.split("\n", 1)[1]
        src_eq = _node(name="#a", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000") + \
                 _strip_hdr(_node(name="#b", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000"))
        er = verify_equivalence(parse_l1(src_eq), "#a", "#b")
        self.assertEqual(er.status, "EQUIV_PROVED")
        self.assertEqual(er.engine, "Z3-QF_BV")
        src_ne = _node(name="#a", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000") + \
                 _strip_hdr(_node(name="#b", tier="RUNTIME_CHECKED", post="OUT >= -1000 AND OUT <= 1000", pre="x >= -1000 AND x <= 1000",
                       body="%0 = ADD [x, 1]"))
        er2 = verify_equivalence(parse_l1(src_ne), "#a", "#b")
        self.assertEqual(er2.status, "NOT_EQUIVALENT")
        self.assertIsNotNone(er2.witness)

    def test_properties_counted_set_declared(self):
        # Declared counted sets (Phase 26): SMT/fuzz evaluate
        # POST + INV + OUT type rules; runtime compiles only POST
        # predicates as assertions (instrumented), checked stays 0 pre-run.
        def typed_out(tier_line):
            return ("!AXIOM v0.1 @core\n@type #NonNeg\n  BASE: Int64\n  RULE: self >= 0\n"
                    "@node #n\n  IN: [x: Int64]\n  OUT: #NonNeg\n  CAPS: []\n  BUDGET: [Latency<=2ms]\n"
                    + tier_line +
                    "  SPEC:\n    PRE: x >= 0\n    POST: OUT >= 0\n  BODY:\n    %0 = VAL x\n    RET %0\n")
        r_smt = verify_program_smt(parse_l1(typed_out("")))[0]
        self.assertEqual(r_smt.status, "PROVED")
        self.assertEqual(r_smt.properties_checked, 2)  # POST + OUT type rule
        r_rt = verify_program_smt(parse_l1(typed_out("  TIER: RUNTIME_CHECKED\n")))[0]
        self.assertEqual(r_rt.status, "RUNTIME_CHECKED_ONLY")
        self.assertEqual(r_rt.properties_instrumented, 1)  # POST only, declared
        self.assertEqual(r_rt.properties_checked, 0)


    def test_builder_sitemap_lastmod_is_reproducible(self):
        # R15 gate fix (BF26-R14-VAL-01): MkDocs stamps every sitemap
        # <lastmod> with the build date, so the committed tree only
        # rebuilt byte-identically on the generation day. The builder
        # now normalizes lastmod to per-source git dates (HEAD date for
        # generated pages); lock the normalization directly.
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_ax_build_docs_sitemap", os.path.join(REPO_ROOT, "scripts", "build_documentacao.py"))
        _bmod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bmod)
        _path = os.path.join(self.tmp, "sitemap.xml")
        _prefix = "https://verticecyber.github.io/AXIOM-0/documentacao/"
        with open(_path, "w", encoding="utf-8") as fh:
            fh.write(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                '    <url>\n'
                f'         <loc>{_prefix}comece/status/</loc>\n'
                '         <lastmod>2099-01-01</lastmod>\n'
                '    </url>\n'
                '    <url>\n'
                f'         <loc>{_prefix}</loc>\n'
                '         <lastmod>2099-01-01</lastmod>\n'
                '    </url>\n'
                '</urlset>\n')
        _dates = {"REMEDIATION_STATUS_v0.9.0-alpha.md": "2026-12-16"}
        _bmod.normalize_sitemap_dates(
            _bmod.Path(_path), {"comece/status/": "REMEDIATION_STATUS_v0.9.0-alpha.md"},
            lambda src: _dates.get(src), "2026-12-17")
        with open(_path, encoding="utf-8") as fh:
            _out = fh.read()
        self.assertIn("<lastmod>2026-12-16</lastmod>", _out)
        self.assertIn("<lastmod>2026-12-17</lastmod>", _out)
        self.assertNotIn("2099-01-01", _out)


    def test_generated_docs_match_builder_output(self):
        # BF26-R4-02 gate: committed docs/documentacao/ must be byte-equal
        # to a fresh official-builder run (no hand-edited banner drift).
        # BF26-R5-PEER mandatory correction 3: the gate must never skip
        # silently — mkdocs ships in requirements.lock (hash-pinned) and
        # its absence FAILS here instead of passing unexecuted.
        import importlib.util as _ilu
        if _ilu.find_spec("mkdocs") is None:
            self.fail("mkdocs unavailable: generated-docs equality gate cannot execute "
                      "(install requirements.lock); refusing silent skip")
        out_dir = os.path.join(self.tmp, "docs_rebuild")
        staging = os.path.join(REPO_ROOT, ".docs-build")
        try:
            r = subprocess.run([sys.executable, "-B", "scripts/build_documentacao.py",
                                "--output", out_dir],
                               cwd=REPO_ROOT, capture_output=True, text=True, timeout=600)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])

            def _tree(root_dir):
                out = {}
                for dirpath, _dirs, files in os.walk(root_dir):
                    for fn in files:
                        full = os.path.join(dirpath, fn)
                        rel = os.path.relpath(full, root_dir)
                        with open(full, "rb") as fh:
                            out[rel] = hashlib.sha256(fh.read()).hexdigest()
                return out
            committed = _tree(os.path.join(REPO_ROOT, "docs", "documentacao"))
            rebuilt = _tree(out_dir)
            self.assertEqual(set(committed), set(rebuilt),
                             f"file sets differ: {sorted(set(committed) ^ set(rebuilt))[:5]}")
            differing = sorted(k for k in committed if committed[k] != rebuilt[k])
            self.assertEqual(differing, [], f"generated docs drift (first 5): {differing[:5]}")
        finally:
            shutil.rmtree(staging, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
