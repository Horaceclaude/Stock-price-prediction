/* "The news formula, with today's numbers": the part of the quick-trade card that shows how the news points were worked out, which words
   were found in which headline, both word lists, and a place to try other words. No AI: everything is counted again on this page with the
   same file the site's own program uses (newsmath.js), so a reader can check the points by hand. Own words stay on the reader's device and
   never change the site's score.
     table(eq)     the formula with its numbers (pure; tested in tests/test_news_math.py)
     html(r, row)  the folded box; the lists are fetched when it is opened */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const L = node ? require("./lang.js") : window.L, NM = node ? require("./newsmath.js") : window.NEWSMATH;
  const esc = L.esc, W = NM.W, KEY = "spp-news-words", n2 = (v) => v.toFixed(2).replace("-", "−"), pm = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(2), z = (v) => v || 0;

  // ------------------------------------------------------------------ the formula with its numbers
  function table(eq) {
    const q = eq || {}, x = NM.points(q), T = x.terms, p = z(q.p), n = z(q.n), Ts = NM.steady(p, n), m = NM.loud(q.v), known = typeof q.v === "number";
    const row = (a, b, sum, v) => `<tr><td>${L(a, b)}</td><td class="nb-f">${sum}</td><td class="num"><b>${v}</b></td></tr>`;
    const list = !!q.at, none = L("unavailable, counts as neutral", "unavailable, so it counts as neutral");
    const rows = [
      row("Start (neutral)", "Everybody starts in the middle", "", n2(W.neutral)),
      row("V: news volume, last 24 h ÷ daily average of 30 days", "V, how loud: stories in the last 24 hours ÷ stories on a usual day (of the last 30)", known ? `${z(q.last)} ÷ (${z(q.month)} ÷ 30) = ${n2(q.v)}` : L("not known yet: the 30 days are still being read, or there are no stories", "not known: the 30 days aren't fully read yet, or there were no stories"), "–"),
      row("m: weight from the volume, 0.5 + V ÷ 4 (0.5 to 1; 0.75 if V is unknown)", "m, how much the words count: 0.5 + V ÷ 4, at least 0.5 and at most 1 (0.75 when V isn't known)", known ? `0.5 + ${n2(q.v)} ÷ 4 → ${n2(m)}` : n2(m), "–"),
      row("T: keyword tone, (P − N) ÷ (P + N)", "T, which way: (good words − bad words) ÷ (good words + bad words)", list || p + n ? `(${p} − ${n}) ÷ (${p} + ${n}) = ${p + n ? n2(NM.tone(p, n)) : "0"}` : none, "–"),
      row(`Tone points: ${W.tone} × (P − N) ÷ (P + N + 2) × m`, `Points for the words: ${W.tone} × (P − N) ÷ (P + N + 2) × m. The extra 2 keeps one single word from counting like twenty`, `${W.tone} × ${n2(Ts)} × ${n2(m)}`, pm(T.tone)),
      row(`Analyst ratings: ${W.analysts} × (U − D) ÷ (U + D + 1)`, `Banks that think better (U) or worse (D) of it than before: ${W.analysts} × (U − D) ÷ (U + D + 1)`, `${W.analysts} × (${z(q.up)} − ${z(q.down)}) ÷ ${z(q.up) + z(q.down) + 1}`, pm(T.analysts)),
      row(`Price targets changed by ≥5%: ${W.targets} × (raised − cut) ÷ (raised + cut + 1)`, `Target prices changed by 5% or more: ${W.targets} × (raised − cut) ÷ (raised + cut + 1)`, `${W.targets} × (${z(q.raised)} − ${z(q.cut)}) ÷ ${z(q.raised) + z(q.cut) + 1}`, pm(T.targets)),
      row("K: price confirmation, +1 or −1", "K: the price moved strongly the same way as the headlines (+1 up, −1 down)", `K = ${pm(z(q.k)).replace(".00", "") || "0"}`, pm(T.confirm)),
      row("E: event flag, 1 if results or a filing are due within 5 trading days", "E: 1 when its results or a report required by law come out within 5 trading days, otherwise 0", `${W.event} × ${z(q.e)}`.replace("-", "−"), pm(T.event)),
      row("B: bad official paper or new shares at a low price, or confirmed bad news", "B: 1 for bad official news, new shares, or bad news that the price confirms", `${W.bad} × ${z(q.b)}`.replace("-", "−"), pm(T.bad)),
      row("R: decline on results", "R: 1 when the price fell with its results", `${W.results} × ${z(q.r)}`.replace("-", "−"), pm(T.results)),
      row("M: market-wide decline", "M: 1 when the whole market fell, not just this one", `${W.market} × ${z(q.m)}`, pm(T.market)),
    ];
    const cut = x.sum !== x.score ? L(` (kept between 0 and ${W.most})`, ` (never below 0 or above ${W.most})`) : "";
    return `<div style="overflow:auto"><table class="small nb-t"><thead><tr><th>${L("Term", "What is counted")}</th><th>${L("Today", "Today's numbers")}</th><th class="num">${L("Points", "Points")}</th></tr></thead><tbody>${rows.join("")}
      <tr class="qt-sum"><td><b>${L("News points", "News points, added up")}</b>${cut}</td><td class="nb-f">${n2(x.sum)}</td><td class="num"><b>${n2(x.score)}</b> ${L(`of ${W.most}`, `of ${W.most}`)}</td></tr></tbody></table></div>`;
  }

  const MISSES = [
    ["<b>V</b> sees attention, not whether the news is good. A busy reporting season looks loud too.", "<b>V</b> sees how much is written, not whether it is good or bad."],
    ["<b>T</b> only finds listed words. It misses sarcasm, context, facts below the headline and what was already expected; \"beats lowered estimates\" counts as good.", "<b>T</b> only looks for words from the lists. It doesn't understand jokes, sarcasm or the story behind a headline, and it doesn't know what people already expected."],
    ["Many headlines only repeat a price move, so part of the news points repeats what other parts of the score already see.", "Many headlines only say that the price went up or down. So some of the news points repeat what other parts of the score already know."],
    ["<b>E</b> says that a jump is likely, not in which direction. The safety part also gives 3 points only when no results are due.", "<b>E</b> only says that the price may jump soon, not up or down. The safety part looks at the same date too: it gives 3 points only when no results are due."],
    ["<b>B, R and M</b> were tested on prices and official papers since 2015. The other weights are judgment and have not been tested: no free archive of old headlines exists.", "<b>B, R and M</b> were tested on real prices since 2015. The other weights are a careful choice and have not been tested, because old headlines can't be had for free."],
  ];
  function html(r, row) {
    if (!row || !row.nw) return "";
    const eq = Object.assign({}, row.nw.eq);
    cards[r.id] = { r, eq };
    // stored numbers that don't give the published points are never shown as if they did; the lists and what they miss still are
    const same = Math.abs(NM.points(eq).score - row.pts.news) <= 0.005, sums = same ? table(eq) : `<p class="muted">${L("The stored inputs don't reproduce these news points, so they are not shown.", "The stored numbers don't add up to these news points, so we don't show them.")}</p>`;
    return `<details class="nb small" data-nb="${esc(r.id)}"><summary>${L("News formula with today's inputs, word lists and what they miss", "See the news formula with today's numbers, and the word lists")}</summary>
      ${sums}<p style="margin:10px 0 4px"><b>${L("What each term captures and misses", "What this can't see")}</b></p><ul>${MISSES.map(([a, b]) => L.li(a, b)).join("")}</ul><div class="nb-body">${L("Loading…", "Loading…")}</div></details>`;
  }
  const cards = {};

  // ------------------------------------------------------------------ what is fetched when the box is opened
  let words = null, asked = null;
  const json = (f) => fetch(f, { cache: "no-cache" }).then((q) => { if (!q.ok) throw new Error(f); return q.json(); });
  const load = () => (asked = asked || Promise.all([json("news_words.json"), json("t2s.json")]).then(([w, t]) => { NM.setSimple(t); words = w; return w; }).catch(() => { asked = null; return null; }));
  const stored = () => { try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { return null; } };
  const lines = (t) => [...new Set(t.split(/\n+/).map((x) => x.trim()).filter(Boolean))];
  const asText = (w, side) => w.en[side].concat(w.zh[side]).join("\n");
  const every = (w, k) => (w.en[k] || []).concat(w.zh[k] || []).map(esc).join(" · ");
  const own = (w, o) => { const cut = (t, zh) => lines(t).filter((x) => /[\u4e00-\u9fff]/.test(x) === zh); return o ? { version: "own", en: Object.assign({}, w.en, { positive: cut(o.p, false), negative: cut(o.n, false) }), zh: Object.assign({}, w.zh, { positive: cut(o.p, true), negative: cut(o.n, true) }) } : w; };
  const hit = (x) => x.hits.map(([t, s, on]) => `<span class="nb-w ${on === 0 ? "nb-0" : s > 0 ? "nb-g" : "nb-b"}">${s > 0 ? "+" : "−"} ${esc(t)}</span>`).join(" ");
  const gray = (h) => h.list.some((x) => x.hits.some((q) => q[2] === 0));
  let tried = "Nvidia shares jump after it raises its outlook";

  async function fill(box) {
    const el = box.querySelector(".nb-body"), c = cards[box.dataset.nb], id = box.dataset.nb;
    if (!el || !c || el.dataset.on) return;
    el.dataset.on = "1";
    const [w, D, H, F] = await Promise.all([load(), window.LIVE.file("news/" + id.replace(":", "_") + ".json"), window.LIVE.file("headlines.json"), window.PCHART ? window.PCHART.files(c.r) : null]);
    if (!document.body.contains(el)) return;
    if (!w) { el.dataset.on = ""; el.innerHTML = `<p class="warn-text">${L("The word lists could not be loaded. Close and open this box to try again.", "The word lists didn't load. Close this box and open it again.")}</p>`; return; }
    const C = NM.compile(w), eq = c.eq, names = ((D && D.nm) || []).concat(c.r.symbol), at = eq.at ? Date.parse(eq.at) / 1000 : null;
    const items = NM.events(((H && H.names) || {})[id]).concat((D && D.items) || []), count = (C0) => (eq.since && at ? NM.headlines(items, names, C0, Math.floor(Date.parse(eq.since) / 864e5), at) : null), h = count(C);
    // a headline about an analyst's new rating also says whether it names a target price, and what the price had done before
    const day = F && F[0] && F[0].d, px = day ? { t: day.t, c: window.QUICKGRADE.adjust(day, F[0].div).c } : null, rated = (x) => { const q = c.r.is_etf ? null : NM.headNote(Object.assign({ w: 1, k: "a" }, x), names, c.r.market, px); return q ? `<br><span class="muted">${L(esc(q[0]), esc(q[1]))}</span>` : ""; };
    const same = h && h.p === z(eq.p) && h.n === z(eq.n);
    const list = !h ? `<p>${L("No news list was available when this score was made.", "There was no news list when this score was made.")}</p>`
      : `<p>${L(`${h.of} headlines counted (newest ${NM.MAX} at most), after ${window.METRICS.day(eq.since)} and up to ${esc(window.PAGECORE.siteTime(eq.at, c.r.market))}. ${h.list.length} contain a listed phrase${gray(h) ? "; gray: repeats a story, or a phrase already counted 3 times; not counted again" : ""}:`, `${h.of} headlines were looked at (the newest ${NM.MAX} at most), from after ${window.METRICS.day(eq.since)} up to ${esc(window.PAGECORE.siteTime(eq.at, c.r.market))}. ${h.list.length} of them have a word from the lists.${gray(h) ? " A gray word repeats a story, or it was already counted 3 times, so it doesn't count again." : ""}`)}</p>
        ${h.list.length ? `<ul class="nb-l">${h.list.map((x) => `<li>${hit(x)} <a href="${esc(/^https?:/.test(x.u || "") ? x.u : "#")}" target="_blank" rel="noopener noreferrer">${esc(x.t)}</a> <span class="muted">${esc(x.s)}, ${esc(/T00:00/.test(x.d) ? window.METRICS.day(x.d.slice(0, 10)) : L.date(new Date(x.d), { market: c.r.market }))}</span>${rated(x)}</li>`).join("")}</ul>` : ""}
        ${same ? "" : `<p class="muted">${L(`Counted again now: P ${h.p}, N ${h.n}. The list has changed since the score was made (P ${z(eq.p)}, N ${z(eq.n)}); the next update of the score takes the new count.`, `Counted again just now: ${h.p} good, ${h.n} bad. The list has changed since the score was made (${z(eq.p)} good, ${z(eq.n)} bad). The next update of the score uses the new count.`)}</p>`}`;
    const o = stored(), edit = `https://github.com/${window.LIVE.repo()}/edit/main/site/news_words.json`;
    el.innerHTML = `<p style="margin:10px 0 4px"><b>${L("Phrases found in the headlines", "The words that were found")}</b></p>${list}
      <p style="margin:12px 0 4px"><b>${L("Both word lists; try your own", "The two word lists. Change them and see what happens")}</b></p>
      <p>${L(`One phrase per line (version ${esc(String(w.version))}: ${w.en.positive.length + w.zh.positive.length} good, ${w.en.negative.length + w.zh.negative.length} bad). * = any ending, | = or, .. = up to 3 words in between. Changes here stay on this device and don't alter the site's score.`,
        `One phrase on each line (${w.en.positive.length + w.zh.positive.length} good, ${w.en.negative.length + w.zh.negative.length} bad). A * means any ending, a | means "or", and .. means up to 3 words in between. What you change here stays on your own phone or computer. It doesn't change the site's score.`)}</p>
      <div class="nb-two"><label>${L("Good (+)", "Good words (+)")}<textarea rows="9" data-w="p" spellcheck="false">${esc(o ? o.p : asText(w, "positive"))}</textarea></label><label>${L("Bad (−)", "Bad words (−)")}<textarea rows="9" data-w="n" spellcheck="false">${esc(o ? o.n : asText(w, "negative"))}</textarea></label></div>
      <p><button type="button" data-own="save">${L("Count with my words", "Count with my words")}</button> <button type="button" class="nw-second" data-own="back">${L("Back to the site's lists", "Back to the site's lists")}</button></p>
      <p class="nb-own" role="status"></p>
      <label class="nb-try">${L("Test one headline", "Try a headline of your own")}<input type="text" value="${esc(tried)}" maxlength="300"></label><p class="nb-out" role="status"></p>
      <details><summary>${L("Phrases that count for nothing", "Words that count for nothing")}</summary><p>${L("Taken out before counting", "These are taken out first")}: ${w.en.neutral.concat(w.zh.neutral).map(esc).join(" · ")}</p><p>${L("A phrase right after one of these is ignored", "A word right after one of these doesn't count")}: ${w.en.turned_off_by.concat(w.zh.turned_off_by).map(esc).join(" · ")}</p><p>${L("A headline with one of these is ignored entirely (a denial, or a claim that a court turned down)", "A headline with one of these doesn't count at all: it says that something did not happen, or that a judge said no")}: ${every(w, "cancels_headline")}</p>
        <p>${L("Price lines written by programs, also ignored", "Lines that a program writes and that only repeat a price. They don't count either")}: ${every(w, "only_a_price")}</p>
        <p>${L("Questions aren't counted (\"Can Boeing recover?\"). Headlines that share at least 3 words of 4 letters or more (Chinese: 4 pairs of characters) and 40% of the shorter one are one story and count once. One phrase counts at most 3 times.",
          "A question doesn't count (\"Can Boeing recover?\"), because it says nothing for sure. When several headlines tell the same story, only the newest one counts: they share at least 3 words of 4 letters or more (Chinese: 4 pairs of characters) and 40% of the shorter one. One word or phrase counts at most 3 times, so that a busy day can't drown everything else.")}</p></details>
      <p>${L(`To change the site's own lists for good (owner only): <a href="${edit}" target="_blank" rel="noopener noreferrer">edit news_words.json on GitHub</a>, then press "Commit changes". The pages use them after a few minutes, the live score within about 6 hours.`,
        `Do you own this site? Then you can change its real lists: <a href="${edit}" target="_blank" rel="noopener noreferrer">open the file on GitHub</a>, change a line and press "Commit changes". The pages use the new words after a few minutes, the live score within about 6 hours.`)}</p>`;
    const area = (k) => el.querySelector(`[data-w="${k}"]`), out = el.querySelector(".nb-out"), res = el.querySelector(".nb-own"), inp = el.querySelector(".nb-try input");
    const mine = () => own(w, { p: area("p").value, n: area("n").value });
    const one = () => { tried = inp.value; const x = NM.count(tried, names, NM.compile(mine())); const g = x.hits.filter((q) => q[1]); out.innerHTML = `${g.length ? hit({ hits: g }) + " → " : ""}${L(`P ${x.p}, N ${x.n}`, `${x.p} good, ${x.n} bad`)}`; };
    const say = () => {
      const m = mine(), C1 = NM.compile(m), a = count(C1), bad = C1.bad.length ? L(` Not readable, left out: ${C1.bad.map(esc).join(", ")}.`, ` These lines couldn't be read and were left out: ${C1.bad.map(esc).join(", ")}.`) : "";
      const k = a && Math.sign(a.p - a.n) === Math.sign(z(eq.p) - z(eq.n)) ? z(eq.k) : 0;             // the price confirmed the site's reading, not another one
      res.innerHTML = a ? L(`With your words: P ${a.p}, N ${a.n}, news points <b>${n2(NM.points(Object.assign({}, eq, { p: a.p, n: a.n, k })).score)}</b>. The site's score stays at ${n2(NM.points(eq).score)}.${bad}`, `With your words: ${a.p} good, ${a.n} bad, which gives <b>${n2(NM.points(Object.assign({}, eq, { p: a.p, n: a.n, k })).score)}</b> news points. The site's own score stays at ${n2(NM.points(eq).score)}.${bad}`) : bad;
    };
    inp.oninput = one;
    el.querySelector('[data-own="save"]').onclick = () => { try { localStorage.setItem(KEY, JSON.stringify({ p: area("p").value, n: area("n").value })); } catch (e) { /* private browsing: this visit only */ } say(); one(); };
    el.querySelector('[data-own="back"]').onclick = () => { try { localStorage.removeItem(KEY); } catch (e) { /* nothing kept */ } area("p").value = asText(w, "positive"); area("n").value = asText(w, "negative"); res.innerHTML = L("The site's lists are back.", "The site's lists are back."); one(); };
    one(); if (o) say();
  }
  if (typeof document !== "undefined" && document.addEventListener) document.addEventListener("toggle", (e) => { const b = e.target; if (b && b.dataset && b.dataset.nb && b.open) fill(b); }, true);

  const API = { table, html, own, MISSES };
  if (node) module.exports = API; else window.NEWSBOX = API;
})();
