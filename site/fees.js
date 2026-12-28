/* Trading costs the reader can change, used by every card that shows a result "after costs" (Short-term outlook,
   Price simulator, When to sell, the quick-trade score): position size, minimum commission per order, brokerage
   rate, and exchange / regulatory fees with stamp duty. The defaults are the site's published assumptions
   (engine/equations/microstructure.py), so with them every number equals the nightly run's. One setting per market,
   saved in this browser only. The math is pure and tested (module.exports); the controls need a page. */
(function (root) {
  "use strict";
  const isNum = (x) => typeof x === "number" && isFinite(x);
  const M = (typeof module !== "undefined" && module.exports) ? require("./metrics.js") : root.METRICS;

  // per side, as a share of the trade value. Hong Kong: stamp duty 0.10% (not on ETFs and REITs), SFC levy
  // 0.0027%, AFRC levy 0.00015%, HKEX trading fee 0.00565%, CCASS settlement 0.0042% (since June 2025); brokerage 0.03%.
  // US: no commission at most online brokers; SEC fee on sales, $20.60 per million since April 4, 2026: 0.00103% per side on average.
  const HK_STAMP = 0.001, HK_LEVIES = 0.000027 + 0.0000015 + 0.0000565 + 0.000042;
  const BASE = { HK: { position: 10000, minComm: 0, brokerage: 0.0003 }, US: { position: 1000, minComm: 0, brokerage: 0 } };
  const exchangeDefault = (r) => (r.market === "HK" ? (stamped(r) ? HK_STAMP : 0) + HK_LEVIES : 0.0000103);
  const stamped = (r) => r.market === "HK" && ((r.short_term || {}).stamp_duty !== false) && !r.is_etf;
  const kindKey = (r) => (r.market === "HK" ? (stamped(r) ? "exchange_stamp" : "exchange_nostamp") : "exchange");
  // the highest and lowest values that make sense; anything else is refused with a message (and ignored if an older visit saved it)
  const LIMIT = { position: () => [1, 1e9], minComm: (r) => [0, r.market === "HK" ? 5000 : 500], brokerage: () => [0, 0.05], exchange: () => [0, 0.05] };
  const fits = (r, k, v) => { const [a, b] = LIMIT[k](r); return isNum(v) && v >= a && v <= b; };
  const KEY = (m) => "fees:" + m;
  let store = null;                                   // the browser's localStorage, or a plain object in tests
  function storage() {
    if (store) return store;
    try { if (typeof localStorage !== "undefined") { localStorage.getItem("x"); store = localStorage; return store; } } catch (e) { /* private mode */ }
    const mem = {};
    store = { getItem: (k) => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: (k) => { delete mem[k]; } };
    return store;
  }
  const useStorage = (s) => { store = s; };

  function defaults(r) {
    const b = BASE[r.market] || BASE.US;
    return { position: b.position, minComm: b.minComm, brokerage: b.brokerage, exchange: exchangeDefault(r) };
  }
  // the reader's settings for this security's market (exchange fees per kind: with or without stamp duty)
  function get(r) {
    const d = defaults(r);
    let saved = {};
    try { saved = JSON.parse(storage().getItem(KEY(r.market)) || "{}") || {}; } catch (e) { saved = {}; }
    const pick = (k, sk) => (fits(r, k, saved[sk || k]) ? saved[sk || k] : d[k]);
    return { position: pick("position"), minComm: pick("minComm"), brokerage: pick("brokerage"), exchange: pick("exchange", kindKey(r)) };
  }
  function set(r, s) {
    let saved = {};
    try { saved = JSON.parse(storage().getItem(KEY(r.market)) || "{}") || {}; } catch (e) { saved = {}; }
    for (const k of ["position", "minComm", "brokerage"]) if (fits(r, k, s[k])) saved[k] = s[k];
    if (fits(r, "exchange", s.exchange)) saved[kindKey(r)] = s.exchange;
    storage().setItem(KEY(r.market), JSON.stringify(saved));
  }
  function reset(r) { storage().removeItem(KEY(r.market)); }
  function isDefault(r, s) {
    const d = defaults(r), x = s || get(r);
    return ["minComm", "brokerage", "exchange"].every((k) => Math.abs(x[k] - d[k]) < 1e-12);
  }
  const spreadOf = (r) => { const sp = (r.short_term || {}).spread; return isNum(sp) && sp >= 0 ? sp : (r.market === "HK" ? 0.001 : 0.0005); };

  // one round trip (buy `value` worth, sell again at about the same price): half the spread each way, brokerage (at
  // least the minimum per order) each way, exchange fees and duty each way. In money and as a share of the value.
  function roundTrip(r, s, value) {
    const x = s || get(r), v = isNum(value) && value > 0 ? value : x.position;
    const sp = spreadOf(r) * v, brok = Math.max(x.minComm, x.brokerage * v), ex = x.exchange * v;
    const money = sp + 2 * brok + 2 * ex;
    return { value: v, money, pct: v > 0 ? money / v : null, spread: sp, brokerage: 2 * brok, exchange: 2 * ex,
             minBinds: x.minComm > x.brokerage * v };
  }

  // what a position actually buys (whole board lots in Hong Kong), and the lowest price you can sell at without
  // losing money after every cost: the exact break-even, then rounded up to a price the market trades at
  function breakeven(r, s, S0) {
    const x = s || get(r), p0 = isNum(S0) ? S0 : r.price, lot = r.board_lot > 1 ? r.board_lot : 1;
    const ask = p0 * (1 + spreadOf(r) / 2);                       // buying at the offer, about half a spread above
    const shares = Math.floor(x.position / (ask * lot) + 1e-9) * lot;
    if (!(shares > 0)) return { shares: 0, lot, lotValue: ask * lot };
    const buy = shares * ask, outlay = buy + Math.max(x.minComm, x.brokerage * buy) + x.exchange * buy;
    // selling at X brings shares·X·(1 − exchange) − max(min commission, brokerage·shares·X)
    let X = outlay / (shares * (1 - x.exchange - x.brokerage));
    if (x.brokerage * shares * X < x.minComm) X = (outlay + x.minComm) / (shares * (1 - x.exchange));
    const P = M.roundToStep(r, X, +1);
    return { shares, lot, buy, outlay, ask, exact: X, price: P, gain: P / p0 - 1, gainExact: X / p0 - 1,
             cost: roundTrip(r, x, buy) };
  }

  // probability that the return is at or below z, from a quantile function (probabilities G, values V)
  function cdfAt(G, V, z) {
    if (!G || !V || !G.length || G.length !== V.length) return null;
    if (z <= V[0]) return G[0] * (z < V[0] ? 0.5 : 1);
    if (z >= V[V.length - 1]) return G[G.length - 1];
    for (let i = 1; i < V.length; i++) if (z < V[i]) return G[i - 1] + (G[i] - G[i - 1]) * (V[i] - V[i - 1] > 0 ? (z - V[i - 1]) / (V[i] - V[i - 1]) : 0);
    return G[G.length - 1];
  }
  const ncdf = (z) => { const t = 1 / (1 + 0.2316419 * Math.abs(z)), d = 0.3989423 * Math.exp(-z * z / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))); return z > 0 ? 1 - p : p; };

  // expected return and chance of a gain after the reader's costs for one period ("1" ... "21", or "252" for a year).
  // The model's own figures move by exactly the change in costs: the expected return by the difference, the chance
  // by the share of outcomes between the two cost levels (read off the period's return distribution).
  // the money a position really puts to work: whole board lots at the offer (one lot when the position is smaller)
  function tradeValue(r, x, S0) {
    const be = breakeven(r, x, S0);
    return be.shares ? be.buy : be.lotValue;
  }
  function afterCosts(r, h, s) {
    const st = r.short_term || {}, fc = r.forecast || {}, x = s || get(r);
    const c = roundTrip(r, x, tradeValue(r, x)).pct;
    if (h === "252" || h === "year") {
      const c0 = isNum(fc.round_trip_cost) ? fc.round_trip_cost : st.round_trip_cost;
      const q = fc.price_quantiles || {}, ks = Object.keys(q).map(Number).filter(isNum).sort((a, b) => a - b);
      const G = ks, V = ks.map((k) => q[String(k)] / r.price - 1);
      const base = fc.prob_net_gain, F = (z) => cdfAt(G, V, z);
      const shift = isNum(c0) && F(c0) != null && F(c) != null ? F(c0) - F(c) : 0;
      return { cost: c, net: isNum(fc.expected_total_return) ? fc.expected_total_return - c : null,
               pGain: isNum(base) ? Math.min(1, Math.max(0, base + shift)) : null };
    }
    const hz = (st.horizons || {})[h];
    if (!hz) return { cost: c, net: null, pGain: null };
    const c0 = st.round_trip_cost, base = hz.prob_net_gain;
    let shift = 0;
    const lev = (hz.lev || {}).end;
    if (isNum(c0) && Math.abs(c - c0) > 1e-12) {
      const F = lev && st.lev_grid ? (z) => cdfAt(st.lev_grid, lev, z) : null;
      if (F && F(c0) != null && F(c) != null) shift = F(c0) - F(c);
      else if (isNum(hz.sigma) && hz.sigma > 0) shift = ncdf((c0 - (hz.expected_gross || 0)) / hz.sigma) - ncdf((c - (hz.expected_gross || 0)) / hz.sigma);
    }
    return { cost: c, net: isNum(hz.expected_gross) ? hz.expected_gross - c : null,
             pGain: isNum(base) ? Math.min(1, Math.max(0, base + shift)) : null };
  }

  // ------------------------------------------------------------------ controls (on a page)
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const p2 = (x, d) => (isNum(x) ? +(x * 100).toFixed(d) : "");
  function controls(r, opt) {
    const L = window.L, x = get(r), c = r.currency || "", o = opt || {}, hk = r.market === "HK";
    return `<div class="fees" data-fees>
      <div class="controls fee-in">
        ${o.position === false ? "" : `<label${L.attr("title", `Notional of the purchase, in ${c}`, `How much you would buy, in ${c}`)}>${L(`Position size (${esc(c)})`, `How much you buy (${esc(c)})`)}<input data-f="position" type="number" min="0" step="${hk ? 1000 : 100}" value="${x.position}"></label>`}
        <label${L.attr("title", "Minimum commission per order (one purchase or one sale)", "The least your broker charges for one order (one buy or one sell)")}>${L(`Minimum commission per order (${esc(c)})`, `Smallest broker fee per order (${esc(c)})`)}<input data-f="minComm" type="number" min="0" step="1" value="${x.minComm}"></label>
        <label${L.attr("title", "Brokerage commission rate, per order", "Your broker's fee as a % of the amount, for each order")}>${L("Brokerage (% per order)", "Broker's fee (% per order)")}<input data-f="brokerage" type="number" min="0" step="0.01" value="${p2(x.brokerage, 4)}"></label>
        <label${L.attr("title", hk ? "Stamp duty 0.10% (not on ETFs and REITs), SFC and AFRC levies, HKEX trading fee and settlement fee, per order" : "SEC fee on sales and exchange fees, per order (average of a purchase and a sale)", hk ? "Taxes and exchange fees for each order: stamp duty 0.10% (not on ETFs and REITs), the SFC and AFRC levies, HKEX's trading fee and settlement" : "The US regulator's fee on sales and the exchanges' fees, per order (average of a buy and a sell)")}>${L(`Exchange fees${hk ? " &amp; stamp duty" : ""} (% per order)`, `Exchange fees${hk ? " &amp; stamp duty" : ""} (% per order)`)}<input data-f="exchange" type="number" min="0" step="0.001" value="${p2(x.exchange, 5)}"></label>
        <button class="linkish" data-f-reset type="button">${L("Reset costs", "Reset costs")}</button>
      </div>
      <div class="small fee-sum"></div></div>`;
  }
  // from: which price it starts from, SIMPLE.priceNow() or SIMPLE.lastClose()
  function summary(r, from) {
    const S0 = from ? from.price : null, [wa, wb] = from ? [`above the ${from.live ? "current price" : "last close"}, `, from.live ? "above the price now, " : "above the last closing price, "] : ["above the current ", "above the price of "];
    const L = window.L, x = get(r), c = r.currency || "", rt = roundTrip(r, x), be = breakeven(r, x, S0);
    const money = (v, d = 2) => (isNum(v) ? c + " " + v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
    if (!be.shares) { const lot = `${be.lot === 1 ? "1 share" : be.lot.toLocaleString() + " shares"} ≈ ${money(be.lotValue, 0)} at the price sellers ask`;
      return L(`<b>${money(x.position, 0)} is below one board lot</b> (${lot}), so no shares can be bought.`, `<b>${money(x.position, 0)} is less than one board lot</b> (${lot}), so it can't buy any shares.`); }
    const n = be.shares.toLocaleString(), lots = be.lot > 1 ? ` (${be.shares / be.lot} board lot${be.shares / be.lot === 1 ? "" : "s"})` : "", rc = M.pct(be.cost.pct, 2), dut = r.market === "HK" && stamped(r);
    const px = M.price(r, be.price), g = M.pct(be.gain, 2), now = M.price(r, S0 == null ? r.price : S0, { snap: true });
    return L(`Purchases <b>${n} share${be.shares === 1 ? "" : "s"}</b>${lots} for about ${money(be.buy, 0)} at the offer (half the spread above the last price). Round-trip cost <b>${rc}</b> (${money(be.cost.money)}: spread ${money(be.cost.spread)}, brokerage ${money(be.cost.brokerage)}${be.cost.minBinds ? " (minimum commission binding)" : ""}, fees${dut ? " and stamp duty" : ""} ${money(be.cost.exchange)}). <b>Break-even selling price ${px}</b>: the bid must reach it or higher for a net gain, <b>${g}</b> ${wa}${now}.`,
      `Buys <b>${n} share${be.shares === 1 ? "" : "s"}</b>${lots} for about ${money(be.buy, 0)} at the price sellers ask (a little above the last price). Buying and later selling once costs <b>${rc}</b> (${money(be.cost.money)}: price gap ${money(be.cost.spread)}, broker's fee ${money(be.cost.brokerage)}${be.cost.minBinds ? " (the smallest fee applies)" : ""}, fees${dut ? " and stamp duty" : ""} ${money(be.cost.exchange)}). <b>Break-even selling price ${px}</b>: you need to sell at this price or higher (the price a buyer pays you) to make anything, <b>${g}</b> ${wb}${now}.`);
  }
  // wire a block made by controls(); every block on the page follows the same settings
  function bind(el, r, onChange) {
    const box = el && el.querySelector("[data-fees]");
    if (!box) return () => {};
    // one box is read at a time: a value outside the limits stays in its box with a message, and the costs stay as they were
    const read = (e) => {
      const i = e.target, k = i.dataset.f, share = k === "brokerage" || k === "exchange", [lo, hi] = LIMIT[k](r), c = r.currency || "", now = get(r)[k];
      const keep = share ? +(now * 100).toFixed(5) + "%" : `${c} ${now.toLocaleString("en-US")}`, S = root && root.SIMPLE;
      const q = S && S.field ? S.field(i, { min: share ? lo * 100 : lo, max: share ? hi * 100 : hi, unit: share ? "%" : "", keep }) : { ok: isNum(parseFloat(i.value)), v: parseFloat(i.value) };
      if (!q.ok) return;
      set(r, { [k]: share ? q.v / 100 : q.v });
      if (typeof document !== "undefined") document.dispatchEvent(new CustomEvent("fees:change", { detail: { market: r.market } }));
    };
    box.querySelectorAll("[data-f]").forEach((i) => { i.onchange = read; });
    const rb = box.querySelector("[data-f-reset]");
    if (rb) rb.onclick = () => { reset(r); if (typeof document !== "undefined") document.dispatchEvent(new CustomEvent("fees:change", { detail: { market: r.market, reset: true } })); };
    const sync = (e) => {
      if (!document.body.contains(box)) { document.removeEventListener("fees:change", sync); return; }
      if (e && e.detail && e.detail.market !== r.market) return;
      const x = get(r), anew = !!(e && e.detail && e.detail.reset);
      const put = (k, val) => { const i = box.querySelector(`[data-f="${k}"]`); if (i && document.activeElement !== i && (anew || !i.hasAttribute("aria-invalid"))) { i.value = val; if (root.SIMPLE && root.SIMPLE.note) root.SIMPLE.note(i, null); } };
      put("position", x.position); put("minComm", x.minComm); put("brokerage", p2(x.brokerage, 4)); put("exchange", p2(x.exchange, 5));
      if (onChange) onChange(x);
    };
    document.addEventListener("fees:change", sync);
    return () => document.removeEventListener("fees:change", sync);
  }

  const API = { LIMIT, defaults, get, set, reset, isDefault, roundTrip, breakeven, tradeValue, afterCosts, cdfAt, controls, summary, bind, useStorage, stamped };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  if (root) root.FEES = API;
})(typeof window !== "undefined" ? window : null);
