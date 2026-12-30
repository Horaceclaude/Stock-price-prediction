// For tests/test_unknown.py: the texts a stock page writes about a company's facts, as plain text and by place.
//   node tests/js/unknown.js in.json out.json
// in: { records: [stock files], or files: [paths]; prices: [price files, optional];
//       facts: { name: [paths] }: each fact is set to null, undefined, NaN and taken away, one after the other, in the first record;
//       every: true sets the result of every method to those, and each number behind it }
const fs = require("fs"), path = require("path"), vm = require("vm");
const SITE = process.env.SITE_DIR || path.join(__dirname, "../../site/");
const d = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
global.window = global;
const L = global.L = require(path.join(SITE, "lang.js"));
const el = () => ({ style: {}, dataset: {}, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, addEventListener() {}, appendChild() {}, querySelectorAll: () => [], querySelector: () => null });
global.document = { createElement: el, addEventListener() {}, querySelectorAll: () => [], querySelector: () => null, getElementById: () => null, body: el(), documentElement: el() };
global.addEventListener = () => {};
const load = (f) => vm.runInThisContext(`(function(module,exports,require){${fs.readFileSync(path.join(SITE, f + ".js"), "utf8")}\n})`, { filename: f + ".js" })(undefined, undefined, require);
["calendar", "metrics", "equations", "words", "plain", "simple", "pro"].forEach(load);
const M = global.METRICS, isNum = (x) => typeof x === "number" && isFinite(x);
const pct = (x, k = 1, s = false) => (isNum(x) ? (s && x > 0 ? "+" : "") + (x * 100).toFixed(k) + "%" : "–");
// the key numbers' card lives inside app.js, which needs a whole page: only that function is taken out of it
const app = fs.readFileSync(path.join(SITE, "app.js"), "utf8"), from = app.indexOf("  function keyNumbers("), to = app.indexOf("  // the close of the trading day before the last close");
const keyNumbers = new Function("L", "pct", "isNum", "esc", "compact", "longDay", "isoDay", "prevClose", app.slice(from, to) + "\nreturn keyNumbers;")(
  L, pct, isNum, String, (x, c) => (c ? c + " " : "") + Number(x).toPrecision(4), String, (t) => new Date(t * 864e5).toISOString().slice(0, 10), () => null);
const text = (h) => String(h).replace(/<[^>]*title="[^"]*"[^>]*>/g, " ").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
const MARK = { pass: "✅", fail: "❌" };

function render(rec, P) {
  const r = M.honest ? M.honest(rec) : rec, out = {}, S = global.SIMPLE;
  for (const c of global.PRO.checks(r, r)) out["check: " + c.q] = (MARK[c.m] || c.m) + " " + text(c.v);
  const res = S.results(r);
  for (const n in res) out["eq: " + n] = S.STATUS_ICON[res[n].status] + " " + text(S.explain(+n, res[n], r));
  const card = global.PLAIN.financialCard(r);
  (card.match(/<li>.*?<\/li>/gs) || []).forEach((x, i) => { out["report: " + i] = text(x); });
  for (const row of card.match(/<tr>.*?<\/tr>/gs) || []) { const t = text(row); if (/^Return on equity|^Debt \/ equity|^Cash conversion/.test(t)) out["row: " + t.split(" (")[0].slice(0, 16)] = t; }
  const sw = global.PLAIN.strengthsWeaknesses(r.scorecard, r);
  out.strengths = sw.strong.map((x) => x.join(" | ")).join("; "); out.weaknesses = sw.weak.map((x) => x.join(" | ")).join("; ");
  for (const t of keyNumbers(r, P, null).split('<div class="stat">').slice(1)) { const s = text(t); out["key: " + s.replace(/ .*/, "")] = s; }
  const st = S.stars(r); out.stars = st ? st.text : "";
  if (r.scorecard && r.scorecard.sections) out.grades = text(S.gradesCard(r));
  return out;
}
const at = (r, p) => p.split(".").reduce((o, k) => (o == null ? o : Array.isArray(o) && k === "-1" ? o[o.length - 1] : o[k]), r);
const BAD = { null: null, undefined: undefined, NaN: NaN };
function broken(r, paths, how) {
  const x = structuredClone(r);
  for (const p of paths) {
    const k = p.split("."), last = k.pop(), o = k.length ? at(x, k.join(".")) : x;
    if (o == null) continue;
    if (how === "missing") delete o[last]; else o[last] = BAD[how];
  }
  return x;
}
const WAYS = ["null", "undefined", "NaN", "missing"], out = {};
const recs = d.records || d.files.map((f) => JSON.parse(fs.readFileSync(f, "utf8")));
out.pages = recs.map((r, i) => render(r, (d.prices || [])[i]));
if (d.facts) { out.facts = {}; for (const f in d.facts) out.facts[f] = Object.fromEntries(WAYS.map((w) => [w, render(broken(recs[0], d.facts[f], w), (d.prices || [])[0])])); }
if (d.every) {
  out.every = {};
  for (const n in recs[0].equations) {
    const ps = [`equations.${n}.value`, ...Object.keys(recs[0].equations[n].detail || {}).map((k) => `equations.${n}.detail.${k}`)];
    for (const p of ps) out.every[p] = WAYS.map((w) => render(broken(recs[0], [p], w))["eq: " + n]);
  }
}
if (d.changes) out.changes = d.changes.map((r) => { const x = M.profitChange(r); return x && x.say; });
if (d.tally) out.tally = recs.map((r) => global.PRO.tally(global.PRO.checks(r, r)));
if (d.why) out.why = recs.map((r) => M.valueUnknown(r));
out.soft = recs.map((r) => { const q = ((r.scorecard || {}).sections || [])[0]; return q && typeof q.before === "number" ? M.softWhy(r, q) : null; });
out.notes = M.NO_VALUE;
fs.writeFileSync(process.argv[3], JSON.stringify(out));
