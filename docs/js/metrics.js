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
    document.getElementById("heldout").innerHTML = heldOut();
    document.getElementById("mthr-hint").innerHTML =
      "threshold <b>" + thr.toFixed(2) + "</b> \u00b7 " + (row.tp + row.fp) + " alerts across " +
      App.n(D.meta.n_accounts) + " accounts (" + row.alerts_per_10k + " per 10k)";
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
