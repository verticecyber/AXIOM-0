"""Phase 33 (AX-TRANSPORT-REAL): real MCP client over stdio.

Spawns the `axiom mcp` server as a separate OS process and speaks
JSON-RPC 2.0 newline-delimited over its stdio pipes — the same wire
contract a real MCP host (editor/CLI agent) uses. No in-process
calls to the server object: every request crosses a process boundary.
"""
import json
import math
import os
import select
import subprocess
import sys
import time


class AxiomMCPClientError(RuntimeError):
    pass


def _default_command():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, os.path.join(root, "axiom"), "mcp"]


class AxiomMCPClient:
    def __init__(self, command=None, cwd=None, env=None):
        self._command = list(command or _default_command())
        self._cwd = cwd
        self._env = env
        self._proc = None
        self._next_id = 0
        self._buf = bytearray()

    def start(self):
        self._proc = subprocess.Popen(
            self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, cwd=self._cwd, env=self._env)
        return self

    def close(self):
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        try:
            if proc.stdout:
                proc.stdout.close()
        except Exception:
            pass

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.close()
        return False

    def _write(self, obj):
        if not self._proc or not self._proc.stdin:
            raise AxiomMCPClientError("MCP client not started")
        self._proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self._proc.stdin.flush()

    def _readline(self, timeout: float) -> bytes:
        """One newline-terminated response with a hard deadline."""
        if not self._proc or not self._proc.stdout:
            raise AxiomMCPClientError("MCP client not started")
        fd = self._proc.stdout.fileno()
        deadline = time.monotonic() + timeout
        while True:
            idx = self._buf.find(b"\n")
            if idx >= 0:
                line = bytes(self._buf[:idx + 1])
                del self._buf[:idx + 1]
                return line
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AxiomMCPClientError(
                    f"MCP request timed out after {timeout}s awaiting server response")
            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                raise AxiomMCPClientError(
                    f"MCP request timed out after {timeout}s awaiting server response")
            chunk = os.read(fd, 65536)
            if not chunk:
                line = bytes(self._buf)
                self._buf.clear()
                return line
            self._buf.extend(chunk)

    def request(self, method, params=None, timeout: float = 30.0) -> dict:
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or timeout <= 0):
            raise AxiomMCPClientError(
                f"MCP timeout must be a positive finite number, got {timeout!r}")
        self._next_id += 1
        req_id = self._next_id
        self._write({"jsonrpc": "2.0", "id": req_id, "method": method,
                     "params": params or {}})
        line = self._readline(timeout)
        if not line:
            raise AxiomMCPClientError(
                f"MCP server closed the pipe awaiting {method} "
                f"(exit={self._proc.poll() if self._proc else '?'})")
        try:
            resp = json.loads(line.decode("utf-8"))
        except Exception as exc:
            raise AxiomMCPClientError(f"unparsable MCP response to {method}: {exc}") from exc
        if resp.get("id") != req_id:
            raise AxiomMCPClientError(f"MCP response id mismatch for {method}: {resp.get('id')!r}")
        return resp

    def notify(self, method, params=None) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": params or {}})

    @staticmethod
    def _result(resp, what):
        if "error" in resp:
            raise AxiomMCPClientError(f"MCP {what} failed: {resp['error']}")
        return resp.get("result") or {}

    def initialize(self) -> dict:
        result = self._result(self.request("initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "axiom-mcp-client", "version": "0.1"}}), "initialize")
        self.notify("notifications/initialized", {})
        return result

    def list_tools(self) -> list:
        return self._result(self.request("tools/list"), "tools/list").get("tools") or []

    def call_tool(self, name, arguments) -> dict:
        result = self._result(self.request("tools/call", {
            "name": name, "arguments": arguments}), f"tools/call {name}")
        payload = result.get("structuredContent")
        if not isinstance(payload, dict):
            raise AxiomMCPClientError(f"MCP tool {name} returned no structuredContent")
        return payload
