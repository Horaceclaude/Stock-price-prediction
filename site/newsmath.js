/* News in numbers: fixed formulas, no AI. The same headlines, the same word lists and the same prices always give the same points.
   Used by the program that works out the scores (scripts/news_rules.js, site/quickgrade.js) and by the news card on the stock page.

     V = stories of the last 24 hours ÷ stories per day over the last 30 days          how loud
     P, N = phrases of the good and the bad list (news_words.json) found in headlines
     T = (P − N) ÷ (P + N), 0 without any                                              which way
     E = 1 when results or a legally required report are due within the holding time (5 trading days), else 0

     news points = 5 + 4·Ts·m + 2·A + 1·G + 1·K − 1·E − 4·B − 2·R + 1·M, never below 0 or above 10

     Ts = (P − N) ÷ (P + N + 2)       T, but one single word doesn't count like twenty
     m  = 0.5 + V ÷ 4, from 0.5 to 1  fresh news counts more than old news; 0.75 while V isn't known yet
     A  = (U − D) ÷ (U + D + 1)       analysts' upgrades (U) against downgrades (D), last 5 trading days
     G  = the same for raised and lowered price targets (by at least 5%)
     K  = +1 or −1 when the price confirms the headlines: it moved the same way by at least 3% and 1.5 usual days' moves against its market
     B  = 1 for a bad official paper or new shares while the price is low, or bad news found by key words that the price confirms
     R  = 1 when the price fell with its results      M = 1 when the fall is the whole market's
   B, R and M were tested on the years since 2015; the other weights are judgement: there is no free archive of headlines to test them on. */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const CJK = /[\u4e00-\u9fff]/g, clamp = (x, a, b) => Math.max(a, Math.min(b, x)), H = 3600;
  const W = { neutral: 5, most: 10, tone: 4, analysts: 2, targets: 1, confirm: 1, event: -1, bad: -4, results: -2, market: 1 };
  const MAX = 100, READY = 0.9, DAYS = 30;      // headlines counted at most; share of the last 30 days that must have been read before V counts

  // ------------------------------------------------------------------ traditional → simplified characters, one for one
  let map = null;
  const setSimple = (d) => { map = new Map([...d.t].map((c, i) => [c, [...d.s][i]])); };
  const fold = (s) => (map ? [...s].map((c) => map.get(c) || c).join("") : s);

  // ------------------------------------------------------------------ the lists: phrases → search patterns
  function split(p) {                                                        // at every | that isn't inside ( )
    const out = [""]; let d = 0;
    for (const c of p) { d += (c === "(") - (c === ")"); if (c === "|" && d === 0) out.push(""); else out[out.length - 1] += c; }
    return out;
  }
  const size = (p) => Math.max(...split(p).map((q) => q.replace(/[()*.]/g, "").length + 6 * (q.split("..").length - 1) + 6 * (q.split(".{0").length - 1)));
  function english(p) {
    return new RegExp(split(p).map((q) => "(?<![\\w-])" + q.trim().replace(/[\\^$+?{}[\]]/g, "\\$&").replace(/\s*\.\.\s*/g, "\u0001").replace(/\./g, "\\.").replace(/\*/g, "\\w*").replace(/\(/g, "(?:")
      .replace(/ /g, "\\s+").replace(/\u0001/g, "(?:\\s+[\\w$&.%'’\u0002-]+){0,3}?\\s+") + "(?![\\w-])").join("|"), "gi");
  }
  const literal = (s) => s.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&");
  // a phrase that can't be read (a bracket forgotten when the list was changed) is left out and named in C.bad; the others still count
  function compile(w) {
    const bad = [], one = (L, make) => {
      const list = (xs, side) => (xs || []).map((p) => { try { return { side, p, n: size(p), re: make(p) }; } catch (e) { bad.push(p); return null; } }).filter((q) => q && !q.re.test("")).sort((a, b) => b.n - a.n || (a.p < b.p ? -1 : a.p > b.p ? 1 : 0));
      return list(L.neutral, 0).concat(list(L.positive, 1).concat(list(L.negative, -1)).sort((a, b) => b.n - a.n || b.side - a.side || (a.p < b.p ? -1 : a.p > b.p ? 1 : 0)));
    };
    const off = [...w.en.turned_off_by].sort((a, b) => b.length - a.length).map(literal).join("|");
    const some = (xs, make) => (xs || []).map((p) => { try { return new RegExp(make(p).source, "i"); } catch (e) { bad.push(p); return null; } }).filter((r) => r && !r.test(""));
    return { bad, noEn: some(w.en.cancels_headline, english), noZh: some(w.zh.cancels_headline, (p) => new RegExp(fold(p))), en: one(w.en, english), zh: one(w.zh, (p) => new RegExp(fold(p), "g")),
             notEn: new RegExp(`(?<!\\w)(?:${off || "(?!)"})(?:\\W+[\\w'’-]+){0,2}\\W*$`, "i"), notZh: new RegExp(`(?:${w.zh.turned_off_by.map((x) => literal(fold(x))).join("|") || "(?!)"}).{0,1}$`), version: w.version };
  }

  // ------------------------------------------------------------------ one headline
  const chinese = (t) => (t.match(CJK) || []).length >= 4;
  // the part of a headline that names the company, cut at ; | : , "as", "amid", "despite", "after", "while", "but"; all of it when none does.
  // "Nvidia falls as AMD jumps" says "falls" about Nvidia and "jumps" about AMD. A part right behind it that begins with "shares", "stock",
  // "its" or 股價 is about the same company
  const SAME = /^(?:its|the|their)?\s*(?:shares?|stock|its)\b|^(?:股价|股票|股份|盘前|盘后|市值)/i;
  function about(t, names) {
    const parts = chinese(t) ? t.split(/[;；|｜，　 ]+/) : t.split(/\s*(?:[;|:,]|\s[-–—]\s|\b(?:as|amid|despite|after|while|but|though)\b)\s*/i), low = names.filter(Boolean).map((n) => n.toLowerCase());
    const mine = parts.map((p) => !!p && low.some((n) => p.toLowerCase().includes(n))), keep = parts.filter((p, i) => mine[i] || (i > 0 && mine[i - 1] && SAME.test(p)));
    return keep.length ? keep.join(" ; ") : t;
  }
  // { p, n, hits: [[words found, +1 or −1 or 0 (a neutral phrase, turned off or said again)]] }
  function count(title, names, C) {
    const zh = chinese(title), nm = (names || []).map((n) => (zh ? fold(n) : n)), hits = [];
    const full = (zh ? fold(title) : title).replace(/’/g, "'");
    if ((zh ? C.noZh : C.noEn).some((r) => r.test(full))) return { p: 0, n: 0, hits };                          // a denial: it did not happen
    let t = about(full, nm), p = 0, n = 0;
    for (const x of nm.filter(Boolean).sort((a, b) => b.length - a.length)) t = t.replace(new RegExp(literal(x), "gi"), (m) => "\u0002".repeat(m.length));      // the company's own name says nothing (Best Buy, 理想)
    for (const q of zh ? C.zh : C.en) {
      let once = false;
      q.re.lastIndex = 0;
      for (const m of [...t.matchAll(q.re)]) {
        const at = m.index, w = m[0];
        if (!w.trim() || t.slice(at, at + w.length).includes("\u0000")) continue;
        const off = q.side !== 0 && (zh ? C.notZh : C.notEn).test(t.slice(0, at).split("\u0000").pop());
        t = t.slice(0, at) + "\u0000".repeat(w.length) + t.slice(at + w.length);
        hits.push([w, off || once ? 0 : q.side]);                          // a phrase counts once per headline
        if (q.side && !off && !once) { if (q.side > 0) p++; else n++; once = true; }
      }
    }
    return { p, n, hits };
  }

  // ------------------------------------------------------------------ all headlines of one stock or fund
  const secs = (iso) => Date.parse(iso) / 1000;
  const tone = (p, n) => (p + n ? (p - n) / (p + n) : 0), steady = (p, n) => (p - n) / (p + n + 2);
  // bad news found by key words (engine/headlines.py) as headlines; analysts' actions have a term of their own
  const events = (list) => (list || []).filter((e) => !e.firm && e.t).map((e) => ({ t: e.t, s: /investing\.com/.test(e.u || "") ? "Investing.com" : "Defense World", d: `${e.d}T00:00Z`, u: e.u, k: "a", w: 1 }));
  // items: of news/<id>.json; only stories about it (w 1) by newsrooms, the company or official bodies; since: day number, its own day not included
  function headlines(items, names, C, since, now) {
    const seen = new Set(), out = { p: 0, n: 0, of: 0, list: [] };
    for (const x of items || []) {
      if (!x.w || !"aro".includes(x.k) || secs(x.d) > now || Math.floor(secs(x.d) / 86400) <= since) continue;
      const key = x.t.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      if (++out.of > MAX) { out.of = MAX; break; }
      const c = count(x.t, names, C);
      out.p += c.p; out.n += c.n;
      if (c.p || c.n) out.list.push({ t: x.t, s: x.s, d: x.d, u: x.u, p: c.p, n: c.n, hits: c.hits.filter((h) => h[1]) });
    }
    return out;
  }
  // hr: [[hour number, stories first seen in it], …]; full: share of the last 30 days that was read
  function volume(hr, now, full) {
    const h = Math.floor(now / H), sum = (n) => (hr || []).reduce((s, [k, c]) => (k > h - n && k <= h ? s + c : s), 0), last = sum(24), month = sum(24 * DAYS);
    return { last, month, v: full >= READY && month > 0 ? last / (month / DAYS) : null };
  }
  const balance = (u, d) => (u - d) / (u + d + 1);
  const loud = (v) => (v === null || v === undefined ? 0.75 : clamp(0.5 + v / 4, 0.5, 1));

  // ------------------------------------------------------------------ the points
  // x: { p, n, v, up, down, raised, cut, k, e, b, r, m }. Returns { score, sum, terms: { name: points } }
  function points(x) {
    const z = (q) => q || 0, terms = { tone: W.tone * steady(z(x.p), z(x.n)) * loud(x.v), analysts: W.analysts * balance(z(x.up), z(x.down)), targets: W.targets * balance(z(x.raised), z(x.cut)),
                    confirm: W.confirm * z(x.k), event: W.event * z(x.e), bad: W.bad * z(x.b), results: W.results * z(x.r), market: W.market * z(x.m) };
    for (const k of Object.keys(terms)) terms[k] = Math.round(terms[k] * 100) / 100 + 0;                  // points with two decimals, as the page shows them
    const sum = Math.round(100 * Object.values(terms).reduce((s, q) => s + q, W.neutral)) / 100;
    return { score: clamp(sum, 0, W.most), sum, terms };
  }

  const API = { W, MAX, READY, DAYS, setSimple, fold, compile, count, about, events, headlines, volume, tone, steady, balance, loud, points };
  if (node) {
    const fs = require("fs"), path = require("path"), read = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, f), "utf8"));
    setSimple(read("t2s.json"));
    // a file that is no longer valid stops nothing: no word counts until it is repaired, and the log says so
    API.words = () => {
      let w = null;
      try { w = read("news_words.json"); } catch (e) { console.error(`site/news_words.json can't be read, so no word counts: ${e.message}`); }
      const none = { positive: [], negative: [], neutral: [], turned_off_by: [], cancels_headline: [] }, C = compile({ en: Object.assign({}, none, (w || {}).en), zh: Object.assign({}, none, (w || {}).zh), version: (w || {}).version });
      if (C.bad.length) console.error(`site/news_words.json: left out, not readable: ${C.bad.join(" / ")}`);
      return C;
    };
    module.exports = API;
  } else window.NEWSMATH = API;
})();
