/* The next closing price of every stock and fund: one forecast, the range it should stay in, and the chance of a higher close.

   What can be known the day before is little, and the page says so. Tested on every day since 2016 (scripts/research/tomorrow.py and
   extended.py, results in scripts/tomorrow_stats.json), only three things helped:
     Hong Kong, while its market is closed: the New York session in between. Three US funds that hold US and Chinese shares, times
       weights fitted for each name on its last 750 trading days (scripts/tomorrow.js); the US share of a company listed in both cities
     United States, before the opening and after the close: the price in these hours; for a name nobody trades then, SPY's move times its beta
       and the average drift of one day (Eq 80's "expected gross return" of the short-term model), a few hundredths of a percent
   The name's own last days, its trend or how far it fell said nothing useful about the next close, so they are not used. The forecast takes
   no part in the quick-trade score: most of what it knows is in the first price of the day already, when nobody can buy at the old one.

   The range is the short-term model's 80% range for one day (Eq 87) around the forecast: narrower the more is known, wider while the
   market is open, because the rest of today comes on top.

   Pure functions, without a clock of their own: the pages and the nightly record (scripts/tomorrow.js) call forecast() alike. */
(function (root) {
  "use strict";
  const node = typeof module !== "undefined" && module.exports, CAL = node ? require("./calendar.js") : root.CALENDAR;
  const isNum = (x) => typeof x === "number" && isFinite(x), ln = Math.log, clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const FUNDS = ["US:SPY", "US:FXI", "US:KWEB"], INDEX = { US: "US:SPY", HK: "HK:2800" };
  const MOST = 0.6;                      // a larger move than this is taken to be a wrong price, as in the test
  const OLD_DAYS = 5;                    // no forecast from a last trade that is more trading days old than this
  // how much of a trading day's ups and downs lies behind it at each minute, first to last trade: hourly prices, 2024 to 2026
  const SPENT = { US: [[570, 0], [630, .48], [690, .63], [750, .72], [810, .81], [870, .88], [930, .94], [960, 1]], HK: [[570, 0], [630, .50], [690, .63], [720, .67], [780, .67], [810, .75], [870, .84], [930, .91], [970, 1]] };
  const NIGHT = { US: [.37, .45], HK: [.30, .51] };       // the share of a day's variance that comes with the opening (stocks, funds), since 2016
  const spent = (market, min) => { const S = SPENT[market]; if (min >= S[S.length - 1][0]) return 1; for (let i = 1; i < S.length; i++) if (min <= S[i][0]) return S[i - 1][1] + (S[i][1] - S[i - 1][1]) * Math.max(0, min - S[i - 1][0]) / (S[i][0] - S[i - 1][0]); return 1; };

  const spentOn = (market, date, min) => { const h = CAL.hours(date, market), full = market === "US" ? 960 : 970; return spent(market, 570 + (min - 570) * (full - 570) / (h.end - 570)); };      // on a half day the same in less time

  const DAY = 864e5, isoOf = (n) => new Date(n * DAY).toISOString().slice(0, 10), dayOf = (s) => Math.round(Date.parse(s + "T00:00:00Z") / DAY);
  function nextDay(date, market) { let d = dayOf(date); do d++; while (CAL.closed(isoOf(d), market)); return isoOf(d); }
  // trading days after `from` up to `to`
  function daysBetween(from, to, market) { let n = 0, d = from; while (d < to && n < 60) { d = nextDay(d, market); n++; } return n; }
  const F = {}, ZONE = { US: "America/New_York", HK: "Asia/Hong_Kong" };
  // a moment (milliseconds) on the exchange's clock
  function clock(ms, market) {
    const f = F[market] || (F[market] = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE[market], year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }));
    const p = Object.fromEntries(f.formatToParts(new Date(ms)).map((x) => [x.type, x.value]));
    return { date: `${p.year}-${p.month}-${p.day}`, min: (+p.hour % 24) * 60 + +p.minute };
  }
  function Phi(z) {                                                      // normal distribution (Abramowitz & Stegun 26.2.17, error under 1e-7)
    const t = 1 / (1 + 0.2316419 * Math.abs(z)), d = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI);
    const p = d * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
    return z > 0 ? 1 - p : p;
  }

  // a quote in one shape. raw: a row of quotes.json, or what site/live.js makes of it
  function quote(q, market) {
    if (!q) return null;
    if (!Array.isArray(q)) return { price: q.price, reg: q.reg, open: q.open, session: q.session, date: q.date, time: q.time, prev: q.prev, stale: !!q.stale };
    return { price: q[0], prev: q[1], time: q[2], reg: q[3] > 0 ? q[3] : null, session: q[4] || "regular", open: q[5] > 0 ? q[5] : null, date: clock(q[2] * 1000, market).date, stale: false };
  }

  // where a market stands. day: its last day with closing prices in the data
  //   closed  between two sessions: the forecast is for the next one
  //   open    trading (or lunch): the forecast starts from the price now and is for the day after today
  //   wait    today's trading has ended and the official closing prices aren't in the data yet: from today's last price, if there is one
  function phase(market, day, now) {
    const at = clock(now, market), today = !CAL.closed(at.date, market) && day < at.date, h = CAL.hours(at.date, market);
    if (today && at.min >= h.open) return { name: at.min < h.close ? "open" : "wait", today: at.date, min: at.min, target: nextDay(at.date, market) };
    let target = nextDay(day, market);
    while (target < at.date) target = nextDay(target, market);           // the data is behind: never a forecast for a day that has passed
    return { name: "closed", today: at.date, min: at.min, target, behind: nextDay(day, market) < target };
  }

  // the two moves of one US price since Hong Kong's close (its session, and the night before it), as in the test: from the first price of the
  // first New York session after it to the last price of the last one before the next Hong Kong opening. b: { pc: the close before, s: [[day, open,
  // close], ...] }; q: its quote now. part: how much of that session is over (0 to 1); null: nothing known yet
  function session(b, q, from, target) {
    const s = b.s.slice(), last = s.length ? s[s.length - 1][0] : "";
    let part = s.length ? 1 : null, pre = null;
    if (q && !q.stale && q.date >= from && q.date < target && q.date > last) {
      if (q.session === "pre") { if (!s.length) { pre = q.price; part = 0; } } else if (q.reg > 0 && q.open > 0) { s.push([q.date, q.open, q.reg]); part = q.session === "regular" ? spentOn("US", q.date, clock(q.time * 1000, "US").min) : 1; }
    }
    if (part === null || !(b.pc > 0)) return null;
    if (pre !== null) return { x: [0, ln(pre / b.pc)], part };
    return { x: [ln(s[s.length - 1][2] / s[0][1]), ln(s[0][1] / b.pc)], part };
  }

  /* D: tomorrow/<market>.json; id; quotes: { id: quote } of this market; us: the US quotes (for Hong Kong); now: milliseconds.
     Returns { price: the forecast, from: the price it is measured from, live: that price is not a close, lo, hi, up: chance of a close above
     `from`, target: the day, kind: what it rests on, move and seen: the moves behind it (natural logarithms), off: a dividend } or { none: why there is none } */
  function forecast(D, id, quotes, us, now) {
    const r = D && D.rows[id];
    if (!r) return { none: D && D.check && D.check.wrong.includes(id) ? "check" : "data" };      // scripts/check_tomorrow.py found a wrong number
    const m = D.market, P = phase(m, D.day, now), q = quote(quotes && quotes[id], m), fund = r.g === 1, S = D.stats[m][["stocks", "funds", "both"][r.g]] || D.stats[m].stocks;
    if (r.c && r.c[0] <= P.target) return { none: "change", target: P.target, day: r.c[0] };         // another scale from that day on: a rights issue, a split
    if (r.old > OLD_DAYS) return { none: "old", target: P.target };
    if (P.behind) return { none: "behind", target: P.target };           // the last closing prices are missing: nothing to start from
    const out = { target: P.target, from: r.p, live: false, kind: "drift", move: 0 };
    let x = m === "US" ? r.e : 0, wide = 1, z = 0, tilt = m === "US" ? [S.chance[0], 1] : S.chance;
    if (P.name !== "closed") {
      const fresh = q && !q.stale && q.date === P.today && (P.name === "open" ? q.session === "regular" : q.reg > 0 || q.session === "regular");
      if (!fresh) return { none: P.name === "open" ? "price" : "close", target: P.target };
      out.from = P.name === "open" ? q.price : q.reg || q.price; out.live = P.name === "open";
      if (out.live) wide = Math.sqrt(1 + (1 - NIGHT[m][fund ? 1 : 0]) * (1 - spentOn(m, P.today, P.min)));
      // after the close a US price goes on: the same as below, from today's close
    }
    const base = out.from;
    if (P.name !== "open") {
      if (m === "US") {
        const E = D.stats.US.ext, since = P.name === "wait" ? P.today : D.day;
        const ext = (v, close) => (v && !v.stale && close > 0 && ((v.session === "post" && v.date === since) || (v.session === "pre" && v.date === P.target)) && Math.abs(ln(v.price / close)) < MOST ? ln(v.price / close) : null);
        const own = ext(q, base), i = quote(quotes && quotes[INDEX.US], m), mk = own === null && i ? ext(i, P.name === "wait" ? i.reg : D.rows[INDEX.US].p) : null, t = q && own !== null ? q : i;
        if (own !== null || mk !== null) {
          const k = E[t.session === "post" ? "post" : clock(t.time * 1000, "US").min < 480 ? "early" : "late"], R = k[fund ? "funds" : "stocks"], big = own === null ? 0 : Math.abs(own) / r.s;
          // a large move, measured in usual days, keeps more of itself than a small one and leaves a wider range (scripts/research/extended.py)
          const h = clamp((big - 1) / 2, 0, 1);
          out.kind = own !== null ? "ext" : "market"; out.session = t.session;
          out.move = own !== null ? own * (R.k[0] * (1 - h) + R.k[1] * h) : k.market * r.b * mk;
          out.seen = own !== null ? { own } : { spy: mk };
          if (own !== null) { wide = R.width[big < 1 ? 0 : big < 3 ? 1 : 2]; tilt = R.chance; }
        }
      } else {
        const got = FUNDS.map((f) => session(D.funds[f], quote(us && us[f], "US"), D.day, P.target)), w = r.w;
        if (P.name === "closed" && w && got.every(Boolean)) {
          const n = 2 * FUNDS.length;
          let v = w[n] * D.last;
          got.forEach((s, i) => { v += w[2 * i] * s.x[0] + w[2 * i + 1] * s.x[1]; });
          const part = Math.min(...got.map((s) => s.part)), own = r.o ? session(D.funds[r.o], quote(us && us[r.o], "US"), D.day, P.target) : null;
          if (!r.o || own) {
            if (own) v += w[n + 1] * own.x[0] + w[n + 2] * own.x[1] + w[n + 3] * r.l;
            out.seen = { spy: got[0].x[0] + got[0].x[1], fxi: got[1].x[0] + got[1].x[1], own: own ? own.x[0] + own.x[1] : null };
            out.move = clamp(v, -MOST, MOST); out.kind = own ? "both" : "night"; out.part = part;
            wide = Math.sqrt(1 - (1 - S.width * S.width) * part);
          }
        }
      }
      z = out.move / (r.s * wide);
    }
    x += out.move;
    const off = ((r.x || []).find((q) => q[0] === P.target) || [0, 0])[1];       // a dividend the next buyer no longer gets: the price opens lower by about that much
    out.price = base * Math.exp(x) - off;
    out.lo = base * Math.exp(x + (r.q[0] - r.e) * wide) - off; out.hi = base * Math.exp(x + (r.q[1] - r.e) * wide) - off;
    out.change = out.price / base - 1; out.off = off || undefined;
    out.up = Phi(tilt[0] + tilt[1] * (z - off / base / (r.s * wide)));
    return out;
  }

  const API = { FUNDS, INDEX, MOST, nextDay, daysBetween, clock, Phi, quote, phase, session, forecast, spent, spentOn };
  if (node) module.exports = API; else root.TOMORROW = API;
})(typeof window !== "undefined" ? window : globalThis);
