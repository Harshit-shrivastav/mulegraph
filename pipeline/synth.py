"""Synthetic cross-bank transaction graph with planted mule networks.

Everything here is fictional: made-up banks, made-up account ids, no personal data.
A run produces three things:
  * accounts  - who exists (bank, tenure, KYC level, device id)
  * txns      - the money movements, as (minute, src, dst, amount, channel)
  * rings     - the ground truth a bank would never see: which accounts were planted
                as mules, which ring they belong to, and which pattern was used.

The generator is deterministic: same seed -> byte-identical output.
"""

import random

BANKS = [
    "Aranya Bank",
    "Bharat Commercial Bank",
    "Coromandel Bank",
    "Deccan Trust",
    "Eastern Union Bank",
    "Fenwick Bank",
]

CHANNELS = ["UPI", "IMPS", "NEFT", "RTGS"]
CHANNEL_W = [0.62, 0.22, 0.11, 0.05]

CITIES = [
    "Ghaziabad", "Noida", "Delhi", "Jaipur", "Lucknow", "Kanpur", "Indore",
    "Bhopal", "Patna", "Kolkata", "Guwahati", "Pune", "Nagpur", "Surat",
    "Ahmedabad", "Hyderabad", "Bengaluru", "Chennai", "Kochi", "Coimbatore",
]

WINDOW_DAYS = 90
MINUTES = WINDOW_DAYS * 24 * 60

# Thresholds that structuring patterns deliberately sit just under (INR).
REPORTING_THRESHOLD = 50000
CASH_THRESHOLD = 10000


class World:
    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.seed = seed
        self.accounts = {}
        self.txns = []
        self.rings = []
        self._next_id = 1

    # ---------------------------------------------------------------- accounts
    def add_account(self, kind, bank=None, age_days=None, kyc=None, device=None,
                    ring=None, label=0, city=None):
        rng = self.rng
        aid = "ACC-%05d" % self._next_id
        self._next_id += 1
        if bank is None:
            bank = rng.choice(BANKS)
        if city is None:
            city = rng.choice(CITIES)
        if age_days is None:
            age_days = rng.randint(400, 3000)
        if kyc is None:
            kyc = "minimal" if rng.random() < 0.08 else "full"
        if device is None:
            device = "D-%04d" % rng.randint(1, 900)
        self.accounts[aid] = {
            "id": aid,
            "kind": kind,
            "bank": bank,
            "city": city,
            "age_days": age_days,
            "kyc": kyc,
            "device": device,
            "ring": ring,
            "label": label,
        }
        return aid

    def txn(self, minute, src, dst, amount, channel=None):
        rng = self.rng
        if channel is None:
            channel = rng.choices(CHANNELS, weights=CHANNEL_W)[0]
        minute = max(0, min(MINUTES - 1, int(minute)))
        self.txns.append({
            "t": minute,
            "s": src,
            "d": dst,
            "a": int(round(amount)),
            "c": channel,
        })


def _amount(rng, lo, hi):
    """Log-ish amount between lo and hi, biased low."""
    x = rng.random() ** 1.7
    return lo + (hi - lo) * x


