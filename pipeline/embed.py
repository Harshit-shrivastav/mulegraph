"""Structural role embeddings for accounts, and a cluster embedding built from them.

The typology matcher in typology.py describes a ring with ten behavioural
features (hold time, pass-through, structuring share...). Those features say what
the money did but not where each account sits in the graph, which is why a chain
and a fan-in chain come out nearly identical.

This module gives every account a structural role vector computed from the graph
around it, and pools those vectors into one embedding per ring:

  per node   in/out degree, in/out volume, how the node's degree compares with
             its neighbours' (one hop and two hops), reciprocity, and whether
             its neighbours trade with each other
  per ring   mean, max and spread of each dimension across the members

The embedding is a function of local structure only, so it transfers between
worlds: prototypes built on seeds 1-3 can be compared with rings in any other
seed, which a transductive node2vec embedding could not do without a shared
vocabulary.
"""

import math

DIMS = [
    "out_deg", "in_deg", "out_vol", "in_vol",
    "nbr_deg_1_mean", "nbr_deg_1_max", "nbr_deg_2_mean",
    "deg_ratio_1", "reciprocity", "nbr_linkage",
]


def _log(x):
    return math.log1p(max(0.0, x))


def node_roles(accounts, txns):
    """One structural vector per account id. Costs one pass over the edges."""
    out_adj, in_adj = {}, {}
    out_vol, in_vol = {}, {}
    for t in txns:
        s, d, a = t["s"], t["d"], t["a"]
        if s == d:
            continue
        out_adj.setdefault(s, set()).add(d)
        in_adj.setdefault(d, set()).add(s)
        out_vol[s] = out_vol.get(s, 0) + a
        in_vol[d] = in_vol.get(d, 0) + a

    deg = {}
    for a in accounts:
        deg[a] = len(out_adj.get(a, ())) + len(in_adj.get(a, ()))

    roles = {}
    for a in accounts:
        outs = out_adj.get(a, set())
        ins = in_adj.get(a, set())
        nbrs = outs | ins
        d1 = [deg[n] for n in nbrs] or [0]
        two = set()
        for n in list(nbrs)[:12]:
            two |= (out_adj.get(n, set()) | in_adj.get(n, set()))
        two.discard(a)
        d2 = [deg[n] for n in two] or [0]
        back = len([d for d in outs if d in ins])
        recip = back / float(len(outs)) if outs else 0.0
        # how many of this node's counterparties also trade with each other
        linked = 0
        nl = list(nbrs)[:12]
        for i, x in enumerate(nl):
            for y in nl[i + 1:]:
                if y in out_adj.get(x, ()) or y in in_adj.get(x, ()) or x in out_adj.get(y, ()) or x in in_adj.get(y, ()):
                    linked += 1
        pairs = max(1, len(nl) * (len(nl) - 1) / 2.0)
        mine = max(1, deg[a])
        roles[a] = [
            _log(len(outs)), _log(len(ins)), _log(out_vol.get(a, 0) / 1000.0), _log(in_vol.get(a, 0) / 1000.0),
            _log(sum(d1) / float(len(d1))), _log(max(d1)), _log(sum(d2) / float(len(d2))),
            (sum(d1) / float(len(d1))) / mine,
            recip,
            linked / pairs,
        ]
    return roles


def cluster_embedding(members, roles):
    """Pool member role vectors into one embedding: mean, max and spread per dimension."""
    vecs = [roles[m] for m in members if m in roles]
    if not vecs:
        return [0.0] * (3 * len(DIMS))
    out = []
    for j in range(len(DIMS)):
        col = [v[j] for v in vecs]
        mean = sum(col) / len(col)
        out.append(mean)
        out.append(max(col))
        out.append(max(col) - min(col))
    return out


def _cos(a, b):
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def prototypes(worlds_roles):
    """Centroids per typology from (world, roles) pairs of calibration seeds."""
    buckets = {}
    for world, roles in worlds_roles:
        for ring in world.rings:
            if not ring["members"]:
                continue
            buckets.setdefault(ring["pattern"], []).append(
                cluster_embedding(ring["members"], roles))
    return {p: [sum(col) / len(v) for col in zip(*v)] for p, v in buckets.items()}


