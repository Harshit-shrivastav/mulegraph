"""HTTP scoring API for MuleGraph.

    python3 -m service.api --port 8077

Endpoints (all JSON, all read from the published run):

    GET  /health                 service and model version
    GET  /openapi.json           machine-readable description of every endpoint
    GET  /alerts?limit=10        ranked alerts at the operating point
    GET  /account/<id>           verdict: score, reasons, evidence, decision record
    POST /score                  score a raw feature dict with the published model
    GET  /ledger                 recompute the hash chain
    GET  /decisions              case decisions recorded so far
    POST /decisions              record a case decision

The MCP server in service/mcp_server.py exposes the same four core operations
as agent tools, through the same core module.
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import core

SPEC = {
    "openapi": "3.0.3",
    "info": {
        "title": "MuleGraph scoring API",
        "version": "1.0.0",
        "description": "Cross-bank mule network detection. Synthetic data only. Every response carries the "
                       "model version and, for alerts, the hash-chained decision record it belongs to.",
    },
    "paths": {
        "/health": {"get": {"summary": "Service health and model version"}},
        "/alerts": {"get": {"summary": "Ranked alerts at the operating threshold",
                            "parameters": [{"name": "limit", "in": "query", "schema": {"type": "integer"}}]}},
        "/account/{account_id}": {"get": {"summary": "Verdict with reason codes and evidence"}},
        "/score": {"post": {"summary": "Score a feature dict",
                            "requestBody": {"content": {"application/json": {"schema": {
                                "type": "object", "properties": {"features": {"type": "object"}}}}}}}},
        "/ledger": {"get": {"summary": "Verify the tamper-evident decision chain"}},
        "/decisions": {"get": {"summary": "List recorded case decisions"},
                       "post": {"summary": "Record a decision (confirm, dismiss, escalate, appeal)"}},
    },
}


class Handler(BaseHTTPRequestHandler):
    server_version = "MuleGraph/1.0"

    def _send(self, code, payload):
        body = json.dumps(payload, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "content-type")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass

    def do_OPTIONS(self):
        self._send(204, {})

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path.rstrip("/") or "/"
        qs = parse_qs(url.query)
        data, model = core.load()

        if path == "/health":
            return self._send(200, {"status": "ok", "model_version": data["ledger"]["model_version"],
                                    "accounts": len(data["accounts"]), "alerts": len(data["ledger"]["records"]),
                                    "synthetic": True})
        if path == "/openapi.json":
            return self._send(200, SPEC)
        if path == "/alerts":
            limit = int(qs.get("limit", ["10"])[0])
            return self._send(200, {"threshold": data["meta"]["threshold"], "alerts": core.alerts(limit)})
        if path.startswith("/account/"):
            return self._send(200, core.verdict(path.split("/account/", 1)[1]))
        if path == "/ledger":
            return self._send(200, core.verify_ledger())
        if path == "/decisions":
            return self._send(200, {"decisions": core.decisions()})
        return self._send(404, {"error": "not found", "path": path})

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "invalid JSON body"})

        if url.path.rstrip("/") == "/score":
            _, model = core.load()
            feats = body.get("features") or body
            score, contrib = core.score_features(model, feats)
            top = sorted(contrib.items(), key=lambda kv: -kv[1])[:5]
            return self._send(200, {
                "score": score,
                "threshold": model["threshold"],
                "verdict": "review" if score >= model["threshold"] else "no action",
                "model_version": model["model_version"],
                "contributions": contrib,
                "top_reasons": [{"feature": k, "contribution": v} for k, v in top],
            })
        if url.path.rstrip("/") == "/decisions":
            row = core.record_decision(body.get("account_id", ""), body.get("decision", ""),
                                       body.get("reason", ""), actor=body.get("actor", "api"))
            code = 400 if "error" in row else 201
            return self._send(code, row)
        return self._send(404, {"error": "not found", "path": url.path})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8077)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print("MuleGraph API on http://127.0.0.1:%d  (try /health, /alerts, /account/ACC-00984)" % args.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
