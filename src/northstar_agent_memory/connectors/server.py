"""A bounded UTF-8 MCP tools server. Each launch binds a local project and reader profile."""

import hmac
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from northstar_agent_memory import __version__
from northstar_agent_memory.loopback import LoopbackHTTPServer

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 1024 * 1024

# The adapter validates the same simple schemas it advertises. The host never selects
# the session, data root, project identity, capture permission or write authority.
TEXT = {"type": "string"}
BOOL = {"type": "boolean"}
SCOPES = {"type": "array", "items": TEXT}
TOOLS = {
    "recall": ("Find sourced context for a current task. Use pull for explicitly requested memory.",
               {"query": TEXT, "mode": {"type": "string", "enum": ["pull", "resume", "push"]},
                "as_of": TEXT, "scopes": SCOPES, "include_assistant": BOOL}, ["query"]),
    "overview": ("Open the current map of ideas, decisions, changes and unresolved questions.",
                 {"topic": TEXT, "as_of": TEXT}, []),
    "source": ("Read original evidence for an item within granted scope.",
               {"source_id": TEXT, "message_id": TEXT, "as_of": TEXT, "scopes": SCOPES,
                "snapshot_offset": {"type":"integer"}}, ["source_id"]),
    "relations": ("Show relations confirmed at the selected date or now.", {"as_of": TEXT}, []),
    "candidates": ("Show connections pending at the selected date or now when the user asks to review them.", {"as_of": TEXT}, []),
    "focus": ("After answering, inspect a specific goal divergence and offer a recovery option.",
              {"request": TEXT, "answer": TEXT}, ["request", "answer"]),
    "handoff": ("Prepare readable continuation material for the present project.", {}, []),
    "correct": ("Apply a correction the user explicitly requested, preserving its source and reason.",
                {"item_id": TEXT, "action": {"type": "string", "enum": ["replace", "retract", "undo", "retopic", "adopt"]},
                 "text": TEXT, "reason": TEXT, "expected_version": {"type": "integer"}}, ["item_id", "action"]),
}


def _valid(value, field):
    t = field["type"]
    if t == "array":
        return isinstance(value, list) and all(_valid(v, field["items"]) for v in value)
    return type(value) is {"string": str, "boolean": bool, "integer": int}[t] and (
        "enum" not in field or value in field["enum"])


class Server:
    def __init__(self, root: Path, project: str, session: str, allow_edit=False):
        self.root = root
        self.project = project
        self.session = session
        self.tools = {k: v for k, v in TOOLS.items() if k != "correct" or allow_edit}

    def request(self, msg):
        rid = msg.get("id") if isinstance(msg, dict) else None
        def error(code, message):
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return error(-32600, "invalid JSON-RPC request")
        if "id" not in msg:
            return None
        method, params = msg["method"], msg.get("params", {})
        if not isinstance(params, dict):
            return error(-32602, "params must be an object")
        if method == "initialize":
            v = params.get("protocolVersion")
            result = {"protocolVersion": v if v in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                      "serverInfo": {"name": "northstar", "version": __version__}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [
                {"name": name, "description": desc,
                 "annotations": {"readOnlyHint": name not in ("correct", "focus"), "destructiveHint": False, "openWorldHint": False},
                 "inputSchema": {"type": "object", "properties": props, "required": req, "additionalProperties": False}}
                for name, (desc, props, req) in self.tools.items()]}
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments", {})
            if not isinstance(name, str) or name not in self.tools or not isinstance(args, dict):
                return error(-32602, "unknown tool or invalid arguments")
            _, props, required = self.tools[name]
            if not set(required) <= args.keys() or not args.keys() <= props.keys() or any(
                    not _valid(v, props[k]) for k, v in args.items()):
                return error(-32602, "arguments do not match the advertised schema")
            from .. import product
            try:
                data = product.tool_call(self.root, self.project, name, args, session=self.session)
                result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}]}
            except (ValueError, KeyError, PermissionError) as exc:
                result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
        else:
            return error(-32601, "method not found")
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def encoded(self, raw):
        try:
            msg = json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            obj = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "invalid JSON"}}
        else:
            try:
                obj = self.request(msg)
            except Exception:
                # Unexpected storage/model errors must not stop other requests or leak a transcript.
                obj = {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None,
                       "error": {"code": -32603, "message": "Northstar operation failed; run local diagnostics"}}
        return None if obj is None else json.dumps(obj, ensure_ascii=False).encode()


def serve(server: Server):
    src, dest = sys.stdin.buffer, sys.stdout.buffer
    while raw := src.readline(LIMIT + 1):
        if len(raw) > LIMIT:
            raise ValueError("MCP request too large")
        reply = server.encoded(raw)
        if reply is not None:
            dest.write(reply + b"\n")
            dest.flush()


def loopback(server: Server, port: int, token: str):
    """Stateless, JSON-response Streamable HTTP on IPv4 loopback for a trusted local client."""
    if len(token) < 32 or not token.isascii():
        raise ValueError("NORTHSTAR_MCP_TOKEN must contain at least 32 ASCII characters")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/mcp":
                self.send_error(404)
                return
            local = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != local or self.headers.get("Origin") not in (None, "http://" + local):
                self.send_error(403)
                return
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + token).encode()):
                self.send_error(401)
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            if not 0 <= length <= LIMIT or self.headers.get("Transfer-Encoding"):
                self.send_error(413)
                return
            if self.headers.get_content_type() != "application/json":
                self.send_error(415)
                return
            out = server.encoded(self.rfile.read(length))
            self.send_response(202 if out is None else 200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(out or b"")))
            self.end_headers()
            self.wfile.write(out or b"")

        def do_GET(self):
            self.send_error(405)

        do_DELETE = do_GET

    return LoopbackHTTPServer(port, Handler)