# ---------------------------------------------------------------- background
def _background(w, n_individuals, n_merchants):
    rng = w.rng
    people = []
    for _ in range(n_individuals):
        if rng.random() < 0.12:
            people.append(w.add_account(
                "individual", age_days=rng.randint(10, 90),
                kyc="minimal" if rng.random() < 0.5 else "full"))
        else:
            people.append(w.add_account("individual"))

    merchants = {}
    # Payment aggregator: huge legitimate fan-in, T+1 settlement fan-out.
    for i in range(3):
        merchants["agg%d" % i] = w.add_account(
            "merchant", age_days=rng.randint(900, 2600), kyc="full",
            device="D-AGG%d" % i)
    # Settlement accounts for the aggregators.
    settle = [w.add_account("business", age_days=rng.randint(600, 2000), kyc="full")
              for _ in range(4)]
    # Local shops: many small credits, steady.
    shops = [w.add_account("merchant", age_days=rng.randint(500, 2500), kyc="full")
             for _ in range(n_merchants)]
    # Utility / telecom collectors: many tiny credits, monthly cadence.
    utils = [w.add_account("merchant", age_days=rng.randint(1200, 3000), kyc="full")
             for _ in range(4)]
    # Employers running payroll: one source, many beneficiaries.
    employers = [w.add_account("business", age_days=rng.randint(800, 2800), kyc="full")
                 for _ in range(8)]

    # Distributors and small D2C sellers: money in from many customers, money out
    # to suppliers a day or two later. High pass-through, entirely legitimate.
    traders = [w.add_account("business", age_days=rng.randint(300, 1500), kyc="full")
               for _ in range(45)]
    suppliers = [w.add_account("business", age_days=rng.randint(400, 2000), kyc="full")
                 for _ in range(25)]
    for tr in traders:
        for _ in range(rng.randint(40, 130)):
            w.txn(rng.randint(0, MINUTES - 1), rng.choice(people), tr,
                  _amount(rng, 300, 15000))
        for day in range(0, WINDOW_DAYS, rng.randint(1, 3)):
            w.txn(day * 1440 + rng.randint(600, 900), tr, rng.choice(suppliers),
                  _amount(rng, 20000, 300000))

    # Collection agents and business correspondents: they take money from many
    # people and hand most of it on, often in slices just under the paperwork
    # line. Legitimate, and almost a caricature of a mule ring.
    agents = [w.add_account("individual", age_days=rng.randint(200, 1200),
                            kyc="minimal" if rng.random() < 0.4 else "full")
              for _ in range(40)]
    for ag in agents:
        for _ in range(rng.randint(20, 70)):
            w.txn(rng.randint(0, MINUTES - 1), rng.choice(people), ag,
                  _amount(rng, 2000, 48000))
        for day in range(0, WINDOW_DAYS, rng.randint(1, 2)):
            if rng.random() < 0.7:
                w.txn(day * 1440 + rng.randint(500, 800), ag, rng.choice(people),
                      _amount(rng, 10000, 49000))
        if rng.random() < 0.5:
            w.txn(rng.randint(0, MINUTES - 1), ag, rng.choice(people),
                  _amount(rng, 5000, 60000))

    # Individual-to-individual and individual-to-merchant traffic.
    for p in people:
        peers = rng.sample(people, min(len(people), rng.randint(2, 6)))
        for q in peers:
            if q == p:
                continue
            n = rng.randint(1, 4)
            for _ in range(n):
                w.txn(rng.randint(0, MINUTES - 1), p, q, _amount(rng, 200, 9000))
        shop = rng.choice(shops)
        for _ in range(rng.randint(2, 8)):
            w.txn(rng.randint(0, MINUTES - 1), p, shop, _amount(rng, 80, 2200))
        agg = rng.choice(list(merchants.values()))
        if rng.random() < 0.55:
            for _ in range(rng.randint(1, 5)):
                w.txn(rng.randint(0, MINUTES - 1), p, agg, _amount(rng, 120, 3500))
        if rng.random() < 0.3:
            w.txn(rng.randint(0, MINUTES - 1), p, rng.choice(utils),
                  _amount(rng, 90, 900))

    # Aggregator settlement, next day, in three sweeps a day.
    for aid in merchants.values():
        for day in range(1, WINDOW_DAYS):
            if rng.random() < 0.9:
                w.txn(day * 1440 + rng.randint(600, 700), aid,
                      rng.choice(settle), _amount(rng, 400000, 2500000), "RTGS")

    # Payroll on the 1st and 16th.
    for e in employers:
        for day in (1, 16, 31, 46, 61, 76):
            for p in rng.sample(people, rng.randint(40, 90)):
                w.txn(day * 1440 + rng.randint(540, 620), e, p,
                      _amount(rng, 12000, 95000), "NEFT")

    return (people,
            list(merchants.values()) + shops + utils + settle + employers + traders + suppliers + agents)


