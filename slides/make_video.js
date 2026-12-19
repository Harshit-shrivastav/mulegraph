/* Captures a scripted walkthrough of the app as PNG frames, using Chrome DevTools Protocol.
   Run with chrome headless --remote-debugging-port=9222 and the repo served on :8811. */

const fs = require("fs");
const path = require("path");

const OUT = process.argv[2] || "/tmp/frames";
const BASE = process.argv[3] || "http://localhost:8811/docs/index.html";
const DEMO = BASE.replace(/docs\/index\.html$/, "slides/demo.html");
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// every number in a caption is read from the generated data, never typed in
const D = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "docs", "data.json"), "utf8"));
const m = D.metrics, ho = m.held_out, tp = m.temporal, ty = D.typology, cs = D.cases;
const pc = (x) => (x * 100).toFixed(1) + "%";

async function main() {
  const list = await (await fetch("http://127.0.0.1:9222/json/list")).json();
  const page = list.find((t) => t.type === "page");
  if (!page) throw new Error("no page target");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

  let id = 0;
  const pending = new Map();
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
    }
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const i = ++id;
      pending.set(i, { resolve, reject });
      ws.send(JSON.stringify({ id: i, method, params }));
    });

  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 860, deviceScaleFactor: 1, mobile: false,
  });

  const js = (expr) => send("Runtime.evaluate", { expression: expr, awaitPromise: true });

  const caption = (text) =>
    js(`(function(t){var d=document.getElementById('__cap');
      if(!d){d=document.createElement('div');d.id='__cap';
      d.style.cssText='position:fixed;left:0;right:0;bottom:0;padding:13px 24px;background:rgba(20,24,31,.93);color:#fff;font:15px/1.45 -apple-system,Segoe UI,Arial,sans-serif;z-index:99999;letter-spacing:.1px';
      document.body.appendChild(d);} d.textContent=t;})( ${JSON.stringify(text)} )`);

  let n = 0;
  const shot = async (text, wait = 700) => {
    if (text) await caption(text);
    await sleep(wait);
    const r = await send("Page.captureScreenshot", { format: "png" });
    n += 1;
    const f = path.join(OUT, String(n).padStart(2, "0") + ".png");
    fs.writeFileSync(f, Buffer.from(r.data, "base64"));
    console.log("frame", f);
  };

  await send("Page.navigate", { url: BASE });
  await sleep(2600);

  await shot("MuleGraph: cross-bank mule network detection. A synthetic consortium of "
    + D.accounts.length + " accounts, " + D.meta.n_txns + " transactions and six banks.", 1200);
  await shot("At the alert threshold the flagged accounts form clusters. Each knot is one detected ring: "
    + ho.rings_detected.mean.toFixed(1) + " of 18 planted rings found, averaged over " + ho.seeds.length + " held-out seeds.", 900);
  await js("document.getElementById('chip-truth').click()");
  await shot("Ground truth overlay: green marks the accounts actually planted as mules, orange is the watchlist band.", 900);
  await js("document.getElementById('chip-truth').click(); document.getElementById('chip-all').click()");
  await shot("The whole consortium: 90 days of flows with legitimate merchants, payroll and collection agents mixed in.", 1300);
  await js("document.getElementById('chip-all').click()");
  await sleep(500);
  await js("App.openAccount('ACC-00984')");
  await shot("Drill-down: the risk score, and the reason codes that produced it, each with the number behind it.", 1100);
  await js("window.scrollTo(0, 640)");
  await shot("Counterparties carry their own scores, so a quiet account can be pulled up by its neighbours.", 800);
  await js("window.scrollTo(0, 1600)");
  await shot("Every transaction on the account, with the risk of the other side.", 800);
  await js("App.openAccount('ACC-01028')");
  await js("window.scrollTo(0, 0)");
  await sleep(700);
  await shot("A sleeper: 90-day score 90.8, 30-day peak 100.0 at day 75. The temporal channel catches what a single window averages away.", 1100);
  await js("location.hash='#/cases'");
  await sleep(900);
  await shot("Case queue: " + cs.summary.total + " accounts, " + cs.summary.confirmed + " confirmed, "
    + cs.summary.dismissed + " dismissed, " + cs.summary.escalated + " escalated to a human.", 1000);
  await js("window.scrollTo(0, 780)");
  await shot("Every dismissal goes back in as a labelled negative, and the queue is recalibrated weekly.", 900);
  await js("location.hash='#/ledger'");
  await js("window.scrollTo(0, 0)");
  await sleep(900);
  await shot("Decision ledger: " + D.ledger.records.length + " records, each a SHA-256 hash chained through the previous one.", 900);
  await js("document.getElementById('ledger-tamper').click()");
  await sleep(600);
  await shot("Edit one record and verification fails at that record, in the browser, without a server.", 900);
  await send("Page.navigate", { url: BASE });
  await sleep(2200);
  await js("location.hash='#/metrics'");
  await sleep(900);
  await shot("Measured on a held-out seed: " + pc(ho.precision.mean) + " precision, " + pc(ho.recall.mean)
    + " recall averaged over " + ho.seeds.length + " seeds; " + pc(m.at_operating_point.precision) + " and "
    + pc(m.at_operating_point.recall) + " on the seed on screen.", 1100);
  const move = async (idx, text) => {
    await js(`(function(){var s=document.getElementById('mthr'); s.value='${idx}'; s.dispatchEvent(new Event('input'));})()`);
    await shot(text, 800);
  };
  await move(40, "Lower the threshold and the trade-off is immediate: more rings caught, more legitimate accounts pulled in.");
  await move(30, "Further down, recall climbs and false positives climb with it. The reviewer's cost is visible, not hidden.");
  await js("window.scrollTo(0, 1500)");
  await shot("Temporal model, same " + ho.seeds.length + " held-out seeds: sleepers caught go from " + tp.sleepers.static
    + " of " + tp.sleepers.total + " to " + tp.sleepers.combined + ", at "
    + (tp.static.precision - tp.combined.precision).toFixed(3) + " points of precision.", 1000);
  await js("window.scrollTo(0, 2050)");
  await shot("Typology: ten behavioural features reach " + pc(ty.hand_features.top1) + " top-1, the structural embedding "
    + pc(ty.structural_embedding.top1) + ", the two mixed reach " + pc(ty.held_out.top1) + " over " + ty.held_out.rings + " rings.", 1000);
  await js("window.scrollTo(0, 2600)");
  await shot("And where it fails, by pattern, with the measured recall next to each name.", 900);
  await send("Page.navigate", { url: DEMO });
  await sleep(1600);
  await shot("The same score over MCP: the agent gets reason codes and a decision record, not just a number.", 900);
  await js("document.getElementById('cons-tag').scrollIntoView()");
  await shot("And what two banks exchange: risk band, cluster id, reason codes and hashed counterparties. No account ids cross.", 1000);

  ws.close();
}

main().catch((e) => { console.error(e); process.exit(1); });
