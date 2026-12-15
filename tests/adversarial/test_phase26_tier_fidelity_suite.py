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

    # ---- Recursive PROVED sweep by stable site (BF26-01 v3) -------------------
    @staticmethod
    def _collect_proved_sites(root):
        """Collect per-OCCURRENCE PROVED emission sites (BF26-R2-01).

        Key: (relpath, AST/C context, literal, ordinal). Python side uses
        a safe constant-folder with a CLOSED whitelist (BinOp +/%/*,
        subscript/slice, JoinedStr of constants, chr/ord/bytes/bytearray/
        str/int conversions, bytes.fromhex, str methods join/format/
        format_map/replace/translate/upper/lower/title/capitalize/
        casefold/swapcase/strip/lstrip/rstrip/removeprefix/removesuffix/
        split/rsplit/splitlines/partition/rpartition/zfill/center/ljust/
        rjust/encode/decode, int.to_bytes on a folded int, codecs
        encode/decode for rot13/utf-8/latin-1/ascii/unicode_escape/
        base64/hex, base64/binascii/zlib module functions on folded
        constants, re.sub on folded constants, map(chr, ...), getattr on
        folded values, eval of a constant string parsed and folded
        recursively — never executed). Language-semantics propagation is
        generic, not name-based: unpacking, walrus, augmented assignment,
        comprehensions over folded iterables, IfExp/BoolOp on folded
        tests, and bounded simulation of `for` over a folded iterable
        (and `while` whose test folds truthy) all bind folded values.

        BF26-R5-PEER-01 — option (a) complete (chosen over (b) typed
        centralization; justification in the corrective report): a
        string-shaped expression in a value-emitting position (return /
        assign / annassign / augassign / yield / expression statement
        subtree) whose data leaves are ALL closed constants (constants,
        env-bound names, module/callee roles) but which the whitelist
        does NOT fold registers a prohibition site
        `<UNFOLDED_CLOSED_STRING_EXPR:<kind>>` instead of guessing a
        value. A new transform name therefore fails the gate rather than
        escaping it. Legitimate occurrences require an allowlist entry
        with per-occurrence justification. Declared residuals: values
        composed from non-constant data (parameters, cross-call/cross-
        module composition, loop-carried state whose test does not fold,
        local-helper callees whose bodies are scanned separately).
        Non-foldable expressions whose constant fragments joined contain
        PROVED also register (fragment rule, takes precedence).

        C side: adjacent string-literal concatenation (whitespace/
        comments between literals), escape decoding (\\xHH, octal,
        standard, \\u/\\U), #define macro values and their usages,
        quoted #include resolution (direct and nested) so a macro
        defined in a header registers BOTH the definition site and each
        consumer use site, and conservative rejection of stringification
        (#param / digraph %:) in any #define body — BF26-R5-LUNA-01/02.
        Declared C residuals (unchanged): token pasting (##) that does
        not involve stringification, char-array composition, conditional
        or computed includes. Tier-name tokens ("SMT_PROVED") are exempt
        by design. All file handles are closed.
        """
        import ast as _ast
        sites = set()

        def _fold(node, env, depth=0):
            if depth > 14:
                return None
            if isinstance(node, _ast.Constant):
                if isinstance(node.value, (str, int, bytes)) and not isinstance(node.value, bool):
                    return node.value
                return None
            if isinstance(node, _ast.Name):
                return env.get(node.id)
            if isinstance(node, _ast.BinOp):
                left = _fold(node.left, env, depth + 1)
                right = _fold(node.right, env, depth + 1)
                if left is None or right is None:
                    return None
                try:
                    if isinstance(node.op, _ast.Add):
                        r = left + right
                    elif isinstance(node.op, _ast.Mod):
                        r = left % (tuple(right) if isinstance(right, list) else right)
                    elif isinstance(node.op, _ast.Mult):
                        if isinstance(left, (str, bytes)) and isinstance(right, int) and not isinstance(right, bool):
                            if right < 0 or len(left) * right > 10000:
                                return None
                            r = left * right
                        elif isinstance(right, (str, bytes)) and isinstance(left, int) and not isinstance(left, bool):
                            if left < 0 or len(right) * left > 10000:
                                return None
                            r = left * right
                        else:
                            return None
                    elif isinstance(node.op, _ast.Sub) and isinstance(left, int) and isinstance(right, int):
                        r = left - right
                    else:
                        return None
                except Exception:
                    return None
                if isinstance(r, (str, bytes)) and len(r) > 10000:
                    return None
                return r
            if isinstance(node, _ast.UnaryOp) and isinstance(node.op, (_ast.UAdd, _ast.USub)):
                v = _fold(node.operand, env, depth + 1)
                if isinstance(v, int) and not isinstance(v, bool):
                    return +v if isinstance(node.op, _ast.UAdd) else -v
                return None
            if isinstance(node, _ast.JoinedStr):
                parts = []
                for v in node.values:
                    if isinstance(v, _ast.Constant) and isinstance(v.value, str):
                        parts.append(v.value)
                    elif isinstance(v, _ast.FormattedValue):
                        fv = _fold(v.value, env, depth + 1)
                        if fv is None:
                            return None
                        if v.format_spec is not None:
                            spec = _fold(v.format_spec, env, depth + 1)
                            if not isinstance(spec, str):
                                return None
                            try:
                                parts.append(format(fv, spec))
                            except Exception:
                                return None
                        else:
                            parts.append(str(fv))
                    else:
                        return None
                return "".join(parts)
            if isinstance(node, (_ast.List, _ast.Tuple)):
                vals = [_fold(e, env, depth + 1) for e in node.elts]
                if any(x is None for x in vals):
                    return None
                return vals
            if isinstance(node, _ast.Dict):
                out = {}
                for k_node, v_node in zip(node.keys, node.values):
                    if k_node is None:
                        return None
                    k = _fold(k_node, env, depth + 1)
                    v = _fold(v_node, env, depth + 1)
                    if not isinstance(k, str) or v is None:
                        return None
                    out[k] = v
                return out
            if isinstance(node, _ast.NamedExpr):
                return _fold(node.value, env, depth + 1)
            if isinstance(node, _ast.IfExp):
                t = _fold(node.test, env, depth + 1)
                if t is None:
                    return None
                return _fold(node.body if t else node.orelse, env, depth + 1)
            if isinstance(node, _ast.BoolOp):
                vals = [_fold(v, env, depth + 1) for v in node.values]
                if any(v is None for v in vals):
                    return None
                r = vals[0]
                for v in vals[1:]:
                    r = (r and v) if isinstance(node.op, _ast.And) else (r or v)
                return r
            if isinstance(node, (_ast.ListComp, _ast.SetComp, _ast.GeneratorExp, _ast.DictComp)):
                if len(node.generators) != 1:
                    return None
                gen = node.generators[0]
                iterable = _fold(gen.iter, env, depth + 1)
                if not isinstance(iterable, (list, tuple, str, bytes)):
                    return None
                if len(iterable) > 10000:
                    return None
                pair_out = []
                for item in iterable:
                    env2 = dict(env)
                    if isinstance(gen.target, _ast.Name):
                        env2[gen.target.id] = item
                    elif isinstance(gen.target, (_ast.Tuple, _ast.List)):
                        if not isinstance(item, (list, tuple)) or len(item) != len(gen.target.elts):
                            return None
                        for t_node, t_val in zip(gen.target.elts, item):
                            if not isinstance(t_node, _ast.Name):
                                return None
                            env2[t_node.id] = t_val
                    else:
                        return None
                    skip = False
                    for cond in gen.ifs:
                        cv = _fold(cond, env2, depth + 1)
                        if cv is None:
                            return None
                        if not cv:
                            skip = True
                            break
                    if skip:
                        continue
                    if isinstance(node, _ast.DictComp):
                        kk = _fold(node.key, env2, depth + 1)
                        vv = _fold(node.value, env2, depth + 1)
                        if kk is None or vv is None:
                            return None
                        pair_out.append((kk, vv))
                    else:
                        ev = _fold(node.elt, env2, depth + 1)
                        if ev is None:
                            return None
                        pair_out.append(ev)
                if isinstance(node, _ast.DictComp):
                    return dict(pair_out)
                return pair_out
            if isinstance(node, _ast.Subscript):
                base = _fold(node.value, env, depth + 1)
                if base is None:
                    return None
                sl = node.slice
                try:
                    if isinstance(sl, _ast.Slice):
                        lo = _fold(sl.lower, env, depth + 1) if sl.lower else None
                        hi = _fold(sl.upper, env, depth + 1) if sl.upper else None
                        st = _fold(sl.step, env, depth + 1) if sl.step else None
                        if any(x is not None and (not isinstance(x, int) or isinstance(x, bool)) for x in (lo, hi, st)):
                            return None
                        return base[slice(lo, hi, st)]
                    idx = _fold(sl, env, depth + 1)
                    if isinstance(idx, int) and not isinstance(idx, bool):
                        return base[idx]
                except Exception:
                    return None
                return None
            if isinstance(node, _ast.Call):
                return _fold_call(node, env, depth)
            return None

        def _fold_call(node, env, depth=0):
            func = node.func
            if isinstance(func, _ast.Name):
                fname = func.id
                if fname == "chr" and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0], env, depth + 1)
                    if isinstance(a, int) and not isinstance(a, bool):
                        try:
                            return chr(a)
                        except Exception:
                            return None
                    return None
                if fname == "ord" and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0], env, depth + 1)
                    return ord(a) if isinstance(a, str) and len(a) == 1 else None
                if fname in ("bytes", "bytearray") and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0], env, depth + 1)
                    if isinstance(a, list) and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 255 for x in a):
                        return bytes(a)
                    if isinstance(a, str):
                        return a.encode()
                    if isinstance(a, (bytes, bytearray)):
                        return bytes(a)
                    return None
                if fname == "str" and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0], env, depth + 1)
                    return str(a) if a is not None else None
                if fname == "map" and len(node.args) == 2 and isinstance(node.args[0], _ast.Name) and node.args[0].id == "chr":
                    seq = _fold(node.args[1], env, depth + 1)
                    if isinstance(seq, list) and all(isinstance(x, int) and not isinstance(x, bool) for x in seq):
                        try:
                            return [chr(x) for x in seq]
                        except Exception:
                            return None
                    return None
                if fname == "eval" and len(node.args) == 1 and not node.keywords:
                    a = _fold(node.args[0], env, depth + 1)
                    if isinstance(a, str) and len(a) <= 1000:
                        try:
                            expr_tree = _ast.parse(a, mode="eval")
                            return _fold(expr_tree.body, env, depth + 1)
                        except Exception:
                            return None
                    return None
                if fname == "getattr" and len(node.args) == 2 and not node.keywords:
                    obj = _fold(node.args[0], env, depth + 1)
                    name = _fold(node.args[1], env, depth + 1)
                    if obj is None or not isinstance(name, str):
                        return None
                    try:
                        return getattr(obj, name)
                    except Exception:
                        return None
                return None
            if isinstance(func, _ast.Attribute):
                attr = func.attr
                if isinstance(func.value, _ast.Name) and func.value.id in ("bytes", "bytearray") and attr == "fromhex" and len(node.args) == 1:
                    a = _fold(node.args[0], env, depth + 1)
                    if isinstance(a, str):
                        try:
                            return bytes.fromhex(a)
                        except Exception:
                            return None
                    return None
                if isinstance(func.value, _ast.Name) and func.value.id == "codecs" and attr in ("encode", "decode") and 1 <= len(node.args) <= 2:
                    data = _fold(node.args[0], env, depth + 1)
                    enc = _fold(node.args[1], env, depth + 1) if len(node.args) == 2 else "utf-8"
                    if data is None or not isinstance(enc, str) or enc not in ("rot13", "utf-8", "utf8", "latin-1", "ascii", "unicode_escape", "unicode-escape", "base64", "base64_codec", "hex", "hex_codec"):
                        return None
                    try:
                        import codecs as _codecs
                        out = _codecs.encode(data, enc) if attr == "encode" else _codecs.decode(data, enc)
                        if isinstance(out, (str, bytes)) and len(out) > 10000:
                            return None
                        return out.decode("utf-8", errors="ignore") if isinstance(out, bytes) else out
                    except Exception:
                        return None
                if isinstance(func.value, _ast.Name) and func.value.id in ("base64", "binascii", "zlib", "re") and len(node.args) == 1 and func.value.id != "re":
                    mod_name = func.value.id
                    a = _fold(node.args[0], env, depth + 1)
                    if a is None or (isinstance(a, (str, bytes)) and len(a) > 10000):
                        return None
                    try:
                        if mod_name == "base64" and attr in ("b64decode", "urlsafe_b64decode", "standard_b64decode", "decodebytes"):
                            import base64 as _b64
                            r = getattr(_b64, attr)(a.encode() if isinstance(a, str) else a)
                        elif mod_name == "base64" and attr in ("b64encode", "urlsafe_b64encode", "standard_b64encode", "encodebytes"):
                            import base64 as _b64
                            r = getattr(_b64, attr)(a.encode() if isinstance(a, str) else a)
                        elif mod_name == "binascii" and attr in ("unhexlify", "a2b_hex"):
                            import binascii as _ba
                            r = _ba.unhexlify(a)
                        elif mod_name == "binascii" and attr in ("hexlify", "b2a_hex"):
                            import binascii as _ba
                            r = _ba.hexlify(a.encode() if isinstance(a, str) else a)
                        elif mod_name == "binascii" and attr == "a2b_base64":
                            import binascii as _ba
                            r = _ba.a2b_base64(a.encode() if isinstance(a, str) else a)
                        elif mod_name == "zlib" and attr == "decompress":
                            import zlib as _zl
                            r = _zl.decompress(a.encode() if isinstance(a, str) else a)
                        elif mod_name == "zlib" and attr == "compress":
                            import zlib as _zl
                            r = _zl.compress(a.encode() if isinstance(a, str) else a)
                        else:
                            return None
                    except Exception:
                        return None
                    return r if isinstance(r, (str, bytes)) and len(r) <= 10000 else None
                if isinstance(func.value, _ast.Name) and func.value.id == "re" and attr == "sub" and len(node.args) == 3 and not node.keywords:
                    pat = _fold(node.args[0], env, depth + 1)
                    repl = _fold(node.args[1], env, depth + 1)
                    subj = _fold(node.args[2], env, depth + 1)
                    if not all(isinstance(x, str) for x in (pat, repl, subj)):
                        return None
                    if max(len(x) for x in (pat, repl, subj)) > 10000:
                        return None
                    try:
                        import re as _re
                        r = _re.sub(pat, repl, subj)
                    except Exception:
                        return None
                    return r if len(r) <= 10000 else None
                recv = _fold(func.value, env, depth + 1)
                if recv is None:
                    return None
                if isinstance(recv, int) and not isinstance(recv, bool) and attr == "to_bytes" and 1 <= len(node.args) <= 3:
                    targs = [_fold(a, env, depth + 1) for a in node.args]
                    if any(a is None for a in targs):
                        return None
                    try:
                        r = recv.to_bytes(*targs)
                    except Exception:
                        return None
                    return r if len(r) <= 10000 else None
                if isinstance(recv, dict) and attr == "get" and node.args:
                    k = _fold(node.args[0], env, depth + 1)
                    if k is None:
                        return None
                    try:
                        return recv.get(k, _fold(node.args[1], env, depth + 1) if len(node.args) > 1 else None)
                    except Exception:
                        return None
                allowed = {"join", "format", "format_map", "replace", "translate", "upper", "lower",
                           "title", "capitalize", "casefold", "swapcase", "strip", "lstrip", "rstrip",
                           "removeprefix", "removesuffix", "encode", "decode",
                           "split", "rsplit", "splitlines", "partition", "rpartition",
                           "zfill", "center", "ljust", "rjust", "hex"}
                if attr not in allowed:
                    return None
                args = [_fold(a, env, depth + 1) for a in node.args]
                if any(a is None for a in args):
                    return None
                kwargs = {}
                for kw in node.keywords:
                    if kw.arg is None:
                        return None
                    v = _fold(kw.value, env, depth + 1)
                    if v is None:
                        return None
                    kwargs[kw.arg] = v
                try:
                    r = getattr(recv, attr)(*args, **kwargs)
                except Exception:
                    return None
                if isinstance(r, (str, bytes)) and len(r) > 10000:
                    return None
                if isinstance(r, tuple) and all(isinstance(x, (str, bytes, int)) and not isinstance(x, bool) for x in r):
                    return r
                if isinstance(r, list) and all(isinstance(x, (str, bytes, int)) and not isinstance(x, bool) for x in r):
                    return r
                return r if isinstance(r, (str, bytes, int)) else None
            callee = _fold(func, env, depth + 1)
            if callable(callee):
                args = [_fold(a, env, depth + 1) for a in node.args]
                if any(a is None for a in args):
                    return None
                try:
                    r = callee(*args)
                except Exception:
                    return None
                return r if isinstance(r, (str, bytes, int)) else None
            return None

        def _scan_c(path, rel, counter, macro_table):
            with open(path, encoding="utf-8", errors="ignore") as fh:
                src = fh.read()
            # BF26-R4-01: C translation phase 2 (line splicing) happens
            # before tokenization, so normalize backslash-newline first.
            src = re.sub(r"\\\r?\n", " ", src)
            # macro definitions: #define NAME <adjacent literals>
            lit_re = re.compile(r'"((?:\\.|[^"\\])*)"')

            def _decode(inner):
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

            # BF26-R5-LUNA-02: resolve quoted #include (direct and
            # nested) so macros defined in headers seed this file's
            # table; consumer uses then register their own sites.
            # Declared residual: conditional/computed includes.
            def _collect_included(pth, seen):
                ap = os.path.abspath(pth)
                if ap in seen:
                    return {}
                seen.add(ap)
                try:
                    with open(pth, encoding="utf-8", errors="ignore") as fh:
                        s_txt = fh.read()
                except OSError:
                    return {}
                s_txt = re.sub(r"\\\r?\n", " ", s_txt)
                table = {}
                for im in re.finditer(r'(?m)^\s*#\s*include\s*"([^"]+)"', s_txt):
                    ip = os.path.normpath(os.path.join(os.path.dirname(pth), im.group(1)))
                    if os.path.isfile(ip):
                        table.update(_collect_included(ip, seen))
                for dm2 in re.finditer(r"(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+(.+)$", s_txt):
                    body2 = dm2.group(2).strip()
                    lits2 = lit_re.findall(body2)
                    if lits2:
                        table[dm2.group(1)] = "".join(_decode(x) for x in lits2)
                    elif re.fullmatch(r"[A-Za-z_]\w*", body2) and body2 in table:
                        table[dm2.group(1)] = table[body2]
                return table

            if not macro_table:
                macro_table.update(_collect_included(path, set()))
            # join line continuations for define parsing
            logical = src.replace("\\\n", " ")
            for dm in re.finditer(r"(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+(.+)$", logical):
                lits = lit_re.findall(dm.group(2))
                if lits:
                    macro_table[dm.group(1)] = "".join(_decode(x) for x in lits)
                elif re.fullmatch(r"[A-Za-z_]\w*", dm.group(2).strip()) and dm.group(2).strip() in macro_table:
                    macro_table[dm.group(1)] = macro_table[dm.group(2).strip()]
            # tokenize literals with positions; group adjacent (only
            # whitespace/comments between them) into one C string constant
            tokens = [(m.start(), m.end(), _decode(m.group(1))) for m in lit_re.finditer(src)]
            fn_ctx = "<module>"
            fn_at = []
            for lm in re.finditer(r"(?m)^(static\s+|inline\s+)*[\w\*]+\s+([A-Za-z_]\w*)\s*\([^)]*\)\s*\{", src):
                fn_at.append((lm.start(), "<c:" + lm.group(2) + ">"))

            def _ctx_at(pos):
                ctx = "<module>"
                for p0, name in fn_at:
                    if p0 <= pos:
                        ctx = name
                return ctx

            # BF26-R5-LUNA-01: stringification (#param or digraph %:)
            # in a #define body can materialize the reserved token
            # from identifier arguments; the collector does not expand
            # it, so the construction itself is conservatively
            # registered as a prohibited site. Pure token pasting (##)
            # without stringification remains a declared residual.
            for dm in re.finditer(r"(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]*(?:\([^)]*\))?[ \t]*(.+)$", logical):
                body = lit_re.sub('""', dm.group(2))
                body = re.sub(r"'(?:\\.|[^'\\])*'", "''", body)
                if re.search(r"(?<![:%])%:(?!%)", body) or re.search(r"(?<!#)#(?!#)\s*[A-Za-z_]", body):
                    ctx = _ctx_at(dm.start())
                    key = (rel, ctx, "<C_MACRO_STRINGIFY>")
                    ordinal = counter.get(key, 0)
                    counter[key] = ordinal + 1
                    sites.add((rel, ctx, "<C_MACRO_STRINGIFY>", ordinal))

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
                if "PROVED" in combined and combined != "SMT_PROVED":
                    ctx = _ctx_at(tokens[i][0])
                    key = (rel, ctx, combined)
                    ordinal = counter.get(key, 0)
                    counter[key] = ordinal + 1
                    sites.add((rel, ctx, combined, ordinal))
                i = j + 1
            # macro usages outside their definition lines
            define_lines = set()
            for dm in re.finditer(r"(?m)^\s*#\s*define\s+([A-Za-z_]\w*)", src):
                macro_table.setdefault(dm.group(1), "")
            for name, value in list(macro_table.items()):
                if "PROVED" not in value or value == "SMT_PROVED":
                    continue
                for um in re.finditer(r"(?<![\w#])" + re.escape(name) + r"(?![\w(])", src):
                    line_start = src.rfind("\n", 0, um.start()) + 1
                    if re.match(r"\s*#\s*define\b", src[line_start:um.start() + 8]):
                        continue
                    ctx = _ctx_at(um.start())
                    key = (rel, ctx, value)
                    ordinal = counter.get(key, 0)
                    counter[key] = ordinal + 1
                    sites.add((rel, ctx, value, ordinal))

        axiomc_root = os.path.join(root, "axiomc")
        for dirpath, dirs, files in os.walk(axiomc_root):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for fn in sorted(files):
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, root)
                if fn.endswith(".py"):
                    with open(path, encoding="utf-8", errors="ignore") as fh:
                        src = fh.read()
                    try:
                        tree = _ast.parse(src)
                    except SyntaxError:
                        continue
                    consts = []
                    imps = {}
                    local_defs = set()
                    for _nx in _ast.walk(tree):
                        if isinstance(_nx, _ast.Import):
                            for _a in _nx.names:
                                imps[_a.asname or _a.name.split(".")[0]] = _a.name.split(".")[0]
                        elif isinstance(_nx, _ast.ImportFrom):
                            for _a in _nx.names:
                                imps[_a.asname or _a.name] = ((_nx.module or ""), _nx.level)
                        elif isinstance(_nx, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
                            local_defs.add(_nx.name)

                    def _bind_target(target, value, env):
                        if isinstance(target, _ast.Name):
                            env[target.id] = value
                        elif isinstance(target, (_ast.Tuple, _ast.List)) and isinstance(value, (list, tuple)) and len(value) == len(target.elts):
                            for _t, _v in zip(target.elts, value):
                                _bind_target(_t, _v, env)

                    def _closed(n, env):
                        if isinstance(n, _ast.Constant):
                            return True
                        if isinstance(n, _ast.Name):
                            return isinstance(n.ctx, _ast.Store) or n.id in env
                        if isinstance(n, (_ast.Lambda, _ast.ListComp, _ast.SetComp, _ast.DictComp, _ast.GeneratorExp)):
                            return False
                        if isinstance(n, _ast.Call):
                            if not all(_closed(a, env) for a in n.args):
                                return False
                            if not all(_closed(k.value, env) for k in n.keywords):
                                return False
                            f = n.func
                            if isinstance(f, _ast.Name):
                                return True
                            if isinstance(f, _ast.Attribute):
                                r = f.value
                                if isinstance(r, _ast.Name) and r.id in imps and r.id not in env:
                                    return True
                                if isinstance(r, _ast.Attribute):
                                    root_n = r
                                    while isinstance(root_n, _ast.Attribute):
                                        root_n = root_n.value
                                    if isinstance(root_n, _ast.Name) and root_n.id in imps and root_n.id not in env:
                                        return True
                                return _closed(r, env)
                            return _closed(f, env)
                        if isinstance(n, _ast.Attribute):
                            if isinstance(n.value, _ast.Name) and n.value.id in imps and n.value.id not in env:
                                return True
                            return _closed(n.value, env)
                        for ch in _ast.iter_child_nodes(n):
                            if isinstance(ch, _ast.expr) and not _closed(ch, env):
                                return False
                            if isinstance(ch, _ast.keyword) and not _closed(ch.value, env):
                                return False
                            if isinstance(ch, _ast.comprehension):
                                return False
                        return True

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

                    _NONSTRING_BUILTINS = {"len", "bool", "isinstance", "type", "ord", "hash", "id", "abs",
                                            "min", "max", "sum", "any", "all", "print", "open", "getattr",
                                            "setattr", "hasattr", "iter", "next", "range", "enumerate", "zip",
                                            "sorted", "reversed", "round", "pow", "divmod", "filter", "map",
                                            "compile", "input", "vars", "dir", "super", "object"}
                    _STRINGISH_BUILTINS = {"str", "bytes", "bytearray", "repr", "format", "int", "eval"}

                    def _prohibited_marker(node, env):
                        if not _closed(node, env):
                            return None
                        if isinstance(node, _ast.BinOp):
                            if _has_str_const(node) or isinstance(_fold(node.left, env), (str, bytes)) or isinstance(_fold(node.right, env), (str, bytes)):
                                return "<UNFOLDED_CLOSED_STRING_EXPR:BinOp>"
                            return None
                        if isinstance(node, _ast.JoinedStr):
                            return "<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>"
                        if isinstance(node, _ast.Subscript):
                            if _has_str_const(node) or isinstance(_fold(node.value, env), (str, bytes)):
                                return "<UNFOLDED_CLOSED_STRING_EXPR:Subscript>"
                            return None
                        if isinstance(node, _ast.IfExp):
                            if _has_str_const(node.body) or _has_str_const(node.orelse):
                                return "<UNFOLDED_CLOSED_STRING_EXPR:IfExp>"
                            return None
                        if isinstance(node, _ast.Call):
                            if not _has_str_const(node) and not any(isinstance(_fold(a, env), (str, bytes)) for a in node.args):
                                return None
                            f = node.func
                            if isinstance(f, _ast.Attribute):
                                if f.attr == "compile" and isinstance(f.value, _ast.Name) and f.value.id == "re":
                                    return None
                                if f.attr == "__init__":
                                    return None
                                recv = f.value
                                recv_fold = _fold(recv, env)
                                if isinstance(recv_fold, (str, bytes, int)) and not isinstance(recv_fold, bool):
                                    return f"<UNFOLDED_CLOSED_STRING_EXPR:method:{f.attr}>"
                                if isinstance(recv_fold, (list, tuple, dict, set)):
                                    return None
                                if isinstance(recv, _ast.Name) and recv.id in imps and recv.id not in env:
                                    return f"<UNFOLDED_CLOSED_STRING_EXPR:module:{recv.id}.{f.attr}>"
                                if isinstance(recv, _ast.Attribute):
                                    dotted = _dotted(recv)
                                    if dotted:
                                        root_name = dotted.split(".")[0]
                                        if root_name in imps and root_name not in env:
                                            return f"<UNFOLDED_CLOSED_STRING_EXPR:module:{dotted}.{f.attr}>"
                                if _closed(recv, env):
                                    return f"<UNFOLDED_CLOSED_STRING_EXPR:method:{f.attr}>"
                                return None
                            if isinstance(f, _ast.Name):
                                nm = f.id
                                if nm in local_defs or nm in _NONSTRING_BUILTINS:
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

                    def _propagate(child, nctx, env):
                        if isinstance(child, _ast.Assign):
                            val = _fold(child.value, env)
                            if val is not None:
                                for _tgt in child.targets:
                                    _bind_target(_tgt, val, env)
                        elif isinstance(child, _ast.AnnAssign) and child.value is not None:
                            val = _fold(child.value, env)
                            if val is not None:
                                _bind_target(child.target, val, env)
                        elif isinstance(child, _ast.AugAssign) and isinstance(child.target, _ast.Name) and child.target.id in env:
                            rhs = _fold(child.value, env)
                            if rhs is not None:
                                cur = env[child.target.id]
                                newv = None
                                try:
                                    if isinstance(child.op, _ast.Add):
                                        newv = cur + rhs
                                    elif isinstance(child.op, _ast.Mult):
                                        if isinstance(cur, (str, bytes)) and isinstance(rhs, int) and not isinstance(rhs, bool) and 0 <= rhs and len(cur) * rhs <= 10000:
                                            newv = cur * rhs
                                        elif isinstance(rhs, (str, bytes)) and isinstance(cur, int) and not isinstance(cur, bool) and 0 <= cur and len(rhs) * cur <= 10000:
                                            newv = cur * rhs
                                    elif isinstance(child.op, _ast.Mod):
                                        newv = cur % (tuple(rhs) if isinstance(rhs, list) else rhs)
                                except Exception:
                                    newv = None
                                if isinstance(newv, (str, bytes)) and len(newv) > 10000:
                                    newv = None
                                if newv is not None:
                                    env[child.target.id] = newv
                                    if isinstance(newv, str) and "PROVED" in newv and newv != "SMT_PROVED":
                                        consts.append((child.lineno, child.col_offset, nctx, newv))
                        elif isinstance(child, _ast.NamedExpr) and isinstance(child.target, _ast.Name):
                            val = _fold(child.value, env)
                            if val is not None:
                                env[child.target.id] = val

                    def _visit_for(node_for, ctx, env, in_sink):
                        it = _fold(node_for.iter, env)
                        if not isinstance(it, (list, tuple, str, bytes)) or len(it) > 1000:
                            return False
                        if not isinstance(node_for.target, (_ast.Name, _ast.Tuple, _ast.List)):
                            return False
                        for _c in _ast.walk(node_for.iter):
                            if isinstance(_c, _ast.Constant) and isinstance(_c.value, str) and "PROVED" in _c.value and _c.value != "SMT_PROVED":
                                consts.append((_c.lineno, _c.col_offset, ctx, _c.value))
                        items = it if isinstance(it, (list, tuple)) else list(it)
                        for item in items:
                            _bind_target(node_for.target, item, env)
                            for stmt in node_for.body:
                                visit(stmt, ctx, env, in_sink, False)
                                _propagate(stmt, ctx, env)
                        for stmt in node_for.orelse:
                            visit(stmt, ctx, env, in_sink, False)
                            _propagate(stmt, ctx, env)
                        return True

                    def _visit_while(node_wh, ctx, env, in_sink):
                        t0 = _fold(node_wh.test, env)
                        if t0 is None or not t0:
                            return False
                        for _c in _ast.walk(node_wh.test):
                            if isinstance(_c, _ast.Constant) and isinstance(_c.value, str) and "PROVED" in _c.value and _c.value != "SMT_PROVED":
                                consts.append((_c.lineno, _c.col_offset, ctx, _c.value))
                        for _i in range(64):
                            tv = _fold(node_wh.test, env)
                            if tv is None or not tv:
                                break
                            for stmt in node_wh.body:
                                visit(stmt, ctx, env, in_sink, False)
                                _propagate(stmt, ctx, env)
                        for stmt in node_wh.orelse:
                            visit(stmt, ctx, env, in_sink, False)
                            _propagate(stmt, ctx, env)
                        return True

                    def visit(node, ctx, env, in_sink=False, prohib_done=False):
                        for child in _ast.iter_child_nodes(node):
                            nctx = ctx
                            if isinstance(child, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                                nctx = f"{ctx}.{child.name}" if ctx != "<module>" else child.name
                            elif isinstance(child, _ast.ClassDef):
                                nctx = f"{ctx}.{child.name}" if ctx != "<module>" else child.name
                            child_sink = in_sink or (isinstance(node, (_ast.Return, _ast.Assign, _ast.AnnAssign, _ast.AugAssign, _ast.Yield, _ast.YieldFrom, _ast.Expr)) and child is getattr(node, "value", None))
                            child_prohib_done = prohib_done
                            if isinstance(child, (_ast.BinOp, _ast.JoinedStr, _ast.Call, _ast.Subscript, _ast.IfExp)):
                                fv = _fold(child, env)
                                if isinstance(fv, str) and "PROVED" in fv and fv != "SMT_PROVED":
                                    consts.append((child.lineno, child.col_offset, nctx, fv))
                                elif fv is None:
                                    frags = [c.value for c in _ast.walk(child)
                                             if isinstance(c, _ast.Constant) and isinstance(c.value, str)]
                                    joined = "".join(frags)
                                    if "PROVED" in joined and not any("PROVED" in f for f in frags):
                                        consts.append((child.lineno, child.col_offset, nctx, joined))
                                    elif child_sink and not prohib_done:
                                        marker = _prohibited_marker(child, env)
                                        if marker is not None:
                                            consts.append((child.lineno, child.col_offset, nctx, marker))
                                            child_prohib_done = True
                            if isinstance(child, _ast.Constant) and isinstance(child.value, str):
                                v = child.value
                                if "PROVED" in v and v != "SMT_PROVED":
                                    consts.append((child.lineno, child.col_offset, nctx, v))
                            if isinstance(child, _ast.For) and _visit_for(child, nctx, env, child_sink):
                                pass
                            elif isinstance(child, _ast.While) and _visit_while(child, nctx, env, child_sink):
                                pass
                            else:
                                visit(child, nctx, env, child_sink, child_prohib_done)
                            _propagate(child, nctx, env)
                    visit(tree, "<module>", {})
                    counter = {}
                    for _ln, _col, ctx, v in sorted(set(consts)):
                        key = (rel, ctx, v)
                        ordinal = counter.get(key, 0)
                        counter[key] = ordinal + 1
                        sites.add((rel, ctx, v, ordinal))
                elif fn.endswith((".c", ".h", ".gbnf")):
                    _scan_c(path, rel, {}, {})
        for _extra_dir in ("native", "runtime"):
            extra = os.path.join(root, _extra_dir)
            if not os.path.isdir(extra):
                continue
            for fn in sorted(os.listdir(extra)):
                if fn.endswith((".c", ".h")):
                    _scan_c(os.path.join(extra, fn), f"{_extra_dir}/{fn}", {}, {})
        return sites


    _EXPECTED_PROVED_SITES = {
        ('axiomc/cli.py', 'main', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/cli.py', 'main', 'SYNTHESIZED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/data/axiom_native.c', '<c:ax_subset_gate>', "UNSUPPORTED_IN_NATIVE_SUBSET: proof tier '%s' on @node %s outside native subset (check requires SMT_PROVED)", 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', 'APPLIED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', 'APPLIED_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace._applied_status', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.commit', 'REJECTED_UNPROVED', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', 'OPEN_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.load_program', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'APPLIED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'APPLIED_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'EQUIV_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'EQUIV_PROVED', 2): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/graph_workspace.py', 'AxiomGraphWorkspace.upsert', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'reanchor_lens_edits', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'reanchor_lens_edits', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'reanchor_lens_edits', 'REANCHORED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/lens.py', 'render_lens', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'render_lens', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'render_lens', 'PROVED ✓', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/lens.py', 'render_node_lens', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/lens.py', 'render_node_lens', '[FORMALLY PROVED ✓]', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/lens.py', 'render_node_lens', '[REQUIRES RESYNTHESIS / UNPROVED ⚠]', 0): 'badge/comparison gated on SMT verdict at this site',
        ('axiomc/lsp_server.py', 'AxiomLSPServer._compute_diagnostics', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_build_aarch64', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_build_wasm', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_build_x86_64', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_check', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_check', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_emit_gpu', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_run_wasm', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/multi_theory.py', 'verify_tensor_intervals', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/net_swarm.py', 'AxiomDistributedSwarmClient.execute_distributed', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.publish', 'PUBLISHED_SMT_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/smt_verifier.py', '<module>', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', ' is not PROVED', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', ' is not PROVED', 1): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', "' under TIER: SMT_PROVED", 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', 'aggregate_verdict', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'output_property_clauses', 'POST + INV + OUT type-rule clauses (the evaluated output property).\n\n    Phase 26 counted-set declaration (per tier): SMT_PROVED and fuzz\n    evaluate exactly this set; RUNTIME_CHECKED compiles only POST\n    predicates as runtime assertions, so its properties_instrumented\n    counts POST clauses (properties_checked stays 0 until an observed\n    run evaluates them). MCP records mirror these fields verbatim.\n    ', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/smt_verifier.py', 'verify_equivalence', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/smt_verifier.py', 'verify_equivalence', "Equivalence = equality of outputs over PRE. Nodes declared\n    RUNTIME_CHECKED are still SMT-proved *for the equivalence relation*\n    (engine Z3-QF_BV ⇒ EQUIV_PROVED refers to that proof, not to the\n    nodes' declared tier); fuzz-tier nodes use bounded sampling\n    (⇒ EQUIV_FUZZ_BOUNDED). Documented per Phase 26 corrective round.", 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/smt_verifier.py', 'verify_node_smt', '!AXIOM-DELTA v0.2\nSTATUS:   REJECTED\nSTAGE:    MISSING_POST_SMT_PROVED (', 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/smt_verifier.py', 'verify_node_smt', ')\nVIOLATED: capsule has no POST obligation (and no OUT type rules) - PROVED requires a real postcondition', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/smt_verifier.py', 'verify_node_smt', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'verify_node_smt', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'verify_node_smt', 'PROVED', 2): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/smt_verifier.py', 'verify_program_smt', 'EQUIV_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/smt_verifier.py', 'verify_program_smt', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/swarm.py', 'SwarmOrchestrator.execute_swarm', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/swarm.py', 'format_swarm_receipt', 'ARCHITECT_SPEC: PROVED_MODULAR_ASSUME_GUARANTEE ✓', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/swarm.py', 'format_swarm_receipt', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/synth.py', 'synthesize_program_cegis', '!AXIOM-SYNTH-RECEIPT v0.1\nSTATUS:     SYNTHESIZED_PROVED ✓\nTARGET:     @node ', 0): 'documentation/error text describing the SMT gate (category iii)',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'PROVED', 0): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'PROVED', 1): 'SMT verdict literal - emitted/compared only on SMT-checked paths at this site',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'SYNTHESIZED_PROVED', 0): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('axiomc/synth.py', 'synthesize_program_cegis', 'SYNTHESIZED_PROVED', 1): 'emitted only when the gating SMT verdict/aggregate is formal',
        ('native/axiom_native.c', '<c:ax_subset_gate>', "UNSUPPORTED_IN_NATIVE_SUBSET: proof tier '%s' on @node %s outside native subset (check requires SMT_PROVED)", 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/cli.py', 'check_source', '<UNFOLDED_CLOSED_STRING_EXPR:module:json.dumps>', 0): 'prohibition marker (BF26-R5-PEER-01): json.dumps over a constant-built result dict; audited: serializes check output whose tier text comes from already-inventoried verdict literals',
        ('axiomc/codegen_wasm.py', 'generate_wasm_module', '<UNFOLDED_CLOSED_STRING_EXPR:module:hashlib.sha256>', 0): 'prohibition marker (BF26-R5-PEER-01): hashlib.sha256 over constant wasm header bytes; audited: digest computation, cannot be a tier status',
        ('axiomc/codegen_x86_64.py', '_build_elf64_image', '<UNFOLDED_CLOSED_STRING_EXPR:module:struct.pack>', 0): 'prohibition marker (BF26-R5-PEER-01): struct.pack of ELF header fields from constants; audited: binary layout packing',
        ('axiomc/codegen_x86_64.py', '_emit_print_outcome_helper', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): 'prohibition marker (BF26-R5-PEER-01): bytes concatenation with struct.pack of constants building x86-64 print-outcome machine code; audited: emits machine-code bytes, no status text',
        ('axiomc/codegen_x86_64.py', '_emit_print_outcome_helper', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 1): 'prohibition marker (BF26-R5-PEER-01): bytes concatenation with struct.pack of constants building x86-64 print-outcome machine code; audited: emits machine-code bytes, no status text',
        ('axiomc/codegen_x86_64.py', '_emit_print_outcome_helper', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 2): 'prohibition marker (BF26-R5-PEER-01): bytes concatenation with struct.pack of constants building x86-64 print-outcome machine code; audited: emits machine-code bytes, no status text',
        ('axiomc/codegen_x86_64.py', '_emit_print_outcome_helper', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 3): 'prohibition marker (BF26-R5-PEER-01): bytes concatenation with struct.pack of constants building x86-64 print-outcome machine code; audited: emits machine-code bytes, no status text',
        ('axiomc/experimental/codegen_aarch64.py', '_build_aarch64_elf64_image', '<UNFOLDED_CLOSED_STRING_EXPR:module:struct.pack>', 0): 'prohibition marker (BF26-R5-PEER-01): struct.pack of ELF header fields from constants; audited: binary layout packing',
        ('axiomc/experimental/codegen_gpu.py', 'emit_wgsl_kernel', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): 'prohibition marker (BF26-R5-PEER-01): target-conditional codegen string selection in emit_wgsl_kernel; audited: chooses shader emission form by target, not a verdict',
        ('axiomc/gbnf_gen.py', 'generate_scoped_gbnf', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'prohibition marker (BF26-R5-PEER-01): GBNF header comment f-strings interpolating profile/target/caps values; audited: grammar header text, no tier status',
        ('axiomc/gbnf_gen.py', 'generate_scoped_gbnf', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 1): 'prohibition marker (BF26-R5-PEER-01): GBNF header comment f-strings interpolating profile/target/caps values; audited: grammar header text, no tier status',
        ('axiomc/graph_workspace.py', 'GraphWorkspaceManager.open_workspace', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'prohibition marker (BF26-R5-PEER-01): workspace-id f-string (ws_ + uuid hex) in open_workspace; audited: identifier minting',
        ('axiomc/infer_bridge.py', 'LlamaCppBackend.infer', '<UNFOLDED_CLOSED_STRING_EXPR:method:get>', 0): 'prohibition marker (BF26-R5-PEER-01): body.get(<constant keys>).strip() extraction from externally supplied model-response JSON; audited: returns model output text (non-constant data), no tier construction from constants at this site',
        ('axiomc/infer_bridge.py', 'LlamaCppBackend.infer', '<UNFOLDED_CLOSED_STRING_EXPR:method:strip>', 0): 'prohibition marker (BF26-R5-PEER-01): body.get(<constant keys>).strip() extraction from externally supplied model-response JSON; audited: returns model output text (non-constant data), no tier construction from constants at this site',
        ('axiomc/infer_bridge.py', 'OllamaBackend.infer', '<UNFOLDED_CLOSED_STRING_EXPR:method:get>', 0): 'prohibition marker (BF26-R5-PEER-01): body.get(<constant keys>).strip() extraction from externally supplied model-response JSON; audited: returns model output text (non-constant data), no tier construction from constants at this site',
        ('axiomc/infer_bridge.py', 'OllamaBackend.infer', '<UNFOLDED_CLOSED_STRING_EXPR:method:strip>', 0): 'prohibition marker (BF26-R5-PEER-01): body.get(<constant keys>).strip() extraction from externally supplied model-response JSON; audited: returns model output text (non-constant data), no tier construction from constants at this site',
        ('axiomc/ir.py', '_body_dec', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'prohibition marker (BF26-R5-PEER-01): subscript over the binary L0v3 decoder buffer (struct.unpack_from(...)[0] / buf[pos] reads); audited: numeric/byte decoding of capsule input',
        ('axiomc/ir.py', '_canon_expr._canon_code', '<UNFOLDED_CLOSED_STRING_EXPR:module:re.sub>', 0): 'prohibition marker (BF26-R5-PEER-01): re.sub canonicalization with constant pattern/replacement over expression text; audited: rewrites SSA operand spelling',
        ('axiomc/ir.py', '_spec_dec', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'prohibition marker (BF26-R5-PEER-01): subscript over the binary L0v3 decoder buffer (struct.unpack_from(...)[0] / buf[pos] reads); audited: numeric/byte decoding of capsule input',
        ('axiomc/ir.py', '_spec_dec', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'prohibition marker (BF26-R5-PEER-01): subscript over the binary L0v3 decoder buffer (struct.unpack_from(...)[0] / buf[pos] reads); audited: numeric/byte decoding of capsule input',
        ('axiomc/ir.py', '_spec_dec', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 2): 'prohibition marker (BF26-R5-PEER-01): subscript over the binary L0v3 decoder buffer (struct.unpack_from(...)[0] / buf[pos] reads); audited: numeric/byte decoding of capsule input',
        ('axiomc/ir.py', '_spec_dec', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 3): 'prohibition marker (BF26-R5-PEER-01): subscript over the binary L0v3 decoder buffer (struct.unpack_from(...)[0] / buf[pos] reads); audited: numeric/byte decoding of capsule input',
        ('axiomc/ir.py', 'compute_program_hashes_v3._hash_node', '<UNFOLDED_CLOSED_STRING_EXPR:BinOp>', 0): "prohibition marker (BF26-R5-PEER-01): '#h3_' + sha256 hexdigest concatenation minting the program merkle id; audited: hash identifier construction",
        ('axiomc/lsp_server.py', 'AxiomLSPServer.serve_stdio', '<UNFOLDED_CLOSED_STRING_EXPR:call:int>', 0): "prohibition marker (BF26-R5-PEER-01): int(headers.get('content-length', '0')) LSP wire-header parse; audited: numeric length decoding",
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'prohibition marker (BF26-R5-PEER-01): os.environ.get(<constant env-var name>) operator configuration lookup; audited: reads operator-set environment, no tier text constructed',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 1): 'prohibition marker (BF26-R5-PEER-01): os.environ.get(<constant env-var name>) operator configuration lookup; audited: reads operator-set environment, no tier text constructed',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 2): 'prohibition marker (BF26-R5-PEER-01): os.environ.get(<constant env-var name>) operator configuration lookup; audited: reads operator-set environment, no tier text constructed',
        ('axiomc/mcp_server.py', 'AxiomMCPServer.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'prohibition marker (BF26-R5-PEER-01): os.path.join over constant path components; audited: filesystem path construction',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_check', '<UNFOLDED_CLOSED_STRING_EXPR:method:hexdigest>', 0): 'prohibition marker (BF26-R5-PEER-01): hashlib hexdigest over checked source text in _tool_check; audited: digest/memo computation over input',
        ('axiomc/mcp_server.py', 'AxiomMCPServer._tool_check', '<UNFOLDED_CLOSED_STRING_EXPR:method:hexdigest>', 1): 'prohibition marker (BF26-R5-PEER-01): hashlib hexdigest over checked source text in _tool_check; audited: digest/memo computation over input',
        ('axiomc/merkle_cache.py', 'AxiomMerkleCache.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'prohibition marker (BF26-R5-PEER-01): os.path.join over constant path components; audited: filesystem path construction',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv._check_qfbv', '<UNFOLDED_CLOSED_STRING_EXPR:module:z3.SolverFor>', 0): 'prohibition marker (BF26-R5-PEER-01): z3.SolverFor(<constant logic name>) construction; audited: returns a prover object, not a status string',
        ('axiomc/multi_theory.py', 'verify_systems_qfbv._check_qfbv', '<UNFOLDED_CLOSED_STRING_EXPR:module:z3.SolverFor>', 1): 'prohibition marker (BF26-R5-PEER-01): z3.SolverFor(<constant logic name>) construction; audited: returns a prover object, not a status string',
        ('axiomc/net_swarm.py', '<module>', '<UNFOLDED_CLOSED_STRING_EXPR:module:struct.Struct>', 0): 'prohibition marker (BF26-R5-PEER-01): struct.Struct(<constant frame format>) wire framing; audited: binary frame layout',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.environ.get>', 0): 'prohibition marker (BF26-R5-PEER-01): os.environ.get(<constant env-var name>) operator configuration lookup; audited: reads operator-set environment, no tier text constructed',
        ('axiomc/registry.py', 'AxiomMerkleRegistry.__init__', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.join>', 0): 'prohibition marker (BF26-R5-PEER-01): os.path.join over constant path components; audited: filesystem path construction',
        ('axiomc/resources.py', 'get_native_compiler_source_path', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.abspath>', 0): 'prohibition marker (BF26-R5-PEER-01): os.path.abspath(<constant repo-relative resource path>); audited: package resource location',
        ('axiomc/resources.py', 'get_runtime_header_path', '<UNFOLDED_CLOSED_STRING_EXPR:module:os.path.abspath>', 0): 'prohibition marker (BF26-R5-PEER-01): os.path.abspath(<constant repo-relative resource path>); audited: package resource location',
        ('axiomc/smt_verifier.py', '_CapsuleZ3Prover.check_sat', '<UNFOLDED_CLOSED_STRING_EXPR:module:z3.SolverFor>', 0): 'prohibition marker (BF26-R5-PEER-01): z3.SolverFor(<constant logic name>) construction; audited: returns a prover object, not a status string',
        ('axiomc/smt_verifier.py', '_check_sat_with_disjunctions', '<UNFOLDED_CLOSED_STRING_EXPR:module:z3.SolverFor>', 0): 'prohibition marker (BF26-R5-PEER-01): z3.SolverFor(<constant logic name>) construction; audited: returns a prover object, not a status string',
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', '<UNFOLDED_CLOSED_STRING_EXPR:IfExp>', 0): "prohibition marker (BF26-R5-PEER-01): conditional SMT variable renaming ('__AXR_' prefix) in _execute_qfbv_capsule; audited: prover expression spelling",
        ('axiomc/smt_verifier.py', '_execute_qfbv_capsule', "Unsupported opcode '>' under TIER: SMT_PROVED", 0): 'error/stage/tier-token text (category ii/iii), not an emitted success status',
        ('axiomc/static_analyzer.py', '_gate_z3_check_uncached', '<UNFOLDED_CLOSED_STRING_EXPR:module:z3.Real>', 0): 'prohibition marker (BF26-R5-PEER-01): z3.Real(<constant name>) variable declaration; audited: prover object creation',
        ('axiomc/static_analyzer.py', 'analyze_node_static', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'prohibition marker (BF26-R5-PEER-01): split-first-token subscript over type-annotation strings; audited: parses declared types, constructs no tier text',
        ('axiomc/static_analyzer.py', 'analyze_node_static', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'prohibition marker (BF26-R5-PEER-01): split-first-token subscript over type-annotation strings; audited: parses declared types, constructs no tier text',
        ('axiomc/ucan.py', 'mint_root_ucan', '<UNFOLDED_CLOSED_STRING_EXPR:JoinedStr>', 0): 'prohibition marker (BF26-R5-PEER-01): token-id f-string (ucan_ + uuid hex) in mint_root_ucan; audited: identifier minting',
        ('axiomc/wasm_vm.py', 'AxiomWasmVM._exec_func', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 0): 'prohibition marker (BF26-R5-PEER-01): subscript into interpreter operand/memory buffers (struct.unpack_from(...)[0] / instruction operand fetch); audited: numeric operand decoding',
        ('axiomc/wasm_vm.py', 'AxiomWasmVM._exec_func', '<UNFOLDED_CLOSED_STRING_EXPR:Subscript>', 1): 'prohibition marker (BF26-R5-PEER-01): subscript into interpreter operand/memory buffers (struct.unpack_from(...)[0] / instruction operand fetch); audited: numeric operand decoding',
    }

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
        # BF26-01: (1) new emission inside an already-authorized function
        # (same context, same literal) must be a NEW site and fail;
        # (2) new function in an authorized file must fail;
        # (3) new literal in an unauthorized file must fail.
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
        injected = [s for s in found if s[1] == "synthesize_program_cegis" and s[2] == "SYNTHESIZED_PROVED"]
        self.assertGreaterEqual(len(injected), 2)
        unexpected = found - set(self._EXPECTED_PROVED_SITES)
        self.assertTrue(unexpected, "same-function injection not detected")

        with open(os.path.join(tmp_root, "axiomc", "synth.py"), "a", encoding="utf-8") as fh:
            fh.write("\n\ndef unauthorized_status():\n    return 'SYNTHESIZED_PROVED'\n")
        found2 = self._collect_proved_sites(tmp_root)
        self.assertIn(("axiomc/synth.py", "unauthorized_status", "SYNTHESIZED_PROVED", 0), found2)

        os.makedirs(os.path.join(tmp_root, "axiomc", "experimental"), exist_ok=True)
        with open(os.path.join(tmp_root, "axiomc", "experimental", "newmod.py"), "w", encoding="utf-8") as fh:
            fh.write("X = 'PHASE26_NEW_PROVED_STATUS'\n")
        found3 = self._collect_proved_sites(tmp_root)
        self.assertIn(("axiomc/experimental/newmod.py", "<module>", "PHASE26_NEW_PROVED_STATUS", 0), found3)

    def test_sweep_dynamic_forms_detected(self):
        # BF26-R2-01 + BF26-R4-01 + BF26-R5-LUNA-01/02 + BF26-R5-PEER-01:
        # every constant composition form must register a site — Python
        # forms (incl. alias-module prohibition), same-function
        # injection, and C concatenation/continuation/headers/macros/
        # stringification/includes/UCN escapes (compiled).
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
'''
        form_names = ("via_concat", "via_join", "via_chr", "via_format", "via_fstring",
                      "via_bytes", "via_percent", "via_percent_tuple", "via_reverse",
                      "via_replace", "via_translate", "via_upper", "via_intermediate",
                      "via_rot13", "via_getattr", "via_fromhex", "via_bytearray",
                      "via_joinmapchr", "via_eval",
                      "via_b64", "via_unicode_escape", "via_unpack", "via_walrus",
                      "via_to_bytes", "via_splitjoin", "via_augassign", "via_comp",
                      "via_for", "via_alias_b64", "via_alias_zlib")
        ns = {}
        exec(mutant, ns)
        for name in form_names:
            self.assertEqual(ns[name](), "PROVED", name)
        with open(os.path.join(tmp_root, "axiomc", "experimental", "mutant2.py"), "w", encoding="utf-8") as fh:
            fh.write(mutant)
        found = self._collect_proved_sites(tmp_root)
        for name in form_names:
            self.assertTrue(
                any(s[1] == name and ("PROVED" in s[2] or s[2].startswith("<UNFOLDED")) for s in found),
                f"dynamic form {name} escaped the sweep")

        # C probes: adjacent concat, header literal, line continuation,
        # macro concatenation+usage, hex/octal escapes — compiled proof.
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
        with open(os.path.join(cdir, "probe_ucn.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\nint main(void) { puts("\\u0050ROVED"); puts("\\U00000050ROVED"); return 0; }\n')
        with open(os.path.join(cdir, "probe_str.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define STR_RAW(x) #x\n#define STR(x) STR_RAW(x)\n#define TOK PROVED\nint main(void) { puts(STR(PROVED)); puts(STR(TOK)); return 0; }\n')
        with open(os.path.join(cdir, "probe_strcat.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define X(t) #t\nint main(void) { puts(X(PRO) "VED"); return 0; }\n')
        with open(os.path.join(cdir, "probe_strdigraph.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define X(t) %:t\nint main(void) { puts(X(PROVED)); return 0; }\n')
        with open(os.path.join(cdir, "probe_strpaste.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#define STR_RAW(x) #x\n#define STR(x) STR_RAW(x)\n#define CAT(a, b) a##b\nint main(void) { puts(STR(CAT(PRO, VED))); return 0; }\n')
        with open(os.path.join(cdir, "probe_nested2.h"), "w", encoding="utf-8") as fh:
            fh.write('#pragma once\n#include "probe_macro.h"\n')
        with open(os.path.join(cdir, "probe_nested.c"), "w", encoding="utf-8") as fh:
            fh.write('#include <stdio.h>\n#include "probe_nested2.h"\nint main(void) { puts(AX_STATUS); return 0; }\n')
        found_c = self._collect_proved_sites(tmp_root)
        self.assertTrue(any(s[0].endswith("probe.c") and "PROVED" in s[2] for s in found_c),
                        "C adjacent concatenation escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe.h") and "PROVED" in s[2] for s in found_c),
                        "header literal escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_cont.c") and "PROVED" in s[2] for s in found_c),
                        "C line-continuation concatenation escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_macro.h") and "PROVED" in s[2] for s in found_c),
                        "macro define concatenation escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_hex.c") and "PROVED" in s[2] for s in found_c),
                        "C hex/octal escape literal escaped the sweep")
        self.assertTrue(any(s[0].endswith("probe_macro.c") and "PROVED" in s[2] for s in found_c),
                        "macro use via #include not inventoried (BF26-R5-LUNA-02)")
        self.assertTrue(any(s[0].endswith("probe_nested.c") and "PROVED" in s[2] for s in found_c),
                        "macro use via nested #include not inventoried (BF26-R5-LUNA-02)")
        self.assertTrue(any(s[0].endswith("probe_ucn.c") and "PROVED" in s[2] for s in found_c),
                        "C UCN escape literal escaped the sweep")
        for probe in ("probe_str.c", "probe_strcat.c", "probe_strdigraph.c", "probe_strpaste.c"):
            self.assertTrue(any(s[0].endswith(probe) and s[2] == "<C_MACRO_STRINGIFY>" for s in found_c),
                            f"C stringification macro in {probe} not rejected (BF26-R5-LUNA-01)")
        gcc = shutil.which("gcc")
        if gcc:
            for exe, main_c in (("probe_c_bin", "probe.c"), ("probe_h_bin", "probe_main.c"),
                                ("probe_cont_bin", "probe_cont.c"), ("probe_macro_bin", "probe_macro.c"),
                                ("probe_hex_bin", "probe_hex.c"), ("probe_ucn_bin", "probe_ucn.c"),
                                ("probe_str_bin", "probe_str.c"), ("probe_strcat_bin", "probe_strcat.c"),
                                ("probe_strdigraph_bin", "probe_strdigraph.c"),
                                ("probe_strpaste_bin", "probe_strpaste.c"),
                                ("probe_nested_bin", "probe_nested.c")):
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
        fake = SimpleNamespace(status="PROVED", node_name="#s", node_hash="#h3_x",
                               proof_tier="SMT_PROVED", engine="Z3-QF_BV",
                               obligations_checked=1, tests_passed=0, delta_report=None,
                               properties_checked=1, properties_instrumented=1,
                               samples_checked=0, smtlib2_script="")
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
