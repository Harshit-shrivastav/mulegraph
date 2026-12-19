"""Typology matching: does this cluster look like a ring we have seen before?

Each detected cluster is described by a small vector of behavioural facts (size,
banks spanned, pass-through, hold time, structuring share, cycle membership,
device sharing, fan-in, fan-out, activity). Prototypes are the centroids of the
same vectors for planted rings of each known typology in the calibration seeds.
A new ring is matched by cosine similarity, so a reviewer gets "this looks like a
structuring ring, 0.91" instead of a bare cluster id.

The accuracy reported with the app is measured on held-out seeds and includes
the confusion, because several typologies genuinely look alike: a fan-in then
chain ring and a cross-bank layering ring share most of their shape.
"""

import math

PATTERNS = [
    "chain", "fan_in_chain", "fan_out_cashout", "cycle", "structuring",
    "cross_bank_layering", "dormant_burst", "sleeper", "small_chain",
]


def ring_vector(members, feats, accounts):
    """Ten numbers that describe a ring without naming any account."""
    def med(key):
        vals = sorted(feats[m][key] for m in members)
        return vals[len(vals) // 2] if vals else 0.0

    banks = {accounts[m]["bank"] for m in members}
    holds = [feats[m]["fast_hold"] for m in members]
    return [
        math.log1p(len(members)),
        math.log1p(len(banks)),
        med("pass_through"),
        med("fast_hold"),
        med("struct"),
        med("cycle"),
        med("device_share"),
        med("in_fan"),
        med("out_fan"),
        med("active_days"),
    ]


def _cos(a, b):
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def prototypes(worlds_feats):
    """Centroids per typology from (world, feats) pairs of calibration seeds."""
    buckets = {}
    for world, feats in worlds_feats:
        for ring in world.rings:
            members = ring["members"]
            if not members:
                continue
            buckets.setdefault(ring["pattern"], []).append(
                ring_vector(members, feats, world.accounts))
    out = {}
    for pattern, vecs in buckets.items():
        out[pattern] = [sum(col) / len(vecs) for col in zip(*vecs)]
    return out


def classify(vec, protos):
    scored = sorted(((_cos(vec, p), name) for name, p in protos.items()), reverse=True)
    return [{"pattern": name, "similarity": round(s, 3)} for s, name in scored]


def evaluate(worlds_feats, protos, only_flagged=None):
    """Top-1 and top-3 accuracy over every planted ring in the given worlds."""
    total = 0
    top1 = top3 = 0
    per = {}
    confusion = {}
    for world, feats in worlds_feats:
        for ring in world.rings:
            members = ring["members"]
            if not members:
                continue
            if only_flagged is not None and not any(m in only_flagged for m in members):
                continue
            ranked = classify(ring_vector(members, feats, world.accounts), protos)
            truth = ring["pattern"]
            total += 1
            names = [r["pattern"] for r in ranked]
            hit1 = names[0] == truth
            hit3 = truth in names[:3]
            top1 += hit1
            top3 += hit3
            per.setdefault(truth, [0, 0])
            per[truth][1] += 1
            per[truth][0] += hit1
            if not hit1:
                confusion[truth] = ranked[0]["pattern"]
    return {
        "rings": total,
        "top1": round(top1 / total, 3) if total else 0.0,
        "top3": round(top3 / total, 3) if total else 0.0,
        "per_pattern": {k: {"correct": v[0], "rings": v[1]} for k, v in sorted(per.items())},
        "most_confused_with": confusion,
    }
