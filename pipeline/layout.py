"""Force-directed layout for the network view (build-time only).

numpy is used here and nowhere else in the detector; the scoring pipeline runs on
the standard library. Positions are baked into data.json so the browser needs no
physics at all and the picture is identical for every judge who opens it.
"""

import math


def force_layout(n, edges, seed=7, iters=300):
    import numpy as np

    if n == 0:
        return []
    rng = np.random.default_rng(seed)
    pos = rng.normal(size=(n, 2)) * 0.5
    if edges:
        e = np.array(edges, dtype="int64")
        src, dst = e[:, 0], e[:, 1]
    else:
        src = dst = np.zeros(0, dtype="int64")

    k = 1.0 / math.sqrt(n)
    temp = 0.35
    for _ in range(iters):
        diff = pos[:, None, :] - pos[None, :, :]
        dist = np.sqrt((diff ** 2).sum(-1)) + 1e-9
        np.fill_diagonal(dist, np.inf)
        disp = (diff / (dist ** 2)[:, :, None]).sum(1) * (k * k)

        if src.size:
            delta = pos[src] - pos[dst]
            d = np.sqrt((delta ** 2).sum(-1)) + 1e-9
            f = (d * d / k)[:, None] * (delta / d[:, None])
            np.add.at(disp, src, -f)
            np.add.at(disp, dst, f)

        norm = np.sqrt((disp ** 2).sum(1))[:, None] + 1e-9
        pos += disp / norm * np.minimum(norm, temp)
        temp = max(temp * 0.99, 0.004)

    pos -= pos.mean(0)
    span = np.abs(pos).max() or 1.0
    pos = pos / span * 100.0
    return [[round(float(x), 2), round(float(y), 2)] for x, y in pos]


def component_layout(n, edges, seed=7, canvas=200.0):
    """One knot per detected cluster.

    Detected clusters are connected components of the flagged subgraph, so each
    component is drawn as its own small ring: members evenly spaced on a circle,
    edges as chords. A cycle closes the loop, a chain shows up as a near-ring, a
    fan shows up as spokes. Packed on a shelf so every ring is its own island
    instead of one hairball smearing the whole picture.
    """
    import numpy as np

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for s, d in edges:
        if s != d:
            union(s, d)

    comps = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(i)

    items = []
    for root, members in comps.items():
        members = sorted(members)
        m = len(members)
        radius = 0.9 if m == 1 else 1.4 + 0.95 * math.sqrt(m)
        items.append((m, members, radius))
    items.sort(key=lambda t: -t[0])

    sizes = [2 * radius + 3.2 for _, _, radius in items]
    maxw = max(26.0, math.sqrt(sum(w * w for w in sizes)) * 1.25)

    pos = np.zeros((n, 2))
    x, y, shelf_h = 0.0, 0.0, 0.0
    for (m, members, radius), w in zip(items, sizes):
        if x + w > maxw and x > 0:
            x = 0.0
            y -= shelf_h + 3.2
            shelf_h = 0.0
        cx, cy = x + w / 2, y - w / 2
        for k, g in enumerate(members):
            if m == 1:
                pos[g] = [cx, cy]
            elif m <= 14:
                ang = 2 * math.pi * k / m - math.pi / 2
                pos[g] = [cx + radius * math.cos(ang), cy + radius * math.sin(ang)]
            else:
                # bigger clusters fill a disc instead of drawing a big empty ring
                ang = k * 2.399963
                r = radius * math.sqrt((k + 0.5) / m)
                pos[g] = [cx + r * math.cos(ang), cy + r * math.sin(ang)]
        x += w
        shelf_h = max(shelf_h, w)

    pos -= pos.mean(0)
    span = max(np.abs(pos[:, 0]).max(), np.abs(pos[:, 1]).max()) or 1.0
    pos = pos / span * (canvas / 2)
    return [[round(float(a), 2), round(float(b), 2)] for a, b in pos]
