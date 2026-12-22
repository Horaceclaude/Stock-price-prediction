// For tests/test_wording.py: every text of the website in both wordings.
//   node tests/js/wording.js phrases in.json out.json    the nightly engine's sentences, put through site/words.js
//   node tests/js/wording.js literals out.json           every L("pro", "plain") pair written in the site's scripts
//   node tests/js/wording.js registers out.json          the equations, the glossary and the switch's helper functions
const fs = require("fs"), path = require("path"), vm = require("vm");
const SITE = path.join(__dirname, "../../site/");
const [mode, a, b] = process.argv.slice(2);
global.window = global;
const L = global.L = require(SITE + "lang.js");
const el = () => ({ style: {}, dataset: {}, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, addEventListener() {}, appendChild() {}, querySelector: () => null, querySelectorAll: () => [] });
const load = (f) => vm.runInThisContext(`(function(module,exports,require){${fs.readFileSync(SITE + f + ".js", "utf8")}\n})`, { filename: f + ".js" })(undefined, undefined, undefined);

// a JavaScript string literal starting at i ("..." or `...` with ${...} inside): its text, with ${...} kept as {expr}
function literal(s, i) {
  const q = s[i];
  if (q !== '"' && q !== "`" && q !== "'") return null;
  let out = "", k = i + 1;
  for (; k < s.length; k++) {
    const c = s[k];
    if (c === "\\") { out += s[k + 1]; k++; continue; }
    if (c === q) return [out, k + 1];
    if (q === "`" && c === "$" && s[k + 1] === "{") {
      let d = 1, j = k + 2;
      for (; j < s.length && d; j++) {
        if (s[j] === "{") d++; else if (s[j] === "}") d--;
        else if (s[j] === '"' || s[j] === "`" || s[j] === "'") { const x = literal(s, j); if (!x) return null; j = x[1] - 1; }
      }
      out += "{" + s.slice(k + 2, j - 1) + "}"; k = j - 1; continue;
    }
    out += c;
  }
  return null;
}

let out;
if (mode === "phrases") {
  load("words");
  const d = JSON.parse(fs.readFileSync(a, "utf8")), W = window.WORDS;
  out = { pairs: [], missing: [] };
  for (const [kind, list] of Object.entries(d)) for (const args of list) {
    const p = W[kind](...args);
    if (Array.isArray(p)) out.pairs.push([kind, typeof args[0] === "object" ? args[0].text : args.join(" | "), p[0], p[1]]);
  }
  out.missing = [...W.missing];
} else if (mode === "literals") {
  out = [];
  for (const f of fs.readdirSync(SITE).filter((x) => x.endsWith(".js") && x !== "lang.js")) {
    const s = fs.readFileSync(SITE + f, "utf8"), re = /\b(?:L(?:\.p|\.li|\.block|\.svg|\.join)?|J)\(\s*/g;                       // J: L.join in site/quickgrade.js
    let m;
    while ((m = re.exec(s))) {
      const x = literal(s, re.lastIndex); if (!x) continue;
      const g = s.slice(x[1]).match(/^\s*,\s*/); if (!g) continue;
      const y = literal(s, x[1] + g[0].length); if (!y || !/^\s*[,)]/.test(s.slice(y[1]))) continue;
      out.push([f, s.slice(0, m.index).split("\n").length, x[0], y[0]]);
    }
  }
} else if (mode === "registers") {
  global.addEventListener = () => {};
  global.document = { ...el(), createElement: el, body: el(), getElementById: () => null };
  ["metrics", "equations", "words", "plain"].forEach(load);
  const G = window.PLAIN.GLOSSARY;
  out = { equations: window.EQUATIONS, glossary: G, tiers: window.TIER_INFO,
          lang: { same: L("Hold", "Hold"), two: L("volatility", "swings"), p: L.p("a", "b", "small"), join: L.split(L.join("Pro 5%", "Plain 5%")), one: L.split("Hold"),
                  dual: L.dual(L.join("a < b", "a & b")), opt: L.opt("x\"y", "Pro", "Plain", true), attr: L.attr("title", "Pro \"t\"", "Plain <t>"), mode: L.mode() } };
}
fs.writeFileSync(mode === "phrases" ? b : a, JSON.stringify(out));