def classify(vec, protos):
    scored = sorted(((_cos(vec, p), name) for name, p in protos.items()), reverse=True)
    return [{"pattern": name, "similarity": round(s, 3)} for s, name in scored]


def evaluate(worlds_roles, protos):
    total = top1 = top3 = 0
    per, confusion = {}, {}
    for world, roles in worlds_roles:
        for ring in world.rings:
            if not ring["members"]:
                continue
            ranked = classify(cluster_embedding(ring["members"], roles), protos)
            truth = ring["pattern"]
            names = [r["pattern"] for r in ranked]
            total += 1
            hit1 = names[0] == truth
            top1 += hit1
            top3 += truth in names[:3]
            per.setdefault(truth, [0, 0])
            per[truth][1] += 1
            per[truth][0] += hit1
            if not hit1:
                confusion[truth] = names[0]
    return {
        "rings": total,
        "top1": round(top1 / total, 3) if total else 0.0,
        "top3": round(top3 / total, 3) if total else 0.0,
        "per_pattern": {k: {"correct": v[0], "rings": v[1]} for k, v in sorted(per.items())},
        "most_confused_with": confusion,
    }


# ---------------------------------------------------------------- hybrid matcher
# The hand features and the structural embedding fail on different rings, so the
# matcher used by the app concatenates the two, each L2-normalised, with a weight
# on the hand half. The weight is picked by leave-one-calibration-seed-out, never
# on an evaluation seed.
def _norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def hybrid_vector(members, feats, accounts, roles, hand_weight):
    hand = typology_ring_vector(members, feats, accounts)
    return [x * hand_weight for x in _norm(hand)] + _norm(cluster_embedding(members, roles))


def typology_ring_vector(members, feats, accounts):
    from . import typology
    return typology.ring_vector(members, feats, accounts)


def hybrid_prototypes(worlds_feats_roles, hand_weight):
    buckets = {}
    for world, feats, roles in worlds_feats_roles:
        for ring in world.rings:
            if not ring["members"]:
                continue
            buckets.setdefault(ring["pattern"], []).append(
                hybrid_vector(ring["members"], feats, world.accounts, roles, hand_weight))
    return {p: [sum(col) / len(v) for col in zip(*v)] for p, v in buckets.items()}


def choose_hand_weight(worlds_feats_roles, grid=(0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)):
    """Leave-one-seed-out on the calibration worlds only; picks the centre of the best plateau."""
    scores = []
    for w in grid:
        hits = n = 0
        for test in range(len(worlds_feats_roles)):
            train = [x for i, x in enumerate(worlds_feats_roles) if i != test]
            protos = hybrid_prototypes(train, w)
            world, feats, roles = worlds_feats_roles[test]
            for ring in world.rings:
                if not ring["members"]:
                    continue
                vec = hybrid_vector(ring["members"], feats, world.accounts, roles, w)
                ranked = classify(vec, protos)
                n += 1
                hits += ranked[0]["pattern"] == ring["pattern"]
        scores.append((w, hits / n if n else 0.0))
    best = max(s for _, s in scores)
    plateau = [w for w, s in scores if s >= best - 1e-9]
    return sum(plateau) / len(plateau), scores


def evaluate_hybrid(worlds_feats_roles, protos, hand_weight):
    total = top1 = top3 = 0
    per, confusion = {}, {}
    for world, feats, roles in worlds_feats_roles:
        for ring in world.rings:
            if not ring["members"]:
                continue
            ranked = classify(hybrid_vector(ring["members"], feats, world.accounts, roles, hand_weight), protos)
            truth = ring["pattern"]
            names = [r["pattern"] for r in ranked]
            total += 1
            hit1 = names[0] == truth
            top1 += hit1
            top3 += truth in names[:3]
            per.setdefault(truth, [0, 0])
            per[truth][1] += 1
            per[truth][0] += hit1
            if not hit1:
                confusion[truth] = names[0]
    return {
        "rings": total,
        "top1": round(top1 / total, 3) if total else 0.0,
        "top3": round(top3 / total, 3) if total else 0.0,
        "per_pattern": {k: {"correct": v[0], "rings": v[1]} for k, v in sorted(per.items())},
        "most_confused_with": confusion,
    }
