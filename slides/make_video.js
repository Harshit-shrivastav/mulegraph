/* Captures a scripted walkthrough of the app as PNG frames, using Chrome DevTools Protocol.
   Run with chrome headless --remote-debugging-port=9222 and the app served on :8811. */

const fs = require("fs");
const path = require("path");

const OUT = process.argv[2] || "/tmp/frames";
const BASE = process.argv[3] || "http://localhost:8811/";
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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
  await sleep(2500);

  await shot("MuleGraph: cross-bank mule network detection. A synthetic consortium of 1,034 accounts across six banks.", 1200);
  await shot("At the alert threshold, the flagged accounts form clusters. Each knot is one detected ring: 16 of 18 planted rings found.", 900);
  await js("document.getElementById('chip-truth').click()");
  await shot("Ground truth overlay: green marks the accounts that were actually planted as mules. Orange is the watchlist band.", 900);
  await js("document.getElementById('chip-truth').click(); document.getElementById('chip-all').click()");
  await shot("The whole consortium: 27,319 transactions over 90 days, with legitimate merchants, payroll and collection agents mixed in.", 1400);
  await js("document.getElementById('chip-all').click()");
  await sleep(600);
  await js("App.openAccount('ACC-00998')");
  await shot("Drill-down: the risk score, and the reason codes that produced it, each with the number behind it.", 1100);
  await js("window.scrollTo(0, 620)");
  await shot("Counterparties carry their own scores, which is how an account that looks quiet gets pulled up by its neighbours.", 900);
  await js("window.scrollTo(0, 1500)");
  await shot("Every transaction on the account, with the risk of the other side.", 900);
  await js("location.hash='#/metrics'");
  await sleep(900);
  await shot("Measured against planted ground truth: 96.6% precision, 93.4% recall on this seed, and the confusion matrix behind it.", 1200);
  const move = async (idx, text) => {
    await js(`(function(){var s=document.getElementById('mthr'); s.value='${idx}'; s.dispatchEvent(new Event('input'));})()`);
    await shot(text, 800);
  };
  await move(42, "Lower the threshold and the trade-off is immediate: more rings caught, more legitimate accounts pulled in.");
  await move(33, "Further down, recall climbs and false positives climb with it. The reviewer's cost is visible, not hidden.");
  await js("window.scrollTo(0, 900)");
  await shot("And where it fails: sleeper mules, small chains, and collection agents are named with their measured recall.", 1000);
  await js("window.scrollTo(0, 1750)");
  await shot("Every number comes from one reproducible run: python3 -m pipeline.run. The code and the deck are in the repo.", 1200);

  ws.close();
}

main().catch((e) => { console.error(e); process.exit(1); });
