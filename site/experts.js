/* "Expert videos": what well-known professional YouTube channels said recently about the stocks and ETFs on this site,
   compared with the site's own analysis, plus a running record of what happened afterwards. Read nightly from
   YouTube's public video feeds (titles and descriptions only); tone is read by fixed word rules, not by AI. */
(function () {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const pct = (x, d = 1, sign = false) => isNum(x) ? (sign && x > 0 ? "+" : "") + (x * 100).toFixed(d) + "%" : "–";
  const TONE = { positive: ["👍", "sounds positive"], negative: ["👎", "sounds negative"], question: ["❓", "asks a question"], mixed: ["↔️", "mixed"], neutral: ["📰", "news / no call"] };
  const toneTag = (t) => `<span class="tone tone-${esc(t)}" title="${esc((TONE[t] || [])[1] || t)}">${(TONE[t] || ["•"])[0]} ${esc((TONE[t] || [])[1] || t)}</span>`;
  // links are rebuilt from the video id, never taken from the data as-is
  const watch = (url) => { const m = /[?&]v=([\w-]{6,20})$/.exec(String(url || "")); return m ? `https://www.youtube.com/watch?v=${m[1]}` : null; };
  const vlink = (v) => { const u = watch(v.url); return u ? `<a href="${u}" target="_blank" rel="noopener noreferrer">${esc(v.title)}</a>` : esc(v.title); };
  const stockLink = (id, s) => `<a href="#/stock/${encodeURIComponent(id)}"><b>${esc(s.symbol)}</b></a> <span class="muted small">${esc(s.name)}</span>`;
  const RATING_CLASS = { "Strong Buy": "pos", Buy: "pos", Hold: "", Reduce: "neg", Avoid: "neg" };
  let data = null;
  async function load() {
    if (data) return data;
    try { const x = await fetch("data/experts.json", { cache: "no-cache" }); data = x.ok ? await x.json() : {}; } catch (e) { data = {}; }
    return data;
  }

  function listTable(ids, d, empty) {
    if (!ids || !ids.length) return `<p class="small muted">${empty}</p>`;
    return `<div style="overflow:auto"><table class="small"><thead><tr><th>Security</th><th>This site</th><th>Experts (last ${d.recent_days || 30} days)</th><th>Key video</th></tr></thead><tbody>
      ${ids.map((id) => {
        const s = d.securities[id] || {}, v = (s.videos || [])[0] || {};
        return `<tr><td>${stockLink(id, s)}</td><td class="${RATING_CLASS[s.rating] || ""}">${esc(s.rating || "–")} <span class="muted">(${isNum(s.score) ? Math.round(s.score) : "–"}/100)</span></td>
          <td>${s.positive ? `👍 ${s.positive}` : ""} ${s.negative ? `👎 ${s.negative}` : ""} ${s.other ? `<span class="muted">· ${s.other} other</span>` : ""}<div class="muted">${s.n_videos} video${s.n_videos === 1 ? "" : "s"}, ${s.n_channels} channel${s.n_channels === 1 ? "" : "s"}</div></td>
          <td>${esc(v.channel || "")}, ${esc(v.published || "")}: ${vlink(v)}${isNum(v.upside) ? ` <span class="muted">(stated value ${pct(v.upside, 0, true)} vs today's price)</span>` : ""}${v.evidence ? `<div class="muted quote">“${esc(v.evidence)}”</div>` : ""}</td></tr>`;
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

  async function page(app) {
    const d = await load();
    if (!d || !d.channels) { app.innerHTML = `<div class="card"><p class="muted">Expert videos appear after the next nightly update.</p></div>`; return; }
    const L = d.lists || {}, okN = (d.channels || []).filter((c) => c.ok).length;
    app.innerHTML = `<div class="card plain"><h2>Expert videos: what well-known professionals said recently</h2>
        <p>Every night the site reads the public video lists of ${(d.channels || []).length} professional YouTube channels: investment banks, asset managers, an independent research firm, a finance professor, CFA charterholders and major financial newsrooms, including a Hong Kong one in Chinese. It reads each new video's <b>title and description</b> (not the video itself), finds the stocks and ETFs it talks about, notes the tone, compares it with this site's own analysis, and keeps score of what happened to those prices afterwards.</p>
        <details><summary class="small"><b>How the channels were chosen</b></summary><ul class="small">${(d.criteria || []).map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
          <p class="small muted">The list lives in <span class="mono">expert_channels.json</span> in the project; channels can be added or removed there.</p></details>
        <details><summary class="small"><b>Read this before using it</b></summary><ul class="small">
          <li>Most videos are news and interviews, not buy or sell calls. Titles and descriptions often don't say what the speaker recommends, so most mentions show as 📰 news.</li>
          <li>The tone is read by fixed word rules ("buy", "undervalued", "top pick" / "sell", "overvalued", "avoid"; in Chinese 推介, 增持, 值博 / 減持, 看淡, 不宜沾; "not a buy" and 唔好買 count as negative; questions such as 點睇? stay questions), not by AI. It can be wrong: watch the video before acting.</li>
          <li>When a description states a value ("worth $650", "our $250 fair value", 首望40元), it is compared with today's price.</li>
          <li>Not counted: a guest's employer ("— Liz Ann Sonders, Charles Schwab"; the 【嘉賓】 list), a bank's research on another stock (JPMorgan's note on Nvidia, 匯豐料…), a channel's own company, sponsored shows (特約), and ETFs recommended by a guest from the fund house that issues them.</li>
          <li>Even professionals are often wrong about single stocks. That's why the site keeps a record below, and why a stock appears under "worth a closer look" only when the experts <i>and</i> this site's tested numbers agree.</li></ul></details>
        <p class="small muted">Updated ${esc(String(d.generated || "").replace("T", " ").replace("+00:00", " UTC"))}; ${okN} of ${(d.channels || []).length} channels read; ${d.n_archived_mentions || 0} mentions archived since ${esc(d.archive_since || "–")}.</p></div>
      <div class="card"><h2>👍 Worth a closer look: experts sound positive and this site rates it Buy</h2>${listTable(L.agree_positive, d, "None right now: no security that the experts sounded positive about is also rated Buy or Strong Buy by this site's numbers.")}</div>
      <div class="card"><h2>⚠️ Careful: experts sound positive, but this site's numbers say Reduce or Avoid</h2>${listTable(L.experts_positive_model_negative, d, "None right now.")}<p class="small muted">A disagreement is a reason to look deeper, not to follow either side blindly: open the stock page to see which numbers (value, risk, trend, forecast) drive the site's rating.</p></div>
      <div class="card"><h2>Experts sound negative, but this site rates it Buy</h2>${listTable(L.experts_negative_model_positive, d, "None right now.")}</div>
      <div class="card"><h2>Most discussed in the last ${d.recent_days || 30} days</h2>${listTable(L.most_discussed, d, "No mentions yet.")}</div>
      <div class="card"><h2>Track record: what happened after the experts spoke</h2>${recordTable(d.track_record) || `<p class="small muted">Collecting since ${esc(d.archive_since || "today")}. Results appear once mentions are at least a month old, and become meaningful after dozens of them.</p>`}</div>
      ${(d.channels || []).map((c) => `<div class="card"><h3 style="margin-top:0">${esc(c.name)} <span class="tier">${esc(c.kind || "")}</span> <a class="small" href="https://www.youtube.com/channel/${encodeURIComponent(c.id)}" target="_blank" rel="noopener noreferrer">channel ↗</a></h3>
          <p class="small"><b>Who:</b> ${esc(c.who || "")} <b>Why included:</b> ${esc(c.why || "")}</p>
          ${c.ok ? `<ul class="small">${(c.videos || []).slice(0, 6).map((v) => `<li>${esc(v.published)}: ${vlink(v)}${(v.mentions || []).length ? ` → ${(v.mentions || []).map((m) => `<a href="#/stock/${encodeURIComponent(m.id)}">${esc(m.s)}</a> ${(TONE[m.tone] || ["•"])[0]}`).join(", ")}` : ""}</li>`).join("")}</ul>` : `<p class="small muted">Feed not available tonight.</p>`}</div>`).join("")}
      <div class="card small muted">Videos belong to their channels; this page only links to them. Nothing here is personal advice.</div>`;
  }

  async function stockCard(el, r) {
    if (!el) return;
    const d = await load(), s = ((d || {}).securities || {})[r.id];
    if (!s) { el.innerHTML = ""; return; }
    el.innerHTML = `<div class="card"><h2>What professional YouTube channels said (last ${d.recent_days || 30} days)</h2>
      <ul class="small">${(s.videos || []).map((v) => `<li>${toneTag(v.tone)} <b>${esc(v.channel)}</b>, ${esc(v.published)}: ${vlink(v)}${isNum(v.upside) ? ` <span class="muted">(stated value ${pct(v.upside, 0, true)} vs today's price)</span>` : ""}${v.evidence ? `<div class="muted quote">“${esc(v.evidence)}”</div>` : ""}</li>`).join("")}</ul>
      <p class="small muted">Tone read from each video's title and description by fixed word rules, not from the video itself. This site rates ${esc(r.symbol)} <b>${esc(s.rating || "–")}</b>${s.positive && ["Reduce", "Avoid"].includes(s.rating) ? ": the experts sound more positive than the site's numbers, so look at both before deciding" : s.negative && ["Buy", "Strong Buy"].includes(s.rating) ? ": the experts sound more negative than the site's numbers, so look at both before deciding" : ""}. <a href="#/experts">All expert videos</a>.</p></div>`;
  }

  window.EXPERTS = { page, stockCard };
})();