# ---------------------------------------------------------------- mule rings
def _ring_accounts(w, n, ring_id, profile="fresh", bank_spread=True):
    """The two mule kits a bank actually meets.

    fresh  - newly opened, thin KYC, a couple of shared devices. Loud, easy.
    rented - aged, fully KYC'd accounts with their own devices and a little
             ordinary history, bought or borrowed from real people. Quiet, and
             the only thing that gives them away is how the money moves.
    """
    rng = w.rng
    devices = ["D-R%s-%d" % (ring_id, i) for i in range(2)]
    out = []
    for i in range(n):
        bank = BANKS[i % len(BANKS)] if bank_spread else None
        if profile == "fresh":
            out.append(w.add_account(
                "individual", bank=bank, age_days=rng.randint(4, 40),
                kyc="minimal" if rng.random() < 0.75 else "full",
                device=rng.choice(devices), ring=ring_id, label=1))
        else:
            out.append(w.add_account(
                "individual", bank=bank, age_days=rng.randint(300, 1500),
                kyc="full", device="D-%04d" % rng.randint(901, 4000),
                ring=ring_id, label=1))
    return out


def _prehistory(w, people, acct, until, n=None):
    """A little ordinary traffic so an account does not look brand new."""
    rng = w.rng
    n = n or rng.randint(3, 8)
    for _ in range(n):
        other = rng.choice(people)
        w.txn(rng.randint(0, max(1, until - 1440)), acct, other, _amount(rng, 150, 4000))
        if rng.random() < 0.6:
            w.txn(rng.randint(0, max(1, until - 1440)), other, acct, _amount(rng, 500, 12000))


def _ring_chain(w, people, idx, profile="fresh"):
    """Layered pass-through: A -> B -> C -> D, each hop keeps almost nothing."""
    rng = w.rng
    rid = "R%02d" % idx
    hops = rng.randint(3, 5)
    members = _ring_accounts(w, hops, rid, profile)
    victims = rng.sample(people, rng.randint(6, 14))
    start = rng.randint(2 * 1440, MINUTES - 3 * 1440)
    total = 0
    for v in victims:
        amt = _amount(rng, 4000, 38000)
        w.txn(start + rng.randint(0, 90), v, members[0], amt)
        total += amt
    t = start + rng.randint(95, 240)
    carried = total * rng.uniform(0.90, 0.97)
    slow = rng.random() < 0.35
    for i in range(len(members) - 1):
        w.txn(t, members[i], members[i + 1], carried)
        carried *= rng.uniform(0.75, 0.95) if slow else rng.uniform(0.90, 0.97)
        t += rng.randint(180, 4320) if slow else rng.randint(6, 45)
    # Cash out: the last hop splits into ATM-style withdrawals and transfers.
    outs = rng.sample(people, rng.randint(3, 6))
    left = carried
    for o in outs[:-1]:
        amt = left * rng.uniform(0.2, 0.4)
        w.txn(t + rng.randint(10, 90), members[-1], o, amt)
        left -= amt
    w.txn(t + rng.randint(100, 200), members[-1], outs[-1], left)
    w.rings.append({"id": rid, "pattern": "chain", "members": members,
                    "victims": victims, "start": start})


def _ring_fan_in_chain(w, people, idx, profile="fresh"):
    """Many victims -> collector -> two hops -> cash-out."""
    rng = w.rng
    rid = "R%02d" % idx
    members = _ring_accounts(w, 3, rid, profile)
    victims = rng.sample(people, rng.randint(14, 30))
    start = rng.randint(2 * 1440, MINUTES - 3 * 1440)
    total = 0
    for v in victims:
        amt = _amount(rng, 3000, 26000)
        w.txn(start + rng.randint(0, 300), v, members[0], amt)
        total += amt
    t = start + rng.randint(320, 500)
    w.txn(t, members[0], members[1], total * rng.uniform(0.93, 0.98))
    w.txn(t + rng.randint(10, 40), members[1], members[2],
          total * rng.uniform(0.85, 0.92))
    outs = rng.sample(people, rng.randint(4, 8))
    left = total * 0.85
    for o in outs[:-1]:
        amt = left * rng.uniform(0.15, 0.3)
        w.txn(t + rng.randint(60, 180), members[2], o, amt)
        left -= amt
    w.txn(t + rng.randint(200, 320), members[2], outs[-1], left)
    w.rings.append({"id": rid, "pattern": "fan_in_chain", "members": members,
                    "victims": victims, "start": start})


