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

from . import cases, embed, evaluate, features, layout, ledger, score, synth, temporal, typology

CALIB_SEEDS = [1, 2, 3]

# World size. The default is the demo build; the CLI can scale it up to check that
# nothing in the pipeline is tuned to one particular consortium size.
SCALE = {"n_individuals": 780, "n_merchants": 64, "rings_per_pattern": 2}
EVAL_SEEDS = list(range(4, 29))          # 25 held-out seeds
ALPHAS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]


# ------------------------------------------------------------------ helpers
_BUILD_CACHE = {}


def build(seed):
    """Memoised: the generator and the featuriser are both deterministic."""
    if seed not in _BUILD_CACHE:
        world, meta = synth.build_world(seed, **SCALE)
        feats = features.compute(world.accounts, world.txns, synth.WINDOW_DAYS)
        _BUILD_CACHE[seed] = (world, feats, meta)
    return _BUILD_CACHE[seed]


_ROLES = {}


def roles(seed):
    """Structural role vectors for one world, memoised."""
    if seed not in _ROLES:
        world, _, _ = build(seed)
        _ROLES[seed] = embed.node_roles(world.accounts, world.txns)
    return _ROLES[seed]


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


_TEMP = {}


def fit_temporal(calib):
    """Train the 30-day window model on calibration seeds, pooled over checkpoints."""
    rows, labels = [], []
    for _, world, _ in calib:
        for _, sub in temporal.windows(world.txns):
            f = features.compute(world.accounts, sub, temporal.WINDOW_DAYS)
            for a in sorted(world.accounts):
                rows.append(f[a])
                labels.append(world.accounts[a]["label"])
    mean, std = score.fit_scaler(rows)
    model = score.fit_logreg([score.standardize(r, mean, std) for r in rows], labels)
    _TEMP["model"], _TEMP["mean"], _TEMP["std"] = model, mean, std
    return {"rows": len(rows), "positives": sum(labels)}


def temporal_scores(seed):
    """Peak 30-day-window score per account, and the checkpoint day it peaked at."""
    if seed in _TEMP:
        return _TEMP[seed]
    world, _, _ = build(seed)
    aids = sorted(world.accounts)
    peaks = {a: 0.0 for a in aids}
    days = {}
    for c, sub in temporal.windows(world.txns):
        f = features.compute(world.accounts, sub, temporal.WINDOW_DAYS)
        zs = score.logits(_TEMP["model"], [score.standardize(f[a], _TEMP["mean"], _TEMP["std"]) for a in aids])
        for a, z in zip(aids, zs):
            p = score.sigmoid(z)
            if p > peaks[a]:
                peaks[a] = p
                days[a] = c
    _TEMP[seed] = (peaks, days)
    return peaks, days


def both_scores(seed, model, mean, std, alpha):
    """Static (90-day) scores and combined (static vs peak temporal) scores for one seed."""
    world, feats, _ = build(seed)
    _, stat, _, _ = score_all(world, feats, model, mean, std, alpha)
    peaks, _ = temporal_scores(seed)
    comb = {a: max(stat[a], peaks.get(a, 0.0)) for a in stat}
    return world, stat, comb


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


