// The exchanges' holidays and half days for many years ahead, from their own fixed rules, checked against the official lists.
// Run by hand: node scripts/make_calendar.js  (prints the lists for site/calendar.js; stops when a rule misses an official day)
//
// US (NYSE rule 7.2): New Year's Day, Martin Luther King Day, Washington's Birthday, Good Friday, Memorial Day, Juneteenth, July 4, Labor
//   Day, Thanksgiving, Christmas. On a Saturday the Friday before is closed (not for New Year), on a Sunday the Monday after. Half days:
//   the day after Thanksgiving; July 3 and December 24 when they are Monday to Thursday.
// Hong Kong (General Holidays Ordinance): the days below; one that is a Sunday, or already a holiday, moves to the next free day. Half
//   days: the eves of Lunar New Year, Christmas and New Year. The months of the Chinese calendar come
//   from the computer's own (ICU), their first days from the time of the new moon.
const iso = (d) => new Date(d).toISOString().slice(0, 10), DAY = 86400000, at = (y, m, d) => Date.UTC(y, m - 1, d), wd = (t) => new Date(t).getUTCDay();
const nth = (y, m, w, n) => { const f = at(y, m, 1); return f + (((w - wd(f) + 7) % 7) + 7 * (n - 1)) * DAY; };
const last = (y, m, w) => { const e = at(y, m + 1, 1) - DAY; return e - ((wd(e) - w + 7) % 7) * DAY; };
function easter(y) {                                                    // Easter Sunday (Gregorian calendar)
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = b >> 2, e = b % 4, g = Math.floor((8 * b + 13) / 25), h = (19 * a + b - d - g + 15) % 30;
  const i = c >> 2, k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), p = h + l - 7 * m + 114;
  return at(y, Math.floor(p / 31), (p % 31) + 1);
}
function us(y) {
  const off = [], half = [], put = (t) => off.push(wd(t) === 6 ? t - DAY : wd(t) === 0 ? t + DAY : t);
  if (wd(at(y, 1, 1)) !== 6) put(at(y, 1, 1));
  off.push(nth(y, 1, 1, 3), nth(y, 2, 1, 3), easter(y) - 2 * DAY, last(y, 5, 1)); put(at(y, 6, 19)); put(at(y, 7, 4)); off.push(nth(y, 9, 1, 1));
  const tg = nth(y, 11, 4, 4); off.push(tg); put(at(y, 12, 25));
  for (const t of [at(y, 7, 3), at(y, 12, 24)]) if (wd(t) >= 1 && wd(t) <= 4) half.push(t);
  half.push(tg + DAY);
  return [off, half];
}
// the time of new moon number k (UTC), Meeus "Astronomical Algorithms" chapter 49: right to a few seconds in these years. The computer's own
// Chinese calendar (ICU) is off by some minutes, which put Lunar New Year 2027 (new moon at 23:56 in Beijing) on the wrong day
function newMoon(k) {
  const T = k / 1236.85, r = Math.PI / 180, S = (x) => Math.sin(x * r), E = 1 - 0.002516 * T - 0.0000074 * T * T;
  const J = 2451550.09766 + 29.530588861 * k + 0.00015437 * T * T - 0.00000015 * T ** 3 + 0.00000000073 * T ** 4;
  const M = 2.5534 + 29.1053567 * k - 0.0000014 * T * T, L = 201.5643 + 385.81693528 * k + 0.0107582 * T * T + 0.00001238 * T ** 3, F = 160.7108 + 390.67050284 * k - 0.0016118 * T * T, O = 124.7746 - 1.56375588 * k + 0.0020672 * T * T;
  let c = -0.4072 * S(L) + 0.17241 * E * S(M) + 0.01608 * S(2 * L) + 0.01039 * S(2 * F) + 0.00739 * E * S(L - M) - 0.00514 * E * S(L + M) + 0.00208 * E * E * S(2 * M) - 0.00111 * S(L - 2 * F) - 0.00057 * S(L + 2 * F) + 0.00056 * E * S(2 * L + M)
    - 0.00042 * S(3 * L) + 0.00042 * E * S(M + 2 * F) + 0.00038 * E * S(M - 2 * F) - 0.00024 * E * S(2 * L - M) - 0.00017 * S(O) - 0.00007 * S(L + 2 * M) + 0.00004 * S(2 * L - 2 * F) + 0.00004 * S(3 * M) + 0.00003 * S(L + M - 2 * F) + 0.00003 * S(2 * L + 2 * F) - 0.00003 * S(L + M + 2 * F) + 0.00003 * S(L - M + 2 * F) - 0.00002 * S(L - M - 2 * F) - 0.00002 * S(3 * L + M) + 0.00002 * S(4 * L);
  for (const [q, a, b] of [[325, 299.77, 0.107408], [165, 251.88, 0.016321], [164, 251.83, 26.651886], [126, 349.42, 36.412478], [110, 84.66, 18.206239], [62, 141.74, 53.303771], [60, 207.14, 2.453732], [56, 154.84, 7.30686], [47, 34.52, 27.261239], [42, 207.19, 0.121824], [40, 291.34, 1.844379], [37, 161.72, 24.198154], [35, 239.56, 25.513099], [23, 331.55, 3.592518]]) c += q * 1e-6 * S(a + b * k);
  return (J + c - 2440587.5) * DAY - 72000;                             // dynamical time is about 72 seconds ahead of the clock's
}
const CN = new Intl.DateTimeFormat("en-u-ca-chinese", { timeZone: "UTC", month: "numeric", day: "numeric" });
function lunar(y, month, day) {                                         // a day of the Chinese calendar within the year y; a leap month ("5bis") does not count
  for (let t = at(y, 1, 15); t < at(y, 12, 31); t += DAY) {
    const p = CN.formatToParts(t), g = (k) => (p.find((x) => x.type === k) || {}).value;
    if (g("month") !== String(month) || g("day") !== "1") continue;      // the month from ICU, its first day from the new moon itself, on Beijing's clock
    const k = Math.round((t / DAY + 2440587.5 - 2451550.1) / 29.530588861), first = Math.floor((newMoon(k) + 8 * 3600000) / DAY) * DAY;
    if (Math.abs(first - t) > DAY) throw new Error(`new moon of ${iso(t)} not found`);
    return first + (day - 1) * DAY;
  }
  throw new Error(`no ${month}/${day} in ${y}`);
}
// Ching Ming: the sun at 15 degrees, April 4 or 5 in Hong Kong's time (Meeus, low accuracy: about 0.01 degree, a quarter of an hour)
function chingMing(y) {
  const lon = (t) => { const T = (t / DAY + 2440587.5 - 2451545) / 36525, r = Math.PI / 180, M = (357.52911 + 35999.05029 * T) * r;
    return (280.46646 + 36000.76983 * T + (1.914602 - 0.004817 * T) * Math.sin(M) + 0.019993 * Math.sin(2 * M) - 0.00569 - 0.00478 * Math.sin((125.04 - 1934.136 * T) * r)) % 360; };
  let t = at(y, 4, 2); while (((lon(t) + 360) % 360) < 15) t += 60000;
  return Math.floor((t + 8 * 3600000) / DAY) * DAY;
}
function hk(y) {
  const E = easter(y), N = lunar(y, 1, 1), xmas = at(y, 12, 25), taken = new Set(), out = [];
  const put = (t) => { while (wd(t) === 0 || taken.has(t)) t += DAY; taken.add(t); out.push(t); };
  // days that are on a weekday first, so that a moved day finds the next free one
  const D = [at(y, 1, 1), N, N + DAY, N + 2 * DAY, E - 2 * DAY, E - DAY, E + DAY, chingMing(y), at(y, 5, 1), lunar(y, 4, 8), lunar(y, 5, 5), at(y, 7, 1), lunar(y, 8, 15) + DAY, at(y, 10, 1), lunar(y, 9, 9), xmas, xmas + DAY];
  const fixed = new Set(), late = [];
  for (const t of D) if (wd(t) !== 0 && !fixed.has(t)) { fixed.add(t); taken.add(t); out.push(t); } else late.push(t);
  late.sort((a, b) => a - b).forEach(put);
  const all = new Set(out), half = [N - DAY, at(y, 12, 24), at(y, 12, 31)].filter((t) => ![0, 6].includes(wd(t)) && !all.has(t));
  return [out, half];
}
const work = (xs) => xs.filter((t) => ![0, 6].includes(wd(t))).sort((a, b) => a - b).map(iso);
// the exchanges' own lists (HKEX circulars; NYSE holiday calendars), weekends left out
const OFFICIAL = {
  US: { 2023: "2023-01-02 2023-01-16 2023-02-20 2023-04-07 2023-05-29 2023-06-19 2023-07-04 2023-09-04 2023-11-23 2023-12-25 | 2023-07-03 2023-11-24", 2024: "2024-01-01 2024-01-15 2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04 2024-09-02 2024-11-28 2024-12-25 | 2024-07-03 2024-11-29 2024-12-24",
    2025: "2025-01-01 2025-01-20 2025-02-17 2025-04-18 2025-05-26 2025-06-19 2025-07-04 2025-09-01 2025-11-27 2025-12-25 | 2025-07-03 2025-11-28 2025-12-24", 2026: "2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25 | 2026-11-27 2026-12-24",
    2027: "2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24 | 2027-11-26" },
  HK: { 2022: "2022-02-01 2022-02-02 2022-02-03 2022-04-05 2022-04-15 2022-04-18 2022-05-02 2022-05-09 2022-06-03 2022-07-01 2022-09-12 2022-10-04 2022-12-26 2022-12-27 | 2022-01-31", 2023: "2023-01-02 2023-01-23 2023-01-24 2023-01-25 2023-04-05 2023-04-07 2023-04-10 2023-05-01 2023-05-26 2023-06-22 2023-10-02 2023-10-23 2023-12-25 2023-12-26 |",
    2024: "2024-01-01 2024-02-12 2024-02-13 2024-03-29 2024-04-01 2024-04-04 2024-05-01 2024-05-15 2024-06-10 2024-07-01 2024-09-18 2024-10-01 2024-10-11 2024-12-25 2024-12-26 | 2024-02-09 2024-12-24 2024-12-31", 2025: "2025-01-01 2025-01-29 2025-01-30 2025-01-31 2025-04-04 2025-04-18 2025-04-21 2025-05-01 2025-05-05 2025-07-01 2025-10-01 2025-10-07 2025-10-29 2025-12-25 2025-12-26 | 2025-01-28 2025-12-24 2025-12-31",
    2026: "2026-01-01 2026-02-17 2026-02-18 2026-02-19 2026-04-03 2026-04-06 2026-04-07 2026-05-01 2026-05-25 2026-06-19 2026-07-01 2026-10-01 2026-10-19 2026-12-25 | 2026-02-16 2026-12-24 2026-12-31",
    2027: "2027-01-01 2027-02-08 2027-02-09 2027-03-26 2027-03-29 2027-04-05 2027-05-13 2027-06-09 2027-07-01 2027-09-16 2027-10-01 2027-10-08 2027-12-27 | 2027-02-05 2027-12-24 2027-12-31" },
};
const both = (m, y) => { const [a, b] = (m === "US" ? us : hk)(y); return [work(a), work(b)]; };
function check() {
  const bad = [];
  for (const m of Object.keys(OFFICIAL)) for (const [y, s] of Object.entries(OFFICIAL[m])) {
    const [a, b] = both(m, +y), [oa, ob] = s.split("|").map((x) => x.trim().split(/\s+/).filter(Boolean));
    for (const [k, x, o] of [["holidays", a, oa], ["half days", b, ob]]) { const p = x.filter((q) => !o.includes(q)), n = o.filter((q) => !x.includes(q)); if (p.length || n.length) bad.push(`${m} ${y} ${k}: rule only ${p}, official only ${n}`); }
  }
  return bad;
}
module.exports = { both, check, OFFICIAL };
if (require.main === module) {
  const bad = check(); if (bad.length) { console.error(bad.join("\n")); process.exit(1); }
  const [from, to] = [+(process.argv[2] || 2028), +(process.argv[3] || 2045)];
  for (const k of [0, 1]) for (const m of ["HK", "US"]) { console.log(`// ${k ? "half days" : "holidays"} ${m} ${from}-${to}`); const L = []; for (let y = from; y <= to; y++) L.push(both(m, y)[k].map((d) => d).join(" ")); console.log(L.join("\n")); }
}
