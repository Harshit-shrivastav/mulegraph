"""Shared service layer: load the published artifacts, score, explain, verify.

Used by both the HTTP API (service/api.py) and the MCP server
(service/mcp_server.py), so the two surfaces can never disagree.
"""

import json
import math
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "docs", "data.json")
MODEL_PATH = os.path.join(ROOT, "results", "model.json")
DECISIONS_PATH = os.path.join(ROOT, "results", "decisions.jsonl")

_CACHE = {}


def load():
    if "data" not in _CACHE:
        with open(DATA_PATH) as fh:
            _CACHE["data"] = json.load(fh)
        with open(MODEL_PATH) as fh:
            _CACHE["model"] = json.load(fh)
        _CACHE["by_id"] = {a["id"]: a for a in _CACHE["data"]["accounts"]}
        _CACHE["index"] = {a["id"]: i for i, a in enumerate(_CACHE["data"]["accounts"])}
    return _CACHE["data"], _CACHE["model"]


def sigmoid(z):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def score_features(model, features):
    """Score a feature dict with the published model. Returns (score, contributions)."""
    z = model["bias"]
    contrib = {}
    for i, key in enumerate(model["feature_order"]):
        raw = float(features.get(key, 0.0))
        std = (raw - model["mean"][i]) / (model["std"][i] or 1.0)
        c = model["weights"][i] * std
        contrib[key] = round(c, 4)
        z += c
    return round(sigmoid(z), 4), contrib


def verdict(account_id):
    """Everything a reviewer or an agent needs to act on one account."""
    data, model = load()
    a = _CACHE["by_id"].get(account_id)
    if not a:
        return {"error": "unknown account", "account_id": account_id}
    thr = data["meta"]["threshold"]
    rec = next((r for r in data["ledger"]["records"] if r["account"] == account_id), None)
    return {
        "account_id": a["id"],
        "bank": a["bank"],
        "account_type": a["kind"],
        "age_days": a["age_days"],
        "kyc": a["kyc"],
        "score": a["score"],
        "band": "flagged" if a["score"] >= thr else ("watchlist" if a["score"] >= 0.55 * thr else "clean"),
        "threshold": thr,
        "model_version": data["ledger"]["model_version"],
        "verdict": "review" if a["score"] >= thr else "no action",
        "reasons": [
            {"code": r["code"], "label": r["label"], "evidence": r["detail"],
             "contribution": r.get("contribution")}
            for r in a["reasons"]
        ],
        "evidence": {
            "money_in": a["raw"]["in_amt"],
            "money_out": a["raw"]["out_amt"],
            "transactions": a["raw"]["txns"],
            "counterparties_in": a["raw"]["in_parties"],
            "counterparties_out": a["raw"]["out_parties"],
            "median_hold_minutes": a["raw"]["median_hold_min"],
            "active_days": a["raw"]["active_days"],
            "shared_device_accounts": a["raw"]["device_users"] - 1,
        },
        "network": {"neighbour_risk": a["neighbor_risk"]},
        "decision_record": None if rec is None else {
            "seq": rec["seq"], "hash": rec["hash"], "prev": rec["prev"],
            "written_at": rec["ts"], "model_version": rec["model_version"],
        },
        "note": "Synthetic data. Scores come from the published run, not a live model server.",
    }


def alerts(limit=10, min_score=None):
    data, _ = load()
    thr = data["meta"]["threshold"] if min_score is None else min_score
    rows = [a for a in data["accounts"] if a["score"] >= thr]
    rows.sort(key=lambda a: -a["score"])
    return [{
        "account_id": a["id"],
        "score": a["score"],
        "band": "flagged" if a["score"] >= data["meta"]["threshold"] else "watchlist",
        "top_reason": (a["reasons"][0]["label"] if a["reasons"] else None),
        "record_seq": next((r["seq"] for r in data["ledger"]["records"] if r["account"] == a["id"]), None),
    } for a in rows[:limit]]


def verify_ledger():
    data, _ = load()
    chain = data["ledger"]["records"]
    prev = "0" * 64
    for rec in chain:
        body = {k: v for k, v in rec.items() if k != "hash"}
        if body.get("prev") != prev:
            return {"ok": False, "broken_at": rec.get("seq"), "reason": "previous hash does not match"}
        import hashlib
        if hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False).encode()).hexdigest() != rec.get("hash"):
            return {"ok": False, "broken_at": rec.get("seq"), "reason": "record content changed after it was written"}
        prev = rec["hash"]
    return {"ok": True, "records": len(chain), "model_version": data["ledger"]["model_version"],
            "head": chain[-1]["hash"] if chain else None}


def record_decision(account_id, decision, reason, actor="agent"):
    """Append a case decision. Returns the stored row (and the ledger head it points at)."""
    data, _ = load()
    if account_id not in _CACHE["by_id"]:
        return {"error": "unknown account", "account_id": account_id}
    if decision not in ("confirm", "dismiss", "escalate", "appeal_upheld", "appeal_overturned"):
        return {"error": "decision must be confirm, dismiss, escalate, appeal_upheld or appeal_overturned"}
    head = data["ledger"]["records"][-1]["hash"] if data["ledger"]["records"] else "0" * 64
    row = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "account_id": account_id,
        "decision": decision,
        "reason": reason[:500],
        "actor": actor,
        "score": _CACHE["by_id"][account_id]["score"],
        "ledger_head": head,
        "model_version": data["ledger"]["model_version"],
    }
    os.makedirs(os.path.dirname(DECISIONS_PATH), exist_ok=True)
    with open(DECISIONS_PATH, "a") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def decisions():
    if not os.path.exists(DECISIONS_PATH):
        return []
    with open(DECISIONS_PATH) as fh:
        return [json.loads(line) for line in fh if line.strip()]
