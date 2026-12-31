/* Live prices and quick-trade scores between the full updates. scripts/live_keeper.py pushes small files to the branch
   "live" every 5 minutes in trading hours (every 10 in the US pre-market and after hours): the latest price of every
   security, today's 5-minute bars of each one, and every quick-trade score worked out again from these prices and the
   day's official company news (grades.json). GitHub serves them from raw.githubusercontent.com, which keeps a file for
   up to 5 minutes. A file of one exact version (its commit) is never out of date, and a name nobody has asked for yet is
   read afresh: each update leaves a signpost under a name that the update before has announced, next/<market>-<its time>-<call>.json,
   with the status and the new version. So an open page has a new price some seconds after it is published, without asking
   GitHub's counted interface (60 questions an hour). Hong Kong prices are at least 15 minutes late; every use shows its time. */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const W = typeof window !== "undefined" ? window : {};
  const CAL = node ? require("./calendar.js") : W.CALENDAR, L = node ? require("./lang.js") : W.L;
  const ZONE = { HK: "Asia/Hong_Kong", US: "America/New_York" };
  const CITY = { HK: "HKT", US: "New York time" };
  const NAME = { HK: "Hong Kong", US: "US" };
  // sessions on the exchange's clock (minutes after midnight), as in scripts/live_prices.py; half days: site/calendar.js
  function sessions(date, market) {
    const h = CAL.hours(date, market);
    if (market === "HK") return h.half ? [[570, h.end, "regular"]] : [[570, 720, "regular"], [720, 780, "lunch"], [780, h.end, "regular"]];
    return [[240, 570, "pre"], [570, h.close, "regular"], [h.close, h.half ? 1020 : 1200, "post"]];
  }
  const EVERY = { regular: 5, thin: 10 };      // minutes between two updates (REG and THIN in scripts/live_prices.py)
  const POLL_MS = 90 * 1000, TICK_MS = 5 * 1000;
  const CALLS = [["a", 18], ["b", 28], ["c", 45], ["d", 75]];   // the signposts of an update, and how many seconds after its time to ask for each
  const LOST_MS = 100 * 1000, TRIES = 2, GAP_MS = 60 * 1000;    // no signpost found: ask GitHub's counted interface, this often
  const REF_MS = 330 * 1000;                  // how long the newest version known counts as the newest
  const KEEP = 8;                             // questions left for the reader's own "Refresh now" (GitHub answers 60 an hour)
  const MARKETS = ["HK", "US"];
  const SOURCES = ["Yahoo Finance", "Tencent"];                 // field 10 of a price row (scripts/live_backup.py); not given = the first
  const STALE_MIN = 20;                       // trading minutes without a reading after which a price is only "the last good one"
  const store = {}, asked = {};
  let booted = false, booting = null;
  let ref = null, refAt = 0, left = null;      // the newest version, when GitHub named it, and how many questions are left this hour

  function repo() {
    const meta = (W.SITE && W.SITE.meta && W.SITE.meta()) || {};
    if (meta.repo) return meta.repo;
    const h = location.hostname, seg = location.pathname.split("/").filter(Boolean)[0];
    return h.endsWith(".github.io") && seg ? h.split(".")[0] + "/" + seg : "Horaceclaude/Stock-price-prediction";
  }
  const within = (p, ms) => Promise.race([p, new Promise((res) => setTimeout(() => res(null), ms))]);
  const version = () => (ref && Date.now() - refAt < REF_MS ? ref : null);
  // of two versions of a file, the newer one (GitHub may answer with one that is up to 5 minutes old)
  const stamp = (d) => (d && (d.generated || d.t_last)) || 0;
  const newer = (a, b) => (a === null ? b : b === null ? a : stamp(a) > stamp(b) ? a : b);
  // one request per file per poll interval, shared by every part of the page; a failed one keeps the last answer
  function get(path, maxAgeMs = POLL_MS - 5000, ms = 8000) {
    if (!booted && path !== "status.json") return boot().then(() => get(path, maxAgeMs, ms));
    const c = store[path], v = version();
    if (c && (Date.now() - c.at < maxAgeMs || (v && c.v === v))) return c.p;
    const url = "https://raw.githubusercontent.com/" + repo() + "/" + (v || "live") + "/" + path;
    const e = { at: Date.now(), v }, prev = c ? c.p : Promise.resolve(null);
    const got = within(fetch(url, { cache: v ? "default" : "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null), ms);
    e.p = Promise.all([got, prev]).then(([a, b]) => { if (a === null) e.v = null; return newer(a, b); });
    store[path] = e;
    return e.p;
  }
  // follow the signposts from the last update known to the newest one; true when there was a new one
  async function follow() {
    let st = await get("status.json"), found = false;
    for (let hop = 0; hop < 6; hop++) {
      let step = false;
      for (const m of MARKETS) {
        const n = Date.parse((((st && st.markets) || {})[m] || {}).next), late = (Date.now() - n) / 1000;
        if (!(late >= CALLS[0][1]) || late > 20 * 60) continue;             // nothing is due yet, or the updates have stopped
        const q = asked[m] && asked[m].next === n ? asked[m] : (asked[m] = { next: n, calls: {}, n: 0, at: 0 });
        const c = CALLS.find(([k, s]) => !q.calls[k] && late >= s);
        if (!c) continue;
        q.calls[c[0]] = 1;
        const url = `https://raw.githubusercontent.com/${repo()}/live/next/${m}-${n / 1000}-${c[0]}.json`;
        const d = await within(fetch(url, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null), 8000);
        if (!d || !/^[0-9a-f]{40}$/.test(d.v || "") || !(stamp(d) > stamp(st))) continue;
        ref = d.v; refAt = Date.now(); st = d; step = found = true;
        store["status.json"] = { at: refAt, v: ref, p: Promise.resolve(d) };
      }
      if (!step) break;
    }
    return found;
  }
  // the first files a page asks for wait for this (at most 2.5 seconds), so it starts with the newest prices
  function boot() {
    if (!booting) booting = within(follow().catch(() => false), 2500).then(() => { booted = true; });
    return booting;
  }
  // ask GitHub for the newest version of the branch "live"; false when it didn't answer (or this reader has asked 60 times this hour)
  async function newest() {
    const r = await within(fetch("https://api.github.com/repos/" + repo() + "/commits/live", { headers: { Accept: "application/vnd.github.sha" }, cache: "no-cache" }).catch(() => null), 8000);
    if (!r) return false;
    const n = r.headers.get("x-ratelimit-remaining"), t = r.ok ? (await r.text().catch(() => "")).trim() : "";
    left = n === null ? left : +n;
    if (!/^[0-9a-f]{40}$/.test(t)) return false;
    ref = t; refAt = Date.now();
    return true;
  }

  // ------------------------------------------------------------------ clocks and sessions
  function parts(market, d) {
    const f = new Intl.DateTimeFormat("en-GB", { timeZone: ZONE[market], weekday: "short", year: "numeric", month: "2-digit",
                                                 day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    const p = Object.fromEntries(f.formatToParts(d || new Date()).map((x) => [x.type, x.value]));
    const h = +p.hour % 24;
    return { wd: p.weekday, date: `${p.year}-${p.month}-${p.day}`, mins: h * 60 + +p.minute, y: +p.year, mo: +p.month, d: +p.day, h, mi: +p.minute };
  }
  function offsetMin(market, d) {              // exchange clock minus UTC, in minutes
    const now = d || new Date(), p = parts(market, now);
    return Math.round((Date.UTC(p.y, p.mo - 1, p.d, p.h, p.mi) - Math.floor(now.getTime() / 60000) * 60000) / 60000);
  }
  // session at a moment: pre, regular, lunch, post, before (trading day, before trading), after (trading day, after), weekend, holiday;
  // half: the market closes early that day
  function session(market, d) {
    const p = parts(market, d);
    if (p.wd === "Sat" || p.wd === "Sun") return Object.assign({ name: "weekend" }, p);
    if (CAL.holiday(p.date, market)) return Object.assign({ name: "holiday" }, p);
    const S = sessions(p.date, market), half = CAL.half(p.date, market);
    for (const [a, b, n] of S) if (p.mins >= a && p.mins < b) return Object.assign({ name: n, half }, p);
    return Object.assign({ name: p.mins < S[0][0] ? "before" : "after", half }, p);
  }
  const isoOf = (t) => new Date(t).toISOString().slice(0, 10);
  // the next 09:30 on the exchange's clock, as a Date
  function nextOpen(market, d) {
    const now = d || new Date(), off = offsetMin(market, now), loc = now.getTime() + off * 60000;
    const base = new Date(loc);
    for (let k = 0; k < 8; k++) {
      const t = Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate() + k, 9, 30);
      if (t <= loc || CAL.closed(isoOf(t), market)) continue;
      return new Date(t - off * 60000);
    }
    return null;
  }
  const exClock = (date, market) => L.clock(date, market);
  // The site's one rule for times: a Hong Kong security has Hong Kong time, everything else New York time, wherever the reader is.
  // So the Hong Kong market's timetable gets New York time behind it (" (03:40 New York time)", with the weekday when it is another
  // day there), except on the page of a Hong Kong security
  const hkPage = () => typeof location !== "undefined" && /^#\/stock\/HK(:|%3A)/i.test(location.hash);
  const inNY = (date, market) => (market !== "HK" || hkPage() ? "" : ` (${day(date / 1000, "HK") !== day(date / 1000, "US") ? L.date(date, { weekday: 1, only: 1 }) + " " : ""}${exClock(date, "US")} New York time)`);
  const day = (sec, market) => new Date(sec * 1000).toLocaleDateString("en-CA", { timeZone: ZONE[market] });   // YYYY-MM-DD
  const clock = (sec, market) => exClock(new Date(sec * 1000), market) + " " + CITY[market];
  // some 1,000 rows ask for the same few answers, and Intl is slow on a phone: the last ones are remembered
  const once = (f, key) => { const m = new Map(); return (...a) => { const k = key(...a); if (!m.has(k)) { if (m.size > 500) m.clear(); m.set(k, f(...a)); } return m.get(k); }; };
  const minute = (d) => Math.floor((d ? d.getTime() : Date.now()) / 60000);
  const today = once((market, d) => day((d ? d.getTime() : Date.now()) / 1000, market), (market, d) => market + minute(d));
  // the time of a price: "10:40 HKT", and with its day when that isn't today on the exchange's calendar: "Thu Dec 24, 10:40 HKT"
  const when = once((sec, market, d) => (day(sec, market) === today(market, d) ? "" : L.date(sec * 1000, { weekday: 1, market }).replace(",", "") + ", ")
    + clock(sec, market), (sec, market, d) => sec + market + minute(d));
  const regularEnd = (market, tLocal) => CAL.hours(isoOf(tLocal * 1000), market).end;
  const sessionOfBar = (market, tLocal) => { const m = Math.floor((((tLocal % 86400) + 86400) % 86400) / 60); return m < 570 ? "pre" : m >= regularEnd(market, tLocal) ? "post" : "regular"; };

  // the exchange's time zone at a moment: {abbr: "EST", utc: "UTC-5", label: "New York time (EST)"}
  function zone(market, d) {
    const when = d || new Date(), off = offsetMin(market, when);
    const utc = "UTC" + (off >= 0 ? "+" : "\u2212") + Math.abs(off / 60);
    let abbr = "HKT";
    if (market === "US") {
      try { abbr = (new Intl.DateTimeFormat("en-US", { timeZone: ZONE.US, timeZoneName: "short" }).formatToParts(when).find((x) => x.type === "timeZoneName") || {}).value || "ET"; }
      catch (e) { abbr = "ET"; }
    }
    const city = market === "HK" ? "Hong Kong" : "New York";
    return { abbr, utc, city, label: `${city} time (${abbr})` };
  }
  // a bar's exchange-clock seconds (as the charts keep them) -> the real moment, in UTC seconds
  function barUTC(market, tLocal) {
    const g = offsetMin(market, new Date(tLocal * 1000));
    return tLocal - offsetMin(market, new Date((tLocal - g * 60) * 1000)) * 60;
  }
  // when the full update for a market next starts, as a Date. The live job writes it into status.json (st, next_update); only without
  // that, or when that moment is over, it is worked out here: 16:40 HKT and 16:25 New York time on trading days, 12:40 and 13:25 on half days
  function nextUpdate(market, d, st) {
    const now = d || new Date(), told = Date.parse(((st && st.next_update) || {})[market]);
    if (told > now.getTime() && told - now.getTime() < 14 * 864e5) return new Date(told);
    const base = new Date(now.getTime() + offsetMin(market, now) * 60000);
    for (let k = 0; k < 15; k++) {
      const t0 = Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate() + k), day = isoOf(t0), t = barUTC(market, t0 / 1000 + CAL.updateAt(day, market) * 60) * 1000;
      if (t > now.getTime() && !CAL.closed(day, market)) return new Date(t);
    }
    return null;
  }
  // the words for a half day, while its market is still to close too (site/calendar.js); null on any other day
  function halfText(date, market, d) { const s = session(market, d); return CAL.halfText(date, market, s.date === date && ["before", "pre", "regular"].includes(s.name)); }
  // "today at 16:40 HKT" / "on Wednesday at 16:25 New York time"
  function whenText(market, date, d) {
    if (!date) return "";
    const s = session(market, d), p = parts(market, date);
    const dayTxt = p.date === s.date ? "today" : "on " + date.toLocaleDateString("en-US", { timeZone: ZONE[market], weekday: "long" });
    return `${dayTxt} at ${exClock(date, market)} ${CITY[market]}${inNY(date, market)}`;
  }

  // "on Monday at 09:30 HKT (…)": the next opening
  function opens(market, s, now) {
    const open = nextOpen(market, now), od = open ? parts(market, open) : null;
    return open ? `${od.date === s.date ? "today" : "on " + open.toLocaleDateString("en-US", { timeZone: ZONE[market], weekday: "long" })} at 09:30 ${CITY[market]}${inNY(open, market)}` : "";
  }
  // nobody trades today though the calendar says so (a storm, a day of mourning): the live job has seen it today, from a source
  // that answered (without an answer nobody knows)
  const noTrading = (market, st, d) => !!(st && st.no_trading_today && !(st.failed > (st.ok || 0)) && st.updated && day(Date.parse(st.updated) / 1000, market) === today(market, d));
  // one line on the state of a market, e.g. "US pre-market trading (thin, from 04:00); the regular session opens
  // today at 09:30 New York time."
  function marketLine(market, st, d) {
    const now = d || new Date(), s = session(market, now), n = NAME[market];
    if (s.name === "holiday" || (noTrading(market, st, now) && s.name !== "weekend")) return `${n} market: no trading today (a holiday), so no new prices. It opens ${opens(market, s, now)}.`;
    const when = opens(market, s, now);
    const c = s.half ? (market === "HK" ? "12:00" : "13:00") : "16:00";
    if (s.name === "regular") return s.half ? `${n} market open; half day: it closes at ${c} ${CITY[market]}.` : `${n} market open.`;
    if (s.name === "lunch") return `${n} market: lunch break until 13:00 HKT.`;
    if (s.name === "pre") return `${n} pre-market trading (thin, from 04:00); the regular session opens ${when}.`;
    if (s.name === "post") return `${n} market closed at ${c} ${CITY[market]}${s.half ? " (half day)" : ""}; after-hours trading (thin) until ${s.half ? "17:00" : "20:00"}.`;
    if (s.name === "before") return `${n} market opens ${when}${market === "US" ? "; pre-market trading from 04:00" : ""}.`;
    return `${n} market closed${s.half ? ` at ${c} ${CITY[market]} (half day)` : ""}; it opens ${when}.`;
  }
  // the same line in plain words
  function marketLinePlain(market, st, d) {
    const now = d || new Date(), s = session(market, now), n = NAME[market];
    if (s.name === "holiday" || (noTrading(market, st, now) && s.name !== "weekend")) return `${n} stock market: closed today (a holiday), so there are no new prices. It opens ${opens(market, s, now)}.`;
    const when = opens(market, s, now);
    const c = s.half ? (market === "HK" ? "12:00" : "13:00") : "16:00";
    if (s.name === "regular") return s.half ? `${n} stock market: open now, but only for half a day: it closes at ${c} ${CITY[market]}.` : `${n} stock market: open now.`;
    if (s.name === "lunch") return `${n} stock market: on a lunch break until 13:00 HKT.`;
    if (s.name === "pre") return `${n} stock market: early trading before the opening (few people trade, from 04:00). The normal session starts ${when}.`;
    if (s.name === "post") return `${n} stock market: closed at ${c} ${CITY[market]}${s.half ? " (half day)" : ""}. Late trading (few people trade) goes on until ${s.half ? "17:00" : "20:00"}.`;
    if (s.name === "before") return `${n} stock market: opens ${when}${market === "US" ? "; some early trading happens from 04:00" : ""}.`;
    return `${n} stock market: closed${s.half ? ` at ${c} ${CITY[market]} (half day)` : ""}. It opens ${when}.`;
  }
  const marketLineHTML = (market, st, d) => {
    const e = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const a = e(marketLine(market, st, d)), b = e(marketLinePlain(market, st, d));
    return typeof window !== "undefined" && window.L ? window.L(a, b) : b;
  };

  // ------------------------------------------------------------------ prices
  // minutes of regular trading since a price was last read, 0 outside trading hours. Hong Kong's prices come 15 minutes late, so its first
  // reading of the day is at 09:35 and the first after lunch at 13:10; the minutes before that don't count.
  function unread(market, readSec, d, any) {      // any: also in the lunch break and just after the close
    const now = d || new Date(), s = session(market, now);
    if (s.name !== "regular" && !any) return 0;
    const h = CAL.hours(s.date, market), r = readSec ? parts(market, new Date(readSec * 1000)) : null, open = h.open + (market === "HK" ? 5 : 0);
    const from = r && r.date === s.date ? Math.max(open, r.mins) : open, gap = h.lunch ? Math.max(0, Math.min(s.mins, 790) - Math.max(from, 745)) : 0;
    return Math.max(0, s.mins - from - gap);
  }
  // The last moment before `d` from which on a reading has the last price of a part of the day, in UTC seconds: the end of the morning in
  // Hong Kong or the end of the day, 15 minutes later in Hong Kong. It counts 15 minutes after that, when the next readings are there too.
  const lastEnd = once((market, d) => {
    const loc = Math.floor((d ? d.getTime() : Date.now()) / 1000) + offsetMin(market, d) * 60, late = market === "HK" ? 15 : 0;
    for (let k = 0; k < 15; k++) {
      const t0 = Math.floor(loc / 86400) * 86400 - k * 86400, h = CAL.hours(isoOf(t0 * 1000), market);
      if (!CAL.closed(isoOf(t0 * 1000), market)) for (const x of [h.end, h.lunch && h.lunch[0]]) if (x && t0 + (x + late + 15) * 60 <= loc) return barUTC(market, t0 + (x + late) * 60);
    }
    return 0;
  }, (market, d) => market + minute(d));
  // Is a price that was read at readSec only "the last good one"? In trading hours after STALE_MIN trading minutes without a reading, and that
  // stays so in the lunch break and after the close. And when the last reading came before the end of the morning or of the day (3 minutes are
  // allowed): then it is a price from the middle of the day, not the last one of the morning and not the closing price.
  const isOld = once((market, readSec, d) => {
    const s = session(market, d), h = CAL.hours(s.date, market), late = market === "HK" ? 15 : 0, n = Math.floor((d ? d.getTime() : Date.now()) / 1000);
    if (!CAL.closed(s.date, market) && s.mins > h.open) {
      const end = h.lunch && s.mins < h.lunch[1] ? h.lunch[0] : h.end, over = s.mins - end - late;
      if (unread(market, readSec, new Date((over > 0 ? n - over * 60 : n) * 1000), true) > STALE_MIN) return true;
    }
    return readSec > 0 && readSec < lastEnd(market, d) - 180;
  }, (market, readSec, d) => market + readSec + "/" + minute(d));
  // what the page must say about a price: its source, when it was last read, and whether it is only the last good one
  function origin(q, market, d) {
    const read = q && q[9] > 0 ? q[9] : null;
    return { source: SOURCES[(q && q[10]) || 0], read, readAt: read ? when(read, market, d) : "", stale: read !== null && isOld(market, read, d) };
  }
  // where a market's prices come from now, when that isn't the first source alone: [Pro, Plain], else null. st: status.json
  function sourceNote(market, st, d) {
    const now = d || new Date(), x = ((st && st.markets) || {})[market] || {}, by = x.by, P = (st && st.price_source) || {};
    if (!by || !(by[1] > 0) || session(market, now).name !== "regular") return null;
    const n = by[0] + by[1], rest = P.rest_until && Date.parse(P.rest_until) > now.getTime() ? clock(Date.parse(P.rest_until) / 1000, market) : "";
    return by[0] > by[1] ? [`Backup source (${SOURCES[1]}) for ${by[1]} of ${n} prices: ${SOURCES[0]} did not answer for them.`, `${by[1]} of ${n} prices come from our second source (${SOURCES[1]}), because the first one (${SOURCES[0]}) did not answer for them.`]
      : [`Prices come from the backup source (${SOURCES[1]}): ${SOURCES[0]} is not answering${rest ? `; next try after ${rest}` : ""}.`, `Prices now come from our second source (${SOURCES[1]}), because the first one (${SOURCES[0]}) does not answer${rest ? `. We ask it again after ${rest}` : ""}.`];
  }
  // one market's prices as a whole: missing = the live files can't be read; stale = isOld(), also after the close; readAt = the last
  // reading; ended = the last day of which a part has ended; open = it trades now; note = sourceNote()
  async function health(market, d, fresh) {
    const doc = await get(market + "/quotes.json", age(fresh)), st = await get("status.json", age(fresh));
    const open = session(market, d).name === "regular" && !noTrading(market, ((st && st.markets) || {})[market], d);
    const newest = doc && doc.q ? Object.values(doc.q).reduce((m, q) => Math.max(m, q[9] || 0), 0) : 0;
    return { open, missing: !doc, readAt: newest ? when(newest, market, d) : "", ended: day(lastEnd(market, d), market), stale: doc ? (open || newest > 0) && isOld(market, newest, d) : open, note: sourceNote(market, st, d) };
  }
  // high, low, volume: the day's numbers of the regular session, null when the source didn't give them. volume is the number of shares
  // traded since the opening (Hong Kong and the US alike), without the trading before the opening and after the closing
  function shape(q, market) {
    const reg = q[3] > 0 ? q[3] : null, sess = q[4] || "regular", has = (x) => (x > 0 ? x : null);
    return { ...origin(q, market), price: q[0], prev: q[1], time: q[2], at: when(q[2], market), date: day(q[2], market), session: sess, open: has(q[5]), high: has(q[6]), low: has(q[7]), volume: has(q[8]),
             reg, change: q[1] > 0 ? q[0] / q[1] - 1 : null, regChange: reg && q[1] > 0 ? reg / q[1] - 1 : null,
             extChange: reg && sess === "post" ? q[0] / reg - 1 : null };
  }
  // GitHub caches each file for up to 5 minutes on its own, so the quotes file and a bars file can come from two
  // consecutive refreshes: the page uses whichever is newer in both places, so it shows one latest price
  const barsPath = (r) => r.market + "/bars/" + r.id.replace(":", "_") + ".json";
  function withBars(q, bf, market) {            // q: a quotes row; returns the row moved to the bars' last price if newer
    if (!q || !bf || !(bf.t_last > q[2]) || !bf.bars || !bf.bars.length) return q;
    const last = bf.bars[bf.bars.length - 1], sess = sessionOfBar(market, last[0]);
    const reg = bf.bars.filter((b) => sessionOfBar(market, b[0]) === "regular");
    const out = [last[4], q[1], bf.t_last, reg.length ? reg[reg.length - 1][4] : q[3], sess];
    if (q.length > 5) out.push(...q.slice(5, 9), Math.max(q[9] || 0, bf.t_last), bf.src || 0);
    return out;
  }
  function patchBars(bf, q) {                   // extend the bars with a newer quote
    if (!bf || !q || !bf.bars || !bf.bars.length || !(q[2] > (bf.t_last || Infinity))) return bf;
    const off = bf.tz_offset || 0, last = bf.bars[bf.bars.length - 1], slot = Math.floor((q[2] + off) / 300) * 300;
    if (slot < last[0]) return bf;
    const out = Object.assign({}, bf, { bars: bf.bars.slice(), t_last: q[2] });
    if (slot === last[0]) out.bars[out.bars.length - 1] = [last[0], last[1], Math.max(last[2], q[0]), Math.min(last[3], q[0]), q[0]];
    else out.bars.push([slot, last[4], Math.max(last[4], q[0]), Math.min(last[4], q[0]), q[0]]);
    return out;
  }
  // fresh: true = ask again now; "kept" = the answer that is here already, without a request (see beat)
  const age = (fresh) => (fresh === "kept" ? Infinity : fresh ? 0 : undefined);
  // the latest price of one security when it is newer than the full update's close (otherwise null): a later day,
  // or the same day's after-hours trading
  async function quote(r, fresh) {
    const doc = await get(r.market + "/quotes.json", age(fresh));
    let q = doc && doc.q && doc.q[r.id];
    if (!q || !(q[0] > 0) || !(q[2] > 0)) return null;
    if (store[barsPath(r)]) q = withBars(q, await store[barsPath(r)].p, r.market);   // only if the chart loaded it
    const out = Object.assign(shape(q, r.market), { made: doc.generated });
    const pd = String(r.price_date || "");
    if (out.date < pd || (out.date === pd && out.session !== "post")) return null;
    out.sameDay = out.date === pd;          // after hours of the day the full update already has
    return out;
  }
  // who gave a closing price, for a file that doesn't say it (price_source; none before Dec 26, 2026): the source of the last live price, when that is
  // the same price of the same day. Otherwise it isn't known: ""
  async function closeSource(r) {
    const doc = await get(r.market + "/quotes.json"), q = doc && doc.q && doc.q[r.id], x = q && q[0] > 0 && q[2] > 0 ? shape(q, r.market) : null;
    return x && x.session === "regular" && x.date === r.price_date && Math.abs(x.price / r.price - 1) < 1e-5 ? x.source : "";
  }
  // every security's latest price for one market (Quick trades and the rankings)
  async function quotes(market, fresh) {
    const doc = await get(market + "/quotes.json", age(fresh));
    if (!doc || !doc.q) return null;
    const out = {};
    for (const [id, q] of Object.entries(doc.q)) if (q[0] > 0 && q[2] > 0) out[id] = shape(q, market);
    return { made: doc.generated, session: doc.session, q: out };
  }
  async function status(fresh) { return get("status.json", age(fresh)); }
  // the quick-trade scores worked out during the day (scripts/live_grades.js), or null
  async function grades(market, fresh) {
    const p = market + "/grades.json", d = await get(p, fresh ? 0 : undefined, 25000);
    if (d && lastSeen[p] === undefined) lastSeen[p] = d.generated;
    return d && d.live && d.version >= 5 && d.rows ? d : null;       // 5: the label rule per market (older scores are not mixed in)
  }
  // today's 5-minute bars of one security: {day, prev, bars: [[exchange-clock seconds, o, h, l, c], ...]}; asked for
  // only when the quotes file lists the security (it lists exactly those with bars), so no request ends in "not found"
  async function bars(r, fresh) {
    const doc = await get(r.market + "/quotes.json", age(fresh));
    if (!doc || !doc.q || !doc.q[r.id]) return null;
    return patchBars(await get(barsPath(r), fresh ? 0 : undefined), doc.q[r.id]);
  }

  // merge live bars into the nightly chart data (P: daily file, I: 5-minute file). The full update's bars are kept
  // (they have volumes); live bars extend them, replace a session the full update saw only in part, and add the US
  // pre-market and after hours (flagged in I.x). The daily file gets a provisional bar for a newer day, built from
  // the regular session only. Returns null when the live data adds nothing.
  // q: quote(), whose high, low and volume of the day belong to the same regular session: a 5-minute bar of the feed can miss a short peak
  // A volume that the feed doesn't have (its 5-minute bars have none) is null, never 0
  const known = (v) => (typeof v === "number" && isFinite(v) ? v : null);
  function merge(P, I, L, market, q) {
    const B = (L && L.bars) || [];
    if (!P || !P.d || !B.length) return null;
    const mk = market || (L && L.id && String(L.id).startsWith("HK") ? "HK" : "US");
    const src = I && I.t ? I : { t: [], o: [], h: [], l: [], c: [], v: [] };
    const lastLive = B[B.length - 1][0];
    const lastNight = src.t.length ? src.t[src.t.length - 1] : -Infinity;
    if (lastLive <= lastNight) return null;
    // the full update's last bar is final once its session had ended; before that, live bars win from that bar on
    const nightDone = src.t.length > 0 && Math.floor((((lastNight % 86400) + 86400) % 86400) / 60) >= regularEnd(mk, lastNight) - 10;
    const liveFrom = nightDone ? lastNight + 1 : lastNight;
    const rows = new Map();
    src.t.forEach((t, k) => rows.set(t, [t, src.o[k], src.h[k], src.l[k], src.c[k], known((src.v || [])[k]), 0]));
    for (const b of B) if (b[0] >= liveFrom || !rows.has(b[0])) rows.set(b[0], [b[0], b[1], b[2], b[3], b[4], null, sessionOfBar(mk, b[0]) === "regular" ? 0 : 1]);
    const all = [...rows.values()].sort((a, b) => a[0] - b[0]);
    const col = (k) => all.map((x) => x[k]);
    const I2 = Object.assign({}, src.interval ? src : { interval: "5m" }, { t: col(0), o: col(1), h: col(2), l: col(3), c: col(4), v: col(5), x: col(6) });
    // provisional daily bar: the regular session of the latest day that has one, if newer than the daily file (or
    // a day the full update caught only in part)
    const P2 = Object.assign({}, P, { _tr: undefined });
    let daily = false;
    const regRows = all.filter((x) => x[6] === 0 && sessionOfBar(mk, x[0]) === "regular");
    if (regRows.length) {
      const dnum = Math.floor(regRows[regRows.length - 1][0] / 86400);
      const dayRows = regRows.filter((x) => Math.floor(x[0] / 86400) === dnum);
      const bar = { t: dnum, o: dayRows[0][1], h: Math.max(...dayRows.map((x) => x[2])), l: Math.min(...dayRows.map((x) => x[3])), c: dayRows[dayRows.length - 1][4], v: null };
      if (q && q.session !== "pre" && q.date === new Date(dnum * 864e5).toISOString().slice(0, 10)) {
        if (q.high > bar.h) bar.h = q.high;
        if (q.low > 0 && q.low < bar.l) bar.l = q.low;
        if (q.volume > 0) bar.v = q.volume;
      }
      const d = P.d, n = d.t.length;
      const fresh = dayRows[dayRows.length - 1][0] > lastNight || !nightDone;
      if (d.t[n - 1] < dnum || (d.t[n - 1] === dnum && fresh && dayRows[dayRows.length - 1][0] >= liveFrom)) {
        P2.d = { t: d.t.slice(), o: d.o.slice(), h: d.h.slice(), l: d.l.slice(), c: d.c.slice(), v: d.v.slice() };
        if (d.t[n - 1] === dnum) { P2.d.h[n - 1] = Math.max(d.h[n - 1], bar.h); P2.d.l[n - 1] = Math.min(d.l[n - 1], bar.l); P2.d.c[n - 1] = bar.c; if (bar.v !== null && !(d.v[n - 1] >= bar.v)) P2.d.v[n - 1] = bar.v; }
        else for (const k of ["t", "o", "h", "l", "c", "v"]) P2.d[k].push(bar[k]);
        daily = true;
      }
    }
    return { P: P2, I: I2, upTo: lastLive, bars: B.length, daily, extended: B.some((b) => sessionOfBar(mk, b[0]) !== "regular") };
  }

  // ------------------------------------------------------------------ refresh while a page is open
  const watchers = new Set(), beats = new Set(), lastSeen = {};
  let timer = null, polledAt = 0, beatAt = 0;
  function watch(fn) {
    watchers.add(fn);
    if (!timer) { timer = setInterval(() => { tick(); beatAll(); }, TICK_MS); setTimeout(tick, 400); }
    return () => watchers.delete(fn);
  }
  // Prices get older while nothing new comes in, and just then no watcher is called. beat(fn) calls fn about once a minute, and when the
  // reader comes back to the page, to judge them again by the clock (with fresh = "kept", so nothing is asked for).
  function beat(fn) { beats.add(fn); return () => beats.delete(fn); }
  function beatAll(now) {
    if (typeof document !== "undefined" && document.hidden || !(now || Date.now() - beatAt >= 60000)) return;
    beatAt = Date.now();
    for (const fn of [...beats]) { try { fn(); } catch (e) { /* a page that is gone */ } }
  }
  // look at the prices (and the scores, once a page has used them) and tell every part of the page that watches what changed
  async function poll() {
    polledAt = Date.now();
    const paths = MARKETS.flatMap((m) => [m + "/quotes.json"].concat(store[m + "/grades.json"] ? [m + "/grades.json"] : []));
    const docs = await Promise.all(paths.map((p) => get(p, 0, 25000))), changed = { HK: false, US: false };
    docs.forEach((d, i) => { const g = d && d.generated, p = paths[i]; if (g && g !== lastSeen[p]) { changed[p.slice(0, 2)] = true; lastSeen[p] = g; } });
    await get("status.json", 0);
    if (changed.HK || changed.US) for (const fn of [...watchers]) { try { fn(changed); } catch (e) { /* a page that is gone */ } }
    return changed;
  }
  // the newest version now, when the reader asks (or no signpost was found). ok: it is the newest for sure; changed: per market
  async function refresh() { const ok = await follow() || await newest(); return { ok, changed: await poll() }; }
  let ticking = false;
  async function tick() {
    if (ticking || (typeof document !== "undefined" && document.hidden) || !watchers.size) return;
    ticking = true;
    try {
      if (await follow()) { await poll(); return; }
      const now = Date.now(), lost = MARKETS.map((m) => asked[m]).filter((q) => q && now - q.next >= LOST_MS && now - q.next < 20 * 60000 && q.n < TRIES && now - q.at >= GAP_MS);
      const st = lost.length ? await get("status.json") : null, still = lost.filter((q) => MARKETS.some((m) => asked[m] === q && Date.parse((((st && st.markets) || {})[m] || {}).next) === q.next));
      if (still.length && !(left !== null && left < KEEP)) { still.forEach((q) => { q.n++; q.at = now; }); if (await newest()) await get("status.json", 0); await poll(); }
      else if (now - polledAt >= POLL_MS) await poll();
    } finally { ticking = false; }
  }
  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", () => { if (!document.hidden) { tick(); beatAll(true); } });
    // what the first loads saw, so the first poll reports only real changes
    polledAt = Date.now();
    MARKETS.forEach((m) => get(m + "/quotes.json").then((d) => { const p = m + "/quotes.json"; if (d && lastSeen[p] === undefined) lastSeen[p] = d.generated; }));
  }

  // any other file of the branch "live", such as news/US_NVDA.json; null when there is none. A file that did not come is asked for once more,
  // and file.why[path] says what the null means: "none" = there is no such file, "error" = it could not be loaded ("" = it came)
  async function file(path) {
    const d = await get(path), c = file.asked[path];
    if (d) { file.why[path] = ""; return d; }
    if (c && Date.now() - c.at < POLL_MS - 5000) return c.p;
    const e = file.asked[path] = { at: Date.now() };
    e.p = within(fetch(`https://raw.githubusercontent.com/${repo()}/${version() || "live"}/${path}`, { cache: "no-store" }).then(async (r) => (r.ok ? { d: await r.json() } : { why: r.status === 404 ? "none" : "error" })).catch(() => null), 8000)
      .then((a) => { file.why[path] = a ? a.why || "" : "error"; if (file.why[path] === "error") delete file.asked[path]; return (a && a.d) || null; });
    return e.p;
  }
  file.why = {}; file.asked = {};
  W.LIVE = { file, EVERY, SOURCES, STALE_MIN, health, unread, isOld, sourceNote, quote, closeSource, quotes, bars, status, grades, merge, watch, beat, refresh, day, clock, when, repo, session, parts, nextOpen, marketLine, marketLineHTML, sessionOfBar, offsetMin,
             zone, barUTC, nextUpdate, whenText, halfText, CITY, _poll: poll, _tick: tick, _follow: follow, _beat: beatAll };
  if (node) module.exports = { EVERY, SOURCES, STALE_MIN, unread, isOld, when, origin, sourceNote, merge, session, clock, day, CITY, nextOpen, marketLine, sessionOfBar, offsetMin, parts, withBars, patchBars,
                                                         zone, barUTC, nextUpdate, whenText, halfText };
})();
