/* "YouTube & news": what well-known professional YouTube channels and financial newsrooms said recently about the
   stocks and ETFs on this site, in their exact words, compared with the site's own analysis, plus a running record of
   what happened afterward. Read nightly from public feeds (video titles and descriptions; news headlines and the
   newsroom's own summaries); tone is read by fixed word rules, not by AI. */
(function () {
  "use strict";
  const L = window.L;      // both wordings of every text (site/lang.js); quotes, headlines and names stay word for word
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => window.METRICS.pct(x, d, sign);      // the site's one rule for percentages (site/metrics.js)
  const TONE = { positive: ["👍", "positive", "sounds positive"], negative: ["👎", "negative", "sounds negative"], conditional: ["⏳", "buy at a stated price only", "says buy, but only at a certain price"], question: ["❓", "question", "asks a question"], mixed: ["↔️", "mixed", "mixed"], neutral: ["💬", "mention only, no call", "mentioned, no call"] };
  const toneTag = (t) => { const x = TONE[t] || ["•", t, t]; return `<span class="tone tone-${esc(t)}">${x[0]} ${L(esc(x[1]), esc(x[2]))}</span>`; };
  // video links are rebuilt from the video id; news links must be https on one of the newsroom domains in the feed list
  const watch = (url) => { const m = /[?&]v=([\w-]{6,20})$/.exec(String(url || "")); return m ? `https://www.youtube.com/watch?v=${m[1]}` : null; };
  let NEWS_DOMAINS = [];
  const newsUrl = (url) => {
    try { const u = new URL(String(url || "")); const h = u.hostname.toLowerCase();
      return u.protocol === "https:" && NEWS_DOMAINS.some((d) => h === d || h.endsWith("." + d)) ? u.href : null; } catch (e) { return null; }
  };
  const vlink = (v) => { const u = v.kind === "news" ? newsUrl(v.url) : watch(v.url); return u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(v.title)}</a>` : esc(v.title); };
  const srcIcon = (v) => (v.kind === "news" ? "📰" : "📺");
  // "buy below $430": the price the expert waits for, and whether tonight's closing price is there
  function condLine(v, s) {
    const c = v.only_if;
    if (!c || !isNum(c.price)) return "";
    const px = (x) => `${s.market === "HK" ? "HKD" : "USD"} ${window.METRICS.price({ market: s.market }, x)}`, up = c.op === ">=", now = isNum(c.now) ? px(c.now) : "–";
    return `<div class="small">${L(`Condition: buy ${up ? "at or above" : "at or below"} <b>${px(c.price)}</b>. Last close ${now}: ${c.met ? "met" : "not met, so it does not count as a buy call"}.`,
      `Only if: the price ${up ? "has climbed to" : "is"} <b>${px(c.price)}</b> or ${up ? "more" : "less"}. The last closing price is ${now}, ${c.met ? "so this is reached" : "so <b>not yet</b>. It doesn't count as advice to buy now"}.`)}</div>`;
  }
  // the source's exact words, with the words that made it a call in bold
  function exactQuote(v) {
    if (!v.evidence) return "";
    let q = esc(v.evidence);
    (v.words || []).slice().sort((a, b) => b.length - a.length).forEach((w) => {
      const e = esc(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      q = q.replace(new RegExp(`(^|[^\\w>])(${e})(?![\\w<])`, "i"), "$1<b>$2</b>");
    });
    return `<div class="quote-box"><span class="muted small">${L("Verbatim", "Exact words")}${v.kind === "news" ? " (headline / summary)" : " (title / description)"}:</span> <span class="quote">“${q}”</span></div>`;
  }
  const stockLink = (id, s) => `<a href="#/stock/${encodeURIComponent(id)}"><b>${esc(s.symbol)}</b></a> <span class="muted small">${esc(s.name)}</span>`;
  const RATING_CLASS = { "Strong Buy": "pos", Buy: "pos", Hold: "", Reduce: "neg", Avoid: "neg" };
  let data = null;
  const vsPrice = (v) => (v && v.upside_basis === "today" ? L("vs the current price", "compared with today's price") : L("vs the price at the time of the statement", "compared with the price when it was said"));
  const growthOn = () => !!(window.SITE && window.SITE.growthOn());
  const rt = (s) => (growthOn() && s.rating_growth ? s.rating_growth : s.rating);
  const scr = (s) => (growthOn() && s.rating_growth ? s.score_growth : s.score);
  const V = (r) => (r && window.SITE ? window.SITE.viewStock(r) : r);
  // the old lists, recomputed for the growth-friendly ratings (the nightly file holds the cautious ones)
  function listsFor(d) {
    if (!growthOn()) return d.lists || {};
    const S = d.securities || {}, good = ["Strong Buy", "Buy"], bad = ["Reduce", "Avoid"];
    const by = (f) => Object.keys(S).filter((k) => f(S[k])).sort((a, b) => (S[b].positive + S[b].negative) - (S[a].positive + S[a].negative) || (scr(S[b]) || 0) - (scr(S[a]) || 0));
    return { agree_positive: by((x) => x.positive && !x.negative && good.includes(rt(x))),
      experts_positive_model_negative: by((x) => x.positive && !x.negative && bad.includes(rt(x))),
      experts_negative_model_positive: by((x) => x.negative && !x.positive && good.includes(rt(x))),
      most_discussed: (d.lists || {}).most_discussed || [] };
  }
  async function load() {
    if (data) return data;
    let got = null;
    try { const x = await fetch("data/experts.json", { cache: "no-cache" }); got = x.ok ? await x.json() : null; } catch (e) { got = null; }
    if (!got) return { failed: true };                      // asked for again next time
    data = got;
    NEWS_DOMAINS = [].concat(...(data.channels || []).filter((c) => c.source === "news").map((c) => (c.domains || []).map((x) => String(x).toLowerCase())));
    return data;
  }

  function listCards(ids, d, empty) {
    if (!ids || !ids.length) return `<p class="small muted">${empty}</p>`;
    return limited(ids.map((id) => {
      const s = d.securities[id] || {}, v = (s.videos || [])[0] || {};
      return `<article class="item"><div class="item-h"><span>${stockLink(id, s)}</span>${siteSays(s)}</div>
        <div class="small">${s.positive ? `👍 ${s.positive}` : ""} ${s.negative ? `👎 ${s.negative}` : ""} ${s.conditional ? `⏳ ${s.conditional}` : ""} ${s.other ? `<span class="muted">💬 ${s.other} ${L("other", "other")}</span>` : ""} <span class="muted">· ${s.n_videos} ${s.n_videos === 1 ? "video or article" : "videos and articles"} from ${s.n_channels} source${s.n_channels === 1 ? "" : "s"}</span></div>
        <details class="small"><summary>${L("Key source", "Main video or article")}</summary>${srcIcon(v)} ${esc(v.channel || "")}, ${esc(window.METRICS.day(v.published))}: ${vlink(v)}${isNum(v.upside) ? ` <span class="muted">(${L("stated value", "the value they give is")} ${pct(v.upside, 0, true)} ${vsPrice(v)})</span>` : ""}${exactQuote(v)}</details></article>`;
    }), 4);
  }

  function recordTable(rec) {
    const chans = Object.keys(rec || {});
    if (!chans.length) return "";
    // under 20 finished cases only their number: a rate or an average of so few says nothing about skill
    const few = (e) => !(e && e.n >= window.METRICS.MIN_N);
    const cell = (e) => few(e) ? `<span class="muted">too few cases yet (${e && isNum(e.n) ? e.n : 0} of ${window.METRICS.MIN_N})</span>` : `${pct(e.mean_excess, 1, true)} <span class="muted">(${L(`hit rate ${pct(e.hit_rate, 0)}, n = ${e.n}`, `${pct(e.hit_rate, 0)} right out of ${e.n}`)})</span>`;
    chans.sort((a, b) => (a === "All channels" ? -1 : b === "All channels" ? 1 : a.localeCompare(b)));
    return `<div style="overflow:auto"><table class="small"><thead><tr><th>${L("Source", "Channel or newspaper")}</th><th>${L("Excess return after positive calls: 1 month", "After sounding positive: 1 month")}</th><th>3 months</th><th>${L("Excess return after negative calls: 1 month", "After sounding negative: 1 month")}</th><th>3 months</th></tr></thead><tbody>
      ${chans.map((c) => { const p = rec[c].positive || {}, n = rec[c].negative || {}; return `<tr><td>${c === "All channels" ? "<b>All channels</b>" : esc(c)}</td><td>${cell(p["1m"])}</td><td>${cell(p["3m"])}</td><td>${cell(n["1m"])}</td><td>${cell(n["3m"])}</td></tr>`; }).join("")}
      </tbody></table></div>${L.p("Excess return: the stock's return minus the market's over the same period, entry at the first close after publication. Hit: outperformance after a positive call, or underperformance after a negative one. Every call counts as it was read on its first night; one with a price condition enters at the first close that meets it (within 21 trading days, otherwise it is no case). No hit rate or average is shown below 20 finished cases: with so few, skill can't be told from luck.", "The stock's result minus the whole market's over the same time, buying at the first closing price after the video or article. Each call counts the way it was read on its first night. With a condition, such as \"below a certain price\", we buy at the first closing price that reaches it, and it doesn't count if that takes more than 21 trading days. \"Right\" means it did better than the market after they sounded positive, or worse after they sounded negative. With fewer than 20 finished cases we show no result: so few can't show whether it was skill or luck.", "small muted")}`;
  }


  // ---------------------------------------------------------------- the experts' calls, and why the site agrees or not
  const sectionOf = (sc, letter) => ((sc && sc.sections) || []).find((x) => x.section.startsWith(letter + "."));
  const critOf = (sec, name) => ((sec && sec.criteria) || []).find((c) => c.criterion === name);
  const share = (sec) => sec && sec.max ? sec.score / sec.max : NaN;
  const gradeOf = (sec) => window.SIMPLE ? window.SIMPLE.grade(share(sec)) : "–";
  // the six parts of the score, with the names of the report card (site/simple.js)
  const LABEL = { A: ["Valuation", "Cheapness"], B: ["Financial quality", "Financial health"], C: ["Profitability & growth", "Profits & growth"], D: ["Trend & signals", "Trend & signals"], E: ["Low risk", "Low risk"], F: ["1-year outlook", "1-year outlook"] };
  const LB = (k) => L(esc(LABEL[k][0]), esc(LABEL[k][1]));

  // why the site's score is low for a stock an expert likes (or high for one an expert dislikes): its weakest sections in plain words
  function weakReasons(r, call) {
    const sc = r.scorecard || {}, fc = r.forecast || {}, fv = r.fair_value || {}, out = [];
    const weak = (sec) => isNum(share(sec)) && share(sec) < 0.35;
    const A = sectionOf(sc, "A"), B = sectionOf(sc, "B"), C = sectionOf(sc, "C"), D = sectionOf(sc, "D"), E = sectionOf(sc, "E"), F = sectionOf(sc, "F");
    const gapBig = call && isNum(call.upside) && isNum(fv.upside) && call.upside - fv.upside > 0.25;
    const tg = isNum(fv.market_median_gap) ? pct(Math.exp(fv.market_median_gap) - 1, 0, true) : null, mk = r.market === "US" ? "US" : "Hong Kong";
    const typical = tg ? [` (median ${mk} stock on the same models: ${tg})`, ` (the typical ${mk} stock: ${tg} by the same formulas)`] : ["", ""];
    const li = (k, sec, pro, plain) => out.push(`<b>${LB(k)} ${gradeOf(sec)}:</b> ${L(pro, plain)}`);
    if (weak(A) || gapBig) {
      const gap = isNum(fv.upside) ? pct(Math.abs(fv.upside), 0) : null, side = fv.upside < 0 ? "below" : "above", cn = call ? esc(call.channel) : "";
      const their = call && isNum(call.upside) ? (call.kind === "news" ? [`, against a target reported by ${cn} of ${pct(call.upside, 0, true)} ${vsPrice(call)}.`, `, while a target reported by ${cn} is ${pct(call.upside, 0, true)} ${vsPrice(call)}.`]
        : [`, against ${cn}'s value of ${pct(call.upside, 0, true)} ${vsPrice(call)}.`, `, while ${cn} put it at ${pct(call.upside, 0, true)} ${vsPrice(call)}.`]) : [".", "."];
      li("A", A, `the site's valuation models put fair value per share ${gap ? `about ${gap} ${side} the current price${typical[0]}` : "below the current price"}${their[0]}`,
        `the site's formulas say one share is worth ${gap ? `about ${gap} ${side === "below" ? "less" : "more"} than today's price${typical[1]}` : "less than today's price"}${their[1]}`);
    }
    if (weak(D)) {
      const mo = critOf(D, "momentum"), ins = critOf(D, "insiders"), bits = [];
      if (mo && isNum(mo.points) && mo.points / mo.max < 0.35) bits.push(["12-month price momentum is weak relative to other stocks (recent underperformers have tended to keep underperforming for some time)", "the price has done worse than other stocks over the past year (recent losers have tended to keep trailing for a while)"]);
      if (ins && ins.points === 0) bits.push(["corporate insiders have been net sellers", "the company's own directors and managers have been selling"]);
      const b0 = bits.length ? bits : [["weak price trend and market signals", "the price trend and the market's signals are weak"]];
      li("D", D, b0.map((x) => x[0]).join("; ") + ".", b0.map((x) => x[1]).join("; ") + ".");
    }
    if (weak(E)) { const sg = pct((fc.volatility || {}).sigma_1y, 0), es = pct(fc.es_99, 0); li("E", E, `total volatility is about ±${sg} a year (1-year forecast); the 99% expected shortfall over a year (average loss in the worst 1 in 100 outcomes) is about ${es}.`, `it swings about ±${sg} in a typical year (all price moves, 1-year forecast); in a very bad year (1 in 100) the average loss would be about ${es}.`); }
    if (weak(F)) { const pb = pct(fc.prob_beat_cash, 0); li("F", F, `the probability of outperforming cash over a year is only ${pb} (high volatility pulls the median outcome below the mean).`, `there is only a ${pb} chance of doing better than a bank deposit over a year (big swings pull most outcomes below the average).`); }
    if (weak(C)) li("C", C, "return on equity is below the return shareholders require.", "it earns less on shareholders' money than investors require.");
    if (weak(B)) li("B", B, "it fails several of the financial-quality tests.", "several of the health checks fail.");
    (sc.red_flags || []).forEach((f) => { const w = window.WORDS ? window.WORDS.tr(f) : [f, f], bn = /Beneish/.test(f);
      out.push(L(`<b>Red flag:</b> ${esc(w[0])}${bn ? " (rapid sales growth alone can trigger this test, so false positives are common among fast growers)" : ""}.`, `<b>Red flag:</b> ${esc(w[1])}${bn ? " (fast sales growth alone can set off this test, so it is often a false alarm for fast-growing companies)" : ""}.`)); });
    return out;
  }
  function strongReasons(r) {
    const sc = r.scorecard || {};
    return ["A", "B", "C", "D", "E", "F"].map((k) => [k, sectionOf(sc, k)]).filter(([, sec]) => isNum(share(sec)) && share(sec) >= 0.65)
      .map(([k, sec]) => `${LB(k)} ${gradeOf(sec)}`);
  }
  const AGREE = { positive: { good: ["Strong Buy", "Buy"], bad: ["Reduce", "Avoid"] }, negative: { good: ["Reduce", "Avoid"], bad: ["Strong Buy", "Buy"] } };
  function agreeTag(tone, rating) {
    const a = AGREE[tone];
    if (a.good.includes(rating)) return `<span class="pos"><b>✅ ${L("agreement", "agrees")}</b></span>`;
    if (a.bad.includes(rating)) return `<span class="neg"><b>⚠️ ${L("disagreement", "disagrees")}</b></span>`;
    return `<span class="muted"><b>➖ ${L("neutral", "in between")}</b></span>`;
  }
  function callsOf(d, tone) {
    const out = [];
    for (const [id, s] of Object.entries(d.securities || {})) {
      const vids = (s.videos || []).filter((v) => v.tone === tone);
      if (vids.length) out.push({ id, s, vids });
    }
    return out.sort((a, b) => b.vids.length - a.vids.length || String(b.vids[0].published).localeCompare(String(a.vids[0].published)));
  }
  const STOCKS = {};
  async function stockData(ids) {
    await Promise.all(ids.filter((id) => !(id in STOCKS)).map(async (id) => {
      try { const x = await fetch("data/stocks/" + id.replace(":", "_") + ".json", { cache: "no-cache" }); STOCKS[id] = x.ok ? await x.json() : null; } catch (e) { STOCKS[id] = null; }
    }));
    return STOCKS;
  }
  function whyCell(tone, r, call) {
    if (!r) return `<span class="muted">–</span>`;
    const rating = (r.scorecard || {}).rating, score = (r.scorecard || {}).score;
    // a call with a price condition is compared as advice to buy, without the word "agrees": the site rates today's price, not the one they wait for
    const tag = AGREE[tone] ? `${agreeTag(tone, rating)}: ` : "";
    if (!tag) tone = "positive";
    const head = `${tag}${L("rated", "this site says")} <b>${esc(rating || "–")}</b> (${isNum(score) ? Math.round(score) : "–"}/100).`;
    const disagree = AGREE[tone].bad.includes(rating), between = !disagree && !AGREE[tone].good.includes(rating);
    if (tone === "positive" && (disagree || between)) {
      const w = weakReasons(r, call);
      return `${head}${w.length ? `<ul class="why">${w.map((x) => `<li>${x}</li>`).join("")}</ul>` : ""}`;
    }
    const st = strongReasons(r);
    if (tone === "negative" && disagree) return `${head} ${L("Strengths on the site's scorecard:", "What this site likes about it:")} ${st.join(", ") || L("none stand out", "nothing stands out")}. ${L("The expert may be anticipating a risk that is not yet visible in the data.", "The expert may see a risk that the numbers don't show yet.")}`;
    return `${head}${st.length ? ` ${L("Strengths:", "Strong points:")} ${st.join(", ")}.` : ""}`;
  }
  // the topics the sources brought up about this security (counted on the archived exact words; see "Think like a pro")
  const TOPIC = { results: ["results", "results"], growth: ["growth", "growth"], valuation: ["valuation", "whether it is cheap or expensive"], profitability: ["margins", "how much profit it keeps"], theme: ["themes", "big themes"],
    macro: ["macro & rates", "economy & interest rates"], competition: ["competition", "competition"], management: ["management", "its managers"], capital_return: ["dividends & buybacks", "dividends & buying back its own shares"],
    balance_sheet: ["leverage & balance sheet", "debt"], price_action: ["price action", "price moves"], analyst_calls: ["analyst ratings", "analysts' ratings"], risk: ["risks", "risks"], deals: ["M&A", "deals and takeovers"], sentiment: ["sentiment", "mood"] };
  function topics(s) {
    const ks = (s.factors || []).filter((k) => TOPIC[k]);
    return ks.length ? `<div class="muted small" style="margin-top:4px">${L("Topics:", "They talked about:")} ${L(ks.map((k) => esc(TOPIC[k][0])).join(" · "), ks.map((k) => esc(TOPIC[k][1])).join(" · "))} <a href="#/pro"${L.attr("title", "What professionals discuss most", "What the pros talk about")}>ⓘ</a></div>` : "";
  }
  // a list that shows its first n parts; a button shows ten more at a time
  const limited = (xs, n) => `<div class="lim">${xs.map((x, i) => (i < n ? x : x.replace("<article", "<article hidden"))).join("")}</div>${xs.length > n ? `<p><button type="button" class="btn" data-lim>${L(`Show more (${xs.length - n} remaining)`, `Show more (${xs.length - n} left)`)}</button></p>` : ""}`;
  function wireLists(box) {
    box.querySelectorAll("[data-lim]").forEach((b) => b.onclick = () => {
      const off = [...b.parentElement.previousElementSibling.querySelectorAll("article[hidden]")]; off.slice(0, 10).forEach((x) => { x.hidden = false; });
      const left = off.length - 10; if (left > 0) b.innerHTML = L(`Show more (${left} remaining)`, `Show more (${left} left)`); else b.parentElement.remove();
      if (off[0] && off[0].querySelector("a")) off[0].querySelector("a").focus({ preventScroll: true });
    });
  }
  const oneCall = (v, s) => `<div class="call">${srcIcon(v)} <b>${esc(v.channel)}</b>, ${esc(window.METRICS.day(v.published))}: ${vlink(v)}${isNum(v.upside) ? ` <span class="${v.upside >= 0 ? "pos" : "neg"}">(${L("their stated value", "their value")} ${pct(v.upside, 0, true)} ${vsPrice(v)})</span>` : ""}${exactQuote(v)}${condLine(v, s)}</div>`;
  const siteSays = (s) => `<span class="nw">${L("This site:", "This site says")} <b class="${RATING_CLASS[rt(s)] || ""}">${esc(rt(s) || "–")}</b> <span class="muted">${isNum(scr(s)) ? Math.round(scr(s)) + "/100" : ""}</span></span>`;
  function callCards(list, tone, d, n) {
    if (!list.length) return `<p class="small muted">${L(`None in the last ${d.recent_days || 30} days.`, `None in the last ${d.recent_days || 30} days.`)}</p>`;
    return limited(list.map(({ id, s, vids }) => `<article class="item"><div class="item-h"><span>${stockLink(id, s)}</span>${rt(s) && AGREE[tone] ? agreeTag(tone, rt(s)) : ""}</div>
      ${oneCall(vids[0], s)}
      <details class="small"><summary>${siteSays(s)}. ${L("Why", "Why?")}${vids.length > 1 ? L(`, and ${vids.length - 1} more source${vids.length > 2 ? "s" : ""}`, ` And ${vids.length - 1} more source${vids.length > 2 ? "s" : ""}`) : ""}</summary><div data-why="${esc(id)}" data-tone="${tone}"><p class="muted">${L("Loading…", "Loading…")}</p></div>${vids.slice(1, 3).map((v) => oneCall(v, s)).join("")}${topics(s)}</details></article>`), n);
  }
  // a plain explanation of why the experts' favorites so often score low here, with tonight's numbers
  function whyBox(buys) {
    const rs = buys.map((b) => V(STOCKS[b.id])).filter(Boolean);
    if (!rs.length) return "";
    const count = {}; rs.forEach((r) => { const k = (r.scorecard || {}).rating || "–"; count[k] = (count[k] || 0) + 1; });
    const order = ["Strong Buy", "Buy", "Hold", "Reduce", "Avoid"].filter((k) => count[k]);
    const avg = {}; ["A", "B", "C", "D", "E", "F"].forEach((k) => { const v = rs.map((r) => share(sectionOf(r.scorecard, k))).filter(isNum); avg[k] = v.length ? v.reduce((a, b) => a + b, 0) / v.length : NaN; });
    const g = (k) => `${LB(k)} <b>${window.SIMPLE ? window.SIMPLE.grade(avg[k]) : "–"}</b>`;
    const keys = ["A", "B", "C", "D", "E", "F"].filter((k) => isNum(avg[k])).sort((a, b) => avg[a] - avg[b]);
    const low = keys.filter((k) => avg[k] < 0.5), high = keys.filter((k) => avg[k] >= 0.5);
    const list = (ks) => ks.map(g).join(", ").replace(/, ([^,]*)$/, " and $1");
    const nLow = (count.Reduce || 0) + (count.Avoid || 0);
    const near = rs.filter((r) => (r.scorecard || {}).rating === "Reduce" && (r.scorecard || {}).score >= 40).length;
    let gap = null;
    buys.forEach((b) => { const r = V(STOCKS[b.id]), v = b.vids.find((x) => isNum(x.upside)), fv = r && (r.fair_value || {}).upside;
      if (r && v && isNum(fv) && (!gap || v.upside - fv > gap.diff)) gap = { diff: v.upside - fv, s: b.s, v, fv }; });
    const mix = order.map((k) => `<b>${count[k]}</b> ${esc(k)}`).join(", "), nl = low.length === 1 ? "one of them" : low.length + " of them";
    const big = (w) => (gap ? ` ${L(`Largest ${w === "g" ? "remaining " : ""}gap tonight: <b>${esc(gap.s.symbol)}</b>, valued by ${esc(gap.v.channel)} at ${pct(gap.v.upside, 0, true)} ${vsPrice(gap.v)}, against ${pct(gap.fv, 0, true)} on ${w === "g" ? "this method" : "the site's models"}.`,
      `The biggest gap ${w === "g" ? "left " : ""}tonight is <b>${esc(gap.s.symbol)}</b>: ${esc(gap.v.channel)} put its value at ${pct(gap.v.upside, 0, true)} ${vsPrice(gap.v)}; ${w === "g" ? "this method says" : "the site's formulas say"} ${pct(gap.fv, 0, true)}.`)}` : "");
    return `<details class="card tool" id="why-reduce"><summary><span class="tool-t"><h2>${nLow * 2 >= rs.length ? L("Why are experts' picks often rated Reduce here?", "Why are the experts' picks often rated Reduce here?") : L("Why does this site sometimes rate experts' picks lower?", "Why does this site sometimes rate the experts' picks lower?")}</h2></span><span class="btn" aria-hidden="true"><span class="t-open">Open</span><span class="t-close">Close</span></span></summary><div class="card">
      ${L.p(`Of the <b>${rs.length}</b> stocks with positive expert mentions in the last 30 days, this site rates ${mix}. ${low.length ? `On average they score low on ${list(low)}${high.length ? `, and better on ${list(high)}` : ""}. The rating is the sum of six components, so weak scores in ${nl} reduce the total even for a high-quality business.` : `On average they score reasonably on all six components: ${list(high)}.`}`,
        `Of the <b>${rs.length}</b> stocks the experts sounded positive about in the last 30 days, this site rates ${mix}. ${low.length ? `On average they score low on ${list(low)}${high.length ? `, and better on ${list(high)}` : ""}. The rating adds up six parts, so weak marks in ${nl} pull the total down even for a good business.` : `On average they score reasonably on all six parts: ${list(high)}.`}`)}
      <ol>
        ${L.li("<b>Experts often select high-growth companies, frequently after a sharp decline</b> (buying the dip). The site's score rewards positive momentum and low volatility, because on average falling, highly volatile stocks have continued to underperform for some time. Immediately after a crash both measures are poor.",
          "<b>The experts often pick fast-growing companies, and often after a big fall</b> (buying the dip). The site's score gives points for a rising price trend and for calm prices, because on average falling, very bumpy stocks have kept doing worse for a while. Right after a crash both look bad.")}
        ${growthOn() ? `<li>${L("<b>The Growth-friendly value method is active.</b> It starts from the latest year's after-tax operating profit, extrapolates recent revenue growth for 5 years, lets strong companies retain more of their excess return and applies a lower discount-rate sensitivity to volatility, so high-growth companies receive much higher values than under the Cautious method.",
            "<b>You are using the Growth-friendly value method.</b> It starts from the latest year's operating profit, keeps the recent sales growth for 5 years, lets strong companies keep more of their edge and uses a calmer discount rate, so fast growers get much higher values than with the Cautious method.")}${big("g")}
          ${L("Analysts often go further still: longer high-growth periods and lower discount rates. Only the valuation component (up to 10 of 100 points) depends on the method, so the momentum and risk points still apply.", "Analysts still often go further: they expect more years of fast growth and use lower discount rates. Only the value part of the score (up to 10 of 100 points) depends on the method, so the points about trend and risk still apply.")}</li>`
        : `<li>${L("<b>The site's valuation is more conservative.</b> The default (“Cautious”) discounted cash-flow model gives only half weight to a recent jump in profit, fades growth to about 3% a year, lets companies retain only half of their excess return over the cost of capital in the long run, and applies a higher discount rate to more volatile shares. For a company with a recent earnings jump, the result is well below the price. At current interest rates most stocks appear expensive on such models, which is why the score compares each stock with the median one.",
            "<b>The site values companies much more cautiously.</b> Its default (\"Cautious\") cash-flow formula counts a recent jump in profit only half, assumes growth slows to about 3% a year, lets companies keep only half of their edge over the cost of capital (what their money costs a year) in the long run, and uses a higher discount rate for bumpier shares. For a company whose profits jumped recently, that gives a value well below the price. And at today's interest rates most stocks look expensive by such formulas, which is why the score compares each stock with the typical one.")}${big("c")}
          ${L("Analysts who publish fair values (such as Morningstar) usually forecast several years of strong growth, which yields much higher values. <b>For exceptional high-growth companies the Cautious method is probably too conservative</b>: select the <b>Growth-friendly</b> value method above for ratings closer to analysts' practice.", "Analysts who publish what a share is worth (such as Morningstar) usually expect several years of strong growth, which gives much higher values. <b>For exceptional fast growers the Cautious method is probably too harsh</b>: switch to the <b>Growth-friendly</b> value method above to see ratings closer to how analysts work.")}</li>`}
        ${L.li(`<b>“Reduce” means neither “sell everything” nor “the price will fall”.</b> It corresponds to a score of 30–45: the model would hold an underweight position, because the price looks high relative to risk over the next year.${near ? ` ${near} of these picks ${near === 1 ? "is" : "are"} within 5 points of “Hold” (45).` : ""}`,
          `<b>"Reduce" is not "sell everything" and not "it will fall".</b> It means a score of 30–45: the model would hold less than a normal share, because the price looks high for the risk over the next year.${near ? ` ${near} of these picks ${near === 1 ? "is" : "are"} within 5 points of "Hold" (45).` : ""}`)}
        ${L.li("<b>Different horizons and questions.</b> The experts assess the business over many years; the site asks whether the risk-adjusted outlook over the next year is attractive for an ordinary investor at the current price.", "<b>Different questions.</b> The experts judge the business over many years. The site asks whether the next year's odds are good for an ordinary investor at today's price, after counting the risk.")}
        ${L.li("<b>Which is right?</b> Neither is reliable on its own. The track record below compares returns after every expert call with the market. Allow several months of data before relying on either.", "<b>Who is right?</b> Neither side is reliable alone. The track record below compares what happened after every expert call with the market. Give it a few months before trusting either side.")}
      </ol></div></details>`;
  }

  async function page(app) {
    const d = await load();
    if (!d || !d.channels) { app.innerHTML = `<div class="card">${window.PAGECORE.gone("YouTube and news mentions", "What YouTube experts and the news said")}</div>`; return; }
    const LS = listsFor(d), src = (t) => (window.WORDS ? window.WORDS.source(t) : esc(t)), days = d.recent_days || 30;
    const yt = (d.channels || []).filter((c) => c.source !== "news"), nw = (d.channels || []).filter((c) => c.source === "news");
    const okY = yt.filter((c) => c.ok).length, okN = nw.filter((c) => c.ok).length;
    const hasGrowth = Object.values(d.securities || {}).some((x) => x.rating_growth);
    const buys = callsOf(d, "positive"), sells = callsOf(d, "negative"), waits = callsOf(d, "conditional");
    const names = esc([...new Set(nw.map((c) => c.name.replace(/ (Markets|Technology|Companies|Business|Finance|財經)$/, "")))].join(", ")), nr = L("None at present.", "None right now.");
    const upd = esc(window.PAGECORE.siteTime(d.generated)), since = esc(window.METRICS.day(d.archive_since) || "–");
    app.innerHTML = `${L.p(`The calls of ${yt.length} YouTube channels and ${nw.length} newsrooms in their verbatim wording, next to this site's own rating.`, `What ${yt.length} YouTube channels and ${nw.length} newsrooms said, in their exact words, next to what this site says.`, "lead")}
      <div class="card" id="recommend"><h2>👍 ${L(`Buy calls by experts (last ${days} days)`, `What the experts recommend buying (last ${days} days)`)}</h2>${callCards(buys, "positive", d, 10)}
        ${L.p("A buy call is an explicit rating or plain advice on this very share (the decisive words are in <b>bold</b>), or a price target at least 10% above the current price. In doubt a mention is left out. Read or watch the source before acting: the keyword rules can misclassify.", "A \"buy call\" is a clear rating or plain advice about this very share (the words that decided it are in <b>bold</b>), or a price target at least 10% above today's price. When it is not clear, we leave it out. Read or watch the source before you act: our word rules can misread it.", "small muted")}</div>
      ${waits.length ? `<div class="card" id="only-if"><h2>⏳ ${L("Buy calls whose price condition is not met", "They say buy, but only at another price")}</h2>${callCards(waits, "conditional", d, 5)}
        ${L.p("These sources name an entry price that the last close has not reached. They count neither as positive nor as negative.", "These experts name a price to wait for, and it isn't there yet. So this is no advice to buy today, and it isn't counted as 👍.", "small muted")}</div>` : ""}
      <div class="card"><h2>👎 ${L(`Sell and avoid calls by experts (last ${days} days)`, `What the experts say to avoid or sell (last ${days} days)`)}</h2>${callCards(sells, "negative", d, 5)}</div>
      <div class="card">${window.SITE ? window.SITE.valueSwitch(hasGrowth) : ""}</div>
      <div id="why-slot"></div>
      <div class="card"><h2>👍 ${L("Worth a closer look: positive expert tone and a Buy rating here", "Worth a closer look: experts sound positive and this site rates it Buy")}</h2>${listCards(LS.agree_positive, d, L("None at present: no security with positive expert mentions is also rated Buy or Strong Buy by this site.", "None right now: no stock or fund that the experts sounded positive about is also rated Buy or Strong Buy by this site's numbers."))}</div>
      <div class="card"><h2>⚠️ ${L("Caution: positive expert tone, but rated Reduce or Avoid here", "Careful: experts sound positive, but this site's numbers say Reduce or Avoid")}</h2>${listCards(LS.experts_positive_model_negative, d, nr)}${L.p("A disagreement is a reason for deeper analysis, not for following either side: the stock page shows which components (valuation, risk, momentum, forecast) drive the site's rating.", "A disagreement is a reason to look deeper, not to follow either side blindly: open the stock's page to see which numbers (value, risk, trend, forecast) drive this site's rating.", "small muted")}</div>
      <div class="card"><h2>${L("Negative expert tone, but rated Buy here", "Experts sound negative, but this site rates it Buy")}</h2>${listCards(LS.experts_negative_model_positive, d, nr)}</div>
      <div class="card"><h2>${L(`Most mentioned in the last ${days} days`, `Most discussed in the last ${days} days`)}</h2>${listCards(LS.most_discussed, d, L("No mentions yet.", "No mentions yet."))}</div>
      <div class="card"><h2>${L("Track record: returns after expert calls", "Track record: what happened after they spoke")}</h2>${recordTable(d.track_record) || L.p(`Data collection since ${esc(window.METRICS.day(d.archive_since) || "today")}. A call can be evaluated one month after publication; hit rates and averages are shown from 20 finished cases.`, `Collecting since ${esc(window.METRICS.day(d.archive_since) || "today")}. A call can be checked once it is a month old. We show results only after 20 finished cases.`, "small muted")}</div>
      <details class="card tool"><summary><span class="tool-t"><h2>${L("Methodology", "How this page works")}</h2><span class="small muted">${L("Source selection, classification rules, limitations.", "How the sources were chosen, how the words are read, and what can go wrong.")}</span></span><span class="btn" aria-hidden="true"><span class="t-open">Open</span><span class="t-close">Close</span></span></summary><div class="card">
        ${L.p(`Every night the site processes the public feeds of ${yt.length} professional YouTube channels 📺 (investment banks, asset managers, an independent research firm, a finance professor, CFA charterholders, financial TV) and ${nw.length} financial-news feeds 📰 (${names}). It reads each video's <b>title and description</b> and each article's <b>headline and editorial summary</b>, identifies the stocks and ETFs mentioned, and displays the <b>verbatim wording</b> in quotation marks with a link to the source. It then compares these views with the site's own analysis and records the subsequent returns.`,
          `Every night the site reads the public feeds of ${yt.length} professional YouTube channels 📺 (investment banks, firms that manage money for others, an independent research firm, a finance professor, people with the CFA exam, financial TV) and ${nw.length} financial-news feeds 📰 (${names}). It reads each video's <b>title and description</b> and each article's <b>headline and the newsroom's own summary</b>, finds the stocks and ETFs they talk about, and shows their <b>exact words</b> in quotation marks, word for word, with a link to the source. It then compares what they said with this site's own analysis, and keeps score of what happened to those prices afterward.`)}
        <details><summary class="small"><b>${L("Source selection criteria", "How the sources were chosen")}</b></summary><ul class="small">${(d.criteria || []).concat(d.news_criteria || []).map((c) => `<li>${src(c)}</li>`).join("")}</ul>
          ${L.p('The source lists are stored in <span class="mono">expert_channels.json</span> and <span class="mono">news_feeds.json</span> in the project, where sources can be added or removed.', 'The two lists (channels and newsrooms) are kept with the program of this site, where sources can be added or removed.', "small muted")}</details>
        <details><summary class="small"><b>${L("Method and limitations", "Read this before using it")}</b></summary><ul class="small">
          ${L.li("Most videos and articles are news and interviews rather than recommendations, so most mentions are classified 💬 “mention only, no call”. Quotes are verbatim; nothing is paraphrased.", "Most videos and articles are news and interviews, not buy or sell calls, so most mentions show as 💬 \"mentioned, no call\". The quotes are copied word for word; nothing is rewritten.")}
          ${L.li("Only two things count as a call: an explicit rating or plain advice on that very share (“upgrades Nvidia to overweight”, “Broadcom is still a buy”, “top pick”, “undervalued”; in Chinese 買入, 增持, 值博 / 減持, 不宜沾), and a price target or fair value per share at least 10% away from the price. A downgrade to “hold” or “neutral” is not a sell call, and a changed price target without its level is not a call.",
            "Only two things count as a buy or sell call. One is a clear rating or plain advice about that very share (\"upgrades Nvidia to overweight\", \"Broadcom is still a buy\", \"top pick\", \"undervalued\"; in Chinese 買入, 增持, 值博 / 減持, 不宜沾). The other is a price target for one share that is at least 10% away from the price. A cut to \"hold\" or \"neutral\" is no call to sell. A price target that was changed, without the new number, doesn't count either.")}
          ${L.li("Not calls: orders, purchases and takeovers (“Vietnam will buy 20 Boeing jets”), price moves (“shares fall”, “tech stocks outperform”), views such as “bullish” or 看好, watch lists (可留意), a value for a part of the company or for a deal, a company's own guidance changes, and credit-rating actions (Moody's, Fitch, S&amp;P). The call is often a bank's, reported by the newsroom: the verbatim wording shows whose it is.",
            "These are not calls: orders, purchases and takeovers (\"Vietnam will buy 20 Boeing jets\"), price moves (\"shares fall\", \"tech stocks outperform\"), views such as \"bullish\" or 看好, lists of shares to watch (可留意), a value for one part of the company or for a deal, a company changing its own forecast, and changes in how safe its debt is rated (Moody's, Fitch, S&amp;P). The call is often a bank's, reported by the newsroom: read the exact words to see whose it is.")}
          ${L.li("The words are read by fixed rules, not by AI. “Not a buy” and 唔好買 count as negative; questions such as 點睇? remain questions. Misclassification is possible: verify against the source before acting. Older calls are read again with the present rules every night.", "The words are read by fixed rules, not by AI. \"Not a buy\" and 唔好買 count as negative; questions such as 點睇? stay questions. It can be wrong: watch the video or read the article before you act. Every night the older calls are read again with today's rules.")}
          ${L.li("A value stated in a description (“worth $650”, “our $250 fair value”, 首望40元) is compared with the current price and counts as a call only if it is at least 10% away. It is dropped when the same source later says that it changed the value without giving the new one.", "When a description gives a value (\"worth $650\", \"our $250 fair value\", 首望40元), it is compared with today's price, and it counts as a call only if it is at least 10% away. We stop using it when the same source later says that it changed the value but doesn't give the new one.")}
          ${L.li("Excluded: a guest's employer (“— Liz Ann Sonders, Charles Schwab”; the 【嘉賓】 list), a bank's research on another stock (JPMorgan's note on Nvidia, 匯豐料…), a channel's own company, sponsored shows (特約), and ETFs recommended by a guest from the issuing fund house.", "Not counted: the company a guest works for (\"— Liz Ann Sonders, Charles Schwab\"; the 【嘉賓】 list), a bank's report on another stock (JPMorgan's note on Nvidia, 匯豐料…: JPMorgan itself isn't the topic), a channel's own company, shows paid for by a sponsor (特約), and ETFs recommended by a guest from the company that sells them.")}
          ${L.li("Professionals are frequently wrong on individual stocks. The site therefore keeps the track record below, and lists a stock under “Worth a closer look” only when the experts <i>and</i> the site's validated metrics agree.", "Even professionals are often wrong about single stocks. That's why the site keeps a record below, and why a stock appears under \"Worth a closer look\" only when the experts <i>and</i> this site's tested numbers agree.")}</ul></details>
        <p class="small muted">${L(`Updated ${upd}; ${okY} of ${yt.length} YouTube channels and ${okN} of ${nw.length} newsrooms processed; ${d.n_archived_mentions || 0} mentions archived since ${since}. Topic frequencies and evidence on reliability:`, `Updated ${upd}; ${okY} of ${yt.length} YouTube channels and ${okN} of ${nw.length} newsrooms read; ${d.n_archived_mentions || 0} mentions saved since ${since}. What they talk about most, and whether to rely on them:`)} <a href="#/pro">Think like a pro</a>. ${L(`The page refreshes automatically about four times a day, weekends included; prices and long-term ratings are from the last update after a market close${d.track_record_from ? ", and the track record is recomputed then" : ""}.`, `This page refreshes by itself about four times a day, weekends included; prices and long-term ratings come from the last update after a market closed${d.track_record_from ? ", and the track record is worked out again then" : ""}.`)}</p></div></details>
      <details class="card tool"><summary><span class="tool-t"><h2>${L("The sources", "The sources")}</h2>${L.p(`📺 ${yt.length} YouTube channels and 📰 ${nw.length} newsrooms, with their latest items that name a covered stock or ETF.`, `📺 ${yt.length} YouTube channels and 📰 ${nw.length} newsrooms, with their newest videos and articles that name a stock or ETF on this site.`, "small muted")}</span><span class="btn" aria-hidden="true"><span class="t-open">Open</span><span class="t-close">Close</span></span></summary>
      ${(d.channels || []).map((c) => `<div class="card"><h3>${c.source === "news" ? "📰" : "📺"} ${esc(c.name)} <span class="tier">${src(c.kind || "")}</span> ${c.source === "news"
          ? (newsUrl(c.url) ? `<a class="small" href="${esc(newsUrl(c.url))}" target="_blank" rel="noopener noreferrer">site ↗</a>` : "")
          : `<a class="small" href="https://www.youtube.com/channel/${encodeURIComponent(c.id)}" target="_blank" rel="noopener noreferrer">channel ↗</a>`}</h3>
          <p class="small"><b>Who:</b> ${src(c.who || "")} <b>${L("Rationale:", "Why included:")}</b> ${src(c.why || "")}</p>
          ${c.ok ? `<ul class="small">${(c.videos || []).slice(0, 6).map((v) => `<li>${esc(window.METRICS.day(v.published))}: ${vlink(Object.assign({ kind: c.source === "news" ? "news" : "video" }, v))}${(v.mentions || []).length ? ` → ${(v.mentions || []).map((m) => `<a href="#/stock/${encodeURIComponent(m.id)}">${esc(m.s)}</a> ${(TONE[m.tone] || ["•"])[0]}`).join(", ")}` : ""}</li>`).join("")}</ul>` : `<p class="small muted">${L("Feed unavailable tonight.", "We couldn't read this feed tonight.")}</p>`}</div>`).join("")}</details>
      <div class="card small muted">${L("Videos and articles are the property of their publishers; this page quotes a sentence and links to them. Nothing here is personal advice.", "Videos and articles belong to their publishers; this page quotes a sentence and links to them. Nothing here is personal advice.")}</div>`;
    wireLists(app);
    // the reasons need each share's own file: they arrive after the page
    stockData([...buys, ...sells].map((x) => x.id)).then(() => {
      if (!document.body.contains(app)) return;
      app.querySelectorAll("[data-why]").forEach((x) => { const one = ({ positive: buys, negative: sells, conditional: waits })[x.dataset.tone].find((q) => q.id === x.dataset.why); x.innerHTML = whyCell(x.dataset.tone, V(STOCKS[x.dataset.why]), one.vids.find((v) => isNum(v.upside)) || one.vids[0]); });
      const slot = app.querySelector("#why-slot"); if (slot) slot.innerHTML = whyBox(buys);
    });
    if (window.SITE) window.SITE.bindValueSwitch(app);
  }

  async function stockCard(el, r) {
    if (!el) return;
    const d = await load(), s = ((d || {}).securities || {})[r.id];
    if (!s) { el.innerHTML = d.failed ? `<div class="card">${window.PAGECORE.gone("Expert and media coverage", "What YouTube experts and the news said")}</div>` : ""; return; }
    const pv = (s.videos || []).filter((v) => v.tone === "positive"), nv = (s.videos || []).filter((v) => v.tone === "negative");
    const why = pv.length && !AGREE.positive.good.includes((r.scorecard || {}).rating) ? weakReasons(r, pv.find((v) => isNum(v.upside)) || pv[0]) : [];
    const mine = `<b>${esc(rt(s) || "–")}</b>`, up = s.positive && ["Reduce", "Avoid"].includes(rt(s)), dn = s.negative && ["Buy", "Strong Buy"].includes(rt(s)), rg = esc((r.scorecard || {}).rating);
    el.innerHTML = `<div class="card"><h2>${L(`Expert and media coverage (last ${d.recent_days || 30} days)`, `What YouTube experts and the news said (last ${d.recent_days || 30} days)`)}</h2>
      <ul class="small">${(s.videos || []).map((v) => `<li>${toneTag(v.tone)} ${srcIcon(v)} <b>${esc(v.channel)}</b>, ${esc(window.METRICS.day(v.published))}: ${vlink(v)}${isNum(v.upside) ? ` <span class="muted">(${L("stated value", "the value they give is")} ${pct(v.upside, 0, true)} ${vsPrice(v)})</span>` : ""}${exactQuote(v)}${condLine(v, s)}</li>`).join("")}</ul>
      <p class="small muted">${L(`Verbatim wording from each video's title or description and each article's headline or summary; tone classified by fixed keyword rules. This site rates ${esc(r.symbol)} ${mine}${up ? ": expert tone is more positive than the site's metrics, so review both before deciding" : dn ? ": expert tone is more negative than the site's metrics, so review both before deciding" : ""}.`,
        `Exact words from each video's title or description and each article's headline or summary; the tone is read by fixed word rules. This site rates ${esc(r.symbol)} ${mine}${up ? ": the experts sound more positive than the site's numbers, so look at both before you decide" : dn ? ": the experts sound more negative than the site's numbers, so look at both before you decide" : ""}.`)} <a href="#/experts">All YouTube & news mentions</a>.</p>
      ${why.length ? `<div class="small"><b>${L("Why this site's rating is below the experts' view:", "Why this site's rating is lower than the experts' view:")}</b><ul class="why">${why.map((x) => `<li>${x}</li>`).join("")}</ul>
        <p class="muted">${growthOn() ? L("Even with the Growth-friendly value method, the score", "Even with the Growth-friendly value method, the score") : L("With the default Cautious value method, valuation is conservative (a recent profit jump receives half weight and growth fades to about 3% a year; the Growth-friendly method at the top of this page suits high-growth companies better). The score", "With the default Cautious value method the site values companies carefully (a recent jump in profit counts only half, and growth slows to about 3% a year; the Growth-friendly method at the top of this page is kinder to fast growers). The score")}
          ${L("rewards positive momentum and low volatility, so high-growth stocks that have recently declined often fall into “Reduce” (score 30–45), meaning “hold an underweight position”, not “sell everything”.", "gives points for a rising trend and calm prices, so fast growers that have just fallen often land in \"Reduce\" (score 30–45). That means \"hold less than a normal share\", not \"sell everything\".")} <a href="#/experts">More on this</a>.</p></div>` : ""}
      ${nv.length && AGREE.negative.bad.includes((r.scorecard || {}).rating) ? `<p class="small"><b>${L(`Why this site nevertheless rates it ${rg}:`, `Why this site still rates it ${rg}:`)}</b> ${L("strengths", "strong points")} ${strongReasons(r).join(", ") || "–"}. ${L("The expert may be anticipating a risk that is not yet visible in the data.", "The expert may see a risk that the numbers don't show yet.")}</p>` : ""}</div>`;
  }

  // a short list for the home page: the latest buy and sell calls, with this site's rating next to each
  async function homeCard(el) {
    if (!el) return;
    const d = await load();
    const buys = d && d.securities ? callsOf(d, "positive") : [], sells = d && d.securities ? callsOf(d, "negative") : [];
    if (!buys.length && !sells.length) { el.innerHTML = d.failed ? `<div class="card">${window.PAGECORE.gone("Expert and media coverage", "What YouTube experts and the news said")}</div>` : ""; return; }
    const row = ({ id, s, vids }, tone) => `<article class="item"><div class="item-h"><span>${tone === "positive" ? "👍" : "👎"} ${stockLink(id, s)}</span>${siteSays(s)}</div>
      <div class="small muted">${srcIcon(vids[0])} ${esc(vids[0].channel)}${vids.length > 1 ? ` +${vids.length - 1}` : ""}, ${esc(window.METRICS.day(vids[0].published))}${rt(s) && AGREE[tone] ? ` · ${agreeTag(tone, rt(s))}` : ""}</div></article>`;
    const top = [...buys.slice(0, 5).map((x) => row(x, "positive")), ...sells.slice(0, 2).map((x) => row(x, "negative"))];
    const nb = `${buys.length} buy call${buys.length === 1 ? "" : "s"}`, ns = `${sells.length} sell call${sells.length === 1 ? "" : "s"}`;
    el.innerHTML = `<div class="card"><h2>📺📰 ${L(`Expert and media calls (last ${d.recent_days || 30} days)`, `What YouTube experts and the news recommend (last ${d.recent_days || 30} days)`)}</h2>
      <div class="lim">${top.join("")}</div>
      <p class="small muted">${nb} and ${ns} from professional YouTube channels and newsrooms. <a href="#/experts">${L("All calls verbatim, and why this site often rates the picks lower →", "See every call in their exact words, and why this site often rates the experts' picks lower →")}</a></p></div>`;
  }

  window.EXPERTS = { page, stockCard, homeCard, load, vlink, exactQuote, srcIcon, recordTable };
})();