def _ring_fan_out_cashout(w, people, idx, profile="fresh"):
    """One big credit, then a quick split into many low-KYC cash-out accounts."""
    rng = w.rng
    rid = "R%02d" % idx
    members = _ring_accounts(w, 1, rid, profile)
    mule = members[0]
    feeders = rng.sample(people, rng.randint(1, 2))
    start = rng.randint(2 * 1440, MINUTES - 2 * 1440)
    total = 0
    for f in feeders:
        amt = _amount(rng, 90000, 400000)
        w.txn(start, f, mule, amt)
        total += amt
    outs = rng.sample(people, rng.randint(8, 14))
    left = total * 0.95
    t = start + rng.randint(5, 40)
    for o in outs[:-1]:
        amt = left * rng.uniform(0.06, 0.14)
        w.txn(t + rng.randint(0, 200), mule, o, amt)
        left -= amt
    w.txn(t + rng.randint(220, 400), mule, outs[-1], left)
    w.rings.append({"id": rid, "pattern": "fan_out_cashout", "members": members,
                    "victims": feeders, "start": start})


def _ring_cycle(w, people, idx, profile="fresh"):
    """Round-tripping: money returns to where it started, minus a cut."""
    rng = w.rng
    rid = "R%02d" % idx
    members = _ring_accounts(w, rng.randint(3, 4), rid, profile)
    start = rng.randint(2 * 1440, MINUTES - 4 * 1440)
    amt = _amount(rng, 60000, 220000)
    t = start
    for _ in range(rng.randint(2, 3)):
        cur = amt
        for i in range(len(members)):
            nxt = members[(i + 1) % len(members)]
            w.txn(t, members[i], nxt, cur)
            cur *= rng.uniform(0.94, 0.99)
            t += rng.randint(20, 120)
        t += rng.randint(600, 2400)
    w.rings.append({"id": rid, "pattern": "cycle", "members": members,
                    "victims": [], "start": start})


def _ring_structuring(w, people, idx, profile="fresh"):
    """Smurfing: many accounts push just-under-50k slices to one beneficiary."""
    rng = w.rng
    rid = "R%02d" % idx
    members = _ring_accounts(w, rng.randint(6, 10), rid, profile)
    beneficiary = members[0]
    senders = members[1:]
    start = rng.randint(2 * 1440, MINUTES - 3 * 1440)
    for s in senders:
        for _ in range(rng.randint(2, 4)):
            amt = REPORTING_THRESHOLD - rng.randint(200, 4200)
            w.txn(start + rng.randint(0, 600), s, beneficiary, amt)
    # The pooled amount leaves in one go, just under the next threshold band.
    pool = (REPORTING_THRESHOLD - 2500) * len(senders) * 2.2
    outs = rng.sample(people, rng.randint(2, 4))
    t = start + rng.randint(700, 1100)
    for o in outs:
        w.txn(t, beneficiary, o, pool / len(outs) * rng.uniform(0.8, 1.1))
        t += rng.randint(30, 120)
    w.rings.append({"id": rid, "pattern": "structuring", "members": members,
                    "victims": senders, "start": start})


