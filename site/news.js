/* News and videos of one stock or fund, the last 30 days. The site's own job collects them every 10 minutes or so in trading hours
   (engine/newsfeed.py) and writes one list per name to the branch "live". This file draws the list and makes the text for "Copy all".
   No AI: headlines and descriptions are shown word for word, with their source, time and link; nothing is summed up or judged here.

   text(x)       the plain text of "Copy all" (pure; tested in tests/test_news_card.py)
   volume(d, t)  how many stories in the last 24 hours, and per day over the last 30
   render(el, r) the card */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const L = node ? require("./lang.js") : window.L, QG = node ? require("./quickgrade.js") : window.QUICKGRADE;
  const esc = L.esc, H = 3600, DAY = 86400, DAYS = 30, FIRST = 12, STEP = 25, OLD_MIN = 180;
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

  // ------------------------------------------------------------------ the text of "Copy all"
  const utc = (x) => (x.e ? x.d.slice(0, 10) : x.d.replace("T", " ").replace("Z", " UTC"));
  // x: { r: {name, symbol, market}, items, papers: [{d, t, what, form, u}], follows: [{label, items}], days, now, checked, site }
  function text(x) {
    let left = x.most || Infinity;
    const all = within(x.items, x.now, x.days), inOrder = x.most ? new Set(all.filter((i) => i.k !== "m" && left-- > 0)) : null;
    const out = [], pick = (f) => all.filter((i) => f(i) && (!inOrder || inOrder.has(i))), day = (t) => new Date(t * 1000).toISOString().slice(0, 10);
    const news = pick((i) => i.k !== "v" && i.k !== "m"), videos = pick((i) => i.k === "v"), auto = pick((i) => i.k === "m");
    out.push(`${x.r.name} (${x.r.symbol}, ${x.r.market === "HK" ? "Hong Kong" : "US"}): news and videos of the last ${x.days} days`);
    out.push(`From ${day(x.now - x.days * DAY)} to ${day(x.now)}. Copied ${new Date(x.now * 1000).toISOString().slice(0, 16).replace("T", " ")} UTC; the list was last checked ${x.checked || "at an unknown time"}.`);
    if (inOrder && all.filter((i) => i.k !== "m").length > x.most) out.push(`Shortened: only the newest ${x.most} of ${all.filter((i) => i.k !== "m").length} stories and videos.`);
    out.push(`${news.length} news stories, ${videos.length} videos, ${auto.length} automatic notices${x.papers ? `, ${x.papers.length} official papers` : ""}. Newest first. Only headlines: the full texts are behind the links. The list is not complete (public sources only).`);
    const block = (i, n) => {
      const a = [`${n}. [${utc(i)}] ${i.t}`, `   ${i.k === "v" ? "Channel" : "Source"}: ${i.s}${i.k === "r" ? " (press release)" : i.k === "o" ? " (official body)" : ""}${i.w ? "" : " (the name is only mentioned)"} | ${i.u}`];
      if (i.o && i.o.length) a.push(`   Same story: ${i.o.map(([s, u]) => `${s} ${u}`).join(" ; ")}${i.n > i.o.length ? ` ; and ${i.n - i.o.length} more` : ""}`);
      if (i.k === "v") { if (i.x) a.push(`   Description by the channel: ${i.x}`); a.push("   Transcript: not available to this site (YouTube gives programs none). On YouTube: open the description, then \"Show transcript\"."); }
      return a.join("\n");
    };
    const part = (title, list, none) => { out.push("", `${title} (${list.length})`); if (list.length) list.forEach((i, k) => out.push(block(i, k + 1))); else out.push(none); };
    part("NEWS", news, "None in the sources this site reads.");
    part("VIDEOS", videos, "None from the channels this site follows.");
    if (x.papers && x.papers.length) { out.push("", `OFFICIAL PAPERS (${x.papers.length})`); x.papers.forEach((p, k) => out.push(`${k + 1}. [${p.d}${p.t ? " " + p.t : ""}] ${p.what}${p.form ? ` (${p.form})` : ""} | ${p.u || "no link"}`)); }
    for (const f of x.follows || []) part(`NEWS ABOUT WHAT THIS FUND FOLLOWS: ${f.label.toUpperCase()}`, within(f.items, x.now, x.days).filter((i) => i.k !== "m").slice(0, x.most || Infinity), "None.");
    if (auto.length) part("AUTOMATIC NOTICES (written by programs or sent out in bulk by law firms)", auto, "");
    return out.join("\n") + "\n";
  }

  // ------------------------------------------------------------------ pieces of the card
  const clock = (iso) => new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  function when(x, now) {
    if (x.e) return new Date(x.d).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
    const m = Math.round((now - secs(x.d)) / 60), ago = m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 24 * 60 ? `${Math.floor(m / 60)} h ago` : "";
    return clock(x.d) + (ago ? ` · ${ago}` : "");
  }
  function itemHTML(x, now) {
    const tag = x.k === "a" ? "" : `<span class="nw-tag nw-${x.k}">${L(esc(KINDS[x.k][0]), esc(KINDS[x.k][1]))}</span>`;
    const said = x.w ? "" : `<span class="nw-tag">${L("mention only", "only mentioned")}</span>`;
    const more = x.n ? `<details class="nw-more"><summary>${L(`+${x.n} other ${x.n === 1 ? "article" : "articles"} on this story`, `${x.n} more ${x.n === 1 ? "article" : "articles"} about the same story`)}</summary>${(x.o || []).map(([s, u]) => `<a href="${esc(safe(u))}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>`).join(" · ") || L("on the same site", "on the same site")}</details>` : "";
    const desc = x.k === "v" ? `<details class="nw-more"><summary>${L("Channel's description (no transcript)", "What the channel writes about it")}</summary><p>${x.x ? esc(x.x) : L("The channel gave no description, or it was seen before this list began.", "No description is available for this video.")}</p></details>` : "";
    return `<li class="nw-item"><a class="nw-title" href="${esc(safe(x.u))}" target="_blank" rel="noopener noreferrer"${x.l === "zh" ? ' lang="zh"' : ""}>${x.k === "v" ? '<span class="nw-play" aria-hidden="true">▶</span> ' : ""}${esc(x.t)}</a>
      <div class="nw-by">${esc(x.s)} · <time datetime="${esc(x.d)}">${esc(when(x, now))}</time> ${tag}${said}</div>${more}${desc}</li>`;
  }

  // ------------------------------------------------------------------ in the page
  const files = {};
  const site = (path) => (files[path] = files[path] || fetch("data/" + path, { cache: "no-cache" }).then((q) => (q.ok ? q.json() : null)).catch(() => null));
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
    let S = null, D = null, older = null, F = [], P = null, kind = "all", shown = FIRST, said = "", asked = 0;
    const now = () => Date.now() / 1000;
    const all = () => ((D && D.items) || []).concat((older && older.items) || []);
    async function read() {
      const mine = ++asked, [s, d, f, day] = await Promise.all([LV.file("news/state.json"), LV.file(path + ".json"), fund ? null : site("filings.json"), fund ? null : LV.file(`${r.market}/news.json`)]);
      if (mine !== asked) return;
      S = s; D = d;
      if (!fund) P = papers(f, day, id);
      const keys = ((S || {}).follows || {})[id] || [];
      F = await Promise.all(keys.map(async (k) => {
        const own = k[0] === "=", doc = await LV.file(own ? `news/${k.slice(1).replace(":", "_")}.json` : `news/topic/${k}.json`);
        return { key: k, label: own ? k.slice(1).split(":")[1] : (S.topics || {})[k] || k, items: (doc && doc.items) || [] };
      }));
      if (D && D.older) older = await LV.file(path + "-2.json");
      if (document.body.contains(el)) draw();
    }
    const status = () => {
      if (!S) return `<p class="nw-line warn-text">${L("News list unavailable right now (GitHub did not answer). It is tried again every minute and a half.", "The news list can't be reached right now. The page keeps trying by itself.")}</p>`;
      const age = Math.round((now() - secs(S.made)) / 60), old = age > OLD_MIN, off = Object.values(S.feeds || {}).filter((x) => x.why), nr = Object.keys(S.feeds || {}).length;
      const g = S.gdelt || {}, gap = !g.read || secs(S.made) - secs(g.read) > 6 * H;
      return `<p class="nw-line">${L(`Last checked ${esc(clock(S.made))} (your time)`, `Last checked ${esc(clock(S.made))} (your time)`)}${old ? ` · <span class="warn-text">${L(`${Math.floor(age / 60)} h ago: the collector rests while both markets are closed, or it has stopped`, `that is ${Math.floor(age / 60)} hours ago. The collector rests while both markets are closed`)}</span>` : ""}</p>${
        gap ? `<p class="nw-line warn-text">${L(`The open article list (GDELT) has not answered since ${g.read ? esc(clock(g.read)) : "the start"}: new articles may be missing.`, `The main list of articles has not answered since ${g.read ? esc(clock(g.read)) : "the start"}. New articles may be missing.`)}</p>` : ""}${
        off.length ? `<details class="nw-more"><summary>${L(`${off.length} of ${nr} feeds did not answer at the last check`, `${off.length} of ${nr} smaller sources did not answer last time`)}</summary>${off.map((x) => `${esc(x.name)} (${x.read ? "last read " + esc(clock(x.read)) : "never read"})`).join(", ")}</details>` : ""}`;
    };
    const FILTERS = [["all", "All", "All", () => true], ["news", "News", "News", (x) => x.k !== "v"], ["video", "Videos", "Videos", (x) => x.k === "v"]];
    function draw() {
      const t = now(), A = within(all(), t, DAYS), main = A.filter((x) => x.k !== "m"), auto = A.filter((x) => x.k === "m"), f = FILTERS.find((x) => x[0] === kind)[3], list = main.filter(f);
      const count = (g) => main.filter(g).length, nNews = count((x) => x.k !== "v"), nVid = count((x) => x.k === "v");
      const open = new Set([...el.querySelectorAll("details[data-k]")].filter((d) => d.open).map((d) => d.dataset.k));
      const q = encodeURIComponent(`${r.name} ${r.symbol}`), papersHTML = P && P.length ? `<details class="nw-box" data-k="papers"><summary>${L(`Official papers (${P.length})`, `The company's official papers (${P.length})`)}</summary><ul class="nw-list">${P.map((p) => `<li class="nw-item"><a class="nw-title" href="${esc(safe(p.u))}" target="_blank" rel="noopener noreferrer">${L.dual(p.kind)}</a><div class="nw-by">${esc(r.market === "HK" ? "HKEX" : "SEC")}${p.form ? " · " + esc(p.form) : ""} · ${esc(p.d)}${p.t ? " " + esc(p.t) : ""}</div></li>`).join("")}</ul></details>` : "";
      const followHTML = F.map((x) => { const I = within(x.items, t, DAYS).filter((i) => i.k !== "m"); return `<details class="nw-box" data-k="f-${esc(x.key)}"${open.has("f-" + x.key) || !nNews ? " open" : ""}><summary>${L(`Followed by this fund: ${esc(x.label)} (${I.length})`, `News about what this fund follows: ${esc(x.label)} (${I.length})`)}</summary>${I.length ? `<ul class="nw-list">${I.slice(0, 15).map((i) => itemHTML(i, t)).join("")}</ul>${I.length > 15 ? `<p class="fine">${L(`Newest 15 of ${I.length}; "Copy all" has them all.`, `These are the newest 15 of ${I.length}. "Copy all" copies every one.`)}</p>` : ""}` : `<p class="fine">${L("Nothing in the last 30 days.", "Nothing in the last 30 days.")}</p>`}</details>`; }).join("");
      el.innerHTML = `<div class="card newscard"><h2>${L("News and videos: last 30 days", "News and videos of the last 30 days")}</h2>
        ${status()}
        ${S ? `<div class="nw-do"><button type="button" class="nw-copy" data-copy="30">${L("Copy all (30 days)", "Copy all (30 days)")}</button><button type="button" class="nw-second" data-copy="100">${L(`Copy newest ${NEWEST}`, `Copy only the newest ${NEWEST}`)}</button><button type="button" class="nw-second" data-save="30">${L("Save as text file", "Save as a text file")}</button></div>
        <p class="fine nw-say" role="status">${said || L("Copies every headline, link and video description as plain text, ready to paste into an AI chat.", "Copies every headline, link and video description as plain text. You can paste it into any AI chat and ask about it.")}</p>
        <div class="nw-tabs" role="group"${L.attr("aria-label", "Filter", "Choose what to see")}>${FILTERS.map(([k, p, , g]) => `<button type="button" data-kind="${k}" aria-pressed="${k === kind}">${p} (${count(g)})</button>`).join("")}</div>
        ${list.length ? `<ul class="nw-list">${list.slice(0, shown).map((x) => itemHTML(x, t)).join("")}</ul>${list.length > shown ? `<button type="button" class="nw-second" data-older>${L(`Show ${Math.min(STEP, list.length - shown)} older`, `Show ${Math.min(STEP, list.length - shown)} older ones`)}</button>` : ""}`
          : `<p class="nw-none">${kind === "video" ? L("No video of the followed channels named it in the last 30 days.", "None of the channels we follow has named it in the last 30 days.") : L("Nothing in this site's sources in the last 30 days.", "Our sources had nothing about it in the last 30 days. That doesn't mean there was no news: small companies are rarely in the big papers.")}</p>`}
        ${followHTML}${papersHTML}
        ${auto.length ? `<details class="nw-box" data-k="auto"><summary>${L(`Automatic and law-firm notices (${auto.length})`, `Notices made by programs or sent by law firms (${auto.length})`)}</summary><p class="fine">${L("Kept apart: such texts are published in bulk whatever happens, so they are not counted in the news numbers.", "They are kept apart because such texts are sent out in bulk, whatever happens. They count for nothing in the score.")}</p><ul class="nw-list">${auto.slice(0, 40).map((x) => itemHTML(x, t)).join("")}</ul></details>` : ""}` : ""}
        <p class="fine nw-find">${L("Search further:", "Look for more yourself:")} <a href="https://news.google.com/search?q=${q}" target="_blank" rel="noopener noreferrer">Google News</a> · <a href="https://www.youtube.com/results?search_query=${q}&sp=CAI%253D" target="_blank" rel="noopener noreferrer">YouTube</a> · <a href="https://finance.yahoo.com/quote/${encodeURIComponent(yahoo(r))}/news" target="_blank" rel="noopener noreferrer">Yahoo Finance</a></p>
        <details class="nw-box" data-k="limits"><summary>${L("Sources and limits", "Where this comes from, and what it misses")}</summary><ul>${LIMITS.map(([p, q]) => L.li(p, q)).join("")}</ul></details></div>`;
      el.querySelectorAll("details[data-k]").forEach((d) => { if (open.has(d.dataset.k)) d.open = true; });
    }
    const body = (most) => { const days = DAYS; return text({ most, r: { name: r.name, symbol: r.symbol, market: r.market }, items: all(), papers: P ? P.filter((p) => secs(p.d) > now() - days * DAY).map((p) => ({ d: p.d, t: p.t, what: L.split(p.kind)[0], form: p.form, u: p.u })) : null,
                                  follows: F, days, now: now(), checked: S ? S.made.replace("T", " ").replace("Z", " UTC") : null }); };
    el.onclick = async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.kind) { kind = b.dataset.kind; shown = FIRST; draw(); const n = el.querySelector(`[data-kind="${kind}"]`); if (n) n.focus(); }
      else if ("older" in b.dataset) { shown += STEP; draw(); }
      else if (b.dataset.save) { save(`${id.replace(":", "_")}_news_${new Date().toISOString().slice(0, 10)}.txt`, body(+0)); }
      else if (b.dataset.copy) {
        const x = body(b.dataset.copy === "30" ? 0 : NEWEST), ok = await copy(x), n = x.length.toLocaleString("en-US");
        said = ok ? L(`Copied: ${n} characters.${x.length > 100000 ? " Too long for some AI chats: then copy only the newest ${NEWEST}, or attach the text file." : ""}`, `Copied (${n} characters). Now paste it into your AI chat.${x.length > 100000 ? " If the chat says it is too long, copy only the newest ${NEWEST}, or save the text file and attach it." : ""}`)
          : L("The browser did not allow copying. Use \"Save as text file\".", "Your browser did not allow copying. Use the button \"Save as a text file\" instead.");
        const s = el.querySelector(".nw-say");
        if (s) s.innerHTML = said;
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
    ["<b>One story once.</b> Articles with the same or nearly the same headline within three days are one entry with links to the others.", "<b>One story once.</b> When several papers print the same headline, you see one entry with links to the others."],
    ["<b>Hours.</b> New articles are looked for about every 10 minutes from Monday morning in Hong Kong to Friday's US after hours, and what appeared at the weekend is added afterwards.", "<b>When.</b> The site looks for new articles about every 10 minutes from Monday morning in Hong Kong until Friday's US trading is over. What came out at the weekend is added on Monday."],
  ];

  const API = { text, volume, within, papers, itemHTML, LIMITS, DAYS };
  if (node) module.exports = API; else window.NEWS = Object.assign(API, { render });
})();
