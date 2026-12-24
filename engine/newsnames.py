"""Which stocks and funds is a headline about? Fixed rules, no AI: official names, everyday names (site/news_names.txt), tickers,
stock codes, Chinese names (traditional and simplified) and, for names that are also ordinary words, what must or must not be in
the same headline. Used by the news collector (engine/newsfeed.py). Standard library only."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from . import names as N

SITE = Path(__file__).resolve().parents[1] / "site"
_T2S = json.loads((SITE / "t2s.json").read_text(encoding="utf-8"))
TO_SIMPLE = str.maketrans(_T2S["t"], _T2S["s"])
CJK = N.HAS_CJK


def fold(s: str) -> str:
    """Traditional characters to simplified ones, one for one (騰訊 → 腾讯), so one name finds both."""
    return s.translate(TO_SIMPLE)


def plain(s: str) -> str:
    """A headline ready for matching: full-width signs, accents, curly quotes and trade marks made plain, spaces tidied."""
    s = unicodedata.normalize("NFKC", re.sub("[™®©℠]", "", s or ""))
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn") if re.search("[\u00c0-\u024f]", s) else s
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')).strip()


# ------------------------------------------------------------------ the publisher's name at the end of a title
def _letters(s: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]", "", fold(s.lower()))


SECTION = re.compile(fold(r"(?:財經|新聞|國際|科技|產經|要聞|股市|證券|港股|美股|台股|即時|焦點|理財|房產|汽車|生活|兩岸|全球|熱點|公司|產業|市場)(?:新聞|頻道|中心|網)?"))


def _is_publisher(part: str, outlet: str, domain: str) -> bool:
    a, o, d = _letters(part), _letters(outlet or ""), _letters(re.sub(r"^www\.|\.(com|co|net|org|gov|edu|tv|cn|hk|tw|uk|au|in|ca|sg)\b", "", domain or ""))
    return bool(a) and len(a) <= 60 and (a in d or a in o or (len(d) >= 5 and d in a) or (len(o) >= (3 if CJK.search(o) else 4) and o in a) or bool(SECTION.fullmatch(fold(part.strip()))))


def headline(title: str, outlet: str = "", domain: str = "") -> str:
    """The title without the publisher's name and the site's section names behind it ("… | The Motley Fool", "… - AOL", "…_中金在线")."""
    t = re.sub(r"\s+", " ", title or "").strip()
    while True:
        cut = max(t.rfind(c) for c in "|_｜")
        if cut > 0:
            head = t[:cut].rstrip(" -–—|_｜")
            if len(head) >= (8 if CJK.search(head) else 20) or _is_publisher(t[cut + 1:], outlet, domain):
                t = head
                continue
        m = re.match(r"(.{6,}?)\s*[-–—]\s*([^-–—]{2,60})$", t)
        if m and _is_publisher(m.group(2), outlet, domain):
            t = m.group(1).rstrip(" -–—|")
            continue
        return t


# ------------------------------------------------------------------ rules for what kind of page it is
# pages that are not news: quote pages, coupons, job adverts, horoscopes, download pages
NOT_NEWS = re.compile(r"stock price,? (?:&? ?news|quote|live|today)|\bclass [a-c] \(|购车指南|\bsave \$\d+|\$\d+ (?:off|saving|discount)\b|\bnow (?:only |just )?\$[\d,.]+ [-–—]|share price (?:live|today|,)|stock quote\b|\bquotes? & chart|最新价格.*行情|行情_走势|走势图|股吧|"
                      r"\bRNS announcements\b|\bcoupons?\b|promo codes?|discount codes?|horoscope|obituar|\bjob(?:s)? (?:at|in|opening)|\badjuster - |"
                      r"\bcrossword\b|\bwordle\b|\bhow to watch\b|\bbest deals\b|where to buy|下载_|官方下载|报价以及|怎么样\?|说明书|"
                      r"\b(?:shares?|adrs?) - (?:transaction|total voting)|total voting rights|net asset value\(s\)|form 8\.[35]|个股报价|個股報價|- udn部落格|^[A-Z.]{1,6} - .{2,60} Analysis$|stock quotes?, company news|airline profile$|forum discussion|stock price, share price|\bstore hours\b|\bstores? (?:open|closed) on (?:christmas|thanksgiving|new year)|^[\w .,&'-]+ \([\u4e00-\u9fff]+\)$|holding\(s\) in company|transaction in own shares", re.I)
NOT_NEWS_LINK = re.compile(r"/(?:jobs?|careers?|coupons?|promo|horoscopes?|sports?|recipes?|obituar\w*|games?|video-?games|puzzles|shopping|dy/article|quote|quotes|symbol|market-activity)/", re.I)
# written by a program or sent out in bulk: shown apart, never counted
AUTOMATIC = re.compile(r"\b(?:shares? (?:sold|acquired|bought|purchased) by|(?:stake|position|holdings?|stock position) (?:raised|lifted|trimmed|lessened|boosted|cut|lowered|increased|decreased|reduced|grown) by|"
                       r"shares? gap (?:up|down)|trading (?:up|down) [\d.]+%|\((?:nyse|nasdaq)[^)]*\).{0,30}(?:hits?|reaches|sets) new (?:52-week|12-month|1-year) (?:high|low)|crosses (?:above|below) .{0,30}moving average|"
                       r"(?:short interest|critical (?:survey|contrast|analysis)|head[- ]to[- ]head (?:analysis|survey|review|contrast|comparison))[ :]|(?:llc|l\.?p\.?|ltd\.?|advisors?|advisers|partners|wealth|management|trust co\w*) invests? \$[\d.,]+ (?:million |thousand )?in |sells? [\d,]+ shares of|insider selling:|"
                       r"(?:investors?|shareholders?|lawsuit|class action|stockholder|deadline|fraud) (?:alert|notice|reminder|deadline|investigation)|investigation alert|investigates (?:the )?(?:merger|proposed)|equity action|investors? (?:with|who) (?:substantial |suffered )?loss|"
                       r"class action (?:lawsuit|filed|has been filed)|securities (?:fraud|class action)|law (?:firm|offices)|rosen|pomerantz|levi & korsinsky|bronstein|faruqi|hagens berman|kessler topaz|glancy|schall law|"
                       r"market (?:size|report|outlook|forecast|to (?:reach|surpass|hit)) .{0,60}(?:cagr|by 20\d\d)|\bcagr\b)", re.I)

# the same in Chinese, for a headline in simplified characters with plain signs (see plain and fold). A line with a price, a turnover or a
# flow of money and nothing else is written by a program; with a reason behind it ("…涨超4% 小摩看好…") it stays an article
_N, _U = r"\d[\d.,]*", r"(?:万|亿)?(?:美元|港元|港币|元|股|手)"
_ALSO = rf"(?:报(?:收|价)?于?{_N}{_U}|现报{_N}{_U}|(?:全天|总)?成交(?:额|金额|量)?(?:为|达|约)?{_N}{_U}|换手率{_N}%|总?市值{_N}{_U}|(?:近\d+日|当日)?主力(?:资金)?(?:合计)?净流[入出](?:-?{_N}{_U})?|振幅{_N}%)"
AUTOMATIC_ZH = re.compile("|".join([
    rf"^[^,:;!?|]{{2,45}}?(?:收盘|开盘|盘中|盘前|盘后|早盘|午后|尾盘|收|现)?(?:[上下]?[涨跌升]幅?(?:超|逾|近|约)?{_N}%|收平|持平|平开|平盘|微[涨跌]{_N}%)(?:[ ,]*{_ALSO})+$",
    r"倍做[多空].{0,14}ETF.{0,4}(?:收|开盘)|每日[\d.两]*倍做[多空]",                                                  # funds that move two or three times as much
    r"重仓股[^,]{2,14}(?:持平|平盘|(?:开盘)?[涨跌]\d)|前十大重仓股占比|申赎清单|(?:ETF|基金|联接|债券|混合|指数)[A-Z]?(?:单位)?净值(?:上涨|下跌|增长)?[\d.]*%?$",
    rf"大宗交易(?:平台)?(?:折价|溢价|平价|合计)?成交|(?:现|发生)\d+笔大宗交易|获融资(?:净)?买入{_N}|融资融券余额",
    r"主力资金净流[入出].{0,12}(?:近\d+日|大盘|估值)|近\d+日.{0,24}(?:大盘|主力资金)|(?:连续|近)\d+个交易日主力资金(?:连续)?净流[入出],?合计[\d.]+(?:万|亿)元$",
    rf"(?:概念|行业|板块)[^,]{{0,6}}净流[入出](?:资金)?{_N}(?:万|亿)元,|持仓量较前一?日|持股比例于\d+月\d+日从{_N}%",
    r"(?:价格|金价)今天多少(?:钱)?一克|\d+日涨停分析|共\d+股连[涨跌]\d+天",
    r"证券变动(?:的)?月报表|翌日披露报表|代表委任表格|登记(?:股东|持有人)[之的]?(?:通知)?(?:信函|函件)"]))                       # forms every company of Hong Kong sends in


def automatic(title: str) -> bool:
    """Written by a program or sent out in bulk."""
    return bool(AUTOMATIC.search(title) or CJK.search(title) and AUTOMATIC_ZH.search(fold(plain(title))))


# a word that says "business" or "the share", for general newspapers and for names that need it
BUSINESS = re.compile(r"\b(?:stocks?|shares?|shareholders?|investors?|earnings|revenues?|profits?|sales|results|quarter(?:ly)?|forecasts?|outlook|guidance|dividends?|buybacks?|ipo|listing|valuation|market (?:cap|value)|"
                      r"ceo|cfo|chair(?:man|woman)?|boss|executives?|lawsuits?|sues?|sued|suing|court|judge|probe[sd]?|investigat\w+|antitrust|monopoly|regulators?|ftc|sec|doj|fda|settle\w*|fine[sd]|penalty|"
                      r"layoffs?|lays? off|job cuts|cuts? (?:\w+ )?jobs|hiring|workers|union|strikes?|deals?|acqui\w+|merge\w*|takeover|bids?|buys?|sells?|stake|invest\w*|funding|bonds?|debt|loans?|"
                      r"recall\w*|outage|breach|hack\w*|tariffs?|export\w*|bans?|banned|supply|suppl(?:y|ier)s?|orders?|contract|partner\w*|launch\w*|unveil\w*|plants?|factor(?:y|ies)|production|deliver(?:y|ies)|chips?|"
                      r"billion|million|trillion|bn|percent|upgrades?|downgrades?|analysts?|wall street|nasdaq|nyse|s&p|dow|prices?|price hike|raises?|cuts?|demand|expan\w+|clos(?:es?|ing|ure)|bankrupt\w*)\b|[%$€£]\s?\d|\d\s?%", re.I)
BUSINESS_ZH = re.compile(fold("股|漲|跌|升逾|降價|業績|財報|營收|收入|利潤|淨利|盈利|虧|市值|評級|目標價|買入|增持|減持|回購|收購|併購|上市|訂單|融資|投資|注資|裁員|罰|訴|調查|監管|反壟斷|CEO|董事|高管|總裁|發布|推出|億|萬輛|合作|關稅|出口|芯片|晶片|銷量|銷售|"
                              "交付|量產|產能|工廠|供應|客戶|牌照|審批|獲批|臨床|美股|港股|A股|大行|券商|分析師|指數|基金|債|息|召回|專利|停產|漲價|提價|清盤|重組|分拆"))
FUND_WORD = re.compile(r"\b(?:etfs?|funds?|index|dividends?|yields?|invest\w*|portfolio|buy|hold|retire\w*|leveraged|expense ratio|shares|stock|vs\.?|treasur\w+|bonds?|outperform\w*|returns?|s&p|nasdaq|inflows?|outflows?)\b", re.I)
SHARE_ZH = re.compile("股|涨|跌|市值|财报|业绩|评级|目标价|买入|美股|升|挫|收盘|盘前|盘后")

# "JPMorgan sees…", "…: Morgan Stanley", "upgraded at Goldman": a bank's opinion about something else, not news about the bank
BANK_SAYS = re.compile(r"\s*(?:asset management|investment management|private bank|research|global \w+)?\s*(?:'s? (?:[\w.-]+ ){1,3})?(?::|\bjoins? .{0,40}(?:bullish|bearish)|\b(?:says?|sees?|expects?|predicts?|warns?|forecasts?|thinks|likes?|reiterates?|maintains?|recommends?|initiates?|upgrade[sd]?|downgrade[sd]?|names?|picks?|turns?|strategists?|analysts?|economists?|"
                       r"raises? (?:price )?targets?|(?:raises?|cuts?|lifts?|lowers?|hikes?|trims?|boosts?|ups) (?:its |their )?(?:[\w&.'-]+ ){0,4}(?:price target|target|rating|forecasts?|estimates?|outlook|gdp|view|call|odds)|"
                       r"survey|research|note|report|poll|data shows?)\b)", re.I)
BANK_BEFORE = re.compile(r"(?::|\b(?:says?|according to|(?:up|down)graded (?:at|by|to \w+ (?:at|by))|initiated (?:at|by)|rated \w+ (?:at|by)|target (?:raised|cut|lowered|lifted) (?:to \S+ )?(?:at|by)|coverage (?:at|by)|"
                         r"(?:raised|lowered|cut|lifted) (?:to \S+ )?by|economists? at|analysts? at|strategists? at|conference|by)) (?:the )?$", re.I)
OWN_NEWS = re.compile(r"\s*(?:'s)?\s*(?:\w+ ){0,3}(?:jobs|staff|workforce|bonus\w*|pay|own|dividends?|earnings|profits?|revenue|results|shares|stock|ceo|layoffs|branch\w*|lawsuit|sued|fined?|settle\w*|deposits?|fees?|buyback|acqui\w+|to (?:buy|acquire|sell|cut|open|close|pay|hire|launch))\b", re.I)
ZH_SAYS = re.compile(r"\s*(?:[:：]|(?:证券|国际)?(?:" + fold(N.ZH_SPEECH.pattern).split("(?:", 1)[1].rstrip(")") + r"|上调|下调|予|降|升(?!逾|近)|续予|重申|将|称|警告|唱))")
ZH_ANALYST = re.compile(rf"(?!公告|澄清|回应|调查|银行|集团|控股|投信|中国|香港|宣布|计划|预计|董事|行长|总裁|股东|股价|业绩|中期|全年|首|前|年|净|派|发行|完成|子公司|附属|拟|获|[一二三四]季|[AH]股)[{N.CJK}]{{2,3}}[:：](?!.{{0,40}}(?:廉洁|文化|党建|财富管理|数字员工|本公司|公司境))")
# a broker's paper about another company ("洁特生物:国联民生证券承销保荐有限公司关于…"), its visit to one, its service for a fund: not about the broker
ZH_SPONSOR = re.compile("(?:证券)?(?:承销保荐)?(?:股份|有限责任)*(?:有限)?(?:责任)?公司关于")
ZH_HELPER = re.compile("机构(?:投资者)?(?:的)?调研|流动性服务商|销售机构|代销机构")
ZH_ROLE = re.compile(fold(N.ZH_ROLE.pattern))
ZH_BY = re.compile(r"(?:获|遭|被|据|来源|来自|:)\s*$")

# "登陆港交所", "港交所上市": another company's listing or holding, for which the exchange is only the place
LISTING = re.compile("(?:登陆|递表|冲刺|闯关|敲钟|通过|叩响|挂牌|申请|向|在|于|赴|转战|回归?)(?:香港交易所|港交所)|(?:香港交易所|港交所)(?:主板|IPO|再度|成功|正式|今日|二次)?(?:上市(?!公司|规则|交易|机制|改革|制度)|挂牌|聆讯|递表|递交|首日|发售|通过|信息显示|IPO)")

# the same company listed twice: what is written about one is news for both
TWINS = [("HK:0005", "US:HSBC"), ("HK:9618", "US:JD"), ("HK:9961", "US:TCOM"), ("HK:2423", "US:BEKE"), ("HK:1179", "US:HTHT"), ("HK:2378", "US:PUK"),
         ("HK:4333", "US:CSCO"), ("HK:4335", "US:INTC"), ("HK:4336", "US:AMAT"), ("HK:6160", "US:ONC"), ("HK:1698", "US:TME"), ("HK:0019", "HK:0087")]
TWIN = {}
for _a, _b in TWINS:
    TWIN.setdefault(_a, []).append(_b)
    TWIN.setdefault(_b, []).append(_a)

# short Chinese names that also turn up inside other words (增长和 is no 长和, 高通胀 no 高通) or inside the name of another company
# (圆美光电 is no 美光): (name, what may not stand before it, what may not follow, what must be somewhere in the headline).
# Before: single signs, or with "|" whole words. After and "must be there": search patterns, all in simplified characters.
TRAPS = {name: (re.compile(f"(?:{before})$" if "|" in before else f"[{before}]$") if before else None, re.compile(after) if after else None, re.compile(must) if must else None) for name, before, after, must in [
    ("长和", "增成生校院部市行局会处队团董事省县区科所站班组船厂家社酋司委延机", "", ""), ("长实", "成增生形秒津", "现|施|习|践|体|况|短|律师|录", ""), ("长建", "增成", "议|设", ""),
    ("中电", "集|其|国|台|股》", "科|港|联|建|投|光|熊|鑫|信|子|动|价|网|力|视|影|池|华|环|兴|金|云|产|气|机|器|电|装|洲际|富伦|防务|新能|材|缆|二|十", ""), ("电盈", "", "利|余|亏", ""),
    ("港铁", "沧堤昆", "路(?!有限|公司)|矿|砂|水", ""), ("中集", "盘|片|立|分化|空|集|其", "体|成|合|团(?!股|\\(|H)|群|结|资|权|市|约|束|采|中", ""), ("吉利", "不大", "是|数|话|号码|德", ""),
    ("国航", "中美各外我德法英韩泰两多全本他", "天|母|海|道|线|班|管|远(?:洋|\\()", ""), ("南航", "越海湖河云西江", "线|道|天", ""), ("东航", "中京华山广远", "运|道|线|天|班", ""),
    ("国药", "中|美|外|德|各|韩|同仁堂|世纪", "企|品|监|物|店|房|局|典|妆|业|国造|准字|现代|科技|太极|集团|国际|一致|股份", ""), ("石药", "基", "景峰|创新", ""), ("友邦", "平洋", "(?!保险|人寿|集团|健康|香港|控股|中国|\\W).{0,12}(?:外交|邦交|总统|建交)|(?:医疗)?合作", ""),
    ("国泰", "江苏", "君安|海通|金|人寿|世华|基金|证|民安|领|租赁|集团|中证|黄金|纳指|半导体|产险|财险|投信|台大|永续|建设|医院|智能|卓越|航空航天", "航|客机|飞机|货机|舱|贵宾|载客|客量|客运|货运|里数|亚洲万里通|港龙|附加费|00293|293\\.HK|港铁|太古|杰出运动员|旅客|乘客|票价|机票|机师|机队"),
    ("海信", "上山", "息|托|用|贷|访|号|奥|视像|网络科技|宽带", ""), ("众安", "公大群民", "全|排|置|装|危|集团|定|心|智慧", ""), ("中芯", "其", "片|粒|聚源", ""), ("中免", "", "费|税|疫|责|除|于|不|去", ""),
    ("中车", "途其手集空", "辆|型|企|险|位|道|主|间|展|市|载|队|轮|祸|内|身|门|厢|灯", ""), ("中铝", "其高初", "价|材|土|锭|箔|合金|板|国际|联|集团", ""), ("京东", "南北东", "路|城|京|部|站|区|方|健康|物流|工业", ""),
    ("万科", "0123456789十百千两多数", "技|研|学|海外", ""), ("美图", "唯欧绿s", "片|书|鉴|案|景", ""), ("美团", "", "队|体(?!系)", ""), ("百度", "0-9一二三四五六七八九十两几数破", "", ""), ("六福", "金周尊", "村|万怡|营运|居|客栈", ""),
    ("美光", "欧华优北南中完唯圆", "伏|照|刻|鲜|线|学|环|彩", ""), ("高通", "", "胀|货|量|过|道|缩|报|关|行|联|俱|透", ""), ("联想", "", "到|起|力|一下|至|词|空间|记忆|\\?", ""), ("征程", "新长", r"(?!\s?\d)", ""), ("可灵", "", "活|敏|魂", ""), ("康方", "健", "面|案|式|向|法", ""),
    ("国浩", "中", "律", ""), ("平保", "公水和太", "护|障|证|持|留|险|温", ""), ("农行", "", "业", ""), ("苹果", "漠糖毒宁川台苏士", "期货|价格|树|汁|园|种植|产业|醋|合约|主力|产区|干|:整体|酸|肌|派|果|农|现货|冷库", ""),
    ("超微", "美", "型|电脑|粉|小|观|创|距|软|米|细|.{0,14}(?:服务器|伺服器|走私|PB)", ""), ("礼来", "大厚豪贺好送献", "袭|啦|了|临|自|啰|喽", ""), ("威高", "荣", "骨科|国际|血净|生科", ""), ("威胜", "", "信息", ""), ("儒意", "", "电影", ""), ("潍柴", "", "重机|雷沃", ""), ("舜宇", "", "精工", ""),
    ("博通", "安", "股份|集成", ""), ("思科", "海科智", "技|瑞|创|里", ""), ("强生", "九自富", "物|控制", ""), ("诺华", "美", "致远|诚信|基金", ""), ("福特", "阿赛", "罗|斯", ""), ("耐克", "狄", "特", ""), ("佳明", "", "集团", ""), ("索尼", "米猬", "克", ""), ("希尔顿", "丝", "头|黑德", ""), ("万豪", "", "宅", ""), ("保德信", "光大", "", ""),
    ("雷神", "", "科技|之锤", "弹|战斧|国防|军|防务|爱国者|雷达|武器|RTX|普惠|拦截|五角大楼|乌克兰"), ("保诚", "", "(?!人寿|保险|集团|基金经理).{0,8}(?:LOF|ETF|债券|混合|基金)", ""),
    ("龙湖", "", "区|镇|公园", ""), ("联塑", "溯", "", ""), ("泉峰", "", "汽车", ""), ("太平洋航运", "跨", "", ""), ("蔚来", "学", "", ""), ("渣打", "", ".{0,3}马拉松", ""), ("老铺", "", "(?!黄金)", ""), ("金界", "", "(?!控股)", ""), ("宏利", "", "基金", ""), ("贝壳", "", "类|粉|形|画|财经", ""),
    ("理想", "", "(?!汽车|L\\d|i\\d|MEGA|ONE|集团|智|AI|同学|\\(|-W|CEO)", ""), ("快手", "", "(?:菜|餐|早餐|料理)", ""), ("海尔", "上", "海", "")]}

# ---- a name that is only a part of another one: rules for every company
CITY = "北京|上海|天津|重庆|广州|深圳|成都|杭州|南京|武汉|苏州|西安|长沙|郑州|青岛|济南|宁波|厦门|福州|合肥|昆明|南昌|沈阳|大连|无锡|佛山|东莞|珠海|江苏|浙江|广东|山东|河北|河南|湖北|湖南|四川|福建|安徽|江西|陕西"
CODE_AFTER = re.compile(rf"(-[A-Z]{{1,3}}|[{N.CJK}A-Za-z]{{0,8}}) ?\((?:SH|SZ|BJ)?(\d{{4,6}})(?:\.[A-Z]{{2}})?\)")
LONG_BEFORE = re.compile(rf"(?:{CITY})(?:(?!公司|关于|终止|同意|增加|分行|[与和对向及在为由获的])[{N.CJK}]){{1,6}}$")
LONG_AFTER = re.compile("(?:股份|集团|控股|实业|科技|投资|发展|房地产|开发)*有限(?:责任)?公司")
FUND_AFTER = re.compile("(?:上证|中证|沪深|深证|创业板|科创|国证|标普|纳斯达克|纳指|恒生|道琼斯|MSCI|富时|中债|港股通).{0,24}?(?:ETF|LOF|联接|基金|混合|债券)|.{0,8}指数证券投资基金")
FUND_BEFORE = re.compile("(?:ETF|LOF|联接)[A-Z]?$")
# a fund on another part of the same index ("SPDR S&P 500 Growth ETF" is not SPY)
OTHER_FUND = re.compile(r"\s+(?:Growth|Value|ESG|Equal|High|Dividend|Top|Low|Momentum|Quality|Pure|Covered|Buffer|ex\b)[\w &-]*(?:ETF|Fund|Trust|Shares|\()")
# a person's first name before a name of one word: Klaus Schwab, Simon Cowell, Nicola Ferrari are people
GIVEN = re.compile(r"(?:^|[\s\"'(])(?:[A-Z]\.|Aaron|Adam|Alan|Albert|Alberta|Alberto|Alessandro|Alex|Alexander|Alice|Amanda|Amy|Andrea|Andreas|Andrew|Andy|Angela|Anna|Anne|Anthony|Antonio|Ashley|Barbara|Ben|Benjamin|Betty|Bob|Bobby|Brandon|Brian|Bruce|Bryan|Carlo|Carlos|Carol|Catherine|Christian|Christina|Christine|Christopher|"
                   r"Cynthia|Daniel|Dave|David|Debbie|Deborah|Dennis|Diane|Donna|Doug|Douglas|Edward|Elena|Elizabeth|Emily|Emma|Enzo|Eric|Erik|Evan|Fabio|Francesco|Francis|Frank|Gary|Giovanni|Giulia|Greg|Gregory|Hannah|Harry|Heather|Heidi|Helen|Henry|Holliday|Jacob|James|Jane|Janet|Jason|Jeff|Jeffrey|Jennifer|Jeremy|Jerry|Jessica|Jim|Joe|"
                   r"John|Jonathan|Joseph|Josh|Joshua|Juan|Julia|Julian|Julie|Justin|Karen|Karl|Kate|Katherine|Kathleen|Keith|Ken|Kenneth|Kevin|Kim|Klaus|Kyle|Larry|Laura|Lauren|Leo|Lewis|Linda|Lisa|Louis|Luca|Lucas|Marco|Margaret|Maria|Mario|Marie|Martha|Martin|Mary|Matt|Matteo|Matthew|Melissa|Michael|Michelle|Mike|Nancy|Nathan|"
                   r"Nicholas|Nick|Nicola|Nicole|Oliver|Olivia|Pamela|Patricia|Patrick|Paul|Peter|Phil|Philip|Rachel|Ralph|Raymond|Rebecca|Richard|Rob|Robert|Roger|Ronald|Ruth|Ryan|Samantha|Samuel|Sandra|Sara|Sarah|Scott|Sean|Sharon|Simon|Sofia|Sophie|Stefan|Stephanie|Stephen|Steve|Steven|Susan|Terry|Thomas|Tim|Timothy|Tina|Todd|"
                   r"Tom|Tony|Tyler|Valerie|Vincent|Wayne|William|Zoe) $")
# a company that starts with our name, or a word that makes the letters something else (CNC milling, CX-5461)
TICKER_IS_OTHER = re.compile(r"-\d|\s?(?:Vernova|HealthCare|Healthcare|医疗|Home\b|FOOD|Food)")
ZH_NO_TICKER = {"CNC", "KB", "SDS", "CCL", "TD", "CB", "CCI", "FXI", "CX", "HWM"}

NOT_A_TICKER = N.STOP_UPPER | {"TM", "SM", "LNG", "ICE", "USB", "EC", "MA", "PG", "CP", "BAC", "RSP", "ALL", "ARM", "MO", "DOV", "FAST", "LOW", "KEY", "ING", "HIG", "ES", "SAN", "EL", "ED", "SO", "SE", "RCL", "CMS", "CAT", "WELL", "BE",
                               "MET", "DTE", "ROP", "ECHO", "IR", "ADI", "ADP", "APP", "TEAM", "SNOW", "NET", "SHOP", "HOOD", "COIN", "SPOT", "DASH", "CARR", "KEYS", "FIX", "FLEX", "DIA", "TIP", "BIL", "QUAL", "SHY", "FAS", "USO", "SH", "TNA"}


def read_names(path: Path | None = None) -> dict[str, tuple[bool, list[str], re.Pattern | None, re.Pattern | None]]:
    """site/news_names.txt: id → (only these names, names, must be there, must not be there)."""
    out = {}

    def rule(s):
        s = s.strip()
        return None if not s else re.compile(fold(s[2:])) if s.startswith("c:") else re.compile(fold(s), re.I)
    for line in (path or SITE / "news_names.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        f = [x.strip() for x in re.split(r" \|(?= |$)", line)] + ["", "", ""]
        only = f[1].startswith("=")
        out[f[0]] = (only, [plain(x) for x in f[1].lstrip("=").split(";") if x.strip()], rule(f[2].replace("’", "'")), rule(f[3].replace("’", "'")))
    return out


def _official(name: str) -> list[str]:
    s = re.sub(r"\s*[/\\][A-Z ]{2,4}[/\\]?\s*$", "", str(name))
    toks = N._clean_name(s)
    while toks and (toks[-1] in N.LEGAL or toks[-1] in ("and", "international", "technologies", "public")) and len(toks) > 1:
        toks.pop()
    return toks


class Names:
    """Finds the site's stocks and funds in headlines. rows: [{id, s symbol, n name, m market, etf, zh official Chinese name}]."""

    def __init__(self, rows: list[dict], table: dict | None = None):
        table = read_names() if table is None else table
        self.ids = {r["id"] for r in rows}
        self.etf = {r["id"] for r in rows if r.get("etf")}
        self.us = {str(r["s"]).upper().replace(".", "-"): r["id"] for r in rows if r["m"] == "US"}
        self.hk = {str(r["s"]).zfill(4): r["id"] for r in rows if r["m"] == "HK"}
        self.rules = {k: (v[2], v[3]) for k, v in table.items()}
        self.banks = {i for i in set(N.ZH_BROKERS) | N.BROKERS_US | {"US:BCS", "US:DB", "US:HSBC", "US:RJF", "US:RY", "US:BMO", "US:BNS", "US:TD", "US:CM", "US:MCO", "US:ING", "US:MUFG", "US:SAN", "US:BNY", "US:STT", "US:CBRE"} if i in self.ids}
        self.banks |= {r["id"] for r in rows if r.get("zh") and re.search("证券|银行|証券", fold(N.norm(r["zh"])))}
        pats: dict[tuple[str, str], tuple] = {}

        def zh(sid, name):
            p = fold(name)
            body = re.sub(r"\(\?<?[!=].*?\)(?:\))?|\(.*?\)\??|\[.*?\]|\\", "", p)
            pats[sid, p] = (body[:2].lower(), re.compile(p), sid, len(body) * 3)

        def en(sid, name):
            body = re.sub(r"\(\?<?[!=].*?\)", "", name)
            look = name if body != name else re.escape(name).replace(r"\ ", r"[\s\-]+")          # "Citi(?! Bike)": a name with a rule of its own
            pats[sid, name] = (body[:4].lower(), re.compile(r"(?<![\w$])" + look + r"(?![\w])"), sid, len(body))

        # a name with a rule in the table (中国电力(?!建设)) stands in the place of the same name without one from the other lists
        ruled = {(sid, re.sub(r"\(\?<?[!=].*\)", "", fold(x))) for sid, v in table.items() for x in v[1] if "(?" in x}
        owners: dict[str, set] = {}
        for r in rows:
            if r.get("zh"):
                for z in N._clean_zh(r["zh"], etf=bool(r.get("etf"))):
                    owners.setdefault(fold(z), set()).add(r["id"])
        for z, who in owners.items():
            if len(who) == 1 and z not in {fold(x) for x in N.ZH_COMMON}:
                sid = next(iter(who))
                if not (table.get(sid) or (0,))[0] and (sid, z) not in ruled:
                    zh(sid, re.escape(z))
        for src in (N.ZH_NAMES, {k: [x for x in v if CJK.search(x)] for k, v in N.MANUAL.items()}):
            for sid, list_ in src.items():
                if sid in self.ids and (sid.startswith("US") or sid not in table):
                    for x in list_:
                        if (sid, re.sub(r"\(\?<?[!=].*\)", "", fold(N.norm(x)))) not in ruled:
                            zh(sid, N.norm(x))
        for r in rows:
            sid = r["id"]
            only, names, _, _ = table.get(sid) or (False, [], None, None)
            for x in names:
                (zh if CJK.search(x) else en)(sid, x)
            if only or (r["m"] == "HK" and (names or r.get("etf"))):
                continue
            toks = [t for t in _official(r["n"]) if t != "etf"]
            if len(toks) >= 2 and len(" ".join(toks)) >= 8:
                body = ""
                for i, t in enumerate(toks):
                    body += (r"\s*(?:&|\band\b)\s*" if t == "and" else ("" if i == 0 or toks[i - 1] == "and" else r"[\s\-]+") + re.escape(t))
                pats[sid, "*"] = (toks[0][:6], re.compile(r"(?<![\w$])" + body + r"(?!\w)", re.I), sid, len(" ".join(toks)))
            elif len(toks) == 1 and len(toks[0]) >= 5 and toks[0] not in N.COMMON and not toks[0].isdigit():
                pats[sid, "*"] = (toks[0][:6], re.compile(r"(?<![\w$])" + re.escape(toks[0][0].upper()) + "(?i:" + re.escape(toks[0][1:]) + r")(?!\w)"), sid, len(toks[0]))
        self.pats = list(pats.values())
        self.known = {x for (sid, x) in pats if sid[3:] == x}                       # tickers that are names in headlines too: AMD, IBM, UPS

    def _other(self, t: str, a: int, b: int, sid: str) -> bool:
        """True when the words from a to b are only a part of another company's or fund's name, or a person's surname."""
        before, name, after = t[max(0, a - 40):a], t[a:b], t[b:b + 60]
        if not CJK.search(name):
            if sid in self.etf:
                return bool(OTHER_FUND.match(after))
            return bool(GIVEN.search(before)) and name != "Dell" if " " not in name else name[:2].islower()       # Michael Dell is Dell; "on semiconductor" is no name
        trap = TRAPS.get(name)
        if trap and ((trap[0] and trap[0].search(before)) or (trap[1] and trap[1].match(t[b:])) or (trap[2] and not trap[2].search(t))):
            return True
        code = CODE_AFTER.match(after)
        if code:                                                                    # 上海实业环境(00807) is not 上海实业, 海思科(002653) not 思科
            own = {str(int(x[3:])) for x in (sid, *TWIN.get(sid, [])) if x.startswith("HK:")}
            if len(code[2]) == 6:
                if CJK.search(code[1]) or (not own and sid.startswith("US:")):
                    return True
            elif str(int(code[2])) not in own and str(int(code[2]))[1:].lstrip("0") not in own and not (sid.startswith("US:") and (code[1].startswith("-") or re.search("倍做[多空]", before))):
                return True
        if LONG_AFTER.match(after) and LONG_BEFORE.search(before):
            return True
        return sid not in self.etf and bool(FUND_BEFORE.search(before) or FUND_AFTER.match(after))

    def _raw(self, t: str) -> list[tuple[int, int, str, int, bool]]:
        """(start, end, id, weight, sure) for everything that looks like one of ours; t is plain and folded."""
        low, hits = t.lower(), []
        for key, pat, sid, size in self.pats:
            if key in low:
                for m in pat.finditer(t):
                    if m.end() > m.start() and not (sid not in self.etf and N.ISSUER.match(t[m.end():])) and not self._other(t, m.start(), m.end(), sid):
                        hits.append((m.start(), m.end(), sid, size, False))
        for pat, kind in N.TICKER_FORMS:
            for m in pat.finditer(t):
                x = m.group(1)
                if kind == "us":
                    x = x.replace(".", "-")
                    exact = m.group(0).startswith("$") or ":" in m.group(0) or m.group(0).startswith("US.")
                    if (x in NOT_A_TICKER or x not in self.us) if not exact else x not in self.us:
                        continue
                    if m.group(0) in ("$A", "$B", "$C", "$K", "$M") or (m.group(0)[-1] in "ks" and len(x) < 4 and x not in self.known):      # $A: Australian dollars; "CM shares": anything
                        continue
                    hits.append((m.start(), m.end(), self.us[x], 100, True))
                elif self.hk.get(str(int(x)).zfill(4)):
                    hits.append((m.start(), m.end(), self.hk[str(int(x)).zfill(4)], 100, True))
        if CJK.search(t):
            for m in re.finditer(r"\((\d{5})\)", t):                                       # 小鹏汽车(09868)
                if self.hk.get(str(int(m.group(1))).zfill(4)):
                    hits.append((m.start(), m.end(), self.hk[str(int(m.group(1))).zfill(4)], 100, True))
            for m in re.finditer(r"\(([A-Z]{1,5})\.(?:US|N|O)\)", t):                       # 特灵科技(TT.US)
                if m.group(1) in self.us:
                    hits.append((m.start(), m.end(), self.us[m.group(1)], 100, True))
            if SHARE_ZH.search(t):
                for m in re.finditer(r"(?<![A-Za-z0-9$&.])([A-Z]{2,5})(?![A-Za-z0-9&.])", t):
                    if m.group(1) in ZH_NO_TICKER or TICKER_IS_OTHER.match(t[m.end():]):
                        continue
                    near = t[max(0, m.start() - 1):m.start()] + t[m.end():m.end() + 1]
                    if m.group(1) in self.us and m.group(1) not in NOT_A_TICKER and re.search(f"[{N.CJK}、]", near):
                        hits.append((m.start(), m.end(), self.us[m.group(1)], 60, False))
        if FUND_WORD.search(t):
            for m in re.finditer(r"(?<![\w$(])([A-Z]{3,5})(?!\w)", t):
                if self.us.get(m.group(1)) in self.etf and m.group(1) not in N.STOP_UPPER | {"RSP", "TIP", "BIL", "TNA", "DIA", "FAS"} and not t.isupper():
                    hits.append((m.start(), m.end(), self.us[m.group(1)], 50, False))
        return hits

    def find(self, title: str, desc: str = "", said: dict[str, str] | None = None) -> dict[str, int]:
        """id → 1 (the headline is about it) or 0 (only mentioned: a list of many companies, or named in the summary only).
        said: filled with the words of the headline that name each one, as they stand there (輝達, Nvidia)."""
        p = plain(title)
        t = fold(p)
        named = self._ok(t)
        out = {sid: 0 if sid == "HK:0388" and LISTING.search(t) else 1 for sid in named}
        if said is not None:
            for sid, (a, b) in named.items():
                said[sid] = p[a:b]
                for q in TWIN.get(sid, []):
                    said.setdefault(q, p[a:b])
        firms = {min([sid, *TWIN.get(sid, [])]) for sid in out}
        if len(firms) > 4:
            out = dict.fromkeys(out, 0)
        if desc:
            d = fold(plain(desc))[:600]
            for sid in self._ok(d, summary=True):
                if len(out) < 8:
                    out.setdefault(sid, 0)
        for sid in list(out):
            for b in TWIN.get(sid, []):
                if b in self.ids:
                    out.setdefault(b, out[sid])
        return out

    def _ok(self, t: str, summary: bool = False) -> dict[str, tuple[int, int]]:
        """id → where its name stands in t"""
        hits = sorted(self._raw(t), key=lambda h: (-h[3], h[0] - h[1]))
        kept: list[tuple] = []
        for h in hits:                                                              # the longest name wins; the same words may name two listings
            if all(h[1] <= k[0] or h[0] >= k[1] or (h[0], h[1]) == (k[0], k[1]) for k in kept):
                kept.append(h)
        spans, found = [(k[0], k[1]) for k in kept], {}
        for a, b, sid, size, sure in sorted(kept):
            if sid in found:
                continue
            need, never = self.rules.get(sid, (None, None))
            if need and CJK.search(t[a:b]) and not CJK.search(need.pattern):       # an English rule says nothing about a Chinese name
                need = None
            if not sure and ((need and not need.search(t)) or (never and never.search(t))):
                continue
            if summary and not sure and size < (2 if CJK.search(t[a:b]) else 5):      # in a summary, the shortest names are not proof enough
                continue
            if not sure and N.is_figure_of_speech(t, a, b):
                continue
            if not sure and ":" in t[:a] and ZH_SPONSOR.match(t[b:b + 60]):
                continue
            if sid in self.banks and not sure:
                if N.is_affiliation(t, a, spans, sid, b, set()):
                    continue
                after, before = t[b:b + 60], t[max(0, a - 60):a]
                if CJK.search(t[a:b]) and ZH_HELPER.search(t):
                    continue
                if CJK.search(t) and (ZH_SAYS.match(after) or ZH_ANALYST.match(after) or ZH_ROLE.match(after) or ZH_BY.search(before)) and not re.match(r"\s*(?:[:：]?公布|股价|涨|跌)", after):
                    continue
                if not OWN_NEWS.match(after) and (BANK_SAYS.match(after) or BANK_BEFORE.search(before)):
                    continue
            found[sid] = (a, b)
        return found


