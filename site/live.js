/* Live prices between nightly runs. The "Live prices" workflow pushes small files to the branch "live" every 15
   minutes in trading hours (latest price of every security, today's 5-minute bars of each one); GitHub serves them
   from raw.githubusercontent.com to any website. Prices are delayed (Hong Kong by at least 15 minutes) and a run
   can start late, so every use shows the time of the price. Nothing here changes a score: scores are recalculated
   from closing prices every night. */
(function () {
  "use strict";
  const cache = {};
  const ZONE = { HK: "Asia/Hong_Kong", US: "America/New_York" };

  function repo() {
    const meta = (window.SITE && window.SITE.meta && window.SITE.meta()) || {};
    if (meta.repo) return meta.repo;
    const h = location.hostname, seg = location.pathname.split("/").filter(Boolean)[0];
    return h.endsWith(".github.io") && seg ? h.split(".")[0] + "/" + seg : "Horaceclaude/Stock-price-prediction";
  }
  async function get(path, ms = 5000) {
    if (path in cache) return cache[path];
    const url = "https://raw.githubusercontent.com/" + repo() + "/live/" + path;
    cache[path] = Promise.race([
      fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      new Promise((res) => setTimeout(() => res(null), ms)),
    ]);
    return cache[path];
  }
  const day = (sec, market) => new Date(sec * 1000).toLocaleDateString("en-CA", { timeZone: ZONE[market] });   // YYYY-MM-DD
  const clock = (sec, market) => new Date(sec * 1000).toLocaleTimeString("en-GB", { timeZone: ZONE[market], hour: "2-digit", minute: "2-digit" }) + (market === "HK" ? " HKT" : " New York");

  // the latest price of one security, only when it is newer than the nightly close (otherwise null)
  async function quote(r) {
    const doc = await get(r.market + "/quotes.json");
    const q = doc && doc.q && doc.q[r.id];
    if (!q || !(q[0] > 0) || !(q[2] > 0)) return null;
    if (day(q[2], r.market) <= String(r.price_date)) return null;
    return { price: q[0], prev: q[1], change: q[1] > 0 ? q[0] / q[1] - 1 : null, time: q[2], at: clock(q[2], r.market),
             made: doc.generated, date: day(q[2], r.market) };
  }
  // every security's latest price for one market (Quick trades page), with the session date
  async function quotes(market) {
    const doc = await get(market + "/quotes.json");
    if (!doc || !doc.q) return null;
    const out = {};
    for (const [id, q] of Object.entries(doc.q)) if (q[0] > 0 && q[2] > 0) out[id] = { price: q[0], prev: q[1], change: q[1] > 0 ? q[0] / q[1] - 1 : null, date: day(q[2], market), at: clock(q[2], market) };
    return { made: doc.generated, q: out };
  }
  // today's 5-minute bars of one security: {prev, bars: [[exchange-clock seconds, o, h, l, c], ...]}; asked for only
  // when the quotes file lists the security (it lists exactly those with bars), so no request ends in "not found"
  async function bars(r) {
    const doc = await get(r.market + "/quotes.json");
    return doc && doc.q && doc.q[r.id] ? get(r.market + "/bars/" + r.id.replace(":", "_") + ".json") : null;
  }

  // merge live bars into the nightly chart data (P: daily file, I: 5-minute file). Live bars replace or extend the
  // latest session; a provisional daily bar is added for a day the daily file does not have yet. Returns null when
  // the live data is not newer than the nightly data.
  function merge(P, I, L) {
    const B = (L && L.bars) || [];
    if (!P || !P.d || !B.length) return null;
    const lastLive = B[B.length - 1][0], firstLive = B[0][0];
    const lastNight = I && I.t && I.t.length ? I.t[I.t.length - 1] : -Infinity;
    if (lastLive <= lastNight) return null;
    const keep = I && I.t ? I.t.map((t, k) => k).filter((k) => I.t[k] < firstLive) : [];
    const pick = (arr) => keep.map((k) => arr[k]);
    const I2 = Object.assign({}, I || { interval: "5m" }, {
      t: pick((I || {}).t || []).concat(B.map((b) => b[0])), o: pick((I || {}).o || []).concat(B.map((b) => b[1])),
      h: pick((I || {}).h || []).concat(B.map((b) => b[2])), l: pick((I || {}).l || []).concat(B.map((b) => b[3])),
      c: pick((I || {}).c || []).concat(B.map((b) => b[4])), v: pick((I || {}).v || []).concat(B.map(() => 0)),
    });
    const dnum = Math.floor(lastLive / 86400), d = P.d, n = d.t.length;
    const bar = { t: dnum, o: B[0][1], h: Math.max(...B.map((b) => b[2])), l: Math.min(...B.map((b) => b[3])), c: B[B.length - 1][4], v: 0 };
    const P2 = Object.assign({}, P, { d: { t: d.t.slice(), o: d.o.slice(), h: d.h.slice(), l: d.l.slice(), c: d.c.slice(), v: d.v.slice() }, _tr: undefined });
    if (d.t[n - 1] === dnum) { P2.d.o[n - 1] = bar.o; P2.d.h[n - 1] = bar.h; P2.d.l[n - 1] = bar.l; P2.d.c[n - 1] = bar.c; }
    else if (d.t[n - 1] < dnum) { for (const k of ["t", "o", "h", "l", "c", "v"]) P2.d[k].push(bar[k]); }
    return { P: P2, I: I2, upTo: lastLive, bars: B.length };
  }

  window.LIVE = { quote, quotes, bars, merge, day, clock, repo };
  if (typeof module !== "undefined") module.exports = { merge };
})();
