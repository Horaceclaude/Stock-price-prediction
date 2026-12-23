/* The two exchanges' trading days, from their own calendars: days without trading, half days and trading hours.
     Hong Kong: HKEX circular CT/077/26 of 1 June 2026 (holidays and half days of 2027). Half days, with a morning session only, are
       the eves of Christmas, New Year and Lunar New Year (HKEX, trading hours of the securities market).
     US: NYSE Group's holiday and early closings calendar for 2026, 2027 and 2028 (announced 23 December 2025). Nasdaq keeps the same days.
   Listed until the end of 2027; to be extended every year. After that only weekends, Christmas and New Year count as closed, and the
   live prices show any other holiday (nobody trades). */
(function (root) {
  "use strict";
  const days = (s) => new Set(s.trim().split(/\s+/));
  const HOLIDAYS = {
    HK: days("2026-12-25 2027-01-01 2027-02-08 2027-02-09 2027-03-26 2027-03-29 2027-04-05 2027-05-13 2027-06-09 2027-07-01 2027-09-16 2027-10-01 2027-10-08 2027-12-27"),
    US: days("2026-12-25 2027-01-01 2027-01-18 2027-02-15 2027-03-26 2027-05-31 2027-06-18 2027-07-05 2027-09-06 2027-11-25 2027-12-24"),
  };
  const HALF = { HK: days("2026-12-24 2026-12-31 2027-02-05 2027-12-24 2027-12-31"), US: days("2026-12-24 2027-11-26") };
  const OPEN = 570;                                                     // 09:30, in minutes after midnight on the exchange's clock
  const weekend = (date) => { const w = new Date(date + "T00:00:00Z").getUTCDay(); return w === 0 || w === 6; };
  const holiday = (date, market) => !weekend(date) && (HOLIDAYS[market].has(date) || /-(12-25|01-01)$/.test(date));
  const half = (date, market) => HALF[market].has(date);
  // the regular session of a day: open, close, lunch break, and until when the closing price can still come (Hong Kong's closing auction)
  function hours(date, market) {
    const h = half(date, market);
    return market === "HK" ? { open: OPEN, close: h ? 720 : 960, end: h ? 730 : 970, lunch: h ? null : [720, 780], half: h }
      : { open: OPEN, close: h ? 780 : 960, end: h ? 780 : 960, lunch: null, half: h };
  }
  const API = { holiday, half, hours, closed: (date, market) => weekend(date) || holiday(date, market) };
  if (typeof module !== "undefined" && module.exports) module.exports = API; else root.CALENDAR = API;
})(typeof window !== "undefined" ? window : this);
