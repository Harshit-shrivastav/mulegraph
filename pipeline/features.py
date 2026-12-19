"""Account-level behavioural features.

Only the transaction ledger and account attributes are used. Ground truth
labels never touch this module: everything here is something a bank could
compute from its own records plus consortium sharing of counterparty banks.
"""

import math
from collections import defaultdict, deque

# Feature order matters: score.py and the UI both read this list.
FEATURES = [
    ("pass_through", "Pass-through ratio"),
    ("fast_hold", "Fast cash-out (short hold)"),
    ("out_fan", "Outgoing fan-out"),
    ("in_fan", "Incoming fan-in"),
    ("burst", "Burst intensity (txns / 24h)"),
    ("active_days", "Active-day coverage"),
    ("amount_match", "In/out amount matching"),
    ("struct", "Just-under-threshold share"),
    ("cycle", "Cycle membership"),
    ("device_share", "Shared device cluster"),
    ("thin_kyc", "Thin KYC"),
    ("young", "Account youth"),
    ("cross_bank", "Cross-bank spread"),
    ("dormant_wake", "Dormant-then-burst"),
    ("counterparty_focus", "Counterparty concentration"),
]

LABELS = {k: lbl for k, lbl in FEATURES}

MIN_CYCLE_AMOUNT = 20000
STRUCT_LO, STRUCT_HI = 0.90 * 50000, 50000


def _fifo_holds(inflows, outflows):
    """Match outflows against the oldest unmatched inflow (FIFO) -> hold minutes."""
    holds = []
    q = deque()
    i = j = 0
    while j < len(outflows):
        t_out, a_out = outflows[j]
        while i < len(inflows) and inflows[i][0] <= t_out:
            q.append([inflows[i][0], inflows[i][1]])
            i += 1
        remaining = a_out
        first_in = None
        while remaining > 0 and q:
            t_in, a_in = q[0]
            if first_in is None:
                first_in = t_in
            take = min(remaining, a_in)
            remaining -= take
            q[0][1] -= take
            if q[0][1] <= 0:
                q.popleft()
        if first_in is not None:
            holds.append(t_out - first_in)
        j += 1
    return holds


def _find_cycles(edges, max_len=4):
    """Accounts that sit on a short money loop with similar amounts."""
    adj = defaultdict(list)
    for s, d, a, t in edges:
        if a >= MIN_CYCLE_AMOUNT:
            adj[s].append((d, a))
    found = set()
    for start in list(adj):
        stack = [(start, [start], [])]
        while stack:
            node, path, amts = stack.pop()
            if len(path) > max_len:
                continue
            for nxt, amt in adj.get(node, ()):
                if nxt == start and len(path) >= 3:
                    if amts and all(abs(a - amt) <= 0.15 * max(a, amt) for a in amts):
                        found.update(path)
                elif nxt not in path and len(path) < max_len:
                    stack.append((nxt, path + [nxt], amts + [amt]))
    return found


