/* Network view: the transaction graph, the flagged clusters, the ground truth overlay. */
(function () {
  const App = window.App;
  const D = App.data;
  const SVGNS = "http://www.w3.org/2000/svg";
  const svg = document.getElementById("graph");
  const tip = document.getElementById("tip");

  const view = { mode: "focus", truth: false, bank: "", threshold: App.threshold() };
  let built = null; // {nodes:[{i,a,x,y,el}], edges:[{s,d,el}]}
  let lastClusters = [];

  const el = (name, attrs) => {
    const n = document.createElementNS(SVGNS, name);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    return n;
  };

  function volume(a) {
    return (a.raw.in_amt || 0) + (a.raw.out_amt || 0);
  }
  function radius(a) {
    const v = volume(a);
    return 0.75 + 0.45 * Math.log10(1 + v / 1000);
  }
  function color(a, thr) {
    if (a.score >= thr) return "#cf2e2e";
    if (a.score >= 0.55 * thr) return "#d97b16";
    return "#b9c0c9";
  }

  /* ------------------------------------------------------------- clusters */
  function clusters(thr) {
    const flagged = [];
    const set = new Set();
    D.accounts.forEach((a, i) => {
      if (a.score >= thr) { set.add(i); flagged.push(i); }
    });
    if (!flagged.length) return [];
    const parent = new Map(flagged.map((i) => [i, i]));
    const find = (x) => {
      while (parent.get(x) !== x) { parent.set(x, parent.get(parent.get(x))); x = parent.get(x); }
      return x;
    };
    const union = (a, b) => {
      const ra = find(a), rb = find(b);
      if (ra !== rb) parent.set(ra, rb);
    };
    D.txns.forEach((t) => {
      if (set.has(t[1]) && set.has(t[2])) union(t[1], t[2]);
    });
    const groups = new Map();
    flagged.forEach((i) => {
      const r = find(i);
      if (!groups.has(r)) groups.set(r, []);
      groups.get(r).push(i);
    });
    const out = [];
    groups.forEach((members) => {
      if (members.length < 2) return;
      const banks = new Set();
      let inflow = 0, risk = 0, planted = 0;
      members.forEach((i) => {
        const a = D.accounts[i];
        banks.add(a.bank);
        inflow += a.raw.in_amt || 0;
        risk += a.score;
        if (a.label) planted += 1;
      });
      out.push({
        members,
        size: members.length,
        banks: banks.size,
        inflow,
        risk: risk / members.length,
        planted,
        top: members.slice().sort((x, y) => D.accounts[y].score - D.accounts[x].score)[0],
      });
    });
    out.sort((a, b) => b.size - a.size);
    return out;
  }

  /* ------------------------------------------------------------- build */
  function build() {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    const focus = view.mode === "focus";
    const idxs = focus ? D.focus : D.accounts.map((_, i) => i);
    const pos = focus ? D.layout_focus : D.layout_all;
    const local = new Map();
    idxs.forEach((gi, k) => local.set(gi, pos[k]));
    const thr = view.threshold;

    const edgeG = el("g", { stroke: "#dfe3e8", "stroke-width": "0.18" });
    const nodeG = el("g", {});
    const labelG = el("g", {});
    svg.appendChild(edgeG);
    svg.appendChild(nodeG);
    svg.appendChild(labelG);

    const nodes = [];
    const byIdx = new Map();
    idxs.forEach((gi) => {
      const a = D.accounts[gi];
      const p = local.get(gi);
      const c = el("circle", {
        cx: p[0], cy: p[1], r: radius(a).toFixed(2),
        fill: color(a, thr), "fill-opacity": "0.9",
        stroke: "#ffffff", "stroke-width": "0.12",
      });
      const n = { i: gi, a, x: p[0], y: p[1], el: c };
      c.__n = n;
      nodeG.appendChild(c);
      nodes.push(n);
      byIdx.set(gi, n);
    });

    // edges: keep the picture readable, so only draw edges that touch a
    // watchlist-level account (or both ends in the focus set)
    const edges = [];
    const cap = 9000;
    for (let k = 0; k < D.txns.length && edges.length < cap; k++) {
      const t = D.txns[k];
      const s = byIdx.get(t[1]), d = byIdx.get(t[2]);
      if (!s || !d) continue;
      if (focus || s.a.score >= 0.55 * thr || d.a.score >= 0.55 * thr) {
        const line = el("line", {
          x1: s.x, y1: s.y, x2: d.x, y2: d.y,
          stroke: s.a.score >= thr || d.a.score >= thr ? "#e2b4b4" : "#e6e9ed",
          "stroke-width": "0.16",
        });
        edgeG.appendChild(line);
        edges.push({ s, d, el: line });
      }
    }
    built = { nodes, edges, byIdx, local, labelG };
    fit();
    paint();
    bindZoom();
  }

  /* ------------------------------------------------------------- paint */
  function paint() {
    if (!built) return;
    const thr = view.threshold;
    built.nodes.forEach((n) => {
      const dim = view.bank && n.a.bank !== view.bank;
      n.el.setAttribute("fill", color(n.a, thr));
      n.el.setAttribute("fill-opacity", dim ? "0.15" : "0.9");
      if (view.truth) {
        n.el.setAttribute("stroke", n.a.label ? "#2c7a5b" : "#ffffff");
        n.el.setAttribute("stroke-width", n.a.label ? "0.5" : "0.12");
      } else {
        n.el.setAttribute("stroke", "#ffffff");
        n.el.setAttribute("stroke-width", "0.12");
      }
    });
    if (view.truth) {
      built.edges.forEach((e) => {
        const ring = e.s.a.label && e.s.a.ring && e.s.a.ring === e.d.a.ring;
        e.el.setAttribute("stroke", ring ? "#8ec7ad" : "#eceef1");
        e.el.setAttribute("stroke-width", ring ? "0.3" : "0.14");
      });
    }
    renderClusters();
  }

  /* ------------------------------------------------------------- sidebar */
  function renderClusters() {
    const list = document.getElementById("clusterlist");
    lastClusters = clusters(view.threshold);
    if (!lastClusters.length) {
      list.innerHTML = '<li class="hint">No account clears the threshold.</li>';
      return;
    }
    drawLabels();
    list.innerHTML = lastClusters.slice(0, 10).map((c, k) => {
      const top = D.accounts[c.top];
      const truth = view.truth ? " \u00b7 " + c.planted + " planted" : "";
      return '<li data-cluster="' + k + '">' +
        '<div class="cid">cluster ' + (k + 1) + " \u00b7 mean risk " + App.score(c.risk) + truth + "</div>" +
        '<div class="cname">' + c.size + " accounts across " + c.banks + " bank" + (c.banks > 1 ? "s" : "") + "</div>" +
        '<div class="cmeta">' + App.money(c.inflow) + " received \u00b7 lead " + top.id +
        " (" + App.score(top.score) + ")</div></li>";
    }).join("");
    Array.from(list.querySelectorAll("li[data-cluster]")).forEach((li) => {
      li.addEventListener("click", () => {
        const c = lastClusters[+li.dataset.cluster];
        App.openAccount(D.accounts[c.top].id);
      });
    });
  }

  function drawLabels() {
    if (!built || !built.labelG) return;
    while (built.labelG.firstChild) built.labelG.removeChild(built.labelG.firstChild);
    if (!showLabels) return;
    // clusters that share one knot of the layout get one shared label, so the
    // picture reads as rings rather than a wall of text
    const groups = [];
    lastClusters.slice(0, 14).forEach((c, k) => {
      let cx = 0, cy = 0, n = 0;
      c.members.forEach((i) => {
        const node = built.byIdx.get(i);
        if (!node) return;
        cx += node.x; cy += node.y; n += 1;
      });
      if (!n) return;
      cx /= n; cy /= n;
      const g = groups.find((q) => Math.hypot(q.cx - cx, q.cy - cy) < 16);
      if (g) {
        g.ids.push(k + 1); g.size += c.size; g.n += 1;
        g.cx = (g.cx * (g.n - 1) + cx) / g.n;
        g.cy = (g.cy * (g.n - 1) + cy) / g.n;
        g.maxY = Math.max(g.maxY, cy);
      } else {
        groups.push({ cx: cx, cy: cy, maxY: cy, ids: [k + 1], size: c.size, n: 1 });
      }
    });
    groups.forEach((g) => {
      const t = el("text", {
        x: g.cx, y: g.maxY + 4.4, "text-anchor": "middle", "font-size": "3.0",
        fill: "#39424e", stroke: "#ffffff", "stroke-width": "0.7",
        "paint-order": "stroke", "font-family": "-apple-system, Segoe UI, Arial, sans-serif",
      });
      t.textContent = g.ids.length === 1
        ? "C" + g.ids[0] + " \u00b7 " + g.size + " accounts"
        : g.ids.length + " rings \u00b7 " + g.size + " accounts";
      built.labelG.appendChild(t);
    });
  }

  /* ------------------------------------------------------------- zoom/pan */
  let vb = { x: -105, y: -105, w: 210, h: 210 };

  function fit() {
    if (!built || !built.nodes.length) return;
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    built.nodes.forEach((n) => {
      x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y);
      x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y);
    });
    const pad = 0.09 * Math.max(x1 - x0, y1 - y0) + 2;
    const w = Math.max(x1 - x0, y1 - y0) + 2 * pad;
    vb = { x: (x0 + x1) / 2 - w / 2, y: (y0 + y1) / 2 - w / 2, w: w, h: w };
    applyVB();
  }
  function applyVB() {
    svg.setAttribute("viewBox", [vb.x, vb.y, vb.w, vb.h].join(" "));
  }
  function bindZoom() {
    if (svg.__zoomBound) return;
    svg.__zoomBound = true;
    svg.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      const rect = svg.getBoundingClientRect();
      const px = vb.x + (ev.clientX - rect.left) / rect.width * vb.w;
      const py = vb.y + (ev.clientY - rect.top) / rect.height * vb.h;
      const k = ev.deltaY > 0 ? 1.12 : 0.89;
      const w = Math.min(420, Math.max(24, vb.w * k));
      const h = w;
      vb.x = px - (px - vb.x) * (w / vb.w);
      vb.y = py - (py - vb.y) * (h / vb.h);
      vb.w = w; vb.h = h;
      applyVB();
    }, { passive: false });

    let drag = null;
    svg.addEventListener("mousedown", (ev) => {
      drag = { x: ev.clientX, y: ev.clientY, vx: vb.x, vy: vb.y };
      svg.classList.add("drag");
    });
    window.addEventListener("mouseup", () => { drag = null; svg.classList.remove("drag"); });
    svg.addEventListener("mousemove", (ev) => {
      if (drag) {
        const rect = svg.getBoundingClientRect();
        vb.x = drag.vx - (ev.clientX - drag.x) / rect.width * vb.w;
        vb.y = drag.vy - (ev.clientY - drag.y) / rect.height * vb.h;
        applyVB();
      }
    });
  }

  /* ------------------------------------------------------------- hover/click */
  svg.addEventListener("mousemove", (ev) => {
    const n = ev.target.__n;
    const wrap = svg.parentElement.getBoundingClientRect();
    if (!n) { tip.classList.remove("on"); return; }
    tip.innerHTML = "<b>" + n.a.id + "</b><br>" + n.a.bank + " \u00b7 " + n.a.kind +
      "<br>risk " + App.score(n.a.score) + " \u00b7 " + App.bandLabel(n.a.score, view.threshold);
    tip.style.left = (ev.clientX - wrap.left + 14) + "px";
    tip.style.top = (ev.clientY - wrap.top + 12) + "px";
    tip.classList.add("on");
  });
  svg.addEventListener("mouseleave", () => tip.classList.remove("on"));
  svg.addEventListener("click", (ev) => {
    const n = ev.target.__n;
    if (n) App.openAccount(n.a.id);
  });

  /* ------------------------------------------------------------- controls */
  const thrInput = document.getElementById("thr");
  const thrLabel = document.getElementById("thr-label");
  const thrHint = document.getElementById("thr-hint");
  thrInput.max = String(App.sweep.length - 1);
  thrInput.value = String(App.state.thrIdx);

  function syncThreshold() {
    const row = App.sweep[App.state.thrIdx];
    view.threshold = row.threshold;
    thrLabel.textContent = row.threshold.toFixed(2);
    thrHint.textContent = "At this cut: " + row.tp + " of " + (row.tp + row.fn) +
      " planted accounts caught, " + row.fp + " false positives.";
    if (built) paint();
  }
  thrInput.addEventListener("input", () => {
    App.state.thrIdx = +thrInput.value;
    syncThreshold();
  });

  let showLabels = true;
  document.getElementById("chip-clusters").addEventListener("click", (ev) => {
    showLabels = !showLabels;
    ev.currentTarget.classList.toggle("on", showLabels);
    drawLabels();
  });
  document.getElementById("chip-truth").addEventListener("click", (ev) => {
    view.truth = !view.truth;
    ev.currentTarget.classList.toggle("on", view.truth);
    paint();
  });
  document.getElementById("chip-all").addEventListener("click", (ev) => {
    view.mode = view.mode === "all" ? "focus" : "all";
    ev.currentTarget.classList.toggle("on", view.mode === "all");
    ev.currentTarget.textContent = view.mode === "all" ? "Back to flagged view" : "Whole consortium";
    build();
  });

  const bankSel = document.getElementById("bank-filter");
  D.meta.banks.forEach((b) => {
    const o = document.createElement("option");
    o.value = b; o.textContent = b;
    bankSel.appendChild(o);
  });
  bankSel.addEventListener("change", () => { view.bank = bankSel.value; paint(); });

  /* ------------------------------------------------------------- render */
  App.renderNetwork = function () {
    if (!built) build();
    else paint();
    syncThreshold();
  };
})();
