/* Quick trades: a ranking for holding a day to a week, built from each security's short-term numbers (the same
   numbers as the Short-term outlook table on its own page). Honest by design: it shows how often the expected gain
   is smaller than the trading cost, and how close to a coin flip short-term direction was in the site's own tests. */
(function () {
  "use strict";
  let DATA = null;
  const state = { h: "1", m: "ALL", t: "ALL", li: false, pos: true, sort: "exp", n: 50 };
  const SORTS = {
    exp: ["Best expected result after costs", (r, H) => r.h[H][0]],
    ratio: ["Best for the risk (expected ÷ typical move)", (r, H) => r.h[H][0] / r.h[H][2]],
    gain: ["Highest chance of a gain after costs", (r, H) => (r.h[H][1] == null ? -1 : r.h[H][1])],
    cost: ["Cheapest to buy and sell", (r) => -(r.rc == null ? 1 : r.rc)],
    calm: ["Calmest (smallest typical move)", (r, H) => -r.h[H][2]],
  };

  async function load() {
    if (DATA) return DATA;
    try { const r = await fetch("data/quick.json", { cache: "no-cache" }); DATA = r.ok ? await r.json() : null; } catch (e) { DATA = null; }
    return DATA;
  }

  function accuracyText(d, H) {
    const S = window.SITE, acc = d.accuracy || {};
    const part = (m, name) => {
      const a = (acc[m] || {})[H];
      if (!a) return "";
      const dir = S.isNum(a.direction) ? `picked correctly whether a security would beat or lag the average one <b>${S.pct(a.direction, 1)}</b> of the time`
        : "had no tested view";
      const w = S.isNum(a.weight) && a.weight > 0 ? `the forecasts lean on it ${S.pct(a.weight, 0)}` : "the forecasts don't use it (it couldn't prove itself), so they rest on the normal market return";
      return `<li><b>${name}:</b> ${dir}; ${w}.</li>`;
    };
    return part("US", "United States") + part("HK", "Hong Kong");
  }

  function render(app, d) {
    const S = window.SITE, H = state.h, label = d.horizons[H];
    let rows = d.rows.filter((r) => r.h[H] && r.st <= 5 && (state.m === "ALL" || r.m === state.m) &&
      (state.t === "ALL" || (state.t === "ETF") === (r.t === "ETF")) && (state.li || !r.li));
    const total = rows.length, positive = rows.filter((r) => r.h[H][0] > 0).length;
    if (state.pos) rows = rows.filter((r) => r.h[H][0] > 0);
    const key = SORTS[state.sort][1];
    rows.sort((a, b) => key(b, H) - key(a, H));
    // ranking by the average result favours the bumpiest stocks: say so when it happens
    const med = (xs) => { const v = xs.filter(S.isNum).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : NaN; };
    const topSig = med(rows.slice(0, 20).map((r) => r.h[H][2])), allSig = med(d.rows.filter((r) => r.h[H] && (state.li || !r.li)).map((r) => r.h[H][2]));
    const bumpy = state.sort === "exp" && rows.length >= 20 && topSig > 1.5 * allSig
      ? `<p class="small"><b>Note:</b> the top of this list is mostly very bumpy securities. The top 20 typically move about ±${S.pct(topSig, 1)} over this period, ${(topSig / allSig).toFixed(1)}× as much as the typical security (±${S.pct(allSig, 1)}). Bigger swings lift the average result, but they also make the losses bigger and the result less certain. To weigh both, sort by “Best for the risk”.</p>` : "";
    const tab = (attr, v, txt, on) => `<button data-${attr}="${v}" class="${on ? "on" : ""}">${txt}</button>`;
    const tag = (r) => (r.t === "ETF" ? ' <span class="tag">ETF</span>' : "") +
      (r.li ? ` <span class="tag warn">${S.isNum(r.lv) ? (r.lv > 0 ? r.lv + "× daily" : "−" + Math.abs(r.lv) + "× daily") : "leveraged"}</span>` : "") +
      (r.cc ? ' <span class="tag warn">covered call</span>' : "");
    const edge = (e, s) => e > 0 ? `1/${Math.max(1, Math.round(s / e)).toLocaleString()}` : "–";
    app.innerHTML = `
      <div class="card plain"><h2>Quick trades: a ranking for holding a day to a week</h2>
        <p>For every stock and ETF, the site works out what usually happens if you buy now and sell after the next trading day, 3 trading days or a week:
        the <b>expected result after trading costs</b>, the <b>chance of a gain</b> and how much the price <b>typically moves</b>. These are the same numbers as the
        “Short-term outlook” table on each stock's page.</p>
        <div class="notice small" style="margin:10px 0 0"><b>Read this first.</b> Over a day or a week, prices move mostly at random. In tests on ${esc2(((d.accuracy.US || {})[H] || {}).years || "recent years")} the site's short-term model:
          <ul style="margin:6px 0">${accuracyText(d, H)}</ul>
          50% would be a coin flip. Trading costs, on the other hand, are certain. So treat this list as “where the odds are least bad”, not as tips, never borrow
          for it, and check each stock's page (its leverage check and its 1-in-20 loss) before you trade.</div></div>
      <div class="card">
        <div class="tabs">${tab("h", "1", "Next trading day", H === "1")}${tab("h", "3", "3 trading days", H === "3")}${tab("h", "5", "1 week", H === "5")}</div>
        <div class="tabs">${tab("m", "ALL", "All markets", state.m === "ALL")}${tab("m", "US", "United States", state.m === "US")}${tab("m", "HK", "Hong Kong", state.m === "HK")}</div>
        <div class="tabs">${tab("t", "ALL", "Stocks and ETFs", state.t === "ALL")}${tab("t", "S", "Stocks", state.t === "S")}${tab("t", "ETF", "ETFs", state.t === "ETF")}</div>
        <div class="controls">
          <label>Sort by<select id="qsort">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}" ${k === state.sort ? "selected" : ""}>${v[0]}</option>`).join("")}</select></label>
          <label class="check"><span><input type="checkbox" id="qpos" ${state.pos ? "checked" : ""}> Only show an expected gain after costs</span></label>
          <label class="check"><span><input type="checkbox" id="qli" ${state.li ? "checked" : ""}> Include leveraged and inverse ETFs</span></label>
        </div>
        <p class="small"><b>${positive.toLocaleString()}</b> of ${total.toLocaleString()} securities have an expected gain after costs for “${esc2(label)}”.
          ${state.li ? ' <span class="neg">Leveraged and inverse ETFs move 2–3× as much and reset every day: built for single-day trades, and losses add up fast.</span>' : ""}</p>
        ${bumpy}
        <div style="overflow:auto"><table class="qtable">
          <thead><tr><th class="num">#</th><th>Name</th><th class="opt">Market</th><th class="num opt">Price</th><th class="opt">Rating</th>
            <th class="num">Expected after costs</th><th class="num opt">On 10,000</th><th class="num">Chance of a gain</th>
            <th class="num">Typical move (±)</th><th class="num opt">Edge vs noise</th><th class="num">1-in-20 loss</th><th class="num opt">Cost to buy and sell</th></tr></thead>
          <tbody>${rows.slice(0, state.n).map((r, i) => {
            const [e, g, s, v, res] = r.h[H];
            return `<tr class="click" data-id="${S.esc(r.id)}"><td class="num muted">${i + 1}</td>
              <td><b>${S.esc(r.s)}</b>${tag(r)} <span class="muted">${S.esc(r.n)}</span>${res ? ' <span title="A results announcement is expected in this period: extra risk">📅</span>' : ""}</td>
              <td class="opt">${S.esc(r.m)}</td><td class="num opt">${S.money(r.p, r.c)}</td><td class="opt">${S.badge(S.growthOn() && r.rt2 ? r.rt2 : r.rt)}</td>
              <td class="num ${S.cls(e)}"><b>${S.pct(e, 2, true)}</b></td><td class="num opt ${S.cls(e)}" title="${S.esc(r.c)}">${e > 0 ? "+" : ""}${S.num(10000 * e, 2)}</td>
              <td class="num">${S.pct(g, 0)}</td><td class="num">±${S.pct(s, 1)}</td><td class="num opt">${edge(e, s)}</td>
              <td class="num neg">${S.pct(v, 1)}</td><td class="num opt">${S.pct(r.rc, 2)}</td></tr>`;
          }).join("") || `<tr><td colspan="12" class="muted">Nothing matches these filters.</td></tr>`}</tbody>
        </table></div>
        ${rows.length > state.n ? `<p><button id="qmore" class="more">Show ${Math.min(50, rows.length - state.n)} more (${(rows.length - state.n).toLocaleString()} left)</button></p>` : ""}
        <p class="small muted phone-only">On a phone some columns are hidden; turn the phone sideways or use a computer to see them all.</p>
        <details class="small"><summary><b>What the columns mean</b></summary><ul>
          <li><b>Expected after costs:</b> the average result of buying now and selling at the end of the period, after the price gap and fees (and Hong Kong stamp duty on shares). <b>On 10,000</b> is the same in money, in the stock's own currency: USD for US, HKD for Hong Kong.</li>
          <li><b>Chance of a gain:</b> how often that trade ends with more money than it started, after costs. It can be under 50% even when the expected result is positive: slightly more than half of such trades end a little down, and a few bigger gains lift the average.</li>
          <li><b>Typical move:</b> how far the price usually swings up or down over the period.</li>
          <li><b>Edge vs noise:</b> the expected gain as a share of the typical move. “1/40” means the random swing is about 40 times bigger than the expected gain.</li>
          <li><b>1-in-20 loss:</b> a bad case: about 1 trade in 20 loses this much or more.</li>
          <li><b>Cost to buy and sell:</b> the estimated price gap plus fees for one round trip. 📅 = a results announcement is expected during the period.</li>
        </ul></details>
        <p class="muted small">Not investment advice. The ranking changes every night. How accurate each holding period has been: <a href="#/track">Track record</a>.</p>
      </div>`;
    app.querySelectorAll("[data-h]").forEach((b) => b.onclick = () => { state.h = b.dataset.h; state.n = 50; render(app, d); });
    app.querySelectorAll("[data-m]").forEach((b) => b.onclick = () => { state.m = b.dataset.m; state.n = 50; render(app, d); });
    app.querySelectorAll("[data-t]").forEach((b) => b.onclick = () => { state.t = b.dataset.t; state.n = 50; render(app, d); });
    document.getElementById("qsort").onchange = (ev) => { state.sort = ev.target.value; render(app, d); };
    document.getElementById("qpos").onchange = (ev) => { state.pos = ev.target.checked; state.n = 50; render(app, d); };
    document.getElementById("qli").onchange = (ev) => { state.li = ev.target.checked; state.n = 50; render(app, d); };
    const more = document.getElementById("qmore");
    if (more) more.onclick = () => { state.n += 50; render(app, d); };
    app.querySelectorAll("tr[data-id]").forEach((tr) => tr.onclick = () => { location.hash = "#/stock/" + encodeURIComponent(tr.dataset.id); });
  }
  function esc2(s) { return window.SITE.esc(s); }

  async function page(app) {
    const d = await load();
    if (!d || !Array.isArray(d.rows) || !d.rows.length) {
      app.innerHTML = `<div class="card"><h2>Quick trades</h2><p class="muted">The quick-trade ranking appears after the next nightly update.</p></div>`;
      return;
    }
    render(app, d);
  }

  window.QUICK = { page };
})();
