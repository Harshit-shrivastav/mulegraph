"""Analyst case flow: alert -> case -> decision -> feedback.

The reviewer here is simulated with a written, documented policy that does not
look at the ground-truth label. It reads the same evidence a human would: the
reason codes, the account type, the tenure, the settlement cadence. That matters,
because the interesting number is not how often the reviewer is right, it is how
many dismissed cases were actually mules (a false dismissal is a miss nobody
catches later) and whether feeding the dismissals back changes the metrics.
"""

CONFIRM = "confirmed"
DISMISS = "dismissed"
ESCALATE = "escalated"


LAYERING = {"PASS_THROUGH", "FAST_HOLD", "AMOUNT_MATCH", "CYCLE", "STRUCT", "DORMANT_WAKE"}


def review(a):
    """One reviewer decision with a recorded reason. Ground truth is never read."""
    codes = {r["code"] for r in a["reasons"]}
    raw = a["raw"]
    established = a["age_days"] > 240 and raw["active_days"] > 30
    if a["kind"] in ("merchant", "business") and established:
        return DISMISS, ("established %s, active on %d days of the window: this is settlement cadence, "
                         "not a mule hop" % (a["kind"], raw["active_days"]))
    if not (codes & LAYERING):
        return DISMISS, ("score is driven by account age and activity only; no pass-through, hold-time, "
                         "cycle or structuring evidence")
    if "CYCLE" in codes:
        return CONFIRM, "sits on a money loop that returns to the same accounts"
    if "STRUCT" in codes and raw["struct_cnt"] >= 2:
        return CONFIRM, "%d transfers just under the reporting line from one account" % raw["struct_cnt"]
    if "FAST_HOLD" in codes and a["age_days"] < 90:
        return CONFIRM, ("young account (%d days) with money leaving a median of %s minutes after it arrived"
                         % (a["age_days"], raw["median_hold_min"]))
    if a["score"] >= 0.9 and "PASS_THROUGH" in codes:
        return CONFIRM, "kept almost nothing of what passed through the account"
    return ESCALATE, "over threshold but the evidence does not settle it; needs a second reviewer"


def build(accounts, threshold, queue_factor=0.5):
    """Cases for the review queue: every alert, plus the watchlist below it.

    Analysts do not only work alerts; they work a queue that includes accounts a
    branch or another system referred. The queue is where a wrong call is
    cheapest to catch, and where dismissals become training data.
    """
    items = []
    for a in accounts:
        if a["score"] < queue_factor * threshold:
            continue
        decision, reason = review(a)
        items.append({
            "account_id": a["id"],
            "score": a["score"],
            "band": "flagged",
            "kind": a["kind"],
            "age_days": a["age_days"],
            "kyc": a["kyc"],
            "status": decision,
            "reason": reason,
            "reason_codes": [r["code"] for r in a["reasons"]],
            "top_evidence": [r["detail"] for r in a["reasons"][:3]],
            "label": a["label"],
            "appeal": ("open to appeal: the holder can contest a freeze with KYC and source-of-funds "
                       "documents, and the reviewer must answer within 5 working days"
                       if decision == CONFIRM else
                       "no appeal needed" if decision == DISMISS else
                       "second reviewer before any customer action"),
        })
    summary = {
        "total": len(items),
        "confirmed": sum(1 for i in items if i["status"] == CONFIRM),
        "dismissed": sum(1 for i in items if i["status"] == DISMISS),
        "escalated": sum(1 for i in items if i["status"] == ESCALATE),
        "dismissed_that_were_mules": sum(1 for i in items if i["status"] == DISMISS and i["label"]),
        "confirmed_that_were_clean": sum(1 for i in items if i["status"] == CONFIRM and not i["label"]),
        "policy": "reviewer uses reason codes, account type, tenure and settlement cadence; ground truth is never read",
    }
    return {"items": items, "summary": summary}


def hard_negatives(case_block):
    """The dismissed accounts, which go back into training as labelled negatives."""
    return [c["account_id"] for c in case_block["items"] if c["status"] == DISMISS]
