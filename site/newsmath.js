/* News in numbers: fixed formulas, no AI. The same headlines, the same word lists and the same prices always give the same points.
   Used by the program that works out the scores (scripts/news_rules.js, site/quickgrade.js) and by the news card on the stock page.

     V = stories of the last 24 hours ÷ stories per day over the last 30 days          how loud
     P, N = phrases of the good and the bad list (news_words.json) found in headlines; questions, denials and robots' price lines count for
            nothing, several headlines about one story count once, and one phrase counts 3 times at most
     T = (P − N) ÷ (P + N), 0 without any                                              which way
     E = 1 when results or a legally required report are due within the holding time (5 trading days), else 0

     news points = 5 + 4·Ts·m + 2·A + 1·G + 1·K − 1·E − 4·B − 2·R + 1·M, never below 0 or above 10

     Ts = (P − N) ÷ (P + N + 2)       T, but one single word doesn't count like twenty
     m  = 0.5 + V ÷ 4, from 0.5 to 1  fresh news counts more than old news; 0.75 while V isn't known yet
     A  = (U − D) ÷ (U + D + 1)       analysts' upgrades (U) against downgrades (D), last 5 trading days
     G  = the same for raised and lowered price targets (by at least 5%)
     K  = +1 or −1 when the price confirms the headlines: it moved the same way by at least 3% and 1.5 usual days' moves against its market
     B  = 1 for a bad official paper or new shares while the price is low, or bad news found by key words that the price confirms
     R  = 1 when the price fell with its results      M = 1 when the fall is the whole market's
   B, R and M were tested on the years since 2015; the other weights are judgment: there is no free archive of headlines to test them on. */
