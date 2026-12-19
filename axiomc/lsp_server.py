"""Real-Time Language Server Protocol (LSP) Server for AXIOM-0 (`axiom lsp`)."""
import ast as _ast
import json, re, sys
from typing import Any, BinaryIO, Dict, List, Optional
from .tiers import VerdictStatus
from . import __version__
from .ir import compute_node_merkle_hash
from .lexer_parser import VALID_OPCODES, SyntaxErrorAxiom, parse_l1
from .smt_verifier import assurance_kind_for_result, is_accepted_verdict, verify_program_smt
from .static_analyzer import analyze_program_static


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _nearest(name: str, candidates, max_dist: Optional[int] = None) -> Optional[str]:
    best = None
    for cand in candidates:
        d = _edit_distance(name, cand)
        if max_dist is not None and d > max_dist:
            continue
        key = (d, cand)
        if best is None or key < best[0]:
            best = (key, cand)
    return best[1] if best else None


def _record_fields(type_decl) -> List[str]:
    if type_decl is None or getattr(type_decl, "kind", "") != "RECORD":
        return []
    return [name for name, _field_type in type_decl.fields]


class AxiomLSPServer:
    def __init__(self, policy=None):
        self.policy = policy
        self.documents: Dict[str, str] = {}
        self.last_diagnostics: Dict[str, List[Dict[str, Any]]] = {}
        self._shutdown_requested = False

    @staticmethod
    def _clause_line(lines: List[str], start0: int, keyword: str) -> Optional[int]:
        """First `<keyword>:` line at/after start0, before the next capsule/BODY."""
        for i in range(max(0, start0), len(lines)):
            stripped = lines[i].lstrip()
            if stripped.startswith(keyword + ":"):
                return i
            if stripped.startswith("BODY:"):
                break
            if i > start0 and lines[i].startswith("@node"):
                break
        return None

    @staticmethod
    def _clause_range(lines: List[str], line0: int, keyword: str) -> Dict[str, Any]:
        text = lines[line0].rstrip("\n")
        start = text.index(keyword + ":")
        return {"start": {"line": line0, "character": AxiomLSPServer._utf16_column(text, start)},
                "end": {"line": line0, "character": AxiomLSPServer._utf16_column(text, len(text))}}

    @staticmethod
    def _utf16_column(text: str, codepoint_column: int) -> int:
        """Convert a Python string index to the LSP default UTF-16 column."""
        return len(text[:max(0, codepoint_column)].encode("utf-16-le")) // 2

    @staticmethod
    def _range_for_line_columns(lines: List[str], line0: int, start: int, end: int) -> Dict[str, Any]:
        text = lines[line0].rstrip("\r\n") if 0 <= line0 < len(lines) else ""
        return {"start": {"line": line0, "character": AxiomLSPServer._utf16_column(text, start)},
                "end": {"line": line0, "character": AxiomLSPServer._utf16_column(text, end)}}

    @staticmethod
    def _whole_line_range(lines: List[str], line0: int) -> Dict[str, Any]:
        text = lines[line0].rstrip("\r\n") if 0 <= line0 < len(lines) else ""
        return {"start": {"line": line0, "character": 0},
                "end": {"line": line0, "character": AxiomLSPServer._utf16_column(text, len(text))}}

    @staticmethod
    def _record_field_range(node, field: str, lines: List[str], used: set):
        """Locate an invalid PROJECT field from the parsed instruction, not prose search."""
        field_pattern = re.compile(rf"\[\s*[^,\[\]]+\s*,\s*({re.escape(field)})\s*\]")
        for ins in node.body:
            if ins.op != "PROJECT":
                continue
            match = field_pattern.search(ins.args)
            if not match:
                continue
            line0 = max(0, ins.span.line - 1)
            if line0 >= len(lines):
                continue
            line = lines[line0].rstrip("\r\n")
            op_start = line.find("PROJECT")
            args_start = line.find(ins.args, op_start + len("PROJECT")) if op_start >= 0 else -1
            if args_start < 0:
                continue
            start, end = args_start + match.start(1), args_start + match.end(1)
            key = (line0, start, end)
            if key in used:
                continue
            return AxiomLSPServer._range_for_line_columns(lines, line0, start, end), key
        return None, None

    @staticmethod
    def _construct_issue(node, type_by_name, lines: List[str]):
        """Derive a Record CONSTRUCT field mismatch from the parsed instruction.

        Returns (range, unknown_field_or_None, type_name, missing_fields)
        for the first mismatching CONSTRUCT, else None. The range covers
        the unknown field token when one is present, else the whole
        CONSTRUCT instruction on its source line.
        """
        if node is None:
            return None
        for ins in node.body:
            if ins.op != "CONSTRUCT":
                continue
            m = re.match(r"\s*(\S+)\s*\[(.*)\]\s*$", ins.args or "", re.S)
            if not m:
                continue
            type_name = m.group(1).lstrip("#")
            declared = _record_fields(type_by_name.get("#" + type_name) or type_by_name.get(type_name))
            if not declared:
                continue
            # Split the bracket body on top-level commas, field name before ':'
            present = []
            inner = m.group(2)
            parts, cur, depth = [], [], 0
            for ch in inner:
                if ch in "[(":
                    depth += 1
                elif ch in "])":
                    depth -= 1
                if ch == "," and depth == 0:
                    parts.append("".join(cur)); cur = []
                else:
                    cur.append(ch)
            if cur:
                parts.append("".join(cur))
            for part in parts:
                fm2 = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", part)
                if fm2:
                    present.append(fm2.group(1))
            unknown = [f for f in present if f not in declared]
            missing = [f for f in declared if f not in present]
            if not unknown and not missing:
                continue
            line0 = max(0, ins.span.line - 1)
            if line0 >= len(lines):
                continue
            line = lines[line0].rstrip("\r\n")
            reg_at = line.find(ins.reg)
            args_at = line.find("[", reg_at if reg_at >= 0 else 0)
            if unknown:
                field = unknown[0]
                search_from = args_at if args_at >= 0 else 0
                tm = re.search(rf"\b{re.escape(field)}\b", line[search_from:])
                if tm:
                    s = search_from + tm.start()
                    rng = AxiomLSPServer._range_for_line_columns(lines, line0, s, s + len(field))
                    return rng, field, type_name, missing
            start = reg_at if reg_at >= 0 else 0
            close = line.find("]", args_at) if args_at >= 0 else -1
            end = close + 1 if close >= 0 else len(line)
            rng = AxiomLSPServer._range_for_line_columns(lines, line0, start, end)
            return rng, None, type_name, missing
        return None

    @staticmethod
    def _hole_scaffold(message: str, node) -> Optional[str]:
        """Turn verifier REPAIR_HOLE guidance into a parseable hole declaration."""
        guidance = (message or "").split("REPAIR_HOLE:", 1)[1]
        match = re.search(r"(?m)^\s*\?hole\s+(#[A-Za-z_][A-Za-z0-9_]{0,63})\s*$", guidance)
        if not match or node is None:
            return None
        inputs = ", ".join(f"{name}: {type_name}" for name, type_name in node.inputs)
        caps = ", ".join(node.caps)
        budgets = ", ".join(f"{name}{value}" for name, value in node.budget.items()) or "Latency<=2ms"
        out = [
            f"?hole {match.group(1)}",
            f"  IN: [{inputs}]",
            f"  OUT: {node.out_type}",
            f"  CAPS: [{caps}]",
            f"  BUDGET: [{budgets}]",
            "  SPEC:",
        ]
        for label, clauses in (("PRE", node.spec.pre), ("POST", node.spec.post),
                               ("INV", node.spec.inv), ("DECREASES", node.spec.decreases)):
            out.extend(f"    {label}: {clause}" for clause in clauses)
        out.extend(f"    TEST: {test.raw}" for test in node.spec.tests)
        return "\n".join(out)

    @staticmethod
    def _parse_witness(message: str):
        wm = re.search(r"WITNESS:\s*(\{[^}]*\})", message or "")
        witness = None
        if wm:
            try:
                witness = _ast.literal_eval(wm.group(1))
            except Exception:
                witness = None
        am = re.search(r"ACTUAL:\s+OUT\s*=\s*(\S+)", message or "")
        return witness, (am.group(1) if am else None)

    def _compute_diagnostics(self, src: str) -> List[Dict[str, Any]]:
        diags: List[Dict[str, Any]] = []
        lines = src.splitlines()
        try:
            prog = parse_l1(src)
        except SyntaxErrorAxiom as exc:
            line0 = max(0, exc.line - 1)
            col0 = max(0, exc.col - 1)
            line_text = lines[line0] if 0 <= line0 < len(lines) else ""
            tok_m = re.search(r"Unknown opcode '([^']+)'", str(exc))
            start, end = col0, col0 + 1
            if tok_m:
                tok = tok_m.group(1)
                tm = re.search(rf"^\s*%[A-Za-z0-9_]+\s*=\s*({re.escape(tok)})(?![A-Za-z0-9_])", line_text)
                if tm:
                    start, end = tm.start(1), tm.end(1)
            else:
                wm = re.match(r"[A-Za-z0-9_]+", line_text[col0:])
                if wm:
                    end = col0 + len(wm.group(0))
            if start >= len(line_text) or (start < len(line_text) and line_text[start].isspace()):
                # Never point at whitespace: cover the whole instruction.
                start = len(line_text) - len(line_text.lstrip()) if line_text.strip() else col0
                end = len(line_text.rstrip()) or start + 1
            diags.append({"range": self._range_for_line_columns(lines, line0, start, end),
                          "severity": 1, "source": "axiom-ll1", "code": "AX-LSP-SYN-001",
                          "message": str(exc)})
            return diags
        node_by_name = {nd.name: nd for nd in prog.nodes}
        type_by_name = {t.name: t for t in prog.types}
        used_field_ranges = set()
        for err in analyze_program_static(prog, policy=self.policy):
            rng = None
            fm = re.search(r"Field '([^']+)' does not exist in Record (\S+)", err)
            tm2 = re.search(r"TARGET:\s+@node (\S+)", err)
            nd = node_by_name.get(tm2.group(1)) if tm2 else None
            if fm and nd is not None:
                rng, location = self._record_field_range(nd, fm.group(1), lines, used_field_ranges)
                if location is not None:
                    used_field_ranges.add(location)
            issue_data = None
            if rng is None and nd is not None:
                _issue = self._construct_issue(nd, type_by_name, lines)
                if _issue is not None:
                    rng = _issue[0]
                    if _issue[1] is not None:
                        issue_data = {"field": _issue[1], "record_type": _issue[2],
                                      "missing_fields": _issue[3]}
            if rng is None:
                rng = self._whole_line_range(lines, max(0, nd.span.line - 1) if nd else 0)
            _diag: Dict[str, Any] = {"range": rng, "severity": 1, "source": "axiom-static",
                                     "code": "AX-LSP-STATIC-001", "message": err}
            if issue_data is not None:
                _diag["data"] = issue_data
            diags.append(_diag)
        if diags:
            return diags
        for sr in verify_program_smt(prog):
            nd = node_by_name.get(sr.node_name)
            span0 = max(0, nd.span.line - 1) if nd is not None else 0
            if not is_accepted_verdict(sr.status):
                delta = sr.delta_report or f"SMT Proof Failed for {sr.node_name}"
                code = "AX-LSP-SMT-002" if "VACUOUS" in delta else "AX-LSP-SMT-001"
                if code == "AX-LSP-SMT-002":
                    pl = self._clause_line(lines, span0, "PRE")
                    rng = self._clause_range(lines, pl, "PRE") if pl is not None else self._whole_line_range(lines, span0)
                elif "POST" in delta:
                    pl = self._clause_line(lines, span0, "POST")
                    rng = self._clause_range(lines, pl, "POST") if pl is not None else self._whole_line_range(lines, span0)
                else:
                    rng = self._whole_line_range(lines, span0)
                diag: Dict[str, Any] = {"range": rng, "severity": 1, "source": "axiom-smt",
                                        "code": code, "message": delta}
                witness, actual = self._parse_witness(delta)
                if witness is not None:
                    diag["data"] = {"witness": witness, "actual_out": actual}
                diags.append(diag)
            elif sr.status != VerdictStatus.PROVED:
                diags.append({"range": self._whole_line_range(lines, span0), "severity": 3, "source": "axiom-tier",
                              "message": f"Weak tier {sr.proof_tier}: verdict {sr.status} ({assurance_kind_for_result(sr)}); properties_checked={sr.properties_checked} properties_instrumented={sr.properties_instrumented} samples_checked={sr.samples_checked} — not an SMT proof"})
        return diags

    def _build_hover(self, uri: str, line: int) -> Optional[Dict[str, Any]]:
        src = self.documents.get(uri, "")
        if not src: return None
        try: prog = parse_l1(src)
        except SyntaxErrorAxiom: return None
        target_node = None
        for nd in prog.nodes:
            if nd.span.line - 1 <= line: target_node = nd
        if target_node is None and prog.nodes: target_node = prog.nodes[0]
        if target_node is None: return None
        h = compute_node_merkle_hash(target_node)
        md = (
            f"### `@node {target_node.name}` (`{h}`)\n"
            f"- **OUT:** `{target_node.out_type}`\n"
            f"- **CAPS:** `{', '.join(target_node.caps) or 'none (pure)'}`\n"
            f"- **TIER:** `{target_node.proof_tier}`\n"
            f"- **PRE:** `{'; '.join(target_node.spec.pre) or 'none'}`\n"
            f"- **POST:** `{'; '.join(target_node.spec.post) or 'none'}`"
        )
        return {"contents": {"kind": "markdown", "value": md}}

    def _build_code_actions(self, uri: str) -> List[Dict[str, Any]]:
        actions = []
        src = self.documents.get(uri, "")
        lines = src.splitlines()
        prog = None
        try:
            prog = parse_l1(src)
        except SyntaxErrorAxiom:
            prog = None
        node_by_name = {nd.name: nd for nd in prog.nodes} if prog is not None else {}
        type_by_name = {t.name: t for t in prog.types} if prog is not None else {}
        for d in self.last_diagnostics.get(uri, []):
            msg = d.get("message", "")
            code = d.get("code", "")
            if "REPAIR_HOLE:" in msg:
                tm = re.search(r"TARGET:\s+@node (\S+)", msg)
                node = node_by_name.get(tm.group(1)) if tm else None
                hole_snippet = self._hole_scaffold(msg, node)
                hole_id = re.match(r"\s*\?hole\s+(#[A-Za-z_][A-Za-z0-9_]{0,63})", hole_snippet or "")
                header_line = next((i for i, line in enumerate(lines) if line.startswith("!AXIOM ")), None)
                if (hole_snippet and hole_id and header_line is not None
                        and all(h.name != hole_id.group(1) for h in (prog.holes if prog else []))):
                    header = lines[header_line].rstrip("\r\n")
                    newline = "\r\n" if "\r\n" in src else "\n"
                    col = self._utf16_column(header, len(header))
                    actions.append({
                        "title": "Insert AXIOM-0 REPAIR_HOLE scaffold", "kind": "quickfix", "diagnostics": [d],
                        "edit": {"changes": {uri: [{
                            "range": {"start": {"line": header_line, "character": col},
                                      "end": {"line": header_line, "character": col}},
                            "newText": newline + newline + hole_snippet.replace("\n", newline),
                        }]}},
                    })
            if code == "AX-LSP-SYN-001":
                om = re.search(r"Unknown opcode '([^']+)'", msg)
                if om:
                    suggestion = _nearest(om.group(1), sorted(VALID_OPCODES), max_dist=2)
                    if suggestion is not None and suggestion != om.group(1):
                        actions.append({
                            "title": f"Replace unknown opcode with '{suggestion}'", "kind": "quickfix",
                            "diagnostics": [d],
                            "edit": {"changes": {uri: [{"range": d["range"], "newText": suggestion}]}},
                        })
            if code == "AX-LSP-STATIC-001":
                fm = re.search(r"Field '([^']+)' does not exist in Record (\S+)", msg)
                if fm:
                    field, type_name = fm.group(1), fm.group(2)
                    fields = _record_fields(type_by_name.get(type_name)) if type_name in type_by_name else []
                    suggestion = _nearest(field, fields) if fields else None
                    if suggestion is not None and suggestion != field:
                        actions.append({
                            "title": f"Rename unknown Record field '{field}' to '{suggestion}'",
                            "kind": "quickfix", "diagnostics": [d],
                            "edit": {"changes": {uri: [{"range": d["range"], "newText": suggestion}]}},
                        })
                else:
                    tm3 = re.search(r"TARGET:\s+@node (\S+)", msg)
                    nd3 = node_by_name.get(tm3.group(1)) if tm3 else None
                    _issue = self._construct_issue(nd3, type_by_name, lines) if nd3 is not None else None
                    if _issue is not None and _issue[1] is not None and _issue[3]:
                        suggestion = _nearest(_issue[1], _issue[3])
                        if suggestion is not None and suggestion != _issue[1]:
                            actions.append({
                                "title": f"Rename unknown Record field '{_issue[1]}' to '{suggestion}'",
                                "kind": "quickfix", "diagnostics": [d],
                                "edit": {"changes": {uri: [{"range": d["range"], "newText": suggestion}]}},
                            })
            if code == "AX-LSP-SMT-001":
                witness, actual = self._parse_witness(msg)
                tm = re.search(r"TARGET:\s+@node (\S+)", msg)
                nd = node_by_name.get(tm.group(1)) if tm else None
                if witness is not None and actual is not None and nd is not None:
                    try:
                        input_values = [witness[pn] for pn, _pt in nd.inputs]
                        actual_value = _ast.literal_eval(actual)
                    except (KeyError, ValueError, SyntaxError):
                        input_values, actual_value = None, None
                    numeric_values = (input_values is not None and
                                      all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in input_values) and
                                      isinstance(actual_value, (int, float)) and not isinstance(actual_value, bool))
                    pinned = (f"TEST: [{', '.join(map(str, input_values))}] => {actual_value}"
                              if numeric_values else None)
                    already_pinned = (pinned is not None and any(
                        test.inputs == input_values and test.expected == actual_value for test in nd.spec.tests
                    ))
                    if pinned is not None and not already_pinned:
                        span0 = max(0, nd.span.line - 1)
                        pl = self._clause_line(lines, span0, "POST")
                        if pl is not None:
                            post_text = lines[pl].rstrip("\n")
                            indent = post_text[: len(post_text) - len(post_text.lstrip())]
                            actions.append({
                                "title": "Insert PINNED_TEST from witness", "kind": "quickfix",
                                "diagnostics": [d],
                                "edit": {"changes": {uri: [{
                                    "range": {"start": {"line": pl, "character": self._utf16_column(post_text, len(post_text))},
                                              "end": {"line": pl, "character": self._utf16_column(post_text, len(post_text))}},
                                    "newText": ("\r\n" if "\r\n" in src else "\n") + indent + pinned}]}},
                            })
        return actions

    def handle_message(self, msg: Dict[str, Any]) -> List[Dict[str, Any]]:
        req_id, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
        out: List[Dict[str, Any]] = []
        if method == "initialize":
            out.append({"jsonrpc": "2.0", "id": req_id, "result": {"capabilities": {"textDocumentSync": 1, "hoverProvider": True, "codeActionProvider": True}, "serverInfo": {"name": "axiom-lsp", "version": __version__}}})
        elif method == "textDocument/didOpen":
            td = params.get("textDocument", {})
            uri, text = td.get("uri", ""), td.get("text", "")
            self.documents[uri] = text
            diags = self._compute_diagnostics(text)
            self.last_diagnostics[uri] = diags
            out.append({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": diags}})
        elif method == "textDocument/didChange":
            uri = params.get("textDocument", {}).get("uri", "")
            changes = params.get("contentChanges") or []
            if changes:
                text = changes[-1].get("text", "")
                self.documents[uri] = text
                diags = self._compute_diagnostics(text)
                self.last_diagnostics[uri] = diags
                out.append({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "diagnostics": diags}})
        elif method == "textDocument/hover":
            out.append({"jsonrpc": "2.0", "id": req_id, "result": self._build_hover(params.get("textDocument", {}).get("uri", ""), int(params.get("position", {}).get("line", 0)))})
        elif method == "textDocument/codeAction":
            out.append({"jsonrpc": "2.0", "id": req_id, "result": self._build_code_actions(params.get("textDocument", {}).get("uri", ""))})
        elif method == "shutdown":
            self._shutdown_requested = True
            out.append({"jsonrpc": "2.0", "id": req_id, "result": None})
        elif method == "exit":
            self._shutdown_requested = True
        elif req_id is not None:
            out.append({"jsonrpc": "2.0", "id": req_id, "result": None})
        return out

    def serve_stdio(self, in_stream: Optional[BinaryIO] = None, out_stream: Optional[BinaryIO] = None) -> None:
        inp, out = in_stream or sys.stdin.buffer, out_stream or sys.stdout.buffer
        while True:
            headers: Dict[str, str] = {}
            while True:
                line = inp.readline()
                if not line: return
                if line in (b"\r\n", b"\n"): break
                if b":" in line:
                    k, v = line.decode("ascii", errors="ignore").split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            cl = int(headers.get("content-length", "0"))
            if cl <= 0: continue
            msg = json.loads(inp.read(cl).decode("utf-8"))
            for resp in self.handle_message(msg):
                enc = json.dumps(resp).encode("utf-8")
                out.write(f"Content-Length: {len(enc)}\r\n\r\n".encode("ascii") + enc)
                out.flush()
            if msg.get("method") == "exit": return