def _ring_cross_bank_layering(w, people, idx, profile="fresh"):
    """Longer chain, each hop on a different bank, hours-long holds."""
    rng = w.rng
    rid = "R%02d" % idx
    hops = rng.randint(4, 6)
    members = []
    for i in range(hops):
        if profile == "fresh":
            members.append(w.add_account(
                "individual", bank=BANKS[i % len(BANKS)],
                age_days=rng.randint(20, 120),
                kyc="minimal" if rng.random() < 0.6 else "full",
                device="D-R%s-%d" % (rid, i % 2), ring=rid, label=1))
        else:
            members.append(w.add_account(
                "individual", bank=BANKS[i % len(BANKS)],
                age_days=rng.randint(300, 1400), kyc="full",
                device="D-%04d" % rng.randint(901, 4000), ring=rid, label=1))
    victims = rng.sample(people, rng.randint(4, 9))
    start = rng.randint(2 * 1440, MINUTES - 4 * 1440)
    total = 0
    for v in victims:
        amt = _amount(rng, 25000, 180000)
        w.txn(start + rng.randint(0, 120), v, members[0], amt)
        total += amt
    t = start + rng.randint(150, 400)
    carried = total * rng.uniform(0.9, 0.97)
    for i in range(len(members) - 1):
        w.txn(t, members[i], members[i + 1], carried)
        carried *= rng.uniform(0.93, 0.98)
        t += rng.randint(60, 420)
    outs = rng.sample(people, rng.randint(3, 6))
    left = carried
    for o in outs[:-1]:
        amt = left * rng.uniform(0.2, 0.4)
        w.txn(t + rng.randint(30, 300), members[-1], o, amt)
        left -= amt
    w.txn(t + rng.randint(320, 600), members[-1], outs[-1], left)
    w.rings.append({"id": rid, "pattern": "cross_bank_layering", "members": members,
                    "victims": victims, "start": start})


def _ring_dormant_burst(w, people, idx, profile="fresh"):
    """Old, quiet accounts that wake up and move a burst of money."""
    rng = w.rng
    rid = "R%02d" % idx
    members = []
    for i in range(rng.randint(2, 3)):
        if profile == "fresh":
            members.append(w.add_account(
                "individual", age_days=rng.randint(500, 1600),
                kyc="minimal" if rng.random() < 0.5 else "full",
                device="D-R%s-%d" % (rid, i % 2), ring=rid, label=1))
        else:
            members.append(w.add_account(
                "individual", age_days=rng.randint(400, 1500), kyc="full",
                device="D-%04d" % rng.randint(901, 4000), ring=rid, label=1))
    start = rng.randint(MINUTES - 20 * 1440, MINUTES - 6 * 1440)
    # Long silence, then everything happens in one day.
    for m in members:
        w.txn(start - rng.randint(60 * 1440, 85 * 1440), m,
              rng.choice(people), _amount(rng, 100, 800))
    victims = rng.sample(people, rng.randint(10, 20))
    total = 0
    for v in victims:
        amt = _amount(rng, 5000, 45000)
        w.txn(start + rng.randint(0, 700), v, members[0], amt)
        total += amt
    t = start + rng.randint(720, 900)
    for i in range(len(members) - 1):
        w.txn(t, members[i], members[i + 1], total * rng.uniform(0.9, 0.96))
        t += rng.randint(20, 90)
    outs = rng.sample(people, rng.randint(4, 8))
    left = total * 0.9
    for o in outs[:-1]:
        amt = left * rng.uniform(0.15, 0.3)
        w.txn(t + rng.randint(0, 300), members[-1], o, amt)
        left -= amt
    w.txn(t + rng.randint(320, 500), members[-1], outs[-1], left)
    w.rings.append({"id": rid, "pattern": "dormant_burst", "members": members,
                    "victims": victims, "start": start})


