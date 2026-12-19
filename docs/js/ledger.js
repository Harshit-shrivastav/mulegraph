/* Decision ledger: the hash chain, verified in the browser with a real SHA-256.
   If the chain is intact the recomputation matches Python byte for byte; if a
   record is edited, verification says exactly where it breaks. */
(function () {
  const App = window.App;
  const D = App.data;

  /* ---------------------------------------------------------------- sha256 */
  const K = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
  ];
  const rotr = (x, n) => (x >>> n) | (x << (32 - n));

  function sha256(str) {
    const bytes = new TextEncoder().encode(str);
    const total = ((bytes.length + 9 + 63) >> 6) << 6;
    const buf = new Uint8Array(total);
    buf.set(bytes);
    buf[bytes.length] = 0x80;
    const dv = new DataView(buf.buffer);
    const bits = bytes.length * 8;
    dv.setUint32(total - 8, Math.floor(bits / 4294967296), false);
    dv.setUint32(total - 4, bits >>> 0, false);

    let H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
             0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const w = new Uint32Array(64);
    for (let i = 0; i < total; i += 64) {
      for (let t = 0; t < 16; t++) w[t] = dv.getUint32(i + t * 4, false);
      for (let t = 16; t < 64; t++) {
        const s0 = rotr(w[t - 15], 7) ^ rotr(w[t - 15], 18) ^ (w[t - 15] >>> 3);
        const s1 = rotr(w[t - 2], 17) ^ rotr(w[t - 2], 19) ^ (w[t - 2] >>> 10);
        w[t] = (w[t - 16] + s0 + w[t - 7] + s1) >>> 0;
      }
      let a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
      for (let t = 0; t < 64; t++) {
        const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        const ch = (e & f) ^ (~e & g);
        const t1 = (h + S1 + ch + K[t] + w[t]) >>> 0;
        const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const t2 = (S0 + maj) >>> 0;
        h = g; g = f; f = e; e = (d + t1) >>> 0;
        d = c; c = b; b = a; a = (t1 + t2) >>> 0;
      }
      H = [(H[0] + a) >>> 0, (H[1] + b) >>> 0, (H[2] + c) >>> 0, (H[3] + d) >>> 0,
           (H[4] + e) >>> 0, (H[5] + f) >>> 0, (H[6] + g) >>> 0, (H[7] + h) >>> 0];
    }
    return H.map((x) => x.toString(16).padStart(8, "0")).join("");
  }

  /* canonical JSON: same bytes as Python's json.dumps(sort_keys=True, separators=(",",":")) */
  function canonical(v) {
    if (v === null || typeof v !== "object") return JSON.stringify(v);
    if (Array.isArray(v)) return "[" + v.map(canonical).join(",") + "]";
    return "{" + Object.keys(v).sort().map((k) => JSON.stringify(k) + ":" + canonical(v[k])).join(",") + "}";
  }

  function verifyChain(records) {
    let prev = "0".repeat(64);
    for (const rec of records) {
      const body = {};
      Object.keys(rec).forEach((k) => { if (k !== "hash") body[k] = rec[k]; });
      if (body.prev !== prev) {
        return { ok: false, broken_at: rec.seq, reason: "previous hash does not match", checked: rec.seq - 1 };
      }
      if (sha256(canonical(body)) !== rec.hash) {
        return { ok: false, broken_at: rec.seq, reason: "record content changed after it was written", checked: rec.seq - 1 };
      }
      prev = rec.hash;
    }
    return { ok: true, broken_at: null, checked: records.length, head: prev };
  }

  let records = D.ledger.records.slice();
  let tamperedAt = null;

  function statusBar(result) {
    const cls = result.ok ? "clean" : "high";
    const text = result.ok
      ? "Chain intact: " + result.checked + " records verified, head " + (result.head || "").slice(0, 16) + "..."
      : "Chain BROKEN at record " + result.broken_at + ": " + result.reason + " (" + result.checked + " records before it verified)";
    return "<div class='truth' style='margin:0 0 12px'><b style='color:var(--" + cls + ")'>" +
      (result.ok ? "verified" : "failed") + "</b> \u00b7 " + text + "</div>";
  }

  function table() {
    return "<table><thead><tr><th>#</th><th>Account</th><th class='num'>Score</th><th>Band</th>" +
      "<th>Reason codes</th><th>Written</th><th>Prev</th><th>Hash</th></tr></thead><tbody>" +
      records.map((r) => {
        const bad = tamperedAt !== null && r.seq === tamperedAt;
        return "<tr" + (bad ? " style='background:#fdeceb'" : "") + "><td class='mono'>" + r.seq + "</td>" +
          "<td class='mono'>" + r.account + "</td>" +
          "<td class='num'>" + (100 * parseFloat(r.score)).toFixed(1) + "</td>" +
          "<td>" + r.band + "</td>" +
          "<td class='mono' style='font-size:11px'>" + r.reason_codes + "</td>" +
          "<td class='mono' style='font-size:11px'>" + r.ts.slice(11, 19) + "</td>" +
          "<td class='mono' style='font-size:11px'>" + r.prev.slice(0, 10) + "</td>" +
          "<td class='mono' style='font-size:11px'>" + r.hash.slice(0, 10) + "</td></tr>";
      }).join("") + "</tbody></table>";
  }

  function render(result) {
    document.getElementById("ledger-status").innerHTML = statusBar(result);
    document.getElementById("ledger-table").innerHTML = table();
    document.getElementById("ledger-meta").textContent =
      records.length + " records \u00b7 model " + D.ledger.model_version +
      " \u00b7 threshold " + D.meta.threshold.toFixed(4) +
      " \u00b7 " + D.ledger.algorithm;
  }

  App.renderLedger = function () {
    render(verifyChain(records));
  };

  document.addEventListener("DOMContentLoaded", function () {
    document.getElementById("ledger-verify").addEventListener("click", function () {
      tamperedAt = null;
      records = D.ledger.records.slice();
      render(verifyChain(records));
    });
    document.getElementById("ledger-tamper").addEventListener("click", function () {
      records = D.ledger.records.map((r) => Object.assign({}, r));
      const target = records[Math.floor(records.length / 2)];
      target.score = "0.1000";          // somebody edited one record after the fact
      tamperedAt = target.seq;
      render(verifyChain(records));
    });
  });
})();