(function () {
  "use strict";
  const node = typeof module !== "undefined" && module.exports;
  const CJK = /[\u4e00-\u9fff]/g, clamp = (x, a, b) => Math.max(a, Math.min(b, x)), H = 3600;
  const W = { neutral: 5, most: 10, tone: 4, analysts: 2, targets: 1, confirm: 1, event: -1, bad: -4, results: -2, market: 1 };
  const MAX = 100, SAME = 3, READY = 0.9, DAYS = 30;      // headlines counted at most; times that one phrase counts at most; share of the last 30 days that must have been read before V counts

  // ------------------------------------------------------------------ traditional → simplified characters, one for one
  let map = null;
  const setSimple = (d) => { map = new Map([...d.t].map((c, i) => [c, [...d.s][i]])); };
  const fold = (s) => (map ? [...s].map((c) => map.get(c) || c).join("") : s);

  // ------------------------------------------------------------------ the lists: phrases → search patterns
  function split(p) {                                                        // at every | that isn't inside ( )
    const out = [""]; let d = 0;
    for (const c of p) { d += (c === "(") - (c === ")"); if (c === "|" && d === 0) out.push(""); else out[out.length - 1] += c; }
    return out;
  }
  const size = (p) => Math.max(...split(p).map((q) => q.replace(/[()*.]/g, "").length + 6 * (q.split("..").length - 1) + 6 * (q.split(".{0").length - 1)));
  function english(p) {
    return new RegExp(split(p).map((q) => "(?<![\\w-])" + q.trim().replace(/\bNAME\b/g, "\u0002").replace(/[\\^$+?{}[\]]/g, "\\$&").replace(/\s*\.\.\s*/g, "\u0001").replace(/\./g, "\\.").replace(/\*/g, "\\w*").replace(/\(/g, "(?:")
      .replace(/ /g, "\\s+").replace(/\u0002/g, "\u0002+").replace(/\u0001/g, "(?:\\s+[\\w$&.%'’\u0002-]+){0,3}?\\s+") + "(?![\\w-])").join("|"), "gi");
  }
  const literal = (s) => s.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&");
  // where a name stands in a headline: a name in Latin letters only as a whole word, one of up to 3 letters only as it is written ("F" isn't in "falls", "ON" isn't "on")
  const nameRe = {}, called = (n) => { const re = nameRe[n] = nameRe[n] || new RegExp((/^\w/.test(n) ? "(?<![A-Za-z0-9])" : "") + literal(n) + (/\w$/.test(n) ? "(?![A-Za-z0-9])" : ""), /^[A-Za-z]{1,3}$/.test(n) ? "g" : "gi"); re.lastIndex = 0; return re; };
  // a phrase that can't be read (a bracket forgotten when the list was changed) is left out and named in C.bad; the others still count
  function compile(w) {
    const bad = [], one = (L, make) => {
      const list = (xs, side) => (xs || []).map((p) => { try { return { side, p, n: size(p), re: make(p) }; } catch (e) { bad.push(p); return null; } }).filter((q) => q && !q.re.test("")).sort((a, b) => b.n - a.n || (a.p < b.p ? -1 : a.p > b.p ? 1 : 0));
      return list(L.neutral, 0).concat(list(L.positive, 1).concat(list(L.negative, -1)).sort((a, b) => b.n - a.n || b.side - a.side || (a.p < b.p ? -1 : a.p > b.p ? 1 : 0)));
    };
    const off = [...w.en.turned_off_by].sort((a, b) => b.length - a.length).map(literal).join("|");
    const some = (xs, make) => (xs || []).map((p) => { try { return new RegExp(make(p).source, "i"); } catch (e) { bad.push(p); return null; } }).filter((r) => r && !r.test(""));
    const hans = (p) => new RegExp(fold(p)), none = (L) => (L.cancels_headline || []).concat(L.only_a_price || []);
    return { bad, noEn: some(none(w.en), english), noZh: some(none(w.zh), hans), en: one(w.en, english), zh: one(w.zh, (p) => new RegExp(fold(p), "g")),
             notEn: new RegExp(`(?<!\\w)(?:${off || "(?!)"})(?:\\W+[\\w'’-]+){0,2}\\W*$`, "i"), notZh: new RegExp(`(?:${w.zh.turned_off_by.map((x) => literal(fold(x))).join("|") || "(?!)"}).{0,1}$`), version: w.version };
  }

  // ------------------------------------------------------------------ one headline
  const chinese = (t) => (t.match(CJK) || []).length >= 4;
  // the part of a headline that names the company, cut at ; | : , "as", "amid", "despite", "after", "while", "but"; all of it when none does.
  // "Nvidia falls as AMD jumps" says "falls" about Nvidia and "jumps" about AMD. A part right behind it that begins with "shares", "stock",
  // "its" or 股價 is about the same company
  const GOES_ON = /^(?:its|the|their)?\s*(?:shares?|stock|its)\b|^(?:股价|股票|股份|盘前|盘后|市值)/i;
  function about(t, names) {
    const parts = chinese(t) ? t.split(/[;；|｜，　 ]+/) : t.split(/\s*(?:[;|:,]|\s[-–—]\s|\b(?:as|amid|despite|after|while|but|though)\b)\s*/i), has = names.filter(Boolean);
    const mine = parts.map((p) => !!p && has.some((n) => called(n).test(p))), keep = parts.filter((p, i) => mine[i] || (i > 0 && mine[i - 1] && GOES_ON.test(p)));
    return keep.length ? keep.join(" ; ") : t;
  }
  // a question says nothing for certain ("Can Boeing recover?", 裁員40%？): the sentence with the question mark is taken out
  const asked = (t) => t.split(/(?<=[.!?]["')\]]?)\s+|(?<=[。！？])/).filter((x) => !/[?？]["'”」』)\]]*\s*$/.test(x)).join(" ");
  // Four ways in which a listed phrase in the right part of the headline still isn't about the company (\u0002 stands for its name)
  const OTHER = { 评: "評", 级: "級", 调: "調", 标: "標", 价: "價", 获: "獲", 赢: "贏", 减: "減", 与: "與", 优: "優", 卖: "賣", 买: "買", 将: "將", 币: "幣", 证: "證", 预: "預", 测: "測", 债: "債", 体: "體", 准: "準", 尔: "爾", 负: "負", 稳: "穩", 贷: "貸", 从: "從", 为: "為", 见: "見", 业: "業", 强: "強", 间: "間", 谨: "謹", 报: "報", 机: "機", 构: "構", 观: "觀", 览: "覽" };
  const zhRe = (s, f) => new RegExp(s.replace(/[\u4e00-\u9fff]/g, (c) => (OTHER[c] ? `(?:${c}|${OTHER[c]})` : c)), f);            // both ways of writing
  const BANK = "(?:goldman(?: sachs)?|jp ?morgan(?: chase)?|j\\.p\\. morgan|morgan stanley|citi(?:group|bank)?|bofa|bank of america|wells fargo|rbc|ubs|barclays|deutsche(?: bank)?|jefferies|bmo|td cowen|cowen|truist|mizuho|piper(?: sandler)?|stifel|bernstein|raymond james|baird|btig|kbw|evercore(?: isi)?|hsbc|bnp(?: paribas)?|oppenheimer|needham|wolfe|redburn|scotiabank|susquehanna|cantor|wedbush|loop capital|guggenheim|d\\.?a\\.? davidson|canaccord|argus|benchmark|rosenblatt|roth|h\\.?c\\.? wainwright|leerink|william blair|stephens|northland|moffettnathanson|melius|macquarie|clsa|nomura|daiwa|cicc|huatai|dz bank|berenberg|societe generale|keybanc|erste|dbs|cibc|new street|seaport|citizens|hedgeye|analysts?|brokers?|brokerages?)";
  // 1. the company is a bank or broker and the headline is its opinion on others: "RIL gets 'overweight' rating from Morgan Stanley", 华泰证券：维持…评级, its own survey
  const isBank = (names) => names.some((n) => new RegExp(`^${BANK}$`, "i").test(n) || zhRe("证券|银行|摩|高盛|花旗|汇丰|瑞银|渣打|中金|海通|申万").test(n));
  const VOICE = [/\u0002(?:'s(?: [\w-]+){0,2})? ["'“‘]?(?:buy|sell|price targets?|targets?|ratings?|calls?|top picks?|upgrades?|downgrades?|conviction list|analysts?|strategists?|economists?|survey)\b/i,
    /\b(?:ratings?|targets?|upgraded?|downgraded?|calls?|notes?|overweight|underweight|buy|sell|neutral|outperform|coverage)\b[^.;]{0,30}\b(?:by|from|at) \u0002/i,
    /\u0002 (?:just |also )?(?:raise[sd]?|cuts?|lower(?:s|ed)|lift(?:s|ed)|hike[sd]?|trim(?:s|med)|upgrade[sd]?|downgrade[sd]?|initiate[sd]?|reiterate[sd]?|maintain(?:s|ed)|keeps?|sees|sets|names|picks|recommends|suspends|is|turns|stays)\b.*\b(?:targets?|ratings?|coverage|buy|sell|neutral|overweight|underweight|outperform|underperform|bullish|bearish|upside|top pick)\b/i];
  const VOICE_ZH = [zhRe("\\u0002[：:].*(?:评级|目标价|看好|看淡|唱好|唱淡|首选|买入|增持|沽售|跑赢|跑输|推荐)"), zhRe("\\u0002(?:据悉|再|又)?(?:发布|上调|下调|维持|重申|首予|首次|给予|予|将|看好|看淡|唱好|唱淡|唱多|唱空|升|降|料).*(?:评级|目标价|看好|看淡|首选|买入|增持|沽售|跑赢|跑输|唱好|唱淡)"), zhRe("\\u0002.{0,4}(?:调查|报告|研报)(?:[：:]|显示|发现|指|称)")];
  const MOVES = /^(?:surg|soar|jump|rall|climb|gain|ris|rose|rebound|pop|plung|tumbl|slump|sink|sank|slid|drop|fall|fell|declin|crash|plummet)/i;
  function aside(t, at, w, zh) {
    const pre = t.slice(0, at).replace(/\u0000/g, "_"), post = t.slice(at + w.length).replace(/\u0000/g, "_");
    if (zh) return zhRe("(?:获|遭|被|受|收到|已收|接获|接到)\\u0002+[^，,。；;]{0,6}$").test(pre)                                    // 2. 旭辉遭汇丰提出清盘呈请: the company is the one who acts
      || zhRe("(?:遭|被|收到|已收|接获|接到)[^，,。；;\\u0002]{0,6}\\u0002+[^，,。；;]{0,8}提(?:出|起)?的?_*$").test(pre)            //    收到汇丰提出的清盘呈请, 遭香港上海汇丰银行有限公司提出…
      || (/^(?:抛售|拋售|沽售|沽出|减持|減持)/.test(w) && /\u0002[^，,。；;、]{0,2}$/.test(pre) && /^(?!压|壓|潮|股|盘|盤)[\u4e00-\u9fff]/.test(post))      // 4. 汇丰控股减持中国平安: it sells another company's shares
      || (/^(?:拒绝|拒絕)/.test(w) && /\u0002[^，,。；;、]{0,6}$/.test(pre));                               // 4. 苹果拒绝…: its own refusal
    return /^(?:\s+[\w'-]+){0,2}\s+by\s+(?:the\s+)?\u0002/i.test(post)                                        // 2. "sued by Google", "beaten by Tesla"
      || (MOVES.test(w) && !pre.includes("\u0002") && /[A-Z][\w.&'’-]+(?:\s+(?:[Ss]tocks?|[Ss]hares))?\s+$/.test(pre) && !/\b(?:why|its?|the|these|and)\s*(?:stocks?|shares)?\s*$/i.test(pre) && /^[^\u0002;:]{0,24}\b(?:on|after|with|via|from|following)\s+(?:[\w'’$.-]+\s+){0,2}\u0002/i.test(post))      // 3. "Cerebras stock surges on Nvidia deal"
      || (/^(?:reject|refus)/i.test(w) && /\u0002\s+$/.test(pre) && /^\s+(?!\d|by\b|on\b|in\b|after\b|as\b|amid\b|to \$?\d)[\w'"$]/.test(post));      // 4. "Tata AIA rejects a claim"
  }
  // { p, n, hits: [[words found, +1 or −1 or 0 (a neutral phrase, turned off or said again), the phrase of the list]] }
  function count(title, names, C) {
    const zh = chinese(title), nm = (names || []).map((n) => (zh ? fold(n) : n)), hits = [];
    const full = (zh ? fold(title) : title).replace(/’/g, "'");
    if ((zh ? C.noZh : C.noEn).some((r) => r.test(full))) return { p: 0, n: 0, hits };                          // a denial, or a robot's line with nothing but a price
    let t = about(asked(full), nm), p = 0, n = 0;
    for (const x of nm.filter(Boolean).sort((a, b) => b.length - a.length)) t = t.replace(called(x), (m) => "\u0002".repeat(m.length));      // the company's own name says nothing (Best Buy, 理想)
    if (isBank(nm) && (zh ? VOICE_ZH : VOICE).some((r) => r.test(t.replace(/\u0002+/g, "\u0002")))) return { p: 0, n: 0, hits };
    for (const q of zh ? C.zh : C.en) {
      let once = false;
      q.re.lastIndex = 0;
      for (const m of [...t.matchAll(q.re)]) {
        const at = m.index, w = m[0];
        if (!w.trim() || t.slice(at, at + w.length).includes("\u0000")) continue;
        const off = q.side !== 0 && ((zh ? C.notZh : C.notEn).test(t.slice(0, at).split("\u0000").pop()) || aside(t, at, w, zh));
        t = t.slice(0, at) + "\u0000".repeat(w.length) + t.slice(at + w.length);
        hits.push([w, off || once ? 0 : q.side, q.p]);                          // a phrase counts once per headline
        if (q.side && !off && !once) { if (q.side > 0) p++; else n++; once = true; }
      }
    }
    return { p, n, hits };
  }

  // ------------------------------------------------------------------ an analyst's new rating: the target price, and what the price did before
  // An upgrade says little without two facts beside it: the target price, and whether the price had already moved. The target is only what
  // the headline (or the article's sentence) states; nothing is guessed, and a price in another currency is not converted. No points.
  const RUN = 20, OLD = 10;                                                  // trading days before the action; the last close must be at most this many calendar days older than it
  // t: day numbers, c: closes with dividends taken off, day: the day of the action. { x, from, to } (first and last close) or null
  function before(t, c, day) {
    let i = (t || []).length - 1;
    while (i >= 0 && t[i] >= day) i--;
    return i >= RUN && day - t[i] <= OLD && c[i - RUN] > 0 && c[i] > 0 ? { x: c[i] / c[i - RUN] - 1, from: t[i - RUN], to: t[i] } : null;
  }
  const RANK = "(?:strong |conviction )?(?:buy|sell|hold|neutral|overweight|underweight|outperform|underperform|equal[- ]?weight|(?:market|sector|peer)[- ]perform|in[- ]line|reduce|accumulate|add)";
  // a credit rating, a program's rating and a fund's ESG mark are other things: they come without a target price
  const NO_EN = /\b(?:credit|debt|bonds?|junk|notch|moody'?s?|fitch|am best|dbrs|s&p|downgrade watch|esg|zacks|weiss|wall street zen|a[a+-]{1,2}[123]?|b{2,3}[+-]?|baa?\d)(?![\w-])/i;
  const NO_ZH = zhRe("ESG|信用|主体|标普|标准普尔|穆迪|惠誉|惠譽|债|评级(?:观察|展望|占比|机构)|展望(?:负面|正面|稳定)|负面展望|贷款");
  const EN = [
    [new RegExp(`(?:\\u0002|stock|shares|rating)(?:'s)?(?:(?!\\b(?:as|after|amid|and|with|when)\\b)[^.\\u0002]){0,25}?\\b(up|down)graded\\b(?=.{0,40}?\\bto\\b.{0,12}?\\b${RANK}\\b|.{0,30}?\\b(?:by|at)\\b.{0,12}?\\b${BANK}\\b)`, "i"), 0],
    [/\u0002(?:'s)? (?:stock|shares) (?:gets? |is |was |are |were |sees? )?(?:double[- ])?(up|down)graded?\b/i, 0],
    [new RegExp(`\\b${BANK}(?:'s)?(?: research| securities| capital(?: markets)?)?(?: rating)? (?:double[- ])?(up|down)grades?\\b(?! (?:cycle|watch))`, "i"), 1],
    [new RegExp(`\\b${BANK}(?: just| has| have)? (?:double[- ])?(up|down)graded\\b(?=[^.]{0,30}\u0002)`, "i"), 0],
    [new RegExp(`(?:\\u0002|stock|shares)(?:'s)?(?: rating)? (?:is |was |gets |has been )?(raised|lifted|boosted|cut|lowered|reduced|slashed) to ["'“‘]?${RANK}\\b`, "i"), 0],
    [new RegExp(`\\b${BANK} (raises|lifts|cuts|lowers) \\u0002[^.$]{0,25}? to ["'“‘]?${RANK}\\b`, "i"), 0],
  ];
  const UPZH = "上调|调升|调高|上修|(?<![提抬上跃躍攀飙飆回急骤驟晋晉爬拉推])升(?!幅|本|值)", DNZH = "下调|调降|调低|下修|(?<![下回急骤驟])降(?!幅|本|价|價|息|低)", RZH = "(?:强力|强烈)?(?:买入|买进|增持|增加|跑赢|优于大市|中性|持有|与大市同步|同步大市|沽售|卖出|减持|跑输|落后大市|推荐|谨慎推荐|区间操作|收集|超配|标配|低配)", GAP = "(?:(?!目标|预测|预期|预估|指引|盈利|评级|维持|重申|[;；|｜。]).)", STILL = "(?:(?!目标|评级|将|调|升|降|维持|重申|[;；|｜。]).)";
  const ZH = [
    [zhRe(`(${UPZH}|${DNZH})(?:至|到)?(${GAP}{0,16}?)评级`), 2],                      // 上调美团评级, 降X评级至"中性"
    [zhRe(`\u0002(?:${STILL}{0,8}?)评级(?:(?![，,\\s])${GAP}){0,14}?(${UPZH}|${DNZH})(?!目标|${GAP}{0,3}目标)`), 0],      // 福耀玻璃A股评级上调至买进
    [zhRe(`\u0002.*[，,\\s]评级(${UPZH}|${DNZH})(?:至|到|为)`), 0],                      // 上调康卡斯特目标价至34美元，评级升至"增持"
    [zhRe(`\u0002(?:${STILL}{0,4}?)(${UPZH}|${DNZH})(?:至|到|为)["'“”‘「『]?${RZH}`), 0],      // 宁德时代下调至“中性”评级
    [zhRe(`\u0002.*[^\u0002](${UPZH}|${DNZH})评级`), 0],                                 // 网飞遭Piper Sandler下调评级
    [zhRe(`(${UPZH}|${DNZH})(${GAP}{0,16}?)(?:至|到|为)["'“”‘「『]?${RZH}`), 2],        // 升腾讯至"买入"
  ];
  const CUR = [["HK\\$|港元|港币|港幣", "HK$"], ["US\\$|美元|美金", "US$"], ["人民币|人民幣|RMB|CNY|元人民币|元人民幣", "RMB "], ["C\\$|加元", "C$"], ["A\\$|澳元", "A$"], ["€|欧元|歐元", "€"], ["£|英镑|英鎊", "£"], ["日元|日圆|日圓", "JPY "], ["新台币|新台幣|台币|台幣|NT\\$", "NT$"], ["\\$", "$"], ["元", "元"]];
  const ANY = CUR.map(([p]) => p).join("|"), SUM = `(?:(${ANY})\\s?)?(\\d[\\d,]*(?:\\.\\d+)?)(?![\\d,.]*\\s?[%％倍])\\s?(元人民币|元人民幣|${ANY})?`;
  // the target price as the headline writes it: "US$520"; "" when it names none, null when it names several and none of them clearly
  function aimed(t, market) {
    const zh = chinese(t), out = [];
    const put = (m) => { const c = m[1] || m[3]; if (!c && !zh) return; const k = c && CUR.find(([p]) => new RegExp(`^(?:${p})$`).test(c)); let s = k ? k[1] : ""; if (s === "$" && market === "US") s = "US$"; out.push(s === "元" || !s ? `${m[2]}${s}` : s + m[2]); };
    const after = zh ? zhRe(`目标价`, "g") : /\b(?:price )?(?:target|pt|objective)s?\b/gi;
    for (const m of t.matchAll(after)) {
      const rest = t.slice(m.index + m[0].length).split(zh ? /[;；|｜。]/ : /;|\.\s/)[0].slice(0, zh ? 34 : 60);
      const lead = t.slice(0, m.index);
      if (zh ? !zhRe(`(?:^|[^\\u4e00-\\u9fff]|[及和其并兼的予]|将|[HA]股|${UPZH}|${DNZH})$`).test(lead) : /\b(?:raises?|cuts?|lowers?|lifts?|hikes?|boosts?|trims?|slashes) (?!its|the|their|stock|share)[A-Z][^\u0002]{0,25}$/.test(lead)) continue;      // "升宇树目标价": another company's target
      const to = new RegExp((zh ? "(?:至|到|为|為|升|降|看|见|見|喊)" : "\\bto ") + SUM, "i").exec(rest), first = new RegExp(SUM, "i").exec(rest.slice(0, zh ? 14 : 40));
      if (to && (to[1] || to[3] || zh)) put(to); else if (first && (first[1] || first[3])) put(first);
      if (!zh) { const b = new RegExp(`${SUM}\\s$`, "i").exec(t.slice(0, m.index)); if (b && b[1]) put(b); }              // "a $520 price target"
    }
    const one = [...new Set(out)];
    if (one.length > 1) return null;
    // the mainland share of a Hong Kong company has a target of its own, in yuan
    return one[0] && zh && /A股/.test(t) && !/H股/.test(t) ? `${one[0].replace(/^([\d,.]+)元$/, "RMB $1")} (A share)` : one[0] || "";
  }
  // is this headline about an analyst's better or worse rating of this company? { k: "up" or "down", aim } or null
  function graded(title, names, market) {
    const zh = chinese(title), t0 = (zh ? (q) => q : asked)(title.replace(/’/g, "'").replace(zhRe("^(?:大行评级|研报掘金|券商评级|机构评级|大行报告|壹评级)[^|｜丨]{0,4}[|｜丨]"), "")).replace(zhRe("(?:券商|大行|机构)评级(?:观察|一览)?$"), "");
    let t = t0;
    for (const x of (names || []).filter((n) => n && n.length > 1).sort((a, b) => b.length - a.length)) t = t.replace(called(x), "\u0002");
    if (!t.includes("\u0002") || (zh ? NO_ZH : NO_EN).test(t.replace(/\u0002/g, ""))) return null;
    for (const part of t.split(zh ? /[;；。]|丨|\||｜/ : /\s*(?:[;|]|[.!]\s|\b(?:while|but|though|whereas)\b)\s*/i)) for (const [re, how] of zh ? ZH : EN) {
      const m = re.exec(part);
      if (!m) continue;
      const head = part.slice(0, m.index), tail = part.slice(m.index);
      // how 1: "JPMorgan upgrades X" and "after a JPMorgan upgrade": X must be named behind the verb, or the noun must follow the name; the bank itself is not the one rated
      if (how === 1 && !(/grades\b/i.test(m[0]) ? tail.includes("\u0002") : head.includes("\u0002"))) continue;
      if (how === 2 && !m[2].includes("\u0002") && !zhRe("\u0002.{0,12}(?:获|被|遭).{0,12}$|将\u0002.{0,4}$").test(head)) continue;
      const up = zh ? zhRe(`^(?:${UPZH})$`).test(m[1]) : /^(?:up|raise|lift|boost)/i.test(m[1]);
      return { k: up ? "up" : "down", aim: aimed(t, market) };
    }
    return null;
  }
  const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  const mdy = (n, y) => { const d = new Date(n * 864e5); return `${MON[d.getUTCMonth()]} ${d.getUTCDate()}${y ? `, ${d.getUTCFullYear()}` : ""}`; };
  // [pro, plain]: the return before the action, with its window
  function ran(q) {
    if (!q) return [`return over the ${RUN} trading days before: not known`, `what the price did in the ${RUN} trading days before: not known`];
    const v = Math.round(q.x * 1000) / 10, x = `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`, w = `close of ${mdy(q.from, mdy(q.from, 1).slice(-4) !== mdy(q.to, 1).slice(-4))} to close of ${mdy(q.to, 1)}`;
    return [`${x} over the ${RUN} trading days before (${w})`, `in the ${RUN} trading days before, the price did ${x} (${w})`];
  }
  // the line under a headline of the news list (x: { t, d, e, k, w }) that tells of an analyst's new rating: [pro, plain], or null.
  // P: { t, c } daily closes with dividends taken off; null: there are none; undefined: not loaded yet, so nothing is said about them
  function headNote(x, names, market, P) {
    const g = x.w && "aro".includes(x.k) ? graded(x.t, names, market) : null;
    if (!g) return null;
    const day = x.e ? x.d.slice(0, 10) : new Date(x.d).toLocaleDateString("en-CA", { timeZone: market === "HK" ? "Asia/Hong_Kong" : "America/New_York" });
    const aim = g.aim === null ? ["target not clear from the headline", "the target price isn't clear from the headline"] : g.aim ? [`target given: ${g.aim}`, `target price given: ${g.aim}`] : ["the headline gives no target", "the headline gives no target price"];
    const q = P === undefined ? null : ran(P && before(P.t, P.c, Math.round(Date.parse(day) / 864e5)));
    return [0, 1].map((i) => `${[["Analyst upgrade", "Analysts think better of it"], ["Analyst downgrade", "Analysts think less of it"]][g.k === "up" ? 0 : 1][i]}: ${aim[i]}${q ? `; ${q[i]}` : ""}`);
  }

  // ------------------------------------------------------------------ all headlines of one stock or fund
  const secs = (iso) => Date.parse(iso) / 1000;
  const tone = (p, n) => (p + n ? (p - n) / (p + n) : 0), steady = (p, n) => (p - n) / (p + n + 2);
  // bad news found by key words (engine/headlines.py) as headlines; analysts' actions have a term of their own
  const events = (list) => (list || []).filter((e) => !e.firm && e.t).map((e) => ({ t: e.t, s: /investing\.com/.test(e.u || "") ? "Investing.com" : "Defense World", d: `${e.d}T00:00Z`, u: e.u, k: "a", w: 1 }));
  // One story counts once: headlines are about the same story when they share enough words (the company's own name left out): in English at
  // least 3 words of 4 letters or more, in Chinese 4 pairs of characters, and at least 40% of the shorter headline
  const COMMON = new Set("after amid also and are because been before being but could does down during first following from have here heres into just know last like make many more most much need next only other over said says share shares should since some still stock stocks than that their them then there these they this those today under week were what when where which while will with would year years your".split(" "));
  function gist(title, names) {
    const zh = chinese(title); let t = (zh ? fold(title) : title).replace(/’/g, "'");
    for (const x of (names || []).filter(Boolean).map((n) => (zh ? fold(n) : n)).sort((a, b) => b.length - a.length)) t = t.replace(called(x), " ");
    t = t.toLowerCase();
    const out = new Set();
    if (zh) for (const run of t.match(/[\u4e00-\u9fff]+/g) || []) for (let i = 0; i + 1 < run.length; i++) out.add(run.slice(i, i + 2));
    else for (const x of t.match(/[a-z][a-z'-]{3,}/g) || []) if (!COMMON.has(x)) out.add(x.replace(/'s$/, ""));
    return { zh, out };
  }
  function sameStory(a, b) {
    if (a.zh !== b.zh) return false;
    let k = 0;
    for (const x of a.out) if (b.out.has(x)) k++;
    return k >= (a.zh ? 4 : 3) && k >= 0.4 * Math.min(a.out.size, b.out.size);
  }
  // items: of news/<id>.json; only stories about it (w 1) by newsrooms, the company or official bodies; since: day number, its own day not included
  function headlines(items, names, C, since, now) {
    const seen = new Set(), told = [], times = {}, out = { p: 0, n: 0, of: 0, list: [] };
    for (const x of items || []) {
      if (!x.w || !"aro".includes(x.k) || secs(x.d) > now || Math.floor(secs(x.d) / 86400) <= since) continue;
      const key = x.t.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      if (++out.of > MAX) { out.of = MAX; break; }
      const hits = count(x.t, names, C).hits.filter((h) => h[1]);
      if (!hits.length) continue;
      const g = gist(x.t, names), again = told.some((q) => sameStory(q, g));                     // the newest headline of a story speaks for it
      if (!again) told.push(g);
      const one = { t: x.t, s: x.s, d: x.d, u: x.u, p: 0, n: 0, hits: [] };                       // hits: [words, +1 or −1, 1 when it counts]
      for (const [w, side, p] of hits) {
        const counts = !again && (times[p] || 0) < SAME;
        if (counts) { times[p] = (times[p] || 0) + 1; if (side > 0) one.p++; else one.n++; }
        one.hits.push([w, side, counts ? 1 : 0]);
      }
      out.p += one.p; out.n += one.n;
      out.list.push(one);
    }
    return out;
  }
  // hr: [[hour number, stories first seen in it], …]; full: share of the last 30 days that was read
  function volume(hr, now, full) {
    const h = Math.floor(now / H), sum = (n) => (hr || []).reduce((s, [k, c]) => (k > h - n && k <= h ? s + c : s), 0), last = sum(24), month = sum(24 * DAYS);
    return { last, month, v: full >= READY && month > 0 ? last / (month / DAYS) : null };
  }
  const balance = (u, d) => (u - d) / (u + d + 1);
  const loud = (v) => (v === null || v === undefined ? 0.75 : clamp(0.5 + v / 4, 0.5, 1));

  // ------------------------------------------------------------------ the points
  // x: { p, n, v, up, down, raised, cut, k, e, b, r, m }. Returns { score, sum, terms: { name: points } }
  function points(x) {
    const z = (q) => q || 0, terms = { tone: W.tone * steady(z(x.p), z(x.n)) * loud(x.v), analysts: W.analysts * balance(z(x.up), z(x.down)), targets: W.targets * balance(z(x.raised), z(x.cut)),
                    confirm: W.confirm * z(x.k), event: W.event * z(x.e), bad: W.bad * z(x.b), results: W.results * z(x.r), market: W.market * z(x.m) };
    for (const k of Object.keys(terms)) terms[k] = Math.round(terms[k] * 100) / 100 + 0;                  // points with two decimals, as the page shows them
    const sum = Math.round(100 * Object.values(terms).reduce((s, q) => s + q, W.neutral)) / 100;
    return { score: clamp(sum, 0, W.most), sum, terms };
  }

  const API = { W, MAX, SAME, READY, DAYS, setSimple, fold, compile, count, about, asked, events, sameStory, gist, headlines, volume, tone, steady, balance, loud, points, RUN, before, graded, ran, headNote };
  if (node) {
    const fs = require("fs"), path = require("path"), read = (f) => JSON.parse(fs.readFileSync(path.join(__dirname, f), "utf8"));
    setSimple(read("t2s.json"));
    // a file that is no longer valid stops nothing: no word counts until it is repaired, and the log says so
    API.words = () => {
      let w = null;
      try { w = read("news_words.json"); } catch (e) { console.error(`site/news_words.json can't be read, so no word counts: ${e.message}`); }
      const none = { positive: [], negative: [], neutral: [], turned_off_by: [], cancels_headline: [] }, C = compile({ en: Object.assign({}, none, (w || {}).en), zh: Object.assign({}, none, (w || {}).zh), version: (w || {}).version });
      if (C.bad.length) console.error(`site/news_words.json: left out, not readable: ${C.bad.join(" / ")}`);
      return C;
    };
    module.exports = API;
  } else window.NEWSMATH = API;
})();
