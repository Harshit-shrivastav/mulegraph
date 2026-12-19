"""End-to-end run: generate -> featurise -> score -> measure -> publish app data.

    python3 -m pipeline.run                 # full run, writes docs/data.json
    python3 -m pipeline.run --seed 4        # single seed, prints the metrics
    python3 -m pipeline.run --no-layout     # skip the (numpy) layout step

Calibration seeds and evaluation seeds are kept apart on purpose: the model and
the operating threshold only ever see seeds 1-3. Every number the app displays
comes from a seed the model never saw.
"""

import argparse
import json
import math
import os
import time

from . import evaluate, features, layout, score, synth

CALIB_SEEDS = [1, 2, 3]
EVAL_SEEDS = [4, 5, 6, 7, 8, 9, 10]
ALPHAS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]


# ------------------------------------------------------------------ helpers
_BUILD_CACHE = {}


def build(seed):
    """Memoised: the generator and the featuriser are both deterministic."""
    if seed not in _BUILD_CACHE:
        world, meta = synth.build_world(seed)
        feats = features.compute(world.accounts, world.txns, synth.WINDOW_DAYS)
        _BUILD_CACHE[seed] = (world, feats, meta)
    return _BUILD_CACHE[seed]


def score_all(world, feats, model, mean, std, alpha, drop=()):
    aids = sorted(world.accounts)
    keys = [k for k in score.KEYS if k not in drop]
    idx = [score.KEYS.index(k) for k in keys]
    rows = [[score.standardize(feats[a], mean, std)[i] for i in idx] for a in aids]
    zs = score.logits(model, rows)
    base = {a: score.sigmoid(z) for a, z in zip(aids, zs)}
    neigh = score.neighbor_risk(base, world.txns)
    final = score.propagate(base, neigh, alpha)
    return base, final, neigh, rows


def labels_of(world):
    return {a: world.accounts[a]["label"] for a in world.accounts}


def reason_list(aid, world, feats, keys, contribs, neigh_risk, alpha):
    """Turn the model's own contributions into the sentence a reviewer reads."""
    acc = world.accounts[aid]
    raw = feats[aid]["_raw"]
    pairs = []
    for key, c in zip(keys, contribs):
        if c <= 0.08:
            continue
        pairs.append((c, key))
    pairs.sort(reverse=True)
    out = []
    for c, key in pairs[:5]:
        if key == "pass_through":
            d = "%d%% of incoming value also left the account (Rs %s in, Rs %s out)" % (
                round(100 * feats[aid]["pass_through"]), f"{raw['in_amt']:,}", f"{raw['out_amt']:,}")
        elif key == "fast_hold":
            d = "Money out followed money in within a median of %s minutes" % raw["median_hold_min"]
        elif key == "out_fan":
            d = "%d distinct beneficiaries received money" % raw["out_parties"]
        elif key == "in_fan":
            d = "%d distinct senders paid in" % raw["in_parties"]
        elif key == "burst":
            d = "%d transactions in a single day" % raw["burst_day"]
        elif key == "active_days":
            d = "Active on only %d of %d days" % (raw["active_days"], synth.WINDOW_DAYS)
        elif key == "amount_match":
            d = "Outgoing amounts echo the incoming amounts within a few percent"
        elif key == "struct":
            d = "%d transfers just under the Rs 50,000 reporting line" % raw["struct_cnt"]
        elif key == "cycle":
            d = "Sits on a money loop that returns to the same accounts"
        elif key == "device_share":
            d = "Shares a device fingerprint with %d other accounts" % (raw["device_users"] - 1)
        elif key == "thin_kyc":
            d = "Minimal KYC on file"
        elif key == "young":
            d = "Account is %d days old" % acc["age_days"]
        elif key == "cross_bank":
            d = "Counterparties spread across several banks"
        elif key == "dormant_wake":
            d = "Silent for %s days, then a burst of activity" % raw["max_gap_days"]
        elif key == "counterparty_focus":
            d = "%d%% of value moved with a single counterparty" % round(100 * feats[aid]["counterparty_focus"])
        else:
            d = features.LABELS.get(key, key)
        out.append({"code": key.upper(), "label": features.LABELS[key], "detail": d,
                    "contribution": round(c, 3)})
    if alpha and neigh_risk:
        out.append({"code": "NETWORK", "label": "Network proximity",
                    "detail": "Counterparties carry a volume-weighted average risk of %d%%" % round(100 * neigh_risk),
                    "contribution": None})
    return out


