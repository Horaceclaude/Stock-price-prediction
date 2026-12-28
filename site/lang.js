/* Two wordings for every text on the site: "Pro" (precise trading and finance terms) and "Plain" (the same meaning in
   everyday words). Both versions are written into the page; CSS (style.css: .lp / .ln) shows the one chosen with the
   Pro | Plain switch at the top of every page. The choice is remembered in this browser (default: Plain). Switching
   never re-draws the page, so nothing the reader typed or opened is lost. Only the wording differs between the two:
   numbers, scores, labels (Buy, Hold, Watch...) and data are the same in both.

   L(pro, plain)           inline text                 L.p / L.li / L.block   paragraph / list item / block
   L.svg(pro, plain)       text inside an SVG          L.attr(name, ...)      an attribute (title, aria-label...)
   L.opt(value, ...)       an <option>                 L.pick(pro, plain)     one string, for the current wording
   L.join(pro, plain)      both in one string, for data files; L.dual(s) shows it */
(function () {
  "use strict";
  const KEY = "wording", SEP = "\u2063";
  const doc = typeof document !== "undefined" ? document : null;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let mode = "plain";
  try { if (typeof localStorage !== "undefined" && localStorage.getItem(KEY) === "pro") mode = "pro"; } catch (e) { /* private browsing */ }
  if (doc && doc.documentElement) doc.documentElement.setAttribute("data-wording", mode);

  const cl = (c, extra) => `class="${c}${extra ? " " + extra : ""}"`;
  const L = (pro, plain) => (pro === plain ? String(pro) : `<span class="lp">${pro}</span><span class="ln">${plain}</span>`);
  L.p = (pro, plain, extra) => `<p ${cl("lp", extra)}>${pro}</p><p ${cl("ln", extra)}>${plain}</p>`;
  L.li = (pro, plain, extra) => `<li ${cl("lp", extra)}>${pro}</li><li ${cl("ln", extra)}>${plain}</li>`;
  L.block = (pro, plain, extra) => `<div ${cl("lp", extra)}>${pro}</div><div ${cl("ln", extra)}>${plain}</div>`;
  L.svg = (pro, plain) => (pro === plain ? String(pro) : `<tspan class="lp">${pro}</tspan><tspan class="ln">${plain}</tspan>`);
  L.pick = (pro, plain) => (mode === "pro" ? pro : plain);
  L.mode = () => mode;

  // light, dark or automatic (the phone's or computer's own setting), and the colors of rising and falling prices: set here,
  // before the page is drawn; style.css does the rest. The price chart, drawn on a canvas, listens to "theme:change"
  const read = (k) => { try { return typeof localStorage !== "undefined" ? localStorage.getItem(k) : null; } catch (e) { return null; } };
  const keep = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { /* private browsing: this visit only */ } };
  const mq = doc && typeof matchMedia === "function" ? matchMedia("(prefers-color-scheme: dark)") : null;
  let theme = ["light", "dark"].includes(read("theme")) ? read("theme") : "auto", redUp = read("redUp") === "1";
  L.theme = () => theme;
  L.redUp = () => redUp;
  function colors(tell) {
    if (!doc || !doc.documentElement) return;
    doc.documentElement.setAttribute("data-theme", theme === "auto" ? (mq && mq.matches ? "dark" : "light") : theme);
    doc.documentElement.setAttribute("data-updown", redUp ? "red" : "green");
    if (tell) doc.dispatchEvent(new CustomEvent("theme:change"));
  }
  L.setTheme = (t) => { theme = t === "light" || t === "dark" ? t : "auto"; keep("theme", theme === "auto" ? null : theme); colors(true); };
  L.setRedUp = (on) => { redUp = !!on; keep("redUp", redUp ? "1" : null); colors(true); };
  colors(false);
  if (mq && mq.addEventListener) mq.addEventListener("change", () => colors(true));

  // attributes and option texts can't hold both versions side by side, so both are kept as data and swapped on a switch
  const ATTRS = ["title", "aria-label", "placeholder"];
  L.attr = (name, pro, plain) => ` ${name}="${esc(L.pick(pro, plain))}" data-lp-${name}="${esc(pro)}" data-ln-${name}="${esc(plain)}"`;
  L.opt = (value, pro, plain, selected, disabled) => `<option value="${esc(value)}"${selected ? " selected" : ""}${disabled ? " disabled" : ""} data-lp-text="${esc(pro)}" data-ln-text="${esc(plain)}">${esc(L.pick(pro, plain))}</option>`;
  // text whose wording is set once by a script (not inside a template)
  L.text = (el, pro, plain) => { if (el) el.innerHTML = L(esc(pro), esc(plain)); };

  // both versions in one string, for texts written into data files
  L.join = (pro, plain) => (plain == null || plain === pro ? String(pro) : pro + SEP + plain);
  L.split = (s) => { const t = String(s == null ? "" : s), i = t.indexOf(SEP); return i < 0 ? [t, t] : [t.slice(0, i), t.slice(i + SEP.length)]; };
  L.dual = (s, f) => { const [a, b] = L.split(s), g = f || esc; return a === b ? g(a) : L(g(a), g(b)); };
  L.esc = esc;

  const SEL = ATTRS.map((a) => `[data-lp-${a}]`).concat("[data-lp-text]").join(",");
  function applyAttrs(scope) {
    const pre = mode === "pro" ? "data-lp-" : "data-ln-";
    const els = [...scope.querySelectorAll(SEL)];
    if (scope.matches && scope.matches(SEL)) els.push(scope);
    els.forEach((el) => {
      for (const a of ATTRS) if (el.hasAttribute("data-lp-" + a)) { const v = el.getAttribute(pre + a) || ""; if (el.getAttribute(a) !== v) el.setAttribute(a, v); }
      if (el.hasAttribute("data-lp-text")) { const v = el.getAttribute(pre + "text") || ""; if (el.textContent !== v) el.textContent = v; }
    });
  }
  function buttons() {
    if (!doc) return;
    doc.querySelectorAll("[data-wording-btn]").forEach((b) => {
      const on = b.dataset.wordingBtn === mode;
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }
  // the thing the reader is looking at stays where it is, although the texts above it change length
  function anchor() {
    if (!doc || !doc.elementFromPoint) return null;
    const top = (doc.querySelector("header.top") || {}).offsetHeight || 0;
    for (const dy of [90, 160, 240, 330]) {
      let el = doc.elementFromPoint(window.innerWidth / 2, top + dy);
      while (el && el.closest && el.closest(".lp, .ln")) el = el.closest(".lp, .ln").parentElement;
      if (el && el !== doc.body && el !== doc.documentElement && el.id !== "app" && el.tagName !== "MAIN") return { el, y: el.getBoundingClientRect().top };
    }
    return null;
  }
  L.set = (m) => {
    const next = m === "pro" ? "pro" : "plain";
    if (next === mode) return;
    const a = anchor();
    mode = next;
    try { localStorage.setItem(KEY, mode); } catch (e) { /* private browsing: this visit only */ }
    if (!doc) return;
    doc.documentElement.setAttribute("data-wording", mode);
    applyAttrs(doc); buttons();
    if (a && doc.body.contains(a.el)) window.scrollBy(0, a.el.getBoundingClientRect().top - a.y);
    doc.dispatchEvent(new CustomEvent("wording:change", { detail: { mode } }));   // for texts drawn on a canvas
  };
  if (doc) {
    doc.addEventListener("click", (e) => {
      const b = e.target.closest && e.target.closest("[data-wording-btn]");
      if (b) L.set(b.dataset.wordingBtn);
    });
    const start = () => { applyAttrs(doc); buttons(); };
    if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", start); else start();
    // pieces of page prepared before a switch (constants, cached strings) get the current wording when they are added
    if (typeof MutationObserver !== "undefined") {
      new MutationObserver((ms) => {
        for (const m of ms) m.addedNodes.forEach((n) => { if (n.nodeType === 1 && ((n.matches && n.matches(SEL)) || (n.querySelector && n.querySelector(SEL)))) applyAttrs(n); });
      }).observe(doc.documentElement, { childList: true, subtree: true });
    }
  }

  // The one way the site writes a day and a time, wherever the reader is: the US order ("Thu, Dec 24, 2026") and New York time, but Hong
  // Kong time for a Hong Kong security (market "HK"). x: a day ("2026-12-24") or a moment. o: { weekday, year, only (just the weekday), market }
  const ZONE = (market) => (market === "HK" ? "Asia/Hong_Kong" : "America/New_York");
  L.date = (x, o) => {
    const q = o || {}, plainDay = typeof x === "string" && x.length === 10, d = new Date(plainDay ? x + "T12:00:00Z" : x);
    if (isNaN(d)) return String(x);
    return d.toLocaleDateString("en-US", Object.assign({ timeZone: plainDay ? "UTC" : ZONE(q.market) }, q.weekday ? { weekday: "short" } : {}, q.only ? {} : { month: "short", day: "numeric" }, q.year ? { year: "numeric" } : {}));
  };
  // the same for every day inside a sentence ("next results expected around 2027-01-28"); a file name, an address or a version label stays
  L.days = (t) => String(t == null ? "" : t).replace(/(^|[^\w/-])(\d{4}-\d\d-\d\d)(?![\w-])/g, (all, before, d) => before + L.date(d, { year: 1 }));
  L.clock = (x, market) => new Date(x).toLocaleTimeString("en-US", { timeZone: ZONE(market), hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  L.place = (market) => (market === "HK" ? "HKT" : "New York time");

  if (typeof window !== "undefined") window.L = L;
  if (typeof module !== "undefined" && module.exports) module.exports = L;
})();
