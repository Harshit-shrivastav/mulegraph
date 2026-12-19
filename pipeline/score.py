"""Risk scoring: a transparent logistic model on behavioural features, plus one
round of network propagation so that a clean-looking account sitting next to a
mule is pulled up by its neighbours.

Two things make this usable by a bank's compliance team:
  * every score decomposes into feature contributions, so the reason codes are
    the model's own arithmetic, not a separate hand-written rulebook;
  * weights are fitted on calibration seeds and evaluated on seeds the model
    never saw (see evaluate.py / run.py).
"""

import math
from collections import defaultdict

from .features import FEATURES

KEYS = [k for k, _ in FEATURES]


def _vec(feats):
    return [feats[k] for k in KEYS]


def fit_scaler(feature_dicts):
    n = len(feature_dicts)
    mean, std = [], []
    for i, _ in enumerate(KEYS):
        col = [f[KEYS[i]] for f in feature_dicts]
        m = sum(col) / n
        var = sum((x - m) ** 2 for x in col) / n
        mean.append(m)
        std.append(math.sqrt(var) or 1.0)
    return mean, std


def standardize(feats, mean, std):
    return [(feats[k] - mean[i]) / std[i] for i, k in enumerate(KEYS)]


def fit_logreg(rows, labels, l2=0.02, epochs=600, lr=0.35, pos_weight=None):
    """Plain gradient descent. Small data, no dependencies, fully reproducible."""
    d = len(rows[0])
    w = [0.0] * d
    b = 0.0
    n = len(rows)
    if pos_weight is None:
        pos = sum(labels)
        pos_weight = (n - pos) / max(pos, 1)
    for _ in range(epochs):
        gw = [0.0] * d
        gb = 0.0
        for x, y in zip(rows, labels):
            z = b + sum(wi * xi for wi, xi in zip(w, x))
            p = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
            wt = pos_weight if y else 1.0
            err = (p - y) * wt
            for i in range(d):
                gw[i] += err * x[i]
            gb += err
        for i in range(d):
            w[i] -= lr * (gw[i] / n + l2 * w[i])
        b -= lr * gb / n
    return {"w": w, "b": b}


def logits(model, rows):
    return [model["b"] + sum(wi * xi for wi, xi in zip(model["w"], x)) for x in rows]


def sigmoid(z):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def contributions(model, x):
    """Per-feature contribution to the logit, for reason codes."""
    return [w * xi for w, xi in zip(model["w"], x)]


# ------------------------------------------------------------------ propagation
def neighbor_risk(scores, txns, hops=1):
    """Volume-weighted mean risk of counterparties, one hop out."""
    vol = defaultdict(lambda: defaultdict(float))
    for t in txns:
        vol[t["s"]][t["d"]] += t["a"]
        vol[t["d"]][t["s"]] += t["a"]
    out = {}
    for aid, parties in vol.items():
        total = sum(parties.values()) or 1.0
        out[aid] = sum(scores.get(p, 0.0) * v for p, v in parties.items()) / total
    for aid in scores:
        out.setdefault(aid, 0.0)
    return out


def propagate(base, neigh, alpha):
    """Risk only ever goes up: a strong neighbour can raise a quiet account."""
    return {a: 1.0 - (1.0 - base[a]) * (1.0 - alpha * neigh.get(a, 0.0)) for a in base}


# ------------------------------------------------------------------ clusters
def build_clusters(flagged, txns, min_size=2):
    """Connected components among flagged accounts that actually transact."""
    parent = {a: a for a in flagged}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    seen = set()
    for t in txns:
        s, d = t["s"], t["d"]
        if s in parent and d in parent:
            union(s, d)
            seen.add((s, d))

    groups = defaultdict(list)
    for a in flagged:
        groups[find(a)].append(a)
    clusters = []
    for root, members in groups.items():
        if len(members) >= min_size:
            members.sort()
            clusters.append({"id": "C%02d" % (len(clusters) + 1), "members": members})
    clusters.sort(key=lambda c: -len(c["members"]))
    for i, c in enumerate(clusters):
        c["id"] = "C%02d" % (i + 1)
    return clusters