# ------------------------------------------------------------------ what a fund follows
# key: (name in plain words, pattern for finance sites' headlines). Not counted in any score.
TOPICS: dict[str, tuple[str, re.Pattern]] = {k: (label, re.compile(fold(p), re.I)) for k, (label, p) in {
    "gold": ("the gold price", r"\bgold(?:'s)? (?:prices?|futures|rally|slides?|falls?|rises?|jumps?|gains?|drops?|climbs?|hits?|tops?|steadies|slips?|surges?|retreats?|extends|holds?|near|at |edges?|bulls?|etfs?|demand|outlook|forecast)|\bbullion\b|spot gold|黃金(?:期貨|價格|ETF|跌|漲|升|回落|創)|金價|現貨金"),
    "silver": ("the silver price", r"\bsilver (?:prices?|futures|rally|slides?|falls?|rises?|jumps?|gains?|drops?|hits?|tops?|surges?|etfs?|squeeze)|spot silver|白銀|銀價"),
    "oil": ("the oil price", r"\b(?:crude|brent|wti)\b|\boil (?:prices?|futures|falls?|rises?|jumps?|gains?|drops?|slips?|settles?|climbs?|edges?|surges?|slides?|steadies|tops?|markets?|supply|demand|glut)|\bopec\b|油價|原油|布蘭特|布倫特|歐佩克"),
    "gas": ("the natural gas price", r"\bnatural gas (?:prices?|futures|falls?|rises?|jumps?|gains?|drops?|storage|rally|demand)|\bnatgas\b|henry hub|天然氣(?:價|期貨)"),
    "bitcoin": ("the bitcoin price", r"\bbitcoin\b|\bbtc\b|比特幣"),
    "treasuries": ("US government bonds and interest rates", r"\btreasur(?:y|ies)\b.*\b(?:yields?|bonds?|notes?|auction|bills?|prices?|rally|selloff|sell-off)|\bbond (?:yields?|market|traders?|selloff|rally)|10-year yield|美債|美國國債|國債(?:收益率|殖利率)"),
    "rates": ("the Federal Reserve and short-term interest rates", r"\b(?:fed|federal reserve|fomc|powell|warsh|hassett)\b.*\b(?:rates?|cuts?|hikes?|inflation|pause|meeting|minutes|holds?|policy)|\brate (?:cuts?|hikes?)|美聯儲|聯儲局|聯準會|減息|降息|加息"),
    "credit": ("company bonds", r"\b(?:corporate|company|junk|high[- ]yield|investment[- ]grade) (?:bonds?|debt|credit)\b|credit spreads?|公司債|高收益債|垃圾債"),
    "em": ("emerging markets", r"\bemerging[- ]markets?\b|新興市場"),
    "sp500": ("the US stock market (S&P 500)", r"\bs&p 500\b|\bwall st(?:reet|\.)? (?:ends|closes|falls|rises|opens|slips|gains|drops|rallies|slides|climbs|higher|lower|futures|tumbles|jumps|edges|mixed)|\bus stocks\b|\bstock market (?:today|news|live)|\bu\.s\. stocks\b|標普(?:500|五百)?|美股(?:收盤|三大|全線|盤前|開盤|異動|續|道指|早盤|集體)|華爾街股"),
    "nasdaq": ("the Nasdaq-100 and big US technology shares", r"\bnasdaq(?:-100| 100| composite)?\b.*\b(?:ends|closes|falls|rises|opens|slips|gains|drops|rallies|slides|climbs|higher|lower|futures|tumbles|jumps|leads|record)|\btech (?:stocks|shares|selloff|sell-off|rally)|\bmagnificent (?:seven|7)|納(?:指|斯達克|斯特克)|科技股"),
    "dow": ("the Dow Jones index", r"\bdow (?:jones|falls|rises|drops|jumps|gains|slips|futures|ends|closes|tumbles|climbs|hits|tops)|道指|道瓊"),
    "smallcaps": ("small US companies (Russell 2000)", r"\brussell 2000\b|\bsmall[- ]caps?\b|羅素2000|羅素二千"),
    "vix": ("the market's fear index (VIX)", r"\bvix\b|volatility index|fear gauge|恐慌指數"),
    "chips": ("computer chip companies", r"\b(?:semiconductors?|chip ?makers?|chip (?:stocks|shares|sector|sales|demand|export\w*|curbs|industry|tariffs?|bill|equipment)|memory chips?|sox index|philadelphia semiconductor)\b|半導體|芯片股|晶片股|費城半導體|存儲芯片|晶片(?:出口|管制)|芯片(?:出口|管制)"),
    "banks": ("US banks and other financial companies", r"\b(?:us|u\.s\.|american|big|wall street|major|large)(?:'s)? banks?\b|\bbank (?:stocks|shares|earnings|regulat\w+|capital rules)|\bbanking (?:sector|stocks|industry)"),
    "regionalbanks": ("smaller US banks", r"\bregional (?:banks?|lenders?|banking)\b|community banks?"),
    "biotech": ("biotech companies", r"\bbiotechs?\b|\bbiopharma\b|\bfda (?:approv\w+|rejects?|grants?|clears?)"),
    "health": ("health care companies", r"\bhealth ?care (?:stocks|sector|companies|costs|spending)|\bdrug ?makers?\b|\bdrug pric\w+|\bpharma(?:ceutical)? (?:stocks|sector|tariffs?|industry)|\bmedicare advantage|\bhealth insurers?\b"),
    "energy": ("energy companies", r"\benergy (?:stocks|shares|sector|companies)\b|\boil (?:majors?|giants?|stocks|producers?|companies)|\brefiners?\b|\bshale\b"),
    "utilities": ("electricity and other utility companies", r"\butilit(?:y|ies)\b.*\b(?:stocks|sector|shares|rates?|bills?|power|regulators?)|\bpower demand\b|\belectricity (?:prices?|demand|bills?)|\bdata cent(?:er|re)s?\b.*\bpower\b|\bnuclear (?:power|reactors?)"),
    "industrials": ("industrial companies", r"\bindustrial (?:stocks|sector|production|output)|\bmanufacturing (?:pmi|activity|sector|output)|\bdurable goods|\bism manufacturing|\bdefen[cs]e (?:stocks|spending|contractors?|budget)"),
    "materials": ("raw-material companies", r"\b(?:copper|aluminu?m|steel|lithium|iron ore) (?:prices?|futures|tariffs?|demand|producers?|makers?|hits?|jumps?|falls?|rises?)|\bminers?\b.*\b(?:stocks|shares)|\bchemical makers?"),
    "consumer": ("what US consumers spend", r"\bconsumer (?:confidence|spending|sentiment|prices?|discretionary)|\bretail(?:ers?| sales| stocks)\b|\bholiday (?:sales|spending|shopping)|\bblack friday sales"),
    "staples": ("everyday-goods companies", r"\bconsumer staples\b|\bgrocer(?:y|s|ies) (?:prices?|chains?|stocks|inflation)|\bpackaged food|\bfood (?:prices?|makers?|giants?|companies)|\bsupermarkets?\b"),
    "property": ("property companies and US homes", r"\breits?\b|\b(?:commercial )?real estate (?:stocks|sector|market|investment|loans?)|\bmortgage rates?|\bhome (?:sales|prices)|\boffice (?:vacanc\w+|towers?|market)|\bhousing (?:market|starts)"),
    "media": ("communication and media companies", r"\bmedia (?:stocks|companies|giants?|merger|deals?)|\bstreaming (?:services?|wars?|giants?)|\btelecom (?:stocks|sector|companies|giants?)|\bsocial media (?:companies|ban|platforms)"),
    "dividends": ("dividend shares", r"\bdividend (?:stocks?|etfs?|aristocrats?|kings?|growth|investors?|yields?|payers?|income)|高息股|紅利(?:股|資產|指數)"),
    "europe": ("European shares", r"\b(?:european (?:shares|stocks|markets?)|stoxx|ftse 100|dax\b|cac 40|euro ?zone (?:stocks|economy|inflation))|歐股|斯托克"),
    "japan": ("Japanese shares", r"\bnikkei (?:\d|index|falls|rises|ends|closes|jumps|drops|gains|slips|hits|average|share)|\bjapan(?:ese|'s)? (?:stocks|shares|equities)|\btopix\b|\bbank of japan\b|\bboj\b|日經|日股|日央行|日本央行"),
    "korea": ("South Korean shares", r"\bkospi\b|\bsouth korea(?:n|'s)? (?:stocks|shares|won)|韓股|韓國(?:股市|綜合)|KOSPI"),
    "taiwan": ("Taiwanese shares", r"\btaiex\b|\btaiwan(?:'s|ese)? (?:stocks|shares|equities|index)|台股|加權指數"),
    "india": ("Indian shares", r"\bsensex\b|\bnifty\b"),
    "brazil": ("Brazilian shares", r"\bbovespa\b|\bibovespa\b|\bbrazil(?:'s|ian)? (?:stocks|shares|real|economy|central bank|markets?)"),
    "hsi": ("the Hong Kong share market (Hang Seng Index)", r"\bhang seng(?! bank)(?: index)?\b|\bhong kong (?:stocks|shares|equities|market)\b|恒指|恒生指數|港股(?!通標的)"),
    "hstech": ("Chinese technology shares in Hong Kong", r"\bhang seng tech\b|\bchin(?:a|ese) (?:tech|technology|internet)(?:nology)? (?:stocks|shares|companies|giants?|sector|firms?)|恒生科技|恒科指|科網股|中概"),
    "hscei": ("large mainland Chinese companies listed in Hong Kong", r"\bhang seng china enterprises\b|\bh-shares?\b|國企指數|國指|恒生中國企業|H股"),
    "ashares": ("mainland Chinese shares", r"\bcsi ?300\b|\bshanghai composite\b|\bchin(?:a|ese) (?:stocks|shares|equities|a-shares)\b|\ba-shares?\b|滬指|滬深300|滬深三百|A股|上證指數|深成指|富時A50|A50期"),
    "chinext": ("young mainland Chinese technology companies", r"\bchinext\b|\bstar (?:market|50)\b|創業板|科創(?:50|板|五十)"),
    "hkhealth": ("Chinese biotech companies in Hong Kong", r"創新藥|港股醫藥|恒生生物科技|恒生醫療|\bchin(?:a|ese)(?:'s)? (?:biotechs?|drug ?makers?|pharma)\b"),
    "hynix": ("SK hynix, the company this fund follows", r"\bsk hynix\b|\bhynix\b|海力士"),
    "samsung": ("Samsung Electronics, the company this fund follows", r"\bsamsung electronics\b|\bsamsung(?:'s)? (?:profit|earnings|chips?|memory|shares|stock|hbm|semiconductor|union|strike|q[1-4])|三星電子|三星(?:芯片|晶片|存儲|HBM|股價)"),
    "asia": ("Asian shares", r"\basian? (?:stocks|shares|markets|equities)\b|\bmsci asia|亞洲股市|亞太股市"),
    "commodities": ("raw materials", r"\bcommodit(?:y|ies)\b (?:prices?|index|markets?|rally|traders?|funds?)|\bbloomberg commodity|大宗商品"),
}.items()}

