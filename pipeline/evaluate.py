"""Metrics against planted ground truth: the part of this build that has to be
honest. Every number the app shows is produced here, from a scored run.
"""

from collections import defaultdict


def confusion(scores, labels, threshold):
    tp = fp = fn = tn = 0
    for a, s in scores.items():
        y = labels[a]
        if s >= threshold:
            if y:
                tp += 1
            else:
                fp += 1
        else:
            if y:
                fn += 1
            else:
                tn += 1
    return tp, fp, fn, tn


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def at_threshold(scores, labels, threshold, rings):
    tp, fp, fn, tn = confusion(scores, labels, threshold)
    p, r, f = prf(tp, fp, fn)
    total = tp + fp + fn + tn
    flagged = {a for a, s in scores.items() if s >= threshold}

    detected = sum(1 for ring in rings if any(m in flagged for m in ring["members"]))
    traced = sum(1 for ring in rings if all(m in flagged for m in ring["members"]))

    by_pattern = defaultdict(lambda: [0, 0])
    for ring in rings:
        for m in ring["members"]:
            by_pattern[ring["pattern"]][1] += 1
            if m in flagged:
                by_pattern[ring["pattern"]][0] += 1

    return {
        "threshold": round(threshold, 4),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(f, 4),
        "fpr": round(fp / (fp + tn), 4) if (fp + tn) else 0.0,
        "alerts_per_10k": round(1000.0 * (tp + fp) / total, 1),
        "rings_detected": detected,
        "rings_total": len(rings),
        "rings_fully_traced": traced,
        "pattern_recall": {
            k: {"caught": v[0], "planted": v[1], "recall": round(v[0] / v[1], 3) if v[1] else 0.0}
            for k, v in sorted(by_pattern.items())
        },
    }


def average_precision(scores, labels):
    """Area under the precision-recall curve, computed from the ranked list."""
    pairs = sorted(((s, labels[a]) for a, s in scores.items()), reverse=True)
    pos = sum(1 for _, y in pairs if y)
    if not pos:
        return 0.0
    tp = 0
    ap = 0.0
    prev_recall = 0.0
    for i, (_, y) in enumerate(pairs, 1):
        if y:
            tp += 1
            recall = tp / pos
            precision = tp / i
            ap += (recall - prev_recall) * precision
            prev_recall = recall
    return round(ap, 4)


def top_k_precision(scores, labels, k):
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])[:k]
    hit = sum(1 for a, _ in ranked if labels[a])
    return round(hit / k, 4) if k else 0.0


def sweep(scores, labels, rings, n_points=60):
    """Threshold sweep used by the metrics screen's slider."""
    vals = sorted({round(s, 4) for s in scores.values()})
    if len(vals) > n_points:
        step = len(vals) / float(n_points)
        vals = [vals[int(i * step)] for i in range(n_points)]
    return [at_threshold(scores, labels, v, rings) for v in vals]


def best_threshold(scores, labels, rings, target_precision=None):
    """Pick the operating point on calibration data only."""
    best = None
    for row in sweep(scores, labels, rings, n_points=120):
        if target_precision is not None and row["precision"] < target_precision:
            continue
        if best is None or row["f1"] > best["f1"]:
            best = row
    return best
