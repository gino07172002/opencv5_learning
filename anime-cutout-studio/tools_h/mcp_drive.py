"""Minimal stdio JSON-RPC client to drive the D:/claude Spine-like editor's MCP.

Headless: load layers, auto-mesh, add puppet-warp pins, set keyframes, export
frames. Mirrors mcp-server/demo-client.js but in Python so we can script the
whole h-animation build.
"""
from __future__ import annotations
import json
import subprocess
import threading
import queue
from pathlib import Path

REPO = Path(r"D:/claude")
SERVER = REPO / "mcp-server" / "animation-editor-mcp.js"
NODE = r"D:/nodejs/node"


class MCP:
    def __init__(self):
        self.p = subprocess.Popen(
            [NODE, str(SERVER), "--repo", str(REPO)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, encoding="utf-8", errors="replace")
        self._id = 0
        self._q: "queue.Queue[dict]" = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._drain_err, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self._q.put(json.loads(line))
            except Exception:
                pass

    def _drain_err(self):
        for _ in self.p.stderr:
            pass  # swallow server logs

    def request(self, method, params=None, timeout=180):
        self._id += 1
        rid = self._id
        self.p.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": rid, "method": method,
             "params": params or {}}) + "\n")
        self.p.stdin.flush()
        import time
        end = time.time() + timeout
        while time.time() < end:
            try:
                msg = self._q.get(timeout=end - time.time())
            except queue.Empty:
                break
            if msg.get("id") == rid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result")
        raise TimeoutError(f"{method} timed out")

    def notify(self, method, params=None):
        self.p.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()

    def initialize(self):
        r = self.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "h-builder", "version": "0.1"}})
        self.notify("notifications/initialized")
        return r

    def tools(self):
        return self.request("tools/list")

    def call(self, name, arguments=None, timeout=180):
        return self.request("tools/call",
                            {"name": name, "arguments": arguments or {}},
                            timeout=timeout)

    def close(self):
        try:
            self.p.terminate()
        except Exception:
            pass
