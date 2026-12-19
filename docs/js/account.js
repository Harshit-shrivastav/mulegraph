/* Account drill-down: the score, the reasons behind it, the money and the neighbours. */
(function () {
  const App = window.App;
  const D = App.data;

  const sel = document.getElementById("acct-select");
  const search = document.getElementById("acct-search");

  const ranked = D.accounts
    .map((a, i) => ({ a, i }))
    .sort((x, y) => y.a.score - x.a.score);

  // one select, two groups: the queue a reviewer would work, then everything
  const queue = ranked.slice(0, 25);
  const opt = (a) => {
    const o = document.createElement("option");
    o.value = a.id;
    o.textContent = a.id + "  \u00b7  " + App.score(a.score) + "  \u00b7  " + a.bank;
    return o;
  };
  const g1 = document.createElement("optgroup");
  g1.label = "Review queue (highest risk)";
  queue.forEach((r) => g1.appendChild(opt(r.a)));
  const g2 = document.createElement("optgroup");
  g2.label = "All accounts";
  ranked.slice(25).forEach((r) => g2.appendChild(opt(r.a)));
  sel.appendChild(g1);
  sel.appendChild(g2);
  sel.addEventListener("change", () => App.openAccount(sel.value));

  search.addEventListener("input", () => {
    const q = search.value.trim().toUpperCase();
    if (!q) return;
    const hit = D.accounts.find((a) => a.id.toUpperCase() === q) ||
      D.accounts.find((a) => a.id.toUpperCase().includes(q));
    if (hit) {
      sel.value = hit.id;
      App.openAccount(hit.id);
    }
  });

  function txnTable(a, i) {
    const rows = App.txnsFor(i).slice(0, 18).map((t) => {
      const out = t[1] === i;
      const other = out ? t[2] : t[1];
      const o = D.accounts[other];
      return "<tr><td class='mono'>" + App.when(t[0]) + "</td>" +
        "<td>" + (out ? "out to" : "in from") + "</td>" +
        "<td class='mono'><a href='#/account/" + o.id + "'>" + o.id + "</a></td>" +
        "<td class='num'>" + App.money(t[3]) + "</td>" +
        "<td>" + D.meta.channels[t[4]] + "</td>" +
        "<td class='num'>" + App.score(o.score) + "</td></tr>";
    }).join("");
    return "<table><thead><tr><th>When</th><th>Direction</th><th>Counterparty</th>" +
      "<th class='num'>Amount</th><th>Channel</th><th class='num'>Their risk</th></tr></thead><tbody>" +
      rows + "</tbody></table>";
  }

  function neighbourTable(a, i) {
    const agg = new Map();
    App.txnsFor(i).forEach((t) => {
      const out = t[1] === i;
      const other = out ? t[2] : t[1];
      const k = other;
      if (!agg.has(k)) agg.set(k, { vol: 0, n: 0 });
      const g = agg.get(k);
      g.vol += t[3];
      g.n += 1;
    });
    const rows = Array.from(agg.entries())
      .sort((x, y) => y[1].vol - x[1].vol)
      .slice(0, 12)
      .map(([k, g]) => {
        const o = D.accounts[k];
        return "<tr><td class='mono'><a href='#/account/" + o.id + "'>" + o.id + "</a></td>" +
          "<td>" + o.bank + "</td><td class='num'>" + g.n + "</td>" +
          "<td class='num'>" + App.money(g.vol) + "</td>" +
          "<td class='num'>" + App.score(o.score) + "</td>" +
          "<td>" + App.bandLabel(o.score, App.threshold()) + "</td></tr>";
      }).join("");
    return "<table><thead><tr><th>Account</th><th>Bank</th><th class='num'>Txns</th>" +
      "<th class='num'>Volume</th><th class='num'>Risk</th><th>Status</th></tr></thead><tbody>" +
      rows + "</tbody></table>";
  }

  function card(a) {
    const thr = App.threshold();
    const band = App.band(a.score, thr);
    const r = a.raw || {};
    const truth = a.label
      ? "Planted label: <b>mule</b> \u00b7 ring " + a.ring + " \u00b7 " + (a.pattern || "").replace(/_/g, " ")
      : "Planted label: <b>legitimate</b>";
    return "<div class='scorebox'>" +
      "<div style='display:flex; align-items:baseline; gap:10px'>" +
      "<span class='score-val'>" + App.score(a.score) + "</span>" +
      "<span class='band " + band + "'>" + App.bandLabel(a.score, thr) + "</span></div>" +
      "<div class='hint' style='margin-top:6px'>Risk index 0-100 \u00b7 threshold " + thr.toFixed(2) +
      " \u00b7 static 90-day score " + App.score(a.static_score) +
      (a.temporal_day ? " \u00b7 peak 30-day score " + App.score(a.temporal_score) + " at day " + a.temporal_day : "") +
      "</div>" +
      "</div>" +
      "<div class='kv'><span>Account</span><b class='mono'>" + a.id + "</b></div>" +
      "<div class='kv'><span>Bank</span><b>" + a.bank + "</b></div>" +
      "<div class='kv'><span>Type</span><b>" + a.kind + "</b></div>" +
      "<div class='kv'><span>Account age</span><b>" + a.age_days + " days</b></div>" +
      "<div class='kv'><span>KYC</span><b>" + a.kyc + "</b></div>" +
      "<div class='kv'><span>Device fingerprint</span><b class='mono'>" + a.device + "</b></div>" +
      "<div class='kv'><span>Money in / out</span><b>" + App.money(r.in_amt) + " / " + App.money(r.out_amt) + "</b></div>" +
      "<div class='kv'><span>Transactions</span><b>" + App.n(r.txns) + "</b></div>" +
      "<div class='kv'><span>Counterparties</span><b>" + r.in_parties + " in / " + r.out_parties + " out</b></div>" +
      "<div class='kv'><span>Median hold time</span><b>" +
      (r.median_hold_min == null ? "-" : r.median_hold_min + " min") + "</b></div>" +
      "<div class='kv'><span>Active days</span><b>" + r.active_days + " of " + D.meta.window_days + "</b></div>" +
      "<div class='kv'><span>Neighbour risk</span><b>" + App.pct(a.neighbor_risk, 0) + "</b></div>" +
      "<div class='truth'>" + truth + "</div>" +
      clusterLine(a);
  }

  function clusterLine(a) {
    const clusters = D.clusters || [];
    const i = D.accounts.indexOf(a);
    const c = clusters.find((cl) => cl.members.indexOf(i) >= 0);
    if (!c || !c.typology || !c.typology.length) {
      if (a.temporal_score > a.static_score + 0.02) {
        return "<div class='truth' style='margin-top:8px'>No graph cluster: caught by the 30-day window model alone" +
          " (peak " + App.score(a.temporal_score) + " at day " + a.temporal_day + ", above the 90-day score of " +
          App.score(a.static_score) + ").</div>";
      }
      return "";
    }
    const top = c.typology[0];
    return "<div class='truth' style='margin-top:8px'>Detected cluster <b>" + c.id + "</b> (" + c.size +
      " accounts) \u00b7 typology match: <b>" + top.pattern.replace(/_/g, " ") + "</b> " +
      top.similarity.toFixed(2) + " similarity" +
      (c.typology[1] ? " \u00b7 next: " + c.typology[1].pattern.replace(/_/g, " ") + " " + c.typology[1].similarity.toFixed(2) : "") +
      "</div>";
  }

  function reasons(a) {
    const list = (a.reasons || []).filter((r) => r.contribution != null);
    if (!list.length) return "<p class='hint'>No feature pushed this score up: nothing about the account looks unusual.</p>";
    const max = Math.max.apply(null, list.map((r) => r.contribution));
    return list.map((r) => {
      const w = Math.max(4, Math.round(100 * r.contribution / max));
      return "<div class='reason'><div class='rt'><b>" + r.label + "</b>" +
        "<span class='mono' style='color:#77828f'>+" + r.contribution.toFixed(2) + "</span></div>" +
        "<div class='rd'>" + r.detail + "</div>" +
        "<div class='bar'><i style='width:" + w + "%'></i></div></div>";
    }).join("");
  }

  App.renderAccount = function () {
    const id = App.state.account || ranked[0].a.id;
    const a = App.byId.get(id) || ranked[0].a;
    const i = D.accounts.indexOf(a);
    App.state.account = a.id;
    sel.value = a.id;
    document.getElementById("acct-card").innerHTML = card(a);
    document.getElementById("acct-reasons").innerHTML = reasons(a);
    document.getElementById("acct-txns").innerHTML = txnTable(a, i);
    document.getElementById("acct-neigh").innerHTML = neighbourTable(a, i);
  };
})();
