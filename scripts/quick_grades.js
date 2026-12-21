// The quick-trade grade (site/quickgrade.js) for every security, written to <data>/quick_grades.json for the Quick
// trades page and the stock pages. Run after the data is in place: node scripts/quick_grades.js build/data
// Uses the site's default trading costs, so every reader sees the same ranking.
const fs = require("fs");
const path = require("path");
const QG = require(path.join(__dirname, "../site/quickgrade.js"));

const dir = process.argv[2] || "build/data";
const read = (p) => { try { return JSON.parse(fs.readFileSync(path.join(dir, p), "utf8")); } catch (e) { return null; } };
const index = read("index.json") || [];
const t0 = Date.now();
const rows = {}, counts = { "Reasonable trade": 0, Watch: 0, Avoid: 0, none: 0 };
const r4 = (x) => (typeof x === "number" && isFinite(x) ? Math.round(x * 1e4) / 1e4 : null);
const r6 = (x) => (typeof x === "number" && isFinite(x) ? +x.toPrecision(6) : null);
for (const it of index) {
  const fid = it.id.replace(":", "_");
  const r = read(`stocks/${fid}.json`), P = read(`prices/${fid}.json`), I = read(`intraday/${fid}.json`);
  let g = null;
  try { g = r && P ? QG.grade(r, P, I) : null; } catch (e) { g = null; }
  if (!g) { counts.none++; continue; }
  counts[g.verdict]++;
  const p = g.plan, s = g.sim || {}, f = g.facts;
  rows[it.id] = {
    g: g.score, v: g.verdict, sub: Object.fromEntries(Object.entries(g.subs).map(([k, x]) => [k, Math.round(x * 10) / 10])),
    plan: { e: r6(p.entry), lo: r6(p.entryLo), s: r6(p.stop), t: r6(p.target), rr: r4(p.rr), sw: p.stopWhy, tw: p.targetWhy },
    sim: { pt: r4(s.pTarget), ps: r4(s.pStop), pn: r4(s.pNeither), ev: r4(s.ev), evr: r4(s.evR), rrn: r4(s.rrNet), risk: r4(s.riskPct) },
    f: { atr: r6(f.atr), atrp: r4(f.atrPct), to: Math.round(f.turnover || 0), tousd: Math.round(f.turnoverUSD || 0), sp: r4(f.spread), em: r4(f.empty),
         s20: r6(f.sma20), s50: r6(f.sma50), rsi: r4(f.rsi), r5: r4(f.ret5), r20: r4(f.ret20), hi: r6(f.high20), lo: r6(f.low10), cr: r4(f.costRatio) },
    cost: r4(g.cost.roundTrip), ev: g.events, xd: g.exDivHint, main: g.main, hard: g.hard, need: g.need, d: g.asOf,
  };
}
const out = { generated: new Date().toISOString(), horizon_days: QG.H, paths: QG.PATHS, weights: QG.W, edge_r: QG.EDGE_R,
              costs: "the site's default trading costs (spread estimate, fees and stamp duty)", counts, rows };
fs.writeFileSync(path.join(dir, "quick_grades.json"), JSON.stringify(out));
console.log(`quick-trade grades: ${Object.keys(rows).length} securities in ${((Date.now() - t0) / 1000).toFixed(1)}s`, JSON.stringify(counts));