# the site's kind of fund → topics; the first that fits the text "kind name" counts. "=" in front of an id: the news of that share.
FOLLOWS = [(re.compile(p, re.I), t) for p, t in [
    (r"NVIDIA|NVDA", ["=US:NVDA"]), (r"Tesla|TSLA", ["=US:TSLA"]), (r"MicroStrategy|MSTR", ["=US:MSTR"]), (r"hynix", ["hynix"]), (r"Samsung|SMSN", ["samsung"]),
    (r"gold", ["gold"]), (r"silver", ["silver"]), (r"crude oil", ["oil"]), (r"natural gas", ["gas"]), (r"commodity: broad", ["commodities", "oil", "gold"]), (r"crypto|bitcoin", ["bitcoin"]),
    (r"money market|short-term|T-bill|Treasury bills|0-3M|USD MM|HKD MM", ["rates"]), (r"bonds?: company", ["credit", "treasuries"]), (r"bonds?: emerging", ["credit", "em"]), (r"HKUSTECH|HSTUSSN", ["hstech", "nasdaq"]), (r"bonds|treasur", ["treasuries", "rates"]),
    (r"covered-call.*(?:HSCEI|H-shares)", ["hscei", "hsi"]), (r"HSTCC|Hang Seng TECH|HSTECH", ["hstech", "hsi"]), (r"covered-call.*Hang Seng", ["hsi"]),
    (r"HSBIOTECH", ["hkhealth"]), (r"HKKRTECH", ["hstech", "korea"]), (r"CN SEMICON|ASIA SEMICON|semiconductor", ["chips"]), (r"NASDAQ|ND ?100|NDQ100|QQQ", ["nasdaq"]), (r"S&P ?500", ["sp500"]), (r"MSCITW", ["taiwan"]), (r"AXJ|Asia", ["asia", "hsi"]),
    (r"CHINEXT|STAR ?50|STAR 50", ["chinext", "ashares"]), (r"HSCEI", ["hscei", "hsi"]), (r"A-shares", ["ashares"]), (r"China internet", ["hstech"]), (r"China", ["hsi", "ashares"]), (r"high-dividend", ["dividends", "hsi"]), (r"Hong Kong", ["hsi"]),
    (r"Japan|NIKKEI", ["japan"]), (r"Korea", ["korea"]), (r"Taiwan", ["taiwan"]), (r"India", ["india"]), (r"Brazil", ["brazil"]), (r"Europe", ["europe"]), (r"Developed markets", ["europe", "japan"]), (r"Emerging", ["em"]),
    (r"Dow Jones", ["dow", "sp500"]), (r"Russell 2000", ["smallcaps"]), (r"VIX", ["vix"]), (r"regional banks", ["regionalbanks", "banks"]), (r"financial", ["banks"]), (r"biotech", ["biotech"]), (r"health", ["health"]),
    (r"energy", ["energy", "oil"]), (r"utilities", ["utilities"]), (r"industrials", ["industrials"]), (r"materials", ["materials"]), (r"discretionary", ["consumer"]), (r"staples", ["staples"]), (r"real estate", ["property"]), (r"communication", ["media"]),
    (r"technology", ["nasdaq"]), (r"innovation", ["nasdaq"]), (r"dividend", ["dividends"]), (r"growth", ["nasdaq", "sp500"]), (r"EWSELECT", ["hsi"]), (r"US ", ["sp500"]), (r"Whole US", ["sp500"])]]


def too_short(title: str) -> bool:
    """A tag or quote page, not a headline: fewer than four words, or eight characters in Chinese."""
    n = len(CJK.findall(title))
    return n + len(re.findall(r"[A-Za-z0-9]+", title)) < 8 if n else len(title.split()) < 4


INDEXES = {"sp500", "nasdaq", "dow", "smallcaps", "hsi", "hscei", "hstech", "ashares", "japan", "korea", "taiwan", "india", "europe", "em", "vix"}


def follows(sec: str, name: str) -> list[str]:
    """What a fund follows: keys of TOPICS, or "=US:NVDA" for a fund on one share. Empty: unknown."""
    kind = f"{sec.replace('ETF: ', '')} {name}"
    return next((t for p, t in FOLLOWS if p.search(kind)), [])


def topics(title: str) -> list[str]:
    t = fold(plain(title))
    return [k for k, (_, p) in TOPICS.items() if p.search(t)]
