"""MuleGraph MCP server.

Speaks the Model Context Protocol over stdio (JSON-RPC 2.0, one JSON object per
line), so any MCP-capable agent can call the detector as a tool and get back a
verdict with its evidence rather than a bare number.

    python3 service/mcp_server.py        # stdio; normally started by the client

Tools:
    list_alerts      ranked alerts at the operating point
    explain_alert    score, reason codes, the numbers behind them, ledger reference
    verify_ledger    recompute the hash chain and report where it breaks
    record_decision  write a case decision (confirm / dismiss / escalate / appeal)

Standard library only, like the rest of the detector.
"""

import json
import sys

from . import core

PROTOCOL = "2025-06-18"

TOOLS = [
    {
        "name": "list_alerts",
        "description": "List the highest risk accounts at the operating threshold, with the top reason for each.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10}},
        },
    },
    {
        "name": "explain_alert",
        "description": "Return the risk verdict for one account: score, band, every reason code with the "
                       "number behind it, the evidence a reviewer needs, and the decision record that was "
                       "written when the alert fired.",
        "inputSchema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
    {
        "name": "verify_ledger",
        "description": "Recompute the tamper-evident decision record chain and report whether it is intact "
                       "and where it breaks.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "record_decision",
        "description": "Record what the reviewer (human or agent) decided about an account, with the reason.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "decision": {"type": "string",
                             "enum": ["confirm", "dismiss", "escalate", "appeal_upheld", "appeal_overturned"]},
                "reason": {"type": "string"},
            },
            "required": ["account_id", "decision", "reason"],
        },
    },
]


def call_tool(name, args):
    if name == "list_alerts":
        return core.alerts(int(args.get("limit", 10)))
    if name == "explain_alert":
        return core.verdict(args.get("account_id", ""))
    if name == "verify_ledger":
        return core.verify_ledger()
    if name == "record_decision":
        return core.record_decision(args.get("account_id", ""), args.get("decision", ""),
                                    args.get("reason", ""), actor=args.get("actor", "agent"))
    raise ValueError("unknown tool: %s" % name)


def handle(msg):
    method = msg.get("method")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "mulegraph", "version": "1.0.0"},
        }}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            result = call_tool(name, args)
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                "isError": False,
            }}
        except Exception as exc:  # a tool error is reported, not crashed
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                "isError": True,
            }}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": "method not found: %s" % method}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                         "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
