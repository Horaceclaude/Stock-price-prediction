/* "YouTube & news": what well-known professional YouTube channels and financial newsrooms said recently about the
   stocks and ETFs on this site, in their exact words, compared with the site's own analysis, plus a running record of
   what happened afterwards. Read nightly from public feeds (video titles and descriptions; news headlines and the
   newsroom's own summaries); tone is read by fixed word rules, not by AI. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
  const TONE = { positive: ["👍", "sounds positive"], negative: ["👎", "sounds negative"], question: ["❓", "asks a question"], mixed: ["↔️", "mixed"], neutral: ["💬", "mentioned, no call"] };
  const toneTag = (t) => `<span class="tone tone-${esc(t)}" title="${esc((TONE[t] || [])[1] || t)}">${(TONE[t] || ["•"])[0]} ${esc((TONE[t] || [])[1] || t)}</span>`;
  // video links are rebuilt from the video id; news links must be https on one of the newsroom domains in the feed list
  const watch = (url) => { const m = /[?&]v=([\w-]{6,20})$/.exec(String(url || "")); return m ? `https://www.youtube.com/watch?v=${m[1]}` : null; };
  let NEWS_DOMAINS = [];
  const newsUrl = (url) => {
    try { const u = new URL(String(url || "")); const h = u.hostname.toLowerCase();
      return u.protocol === "https:" && NEWS_DOMAINS.some((d) => h === d || h.endsWith("." + d)) ? u.href : null; } catch (e) { return null; }
  };
  const vlink = (v) => { const u = v.kind === "news" ? newsUrl(v.url) : watch(v.url); return u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(v.title)}</a>` : esc(v.title); };
  const srcIcon = (v) => (v.kind === "news" ? "📰" : "📺");
  // the source's exact words, with the words that made it a call in bold
  function exactQuote(v) {
    if (!v.evidence) return "";
    let q = esc(v.evidence);
    (v.words || []).slice().sort((a, b) => b.length - a.length).forEach((w) => {
      const e = esc(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      q = q.replace(new RegExp(`(^|[^\\w>])(${e})(?![\\w<])`, "i"), "$1<b>$2</b>");
    });
    return `<div class="quote-box"><span class="muted small">Exact words${v.kind === "news" ? " (headline / summary)" : " (title / description)"}:</span> <span class="quote">“${q}”</span></div>`;
  }
  const stockLink = (id, s) => `<a href="#/stock/${encodeURIComponent(id)}"><b>${esc(s.symbol)}</b></a> <span class="muted small">${esc(s.name)}</span>`;
  const RATING_CLASS = { "Strong Buy": "pos", Buy: "pos", Hold: "", Reduce: "neg", Avoid: "neg" };
  let data = null;
  const vsPrice = (v) => (v && v.upside_basis === "today" ? "vs today's price" : "vs the price when it was said");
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
    try { const x = await fetch("data/experts.json", { cache: "no-cache" }); data = x.ok ? await x.json() : {}; } catch (e) { data = {}; }
    NEWS_DOMAINS = [].concat(...(data.channels || []).filter((c) => c.source === "news").map((c) => (c.domains || []).map((x) => String(x).toLowerCase())));
    return data;
  }

  function listTable(ids, d, empty) {
    if (!ids || !ids.length) return `<p class="small muted">${empty}</p>`;
    return `<div style="overflow:auto"><table class="small"><thead><tr><th>Security</th><th>This site</th><th>Experts (last ${d.recent_days || 30} days)</th><th>Key video</th></tr></thead><tbody>
      ${ids.map((id) => {
        const s = d.securities[id] || {}, v = (s.videos || [])[0] || {};
        return `<tr><td>${stockLink(id, s)}</td><td class="${RATING_CLASS[rt(s)] || ""}">${esc(rt(s) || "–")} <span class="muted">(${isNum(scr(s)) ? Math.round(scr(s)) : "–"}/100)</span></td>
          <td>${s.positive ? `👍 ${s.positive}` : ""} ${s.negative ? `👎 ${s.negative}` : ""} ${s.other ? `<span class="muted">· ${s.other} other</span>` : ""}<div class="muted">${s.n_videos} video${s.n_videos === 1 ? "" : "s"}, ${s.n_channels} channel${s.n_channels === 1 ? "" : "s"}</div></td>
          <td>${srcIcon(v)} ${esc(v.channel || "")}, ${esc(v.published || "")}: ${vlink(v)}${isNum(v.upside) ? ` <span class="muted">(stated value ${pct(v.upside, 0, true)} ${vsPrice(v)})</span>` : ""}${exactQuote(v)}</td></tr>`;
      }).join("")}</tbody></table></div>`;
  }

  function recordTable(rec) {
    const chans = Object.keys(rec || {});
    if (!chans.length) return "";
    const cell = (e) => e ? `${pct(e.mean_excess, 1, true)} <span class="muted">(${pct(e.hit_rate, 0)} right, n = ${e.n})</span>` : `<span class="muted">–</span>`;
    chans.sort((a, b) => (a === "All channels" ? -1 : b === "All channels" ? 1 : a.localeCompare(b)));
    return `<div style="overflow:auto"><table class="small"><thead><tr><th>Channel</th><th>After sounding positive: 1 month</th><th>3 months</th><th>After sounding negative: 1 month</th><th>3 months</th></tr></thead><tbody>
      ${chans.map((c) => { const p = rec[c].positive || {}, n = rec[c].negative || {}; return `<tr><td>${c === "All channels" ? "<b>All channels</b>" : esc(c)}</td><td>${cell(p["1m"])}</td><td>${cell(p["3m"])}</td><td>${cell(n["1m"])}</td><td>${cell(n["3m"])}</td></tr>`; }).join("")}
      </tbody></table></div><p class="small muted">Return of the stock minus the market's over the same period, buying at the first close after the video. "Right" = beat the market after sounding positive, or lagged it after sounding negative. A handful of mentions proves nothing; wait for dozens.</p>`;
  }


  // ---------------------------------------------------------------- the experts' calls, and why the site agrees or not
  const sectionOf = (sc, letter) => ((sc && sc.sections) || []).find((x) => x.section.startsWith(letter + "."));
  const critOf = (sec, name) => ((sec && sec.criteria) || []).find((c) => c.criterion === name);
  const share = (sec) => sec && sec.max ? sec.score / sec.max : NaN;
  const gradeOf = (sec) => window.SIMPLE ? window.SIMPLE.grade(share(sec)) : "–";
  const LABEL = { A: "Cheapness", B: "Financial health", C: "Profits & growth", D: "Trend & signals", E: "Low risk", F: "1-year outlook" };

  // why the site's score is low for a stock an expert likes (or high for one an expert dislikes): its weakest sections in plain words
  function weakReasons(r, call) {
    const sc = r.scorecard || {}, fc = r.forecast || {}, fv = r.fair_value || {}, out = [];
    const weak = (sec) => isNum(share(sec)) && share(sec) < 0.35;
    const A = sectionOf(sc, "A"), B = sectionOf(sc, "B"), C = sectionOf(sc, "C"), D = sectionOf(sc, "D"), E = sectionOf(sc, "E"), F = sectionOf(sc, "F");
    const gapBig = call && isNum(call.upside) && isNum(fv.upside) && call.upside - fv.upside > 0.25;
    const typical = isNum(fv.market_median_gap) ? ` (the typical ${r.market === "US" ? "US" : "Hong Kong"} stock: ${pct(Math.exp(fv.market_median_gap) - 1, 0, true)} by the same formulas)` : "";
    if (weak(A) || gapBig) out.push(`<b>Cheapness ${gradeOf(A)}:</b> the site's value formulas put a share ${isNum(fv.upside) ? `about ${pct(Math.abs(fv.upside), 0)} ${fv.upside < 0 ? "below" : "above"} today's price${typical}` : "below today's price"}` +
      (call && isNum(call.upside) ? (call.kind === "news" ? `, while a target reported by ${esc(call.channel)} is ${pct(call.upside, 0, true)} ${vsPrice(call)}.`
        : `, while ${esc(call.channel)} put it ${pct(call.upside, 0, true)} ${vsPrice(call)}.`) : "."));
    if (weak(D)) {
      const mo = critOf(D, "momentum"), ins = critOf(D, "insiders"), bits = [];
      if (mo && isNum(mo.points) && mo.points / mo.max < 0.35) bits.push("the price has lagged other stocks over the past year (recent losers have tended to keep lagging for a while)");
      if (ins && ins.points === 0) bits.push("company insiders have been selling");
      out.push(`<b>Trend ${gradeOf(D)}:</b> ${bits.join("; ") || "weak price trend and market signals"}.`);
    }
    if (weak(E)) out.push(`<b>Low risk ${gradeOf(E)}:</b> it swings about ±${pct((fc.volatility || {}).sigma_1y, 0)} in a typical year (total volatility, 1-year forecast); in a very bad year (1 in 100) the average loss would be about ${pct(fc.es_99, 0)}.`);
    if (weak(F)) out.push(`<b>1-year outlook ${gradeOf(F)}:</b> only a ${pct(fc.prob_beat_cash, 0)} chance of beating a bank deposit over a year (big swings pull most outcomes below the average).`);
    if (weak(C)) out.push(`<b>Profits ${gradeOf(C)}:</b> it earns less on shareholders' money than investors require.`);
    if (weak(B)) out.push(`<b>Financial health ${gradeOf(B)}:</b> several of the health checks fail.`);
    (sc.red_flags || []).forEach((f) => out.push(`<b>Red flag:</b> ${esc(f)}${/Beneish/.test(f) ? " (fast sales growth alone can trigger this test, so it is often a false alarm for fast-growing companies)" : ""}.`));
    return out;
  }
  function strongReasons(r) {
    const sc = r.scorecard || {};
    return ["A", "B", "C", "D", "E", "F"].map((k) => [k, sectionOf(sc, k)]).filter(([, sec]) => isNum(share(sec)) && share(sec) >= 0.65)
      .map(([k, sec]) => `${LABEL[k]} ${gradeOf(sec)}`);
  }
  const AGREE = { positive: { good: ["Strong Buy", "Buy"], bad: ["Reduce", "Avoid"] }, negative: { good: ["Reduce", "Avoid"], bad: ["Strong Buy", "Buy"] } };
  function agreeTag(tone, rating) {
    const a = AGREE[tone];
    if (a.good.includes(rating)) return `<span class="pos"><b>✅ agrees</b></span>`;
    if (a.bad.includes(rating)) return `<span class="neg"><b>⚠️ disagrees</b></span>`;
    return `<span class="muted"><b>➖ in between</b></span>`;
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
    const head = `${agreeTag(tone, rating)}: rated <b>${esc(rating || "–")}</b> (${isNum(score) ? Math.round(score) : "–"}/100).`;
    const disagree = AGREE[tone].bad.includes(rating), between = !disagree && !AGREE[tone].good.includes(rating);
    if (tone === "positive" && (disagree || between)) {
      const w = weakReasons(r, call);
      return `${head}${w.length ? `<ul class="why">${w.map((x) => `<li>${x}</li>`).join("")}</ul>` : ""}`;
    }
    const st = strongReasons(r);
    if (tone === "negative" && disagree) return `${head} The site's strong points: ${esc(st.join(", ") || "none stand out")}. The expert may see a risk the numbers don't yet show.`;
    return `${head}${st.length ? ` Strong points: ${esc(st.join(", "))}.` : ""}`;
  }
  // the topics the sources brought up about this security (counted on the archived exact words; see "Think like a pro")
  const TOPIC = { results: "results", growth: "growth", valuation: "valuation", profitability: "margins", theme: "big themes",
    macro: "economy & rates", competition: "competition", management: "management", capital_return: "dividends & buybacks",
    balance_sheet: "debt", price_action: "price moves", analyst_calls: "analyst ratings", risk: "risks", deals: "deals", sentiment: "mood" };
  function topics(s) {
    const ks = (s.factors || []).filter((k) => TOPIC[k]);
    return ks.length ? `<div class="muted small" style="margin-top:4px">Talked about: ${ks.map((k) => esc(TOPIC[k])).join(" · ")} <a href="#/pro" title="What the pros talk about">ⓘ</a></div>` : "";
  }
  function callTable(list, tone, d) {
    if (!list.length) return `<p class="small muted">None in the last ${d.recent_days || 30} days.</p>`;
    return `<div style="overflow:auto"><table class="small calls"><thead><tr><th>Security</th><th>Who said it, and what</th><th>Does this site agree? Why?</th></tr></thead><tbody>
      ${list.map(({ id, s, vids }) => `<tr><td>${stockLink(id, s)}<div class="muted">${esc(s.market)}</div>${topics(s)}</td>
        <td>${vids.slice(0, 3).map((v) => `<div class="call">${srcIcon(v)} <b>${esc(v.channel)}</b>, ${esc(v.published)}: ${vlink(v)}${isNum(v.upside) ? ` <span class="${v.upside >= 0 ? "pos" : "neg"}">(their value ${pct(v.upside, 0, true)} ${vsPrice(v)})</span>` : ""}${exactQuote(v)}</div>`).join("")}</td>
        <td>${whyCell(tone, V(STOCKS[id]), vids.find((v) => isNum(v.upside)) || vids[0])}</td></tr>`).join("")}</tbody></table></div>`;
  }
  // a plain explanation of why the experts' favourites so often score low here, with tonight's numbers
  function whyBox(buys) {
    const rs = buys.map((b) => V(STOCKS[b.id])).filter(Boolean);
    if (!rs.length) return "";
    const count = {}; rs.forEach((r) => { const k = (r.scorecard || {}).rating || "–"; count[k] = (count[k] || 0) + 1; });
    const order = ["Strong Buy", "Buy", "Hold", "Reduce", "Avoid"].filter((k) => count[k]);
    const avg = {}; ["A", "B", "C", "D", "E", "F"].forEach((k) => { const v = rs.map((r) => share(sectionOf(r.scorecard, k))).filter(isNum); avg[k] = v.length ? v.reduce((a, b) => a + b, 0) / v.length : NaN; });
    const g = (k) => `${LABEL[k]} <b>${window.SIMPLE ? window.SIMPLE.grade(avg[k]) : "–"}</b>`;
    const keys = ["A", "B", "C", "D", "E", "F"].filter((k) => isNum(avg[k])).sort((a, b) => avg[a] - avg[b]);
    const low = keys.filter((k) => avg[k] < 0.5), high = keys.filter((k) => avg[k] >= 0.5);
    const list = (ks) => ks.map(g).join(", ").replace(/, ([^,]*)$/, " and $1");
    const nLow = (count.Reduce || 0) + (count.Avoid || 0);
    const near = rs.filter((r) => (r.scorecard || {}).rating === "Reduce" && (r.scorecard || {}).score >= 40).length;
    let gap = null;
    buys.forEach((b) => { const r = V(STOCKS[b.id]), v = b.vids.find((x) => isNum(x.upside)), fv = r && (r.fair_value || {}).upside;
      if (r && v && isNum(fv) && (!gap || v.upside - fv > gap.diff)) gap = { diff: v.upside - fv, s: b.s, v, fv }; });
    return `<div class="card plain" id="why-reduce"><h2>${nLow * 2 >= rs.length ? "Why are the experts' picks often rated Reduce here?" : "Why does this site sometimes rate the experts' picks lower?"}</h2>
      <p>Of the <b>${rs.length}</b> stocks the experts sounded positive about in the last 30 days, this site rates ${order.map((k) => `<b>${count[k]}</b> ${esc(k)}`).join(", ")}.
      ${low.length ? `On average they score low on ${list(low)}${high.length ? `, and better on ${list(high)}` : ""}. The rating adds up six parts, so weak marks in ${low.length === 1 ? "one of them" : low.length + " of them"} pull the total down even for a good business.` : `On average they score reasonably on all six parts: ${list(high)}.`}</p>
      <ol>
        <li><b>The experts often pick fast-growing companies, and often after a big fall</b> (buying the dip). The site's score gives points for a rising price trend and for calm prices, because on average falling, very bumpy stocks have kept doing worse for a while. Right after a crash both look bad.</li>
        ${growthOn() ? `<li><b>You are using the Growth-friendly value method.</b> It starts from the latest year's operating profit, keeps the recent sales growth for 5 years, lets strong companies keep more of their edge and uses a calmer discount rate, so fast growers get much higher values than with the Cautious method.
          ${gap ? `Biggest gap left tonight is <b>${esc(gap.s.symbol)}</b>: ${esc(gap.v.channel)} put its value ${pct(gap.v.upside, 0, true)} ${vsPrice(gap.v)}; this method says ${pct(gap.fv, 0, true)}.` : ""}
          Analysts still often go further: they forecast more years of fast growth and use lower discount rates. Only the value part of the score (up to 10 of 100 points) depends on the method, so the trend and risk points below still apply.</li>`
        : `<li><b>The site values companies much more cautiously.</b> Its default (“Cautious”) cash-flow formula counts a recent jump in profit only half, assumes growth slows to about 3% a year, lets companies keep only half of their edge over the cost of capital in the long run, and uses a higher discount rate for bumpier shares. For a company whose profits jumped recently, that gives a value well below the price. And at today's interest rates most stocks look expensive by such formulas, which is why the score compares each stock with the typical one.
          ${gap ? `Biggest gap tonight is <b>${esc(gap.s.symbol)}</b>: ${esc(gap.v.channel)} put its value ${pct(gap.v.upside, 0, true)} ${vsPrice(gap.v)}; the site's formulas say ${pct(gap.fv, 0, true)}.` : ""}
          Analysts who publish a fair value (such as Morningstar) usually forecast several years of strong growth, which gives much higher values. <b>For exceptional fast growers the Cautious method is probably too harsh</b>: switch to the <b>Growth-friendly</b> value method above to see the ratings with a value closer to how analysts work.</li>`}
        <li><b>“Reduce” is not “sell everything” and not “it will fall”.</b> It means a score of 30–45: the model would hold less than a normal share, because the price looks high for the risk over the next year.${near ? ` ${near} of these picks ${near === 1 ? "is" : "are"} within 5 points of “Hold” (45).` : ""}</li>
        <li><b>Different questions.</b> The experts judge the business over many years. The site asks whether the next year's odds are good for an ordinary investor at today's price, after risk.</li>
        <li><b>Who is right?</b> Neither side is reliable alone. The track record below compares what happened after every expert call with the market. Give it a few months before trusting either side.</li>
      </ol></div>`;
  }

  async function page(app) {
    const d = await load();
    if (!d || !d.channels) { app.innerHTML = `<div class="card"><p class="muted">YouTube and news mentions appear after the next nightly update.</p></div>`; return; }
    const L = listsFor(d);
    const yt = (d.channels || []).filter((c) => c.source !== "news"), nw = (d.channels || []).filter((c) => c.source === "news");
    const okY = yt.filter((c) => c.ok).length, okN = nw.filter((c) => c.ok).length;
    const hasGrowth = Object.values(d.securities || {}).some((x) => x.rating_growth);
    const buys = callsOf(d, "positive"), sells = callsOf(d, "negative");
    await stockData([...buys, ...sells].map((x) => x.id));
    app.innerHTML = `<div class="card plain"><h2>YouTube & news: what professionals and financial newsrooms say</h2>
        <p>Every night the site reads the public feeds of ${yt.length} professional YouTube channels 📺 (investment banks, asset managers, an independent research firm, a finance professor, CFA charterholders, financial TV) and ${nw.length} financial-news feeds 📰 (${esc([...new Set(nw.map((c) => c.name.replace(/ (Markets|Technology|Companies|Business|Finance|財經)$/, "")))].join(", "))}). It reads each video's <b>title and description</b> and each article's <b>headline and the newsroom's own summary</b>, finds the stocks and ETFs they talk about, and shows their <b>exact words</b> in quotation marks, word for word, with a link to the source. It then compares what they said with this site's own analysis and keeps score of what happened to those prices afterwards.</p>
        <details><summary class="small"><b>How the sources were chosen</b></summary><ul class="small">${(d.criteria || []).concat(d.news_criteria || []).map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
          <p class="small muted">The lists live in <span class="mono">expert_channels.json</span> and <span class="mono">news_feeds.json</span> in the project; sources can be added or removed there.</p></details>
        <details><summary class="small"><b>Read this before using it</b></summary><ul class="small">
          <li>Most videos and articles are news and interviews, not buy or sell calls, so most mentions show as 💬 “mentioned, no call”. The quotes are copied word for word; nothing is paraphrased.</li>
          <li>For news, only the language of analyst calls counts: “upgrades / downgrades”, “overweight / underweight”, “outperform / underperform”, “raises / cuts price target”, “buy / sell rating”, “top pick”, “undervalued / overvalued”. Takeover news (“Microsoft to buy…”), price moves (“shares fall”, “tech stocks outperform”), words such as “bullish”, a company raising its own forecast (“upgrades its full-year forecast”) and credit-rating changes (Moody's, Fitch, S&amp;P) are not calls. The call is usually the bank's, reported by the newsroom: read the exact words to see whose it is.</li>
          <li>The tone is read by fixed word rules ("buy", "undervalued", "top pick" / "sell", "overvalued", "avoid"; in Chinese 推介, 增持, 值博 / 減持, 看淡, 不宜沾; "not a buy" and 唔好買 count as negative; questions such as 點睇? stay questions), not by AI. It can be wrong: watch the video before acting.</li>
          <li>When a description states a value ("worth $650", "our $250 fair value", 首望40元), it is compared with today's price (with the price on the night it was read, for mentions archived before December 11, 2026).</li>
          <li>Not counted: a guest's employer ("— Liz Ann Sonders, Charles Schwab"; the 【嘉賓】 list), a bank's research on another stock (JPMorgan's note on Nvidia, 匯豐料…), a channel's own company, sponsored shows (特約), and ETFs recommended by a guest from the fund house that issues them.</li>
          <li>Even professionals are often wrong about single stocks. That's why the site keeps a record below, and why a stock appears under "worth a closer look" only when the experts <i>and</i> this site's tested numbers agree.</li></ul></details>
        <p class="small muted">Updated ${esc(String(d.generated || "").replace("T", " ").replace("+00:00", " UTC"))}; ${okY} of ${yt.length} YouTube channels and ${okN} of ${nw.length} newsrooms read; ${d.n_archived_mentions || 0} mentions archived since ${esc(d.archive_since || "–")}. What they talk about most, and whether to rely on them: <a href="#/pro">Think like a pro</a>. This page refreshes by itself about four times a day, weekends included; prices and ratings come from the last weekday-night run${d.track_record_from ? ", and the track record is redone each night" : ""}.</p></div>
      <div class="card">${window.SITE ? window.SITE.valueSwitch(hasGrowth) : ""}</div>
      <div class="card" id="recommend"><h2>👍 What the experts recommend buying (last ${d.recent_days || 30} days)</h2>${callTable(buys, "positive", d)}
        <p class="small muted">A “buy call” is a video or article whose exact words sound positive about the stock (the words that decided it are in <b>bold</b>), or that states a value at least 10% above today's price. Read or watch the source before acting: the word rules can misread it.</p></div>
      <div class="card"><h2>👎 What the experts say to avoid or sell (last ${d.recent_days || 30} days)</h2>${callTable(sells, "negative", d)}</div>
      ${whyBox(buys)}
      <div class="card"><h2>👍 Worth a closer look: experts sound positive and this site rates it Buy</h2>${listTable(L.agree_positive, d, "None right now: no security that the experts sounded positive about is also rated Buy or Strong Buy by this site's numbers.")}</div>
      <div class="card"><h2>⚠️ Careful: experts sound positive, but this site's numbers say Reduce or Avoid</h2>${listTable(L.experts_positive_model_negative, d, "None right now.")}<p class="small muted">A disagreement is a reason to look deeper, not to follow either side blindly: open the stock page to see which numbers (value, risk, trend, forecast) drive the site's rating.</p></div>
      <div class="card"><h2>Experts sound negative, but this site rates it Buy</h2>${listTable(L.experts_negative_model_positive, d, "None right now.")}</div>
      <div class="card"><h2>Most discussed in the last ${d.recent_days || 30} days</h2>${listTable(L.most_discussed, d, "No mentions yet.")}</div>
      <div class="card"><h2>Track record: what happened after they spoke</h2>${recordTable(d.track_record) || `<p class="small muted">Collecting since ${esc(d.archive_since || "today")}. Results appear once mentions are at least a month old, and become meaningful after dozens of them.</p>`}</div>
      <div class="card plain"><h2>The sources</h2><p class="small">📺 ${yt.length} YouTube channels and 📰 ${nw.length} newsrooms, with their latest items that name a covered stock or ETF.</p></div>
      ${(d.channels || []).map((c) => `<div class="card"><h3 style="margin-top:0">${c.source === "news" ? "📰" : "📺"} ${esc(c.name)} <span class="tier">${esc(c.kind || "")}</span> ${c.source === "news"
          ? (newsUrl(c.url) ? `<a class="small" href="${esc(newsUrl(c.url))}" target="_blank" rel="noopener noreferrer">site ↗</a>` : "")
          : `<a class="small" href="https://www.youtube.com/channel/${encodeURIComponent(c.id)}" target="_blank" rel="noopener noreferrer">channel ↗</a>`}</h3>
          <p class="small"><b>Who:</b> ${esc(c.who || "")} <b>Why included:</b> ${esc(c.why || "")}</p>
          ${c.ok ? `<ul class="small">${(c.videos || []).slice(0, 6).map((v) => `<li>${esc(v.published)}: ${vlink(Object.assign({ kind: c.source === "news" ? "news" : "video" }, v))}${(v.mentions || []).length ? ` → ${(v.mentions || []).map((m) => `<a href="#/stock/${encodeURIComponent(m.id)}">${esc(m.s)}</a> ${(TONE[m.tone] || ["•"])[0]}`).join(", ")}` : ""}</li>`).join("")}</ul>` : `<p class="small muted">Feed not available tonight.</p>`}</div>`).join("")}
      <div class="card small muted">Videos and articles belong to their publishers; this page quotes a sentence and links to them. Nothing here is personal advice.</div>`;
    if (window.SITE) window.SITE.bindValueSwitch(app);
  }

  async function stockCard(el, r) {
    if (!el) return;
    const d = await load(), s = ((d || {}).securities || {})[r.id];
    if (!s) { el.innerHTML = ""; return; }
    const pv = (s.videos || []).filter((v) => v.tone === "positive"), nv = (s.videos || []).filter((v) => v.tone === "negative");
    const why = pv.length && !AGREE.positive.good.includes((r.scorecard || {}).rating) ? weakReasons(r, pv.find((v) => isNum(v.upside)) || pv[0]) : [];
    el.innerHTML = `<div class="card"><h2>What YouTube experts and the news said (last ${d.recent_days || 30} days)</h2>
      <ul class="small">${(s.videos || []).map((v) => `<li>${toneTag(v.tone)} ${srcIcon(v)} <b>${esc(v.channel)}</b>, ${esc(v.published)}: ${vlink(v)}${isNum(v.upside) ? ` <span class="muted">(stated value ${pct(v.upside, 0, true)} ${vsPrice(v)})</span>` : ""}${exactQuote(v)}</li>`).join("")}</ul>
      <p class="small muted">Exact words from each video's title or description and each article's headline or summary; the tone is read by fixed word rules. This site rates ${esc(r.symbol)} <b>${esc(rt(s) || "–")}</b>${s.positive && ["Reduce", "Avoid"].includes(rt(s)) ? ": the experts sound more positive than the site's numbers, so look at both before deciding" : s.negative && ["Buy", "Strong Buy"].includes(rt(s)) ? ": the experts sound more negative than the site's numbers, so look at both before deciding" : ""}. <a href="#/experts">All YouTube & news mentions</a>.</p>
      ${why.length ? `<div class="small"><b>Why this site's rating is lower than the experts' view:</b><ul class="why">${why.map((x) => `<li>${x}</li>`).join("")}</ul>
        <p class="muted">${growthOn() ? "Even with the Growth-friendly value method, the score" : "With the default Cautious value method the site values companies carefully (a recent jump in profit counts only half and growth slows to about 3% a year; the Growth-friendly method at the top of this page is kinder to fast growers). The score"} gives points for a rising trend and calm prices, so fast growers that have just fallen often land in “Reduce” (score 30–45), which means “hold less than a normal share”, not “sell everything”. <a href="#/experts">More on this</a>.</p></div>` : ""}
      ${nv.length && AGREE.negative.bad.includes((r.scorecard || {}).rating) ? `<p class="small"><b>Why this site still rates it ${esc((r.scorecard || {}).rating)}:</b> strong points ${esc(strongReasons(r).join(", ") || "–")}. The expert may see a risk the numbers don't yet show.</p>` : ""}</div>`;
  }

  // a short list for the home page: the latest buy and sell calls, with this site's rating next to each
  async function homeCard(el) {
    if (!el) return;
    const d = await load();
    const buys = d && d.securities ? callsOf(d, "positive") : [], sells = d && d.securities ? callsOf(d, "negative") : [];
    if (!buys.length && !sells.length) { el.innerHTML = ""; return; }
    const row = ({ id, s, vids }, tone) => `<tr><td>${tone === "positive" ? "👍" : "👎"} ${stockLink(id, s)}</td><td>${srcIcon(vids[0])} ${esc(vids[0].channel)}${vids.length > 1 ? ` <span class="muted">+${vids.length - 1}</span>` : ""}<div class="muted">${esc(vids[0].published)}</div></td>
      <td class="${RATING_CLASS[rt(s)] || ""}">${esc(rt(s) || "–")}</td><td>${rt(s) ? agreeTag(tone, rt(s)) : ""}</td></tr>`;
    const top = [...buys.slice(0, 8).map((x) => row(x, "positive")), ...sells.slice(0, 3).map((x) => row(x, "negative"))];
    el.innerHTML = `<div class="card"><h2>📺📰 What YouTube experts and the news recommend (last ${d.recent_days || 30} days)</h2>
      <div style="overflow:auto"><table class="small"><thead><tr><th>Stock</th><th>Source</th><th>This site</th><th>Agree?</th></tr></thead><tbody>${top.join("")}</tbody></table></div>
      <p class="small muted">${buys.length} buy call${buys.length === 1 ? "" : "s"} and ${sells.length} sell call${sells.length === 1 ? "" : "s"} from professional YouTube channels and newsrooms. <a href="#/experts">See every call in their exact words, and why this site often rates the experts' picks lower →</a></p></div>`;
  }

  window.EXPERTS = { page, stockCard, homeCard, load, vlink, exactQuote, srcIcon };
})();
