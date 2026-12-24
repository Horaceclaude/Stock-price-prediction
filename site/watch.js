/* The Watchlist: the shares and funds the reader marked with a star. It is kept in this browser only (localStorage) and is
   never sent anywhere. In a private window that allows no storage it lasts until the page is closed. */
(function () {
  "use strict";
  const KEY = "watchlist", L = window.L;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let memory = null;                                   // the list when the browser allows no storage
  function list() {
    if (memory) return memory.slice();
    try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v.filter((x) => typeof x === "string") : []; } catch (e) { return []; }
  }
  function save(v) {
    try { localStorage.setItem(KEY, JSON.stringify(v)); memory = null; } catch (e) { memory = v.slice(); }
    document.dispatchEvent(new CustomEvent("watch:change"));
  }
  const has = (id) => list().includes(id);
  const was = {};                                      // where a star just taken away stood: a second tap puts it back there
  const toggle = (id) => {
    const v = list(), at = v.indexOf(id), on = at < 0;
    if (on) v.splice(was[id] || 0, 0, id); else { v.splice(at, 1); was[id] = at; }
    save(v);
    return on;
  };
  const label = (on, name) => (on ? `Remove ${name} from the Watchlist` : `Add ${name} to the Watchlist`);
  // the star; wide: with the word next to it (a stock's page)
  function button(id, name, wide) {
    const on = has(id);
    return `<button type="button" class="star${wide ? " btn" : ""}${on ? " on" : ""}" data-watch="${esc(id)}" data-name="${esc(name)}" aria-pressed="${on}" aria-label="${esc(label(on, name))}" title="${esc(label(on, name))}"><span class="st-i" aria-hidden="true">${on ? "★" : "☆"}</span>${wide ? `<span class="st-t">${on ? "Saved" : "Save"}</span>` : ""}</button>`;
  }
  function paint() {
    const v = new Set(list());
    document.querySelectorAll("[data-watch]").forEach((b) => {
      const on = v.has(b.dataset.watch), t = b.querySelector(".st-t");
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); b.setAttribute("aria-label", label(on, b.dataset.name)); b.title = label(on, b.dataset.name);
      b.querySelector(".st-i").textContent = on ? "★" : "☆"; if (t) t.textContent = on ? "Saved" : "Save";
    });
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("[data-watch]");
    if (!b) return;
    e.preventDefault();
    const y = b.getBoundingClientRect().top;
    toggle(b.dataset.watch);
    if (b.isConnected) window.scrollBy(0, b.getBoundingClientRect().top - y);      // the list above it grew: the tapped row stays under the finger
  });
  document.addEventListener("watch:change", paint);
  window.addEventListener("storage", (e) => { if (e.key === KEY || e.key === null) document.dispatchEvent(new CustomEvent("watch:change")); });      // changed in another tab

  const NOTE = L("Kept only in this browser: not on other devices, and gone if you clear this site's data.", "Saved only in this browser. You won't see it on another phone or computer, and it is gone if you clear your browser's data for this site.");
  // the page #/watch. rows(ids): the list's rows; draw(box, rows): the site's list (site/app.js)
  function page(box, rows, draw) {
    let drawn = null;                                  // a star taken away leaves its row until the page is opened again: the next row must not slide under the finger, and a second tap puts it back
    const show = () => {
      if (!document.body.contains(box)) { document.removeEventListener("watch:change", show); return; }
      const xs = rows(list()), y = window.scrollY;
      if (drawn && drawn.length && xs.every((x) => drawn.includes(x.id))) return;
      drawn = xs.map((x) => x.id);
      box.innerHTML = xs.length ? `<div id="live-strip" class="small muted" style="min-height:44px"></div><div class="card"><div data-list></div><p class="small muted">${NOTE}</p></div>`
        : `<div class="card empty"><p class="big" aria-hidden="true">☆</p><p><b>${L("No securities on the Watchlist yet.", "Nothing here yet.")}</b></p><p>${L("Select the star ☆ next to any security to keep it here with its latest price, score and rating.", "Tap the star ☆ next to any share or fund. It then stays here, with its latest price, score and rating.")}</p>
          <p><a class="btn primary" href="#/">${L("Open the rankings", "Choose from the list")}</a></p><p class="small muted">${NOTE}</p></div>`;
      if (xs.length) draw(box.querySelector("[data-list]"), xs);
      window.scrollTo(0, y);
    };
    document.addEventListener("watch:change", show);
    show();
  }
  window.WATCH = { list, has, toggle, button, page, NOTE };
})();