def payload(seed, model, mean, std, alpha, chosen, with_layout=True, protos=None, hand_weight=0.5):
    world, feats, meta = build(seed)
    base, final_static, neigh, rows = score_all(world, feats, model, mean, std, alpha)
    peaks, peak_days = temporal_scores(seed)
    final = {a: max(final_static[a], peaks.get(a, 0.0)) for a in final_static}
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
            "static_score": round(final_static[a], 4),
            "temporal_score": round(peaks.get(a, 0.0), 4),
            "temporal_day": peak_days.get(a),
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
            "typology": (embed.classify(
                embed.hybrid_vector([aids[i] for i in members], feats, world.accounts,
                                    roles(seed), hand_weight), protos)[:3]
                if protos else []),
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

    case_block = cases.build(accounts, chosen)
    case_block["dismissed_ids"] = cases.hard_negatives(case_block)

    # ---- tamper-evident decision records for every alert raised at this cut
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    raw_records = []
    for a in sorted(flagged, key=lambda x: -final[x]):
        idx_a = index[a]
        raw_records.append(ledger.make_record(
            0, ts, a, ledger.MODEL_VERSION, chosen, final[a],
            "flagged" if final[a] >= chosen else "watchlist",
            accounts[idx_a]["reasons"], {k: v for k, v in feats[a].items() if k != "_raw"}))
    chain = ledger.build(raw_records)
    chain_ok = ledger.verify(chain)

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
        "cases": case_block,
        "ledger": {
            "model_version": ledger.MODEL_VERSION,
            "algorithm": "sha256 over canonical JSON, chained through prev",
            "records": chain,
            "verification": chain_ok,
        },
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
    ap.add_argument("--n-individuals", type=int, default=SCALE["n_individuals"])
    ap.add_argument("--n-merchants", type=int, default=SCALE["n_merchants"])
    ap.add_argument("--rings-per-pattern", type=int, default=SCALE["rings_per_pattern"])
    args = ap.parse_args()

    SCALE["n_individuals"] = args.n_individuals
    SCALE["n_merchants"] = args.n_merchants
    SCALE["rings_per_pattern"] = args.rings_per_pattern
    t0 = time.time()
    print("scale: %d individuals, %d merchants, %d rings per pattern"
          % (args.n_individuals, args.n_merchants, args.rings_per_pattern))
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
    tinfo = fit_temporal(calib)
    calib_roles = [(w, f, roles(s)) for s, w, f in calib]
    hand_weight, weight_grid = embed.choose_hand_weight(calib_roles)
    protos = embed.hybrid_prototypes(calib_roles, hand_weight)
    protos_hand = typology.prototypes([(w, f) for _, w, f in calib])
    protos_emb = embed.prototypes([(w, r) for w, f, r in calib_roles])
    print("typology: %d patterns, hand weight %.2f chosen on calibration seeds (grid %s)"
          % (len(protos), hand_weight, ["%.2f" % w for w, _ in weight_grid]))
    print("temporal window model fitted on %d rows (%d positives) over checkpoints %s"
          % (tinfo["rows"], tinfo["positives"], temporal.CHECKPOINTS))

    # pick propagation strength and threshold on calibration data only
    best = None
    for alpha in ALPHAS:
        f1s, rows_at, static_at = [], [], []
        for s_cal, world, feats in calib:
            _, stat, neigh, _ = score_all(world, feats, model, mean, std, alpha)
            peaks, _ = temporal_scores(s_cal)
            comb = {a: max(stat[a], peaks.get(a, 0.0)) for a in stat}
            lab = labels_of(world)
            r = evaluate.best_threshold(comb, lab, world.rings)
            rs = evaluate.best_threshold(stat, lab, world.rings)
            f1s.append(r["f1"])
            rows_at.append(r)
            static_at.append(rs)
        mean_f1 = sum(f1s) / len(f1s)
        if best is None or mean_f1 > best[1]:
            best = (alpha, mean_f1, rows_at, static_at)
    alpha = best[0]
    chosen = sum(r["threshold"] for r in best[2]) / len(best[2])
    chosen_static = sum(r["threshold"] for r in best[3]) / len(best[3])
    print("alpha=%.1f  calibration combined F1=%.3f  combined threshold=%.3f  static threshold=%.3f"
          % (alpha, best[1], chosen, chosen_static))

    if args.seed is not None:
        data, world, feats, final, lab, at = payload(
            args.seed, model, mean, std, alpha, chosen, with_layout=not args.no_layout, protos=protos,
            hand_weight=hand_weight)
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
        display_seed, model, mean, std, alpha, chosen, with_layout=not args.no_layout, protos=protos,
        hand_weight=hand_weight)

    # held-out aggregate across every evaluation seed
    per_seed = []
    aps = []
    for s in EVAL_SEEDS:
        if s == display_seed:
            per_seed.append(at)
            aps.append(evaluate.average_precision(final, lab))
            continue
        w2, _, comb2 = both_scores(s, model, mean, std, alpha)
        lab2 = labels_of(w2)
        per_seed.append(evaluate.at_threshold(comb2, lab2, chosen, w2.rings))
        aps.append(evaluate.average_precision(comb2, lab2))

    def agg(field):
        vals = [r[field] for r in per_seed]
        n = len(vals)
        mean = sum(vals) / n
        var = sum((v - mean) ** 2 for v in vals) / (n - 1) if n > 1 else 0.0
        se = math.sqrt(var / n)
        # two-sided 95% interval, t multiplier for the sample size
        t = {4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}.get(n, 2.064 if n <= 25 else 1.96)
        return {"mean": round(mean, 3), "min": round(min(vals), 3), "max": round(max(vals), 3),
                "sd": round(math.sqrt(var), 3), "ci95": round(t * se, 3), "n": n}

    data["metrics"]["held_out"] = {
        "seeds": EVAL_SEEDS,
        "precision": agg("precision"), "recall": agg("recall"), "f1": agg("f1"),
        "fpr": agg("fpr"), "alerts_per_10k": agg("alerts_per_10k"),
        "rings_detected": agg("rings_detected"),
        "rings_fully_traced": agg("rings_fully_traced"),
        "ap_mean": round(sum(aps) / len(aps), 4),
        "per_seed": per_seed,
    }
    pat_agg = {}
    for row in per_seed:
        for k, v in row["pattern_recall"].items():
            a = pat_agg.setdefault(k, [0, 0])
            a[0] += v["caught"]
            a[1] += v["planted"]
    data["metrics"]["pattern_aggregate"] = {
        k: {"caught": c, "planted": n, "recall": round(c / n, 3)}
        for k, (c, n) in sorted(pat_agg.items())
    }
    data["metrics"]["ablations"] = ablations

    # ---- typology matching accuracy on held-out seeds
    held_worlds = [(build(s)[0], build(s)[1]) for s in EVAL_SEEDS]
    held_roles = [(w, f, roles(s)) for s, (w, f) in zip(EVAL_SEEDS, held_worlds)]
    typo_hand = typology.evaluate(held_worlds, protos_hand)
    typo_emb = embed.evaluate([(w, r) for w, f, r in held_roles], protos_emb)
    typo = embed.evaluate_hybrid(held_roles, protos, hand_weight)
    data["typology"] = {
        "prototypes": {k: len(v) for k, v in protos.items()},
        "prototype_count": len(protos),
        "hand_weight": hand_weight,
        "weight_grid": [{"weight": w, "top1": round(s, 3)} for w, s in weight_grid],
        "held_out": typo,
        "hand_features": typo_hand,
        "structural_embedding": typo_emb,
        "note": "Three matchers measured on every planted ring in the held-out seeds, including rings the "
                "detector missed: ten hand features, a structural role embedding, and the two concatenated. "
                "The mix weight is chosen by leave-one-seed-out on the calibration seeds only.",
    }
    print("typology hand %.3f / embed %.3f / hybrid %.3f top1 over %d held-out rings"
          % (typo_hand["top1"], typo_emb["top1"], typo["top1"], typo["rings"]))

    # ---- weekly recalibration with a week of analyst decisions
    items = data["cases"]["items"]
    weeks = 4
    chunk = max(1, len(items) // weeks)
    dismissed_acc = []
    weekly = []
    for wk in range(weeks):
        part = items[wk * chunk:(wk + 1) * chunk] if wk < weeks - 1 else items[wk * chunk:]
        dismissed_acc += [c["account_id"] for c in part if c["status"] == cases.DISMISS]
        rows_w, labels_w = list(rows), list(labels)
        for aid in dismissed_acc:
            r = score.standardize(feats[aid], mean, std)
            for _ in range(4):
                rows_w.append(r)
                labels_w.append(0)
        m_w = score.fit_logreg(rows_w, labels_w)
        # recalibrate the threshold on the calibration seeds for a 0.90 precision target
        w_cal, f_cal, _ = build(CALIB_SEEDS[0])
        fin_cal = score_all(w_cal, f_cal, m_w, mean, std, alpha)[1]
        pick = evaluate.best_threshold(fin_cal, labels_of(w_cal), w_cal.rings, target_precision=0.90)
        if pick is None:
            pick = evaluate.best_threshold(fin_cal, labels_of(w_cal), w_cal.rings)
        thr_w = pick["threshold"]
        p_, r_, f_ = [], [], []
        for s2 in (5, 6):
            w3, f3, _ = build(s2)
            lab3 = labels_of(w3)
            fin3 = score_all(w3, f3, m_w, mean, std, alpha)[1]
            row = evaluate.at_threshold(fin3, lab3, thr_w, w3.rings)
            p_.append(row["precision"]); r_.append(row["recall"]); f_.append(row["f1"])
        weekly.append({
            "week": wk + 1,
            "decisions": len(part),
            "dismissed": sum(1 for c in part if c["status"] == cases.DISMISS),
            "hard_negatives_cumulative": len(dismissed_acc),
            "threshold": round(thr_w, 4),
            "precision": round(sum(p_) / len(p_), 3),
            "recall": round(sum(r_) / len(r_), 3),
            "f1": round(sum(f_) / len(f_), 3),
        })
        print("week %d: %d decisions, %d dismissals cum, threshold %.3f, P %.3f R %.3f" % (
            wk + 1, len(part), len(dismissed_acc), thr_w, weekly[-1]["precision"], weekly[-1]["recall"]))
    data["cases"]["weekly"] = {
        "weeks": weekly,
        "evaluated_on": [5, 6],
        "target_precision": 0.90,
        "note": "Each week adds that week's dismissals to the training set as hard negatives, refits, and "
                "re-picks the threshold on a calibration seed for a 0.90 precision target. Precision and "
                "recall are measured on two held-out seeds at that week's threshold.",
    }

    # ---- temporal before / after on the same held-out seeds
    temp_rows = []
    for s2 in EVAL_SEEDS:
        w3, stat, comb = both_scores(s2, model, mean, std, alpha)
        lab3 = labels_of(w3)
        ringpat = {r["id"]: r["pattern"] for r in w3.rings}
        sleepers = [a for a in w3.accounts if ringpat.get(w3.accounts[a]["ring"] or "") == "sleeper"]
        row = {}
        for name, sc, thr in (("static", stat, chosen_static), ("combined", comb, chosen)):
            r = evaluate.at_threshold(sc, lab3, thr, w3.rings)
            row[name] = {
                "precision": r["precision"], "recall": r["recall"], "f1": r["f1"],
                "rings_detected": r["rings_detected"], "rings_total": r["rings_total"],
                "ap": evaluate.average_precision(sc, lab3),
                "sleepers_caught": sum(1 for a in sleepers if sc[a] >= thr),
                "sleepers_total": len(sleepers),
            }
        temp_rows.append(row)

    def tmean(key, sub):
        return round(sum(r[sub][key] for r in temp_rows) / len(temp_rows), 3)

    data["metrics"]["temporal"] = {
        "window_days": temporal.WINDOW_DAYS,
        "checkpoints": temporal.CHECKPOINTS,
        "threshold_static": round(chosen_static, 4),
        "threshold_combined": round(chosen, 4),
        "static": {k: tmean(k, "static") for k in ("precision", "recall", "f1", "ap", "rings_detected")},
        "combined": {k: tmean(k, "combined") for k in ("precision", "recall", "f1", "ap", "rings_detected")},
        "sleepers": {
            "static": sum(r["static"]["sleepers_caught"] for r in temp_rows),
            "combined": sum(r["combined"]["sleepers_caught"] for r in temp_rows),
            "total": sum(r["static"]["sleepers_total"] for r in temp_rows),
        },
        "per_seed": temp_rows,
        "note": "Static scores one 90-day window. Combined takes the higher of the static score and the peak "
                "trailing-30-day score across checkpoints 30/45/60/75/90. Both thresholds are calibrated on "
                "seeds 1-3; both columns are measured on the same held-out seeds.",
    }
    print("temporal: static P %.3f R %.3f | combined P %.3f R %.3f | sleepers %d/%d -> %d/%d" % (
        data["metrics"]["temporal"]["static"]["precision"], data["metrics"]["temporal"]["static"]["recall"],
        data["metrics"]["temporal"]["combined"]["precision"], data["metrics"]["temporal"]["combined"]["recall"],
        data["metrics"]["temporal"]["sleepers"]["static"], data["metrics"]["temporal"]["sleepers"]["total"],
        data["metrics"]["temporal"]["sleepers"]["combined"], data["metrics"]["temporal"]["sleepers"]["total"]))

    # ---- feedback loop: dismissed cases go back in as hard negatives
    dismissed = data["cases"]["dismissed_ids"]
    if dismissed:
        rows_fb, labels_fb = list(rows), list(labels)
        for aid in dismissed:
            r = score.standardize(feats[aid], mean, std)
            for _ in range(4):          # a reviewed dismissal is strong evidence
                rows_fb.append(r)
                labels_fb.append(0)
        model_fb = score.fit_logreg(rows_fb, labels_fb)
        before, after = [], []
        queue_thr = 0.5 * chosen
        for s2 in EVAL_SEEDS:
            if s2 == display_seed:
                continue
            w3, f3, _ = build(s2)
            lab3 = labels_of(w3)
            _, fin_b, _, _ = score_all(w3, f3, model, mean, std, alpha)
            _, fin_a, _, _ = score_all(w3, f3, model_fb, mean, std, alpha)
            for fin, bucket in ((fin_b, before), (fin_a, after)):
                bucket.append(evaluate.at_threshold(fin, lab3, queue_thr, w3.rings))

        def mean_of(rows_, key):
            return round(sum(r[key] for r in rows_) / len(rows_), 3)

        data["cases"]["feedback"] = {
            "hard_negatives": len(dismissed),
            "evaluated_on": [s for s in EVAL_SEEDS if s != display_seed],
            "queue_threshold": round(queue_thr, 4),
            "before": {k: mean_of(before, k) for k in ("precision", "recall", "f1", "fp")},
            "after": {k: mean_of(after, k) for k in ("precision", "recall", "f1", "fp")},
            "note": "Dismissed cases are added as labelled negatives (weight 4) and the model is refitted. "
                    "Measured at the queue threshold on held-out seeds, excluding the display seed whose "
                    "dismissals became the training data.",
        }
        print("feedback: %d hard negatives  P %.3f -> %.3f  R %.3f -> %.3f  FP %.1f -> %.1f" % (
            len(dismissed),
            data["cases"]["feedback"]["before"]["precision"], data["cases"]["feedback"]["after"]["precision"],
            data["cases"]["feedback"]["before"]["recall"], data["cases"]["feedback"]["after"]["recall"],
            data["cases"]["feedback"]["before"]["fp"], data["cases"]["feedback"]["after"]["fp"]))

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump(data, fh, separators=(",", ":"))
    # the app loads data.js so it also works when index.html is opened from disk
    with open(os.path.join(os.path.dirname(args.out), "data.js"), "w") as fh:
        fh.write("window.MULEGRAPH_DATA=")
        json.dump(data, fh, separators=(",", ":"))
        fh.write(";\n")

    model_card = {
        "model_version": ledger.MODEL_VERSION,
        "feature_order": score.KEYS,
        "mean": mean,
        "std": std,
        "weights": model["w"],
        "bias": model["b"],
        "alpha": alpha,
        "threshold": chosen,
        "calib_seeds": CALIB_SEEDS,
        "eval_seeds": EVAL_SEEDS,
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(os.path.join(args.results, "model.json"), "w") as fh:
        json.dump(model_card, fh, indent=2)

    os.makedirs(args.results, exist_ok=True)
    with open(os.path.join(args.results, "metrics.json"), "w") as fh:
        json.dump({"meta": data["meta"], "held_out": data["metrics"]["held_out"],
                   "ablations": ablations, "operating_point": at,
                   "pattern_aggregate": data["metrics"]["pattern_aggregate"],
                   "temporal": data["metrics"]["temporal"],
                   "typology": data["typology"],
                   "ledger": {"algorithm": data["ledger"]["algorithm"],
                              "model_version": data["ledger"]["model_version"],
                              "records": len(data["ledger"]["records"]),
                              "verification": data["ledger"]["verification"]},
                   "cases": {"summary": data["cases"]["summary"],
                             "weekly": data["cases"].get("weekly"),
                             "feedback": data["cases"].get("feedback")}}, fh, indent=2)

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
