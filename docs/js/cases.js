/* Case flow: alert -> case -> decision -> appeal, and what the dismissals do to the model. */
(function () {
  const App = window.App;
  const D = App.data;
  const C = D.cases || { items: [], summary: {} };
  const KEY = "mulegraph.cases.v1";

  let local = {};
  try { local = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { local = {}; }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(local)); } catch (e) { /* private mode */ }
  }

  function stat(label, value, sub) {
    return "<div class='card stat'><div class='lbl'>" + label + "</div><div class='val'>" + value +
      "</div><div class='sub'>" + sub + "</div></div>";
  }

  function summary() {
    const s = C.summary;
    const decided = Object.keys(local).length;
    document.getElementById("case-stats").innerHTML =
      stat("Cases in queue", App.n(s.total), "every alert plus the watchlist below it") +
      stat("Confirmed", App.n(s.confirmed), "evidence held up on review") +
      stat("Dismissed", App.n(s.dismissed), s.dismissed_that_were_mules + " of them were actually mules") +
      stat("Escalated", App.n(s.escalated), "needs a second reviewer") +
      stat("Your decisions", App.n(decided), "recorded in this browser; the API writes them to the ledger");
  }

  function row(c) {
    const mine = local[c.account_id];
    const status = mine ? mine.decision : c.status;
    const colour = status === "confirmed" ? "var(--high)" : status === "dismissed" ? "var(--clean)" : "var(--mid)";
    return "<tr data-id='" + c.account_id + "' style='cursor:pointer'>" +
      "<td class='mono'>" + c.account_id + "</td>" +
      "<td class='num'>" + (100 * c.score).toFixed(1) + "</td>" +
      "<td>" + c.kind + "</td>" +
      "<td>" + c.age_days + "d</td>" +
      "<td style='color:" + colour + "; font-weight:600'>" + status + "</td>" +
      "<td class='hint'>" + (mine ? mine.reason : c.reason) + "</td></tr>";
  }

  function table() {
    const items = C.items.slice(0, 60);
    return "<table><thead><tr><th>Account</th><th class='num'>Risk</th><th>Type</th><th>Age</th>" +
      "<th>Status</th><th>Reason recorded</th></tr></thead><tbody>" +
      items.map(row).join("") + "</tbody></table>" +
      (C.items.length > 60 ? "<div class='body hint'>Showing the top 60 of " + C.items.length + " cases.</div>" : "");
  }

  function detail(id) {
    const c = C.items.find((x) => x.account_id === id);
    if (!c) return;
    const mine = local[id];
    const status = mine ? mine.decision : c.status;
    document.getElementById("case-detail").innerHTML =
      "<h2>Case " + c.account_id + "</h2><div class='body'>" +
      "<div style='display:flex; gap:14px; align-items:baseline; margin-bottom:10px'>" +
      "<span class='score-val' style='font-size:34px'>" + (100 * c.score).toFixed(1) + "</span>" +
      "<span class='band high'>" + status + "</span></div>" +
      "<div class='hint' style='margin-bottom:10px'>" + c.kind + ", " + c.age_days + " days old, KYC " + c.kyc +
      " \u00b7 reason codes: <span class='mono'>" + c.reason_codes.join(", ") + "</span></div>" +
      "<div style='margin-bottom:12px'><b>Evidence on the record</b><ul class='notes' style='margin-top:6px'>" +
      c.top_evidence.map((e) => "<li>" + e + "</li>").join("") + "</ul></div>" +
      "<div class='truth'><b>Reviewer reason:</b> " + (mine ? mine.reason : c.reason) + "</div>" +
      "<div class='truth' style='margin-top:8px'><b>Appeal path:</b> " + c.appeal + "</div>" +
      "<div style='margin-top:14px; display:flex; gap:8px; flex-wrap:wrap'>" +
      ["confirm", "dismiss", "escalate"].map((d) =>
        "<button class='chip' data-decide='" + d + "' data-account='" + c.account_id + "'>" + d + "</button>").join("") +
      "</div>" +
      "<div class='hint' style='margin-top:10px'>A dismissal becomes a labelled negative and goes back into training. " +
      "In this static demo your decision is kept in the browser; through the API or the MCP server it is written to " +
      "the decision log and points at the ledger head.</div>" +
      "</div>";
    Array.from(document.querySelectorAll("[data-decide]")).forEach((b) => {
      b.addEventListener("click", () => {
        local[b.dataset.account] = {
          decision: b.dataset.decide,
          reason: "reviewer decision on " + b.dataset.account + ": " + b.dataset.decide,
          at: new Date().toISOString().slice(0, 19) + "Z",
        };
        save();
        summary();
        document.getElementById("case-table").innerHTML = table();
        bindRows();
        detail(id);
      });
    });
  }

  function bindRows() {
    Array.from(document.querySelectorAll("#case-table tr[data-id]")).forEach((tr) => {
      tr.addEventListener("click", () => detail(tr.dataset.id));
    });
  }

  function feedback() {
    const f = C.feedback;
    const w = C.weekly;
    let html = "";
    if (f) {
      html += "<p class='hint' style='margin:0 0 10px'>" + f.hard_negatives +
        " dismissed accounts went back into training as hard negatives, and the model was refitted. " +
        "Measured at the queue threshold on held-out seeds " + f.evaluated_on.join(", ") + ".</p>";
      html += "<table><thead><tr><th>Round</th><th class='num'>Precision</th><th class='num'>Recall</th>" +
        "<th class='num'>F1</th><th class='num'>False positives</th></tr></thead><tbody>" +
        "<tr><td>Before feedback</td><td class='num'>" + f.before.precision.toFixed(3) + "</td><td class='num'>" +
        f.before.recall.toFixed(3) + "</td><td class='num'>" + f.before.f1.toFixed(3) + "</td><td class='num'>" +
        f.before.fp.toFixed(1) + "</td></tr>" +
        "<tr><td>After feedback</td><td class='num'>" + f.after.precision.toFixed(3) + "</td><td class='num'>" +
        f.after.recall.toFixed(3) + "</td><td class='num'>" + f.after.f1.toFixed(3) + "</td><td class='num'>" +
        f.after.fp.toFixed(1) + "</td></tr></tbody></table>";
      html += "<p class='hint' style='margin:10px 0 0'>The honest reading: on this dataset the dismissals were already " +
        "scoring below the alert threshold, so the model had nothing new to learn and the numbers barely move. " +
        "The loop matters when dismissed accounts sit near the boundary, which is what the weekly view below shows.</p>";
    }
    if (w) {
      html += "<div class='body' style='padding:12px 0 0'><b style='font-size:13px'>Four weeks of decisions, threshold re-picked each week</b>" +
        "<table style='margin-top:8px'><thead><tr><th>Week</th><th class='num'>Decisions</th><th class='num'>Dismissals</th>" +
        "<th class='num'>Threshold</th><th class='num'>Precision</th><th class='num'>Recall</th></tr></thead><tbody>" +
        w.weeks.map((x) => "<tr><td>" + x.week + "</td><td class='num'>" + x.decisions + "</td><td class='num'>" +
          x.hard_negatives_cumulative + "</td><td class='num'>" + x.threshold.toFixed(3) + "</td><td class='num'>" +
          x.precision.toFixed(3) + "</td><td class='num'>" + x.recall.toFixed(3) + "</td></tr>").join("") +
        "</tbody></table><div class='hint' style='margin-top:8px'>Threshold re-picked each week on a calibration seed " +
        "for a " + w.target_precision.toFixed(2) + " precision target, then measured on held-out seeds " +
        w.evaluated_on.join(", ") + ". The threshold climbs as dismissals accumulate, which is the loop doing its job.</div></div>";
    }
    document.getElementById("case-feedback").innerHTML = html;
  }

  App.renderCases = function () {
    summary();
    document.getElementById("case-table").innerHTML = table();
    bindRows();
    feedback();
    const first = C.items.length ? C.items[0].account_id : null;
    if (first) detail(first);
  };
})();