def focus_set(scores, threshold, factor=0.5):
    """The picture judges see: only accounts at or above the watchlist level, so
    the layering hops and cash-out splits are the edges that are actually drawn."""
    return {a for a, s in scores.items() if s >= factor * threshold}


def payload(seed, model, mean, std, alpha, chosen, with_layout=True):
    world, feats, meta = build(seed)
    base, final, neigh, rows = score_all(world, feats, model, mean, std, alpha)
    labels = labels_of(world)
    aids = sorted(world.accounts)
    index = {a: i for i, a in enumerate(aids)}
    pattern_of = {}
    for ring in world.rings:
        for m in ring["members"]:
            pattern_of[m] = ring["pattern"]

    keys = score.KEYS
    accounts = []
    for a in aids:
        acc = world.accounts[a]
        contribs = score.contributions(model, rows[index[a]])
        accounts.append({
            "id": a,
            "bank": acc["bank"],
            "kind": acc["kind"],
            "city": acc["city"],
            "age_days": acc["age_days"],
            "kyc": acc["kyc"],
            "device": acc["device"],
            "score": round(final[a], 4),
            "base_score": round(base[a], 4),
            "neighbor_risk": round(neigh[a], 4),
            "label": acc["label"],
            "ring": acc["ring"],
            "pattern": pattern_of.get(a),
            "raw": feats[a]["_raw"],
            "reasons": reason_list(a, world, feats, keys, contribs, neigh[a], alpha),
        })

    txns = [[t["t"], index[t["s"]], index[t["d"]], t["a"], synth.CHANNELS.index(t["c"])]
            for t in world.txns if t["s"] in index and t["d"] in index]

    rings = [{"id": r["id"], "pattern": r["pattern"],
              "members": [index[m] for m in r["members"]],
              "victims": [index[v] for v in r["victims"]]} for r in world.rings]

    # detected clusters at the operating point, for the sidebar summary
    flagged = {a for a, s in final.items() if s >= chosen}
    clusters = score.build_clusters(flagged, world.txns)
    cluster_rows = []
    for c in clusters[:12]:
        members = [index[m] for m in c["members"]]
        cluster_rows.append({
            "id": c["id"],
            "size": len(members),
            "members": members,
            "risk": round(sum(final[m] for m in c["members"]) / len(c["members"]), 3),
            "inflow": sum(world.accounts[m] and feats[m]["_raw"]["in_amt"] for m in c["members"]),
            "banks": sorted({world.accounts[m]["bank"] for m in c["members"]}),
            "planted": sum(1 for m in c["members"] if world.accounts[m]["label"]),
        })

    fps = [a for a in aids if final[a] >= chosen and not labels[a]]
    fns = [a for a in aids if final[a] < chosen and labels[a]]
    near = sorted((a for a in aids if chosen * 0.6 <= final[a] < chosen and not labels[a]),
                  key=lambda a: -final[a])[:12]
    failure = {
        "false_positives": [{"i": index[a], "kind": world.accounts[a]["kind"],
                             "score": round(final[a], 3),
                             "reason": (accounts[index[a]]["reasons"] or [{}])[0].get("detail", "")}
                            for a in fps[:20]],
        "missed": [{"i": index[a], "pattern": pattern_of.get(a),
                    "score": round(final[a], 3),
                    "reason": (accounts[index[a]]["reasons"] or [{}])[0].get("detail", "")}
                   for a in fns[:20]],
        "near_misses": [{"i": index[a], "kind": world.accounts[a]["kind"],
                         "score": round(final[a], 3)} for a in near],
    }

    sweep = evaluate.sweep(final, labels, world.rings, n_points=60)
    ap = evaluate.average_precision(final, labels)
    at = evaluate.at_threshold(final, labels, chosen, world.rings)

    data = {
        "meta": {
            "seed": seed,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "window_days": synth.WINDOW_DAYS,
            "banks": synth.BANKS,
            "n_accounts": len(aids),
            "n_txns": len(txns),
            "n_rings": len(world.rings),
            "n_planted": sum(1 for a in aids if world.accounts[a]["label"]),
            "alpha": alpha,
            "threshold": chosen,
            "calib_seeds": CALIB_SEEDS,
            "eval_seeds": EVAL_SEEDS,
            "channels": synth.CHANNELS,
            "reporting_threshold": synth.REPORTING_THRESHOLD,
        },
        "accounts": accounts,
        "txns": txns,
        "rings": rings,
        "clusters": cluster_rows,
        "metrics": {"sweep": sweep, "ap": ap, "at_operating_point": at, "failure": failure},
    }

    if with_layout:
        focus = focus_set(final, chosen)
        fid = sorted(focus)
        fidx = [index[a] for a in fid]
        fmap = {a: i for i, a in enumerate(fid)}
        fedges = [[fmap[t["s"]], fmap[t["d"]]] for t in world.txns
                  if t["s"] in fmap and t["d"] in fmap and t["s"] != t["d"]]
        data["focus"] = fidx
        data["layout_focus"] = layout.component_layout(len(fidx), fedges, seed=seed)
        alledges = [[index[t["s"]], index[t["d"]]] for t in world.txns if t["s"] != t["d"]]
        data["layout_all"] = layout.force_layout(len(aids), alledges, seed=seed)
    return data, world, feats, final, labels, at


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--no-layout", action="store_true")
    ap.add_argument("--out", default="docs/data.json")
    ap.add_argument("--results", default="results")
    args = ap.parse_args()

    t0 = time.time()
    print("building calibration worlds", CALIB_SEEDS)
    calib = []
    for s in CALIB_SEEDS:
        world, feats, meta = build(s)
        calib.append((s, world, feats))
        print("  seed %d: %d accounts, %d txns, %d planted"
              % (s, meta["n_accounts"], meta["n_txns"],
                 sum(a["label"] for a in world.accounts.values())))

    all_feats = [feats[a] for _, _, feats in calib for a in feats]
    mean, std = score.fit_scaler(all_feats)
    rows, labels = [], []
    for _, world, feats in calib:
        for a in sorted(world.accounts):
            rows.append(score.standardize(feats[a], mean, std))
            labels.append(world.accounts[a]["label"])
    model = score.fit_logreg(rows, labels)
    print("model fitted on %d accounts (%d planted)" % (len(rows), sum(labels)))

    # pick propagation strength and threshold on calibration data only
    best = None
    for alpha in ALPHAS:
        f1s, rows_at = [], []
        for _, world, feats in calib:
            base, final, neigh, _ = score_all(world, feats, model, mean, std, alpha)
            lab = labels_of(world)
            r = evaluate.best_threshold(final, lab, world.rings)
            f1s.append(r["f1"])
            rows_at.append(r)
        mean_f1 = sum(f1s) / len(f1s)
        if best is None or mean_f1 > best[1]:
            best = (alpha, mean_f1, rows_at)
    alpha = best[0]
    chosen = sum(r["threshold"] for r in best[2]) / len(best[2])
    print("alpha=%.1f  calibration mean F1=%.3f  threshold=%.3f" % (alpha, best[1], chosen))

    if args.seed is not None:
        data, world, feats, final, lab, at = payload(
            args.seed, model, mean, std, alpha, chosen, with_layout=not args.no_layout)
        print(json.dumps(at, indent=2)[:1500])
        return

    # ablations, measured on held-out seeds
    ablations = {}
    variants = {
        "full": (alpha, ()),
        "no_propagation": (0.0, ()),
        "no_device_feature": (alpha, ("device_share",)),
    }
    for name, (al, drop) in variants.items():
        if drop:
            keys = [k for k in score.KEYS if k not in drop]
            idx = [score.KEYS.index(k) for k in keys]
            sub_rows = [[r[i] for i in idx] for r in rows]
            m2 = score.fit_logreg(sub_rows, labels)
        else:
            m2 = model
        precs, recs, f1s, aps = [], [], [], []
        for s in EVAL_SEEDS:
            world, feats, _ = build(s)
            if drop:
                keys = [k for k in score.KEYS if k not in drop]
                idx2 = [score.KEYS.index(k) for k in keys]
                rws = [[score.standardize(feats[a], mean, std)[i] for i in idx2]
                       for a in sorted(world.accounts)]
                zs = score.logits(m2, rws)
                aids = sorted(world.accounts)
                base = {a: score.sigmoid(z) for a, z in zip(aids, zs)}
                neigh = score.neighbor_risk(base, world.txns)
                final = score.propagate(base, neigh, al)
            else:
                base, final, neigh, _ = score_all(world, feats, m2, mean, std, al)
            lab = labels_of(world)
            thr = evaluate.best_threshold(final, lab, world.rings, target_precision=0.5)["threshold"]
            row = evaluate.at_threshold(final, lab, thr, world.rings)
            precs.append(row["precision"])
            recs.append(row["recall"])
            f1s.append(row["f1"])
            aps.append(evaluate.average_precision(final, lab))
        ablations[name] = {
            "precision": round(sum(precs) / len(precs), 3),
            "recall": round(sum(recs) / len(recs), 3),
            "f1": round(sum(f1s) / len(f1s), 3),
            "ap": round(sum(aps) / len(aps), 3),
        }
        print("ablation %-18s P=%.3f R=%.3f F1=%.3f AP=%.3f" % (
            name, ablations[name]["precision"], ablations[name]["recall"],
            ablations[name]["f1"], ablations[name]["ap"]))

    display_seed = EVAL_SEEDS[0]
    data, world, feats, final, lab, at = payload(
        display_seed, model, mean, std, alpha, chosen, with_layout=not args.no_layout)

    # held-out aggregate across every evaluation seed
    per_seed = []
    aps = []
    for s in EVAL_SEEDS:
        if s == display_seed:
            per_seed.append(at)
            aps.append(evaluate.average_precision(final, lab))
            continue
        w2, f2, _ = build(s)
        _, fin2, _, _ = score_all(w2, f2, model, mean, std, alpha)
        lab2 = labels_of(w2)
        per_seed.append(evaluate.at_threshold(fin2, lab2, chosen, w2.rings))
        aps.append(evaluate.average_precision(fin2, lab2))

    def agg(field):
        vals = [r[field] for r in per_seed]
        return {"mean": round(sum(vals) / len(vals), 3), "min": round(min(vals), 3),
                "max": round(max(vals), 3)}

    data["metrics"]["held_out"] = {
        "seeds": EVAL_SEEDS,
        "precision": agg("precision"), "recall": agg("recall"), "f1": agg("f1"),
        "fpr": agg("fpr"), "alerts_per_10k": agg("alerts_per_10k"),
        "rings_detected": agg("rings_detected"),
        "rings_fully_traced": agg("rings_fully_traced"),
        "ap_mean": round(sum(aps) / len(aps), 4),
        "per_seed": per_seed,
    }
    data["metrics"]["ablations"] = ablations

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))
    # the app loads data.js so it also works when index.html is opened from disk
    with open(os.path.join(os.path.dirname(args.out), "data.js"), "w") as fh:
        fh.write("window.MULEGRAPH_DATA=")
        json.dump(data, fh, separators=(",", ":"))
        fh.write(";\n")

    os.makedirs(args.results, exist_ok=True)
    with open(os.path.join(args.results, "metrics.json"), "w") as fh:
        json.dump({"meta": data["meta"], "held_out": data["metrics"]["held_out"],
                   "ablations": ablations, "operating_point": at}, fh, indent=2)

    print("\nheld-out operating point (seed %d, threshold %.3f)" % (display_seed, chosen))
    for k in ("precision", "recall", "f1", "fpr", "alerts_per_10k",
              "rings_detected", "rings_fully_traced", "tp", "fp", "fn"):
        print("  %-20s %s" % (k, at[k]))
    print("  AP                  %s" % data["metrics"]["ap"])
    print("  by pattern: %s" % json.dumps(at["pattern_recall"]))
    print("wrote %s (%.1f KB) in %.1fs" % (
        args.out, os.path.getsize(args.out) / 1024.0, time.time() - t0))


if __name__ == "__main__":
    main()
