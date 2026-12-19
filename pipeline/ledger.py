"""Tamper-evident decision records.

Every alert the detector raises is written as a record in a hash chain:

    hash(n) = sha256( canonical(record n, including prev = hash(n-1)) )

Change any field of any record and every later hash stops matching, so the
chain proves two things after the fact: what evidence the decision was made on,
and that nobody edited it afterwards. Verification is a pure recomputation, so
the browser can do it too (see docs/js/ledger.js).

Numeric fields are stored as strings on purpose: Python and JavaScript format
floats differently, and the chain only works if both sides hash identical bytes.
"""

import hashlib
import json

MODEL_VERSION = "mulegraph-1.0"
GENESIS = "0" * 64


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def make_record(seq, ts, account, model_version, threshold, score, band, reasons, features):
    """One decision record. Everything a reviewer would need to re-judge it later."""
    return {
        "seq": int(seq),
        "ts": ts,
        "account": account,
        "model_version": model_version,
        "threshold": "%.4f" % threshold,
        "score": "%.4f" % score,
        "band": band,
        "reason_codes": ",".join(r["code"] for r in reasons if r.get("code")),
        "features_sha": digest({k: str(v) for k, v in features.items()}),
    }


def build(records):
    """Chain a list of records. Each record gains seq, prev and hash."""
    prev = GENESIS
    out = []
    for i, r in enumerate(records):
        rec = dict(r)
        rec["seq"] = i + 1
        rec["prev"] = prev
        rec["hash"] = digest(rec)
        out.append(rec)
        prev = rec["hash"]
    return out


def verify(chain):
    """Recompute the whole chain. Returns where it first breaks, if it does."""
    prev = GENESIS
    for rec in chain:
        body = {k: v for k, v in rec.items() if k != "hash"}
        if body.get("prev") != prev:
            return {"ok": False, "broken_at": rec.get("seq"), "reason": "previous hash does not match",
                    "checked": rec.get("seq", 0) - 1}
        if digest(body) != rec.get("hash"):
            return {"ok": False, "broken_at": rec.get("seq"), "reason": "record content changed after it was written",
                    "checked": rec.get("seq", 0) - 1}
        prev = rec["hash"]
    return {"ok": True, "broken_at": None, "reason": None, "checked": len(chain)}
