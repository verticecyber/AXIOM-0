"""Real-Time Language Server Protocol (LSP) Server for AXIOM-0 (`axiom lsp`)."""
import json, sys
from typing import Any, BinaryIO, Dict, List, Optional
from .tiers import VerdictStatus
from . import __version__
from .ir import compute_node_merkle_hash
from .lexer_parser import SyntaxErrorAxiom, parse_l1
from .smt_verifier import assurance_kind_for_result, is_accepted_verdict, verify_program_smt
from .static_analyzer import analyze_program_static


class AxiomLSPServer:
    def __init__(self, policy=None):
        self.policy = policy
        self.documents: Dict[str, str] = {}
        self.last_diagnostics: Dict[str, List[Dict[str, Any]]] = {}
        self._shutdown_requested = False

    def _compute_diagnostics(self, src: str) -> List[Dict[str, Any]]:
        diags: List[Dict[str, Any]] = []
        try:
            prog = parse_l1(src)
        except SyntaxErrorAxiom as exc:
            line0 = max(0, exc.line - 1)
            diags.append({"range": {"start": {"line": line0, "character": max(0, exc.col - 1)}, "end": {"line": line0, "character": 120}}, "severity": 1, "source": "axiom-ll1", "message": str(exc)})
            return diags
        for err in analyze_program_static(prog, policy=self.policy):
            diags.append({"range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 80}}, "severity": 1, "source": "axiom-static", "message": err})
        if diags:
            return diags
        for sr in verify_program_smt(prog):
            line0 = next((max(0, nd.span.line - 1) for nd in prog.nodes if nd.name == sr.node_name), 0)
            if not is_accepted_verdict(sr.status):
                diags.append({"range": {"start": {"line": line0, "character": 0}, "end": {"line": line0, "character": 80}}, "severity": 1, "source": "axiom-smt", "message": sr.delta_report or f"SMT Proof Failed for {sr.node_name}"})
            elif sr.status != VerdictStatus.PROVED:
                diags.append({"range": {"start": {"line": line0, "character": 0}, "end": {"line": line0, "character": 80}}, "severity": 3, "source": "axiom-tier",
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
        for d in self.last_diagnostics.get(uri, []):
            msg = d.get("message", "")
            if "REPAIR_HOLE:" in msg:
                hole_snippet = msg.split("REPAIR_HOLE:", 1)[1].strip()
                actions.append({
                    "title": "Insert AXIOM-0 REPAIR_HOLE scaffold", "kind": "quickfix", "diagnostics": [d],
                    "edit": {"changes": {uri: [{"range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 0}}, "newText": hole_snippet + "\n\n"}]}},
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
