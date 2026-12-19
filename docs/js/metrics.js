/* Metrics view: the numbers, the trade-off curve, and where the detector breaks. */
(function () {
  const App = window.App;
  const D = App.data;
  const M = D.metrics;

  const slider = document.getElementById("mthr");
  slider.max = String(App.sweep.length - 1);
  slider.value = String(App.state.thrIdx);
  document.getElementById("mseed").textContent = D.meta.seed;

  function stat(label, value, sub) {
    return "<div class='card stat'><div class='lbl'>" + label + "</div>" +
      "<div class='val'>" + value + "</div><div class='sub'>" + sub + "</div></div>";
  }

  function prCurve() {
    const pts = App.sweep.map((r) => [r.recall, r.precision]);
    const W = 360, H = 260, pad = 34;
    const x = (v) => pad + v * (W - pad - 12);
    const y = (v) => H - pad - v * (H - pad - 14);
    let d = "";
    pts.forEach((p, i) => { d += (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[1]).toFixed(1) + " "; });
    const cur = App.metricsRow();
    return "<g stroke='#e4e6e9' stroke-width='1'>" +
      "<line x1='" + pad + "' y1='" + y(0) + "' x2='" + (W - 12) + "' y2='" + y(0) + "'/>" +
      "<line x1='" + pad + "' y1='" + y(0) + "' x2='" + pad + "' y2='" + y(1) + "'/></g>" +
      "<path d='" + d + "' fill='none' stroke='#14181f' stroke-width='1.8'/>" +
      "<circle cx='" + x(cur.recall) + "' cy='" + y(cur.precision) + "' r='4' fill='#cf2e2e'/>" +
      "<text x='" + (W / 2) + "' y='" + (H - 6) + "' text-anchor='middle' font-size='10' fill='#77828f'>recall</text>" +
      "<text x='10' y='" + (H / 2) + "' text-anchor='middle' font-size='10' fill='#77828f' transform='rotate(-90 10 " + (H / 2) + ")'>precision</text>" +
      "<text x='" + pad + "' y='" + (H - 18) + "' font-size='10' fill='#77828f'>0</text>" +
      "<text x='" + (W - 16) + "' y='" + (H - 18) + "' font-size='10' fill='#77828f'>1.0</text>" +
      "<text x='" + (pad - 6) + "' y='" + y(1) + "' text-anchor='end' font-size='10' fill='#77828f'>1.0</text>";
  }

  function patterns(row) {
    const entries = Object.entries(row.pattern_recall).sort((a, b) => a[1].recall - b[1].recall);
    return entries.map(([k, v]) => {
      const cls = v.recall === 1 ? "" : v.recall > 0 ? "partial" : "none";
      return "<div class='pattern-row'><span>" + k.replace(/_/g, " ") + "</span>" +
        "<span class='track'><i class='" + cls + "' style='width:" + Math.round(100 * v.recall) + "%'></i></span>" +
        "<span class='mono' style='text-align:right'>" + v.caught + "/" + v.planted + "</span></div>";
    }).join("");
  }

  function temporalBlock() {
    const t = M.temporal;
    if (!t) return "<p class='hint'>No temporal run in this build.</p>";
    const row = (label, a, b, fmt) => "<tr><td>" + label + "</td><td class='num'>" + fmt(a) +
      "</td><td class='num'>" + fmt(b) + "</td></tr>";
    return "<p class='hint' style='margin:0 0 10px'>Static scores one 90-day window. Combined takes the higher of " +
      "that and the peak trailing-30-day score at checkpoints " + t.checkpoints.join(" / ") + ". " +
      "Both thresholds are calibrated on seeds 1-3.</p>" +
      "<table><thead><tr><th>Metric</th><th class='num'>Static</th><th class='num'>Combined</th></tr></thead><tbody>" +
      row("Precision", t.static.precision, t.combined.precision, (x) => App.pct(x)) +
      row("Recall", t.static.recall, t.combined.recall, (x) => App.pct(x)) +
      row("F1", t.static.f1, t.combined.f1, (x) => x.toFixed(3)) +
      row("Average precision", t.static.ap, t.combined.ap, (x) => x.toFixed(3)) +
      row("Rings detected (of 18)", t.static.rings_detected, t.combined.rings_detected, (x) => x.toFixed(1)) +
      row("Sleeper accounts caught", t.sleepers.static, t.sleepers.combined, (x) => x + " / " + t.sleepers.total) +
      "</tbody></table>" +
      "<p class='hint' style='margin:10px 0 0'>The temporal channel buys " +
      (t.sleepers.combined - t.sleepers.static) + " sleeper accounts and about " +
      (t.combined.rings_detected - t.static.rings_detected).toFixed(1) +
      " rings, and costs " + (100 * (t.static.precision - t.combined.precision)).toFixed(1) +
      " points of precision. It is a wash on F1 and slightly worse on AP, which is why both columns are on the screen.</p>";
  }

  function typologyBlock() {
    const t = D.typology;
    if (!t) return "<p class='hint'>No typology run in this build.</p>";
    const h = t.held_out;
    const hand = t.hand_features || null;
    const emb = t.structural_embedding || null;
    const cmp = (hand && emb) ? "<table class='tight' style='margin-bottom:14px'><thead><tr><th>Matcher</th>" +
      "<th class='num'>top-1</th><th class='num'>top-3</th></tr></thead><tbody>" +
      "<tr><td>ten behavioural features</td><td class='num'>" + App.pct(hand.top1, 1) + "</td><td class='num'>" + App.pct(hand.top3, 1) + "</td></tr>" +
      "<tr><td>structural embedding</td><td class='num'>" + App.pct(emb.top1, 1) + "</td><td class='num'>" + App.pct(emb.top3, 1) + "</td></tr>" +
      "<tr><td><b>both, mixed at " + (t.hand_weight) + "</b></td><td class='num'><b>" + App.pct(h.top1, 1) +
      "</b></td><td class='num'><b>" + App.pct(h.top3, 1) + "</b></td></tr></tbody></table>" : "";
    const rows = Object.entries(h.per_pattern).map(([k, v]) => {
      const wrong = (h.most_confused_with[k] || "").replace(/_/g, " ");
      return "<tr><td>" + k.replace(/_/g, " ") +
        "<div class='hint' style='font-size:11px'>" + (v.correct < v.rings ? "often read as " + wrong : "clean") +
        "</div></td><td class='num'>" + v.correct + " / " + v.rings + "</td></tr>";
    }).join("");
    return "<p class='hint' style='margin:0 0 10px'>Each cluster is matched to stored typology prototypes by cosine " +
      "over two descriptions of the ring: ten behavioural features (hold time, pass-through, structuring share) and " +
      "a structural role embedding, which gives every account a vector from the graph around it (degree at one and two " +
      "hops, reciprocity, whether its counterparties trade with each other) and pools those vectors per ring. " +
      "Measured on every planted ring in the held-out seeds, including rings the detector missed.</p>" + cmp +
      "<div style='display:flex; gap:22px; margin-bottom:10px'><div><div class='lbl hint'>top-1</div>" +
      "<div style='font-size:26px; font-weight:700'>" + App.pct(h.top1, 1) + "</div></div>" +
      "<div><div class='lbl hint'>top-3</div><div style='font-size:26px; font-weight:700'>" + App.pct(h.top3, 1) +
      "</div></div><div><div class='lbl hint'>rings</div><div style='font-size:26px; font-weight:700'>" + h.rings +
      "</div></div></div>" +
      "<table class='tight'><thead><tr><th>Typology</th><th class='num'>Correct</th></tr></thead><tbody>" +
      rows + "</tbody></table>" +
      "<p class='hint' style='margin:10px 0 0'>The mix weight was chosen by leave-one-seed-out on the calibration " +
      "seeds, never on an evaluation seed. Fan-in chains remain the weak pattern (" +
      (h.per_pattern.fan_in_chain ? h.per_pattern.fan_in_chain.correct + " of " + h.per_pattern.fan_in_chain.rings : "n/a") +
      "): structurally they look like a dormant burst until you know which account the money came from first.</p>";
  }

  function failureNotes(row) {
    const f = M.failure;
    const notes = [];
    const missedPatterns = Object.entries(row.pattern_recall)
      .filter(([, v]) => v.recall < 1)
      .map(([k, v]) => k.replace(/_/g, " ") + " (" + v.caught + "/" + v.planted + ")");
    if (row.fn) {
      notes.push("<b>" + row.fn + " planted accounts are missed.</b> " +
        (missedPatterns.length
          ? "They sit in " + missedPatterns.join(", ") + ". Sleeper mules bank the money instead of moving it, so pass-through and hold-time features see nothing, and a two-hop chain of small amounts never crosses the fan-in that triggers a cluster."
          : "Each is an account whose neighbours were caught but whose own behaviour stayed quiet."));
    }
    if (row.fp) {
      const kinds = {};
      f.false_positives.forEach((x) => { kinds[x.kind] = (kinds[x.kind] || 0) + 1; });
      const worst = f.false_positives[0];
      notes.push("<b>" + row.fp + " legitimate accounts are flagged.</b> " +
        (worst ? "The highest scoring is a " + worst.kind + " at risk " + App.score(worst.score) + " (" + worst.reason.toLowerCase() + "). " : "") +
        "Collection agents and business correspondents look like mule hops by design: many payers in, most of the money out within a day.");
    }
    if (f.near_misses.length) {
      const kinds = {};
      f.near_misses.forEach((x) => { kinds[x.kind] = (kinds[x.kind] || 0) + 1; });
      const list = Object.entries(kinds).map(([k, v]) => v + " " + k).join(", ");
      notes.push("<b>" + f.near_misses.length + " legitimate accounts sit just under the cut</b> (" + list + "). " +
        "Lowering the threshold to catch the sleepers pulls these in first, which is the real cost of the trade-off on the slider.");
    }
    notes.push("Every planted pattern is scored the same way: the detector never sees the labels, and the threshold is fixed on seeds 1-3 before any evaluation seed is scored.");
    return notes.map((n) => "<li>" + n + "</li>").join("");
  }

  function heldOut() {
    const h = M.held_out;
    const row = (label, key, pct) => {
      const v = h[key];
      const f = (x) => (pct ? App.pct(x) : x);
      return "<tr><td>" + label + "</td><td class='num'>" + f(v.mean) + "</td>" +
        "<td class='num'>" + f(v.min) + "</td><td class='num'>" + f(v.max) + "</td></tr>";
    };
    let html = "<table><thead><tr><th>Held-out seeds " + h.seeds[0] + "-" + h.seeds[h.seeds.length - 1] +
      "</th><th class='num'>mean</th><th class='num'>min</th><th class='num'>max</th></tr></thead><tbody>" +
      row("Precision", "precision", true) +
      row("Recall", "recall", true) +
      row("F1", "f1", true) +
      row("False positive rate", "fpr", true) +
      row("Alerts per 10k accounts", "alerts_per_10k", false) +
      row("Rings detected (of 18)", "rings_detected", false) +
      "</tbody></table>" +
      "<div class='body' style='border-top:1px solid #eef0f2'><div class='hint'>Average precision across held-out seeds: <b>" +
      h.ap_mean.toFixed(3) + "</b>. Ablations (same held-out seeds):</div></div>";
    const a = M.ablations;
    html += "<table><thead><tr><th>Variant</th><th class='num'>P</th><th class='num'>R</th>" +
      "<th class='num'>F1</th><th class='num'>AP</th></tr></thead><tbody>";
    const names = { full: "Full model", no_propagation: "Without network propagation", no_device_feature: "Without device feature" };
    Object.keys(a).forEach((k) => {
      html += "<tr><td>" + (names[k] || k) + "</td><td class='num'>" + a[k].precision.toFixed(3) +
        "</td><td class='num'>" + a[k].recall.toFixed(3) + "</td><td class='num'>" + a[k].f1.toFixed(3) +
        "</td><td class='num'>" + (a[k].ap || 0).toFixed(3) + "</td></tr>";
    });
    return html + "</tbody></table>";
  }

  function render() {
    const row = App.metricsRow();
    const thr = row.threshold;
    document.getElementById("stat-cards").innerHTML =
      stat("Precision", App.pct(row.precision), row.tp + " true / " + (row.tp + row.fp) + " alerts") +
      stat("Recall", App.pct(row.recall), row.tp + " of " + (row.tp + row.fn) + " planted caught") +
      stat("F1", row.f1.toFixed(3), "at threshold " + thr.toFixed(2)) +
      stat("Rings detected", row.rings_detected + " / " + row.rings_total,
        row.rings_fully_traced + " traced end to end");

    document.getElementById("confusion").innerHTML =
      "<div class='hd'></div><div class='hd'>flagged</div><div class='hd'>not flagged</div>" +
      "<div class='hd'>planted</div><div class='good'><b>" + row.tp + "</b>true positive</div>" +
      "<div class='bad'><b>" + row.fn + "</b>missed mule</div>" +
      "<div class='hd'>legitimate</div><div class='bad'><b>" + row.fp + "</b>false positive</div>" +
      "<div class='good'><b>" + row.tn + "</b>true negative</div>";

    document.getElementById("prcurve").innerHTML = prCurve();
    document.getElementById("patterns").innerHTML = patterns(row);
    document.getElementById("failure").innerHTML = failureNotes(row);
    document.getElementById("temporal").innerHTML = temporalBlock();
    document.getElementById("typology").innerHTML = typologyBlock();
    document.getElementById("heldout").innerHTML = heldOut();
    document.getElementById("mthr-hint").innerHTML =
      "threshold <b>" + thr.toFixed(2) + "</b> \u00b7 " + (row.tp + row.fp) + " alerts across " +
      App.n(D.meta.n_accounts) + " accounts (" + row.alerts_per_10k + " per 10k)" +
      "<br>calibrated operating point <b>" + D.meta.threshold.toFixed(3) + "</b>. The slider moves in " +
      D.metrics.sweep.length + " stored points from the same run, so it lands on the nearest one: " +
      "the deck quotes the calibrated point, this screen quotes the point you are on.";
  }

  slider.addEventListener("input", () => {
    App.state.thrIdx = +slider.value;
    render();
  });

  App.renderMetrics = function () {
    slider.value = String(App.state.thrIdx);
    render();
  };
})();