def _ring_sleeper(w, people, idx, profile="fresh"):
    """Mules that bank the money instead of moving it: no pass-through at all."""
    rng = w.rng
    rid = "R%02d" % idx
    members = _ring_accounts(w, rng.randint(1, 2), rid, profile)
    victims = rng.sample(people, rng.randint(3, 8))
    start = rng.randint(2 * 1440, MINUTES - 20 * 1440)
    for v in victims:
        w.txn(start + rng.randint(0, 600), v, members[0], _amount(rng, 15000, 90000))
    for m in members[1:]:
        w.txn(start + rng.randint(700, 1200), members[0], m, _amount(rng, 10000, 40000))
    # A token withdrawal now and then so the account is not completely still.
    for _ in range(rng.randint(2, 5)):
        w.txn(start + rng.randint(1500, 18 * 1440), members[-1], rng.choice(people),
              _amount(rng, 500, 6000))
    w.rings.append({"id": rid, "pattern": "sleeper", "members": members,
                    "victims": victims, "start": start})


def _ring_small_chain(w, people, idx, profile="fresh"):
    """Two hops, small amounts, barely any fan: the ring nobody notices."""
    rng = w.rng
    rid = "R%02d" % idx
    members = _ring_accounts(w, 2, rid, profile)
    start = rng.randint(2 * 1440, MINUTES - 10 * 1440)
    total = 0
    victims = rng.sample(people, rng.randint(2, 3))
    for v in victims:
        amt = _amount(rng, 2500, 9000)
        w.txn(start + rng.randint(0, 200), v, members[0], amt)
        total += amt
    w.txn(start + rng.randint(300, 600), members[0], members[1], total * 0.95)
    w.txn(start + rng.randint(700, 1200), members[1], rng.choice(people), total * 0.8)
    w.rings.append({"id": rid, "pattern": "small_chain", "members": members,
                    "victims": victims, "start": start})


PATTERN_BUILDERS = [
    ("chain", _ring_chain),
    ("fan_in_chain", _ring_fan_in_chain),
    ("fan_out_cashout", _ring_fan_out_cashout),
    ("cycle", _ring_cycle),
    ("structuring", _ring_structuring),
    ("cross_bank_layering", _ring_cross_bank_layering),
    ("dormant_burst", _ring_dormant_burst),
    ("sleeper", _ring_sleeper),
    ("small_chain", _ring_small_chain),
]


def build_world(seed=1, n_individuals=780, n_merchants=64, rings_per_pattern=2):
    """Build one synthetic bank consortium and its planted mule rings."""
    w = World(seed)
    rng = w.rng
    people, _merchants = _background(w, n_individuals, n_merchants)

    idx = 1
    for name, builder in PATTERN_BUILDERS:
        for j in range(rings_per_pattern):
            profile = "fresh" if (idx % 2 == 1) else "rented"
            builder(w, people, idx, profile)
            w.rings[-1]["profile"] = profile
            idx += 1

    # Mules are people too: they receive a salary, pay a shop, send money home.
    for ring in w.rings:
        for m in ring["members"]:
            _prehistory(w, people, m, ring["start"] + 3 * 1440, n=rng.randint(2, 5))

    # Rented accounts arrive with ordinary history already on them.
    for ring in w.rings:
        if ring.get("profile") == "rented":
            for m in ring["members"]:
                _prehistory(w, people, m, ring["start"])

    # A handful of legit accounts that share a device the way families do.
    # These are the honest false-positive candidates a real bank lives with.
    for _ in range(14):
        a, b = rng.sample(people, 2)
        dev = "D-FAM%03d" % rng.randint(1, 40)
        w.accounts[a]["device"] = dev
        w.accounts[b]["device"] = dev

    w.txns.sort(key=lambda x: x["t"])
    meta = {
        "seed": seed,
        "window_days": WINDOW_DAYS,
        "banks": BANKS,
        "n_accounts": len(w.accounts),
        "n_txns": len(w.txns),
        "n_rings": len(w.rings),
    }
    return w, meta


if __name__ == "__main__":
    world, meta = build_world(1)
    print(meta)
    planted = sum(a["label"] for a in world.accounts.values())
    print("planted mule accounts:", planted)
    for r in world.rings:
        print(" ", r["id"], r["pattern"], len(r["members"]), "members")