def compute(accounts, txns, window_days):
    """Return {account_id: {feature: value}} plus a few raw facts for the UI."""
    acc = {aid: a for aid, a in accounts.items()}
    inflow = defaultdict(list)
    outflow = defaultdict(list)
    in_amt = defaultdict(float)
    out_amt = defaultdict(float)
    in_parties = defaultdict(set)
    out_parties = defaultdict(set)
    party_banks = defaultdict(set)
    party_volume = defaultdict(lambda: defaultdict(float))
    day_counts = defaultdict(lambda: defaultdict(int))
    all_times = defaultdict(list)
    struct_cnt = defaultdict(int)
    txn_cnt = defaultdict(int)
    device_users = defaultdict(set)

    edges = []
    for t in txns:
        s, d, a = t["s"], t["d"], t["a"]
        if s not in acc or d not in acc:
            continue
        edges.append((s, d, a, t["t"]))
        day = t["t"] // 1440
        in_amt[d] += a
        out_amt[s] += a
        inflow[d].append((t["t"], a))
        outflow[s].append((t["t"], a))
        in_parties[d].add(s)
        out_parties[s].add(d)
        party_banks[d].add(acc[s]["bank"])
        party_banks[s].add(acc[d]["bank"])
        party_volume[s][d] += a
        party_volume[d][s] += a
        day_counts[s][day] += 1
        day_counts[d][day] += 1
        all_times[s].append(t["t"])
        all_times[d].append(t["t"])
        txn_cnt[s] += 1
        txn_cnt[d] += 1
        if STRUCT_LO <= a < STRUCT_HI:
            struct_cnt[s] += 1
            struct_cnt[d] += 1

    for aid, a in acc.items():
        device_users[a["device"]].add(aid)

    cycle_nodes = _find_cycles(edges)

    feats = {}
    for aid, a in acc.items():
        ins = sorted(inflow.get(aid, []))
        outs = sorted(outflow.get(aid, []))
        holds = _fifo_holds(ins, outs)
        holds.sort()
        median_hold = holds[len(holds) // 2] if holds else None

        ia, oa = in_amt.get(aid, 0.0), out_amt.get(aid, 0.0)
        pass_through = (min(ia, oa) / max(ia, oa)) if max(ia, oa) > 0 else 0.0

        days = day_counts.get(aid, {})
        active_day_ratio = len(days) / float(window_days)
        burst = max(days.values()) if days else 0

        times = sorted(all_times.get(aid, []))
        gap_days = 0.0
        if len(times) > 1:
            gaps = [(times[i + 1] - times[i]) / 1440.0 for i in range(len(times) - 1)]
            gap_days = max(gaps)

        # Does each outflow equal what pooled into the account just before it?
        # Layering moves ~95% of the pooled inflow within hours.
        match = 0.0
        if ins and outs:
            vals = []
            for t_out, a_out in outs[-12:]:
                pooled = sum(a for t_in, a in ins if t_out - 2880 <= t_in <= t_out)
                if pooled > 0:
                    vals.append(max(0.0, 1.0 - abs(a_out - pooled) / max(a_out, pooled, 1.0)))
            if vals:
                match = sum(vals) / len(vals)

        n_txn = max(txn_cnt.get(aid, 0), 1)
        focus = 0.0
        if aid in party_volume and party_volume[aid]:
            focus = max(party_volume[aid].values()) / max(sum(party_volume[aid].values()), 1)

        feats[aid] = {
            "pass_through": round(pass_through, 4),
            "fast_hold": round(1.0 / (1.0 + (median_hold if median_hold is not None else 1e6) / 60.0), 4),
            "out_fan": math.log1p(len(out_parties.get(aid, ()))),
            "in_fan": math.log1p(len(in_parties.get(aid, ()))),
            "burst": math.log1p(burst),
            "active_days": round(active_day_ratio, 4),
            "amount_match": round(match, 4),
            "struct": struct_cnt.get(aid, 0) / n_txn,
            "cycle": 1.0 if aid in cycle_nodes else 0.0,
            "device_share": math.log1p(max(0, len(device_users[a["device"]]) - 1)),
            "thin_kyc": 1.0 if a["kyc"] == "minimal" else 0.0,
            "young": 1.0 / (1.0 + a["age_days"] / 60.0),
            "cross_bank": math.log1p(max(0, len(party_banks.get(aid, ())) - 1)),
            # Dormancy is a shape, not a switch: a month of silence followed by a
            # burst. The earlier binary (gap >= 45 days and burst >= 10) never fired
            # on any planted dormant-burst ring, so it was a dead feature.
            "dormant_wake": round(min(1.0, gap_days / 30.0) * min(1.0, burst / 8.0), 4),
            "counterparty_focus": round(focus, 4),
            "_raw": {
                "in_amt": int(ia),
                "out_amt": int(oa),
                "in_cnt": len(ins),
                "out_cnt": len(outs),
                "in_parties": len(in_parties.get(aid, ())),
                "out_parties": len(out_parties.get(aid, ())),
                "median_hold_min": None if median_hold is None else int(median_hold),
                "max_gap_days": round(gap_days, 1),
                "active_days": len(days),
                "burst_day": burst,
                "txns": txn_cnt.get(aid, 0),
                "struct_cnt": struct_cnt.get(aid, 0),
                "device_users": len(device_users[a["device"]]),
            },
        }
    return feats
