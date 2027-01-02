/* The quick-trade score during the trading day. After every price refresh (every 5 minutes while a market trades)
   scripts/live_grades.js works out every score again from the latest prices and the day's official company news; site/live.js
   fetches that file (grades.json, one per market). This file decides which score is the current one (today's live one, or the
   closing one of the full update), says how old its price is and what has changed since the update before, and draws today's
   history. Used by the stock page (quicktrade.js) and by the Quick trades list (quick.js). An old score is never shown as if it
   were current: when no fresh data came in, the page says "not updated" and why. */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const L = node ? require("./lang.js") : window.L, QG = node ? require("./quickgrade.js") : window.QUICKGRADE;
  const CAL = node ? require("./calendar.js") : window.CALENDAR, LV = node ? require("./live.js") : window.LIVE, M = node ? require("./metrics.js") : window.METRICS;
  const LIMIT = { US: 20, HK: 30 };                     // a newest price older than this many trading minutes gets a warning
  const NAME = { US: "US", HK: "Hong Kong" }, LUNCH = [720, 780];
  const FULL = { HK: "17:40", US: "17:25" };            // the full update with the official closing prices is usually in by then
  const HEAVY = 1.5, LIGHT = 0.6;                       // volume against the usual volume by the same time of the day
  const KEYS = ["moment", "strength", "odds", "news", "safety"];
  const esc = L.esc, isNum = (x) => typeof x === "number" && isFinite(x), pct = QG.pct;
  const hm = (min) => `${String(Math.floor(min / 60)).padStart(2, "0")}:${String(Math.floor(min % 60)).padStart(2, "0")}`;
  const dayText = (iso, year) => L.date(iso, { weekday: 1, year });
  const minuteOf = (sec, m) => LV.parts(m, new Date(sec * 1000)).mins;
  const sg = (v, d) => (v > 0 ? "+" : v < 0 ? "−" : "±") + Math.abs(v).toFixed(d || 0);      // "+2", "−3", "±0"
  const pair = (a, b) => [a, b === undefined ? a : b], both = (p) => L(p[0], p[1]);
  const partsOf = (g) => KEYS.map((k) => g.pts[k]);

  // ------------------------------------------------------------------ the files, and which score is the current one
  // files from before December 28, 2026 call a Watch without a tested gain "No tested gain after costs"
  function named(g) {
    for (const x of Object.values((g || {}).rows || {})) if (x.v === QG.UNPROVEN) x.v = "Watch";
    // files from before December 28, 2026 left out V = 0 (no story in 24 hours). Certain where stories of the 30 days are counted and the same
    // reading gave other names a V (the same rule as in scripts/news_log.py)
    const E = Object.values((g || {}).rows || {}).map((x) => (x.nw || {}).eq).filter((e) => e && e.at), read = new Set(E.filter((e) => e.v > 0).map((e) => e.at));
    for (const e of E) if (read.has(e.at) && e.month > 0 && e.v === undefined && e.last === undefined) e.v = e.last = 0;
    for (const z of Object.values((g || {}).snaps || {})) if (z && z.counts && z.counts[QG.UNPROVEN]) { z.counts.Watch = (z.counts.Watch || 0) + z.counts[QG.UNPROVEN]; delete z.counts[QG.UNPROVEN]; }
    return g;
  }
  let G = null, gAt = 0, ST = null;                     // the closing scores of the full update; the live job's status
  const D = { US: null, HK: null };                     // the live scores of each market
  const closeDay = (m) => (((G || {}).market || {})[m] || {}).day || "";
  // id: a share's own page needs only its own row, and asks for two small files with just that one (a full file already here is used)
  const file = async (f) => { try { const x = await fetch(f, { cache: "no-cache" }); if (x.ok) { const g = await x.json(); if (g && g.rows) return named(g); } } catch (e) { /* the ones already here stay */ } return null; };
  let one = null, asked = {};                           // the name when G holds one row only; the requests under way
  async function closing(id) {
    // asked for again when a market's day has ended and its official closing scores should be in
    const due = G && ["US", "HK"].some((m) => D[m] && D[m].over && D[m].day > closeDay(m)) && Date.now() - gAt > 10 * 60000;
    if (!G || due || (one && one !== id)) {
      const k = id && (!G || one) ? id : "";
      if (!asked[k]) asked[k] = (async () => {
        gAt = Date.now();
        const [own, about] = k ? await Promise.all([file(`data/score/${k.replace(":", "_")}.json`), file("data/score/about.json")]) : [];
        if (own && about && own.rows[k] && own.generated === about.generated) { if (!G || one) { G = Object.assign(about, own); one = k; } return; }
        const all = await file("data/quick_grades.json");
        if (all) { G = all; one = null; }
      })().finally(() => { delete asked[k]; });
      await asked[k];
    }
    return G;
  }
  async function load(markets, fresh, id) {
    const all = await Promise.all([closing(id), LV.status(fresh)].concat(markets.map((m) => LV.grades(m, fresh))));
    ST = all[1] || ST;
    markets.forEach((m, i) => { if (all[i + 2]) D[m] = named(all[i + 2]); });
    return closing(id);
  }
  // the live file is the newer one: from a later day than the closing scores, or the same closing scores with later news, worked out with
  // the same rules (a live run that began before a change of the rules goes on with the old ones for some hours)
  function newer(d, g, m) {
    if (!d || !g) return false;
    const c = ((g.market || {})[m] || {}).day || "";
    return d.day > c || (d.day === c && d.base === d.day && Date.parse(d.generated) > Date.parse(g.generated) && (!(g.history || {}).made || d.rules === g.history.made));
  }
  // live scores of a run that still works with older rules can't say who is one of today's Buys: until the next live run (within minutes) or
  // the update after the close, the pages show the closing scores with their Buys
  const older = (m) => { const made = ((G || {}).history || {}).made; return !!made && newer(D[m], G, m) && D[m].rules !== made; };
  const current = (m) => (newer(D[m], G, m) && !older(m) ? D[m] : null);
  const row = (id) => { const d = current(id.slice(0, 2)), x = (d && d.rows[id]) || (G && G.rows ? G.rows[id] : null); return x ? Object.assign(x, { m: id.slice(0, 2) }) : null; };      // m: its market, for the reasons in words
  // how a score moved on the last trading day, also after the full update's closing score has taken over
  function track(id) {
    const m = id.slice(0, 2), d = D[m], g = d && d.rows[id];
    return g && g.lv && g.lv.hi && (current(m) || (d.day === closeDay(m) && (!((G || {}).history || {}).made || d.rules === G.history.made))) ? { lv: g.lv, day: d.day, g } : null;
  }

  // ------------------------------------------------------------------ the state of one market's scores
  // d: its live file when that is the current one, else null; close: the day of the closing scores; st: the live job's status
  function stateOf(m, d, close, st, now) {
    const s = LV.session(m, new Date(now)), hours = CAL.hours(s.date, m), today = !!d && d.day === s.date;
    const o = { market: m, now, ses: s.name, min: s.mins, date: s.date, hours, d, day: d ? d.day : close, today, kind: "close", upd: null, asof: null, delay: null, next: null, age: null, old: false, missing: false, stopped: false };
    if (d) {
      o.kind = d.n.done ? "done" : d.off || (!d.n.live && d.n.off > d.n.wait) ? "off" : d.over ? "over" : d.n.live ? "live" : "wait";
      o.upd = Date.parse(d.generated) / 1000;
      o.asof = d.asof || (d.last && d.last[1]) || null;
      // how late the source's prices are: only while the market trades (in the lunch break the newest price just gets older)
      if (d.last && o.kind !== "done") { const a = minuteOf(d.last[1], m), b = d.last[0]; if (b < hours.close && !(hours.lunch && b >= LUNCH[0] && b < LUNCH[1] + 20)) o.delay = Math.max(0, Math.ceil((Date.parse(d.last[2]) / 1000 - d.last[1]) / 60)); }
    }
    // trading minutes since the newest price of today (without one: since the opening); the lunch break doesn't count
    if (!CAL.closed(s.date, m) && s.mins >= hours.open && (today || o.day < s.date)) {
      const from = today && o.asof ? minuteOf(o.asof, m) : hours.open, to = Math.min(s.mins, hours.close);
      o.age = Math.max(0, to - from - (hours.lunch ? Math.max(0, Math.min(to, LUNCH[1]) - Math.max(from, LUNCH[0])) : 0));
      o.old = !(today && (o.kind === "done" || o.kind === "over")) && o.age > LIMIT[m];
      o.missing = !today && o.old;
    }
    // no trading now, and the last update came before the end of the morning or of its day: these are no closing prices
    if (o.kind === "live" && s.name !== "regular" && !o.missing) o.old = o.stopped = o.old || !!(LV.isOld && LV.isOld(m, o.upd, new Date(now)));
    const x = ((st && st.markets) || {})[m], n = x && x.session !== "closed" ? Date.parse(x.next) : NaN;
    if (n > now - 30000) o.next = n / 1000;
    return o;
  }
  const state = (m, now) => { const o = stateOf(m, current(m), closeDay(m), ST, now || Date.now()); return older(m) ? Object.assign(o, { paused: true, old: false, missing: false }) : o; };

  const WHY = {
    source: pair("the price source delivered no fresh price", "the price source gave no fresh price"),
    history: pair("the site's own daily prices do not end on the previous trading day", "the site's own list of daily prices is missing a day"),
    index: pair("there is no price for the market's index fund, which the scores are measured against", "the price of the fund that stands for the whole market is missing, and the scores need it"),
    close: pair("the source's previous close does not match the official one", "the source's last closing price isn't the official one, so its numbers can't be trusted today"),
  };
  WHY.check = pair("a second program worked out its numbers again and got others", "a second program worked out its numbers again and got something else, so we don't show them");
  const NOT = "not updated — data unavailable";
  // every number is worked out twice (scripts/check_quick.py). one short line for the list: how many, and who has no score because of it
  function checkText(ms) {
    let n = 0, second = 0, out = [], no = false;
    for (const m of ms) {
      const c = (G || {}).check || null, q = c && (c.markets || {})[m], d = current(m), day = d && d.check;
      if (!q) { no = true; continue; }
      n += day ? day.numbers : q.numbers; second += q.second;
      out = out.concat((c.held || []).includes(m) ? [`all of ${NAME[m]}`] : Object.keys(c.wrong || {}).filter((i) => i.startsWith(m)).map((i) => i.slice(3)));
    }
    if (no || !n) return pair("The second calculation of these scores hasn't run for this update.", "These scores have not been worked out a second time yet, as they normally are.");
    const k = (x) => x.toLocaleString("en-US"), some = out.slice(0, 6).join(", ") + (out.length > 6 ? " ..." : "");
    return pair(`Double-checked: ${k(n)} numbers recalculated by a second, separate program${second ? `; ${k(second)} closing prices compared with a second source` : ""}. ${out.length ? `No score, because the check failed: ${some}.` : "No differences."}`,
      `Checked twice: a second, separate program worked out all ${k(n)} numbers again${second ? `, and ${k(second)} closing prices were compared with a second source` : ""}. ${out.length ? `No score, because something didn't match: ${some}.` : "Everything matched."}`);
  }
  // why this one has no score: what the check found, or null
  const failed = (id) => { const c = (G || {}).check; return !c ? null : (c.wrong || {})[id] ? c.wrong[id] : (c.held || []).includes(id.slice(0, 2)) ? ["too many names of this market failed"] : null; };
  // the day of the prices behind the scores that are shown: before the first prices of a day, its live file is there already, but holds the last close
  const priceDay = (o) => (o.kind === "wait" || o.kind === "off" ? (o.d && o.d.base) || o.day : o.day);
  // one market's line: [Pro, Plain], both as page HTML
  function stateText(o) {
    const m = o.market, n = NAME[m], c = LV.CITY[m], d = o.d, at = o.upd ? `${dayText(o.day, true)}, ${LV.clock(o.upd, m)}` : "", newest = o.asof ? hm(minuteOf(o.asof, m)) : "", next = o.next ? hm(minuteOf(o.next, m)) : "";
    const last = dayText(priceDay(o), true);
    const late = o.delay === null ? pair("") : o.delay < 2 ? pair(", quoted within 2 minutes of the trade", ", less than 2 minutes after the trade") : pair(`, quoted ${o.delay} minutes after the trade`, `, because free prices reach us ${o.delay} minutes late here`);
    const nxt = next ? pair(` Next update about ${next}.`, ` The next update comes at about ${next}.`) : pair("");
    const cnt = d && d.n.live ? ((k) => pair(` ${d.n.live.toLocaleString("en-US")} of ${k} securities recalculated from today's prices${d.n.off ? `, ${d.n.off} not updated` : ""}${d.n.wait ? `, ${d.n.wait} not traded yet` : ""}.`, ` ${d.n.live.toLocaleString("en-US")} of ${k} were worked out again from today's prices${d.n.off ? `, ${d.n.off} were not updated` : ""}${d.n.wait ? `, ${d.n.wait} have not been traded yet` : ""}.`))(d.n.live + d.n.off + d.n.wait) : pair("");
    const open = () => { const d0 = new Date(o.now), t = LV.nextOpen(m, d0); return t ? LV.whenText(m, t, d0) : ""; };
    const j = (...xs) => pair(xs.map((x) => x[0]).join(""), xs.map((x) => x[1]).join(""));
    const fresh = pair(` Last updated ${esc(at)}: newest trade ${newest}${late[0]}.`, ` Last updated ${esc(at)}, with prices up to ${newest}${late[1]}.`);
    if (o.paused) return pair(`<b>${n}: scores and Buys from the close of ${last}</b> (official closing prices). The scoring rules changed today; live scores return with the next live run, after today's close at the latest.`, `<b>${n}: scores and Buys from the closing prices of ${last}.</b> We changed the rules today, so the scores don't move for now. They follow the market again after the next restart, at the latest after today's close.`);
    if (o.missing) return pair(`<b>${n}: ${NOT}.</b> No update has arrived today. Shown: scores at the close of ${last}.`, `<b>${n}: ${NOT}.</b> No update has come in today. You see the scores from the closing prices of ${last}.`);
    if (o.kind === "off") { const w = WHY[d.off] || WHY.source, g = d.last ? [` Shown: the last good scores, updated ${hm(d.last[0])} ${c}.`, ` You see the last good scores, from ${hm(d.last[0])} ${c}.`] : [` Shown: scores at the close of ${last}.`, ` You see the scores from the closing prices of ${last}.`];
      return j(pair(`<b>${n}: ${NOT}</b> at ${esc(at)}: ${w[0]}.`, `<b>${n}: ${NOT}</b> at ${esc(at)}: ${w[1]}.`), g, nxt); }
    if (o.stopped) { const upTo = `${o.today ? "" : dayText(o.day) + ", "}${newest || "–"} ${c}`, lunch = o.today && o.ses === "lunch";
      return j(lunch ? pair(`<b>${n}: lunch break (12:00–13:00 ${c}).</b>`, `<b>${n}: the market is on its lunch break (12:00–13:00 ${c}).</b>`) : pair(`<b>${n}: trading has ended.</b>`, `<b>${n}: trading has ended${o.today ? " for today" : ""}.</b>`),
        pair(` The updates stopped before that: the scores use prices up to ${upTo}, not the ${lunch ? "morning's" : "day's"} last ones. Last updated ${esc(at)}.`, ` The updates stopped before that, so the scores use prices up to ${upTo}, not the last ones of the ${lunch ? "morning" : "day"}. Last updated ${esc(at)}.`), o.today ? cnt : pair("")); }
    if (o.kind === "live") {
      if (o.ses === "lunch") return j(pair(`<b>${n}: lunch break (12:00–13:00 ${c}).</b> The scores use the morning's last prices.`, `<b>${n}: the market is on its lunch break (12:00–13:00 ${c}).</b> The scores use the last prices of the morning.`), pair(` Last updated ${esc(at)}: newest trade ${newest}. Trading resumes at ${hm(LUNCH[1])}; the first afternoon prices arrive about 13:20.`, ` Last updated ${esc(at)}, with prices up to ${newest}. Trading starts again at ${hm(LUNCH[1])}, and the first afternoon prices reach us at about 13:20.`), cnt);
      if (o.ses === "regular" && o.hours.lunch && o.min >= LUNCH[1] && o.min < LUNCH[1] + 20 && o.asof && minuteOf(o.asof, m) <= LUNCH[0]) return j(pair(`<b>${n}: trading has resumed, first afternoon prices awaited.</b> The scores use the morning's last prices.`, `<b>${n}: the lunch break is over, and we are waiting for the first prices of the afternoon.</b> The scores use the last prices of the morning.`), pair(` Last updated ${esc(at)}: newest trade ${newest}. The first afternoon prices arrive about 13:20.`, ` Last updated ${esc(at)}, with prices up to ${newest}. The first afternoon prices reach us at about 13:20.`), nxt, cnt);
      if (o.ses === "regular") return j(o.old ? pair(`<b>${n}: updates are late.</b>`, `<b>${n}: the updates are late.</b>`) : pair(`<b>${n}: live scores.</b>`, `<b>${n}: the scores follow the market now.</b>`), fresh, nxt, cnt);
      return j(pair(`<b>${n}: trading has ended.</b> The day's last prices are still coming in.`, `<b>${n}: trading has ended for today.</b> The last prices of the day are still coming in.`), fresh, nxt, cnt);
    }
    if (o.kind === "over") return j(pair(`<b>${n}: closed.</b> The scores use the day's last prices.`, `<b>${n}: closed.</b> The scores use the last prices of the day.`), pair(` Last updated ${esc(at)}.`), cnt, pair(` The full update with the official closing prices follows at about ${FULL[m]} ${c}.`, ` The full update with the official closing prices comes at about ${FULL[m]} ${c}.`));
    // the market has just opened: no price of today yet (or not even the first live file)
    const none = o.kind === "close" && o.day < o.date;
    if ((o.kind === "wait" || none) && o.ses === "regular") return j(pair(`<b>${n}: open, first prices awaited.</b> Shown: scores at the close of ${last}${none ? "" : ", with the official company news up to now"}.`, `<b>${n}: just opened, we are waiting for the first prices.</b> You see the scores from the closing prices of ${last}${none ? "" : ", with the official company news up to now"}.`), m === "HK" ? pair(" Hong Kong prices are delayed by 15 minutes, so the first ones arrive about 09:50.", " Hong Kong prices come 15 minutes late, so the first ones arrive at about 09:50.") : pair(""), pair(at ? ` Last updated ${esc(at)}.` : ""), nxt);
    const when = open(), first = m === "HK" ? ["; the first prices arrive about 09:50", ", and the first prices reach us at about 09:50"] : ["", ""];
    const live = when ? pair(` Live scores start with the opening ${esc(when)}${first[0]}.`, ` Live scores start when the market opens ${esc(when)}${first[1]}.`) : pair("");
    if (o.kind === "wait" || o.kind === "done") return j(pair(`<b>${n}: scores at the close of ${last}</b>, with the official company news up to now.`, `<b>${n}: scores from the closing prices of ${last}</b>, with the official company news up to now.`), pair(` Last updated ${esc(at)}.`), live);
    return j(pair(`<b>${n}: scores at the close of ${last}</b> (official closing prices).`, `<b>${n}: scores from the closing prices of ${last}</b> (the official ones).`), live);
  }
  // the warnings that belong to a market: old prices, news that couldn't be read
  function warnings(o) {
    const c = LV.CITY[o.market], out = [];
    if (o.stopped) out.push(pair("No update has arrived since then. The scores may be out of date.", "No update has come in since then. The scores may be out of date."));
    else if (o.old && !o.missing) out.push(o.asof && o.today ? pair(`Prices are old: the newest trade is from ${hm(minuteOf(o.asof, o.market))} ${c}, ${o.age} trading minutes ago (limit: ${LIMIT[o.market]}). The scores may be out of date.`, `These prices are old: the newest one is from ${hm(minuteOf(o.asof, o.market))} ${c}, ${o.age} trading minutes ago (the limit is ${LIMIT[o.market]}). The scores may be out of date.`)
      : pair(`No price of today has arrived, ${o.age} minutes after the opening (limit: ${LIMIT[o.market]}). The scores are those of the last close.`, `No price of today has come in, ${o.age} minutes after the opening (the limit is ${LIMIT[o.market]}). The scores are still those of the last closing prices.`));
    if (o.d && (o.kind === "live" || o.kind === "over")) { const n = o.d.n, k = n.live + n.wait + n.off;          // a large part of the market without fresh prices
      if (n.off >= 0.1 * k) out.push(pair(`${n.off.toLocaleString("en-US")} of ${k.toLocaleString("en-US")} securities: ${NOT}. The price source delivered no usable price for them at the last update; they keep their last good scores.`, `${n.off.toLocaleString("en-US")} of ${k.toLocaleString("en-US")} were ${NOT}. The price source gave no usable price for them at the last update, so they keep their last good scores.`)); }
    if (o.d && o.d.news && !o.d.news.ok && o.kind !== "done" && o.kind !== "over") { const r = o.d.news.read_utc ? LV.clock(Date.parse(o.d.news.read_utc) / 1000, o.market) : null;
      out.push(pair(`The official company news has not been read completely ${r ? `since ${esc(r)}` : "today"}, so no Buy is possible at the moment.`, `The official company news could not be read completely ${r ? `since ${esc(r)}` : "today"}, so nothing can be a Buy at the moment.`)); }
    return out;
  }
  const dot = (o) => `<span class="live-dot ${o.kind === "live" && o.ses === "regular" && !o.old ? "on" : ""}"></span>`;
  // one market's line and warnings, kept up to date by keep() (the age of the prices changes while nothing else does)
  function stateHTML(m, now) {
    const o = state(m, now), w = warnings(o), bad = o.missing || o.kind === "off";
    const src = LV.sourceNote ? LV.sourceNote(m, ST, new Date(o.now)) : null;                     // only while the backup source helps out
    return `<div class="${bad ? "ls-bad" : ""}">${bad ? "⚠ " : dot(o)}${both(stateText(o))}</div>${w.map((x) => `<div class="ls-bad">⚠ ${both(x)}</div>`).join("")}${src ? `<div class="muted">${both(src)}</div>` : ""}`;
  }
  const slot = (m) => `<div class="ls-state small" data-ls-state="${m}">${stateHTML(m)}</div>`;

  // ------------------------------------------------------------------ what changed
  const diff = (g, old) => KEYS.map((k, i) => [k, g.pts[k] - old[i]]).filter(([, v]) => Math.abs(v) >= 0.05).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  // against the update before, and against the last close: { from, to, d, at, labels: [before, now] or null, parts: [[part, points]] }
  function change(g, lv, what) {
    const last = what === "close", from = last ? lv.cl : lv.pv && lv.pv[1], old = last ? lv.cp : lv.pp;
    if (!isNum(from)) return null;
    const a = QG.label(from, g.no), b = QG.label(g.g, g.no), raw = old ? Math.round(old.reduce((x, y) => x + y, 0)) : null;
    // a limit can hold a score below the sum of its parts (too jumpy, no reliable average, ...): say so when that explains the change
    const held = g.raw - g.g > 1 ? { on: g.g, sum: g.raw } : raw !== null && raw - from > 1 ? { off: from } : null;
    return { from, to: g.g, d: g.g - from, at: last ? null : lv.pv[0], labels: a === b ? null : [a, b], parts: old ? diff(g, old) : [], held };
  }
  const heldText = (h) => (!h ? pair("") : h.on !== undefined ? pair(`; a limit holds the score at ${h.on} (its parts add up to ${h.sum}; the reason is below)`, `; a safety rule holds the score at ${h.on} (its parts add up to ${h.sum}; the reason is below)`)
    : pair(`; the limit that held the score at ${h.off} no longer applies`, `; the safety rule that held the score at ${h.off} no longer applies`));
  const partList = (xs) => pair(xs.map(([k, v]) => `${L.split(QG.NAMES[k])[0].toLowerCase()} ${sg(v, 1)}`).join(", "), xs.map(([k, v]) => `“${L.split(QG.NAMES[k])[1]}” ${sg(v, 1)}`).join(", "));
  // the time a security became a Buy today, or stopped being one: { now: true|false, at (minute), from, to } or null
  function buyMove(id) {
    const m = id.slice(0, 2), d = current(m), g = d && d.rows[id];
    if (!g || !g.lv) return null;
    const mv = (d.moves || []).filter((x) => x[1] === id).pop();
    if (g.v === "Buy") return mv && mv[3] === "Buy" ? { now: true, at: mv[0], from: mv[4], to: mv[5] } : null;
    return mv && mv[2] === "Buy" ? { now: false, at: mv[0], from: mv[4], to: mv[5], label: mv[3] } : null;
  }
  // the replay of past days starts one hour after the opening: nobody knows how good an earlier Buy is
  const early = (min) => (min < 630 ? pair(" Scores before 10:30 are untested: the first hour of trading is the most erratic.", " We could not test scores from before 10:30: prices jump around most in the first hour.") : pair(""));
  const volumeWord = (rv) => (rv >= HEAVY ? pair("heavy", "heavy trading") : rv <= LIGHT ? pair("light", "little trading") : pair("normal", "normal trading"));

  // short marks for the list: [class, Pro, Plain, Pro title, Plain title]
  function marks(id, g) {
    const lv = g && g.lv, m = id.slice(0, 2), out = [];
    if (!lv || !current(m)) return out;
    const b = buyMove(id), c = LV.CITY[m];
    if (b && b.now) out.push(["good", `NEW BUY ${hm(b.at)}`, `NEW BUY ${hm(b.at)}`, `Became a Buy at ${hm(b.at)} ${c}: score ${b.from} to ${b.to}`, `It became a Buy at ${hm(b.at)} ${c}: its score went from ${b.from} to ${b.to}`]);
    if (b && !b.now) out.push(["bad", `NO LONGER BUY ${hm(b.at)}`, `NO LONGER BUY ${hm(b.at)}`, `Stopped being a Buy at ${hm(b.at)} ${c}: score ${b.from} to ${b.to}`, `It stopped being a Buy at ${hm(b.at)} ${c}: its score went from ${b.from} to ${b.to}`]);
    if (lv.s === "off") out.push(["warn", "not updated", "not updated", `${NOT}: ${(WHY[lv.why] || WHY.source)[0]}`, `${NOT}: ${(WHY[lv.why] || WHY.source)[1]}`]);
    if (lv.s === "wait" && current(m).n.live) out.push(["", "no trade yet today", "not traded yet today", "No trade today up to the last update: the last closing score stands", "Nobody has traded it today up to the last update, so its last closing score still stands"]);
    if (lv.lo && lv.lo[1]) out.push(["warn", `low since ${hm(lv.lo[0])}`, `low since ${hm(lv.lo[0])}`, `Fell to a low level today at ${hm(lv.lo[0])} ${c}; it was not low at the last close`, `Its price fell to a low level today at ${hm(lv.lo[0])} ${c}; at the last closing price it wasn't low`]);
    if (lv.nl) out.push(["", `${lv.nl}-day low`, `lowest in ${lv.nl} days`, `Today's low is the lowest price in ${lv.nl} trading days`, `Today's lowest price is the lowest in ${lv.nl} trading days`]);
    if (isNum(lv.rv) && (lv.rv >= HEAVY || lv.rv <= LIGHT)) out.push(["", `volume ${lv.rv.toFixed(1)}×`, `${lv.rv.toFixed(1)}× usual trading`, `Volume so far is ${lv.rv.toFixed(1)} times the usual volume by this time of the day (${volumeWord(lv.rv)[0]})`, `So far it has been traded ${lv.rv.toFixed(1)} times as much as usual by this time of the day (${volumeWord(lv.rv)[1]})`]);
    if (lv.nw) out.push(["", `news ${lv.nw.length}`, `news ${lv.nw.length}`, `Official company news since the last close: ${lv.nw.length}`, `Official company news since the last closing price: ${lv.nw.length}`]);
    return out;
  }
  // has the score been worked out from today's trading?
  const moved = (g) => !!(g && g.lv && g.lv.hi && g.lv.hi.length);
  // under the score in the list: the change since the update before and since the last close, and today's line
  function moveCell(id, g) {
    const T = track(id), d = current(id.slice(0, 2)), lv = d ? g.lv : T && T.lv;
    if (!lv || !lv.hi || !lv.hi.length) return "";
    const up = d && lv.s !== "off" ? change(g, lv, "update") : null, cl = d ? change(g, lv, "close") : null, a = (x) => (x.d > 0 ? `<span class="pos">▲${x.d}</span>` : `<span class="neg">▼${-x.d}</span>`), day = d ? d.day : T.day;
    const txt = [up && up.d ? `<span class="nw"${L.attr("title", `Change since the update at ${hm(up.at)}`, `Change since the update at ${hm(up.at)}`)}>${a(up)}</span>` : "", cl ? `<span class="muted nw"${L.attr("title", `Change since the last close (${cl.from})`, `Change since the last closing price (${cl.from})`)}>${L("day", "today")} ${cl.d ? sg(cl.d) : "0"}</span>` : ""].filter(Boolean).join(" · ");
    return `<div class="small">${txt}</div>${spark(lv, id.slice(0, 2), day)}`;
  }
  // under the price in the list: its change since the last close and its time
  function priceCell(id, g) {
    const m = id.slice(0, 2), d = current(m), lv = d && g.lv, p = isNum(g.plan.c) ? g.plan.c : g.plan.e;
    if (!lv || !lv.t || !isNum(lv.pc)) { const x = d ? d.base : closeDay(m); if (g.idle) return `<div class="small muted">${window.PAGECORE.lastTrade(g.idle)}</div>`; return x ? `<div class="small muted nw">${L(`close ${dayText(x)}`, `closing price, ${dayText(x)}`)}</div>` : ""; }
    const c = p / lv.pc - 1, old = LV.day(lv.t, m) !== d.day;
    return `<div class="small nw"><span class="${c > 0 ? "pos" : c < 0 ? "neg" : ""}"${L.attr("title", "Change since the last close", "Change since the last closing price")}>${pct(c, 1, true)}</span> <span class="muted">${old ? dayText(LV.day(lv.t, m)) + " " : ""}${hm(minuteOf(lv.t, m))}</span></div>`;
  }
  // the label in a list, m: the market. What such scores were worth in the past stands once above the list (QTUI.recordPanel), and in the title
  const PILL = { Buy: "pill-total", Watch: "pill-warn", Avoid: "pill-na" };
  const warn = (m) => QG.warning((((G || {}).history || {}).markets || {})[m], m === "HK" ? "Hong Kong" : "US");
  const warnText = (v, m) => (v === "Watch" && m && (warn(m) || [])[0]) || "";      // the same words for a sentence; "" without
  const pill = (v, m) => { const w = v === "Watch" && m ? warn(m) : null; return `<span class="pill ${PILL[v] || "pill-na"}"${w ? L.attr("title", ...L.split(w[1])) : ""}>${esc(v)}</span>`; };
  const markHTML = (x) => `<span class="tag${x[0] ? " " + x[0] : ""}"${L.attr("title", x[3], x[4])}>${L(x[1], x[2])}</span>`;

  // ------------------------------------------------------------------ today's scores: a small chart, a line for the list, a table
  // the score at each minute as a step line: [[minute, score], ...], from the closing score at the opening to the last update
  function steps(lv, open, end) {
    const out = [[open, lv.cl]];
    for (const [t, v] of lv.hi) out.push([Math.max(open, Math.min(end, t)), v]);
    const last = out[out.length - 1];
    if (end > last[0]) out.push([end, last[1]]);
    return out;
  }
  const path = (pts, x, y) => pts.map(([t, v], i) => (i ? `H${x(t).toFixed(1)}V${y(v).toFixed(1)}` : `M${x(t).toFixed(1)} ${y(v).toFixed(1)}`)).join("");
  function spark(lv, m, day) {
    if (!lv || !lv.hi || !lv.hi.length) return "";
    const h = CAL.hours(day, m), end = Math.min(h.close, lv.at || h.close), pts = steps(lv, h.open, end), vs = pts.map((p) => p[1]), W = 84, H = 22;
    let lo = Math.min(...vs), hi = Math.max(...vs);
    if (hi - lo < 10) { const mid = (hi + lo) / 2; lo = mid - 5; hi = mid + 5; }
    const x = (t) => 3 + (W - 8) * (t - h.open) / (h.close - h.open), y = (v) => H - 4 - (H - 8) * (v - lo) / (hi - lo), z = pts[pts.length - 1];
    return `<svg class="ls-spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img"${L.attr("aria-label", `Score today: ${lv.cl} at the last close, ${lv.hi.map(([t, v]) => `${v} at ${hm(t)}`).join(", ")}`, `The score today: ${lv.cl} at the last closing price, ${lv.hi.map(([t, v]) => `${v} at ${hm(t)}`).join(", ")}`)}><path d="${path(pts, x, y)}" fill="none" stroke="var(--bar)" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${x(z[0]).toFixed(1)}" cy="${y(z[1]).toFixed(1)}" r="2.5" fill="var(--bar)"/></svg>`;
  }
  // no: the labels this market's scores have not earned (quickgrade.js)
  function chart(lv, m, day, no) {
    if (!lv || !lv.hi || !lv.hi.length) return "";
    const h = CAL.hours(day, m), end = Math.min(h.close, lv.at || h.close), pts = steps(lv, h.open, end), vs = pts.map((p) => p[1]), W = 460, H = 170, l = 4, r = 92, t = 14, b = 24, c = LV.CITY[m];
    const lo = Math.max(0, Math.min(60, ...vs) - 5), hi = Math.min(100, Math.max(QG.BUY, ...vs) + 5), z = pts[pts.length - 1];
    const x = (q) => l + (W - l - r) * (q - h.open) / (h.close - h.open), y = (v) => H - b - (H - b - t) * (v - lo) / (hi - lo);
    const line = (v, a) => `<line x1="${l}" x2="${W - r}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--text-secondary)" stroke-width="1" stroke-dasharray="6 4"/><text x="${W - r + 6}" y="${(y(v) + 4).toFixed(1)}" class="ls-t">${a ? a + " " : ""}${v}</text>`;
    const ticks = []; for (let q = Math.ceil(h.open / 60) * 60; q <= h.close; q += h.close - h.open > 240 ? 120 : 60) ticks.push(q);
    const first = x(Math.max(h.open, lv.hi[0][0])), yl = y(z[1]), near = [QG.WATCH, QG.BUY].some((v) => Math.abs(y(v) - yl) < 13);
    const lunch = h.lunch ? `<rect x="${x(LUNCH[0]).toFixed(1)}" y="${t}" width="${(x(LUNCH[1]) - x(LUNCH[0])).toFixed(1)}" height="${H - b - t}" fill="var(--border)" opacity="0.45"/><text x="${((x(LUNCH[0]) + x(LUNCH[1])) / 2).toFixed(1)}" y="${t + 11}" text-anchor="middle" class="ls-t">lunch</text>` : "";
    return `<div class="ls-chart" data-ls-chart="${esc(JSON.stringify({ p: pts, o: h.open, c: h.close, l, r, w: W, h: H, t, b, lo, hi, no }))}" tabindex="0" role="group"${L.attr("aria-label", `Quick-trade score during ${dayText(day)}: ${lv.cl} at the last close, now ${z[1]}. Use the arrow keys to read it.`, `The quick-trade score during ${dayText(day)}: ${lv.cl} at the last closing price, now ${z[1]}. Use the arrow keys to read it.`)}>
      <svg viewBox="0 0 ${W} ${H}" aria-hidden="true">${lunch}<line x1="${l}" x2="${W - r}" y1="${H - b}" y2="${H - b}" stroke="var(--border)"/>
        ${ticks.map((q) => `<text x="${x(q).toFixed(1)}" y="${H - 8}" text-anchor="${q === h.close ? "end" : "middle"}" class="ls-t">${hm(q)}</text>`).join("")}${[[QG.BUY, "Buy"], [QG.WATCH, "Watch"]].map(([v, w]) => line(v, no && no.includes(w) ? "" : w)).join("")}
        <path d="${path(pts, x, y)}" fill="none" stroke="var(--bar)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
        <circle cx="${x(h.open).toFixed(1)}" cy="${y(lv.cl).toFixed(1)}" r="3.5" fill="var(--surface-1)" stroke="var(--bar)" stroke-width="2"/><circle cx="${x(z[0]).toFixed(1)}" cy="${yl.toFixed(1)}" r="4.5" fill="var(--bar)" stroke="var(--surface-1)" stroke-width="2"/>
        <text x="${(near ? x(z[0]) + 4 : x(z[0]) + 9).toFixed(1)}" y="${(near ? yl + (yl > t + 26 ? -10 : 20) : yl + 5).toFixed(1)}" text-anchor="${near ? (x(z[0]) > 40 ? "end" : "start") : "start"}" class="ls-v">${z[1]}</text>
        <line class="ls-x" x1="0" x2="0" y1="${t}" y2="${H - b}" stroke="var(--text-secondary)" stroke-width="1" visibility="hidden"/></svg><div class="ls-tip" hidden></div></div>
      <div class="muted small">${L(`Score by time of day (${c}); the open circle is the score at the close before this day (${lv.cl}).${first > x(h.open) + 1 ? ` First live score at ${hm(lv.hi[0][0])}.` : ""}`, `The score by time of day (${c}). The open circle is the score at the closing price of the trading day before (${lv.cl}).${first > x(h.open) + 1 ? ` The first live score came at ${hm(lv.hi[0][0])}.` : ""}`)}</div>`;
  }
  // every change of the day, newest first
  function listHTML(lv, m, no) {
    const word = (v) => QG.label(v, no), rows = lv.hi.map(([t, v], i) => [t, v, i ? lv.hi[i - 1][1] : lv.cl]).reverse();
    const told = [lv.cl, ...lv.hi.map((x) => x[1])].some((v) => word(v) === "Watch") && warnText("Watch", m);      // once above the table, for every Watch in it
    return `${told ? `<p class="small muted">${L(`Watch: ${esc(told)}.`, `“Watch” is ${esc(told)}.`)}</p>` : ""}<div style="overflow:auto"><table class="small ls-list"><thead><tr><th>${L("Time", "Time")} (${LV.CITY[m]})</th><th class="num">${L("Score", "Score")}</th><th class="num">${L("Change", "Change")}</th><th>${L("Label", "Label")}</th></tr></thead><tbody>
      ${rows.map(([t, v, p]) => `<tr><td>${hm(t)}</td><td class="num">${v}</td><td class="num">${v === p ? "0" : sg(v - p)}</td><td>${word(v)}${word(v) !== word(p) ? ` <span class="tag">${L(`was ${word(p)}`, `was ${word(p)}`)}</span>` : ""}</td></tr>`).join("")}
      <tr><td>${L("last close", "last closing price")}</td><td class="num">${lv.cl}</td><td></td><td>${word(lv.cl)}</td></tr></tbody></table></div>`;
  }

  // the readout of the chart: pointer, touch and arrow keys
  function readout(el, minute) {
    const q = JSON.parse(el.dataset.lsChart), svg = el.querySelector("svg"), tip = el.querySelector(".ls-tip"), hair = el.querySelector(".ls-x"), end = q.p[q.p.length - 1][0];
    const at = Math.round(Math.max(q.o, Math.min(end, minute)));
    let v = q.p[0][1]; for (const [t, s] of q.p) if (t <= at) v = s;
    const x = q.l + (q.w - q.l - q.r) * (at - q.o) / (q.c - q.o), k = svg.getBoundingClientRect().width / q.w;
    hair.setAttribute("x1", x); hair.setAttribute("x2", x); hair.setAttribute("visibility", "visible");
    tip.textContent = ""; const b = document.createElement("b"); b.textContent = `${v} `; tip.append(b, `${QG.label(v, q.no)} · ${hm(at)}`);
    tip.hidden = false; tip.style.left = `${Math.min(x * k + 8, svg.getBoundingClientRect().width - tip.offsetWidth - 2)}px`;
    el._at = at;
  }
  function quiet(el) { el.querySelector(".ls-tip").hidden = true; el.querySelector(".ls-x").setAttribute("visibility", "hidden"); }

  // ------------------------------------------------------------------ one security's box on its page
  // r: the stock's data file; g: its current row; price: a function that writes a price
  function boxHTML(r, g, price) {
    const id = r.id, m = r.market, d = current(m), o = state(m), T = track(id), c = LV.CITY[m], lv = d ? g.lv : T && T.lv, live = lv && lv.s === "live", cur = esc(r.currency), P = (x) => `${cur} ${price(x)}`;
    const li = (a, b) => L.li(a, b), items = [], notes = [];
    if (d && lv) {
      const b = buyMove(id), pv = change(g, lv, "update"), cl = change(g, lv, "close");
      if (b && b.now) notes.push(["good", pair(`<b>New Buy today:</b> it became a Buy at ${hm(b.at)} ${c} (score ${b.from} to ${b.to}). In our test about 4 in 10 Buys of the trading day were no longer Buys at the close.${early(b.at)[0]}`, `<b>New Buy today:</b> it became a Buy at ${hm(b.at)} ${c} (its score went from ${b.from} to ${b.to}). In our test, about 4 in 10 of the Buys seen during the day were no longer Buys at the close.${early(b.at)[1]}`)]);
      if (b && !b.now) notes.push(["bad", pair(`<b>No longer a Buy:</b> it stopped being one at ${hm(b.at)} ${c} (score ${b.from} to ${b.to}).`, `<b>No longer a Buy:</b> it stopped being one at ${hm(b.at)} ${c} (its score went from ${b.from} to ${b.to}).`)]);
      if (lv.s === "off" && o.kind !== "off" && !o.missing) { const w = WHY[lv.why] || WHY.source, x = lv.why === "close" && isNum(lv.src) && isNum(lv.ours) ? ` (${P(lv.src)}; official: ${P(lv.ours)})` : "", g0 = lv.at ? pair(`the last good score, from ${hm(lv.at)} ${c}`, `the last good score, from ${hm(lv.at)} ${c}`) : pair(`the score at the close of ${dayText(d.base)}`, `the score from the closing price of ${dayText(d.base)}`);
        notes.push(["bad", pair(`<b>This one: ${NOT}.</b> At the last update, ${w[0]}${x}. Shown: ${g0[0]}.`, `<b>This one: ${NOT}.</b> At the last update, ${w[1]}${x}. You see ${g0[1]}.`)]); }
      if (lv.s === "wait" && d.n.live) notes.push(["", pair(`No trade today up to the last update: the closing score of ${dayText(d.base)} stands, with today's news.`, `Nobody has traded it today up to the last update, so the score from the closing price of ${dayText(d.base)} still stands, with today's news.`)]);
      if (live && d.asof && d.asof - lv.t > LIMIT[m] * 60 && !d.over) notes.push(["", pair(`Its last trade was at ${hm(minuteOf(lv.t, m))} ${c}; nobody has traded it since.`, `It was last traded at ${hm(minuteOf(lv.t, m))} ${c}; nobody has traded it since then.`)]);
      const lab = (x) => (x.labels ? `; label ${x.labels[0]} → <b>${x.labels[1]}</b>` : ""), dd = (x) => (x.d ? `<b class="${x.d > 0 ? "pos" : "neg"}">${sg(x.d)}</b> (${x.from} → ${x.to})` : `<b>0</b> (${x.to})`);
      const pl = (x) => { const q = partList(x.parts), h = x.d ? heldText(x.held) : pair(""); return x.parts.length ? pair(`: ${q[0]}${h[0]}`, `: ${q[1]}${h[1]}`) : h; };
      if (live || (lv.s === "done" && pv)) {
        if (pv) items.push(li(`<b>Since the update before (${hm(pv.at)}):</b> ${dd(pv)}${lab(pv)}${pl(pv)[0]}`, `<b>Since the update before (${hm(pv.at)}):</b> ${dd(pv)}${lab(pv)}${pl(pv)[1]}`));
        else items.push(li("<b>Since the update before:</b> this is today's first live score.", "<b>Since the update before:</b> this is the first live score of today."));
      }
      const from = d.from || d.base;
      if (cl && from < d.day && (live || lv.s === "wait" || (lv.s === "done" && lv.hi))) items.push(li(`<b>Since the close of ${dayText(from)}:</b> ${dd(cl)}${lab(cl)}${pl(cl)[0]}`, `<b>Since the closing price of ${dayText(from)}:</b> ${dd(cl)}${lab(cl)}${pl(cl)[1]}`));
    }
    if (d && live) {
      const p = isNum(g.plan.c) ? g.plan.c : g.plan.e, q = (x) => pct(p / x - 1, 1, true), f = g.f, pos = lv.h > lv.l ? Math.round(100 * (p - lv.l) / (lv.h - lv.l)) : null;
      items.push(li(`<b>Price ${P(p)}</b> at ${hm(minuteOf(lv.t, m))}: ${q(lv.pc)} vs the last close${lv.dv ? ` (less today's dividend of ${P(lv.dv)})` : ""}, ${q(lv.o)} vs today's first price (${P(lv.o)}).`, `<b>Price ${P(p)}</b> at ${hm(minuteOf(lv.t, m))}: ${q(lv.pc)} since the last closing price${lv.dv ? ` (after taking off today's dividend of ${P(lv.dv)})` : ""}, ${q(lv.o)} since today's first price (${P(lv.o)}).`));
      items.push(li(`<b>Today's range:</b> low ${P(lv.l)}, high ${P(lv.h)}${pos === null ? "" : `; the price is ${pos}% of the way up from the low`}. <b>Averages:</b> ${isNum(f.d20) ? `${pct(f.d20, 1, true)} vs 20 days` : "–"}${isNum(f.d50) ? `, ${pct(f.d50, 1, true)} vs 50 days` : ""}${isNum(f.d200) ? `, ${pct(f.d200, 1, true)} vs 200 days` : ""}.`, `<b>Today so far:</b> lowest ${P(lv.l)}, highest ${P(lv.h)}${pos === null ? "" : `; the price is ${pos}% of the way up from the lowest to the highest`}. <b>Against its average price:</b> ${isNum(f.d20) ? `${pct(f.d20, 1, true)} (20 days)` : "–"}${isNum(f.d50) ? `, ${pct(f.d50, 1, true)} (50 days)` : ""}${isNum(f.d200) ? `, ${pct(f.d200, 1, true)} (200 days)` : ""}.`));
      const was = lv.lo, nl = lv.nl ? pair(` Today's low is the lowest price in ${lv.nl} trading days.`, ` Today's lowest price is the lowest in ${lv.nl} trading days.`) : pair("");
      items.push(was ? li(`<b>Low level:</b> it fell to a low level today at ${hm(was[0])} ${c} and ${was[1] ? "is still there" : "has left it since"}.${nl[0]}`, `<b>Is the price low now?</b> It fell to a low level today at ${hm(was[0])} ${c} and ${was[1] ? "is still there" : "has come back up since"}.${nl[1]}`)
        : li(`<b>Low level:</b> no new drop to a low level today.${nl[0]}`, `<b>Is the price low now?</b> It has not newly dropped to a low level today.${nl[1]}`));
      if (isNum(lv.rv)) { const w = volumeWord(lv.rv), back = lv.rv >= HEAVY ? pair("the move is backed by real trading", "many people are behind this move") : lv.rv <= LIGHT ? pair("few trades are behind the move", "few people are behind this move") : pair("nothing unusual", "nothing unusual");
        items.push(li(`<b>Volume:</b> ${lv.rv.toFixed(1)} times the usual volume by this time of the day (${w[0]}): ${back[0]}. For information: it earns no points.`, `<b>How much it is traded:</b> ${lv.rv.toFixed(1)} times as much as usual by this time of the day (${w[1]}): ${back[1]}. This is only information: it earns no points.`)); }
      else items.push(li("<b>Volume:</b> unknown so far today.", "<b>How much it is traded:</b> not known yet today."));
    }
    if (d && lv && !r.is_etf) {
      const prev = lv.pv ? lv.pv[0] : null, now = d.news || {}, rd = now.read_utc ? LV.clock(Date.parse(now.read_utc) / 1000, m) : null;
      const one = (x) => { const k = L.split(QG.KIND[x.k] || QG.KIND.update), nu = x.seen && prev !== null && LV.day(x.seen, m) === d.day && minuteOf(x.seen, m) > prev, u = /^https:\/\//.test(x.u || "") ? ` <a href="${esc(x.u)}" target="_blank" rel="noopener noreferrer">${m === "US" ? "sec.gov" : "hkexnews.hk"}</a>` : "", t = x.h ? `: ${esc(String(x.h).slice(0, 110))}` : "";
        const f = (w, a, b) => `${nu ? `<span class="tag good">${a}</span> ` : ""}${dayText(x.d)}, ${esc(x.t || "")} ${c}: ${esc(w)}${t}${u}${x.after ? ` <span class="tag warn">${b}</span>` : ""}`;
        return pair(f(k[0], "new since the last update", "newer than this price"), f(k[1], "new since the last update", "newer than this price")); };
      if (lv.nw && lv.nw.length) { const xs = lv.nw.map(one); items.push(li(`<b>Official news since the last close:</b> ${xs.map((x) => x[0]).join("; ")}.`, `<b>Official company news since the last closing price:</b> ${xs.map((x) => x[1]).join("; ")}.`)); }
      else items.push(li(`<b>Official news since the last close:</b> none${rd ? ` (read at ${esc(rd)})` : ""}.`, `<b>Official company news since the last closing price:</b> none${rd ? ` (we read it at ${esc(rd)})` : ""}.`));
    }
    const day = d ? d.day : T ? T.day : null, ch = lv && lv.hi && day ? chart(lv, m, day, g.no) : "";
    const head = ch && !d ? L.p(`<b>How the score moved on ${dayText(day)}</b> (the score above is the official closing one):`, `<b>How the score moved on ${dayText(day)}</b> (the score above comes from the official closing price):`, "small") : "";
    return `<div class="ls-box" data-ls-box="${esc(id)}"><div class="ls-top">${slot(m)}${button()}</div>
      ${notes.map(([k, x]) => `<div class="ls-note ${k}">${both(x)}</div>`).join("")}
      ${head}<div class="ls-cols">${ch ? `<div>${ch}<details class="small"><summary>${L("Today's scores as a table", "Today's scores as a list")}</summary>${listHTML(lv, m, g.no)}</details></div>` : ""}${items.length ? `<ul class="small ls-items">${items.join("")}</ul>` : ""}</div></div>`;
  }

  // ------------------------------------------------------------------ the day at a glance, above the Quick trades list
  // name(id): the link with a security's symbol
  function dayHTML(name) {
    const out = [], list = (xs, f, max) => xs.slice(0, max).map(f).join(", ") + (xs.length > max ? ` and ${xs.length - max} more` : "");
    for (const m of ["US", "HK"]) {
      const d = current(m), n = NAME[m], c = LV.CITY[m];
      if (!d || !(d.n.live || d.over || (d.n.done && d.updates && d.updates.length))) continue;
      const E = Object.entries(d.rows), mv = E.map(([id, g]) => [id, g, buyMove(id)]).filter((x) => x[2]), yes = mv.filter((x) => x[2].now).sort((a, b) => b[1].g - a[1].g), no = mv.filter((x) => !x[2].now).sort((a, b) => b[2].at - a[2].at);
      const f = ([id, g, b]) => `${name(id)} ${g.g} (${hm(b.at)}, ${b.from} → ${b.to})`;
      if (yes.length) out.push(`<div class="ls-note good">${L(`<b>${n}: new Buy today (${yes.length}):</b> ${list(yes, f, 12)}. About 4 in 10 Buys of the trading day were no longer Buys at the close in our test.`, `<b>${n}: became a Buy today (${yes.length}):</b> ${list(yes, f, 12)}. In our test, about 4 in 10 of the Buys seen during the day were no longer Buys at the close.`)}</div>`);
      if (no.length) out.push(`<div class="ls-note bad">${L(`<b>${n}: no longer a Buy (${no.length}):</b> ${list(no, f, 12)}.`, `<b>${n}: stopped being a Buy today (${no.length}):</b> ${list(no, f, 12)}.`)}</div>`);
      const was = (g) => QG.label(g.lv.cl), is = (g) => QG.label(g.g);
      const up = E.filter(([, g]) => is(g) === "Watch" && was(g) === "Avoid").sort((a, b) => b[1].g - a[1].g), down = E.filter(([, g]) => is(g) === "Avoid" && was(g) === "Watch").length, low = E.filter(([, g]) => g.lv.lo && g.lv.lo[1] && g.lv.s !== "off").sort((a, b) => b[1].lv.lo[0] - a[1].lv.lo[0]);
      const g1 = ([id, g]) => `${name(id)} ${g.g}`, bits = [];
      if (!yes.length && !no.length && m === "US") bits.push(pair("no Buy has appeared or disappeared today", "nothing has become a Buy today, and nothing has stopped being one"));
      bits.push(pair(`Watch: ${up.length} new since the last close${up.length ? ` (${list(up, g1, 5)})` : ""}, ${down} dropped to Avoid`, `${up.length} moved up to Watch since the last closing price${up.length ? ` (${list(up, g1, 5)})` : ""}, and ${down} dropped from Watch to Avoid`));
      bits.push(low.length ? pair(`${low.length} fell to a low level today: ${list(low, ([id, g]) => `${name(id)} (${hm(g.lv.lo[0])}, score ${g.g})`, 6)}`, `the price of ${low.length} fell to a low level today: ${list(low, ([id, g]) => `${name(id)} (${hm(g.lv.lo[0])}, score ${g.g})`, 6)}`) : pair("no new low price levels today", "no price has newly fallen to a low level today"));
      out.push(`<p class="small">${L(`<b>${n} today:</b> ${bits.map((x) => x[0]).join("; ")}.`, `<b>${n} today:</b> ${bits.map((x) => x[1]).join("; ")}.`)}</p>`);
      for (const [k, a, b] of [["lunch", "Hong Kong lunch-break update", "Update at Hong Kong's lunch break"], ["noon", "New York noon update", "Update at noon in New York"]]) {
        const z = (d.snaps || {})[k];
        if (!z) continue;
        const q = QG.LABELS.map((k) => `${z.counts[k] || 0} ${k}`).join(", "), top = z.top.slice(0, 5).map(([id, v]) => `${name(id)} ${v}`).join(", "), when = `${hm(z.min)} ${c}`, upto = z.asof ? hm(minuteOf(z.asof, m)) : "–";
        out.push(`<p class="small">${L(`<b>${a}</b> (${when}, prices up to ${upto}): ${q}; ${z.moved} labels changed since the last close. Highest: ${top}.`, `<b>${b}</b> (${when}, with prices up to ${upto}): ${q}; ${z.moved} labels had changed since the last closing price. The highest: ${top}.`)}</p>`);
      }
    }
    return out.join("");
  }

  // ------------------------------------------------------------------ "Refresh now"
  let said = null;                                      // stays for a minute, also when the page draws itself again
  const button = () => `<span class="ls-refresh"><button type="button" class="ls-btn" data-ls-refresh>${L("Refresh now", "Refresh now")}</button><span class="small muted" data-ls-said aria-live="polite">${said && Date.now() - said.at < 60000 ? said.html : ""}</span></span>`;
  async function click(b) {
    const say = (p, q) => { said = { html: L(p, q), at: Date.now() }; document.querySelectorAll("[data-ls-said]").forEach((e) => { e.innerHTML = said.html; }); };
    b.disabled = true; say("Checking…", "Looking for newer prices…");
    const r = await LV.refresh(), t = ["US", "HK"].map((m) => state(m)).filter((o) => o.next).map((o) => o.next).sort()[0], m = t ? ["US", "HK"].find((q) => state(q).next === t) : null;
    const nxt = t ? pair(` Next update about ${esc(LV.clock(t, m))}.`, ` The next update comes at about ${esc(LV.clock(t, m))}.`) : pair("");
    if (!r.ok) say("GitHub did not name the newest version, so this can be up to 5 minutes behind.", "GitHub didn't answer, so what you see can be up to 5 minutes behind.");
    else if (r.changed.US || r.changed.HK) say(`Updated.${nxt[0]}`, `Updated just now.${nxt[1]}`);
    else say(`This is the newest version.${nxt[0]}`, `You already have the newest scores.${nxt[1]}`);
    document.querySelectorAll("[data-ls-refresh]").forEach((e) => { e.disabled = false; });
    b.disabled = false;
  }

  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("click", (e) => { const b = e.target.closest && e.target.closest("[data-ls-refresh]"); if (b) click(b); });
    const from = (e, el) => { const q = JSON.parse(el.dataset.lsChart), box = el.querySelector("svg").getBoundingClientRect(); return q.o + (q.c - q.o) * ((e.clientX - box.left) * q.w / box.width - q.l) / (q.w - q.l - q.r); };
    document.addEventListener("pointermove", (e) => { const el = e.target.closest && e.target.closest("[data-ls-chart]"); document.querySelectorAll("[data-ls-chart]").forEach((x) => { if (x !== el && x !== document.activeElement) quiet(x); }); if (el) readout(el, from(e, el)); });
    document.addEventListener("pointerdown", (e) => { const el = e.target.closest && e.target.closest("[data-ls-chart]"); if (el) readout(el, from(e, el)); });
    document.addEventListener("focusout", (e) => { const el = e.target.closest && e.target.closest("[data-ls-chart]"); if (el) quiet(el); });
    document.addEventListener("keydown", (e) => { const el = document.activeElement && document.activeElement.matches && document.activeElement.matches("[data-ls-chart]") ? document.activeElement : null;
      if (!el || !["ArrowLeft", "ArrowRight", "Escape"].includes(e.key)) return; e.preventDefault(); if (e.key === "Escape") return quiet(el);
      const q = JSON.parse(el.dataset.lsChart); readout(el, (isNum(el._at) ? el._at : q.p[q.p.length - 1][0]) + (e.key === "ArrowLeft" ? -5 : 5)); });
    // the age of the prices, and with it the warning, changes although nothing new comes in
    setInterval(() => document.querySelectorAll("[data-ls-state]").forEach((e) => { const h = stateHTML(e.dataset.lsState); if (e._h !== h) { e._h = h; e.innerHTML = h; } }), 20000);
  }

  // "can it rise or drop" in a list: the stock's own chances to stand 3% or more higher (lower) in 5 trading days (week() of movepace.js) and the usual range (move() of quickgrade.js); x: a row of the index, g: its row in quick_grades.json, G: that file
  function rise(x, g, G) {
    const S = ((((G || {}).history || {}).markets || {})[x.m]) || {}, fund = x.t === "ETF", v = QG.moveOf(S, { is_etf: fund }, g), of = (p) => Math.round(100 * p), m = NAME[x.m];
    if (g.change) return `<span class="muted"${L.attr("title", "Not shown: the share moves to another price scale within these days (rights issue, split or similar)", "No number: one share becomes worth something else within these days (new shares, a split or similar)")}>–</span>`;
    if (!v) return `<span class="muted"${L.attr("title", "Not measured: leveraged or inverse fund, too thinly traded or too volatile", "No number: a fund that multiplies or reverses an index, hardly traded, or too jumpy")}>–</span>`;
    const far = `<div class="small muted nw">${pct(v.lo, 1, true)} to ${pct(v.hi, 1, true)}</div>`;
    // a fund: our chances did not pass the test, so only how far such funds usually move
    if (!g.wk) return `<span${L.attr("title", "No chances of its own: for funds they did not pass our test. 80% of past cases ended in this range", "No chances here: for funds they did not pass our test. 8 out of 10 ended between these two changes")}>${far}</span>`;
    const q = QG.outOf100(g.wk), W = S.week, say = W ? W.check : null;
    return `<span class="nw"${say ? L.attr("title", `Average ${m} stock since ${W.first}: ${of(say.up.came)}% ended 3% or more higher, ${of(say.down.came)}% 3% or more lower`, `For all ${m} shares since ${W.first}: ${of(say.up.came)} of 100 ended 3% or more higher, ${of(say.down.came)} of 100 ended 3% or more lower`) : ""}><b>▲ ${esc(q.up)}%</b> <b>▼ ${esc(q.down)}%</b></span><div class="small nw">${esc(q.mid)}% ${L("in between", "in between")}</div>${far}`;
  }

  const API = { load, checkText, failed, current, row, track, state, stateOf, stateText, warnings, stateHTML, slot, change, buyMove, marks, markHTML, pill, rise, warnText, moved, moveCell, priceCell, spark, chart, listHTML, boxHTML, dayHTML, button, closeDay, newer, hm, dayText, priceDay, minuteOf, LIMIT, FULL,
                closing: () => G, live: (m) => D[m], _set: (g, d, st) => { if (g !== undefined) G = named(g); if (d) for (const m in d) D[m] = named(d[m]); if (st !== undefined) ST = st; } };
  if (node) module.exports = API; else window.LIVESCORE = API;
})();
