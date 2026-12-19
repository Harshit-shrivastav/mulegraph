"""A worked example of an agent using MuleGraph as a tool over MCP.

    python3 -m service.agent_demo            # prints the whole transcript
    python3 -m service.agent_demo --json     # machine-readable transcript

The agent here is deliberately small and deterministic: it has a written policy,
it calls the MCP server for evidence, and it records its decision. The point is
not that this agent is clever. The point is that the detector hands back a
verdict with machine-checkable evidence, so an agent can justify what it did and
a human can audit it afterwards.

Policy (the only thing this agent knows):
  hold    when the account is younger than 45 days AND most of the money leaves
          the same day AND at least two reason codes point at layering
  review  when the score is over the threshold but the evidence is mixed
  no_action otherwise
"""

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

LAYERING_CODES = {"PASS_THROUGH", "FAST_HOLD", "AMOUNT_MATCH", "CYCLE", "STRUCT", "DORMANT_WAKE"}


class MCPClient:
    """Minimal MCP client over stdio: JSON-RPC 2.0, one object per line."""

    def __init__(self, cmd):
        self.proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.next_id = 0
        self.transcript = []

    def request(self, method, params=None):
        self.next_id += 1
        msg = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}}
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("MCP server closed the stream: %s" % self.proc.stderr.read()[:500])
        reply = json.loads(line)
        self.transcript.append({"call": method, "params": params, "reply": reply})
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply.get("result", {})

    def notify(self, method, params=None):
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()

    def tool(self, name, **args):
        res = self.request("tools/call", {"name": name, "arguments": args})
        text = res["content"][0]["text"]
        return json.loads(text)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def decide(alert):
    """The agent's written policy, applied to evidence it fetched itself."""
    ev = alert["evidence"]
    codes = {r["code"] for r in alert["reasons"]}
    layering = codes & LAYERING_CODES
    young = alert["age_days"] < 45
    fast_out = (ev["median_hold_minutes"] is not None and ev["median_hold_minutes"] < 240)
    if young and fast_out and len(layering) >= 2:
        return "confirm", ("young account (%d days), money out within %s minutes, layering signals %s"
                           % (alert["age_days"], ev["median_hold_minutes"], ", ".join(sorted(layering))))
    if alert["score"] >= alert["threshold"]:
        return "escalate", ("over threshold (%s >= %.2f) but evidence is mixed: hold time %s minutes"
                            % (alert["score"], alert["threshold"], ev["median_hold_minutes"]))
    return "dismiss", "below threshold with no layering signals"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--record", action="store_true", help="write decisions through the MCP server")
    args = ap.parse_args()

    client = MCPClient([sys.executable, "-m", "service.mcp_server"])
    out = {"steps": []}

    init = client.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                         "clientInfo": {"name": "mulegraph-agent-demo", "version": "1.0"}})
    client.notify("notifications/initialized")
    tools = client.request("tools/list")["tools"]
    out["steps"].append({"step": "handshake",
                         "server": init["serverInfo"], "tools": [t["name"] for t in tools]})

    chain = client.tool("verify_ledger")
    out["steps"].append({"step": "verify_ledger", "result": chain})

    alerts = client.tool("list_alerts", limit=args.limit)
    out["steps"].append({"step": "list_alerts", "alerts": alerts})

    for row in alerts:
        verdict = client.tool("explain_alert", account_id=row["account_id"])
        decision, why = decide(verdict)
        step = {"step": "decide", "account_id": row["account_id"], "score": verdict["score"],
                "decision": decision, "why": why,
                "reason_codes": [r["code"] for r in verdict["reasons"]],
                "record": verdict["decision_record"]}
        if args.record:
            step["recorded"] = client.tool("record_decision", account_id=row["account_id"],
                                           decision=decision, reason=why)
        out["steps"].append(step)

    client.close()

    if args.json:
        print(json.dumps(out, indent=2))
        return

    print("MuleGraph agent demo")
    print("====================")
    print("connected to %s v%s over MCP; tools: %s\n"
          % (out["steps"][0]["server"]["name"], out["steps"][0]["server"]["version"],
             ", ".join(out["steps"][0]["tools"])))
    print("ledger verification:", "intact" if chain.get("ok") else "BROKEN at %s" % chain.get("broken_at"),
          "(%s records, head %s...)" % (chain.get("records"), (chain.get("head") or "")[:12]))
    print("\nalerts returned by the tool:")
    for a in alerts:
        print("  %-10s score %.4f  %-9s  top reason: %s" % (a["account_id"], a["score"], a["band"], a["top_reason"]))
    print()
    for step in out["steps"]:
        if step["step"] != "decide":
            continue
        print("agent -> explain_alert(%s)" % step["account_id"])
        print("  score %s, reason codes: %s" % (step["score"], ", ".join(step["reason_codes"])))
        print("  decision: %s" % step["decision"].upper())
        print("  because: %s" % step["why"])
        if step.get("record"):
            print("  decision record #%s hash %s..." % (step["record"]["seq"], step["record"]["hash"][:16]))
        if step.get("recorded"):
            print("  recorded at %s" % step["recorded"].get("ts"))
        print()


if __name__ == "__main__":
    main()
