/* News and videos of one stock or fund, the last 30 days. The site's own job collects them every 10 minutes or so in trading hours
   (engine/newsfeed.py) and writes one list per name to the branch "live". This file draws the list and makes the text for "Copy all".
   No AI: headlines and descriptions are shown word for word, with their source, time and link; nothing is summed up or judged here.

   text(x)       the plain text of "Copy all" (pure; tested in tests/test_news_card.py), count(x) how many headlines are in it
   volume(d, t)  how many stories in the last 24 hours, and per day over the last 30
   render(el, r) the card */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const L = node ? require("./lang.js") : window.L, QG = node ? require("./quickgrade.js") : window.QUICKGRADE, NM = node ? require("./newsmath.js") : window.NEWSMATH;
  const esc = L.esc, H = 3600, DAY = 86400, DAYS = 30, FIRST = 12, STEP = 25, OLD_MIN = 180, SAY_MS = 6000;
  const KINDS = { a: ["Article", "Article"], r: ["Press release", "Press release (written by the company)"], o: ["Official body", "Official body"], v: ["Video", "Video"], m: ["Automatic", "Automatic"] };
  const secs = (iso) => Date.parse(iso) / 1000;
  const safe = (u) => (/^https?:\/\//i.test(u || "") ? u : "#");

  // ------------------------------------------------------------------ numbers
  // stories first seen in the last 24 hours and per day of the last 30, counted by the hour (hr: [[hour number, stories], …])
  function volume(doc, now) {
    const h = Math.floor(now / H), hr = (doc && doc.hr) || [], sum = (n) => hr.reduce((s, [k, c]) => (k > h - n && k <= h ? s + c : s), 0);
    return { last24: sum(24), month: sum(DAYS * 24), perDay: sum(DAYS * 24) / DAYS };
  }
  const within = (items, now, days) => (items || []).filter((x) => secs(x.d) > now - days * DAY);
  const NEWEST = 100;                               // the short copy: the newest stories and videos, for names with thousands of them
  const TOPIC_MAX = 150;                            // a list about what a fund follows holds no more than that (engine/newsfeed.py)
  const many = (n, one, more) => `${n.toLocaleString("en-US")} ${n === 1 ? one : more || one + "s"}`;

  // ------------------------------------------------------------------ the text of "Copy all"
  // a time for a text that leaves the page: "2026-12-24 06:05", in New York time, or in Hong Kong time for a Hong Kong security
  const stamp = (x, market) => { const d = new Date(x), z = market === "HK" ? "Asia/Hong_Kong" : "America/New_York"; return `${d.toLocaleDateString("en-CA", { timeZone: z })} ${L.clock(d, market)}`; };
  // what a fund follows: the headlines of the last days, and whether the list is full (then it goes back only to its oldest one)
  function followed(f, now, days, most) {
    const I = within(f.items, now, days).filter((i) => i.k !== "m"), list = most ? I.slice(0, most) : I;
    const full = !!f.older || (f.items || []).length >= TOPIC_MAX && I.length > 0 && secs(f.items[f.items.length - 1].d) > now - days * DAY;
    return { list, back: list.length && (full || list.length < I.length) ? list[list.length - 1].d : null };
  }
  // which of the headlines go into the text
  function chosen(x) {
    const all = within(x.items, x.now, x.days), main = all.filter((i) => i.k !== "m"), some = x.most ? main.slice(0, x.most) : main;
    return { main, news: some.filter((i) => i.k !== "v"), videos: some.filter((i) => i.k === "v"), auto: x.most ? [] : all.filter((i) => i.k === "m"), follows: (x.follows || []).map((f) => Object.assign({ label: f.label }, followed(f, x.now, x.days, x.most))) };
  }
  const count = (x) => { const c = chosen(x); return { own: c.news.length + c.videos.length, auto: c.auto.length, follows: c.follows.reduce((n, f) => n + f.list.length, 0) }; };
  // x: { r: {name, symbol, market}, items, papers: [{d, t, what, form, u}], follows: [{label, items, older}], days, now, checked, zone, missing: [sentences] }
  function text(x) {
    const mk = x.r.market, { main, news, videos, auto, follows } = chosen(x), day = (t) => stamp(t * 1000, mk).slice(0, 10), hk = x.r.market === "HK";
    const out = [`${x.r.name} (${x.r.symbol}, ${hk ? "Hong Kong" : "US"}): news and videos of the last ${x.days} days`];
    for (const m of x.missing || []) out.push(`WARNING, this copy is not complete: ${m}`);
    out.push(`From ${day(x.now - x.days * DAY)} to ${day(x.now)}. Copied ${stamp(x.now * 1000, mk)}; the list was last checked ${x.checked ? stamp(x.checked, mk) : "at an unknown time"}.`);
    out.push(`Times are ${hk ? "Hong Kong" : "New York"} time. An entry with only a date has no known time.`);
    if (x.most && main.length > x.most) out.push(`Shortened: only the newest ${x.most} of ${main.length} stories and videos.`);
    out.push(`${many(news.length, "news story", "news stories")}, ${many(videos.length, "video")}, ${x.most ? "automatic notices left out" : many(auto.length, "automatic notice")}${x.papers ? `, ${many(x.papers.length, "official paper")}` : ""}. Newest first. Only headlines: the full texts are behind the links. The list is not complete (public sources only).`);
    const block = (i, n) => {
      const a = [`${n}. [${i.e ? i.d.slice(0, 10) : stamp(i.d, mk)}] ${i.t}`, `   ${i.k === "v" ? "Channel" : "Source"}: ${i.s}${i.k === "r" ? " (press release)" : i.k === "o" ? " (official body)" : ""}${i.w ? "" : " (the name is only mentioned)"} | ${i.u}`];
      if (i.o && i.o.length) a.push(`   Same story: ${i.o.map(([s, u]) => `${s} ${u}`).join(" ; ")}${i.n > i.o.length ? ` ; and ${i.n - i.o.length} more` : ""}`);
      if (i.k === "v") { if (i.x) a.push(`   Description by the channel: ${i.x}`); a.push("   Transcript: not available to this site (YouTube gives programs none). On YouTube: open the description, then \"Show transcript\"."); }
      return a.join("\n");
    };
    const part = (title, list, none) => { out.push("", `${title} (${list.length})`); if (list.length) list.forEach((i, k) => out.push(block(i, k + 1))); else out.push(none); };
    part("NEWS", news, "None in the sources this site reads.");
    part("VIDEOS", videos, "None from the channels this site follows.");
    if (x.papers && x.papers.length) { out.push("", `OFFICIAL PAPERS (${x.papers.length}), times in ${hk ? "Hong Kong" : "New York"} time`); x.papers.forEach((p, k) => out.push(`${k + 1}. [${p.d}${p.t ? " " + p.t : ""}] ${p.what}${p.form ? ` (${p.form})` : ""} | ${p.u || "no link"}`)); }
    for (const f of follows) part(`NEWS ABOUT WHAT THIS FUND FOLLOWS: ${f.label.toUpperCase()}${f.back ? `, only the newest ${f.list.length}, back to ${L.date(f.back, { market: mk })}` : ""}`, f.list, "None.");
    if (auto.length) part("AUTOMATIC NOTICES (written by programs or sent out in bulk by law firms)", auto, "");
    return out.join("\n") + "\n";
  }

  // ------------------------------------------------------------------ pieces of the card
  const clock = (x, market) => `${L.date(x, { market })}, ${L.clock(x, market)} ${L.place(market)}`;
  function when(x, now, market) {
    if (x.e) return L.date(x.d.slice(0, 10));
    const m = Math.round((now - secs(x.d)) / 60), ago = m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 24 * 60 ? `${Math.floor(m / 60)} h ago` : "";
    return clock(x.d, market) + (ago ? ` · ${ago}` : "");
  }
  // note: [pro, plain] for a headline about an analyst's new rating (NEWSMATH.headNote), or nothing
  function itemHTML(x, now, note, market) {
    const tag = x.k === "a" ? "" : `<span class="nw-tag nw-${x.k}">${L(esc(KINDS[x.k][0]), esc(KINDS[x.k][1]))}</span>`;
    const said = x.w ? "" : `<span class="nw-tag">${L("mention only", "only mentioned")}</span>`;
    const more = x.n ? `<details class="nw-more"><summary>${L(`+${x.n} other ${x.n === 1 ? "article" : "articles"} on this story`, `${x.n} more ${x.n === 1 ? "article" : "articles"} about the same story`)}</summary>${(x.o || []).map(([s, u]) => `<a href="${esc(safe(u))}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>`).join(" · ") || L("on the same site", "on the same site")}</details>` : "";
    const desc = x.k === "v" ? `<details class="nw-more"><summary>${L("Channel's description (no transcript)", "What the channel writes about it")}</summary><p>${x.x ? esc(x.x) : L("The channel gave no description, or it was seen before this list began.", "No description is available for this video.")}</p></details>` : "";
    return `<li class="nw-item"><a class="nw-title" href="${esc(safe(x.u))}" target="_blank" rel="noopener noreferrer"${x.l === "zh" ? ' lang="zh"' : ""}>${x.k === "v" ? '<span class="nw-play" aria-hidden="true">▶</span> ' : ""}${esc(x.t)}</a>
      <div class="nw-by">${esc(x.s)} · <time datetime="${esc(x.d)}">${esc(when(x, now, market))}</time> ${tag}${said}</div>${note ? `<div class="nw-by">${L(esc(note[0]), esc(note[1]))}</div>` : ""}${more}${desc}</li>`;
  }

  // ------------------------------------------------------------------ in the page
  const files = {}, lost = new Set();               // lost: files of the site itself that could not be loaded; they are asked for again
  const site = (path) => (files[path] = files[path] || fetch("data/" + path, { cache: "no-cache" }).then((q) => { if (!q.ok && q.status !== 404) throw q.status; lost.delete(path); return q.ok ? q.json() : null; }).catch(() => { lost.add(path); delete files[path]; return null; }));
  function save(name, body) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([body], { type: "text/plain;charset=utf-8" }));
    a.download = name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  async function copy(body) {
    try { await navigator.clipboard.writeText(body); return true; } catch (e) { /* an older browser, or no permission */ }
    const t = document.createElement("textarea");
    t.value = body; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    document.body.appendChild(t); t.select(); t.setSelectionRange(0, body.length);
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    t.remove();
    return ok;
  }

  function render(el, r) {
    if (!el || !r) return;
    const LV = window.LIVE, id = r.id, path = "news/" + id.replace(":", "_"), fund = !!r.is_etf;
    let S = null, D = null, older = null, F = [], P = null, kind = "all", shown = FIRST, said = "", asked = 0, gone = {}, done = null, timer = 0, PX;      // PX: its daily closes, only fetched when a headline tells of a new rating
    const note = (x) => NM.headNote(x, ((D && D.nm) || []).concat(r.symbol), r.market, PX);
    const prices = () => (window.PCHART ? window.PCHART.files(r).then((q) => q[0]) : site(`prices/${id.replace(":", "_")}.json`)).then((q) => { PX = q && q.d ? { t: q.d.t, c: QG.adjust(q.d, q.div).c } : null; if (document.body.contains(el)) draw(); });
    const now = () => Date.now() / 1000;
    const all = () => ((D && D.items) || []).concat((older && older.items) || []);
    // a file that isn't there (null) is not the same as one that could not be loaded: only the second is a reason for a warning
    const failed = (p) => !!(LV.file.why && LV.file.why[p] === "error");
    async function read() {
      const mine = ++asked, day = `${r.market}/news.json`, [s, d, f, today] = await Promise.all([LV.file("news/state.json"), LV.file(path + ".json"), fund ? null : site("filings.json"), fund ? null : LV.file(day)]);
      if (mine !== asked) return;
      const keys = ((s || S || {}).follows || {})[id] || [], names = (s || S || {}).topics || {};
      const [list, more] = await Promise.all([Promise.all(keys.map(async (k) => {
        const own = k[0] === "=", p = own ? `news/${k.slice(1).replace(":", "_")}.json` : `news/topic/${k}.json`, doc = await LV.file(p);
        return { key: k, label: own ? k.slice(1).split(":")[1] : names[k] || k, items: (doc && doc.items) || [], older: (doc && doc.older) || 0, lost: !doc && failed(p) };
      })), d && d.older ? LV.file(path + "-2.json") : null]);
      if (mine !== asked) return;
      S = s || S; D = d || D; F = list; older = more || (d && !d.older ? null : older);
      gone = { main: !D && failed(path + ".json"), older: !!(D && D.older) && !older && D.older, papers: !fund && (lost.has("filings.json") || failed(day)) };
      if (!fund) P = papers(f, today, id);
      if (document.body.contains(el)) draw();
      if (!PX && !fund && all().some(note)) prices();
    }
    // what could not be loaded: [Pro, Plain], for the page and (the first) for the copied text
    function missing() {
      const last = D && D.items && D.items.length ? D.items[D.items.length - 1].d : null, out = [];
      if (gone.main) out.push([`The news list of ${r.name} could not be loaded. That says nothing about whether there was news.`, `The news list of ${r.name} could not be loaded just now. That doesn't mean there was no news.`]);
      if (gone.older) out.push([`${many(gone.older, "older entry", "older entries")} could not be loaded. The list goes back only to ${last ? L.date(last, { market: r.market }) : "an unknown day"}.`, `The older part of the list (${many(gone.older, "entry", "entries")}) could not be loaded. What you see goes back only to ${last ? L.date(last, { market: r.market }) : "an unknown day"}.`]);
      for (const f of F) if (f.lost) out.push([`The list about "${f.label}", which this fund follows, could not be loaded.`, `The news about "${f.label}", which this fund follows, could not be loaded.`]);
      if (gone.papers) out.push(["The official papers could not all be loaded.", "Not all of the company's official papers could be loaded."]);
      return out;
    }
    const status = () => {
      if (!S && gone.main) return "";                  // the warning below says it
      if (!S && D) return `<p class="nw-line warn-text">${L("When the list was last checked is unknown: that small file could not be loaded.", "We can't tell when the list was last checked. That small file could not be loaded.")}</p>`;
      if (!S) return `<p class="nw-line warn-text">${L("News list unavailable right now (GitHub did not answer). It is tried again every minute and a half.", "The news list can't be reached right now. The page keeps trying by itself.")}</p>${missing().length ? "" : again}`;
      const age = Math.round((now() - secs(S.made)) / 60), old = age > OLD_MIN, off = Object.values(S.feeds || {}).filter((x) => x.why), nr = Object.keys(S.feeds || {}).length;
      const busy = ["US", "HK"].some((m) => ["pre", "regular", "lunch", "post"].includes(LV.session(m).name));
      const g = S.gdelt || {}, gap = !g.read || secs(S.made) - secs(g.read) > 6 * H;
      return `<p class="nw-line">${L(`Last checked ${esc(clock(S.made, r.market))}`, `Last checked ${esc(clock(S.made, r.market))}`)}${old ? ` · <span class="warn-text">${busy ? L(`${Math.floor(age / 60)} h ago although a market is open: the collector may have stopped, so newer items can be missing`, `that is ${Math.floor(age / 60)} hours ago although a stock market is open. The collector may have stopped, so newer news can be missing`) : L(`${Math.floor(age / 60)} h ago: the collector rests while both markets are closed`, `that is ${Math.floor(age / 60)} hours ago. The collector rests while both markets are closed`)}</span>` : ""}</p>${
        gap ? `<p class="nw-line warn-text">${L(`The open article list (GDELT) has not answered since ${g.read ? esc(clock(g.read, r.market)) : "the start"}: new articles may be missing.`, `The main list of articles has not answered since ${g.read ? esc(clock(g.read, r.market)) : "the start"}. New articles may be missing.`)}</p>` : ""}${
        off.length ? `<details class="nw-more"><summary>${L(`${off.length} of ${nr} feeds did not answer at the last check`, `${off.length} of ${nr} smaller sources did not answer last time`)}</summary>${off.map((x) => `${esc(x.name)} (${x.read ? "last read " + esc(clock(x.read)) : "never read"})`).join(", ")}</details>` : ""}`;
    };
    const again = `<button type="button" class="nw-second" data-again>${L("Try again", "Try again")}</button>`;
    const warning = () => { const m = missing(); return m.length ? `<div class="nw-lost">${m.map(([p, q]) => `<p>${L(esc(p), esc(q))}</p>`).join("")}<p class="fine">${L("It is also tried again every minute and a half.", "The page also tries again by itself.")}</p>${again}</div>` : ""; };
    // the three buttons: after a tap the button itself says what happened (on a phone the line below may be behind the menu)
    const BUTTONS = { 30: ["Copy all (30 days)", "Copy all (30 days)"], 100: [`Copy newest ${NEWEST}`, `Copy only the newest ${NEWEST}`], save: ["Save as text file", "Save as a text file"] };
    const label = (k) => (done && done.k === k ? L(esc(done.say), esc(done.say)) : L(...BUTTONS[k]));
    const button = (k, c, d) => `<button type="button" class="${c}${done && done.k === k ? " nw-done" : ""}" data-${d}="${k === "save" ? 30 : k}" data-b="${k}">${label(k)}</button>`;
    function tell(k, say, line) {
      done = { k, say }; said = line; clearTimeout(timer); show();
      timer = setTimeout(() => { done = null; show(); }, SAY_MS);
    }
    function show() {
      el.querySelectorAll("[data-b]").forEach((b) => { b.innerHTML = label(b.dataset.b); b.classList.toggle("nw-done", !!done && done.k === b.dataset.b); });
      const s = el.querySelector(".nw-say");
      if (s && s.innerHTML !== said) s.innerHTML = said;
    }
    const FILTERS = [["all", "All", "All", () => true], ["news", "News", "News", (x) => x.k !== "v"], ["video", "Videos", "Videos", (x) => x.k === "v"]];
    function draw() {
      const t = now(), A = within(all(), t, DAYS), main = A.filter((x) => x.k !== "m"), auto = A.filter((x) => x.k === "m"), f = FILTERS.find((x) => x[0] === kind)[3], list = main.filter(f);
      const has = (g) => main.filter(g).length, nNews = has((x) => x.k !== "v");
      const open = new Set([...el.querySelectorAll("details[data-k]")].filter((d) => d.open).map((d) => d.dataset.k));
      const q = encodeURIComponent(`${r.name} ${r.symbol}`), papersHTML = P && P.length ? `<details class="nw-box" data-k="papers"><summary>${L(`Official papers (${P.length})`, `The company's official papers (${P.length})`)}</summary><ul class="nw-list">${P.map((p) => `<li class="nw-item"><a class="nw-title" href="${esc(safe(p.u))}" target="_blank" rel="noopener noreferrer">${L.dual(p.kind)}</a><div class="nw-by">${esc(r.market === "HK" ? "HKEX" : "SEC")}${p.form ? " · " + esc(p.form) : ""} · ${esc(window.METRICS.day(p.d))}${p.t ? " " + esc(p.t) : ""}</div></li>`).join("")}</ul></details>` : "";
      const followHTML = F.filter((x) => !x.lost).map((x) => {
        const { list: I, back } = followed(x, t, DAYS), n = back ? `the newest ${I.length}, back to ${L.date(back, { market: r.market })}` : I.length;
        return `<details class="nw-box" data-k="f-${esc(x.key)}"${open.has("f-" + x.key) || !nNews ? " open" : ""}><summary>${L(`Followed by this fund: ${esc(x.label)} (${n})`, `News about what this fund follows: ${esc(x.label)} (${n})`)}</summary>${
          back ? `<p class="fine">${L(`This list holds ${I.length} headlines at most. Older ones of the 30 days are not in it, nor in the copied text.`, `This list has room for ${I.length} headlines. Older ones from the 30 days are not here, and not in the copied text either.`)}</p>` : ""}${
          I.length ? `<ul class="nw-list">${I.slice(0, 15).map((i) => itemHTML(i, t, null, r.market)).join("")}</ul>${I.length > 15 ? `<p class="fine">${L(`Newest 15 of ${I.length}; "Copy all" has them all.`, `These are the newest 15 of ${I.length}. "Copy all" copies every one.`)}</p>` : ""}` : `<p class="fine">${L("Nothing in the last 30 days.", "Nothing in the last 30 days.")}</p>`}</details>`; }).join("");
      const any = A.length || (P && P.length) || F.some((x) => x.items.length);
      el.innerHTML = `<div class="card newscard"><h2>${L("News and videos: last 30 days", "News and videos of the last 30 days")}</h2>
        ${status()}${warning()}
        ${any ? `<div class="nw-do">${button("30", "nw-copy", "copy")}${button("100", "nw-second", "copy")}${button("save", "nw-second", "save")}</div>
        <p class="fine nw-say" role="status">${said || L("Copies every headline, link and video description as plain text, ready to paste into an AI chat.", "Copies every headline, link and video description as plain text. You can paste it into any AI chat and ask about it.")}</p>` : ""}
        ${S || D || gone.main ? `${gone.main ? "" : `
        <div class="nw-tabs" role="group"${L.attr("aria-label", "Filter", "Choose what to see")}>${FILTERS.map(([k, p, , g]) => `<button type="button" data-kind="${k}" aria-pressed="${k === kind}">${p} (${has(g)}${gone.older ? "+" : ""})</button>`).join("")}</div>
        ${list.length ? `<ul class="nw-list">${list.slice(0, shown).map((x) => itemHTML(x, t, fund ? null : note(x), r.market)).join("")}</ul>${list.length > shown ? `<button type="button" class="nw-second" data-older>${L(`Show ${Math.min(STEP, list.length - shown)} older`, `Show ${Math.min(STEP, list.length - shown)} older ones`)}</button>` : ""}`
          : `<p class="nw-none">${kind === "video" ? L("No video of the followed channels named it in the last 30 days.", "None of the channels we follow has named it in the last 30 days.") : L("Nothing in this site's sources in the last 30 days.", "Our sources had nothing about it in the last 30 days. That doesn't mean there was no news: small companies are rarely in the big papers.")}</p>`}`}
        ${followHTML}${papersHTML}
        ${auto.length ? `<details class="nw-box" data-k="auto"><summary>${L(`Automatic and law-firm notices (${auto.length})`, `Notices made by programs or sent by law firms (${auto.length})`)}</summary><p class="fine">${L("Kept apart: such texts are published in bulk whatever happens, so they are not counted in the news numbers.", "They are kept apart because such texts are sent out in bulk, whatever happens. They count for nothing in the score.")}</p><ul class="nw-list">${auto.slice(0, 40).map((x) => itemHTML(x, t, null, r.market)).join("")}</ul></details>` : ""}` : ""}
        <p class="fine nw-find">${L("Search further:", "Look for more yourself:")} <a href="https://news.google.com/search?q=${q}" target="_blank" rel="noopener noreferrer">Google News</a> · <a href="https://www.youtube.com/results?search_query=${q}&sp=CAI%253D" target="_blank" rel="noopener noreferrer">YouTube</a> · <a href="https://finance.yahoo.com/quote/${encodeURIComponent(yahoo(r))}/news" target="_blank" rel="noopener noreferrer">Yahoo Finance</a></p>
        <details class="nw-box" data-k="limits"><summary>${L("Sources and limits", "Where this comes from, and what it misses")}</summary><ul>${LIMITS.map(([p, q]) => L.li(p, q)).join("")}</ul></details></div>`;
      el.querySelectorAll("details[data-k]").forEach((d) => { if (open.has(d.dataset.k)) d.open = true; });
    }
    const data = (most) => ({ most, r: { name: r.name, symbol: r.symbol, market: r.market }, items: all(), papers: P ? P.filter((p) => secs(p.d) > now() - DAYS * DAY).map((p) => ({ d: p.d, t: p.t, what: L.split(p.kind)[0], form: p.form, u: p.u })) : null,
                              follows: F.filter((f) => !f.lost), days: DAYS, now: now(), checked: S ? S.made : null, missing: missing().map((m) => m[0]) });
    el.onclick = async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.kind) { kind = b.dataset.kind; shown = FIRST; draw(); const n = el.querySelector(`[data-kind="${kind}"]`); if (n) n.focus(); }
      else if ("older" in b.dataset) { shown += STEP; draw(); }
      else if ("again" in b.dataset) { b.disabled = true; b.innerHTML = L("Trying…", "Trying…"); said = ""; read(); }
      else if (b.dataset.b) {
        const k = b.dataset.b, x = data(k === "100" ? NEWEST : 0), c = count(x), t = text(x), n = many(c.own + c.auto + c.follows, "headline"), size = many(t.length, "character"), short = x.missing.length > 0;
        const what = [`${many(c.own, "story or video", "stories and videos")}`, c.auto ? many(c.auto, "automatic notice") : "", c.follows ? `${c.follows.toLocaleString("en-US")} about what the fund follows` : ""].filter(Boolean).join(", ");
        const warn = short ? L(" <b>Not complete: a part could not be loaded. The text says so.</b>", " <b>A part is missing because it could not be loaded. The text says so too.</b>") : "";
        if (k === "save") { save(`${id.replace(":", "_")}_news_${stamp(Date.now(), r.market).slice(0, 10)}.txt`, t); tell(k, `Text file made: ${n}`, L(`Text file made: ${what}. It is in the browser's downloads.`, `The text file is made (${what}). Look for it in your downloads.`) + warn); return; }
        const ok = await copy(t), long = t.length > 100000;
        if (ok) tell(k, `Copied: ${n}`, L(`Copied: ${what}; ${size}.${long ? ` Too long for some AI chats: then copy only the newest ${NEWEST}, or attach the text file.` : ""}`, `Copied: ${what} (${size}). Now paste it into your AI chat.${long ? ` If the chat says it is too long, copy only the newest ${NEWEST}, or save the text file and attach it.` : ""}`) + warn);
        else tell(k, "Not copied", L("The browser did not allow copying. Use \"Save as text file\".", "Your browser did not allow copying. Use the button \"Save as a text file\" instead."));
      }
    };
    el.innerHTML = `<div class="card newscard"><h2>${L("News and videos: last 30 days", "News and videos of the last 30 days")}</h2><p class="fine">${L("Loading…", "Loading…")}</p></div>`;
    read();
    if (el._news) el._news();
    el._news = LV.watch(() => { if (!document.body.contains(el)) { el._news(); return; } read(); });
  }
  const yahoo = (r) => (r.market === "HK" ? `${String(r.symbol).padStart(4, "0")}.HK` : r.symbol);
  // the company's official papers of the last 30 days: the list of the last full update and what came since; newest first
  function papers(doc, day, id) {
    const seen = new Set(), a = ((day && day.securities) || {})[id] || [], b = ((doc && doc.securities) || {})[id] || [];
    return a.concat(b).filter((p) => p && p.d && !seen.has(p.u || p.d + p.k) && seen.add(p.u || p.d + p.k)).sort((p, q) => (q.d + (q.t || "")).localeCompare(p.d + (p.t || "")))
      .map((p) => ({ d: p.d, t: p.t || "", kind: (QG && QG.KIND[p.k]) || QG.KIND.update, form: p.f || "", u: p.u }));
  }
  const LIMITS = [
    ["<b>Articles</b> come from <a href=\"https://www.gdeltproject.org/\" target=\"_blank\" rel=\"noopener noreferrer\">GDELT</a>, an open list of newly published news pages (updated every 15 minutes), and from the public RSS feeds of newsrooms, press-release services and official bodies. Only sources on a fixed list are used.", "<b>Articles</b> come from <a href=\"https://www.gdeltproject.org/\" target=\"_blank\" rel=\"noopener noreferrer\">GDELT</a>, a free public list of newly published news pages (new every 15 minutes), and from the public news feeds of newspapers, press-release services and official bodies. Only sources on a fixed list are used."],
    ["<b>Not every article is here.</b> Many publishers block programs, small companies are rarely covered, and matching is by name: a headline that doesn't name the company is missed, and now and then one is filed under the wrong company.", "<b>Not every article is here.</b> Many publishers don't let programs read them, and small companies are rarely in the papers. Fixed rules look for the company's name in the headline: one without the name is missed, and now and then one lands at the wrong company."],
    ["<b>Headlines only.</b> The texts belong to the publishers; the link opens them (some need a subscription).", "<b>Only headlines.</b> The full articles belong to the newspapers. The link opens them; some want you to pay."],
    ["<b>Videos</b> are the newest ones of a fixed list of channels; those whose title or description names the company. <b>Transcripts are not available:</b> YouTube gives them only to the owner of a video. On YouTube, open the description and press \"Show transcript\" to copy it yourself.", "<b>Videos</b> come from a fixed list of channels, when the title or description names the company. <b>The spoken words (transcript) are not here:</b> YouTube gives them to programs only for your own videos. To copy them yourself: open the video on YouTube, open the description, press \"Show transcript\"."],
    ["<b>What a fund follows</b> (gold, oil, an index …) has its own list of at most 150 headlines. For a busy subject that is only a few days; the title then says how far back it goes.", "<b>What a fund follows</b> (gold, oil, an index …) has its own list with room for 150 headlines. For a subject with much news that is only a few days. The title then says how far back it goes."],
    ["<b>One story once.</b> Articles with the same or nearly the same headline within three days are one entry with links to the others.", "<b>One story once.</b> When several papers print the same headline, you see one entry with links to the others."],
    ["<b>Hours.</b> New articles are looked for about every 10 minutes from Monday morning in Hong Kong to Friday's US after hours, and what appeared at the weekend is added afterward.", "<b>When.</b> The site looks for new articles about every 10 minutes from Monday morning in Hong Kong until Friday's US trading is over. What came out at the weekend is added on Monday."],
  ];

  const API = { text, count, followed, TOPIC_MAX, volume, within, papers, itemHTML, LIMITS, DAYS };
  if (node) module.exports = API; else window.NEWS = Object.assign(API, { render });
})();
