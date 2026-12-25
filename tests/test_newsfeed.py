"""The collector of news and videos (engine/newsfeed.py, engine/newsnames.py): which headline belongs to which stock, one story once,
newest first, 30 days, nothing lost or invented, and the same input gives the same files."""
import gzip
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from engine import newsfeed as NF
from engine import newsnames as NN

NOW = datetime(2026, 12, 23, 12, 7, tzinfo=timezone.utc)
ROWS = [("US:NVDA", "NVDA", "NVIDIA CORP", "S", ""), ("US:AAPL", "AAPL", "Apple Inc.", "S", ""), ("US:QCOM", "QCOM", "QUALCOMM INC/DE", "S", ""), ("US:GS", "GS", "GOLDMAN SACHS GROUP INC", "S", ""),
        ("US:V", "V", "VISA INC.", "S", ""), ("US:TGT", "TGT", "TARGET CORP", "S", ""), ("US:INTC", "INTC", "INTEL CORP", "S", ""), ("HK:4335", "4335", "INTEL-T", "S", ""), ("US:GILD", "GILD", "GILEAD SCIENCES, INC.", "S", ""),
        ("HK:0700", "0700", "TENCENT", "S", "騰訊控股"), ("HK:0001", "0001", "CKH HOLDINGS", "S", "長和"), ("HK:0670", "0670", "CHINA EAST AIR", "S", "中國東方航空股份"), ("HK:0175", "0175", "GEELY AUTO", "S", "吉利汽車"),
        ("HK:9988", "9988", "BABA-W", "S", "阿里巴巴－Ｗ"), ("US:BABA", "BABA", "Alibaba Group Holding Ltd", "S", ""), ("US:GLD", "GLD", "SPDR Gold Shares", "ETF", ""), ("US:SPY", "SPY", "SPDR S&P 500 ETF Trust", "ETF", "")]


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "index.json").write_text(json.dumps([{"id": i, "s": s, "n": n, "m": i[:2], "t": t, "sec": "Gold" if s == "GLD" else "US large caps" if s == "SPY" else ""} for i, s, n, t, _ in ROWS]))
    (d / "experts.json").write_text(json.dumps({"generated": "2026-12-23T11:00+00:00", "zh": {i: z for i, *_, z in ROWS if z}, "securities": {"US:NVDA": {"videos": [
        {"channel": "CNBC Television", "title": "Nvidia CEO on demand", "url": "https://www.youtube.com/watch?v=abc", "published": "2026-12-20", "kind": "video"},
        {"channel": "CNBC Television", "title": "Too old", "url": "https://www.youtube.com/watch?v=old", "published": "2026-11-01", "kind": "video"}]}}}))
    return d


class Answer:
    def __init__(self, code, body=b"", headers=None):
        self.status_code, self.content, self.headers, self.encoding = code, body, headers or {}, "utf-8"
        self.text = body.decode("utf-8", "replace") if code == 200 and body[:2] != b"\x1f\x8b" else ""


class Web:
    """The sources: files of GDELT by address, feeds by address; everything else is missing."""

    def __init__(self, pages=None):
        self.pages, self.asked = pages or {}, []

    def get(self, url, headers=None, timeout=0):
        self.asked.append((url, headers))
        x = self.pages.get(url)
        return x if isinstance(x, Answer) else Answer(200, x) if x is not None else Answer(404)


def article(title, domain="cnbc.com", at="2026-12-23T11:40:00Z", lang="en", path=None, outlet=""):
    return {"date": at, "url": f"https://www.{domain}/{path or re.sub('[^a-z0-9]+', '-', title.lower())[:60] or abs(hash(title))}", "domain": domain, "outletName": outlet, "title": title, "lang": lang}


def gal(quarter, rows, minute=1):
    return {NF.GAL.format(quarter + timedelta(minutes=minute)): gzip.compress("\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode())}


Q = datetime(2026, 12, 23, 11, 45, tzinfo=timezone.utc)


def collect(data, tmp_path, pages, now=NOW, seconds=30, out="live"):
    c = NF.Collector(data, tmp_path / out, now, session=Web(pages))
    c.seed()
    c.tidy_up()
    c.feeds()
    c.gdelt(NF.time.time() + seconds)
    c.save()
    return c


def load(tmp_path, sid, out="live", more=False):
    p = tmp_path / out / "news" / (sid.replace(":", "_") + ("-2" if more else "") + ".json")
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------------ whose news is it?
NAMES = NN.Names([{"id": i, "s": s, "n": n, "m": i[:2], "etf": t == "ETF", "zh": z, "sec": ""} for i, s, n, t, z in ROWS])


@pytest.mark.parametrize("title, ids", [
    ("Nvidia falls 4% after chip bill", {"US:NVDA": 1}),
    ("Intel wins orders in China", {"US:INTC": 1, "HK:4335": 1}),                      # one company, two listings
    ("騰訊回購股份", {"HK:0700": 1}), ("腾讯回购股份", {"HK:0700": 1}),                      # traditional and simplified
    ("业绩增长和利润改善", {}), ("長和擬分拆業務上市", {"HK:0001": 1}),                       # 长和 inside 增长和
    ("中东航运风险升温", {}), ("东航11月载客量增长", {"HK:0670": 1}),
    ("高通胀压力下加息", {}), ("高通发布新芯片", {"US:QCOM": 1}),
    ("吉利德新型疗法获FDA批准", {"US:GILD": 1}), ("吉利11月销量增长", {"HK:0175": 1}),
    ("US Visa New Rule: visiting family in US?", {}), ("Visa shares climb on holiday sales", {"US:V": 1}),
    ("Goldman Sachs says oil could fall", {}), ("Goldman Sachs to cut 1,000 jobs", {"US:GS": 1}),
    ("Is SPY still the best S&P 500 ETF to own?", {"US:SPY": 1}),
])
def test_names(title, ids):
    assert NAMES.find(title) == ids


REAL = [("HK:0293", "CATHAY PAC AIR", "國泰航空"), ("HK:0008", "PCCW", "電訊盈科"), ("HK:0002", "CLP HOLDINGS", "中電控股"), ("HK:0066", "MTR CORPORATION", "港鐵公司"), ("US:SPY", "SPDR S&P 500 ETF Trust", ""),
        ("US:C", "CITIGROUP INC", ""), ("US:GE", "GENERAL ELECTRIC CO", ""), ("US:F", "FORD MOTOR CO", ""), ("US:V", "VISA INC.", ""), ("US:TGT", "TARGET CORP", ""), ("US:GM", "General Motors Co", ""), ("US:MMM", "3M CO", ""),
        ("US:CB", "Chubb Ltd", ""), ("US:AAPL", "Apple Inc.", ""), ("HK:0001", "CKH HOLDINGS", "長和"), ("HK:0083", "SINO LAND", "信和置業"), ("HK:0175", "GEELY AUTO", "吉利汽車"), ("HK:1099", "SINOPHARM", "國藥控股"),
        ("HK:2611", "GTHT", "國泰海通"), ("HK:0388", "HKEX", "香港交易所"), ("HK:9866", "NIO-SW", "蔚來－ＳＷ"), ("HK:2128", "CHINA LESSO", "中國聯塑"), ("US:ON", "ON SEMICONDUCTOR CORP", ""), ("US:DELL", "Dell Technologies Inc.", ""),
        ("HK:6806", "SWHY", "申萬宏源"), ("HK:1299", "AIA", "友邦保險"), ("HK:0753", "AIR CHINA", "中國國航"), ("US:PUK", "PRUDENTIAL PLC", ""), ("HK:2378", "PRU", "保誠"), ("HK:1093", "CSPC PHARMA", "石藥集團"), ("US:NVS", "NOVARTIS AG", ""), ("US:RACE", "Ferrari N.V.", "")]


@pytest.fixture(scope="module")
def real():
    return NN.Names([{"id": i, "s": i[3:], "n": n, "m": i[:2], "etf": i == "US:SPY", "zh": z, "sec": ""} for i, n, z in REAL])


# all of them headlines that stood in the lists of Dec 24, 2026
@pytest.mark.parametrize("sid,title", [
    ("HK:0293", "国泰创业板人工智能ETF净值上涨1.45%"), ("HK:0293", "国泰产险获三项发明专利 自主研发技术横跨核保与理赔领域"), ("HK:0293", "通膨连7月逾2%、货币供给增幅超标 国泰台大团队估央行本周升息半码"),
    ("HK:0008", "家电盈利压力缓和 红利+格局优化双主线启动"), ("HK:0008", "火电盈利反转确认 红利新生三重驱动"), ("HK:0002", "利好！金杯电工预中标中电装集团集采项目，预计含税中标金额合计约32亿元"),
    ("HK:0002", "中电电机(603988):中电电机关于5%以上股东权益变动触及1%刻度的提示性公告"), ("HK:0066", "沧港铁路拟向交控集团配发6亿股新股，认购价溢价5.40%"), ("US:SPY", "SPDR S&P 500 Growth ETF前十大重仓股占比57.657%，第一大重仓股为微软"),
    ("US:SPY", "SPY x FAMILY Season 4 OTT release details: When and where to watch Loid, Yor, Anya and Bond"), ("US:C", "Citi Trends: 3 Key Takeaways for Long-Term Investors"), ("US:C", "Canada Trade Balance ($C) for October +4.55B vs +4.95B estimate"),
    ("US:GE", "POR - Portland General Electric Co Analysis"), ("US:GE", "小摩下调GE Vernova目标价至950美元"), ("US:F", "山东赛福特取得穿透金属标签识别读卡器专利，提高信号的穿透效果"), ("US:F", "复星医药：控股子公司酒石酸阿福特罗吸入溶液生产线首次通过美国FDA现场检查"),
    ("US:V", "India e-Medical Visa: India extends e-Medical Visa validity to one year"), ("US:TGT", "Prediction: What Will Bitcoin Be Worth in 2027 After Wall Street's Target Cuts?"), ("US:GM", "Jennifer Hansen Named GM Of WBRC, WABM Birmingham"),
    ("US:GM", "Trade pact with US risks GM contamination, threatens Indian farm exports to EU, Japan"), ("US:MMM", "Renewvia Raises USD 3M to Power 32,000+ in Niger Delta"), ("US:CB", "环球晶股临会通过对美光私募CB案 闭锁期延长、溢价约70%"), ("US:AAPL", "苹果龙虎榜 | 主力合约减仓下行 多头退场意愿强于空头"),
    ("US:AAPL", "苹果：今年整体现货弱势 果农入库多"), ("HK:0001", "飞机还没落地 机长和副驾驶先打起来！韩国一载有187人的客机上演全武行"), ("HK:0083", "北京壹品信和置业有限公司25.468亿元竞得北京市海淀区宝山村宅地"), ("HK:0175", "嫌大乐透号码不吉利退彩券！老板留下竟传出中1亿头奖"),
    ("HK:1099", "[HK]国药科技股份(08156):于二零二六年十二月十六日举行之股东周年大会之投票表决结果"), ("HK:2611", "杰华特获机构调研，包括国海证券、国泰海通证券、东吴证券、嘉实基金等15家机构"), ("HK:9866", "武亮回应峰学蔚来多名教师离职：仍有约450名员工在职"),
    ("HK:2128", "溯联股份(301397):关于重庆溯联塑胶股份有限公司部分首次公开发行前已发行股份上市流通的核查意见"), ("US:ON", "S. Korea's exports hit record high in 20 days of December on semiconductor boom"), ("HK:6806", "惠通科技(301601):申万宏源证券承销保荐有限责任公司关于扬州惠通科技股份有限公司2026年度现场检查报告"),
    ("HK:1299", "外交部：输出智慧医疗产业 深化与友邦合作"), ("HK:1299", "Court orders AIA Engineering to recall products in Tega trade-secret dispute"), ("HK:0753", "国航远洋(920571):回购股份报告书公告"), ("US:PUK", "中信保诚基金“共创财富行”：以专业回应需求 以陪伴连接长远"),
    ("HK:1093", "基石药业-B：11月30日发行新股2219股"), ("US:NVS", "美诺华(603538):关于公司董事会秘书辞去职务暨董事长代行董事会秘书职责"), ("US:RACE", "Armani Group Promotes Nicola Ferrari to CEO Greater China and APAC")])
def test_a_name_inside_another_name_is_not_the_company(real, sid, title):
    assert sid not in real.find(title)


@pytest.mark.parametrize("sid,title", [
    ("HK:0293", "国泰明年元旦起 下调燃油附加费"), ("HK:0293", "【國泰減燃油附加費】1‧1起日韓等減至210元 長途慳216元"), ("HK:0008", "电讯盈科12月8日向许汉卿授出466667股股份奖励"), ("HK:0002", "政府批准中电上调总资本开支 增加13.15亿"), ("HK:0066", "港铁引入流动轨道维修车及换枕机 提升铁路保养效率"),
    ("US:SPY", "SPY Holders Pay About $687.4 Million a Year in Fees. SPYM Tracks the Same S&P 500 for Less Than"), ("US:C", "Citi injects record $2.4 billion into India business"), ("US:GE", "GE Aerospace plans to manufacture more aero-engine components in India"), ("US:F", "德国汽车产业再传噩耗 福特百年工厂将停产 2300人饭碗不保"),
    ("US:F", "Ford vs. GM: Which Stock Is a Better Buy for 2027?"), ("US:GM", "Ford vs. GM: Which Stock Is a Better Buy for 2027?"), ("US:GM", "RTX awards subcontract to GM for Tomahawk missile components"), ("US:V", "Visa and GIDX Team to Improve Telehealth Checkout"), ("US:TGT", "Target Sales Jump 7.1% Despite Apparel Declines"),
    ("US:MMM", "3M CEO praises Genius Electronic Optical's production speed"), ("US:CB", "Evan Greenberg, Chubb Chairman and Chief Executive Officer, to Participate in a Fireside Chat"), ("US:AAPL", "苹果死守iPad不让跑macOS，结果安卓平板先跑通了"), ("HK:0001", "长和：詹婧翎辞任独立非执行董事"), ("HK:0083", "信和置业12月23日收涨0.19% 主力资金净流入"),
    ("HK:0175", "吉利汽车盘中涨超5% 吉利入股沃尔沃比利时根特工厂"), ("HK:1099", "国药控股：财务总监李晓娟辞任，刘静云接任"), ("HK:9866", "蔚来第三季净亏损收窄至3410万美元"), ("US:DELL", "Michael Dell says demand for AI servers is still rising"), ("HK:1299", "友邦：深耕中国的方法论"),
    ("HK:0753", "中国国航：11月旅客周转量同比下降1.1%"), ("US:PUK", "保诚客户服务平台资料外泄 部分客户资料在未经授权情况下被查阅"), ("HK:1093", "石药集团：小分子滴眼液SYH2083美国临床试验获批"), ("US:NVS", "意大利反垄断监管机构：三星Bioepis、百健、罗氏旗下子公司基因泰克以及诺华违反了欧盟竞争规则")])
def test_true_news_is_not_lost(real, sid, title):
    assert sid in real.find(title)


def test_the_exchange_is_not_the_news_when_a_company_lists_there(real):
    assert real.find("Chinese robot maker files for listing on Hong Kong Stock Exchange").get("HK:0388", 0) == 0



def test_publishers_name_is_cut_off():
    assert NN.headline("Nvidia slides after bill - Moneycontrol.com", "", "moneycontrol.com") == "Nvidia slides after bill"
    assert NN.headline("输达评级被降- CFi.CN 中财网", "中財網", "cfi.cn") == "输达评级被降"
    assert NN.headline("Coca-Cola to buy bottler", "Reuters", "reuters.com") == "Coca-Cola to buy bottler"


def test_what_is_no_news():
    assert NF.judge("NVIDIA Corp - NVDA - Stock Price & News", "https://fool.com/quote/x", 2, False) is None
    assert NF.judge("00005 匯豐控股 個股報價", "https://hket.com/x", 2, True) is None
    assert NF.judge("Nvidia", "https://technews.tw/tag/x", 2, False) is None
    assert NF.judge("NVDA INVESTOR ALERT: Law Offices remind investors of the deadline", "https://prnewswire.com/x", 2, False) == "m"
    assert NF.judge("Walk in the park with my Apple watch today", "https://bbc.com/x", 1, False) is None      # a general paper, nothing about business
    assert NF.judge("Apple shares fall after outage", "https://bbc.com/x", 1, False) == ""


@pytest.mark.parametrize("title", [
    "微软2倍做多ETF收涨0.53%，成交额2102.8万美元", "微軟2倍做多ETF收漲0.53%，成交額2102.8萬美元", "微软2倍做多ETF收平，成交额3011.57万美元", "微软每日2倍做多ETF开盘下跌2.93%，报21.19美元", "微软开盘下跌1.19%，报436.36美元",
    "工业互联网ETF大成（159013）开盘涨0.65%，重仓股北方华创涨0.19%，比亚迪跌0.07%", "比亚迪收涨0.39%，成交额11.92亿元", "比亞迪收漲0.39%，成交額11.92億元", "比亚迪跌1.01%，成交额7.18亿元，主力资金净流出3505.99万元",
    "博时中证A100ETF（561770）2026年12月17日申赎清单调整：亿纬锂能增持居前，比亚迪减持居前", "国泰创业板人工智能ETF净值上涨1.45%", "JGRO前十大重仓股占比47.4298%，第一大重仓股为谷歌", "FEMSA（FMX）12月12日收涨0.8%报119.75美元",
    "赤峰黄金(600988.SH)大宗交易成交15万股 成交金额607.5万元", "农业银行发生5笔大宗交易 合计成交4057.17万元", "广汽集团连续9个交易日主力资金净流出，合计9426.25万元", "12月2日海天味业主力资金净流出，股价震荡弱于大盘，当前估值处历史低位",
    "摩根大通在阿里健康H股的持股比例于12月11日从8.02%降至7.87%", "周大福黄金价格今天多少一克（2026年11月27日）", "[HK]众安在线(06060):截至二零二六年十一月三十日止股份发行人的证券变动月报表", "[HK]劲方医药-B:翌日披露报表",
    "Harbor Wealth LLC invests $1.2 million in Apple Inc.", "Critical Analysis: Apple (NASDAQ:AAPL) and Sony"])
def test_lines_written_by_a_program(title):
    assert NN.automatic(title) and NF.judge(title, "https://finance.sina.com.cn/x.shtml", 2, bool(NN.CJK.search(title))) == "m"


@pytest.mark.parametrize("title", [
    "港股异动 | 泉峰控股(02285)午后涨超4% 花旗指美国黑五超预期利好出口板块 公司持续补强北美团队", "特斯拉盘前涨超2%", "美光科技盘前跌超5%", "英伟达盘后一度跌超7%，后拉升涨1%", "黄仁勋在闭门问询中错过GTC，英伟达收涨2.7%",
    "中国人寿连续3个交易日主力资金净流入，合计3.09亿元，国泰海通研报称中国人寿旗下双基金领投中科聚变太赫兹新一轮股权融资", "蔚来发布第三季度财报：总营收339.6亿元，净利润8.4亿元", "美光营收年增逾 360%，财报亮眼却难阻盘后重挫逾 7%",
    "宁德时代固态项目获批！电池ETF永赢（158019）盘中涨超2.27%，创业板电池ETF永赢（158081）盘中涨超2.17%", "南向资金丨中芯国际遭净卖出9.86亿港元", "海螺水泥：12月10日斥资176.05万港元回购10万股", "比亚迪2026年11月汽车销量48万辆，同比增长1%",
    "Accenture, Jio to invest $480 million in 50:50 AI joint venture", "Nvidia invests $24 million in AI infrastructure unit of India's L&T", "Lilly's 'triple-G' obesity drug beats Zepbound in head-to-head trial",
    "Stock Market Midday, Dec. 23: Markets Edge Higher, Disney Sets New 52-Week High", "Coinbase shares plunge 12% as Bitcoin hits 2-year low; how are insider selling and AI fears hurting"])
def test_articles_are_not_taken_for_lines_of_a_program(title):
    assert not NN.automatic(title) and NF.judge(title, "https://www.cnbc.com/x.html", 2, bool(NN.CJK.search(title))) == ""


# ------------------------------------------------------------------ one story once, newest first
def test_same_story_is_one_item_with_the_first_source_in_front(data, tmp_path):
    rows = [article("Nvidia falls as Congress passes chip export bill for China", "marketwatch.com", "2026-12-23T11:44:00Z"),
            article("Nvidia falls as Congress passes chip export bill for China", "cnbc.com", "2026-12-23T11:31:00Z"),
            article("Exclusive - Nvidia falls as Congress passes chip export bill for China", "reuters.com", "2026-12-23T11:39:00Z"),
            article("Nvidia falls 4% as Congress passes chip export bill for China", "fortune.com", "2026-12-23T11:50:00Z"),
            article("Nvidia falls 9% as Congress passes chip export bill for China", "forbes.com", "2026-12-23T11:52:00Z")]
    collect(data, tmp_path, gal(Q, rows))
    items = [x for x in load(tmp_path, "US:NVDA")["items"] if x["k"] == "a"]
    assert [x["s"] for x in items] == ["Forbes", "Fortune", "CNBC"]                    # another number is another story
    assert items[-1]["n"] == 2 and sorted(o[0] for o in items[-1]["o"]) == ["MarketWatch", "Reuters"]
    assert [x["d"] for x in items] == sorted((x["d"] for x in items), reverse=True)


def test_the_port_in_an_address_makes_no_second_article(data, tmp_path):
    assert NF.clean_link("https://www.cnbc.com:443/a/b.html?utm_source=x") == NF.clean_link("http://www.cnbc.com:80/a/b.html") == "https://www.cnbc.com/a/b.html"
    assert NF.key_of("https://www.cnbc.com:443/a") == NF.key_of("https://cnbc.com/a") != NF.key_of("https://cnbc.com:8443/a")
    one = article("Nvidia falls after chip bill")
    collect(data, tmp_path, gal(Q, [one, dict(one, url=one["url"].replace("cnbc.com", "cnbc.com:443"), title="Nvidia falls after chip bill, live updates and more words here")]))
    assert [x["t"] for x in load(tmp_path, "US:NVDA")["items"] if x["k"] == "a"] == ["Nvidia falls after chip bill"]


def test_the_same_words_come_before_similar_ones(tmp_path):
    """An article like two stored ones went to the first of them and gave it the headline of the second, which then stood there twice."""
    a, c, b = ("Nvidia chief executive Jensen Huang tells Congress chips reached China" + x for x in ("", " by mistake again", " by mistake again today"))
    book = NF.Book(tmp_path, "US:NVDA")
    x = lambda t, s, h: {"t": t, "s": s, "d": f"2026-12-23T{h}:00Z", "u": f"https://{s}/{h}", "k": "a", "l": "en", "w": 1}
    assert not NF.same_story(NF.words(a), NF.words(b)) and NF.same_story(NF.words(a), NF.words(c)) and NF.same_story(NF.words(b), NF.words(c))
    for y in (x(a, "a.com", "10"), x(b, "b.com", "11"), x(c, "c.com", "09"), x(b, "d.com", "08")):
        book.add(y)
    assert sorted((y["t"], y["s"], y["n"]) for y in book.items) == [(c, "c.com", 1), (b, "d.com", 1)]


def test_stored_lists_are_read_again_when_the_rules_change(data, tmp_path, monkeypatch):
    collect(data, tmp_path, gal(Q, [article("Nvidia falls after chip bill"), article("Apple supplier raises its forecast")]))
    p = tmp_path / "live" / "news" / "US_NVDA.json"
    d = json.loads(p.read_text())
    old = lambda t, u, h, **k: {"t": t, "s": "X", "d": f"2026-12-22T{h}:00Z", "u": u, "k": "a", "l": "en", "w": 1, **k}
    d["items"] += [old("Farmers grow more apples", "https://x.com/1", "10"), old("Nvidia opens an office", "https://x.com:443/2", "11"), old("Nvidia opens an office", "https://y.com/2", "12", s="Y"),
                   old("英伟达收涨0.39%，成交额11.92亿美元", "https://x.com/3", "13", l="zh"), old("AI chips are everywhere", "https://x.com/4", "14", e=1, w=0), old("Any video", "https://www.youtube.com/watch?v=q", "15", k="v", w=0)]
    p.write_text(json.dumps(d))
    stored = lambda: [(x["t"], x["k"], x["w"], x["u"]) for x in load(tmp_path, "US:NVDA")["items"] if x["s"] in "XY"]
    collect(data, tmp_path, {})
    assert len(stored()) == 6                                                                              # the same rules: nothing is touched
    monkeypatch.setattr(NF, "RULES", "other")
    c = collect(data, tmp_path, {})
    assert c.state["rules"] == "other" and c.notes["gone with the new rules"] == 2
    assert stored() == [("Any video", "v", 0, "https://www.youtube.com/watch?v=q"), ("AI chips are everywhere", "a", 0, "https://x.com/4"), ("英伟达收涨0.39%，成交额11.92亿美元", "m", 1, "https://x.com/3"),
                        ("Nvidia opens an office", "a", 1, "https://x.com/2")]
    assert any(x["s"] == "CNBC Television" for x in load(tmp_path, "US:NVDA")["items"])


def test_known_links_are_not_added_again_and_nothing_is_written_twice(data, tmp_path):
    pages = gal(Q, [article("Nvidia falls after chip bill"), article("Apple supplier raises its forecast")])
    collect(data, tmp_path, pages)
    before = {p.name: p.read_bytes() for p in (tmp_path / "live/news").glob("*.json")}
    c = collect(data, tmp_path, {}, NOW)
    after = {p.name: p.read_bytes() for p in (tmp_path / "live/news").glob("*.json")}
    assert before.keys() == after.keys() and all(before[k] == after[k] for k in before if k != "state.json")
    book = c.book("US:NVDA")
    assert not book.add({"t": "Nvidia falls after chip bill", "s": "CNBC", "d": "2026-12-23T11:40Z", "u": NF.clean_link("http://cnbc.com/nvidia-falls-after-chip-bill/?utm_source=x"), "k": "a", "l": "en", "w": 1})


def test_same_input_gives_the_same_files(data, tmp_path):
    rows = [article(f"Nvidia wins order number {i} worth ${i} billion", at=f"2026-12-23T11:{i % 60:02d}:00Z") for i in range(40)]
    a, b = (collect(data, tmp_path, gal(Q, rows), out=o) for o in ("one", "two"))
    assert load(tmp_path, "US:NVDA", "one") == load(tmp_path, "US:NVDA", "two") and a.notes == b.notes


def test_sites_that_are_not_on_the_list_and_old_pages_are_left_out(data, tmp_path):
    rows = [article("Nvidia falls after chip bill", "some-blog.example"), article("Nvidia rises on demand from China", path="2026/11/02/nvidia"), article("Nvidia rises on demand from India", path="2026/12/22/nvidia")]
    collect(data, tmp_path, gal(Q, rows))
    assert [x["t"] for x in load(tmp_path, "US:NVDA")["items"] if x["k"] == "a"] == ["Nvidia rises on demand from India"]


# ------------------------------------------------------------------ 30 days, two files, hours
def test_long_lists_go_into_two_files_and_old_items_leave(data, tmp_path):
    rows = [article(f"Nvidia supplier {i} reports sales of {i} units", at=(Q - timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")) for i in range(1, 260)]
    collect(data, tmp_path, gal(Q, rows))
    main, rest = load(tmp_path, "US:NVDA"), load(tmp_path, "US:NVDA", more=True)
    assert len(main["items"]) >= 100 and main["older"] == len(rest["items"]) and len(main["items"]) + len(rest["items"]) == 260        # and one video
    assert min(x["d"] for x in main["items"]) > max(x["d"] for x in rest["items"])
    assert sum(n for _, n in main["hr"]) == 259
    later = NOW + timedelta(days=30)
    collect(data, tmp_path, {}, later)
    assert load(tmp_path, "US:NVDA")["items"] == [] and load(tmp_path, "US:NVDA", more=True) is None


def test_hours_count_only_articles_of_the_open_list(data, tmp_path):
    collect(data, tmp_path, gal(Q, [article("Nvidia falls after chip bill"), article("NVDA INVESTOR ALERT: class action lawsuit filed against Nvidia", "prnewswire.com")]))
    d = load(tmp_path, "US:NVDA")
    assert d["hr"] == [[NF.hour("2026-12-23T11:40Z"), 1]] and {x["k"] for x in d["items"]} == {"a", "m", "v"}


# ------------------------------------------------------------------ gaps, refusals
def test_missing_quarters_are_filled_newest_first(data, tmp_path):
    pages = {**gal(Q, [article("Nvidia falls after chip bill")]), **gal(Q - timedelta(days=9), [article("Nvidia opens new office in Taiwan for 500 workers", at="2026-12-14T11:46:00Z")])}
    c = collect(data, tmp_path, pages)
    assert c.missing() == [q for q in c.missing() if NOW - q <= timedelta(hours=NF.LATE_H)] and len(c.missing()) > 0         # a late file may still come
    assert [x["d"][:10] for x in load(tmp_path, "US:NVDA")["items"]] == ["2026-12-23", "2026-12-20", "2026-12-14"]
    assert 0 < c.state["full"] < 0.01                                                    # hours without a file are not called complete


def test_a_failing_source_is_said_and_tried_again(data, tmp_path):
    pages = {NF.GAL.format(Q + timedelta(minutes=k)): Answer(503) for k in NF.MINUTES}
    c = collect(data, tmp_path, pages)
    assert c.state["gdelt"]["failed"] == "2026-12-23T12:07Z" and Q in c.missing()
    feeds = c.state["feeds"]
    assert all(f["why"] == "HTTP 404" and "read" not in f for f in feeds.values()) and len(feeds) >= 30


RSS = b"""<?xml version="1.0"?><rss><channel><title>x</title><item><title><![CDATA[Apple &amp; Nvidia sign chip deal]]></title><link>https://www.bbc.co.uk/news/1?at_medium=RSS</link><pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>No date: Nvidia rises</title><link>https://www.bbc.co.uk/news/2</link></item></channel></rss>"""
ATOM = b"""<feed xmlns:media="x"><title>c</title><entry><title>What comes next for chip makers</title><link rel="alternate" href="https://www.youtube.com/watch?v=xyz"/><published>2026-12-23T09:00:00+00:00</published>
<media:group><media:description>Our guest explains why Nvidia fell this week and what the export bill changes.
https://example.com
Subscribe to us</media:description></media:group></entry></feed>"""


def test_feeds_and_videos(data, tmp_path):
    bbc = "https://feeds.bbci.co.uk/news/business/rss.xml"
    tube = "https://www.youtube.com/feeds/videos.xml?channel_id=UCqoSrYgusd8ZddtMoWhjHYA"
    c = collect(data, tmp_path, {bbc: Answer(200, RSS, {"ETag": '"1"'}), tube: ATOM})
    items = load(tmp_path, "US:NVDA")["items"]
    assert ("Apple & Nvidia sign chip deal", "BBC News", "a", 1) in [(x["t"], x["s"], x["k"], x["w"]) for x in items]
    v = next(x for x in items if x["u"].endswith("xyz"))
    assert v["k"] == "v" and v["w"] == 0 and v["x"] == "Our guest explains why Nvidia fell this week and what the export bill changes."       # named in the description only
    assert not any("No date" in x["t"] for x in items)                                    # no time, no guess
    seeded = next(x for x in items if x["u"].endswith("abc"))
    assert seeded["e"] == 1 and seeded["d"].startswith("2026-12-20") and not any("Too old" in x["t"] for x in items)
    web = Web({bbc: Answer(304)})
    c = NF.Collector(data, tmp_path / "live", NOW + timedelta(minutes=15), session=web)
    c.feeds()
    assert dict(web.asked)[bbc]["If-None-Match"] == '"1"' and c.state["feeds"][bbc]["read"] == "2026-12-23T12:22Z"


def test_no_personal_data_in_requests(data, tmp_path):
    web = Web()
    c = NF.Collector(data, tmp_path / "live", NOW, session=web)
    c.feeds()
    c.gdelt(NF.time.time() + 5)
    assert web.asked and all("+http" not in h["User-Agent"] and "@" not in h["User-Agent"] and "Horace" not in str((u, h)) for u, h in web.asked)


# ------------------------------------------------------------------ what a fund follows
def test_news_about_what_a_fund_follows(data, tmp_path):
    c = collect(data, tmp_path, gal(Q, [article("Gold prices fall to three-week low as yields rise", "cnbc.com"), article("S&P 500 closes lower for a third day", "cnbc.com"), article("S&P 500 closes lower on Nvidia", "bbc.com")]))
    assert c.follows == {"US:GLD": ["gold"], "US:SPY": ["sp500"]}
    assert [x["t"] for x in json.loads((tmp_path / "live/news/topic/gold.json").read_text())["items"]] == ["Gold prices fall to three-week low as yields rise"]
    state = json.loads((tmp_path / "live/news/state.json").read_text())
    assert state["follows"]["US:GLD"] == ["gold"] and state["topics"]["gold"]


def test_every_fund_of_the_site_has_a_topic_that_exists():
    for key in {k for _, t in NN.FOLLOWS for k in t}:
        assert key.startswith("=") or key in NN.TOPICS, key


def test_lists_are_sound():
    src = NF.Sources()
    assert not set(json.loads(NF.SOURCES.read_text())["finance"]) & set(json.loads(NF.SOURCES.read_text())["general"])
    assert src.site("www.sc.stock.cnfol.com") == ("中金在線", 2) and src.site("k.sina.com.cn") is None and src.site("notcnbc.com") is None and src.site("m.163.com")[1] == 1
    for sid, (only, names, need, never) in NN.read_names().items():
        assert names or need or never, sid


def test_half_written_files_never_go_out(data, tmp_path):
    collect(data, tmp_path, gal(Q, [article("Nvidia falls after chip bill")]))
    assert not list((tmp_path / "live").rglob("*.tmp"))


@pytest.mark.skipif(not shutil.which("python3"), reason="no python3")
def test_needs_only_requests():
    """The live job installs nothing but "requests"."""
    code = "import sys; sys.modules['numpy'] = None; sys.modules['pandas'] = None; import engine.newsfeed"
    assert subprocess.run(["python3", "-c", code], cwd=Path(__file__).resolve().parents[1], capture_output=True).returncode == 0


# ------------------------------------------------------------------ beside the prices
def test_the_live_job_runs_it_beside_the_prices(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import live_keeper as LK

    class Site:
        folder, sha = tmp_path, ""
    started = []

    class Job:
        def __init__(self, cmd, cwd):
            started.append(cmd)
            self.code = None

        def poll(self):
            return self.code

        def terminate(self):
            self.code = -15

        def wait(self, t):
            return self.code
    monkeypatch.setattr(LK.subprocess, "Popen", Job)
    clock = [1000.0]
    monkeypatch.setattr(LK.time, "time", lambda: clock[0])
    c = LK.Collector(tmp_path / "live", Site())
    assert not c.tend() and not started                                                  # the site's data isn't there yet
    c.site.sha = "abc"
    assert not c.tend() and len(started) == 1 and "engine.newsfeed" in started[0]
    clock[0] += 700
    assert not c.tend() and len(started) == 1                                            # still at work: no second one
    c.job.code = 0
    assert c.tend() and len(started) == 2                                                # done: publish, and the next one starts
    clock[0] += LK.COLLECT_MAX_S + 1
    c.tend()
    assert len(started) == 3                                                             # one that hangs is stopped
    c.stop()
    assert c.job is None


def test_the_owner_hears_when_the_list_of_articles_is_silent():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import live_keeper as LK
    now = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)
    assert LK.trouble(now, {}, {}, None, "2026-12-26T03:00Z") == []
    assert "GDELT" in LK.trouble(now, {}, {}, None, "2026-12-20T03:00Z")[0]


# ------------------------------------------------------------------ broken entries and refusals (found in the review of December 25, 2026)
def test_one_broken_link_or_file_stops_nothing(data, tmp_path):
    bbc, bad = "https://feeds.bbci.co.uk/news/business/rss.xml", "https://[bad/x"
    good = article("Nvidia raises its forecast after strong demand", "cnbc.com")
    broken = [dict(good, url=bad), dict(good, url=5), dict(good, title=None), dict(good, lang=None), ["no", "article"], dict(good, url=bad, domain="")]
    rss = RSS.decode().replace("</channel>", f"<item><title>Nvidia broken</title><link>{bad}</link><pubDate>Wed, 23 Dec 2026 11:00:00 GMT</pubDate></item></channel>").encode()
    cut = gal(Q, [good], minute=2)
    cut = {u: x[:12] + b"\xff\xff\xff" + x[15:] for u, x in cut.items()}                    # a file damaged on its way
    collect(data, tmp_path, {bbc: Answer(200, rss), **gal(Q - timedelta(minutes=15), [*broken, good]), **cut})
    titles = [x["t"] for x in load(tmp_path, "US:NVDA")["items"]]
    assert good["title"] in titles and "Apple & Nvidia sign chip deal" in titles and "Nvidia broken" not in titles
    assert not NF.usable(bad) and not NF.usable("") and not NF.usable(None) and NF.usable("https://a.com/x")
    # damaged for good: after some hours it counts as missing, so it isn't fetched for 30 days
    c = NF.Collector(data, tmp_path / "later", Q + timedelta(hours=NF.LATE_H + 1), session=Web(cut))
    c.gdelt(NF.time.time() + 20)
    assert Q not in c.missing()


def test_a_source_that_refuses_is_asked_less_and_less(data, tmp_path):
    tube = "https://www.youtube.com/feeds/videos.xml?channel_id=UCqoSrYgusd8ZddtMoWhjHYA"

    def asked(code):
        web, state = Web({tube: Answer(code) if code != 200 else ATOM}), None
        for k in range(24 * 6):                                                               # a day, every 10 minutes
            c = NF.Collector(data, tmp_path / str(code), NOW + timedelta(minutes=10 * k), session=web)
            c.state = state or c.state
            c.feeds()
            state = c.state
        return sum(u == tube for u, _ in web.asked)
    assert asked(429) <= 7 and asked(403) <= 7 < asked(200)
    assert [NF.rest({"why": "HTTP 429", "fails": n}, 1500) for n in (1, 2, 3, 9)] == [3000, 6000, 12000, 21600]
    assert NF.rest({"why": "HTTP 404", "fails": 1}, 7000) == NF.FEED_S and NF.rest({"why": "HTTP 404", "fails": 3}, 7000) == 7000 and NF.rest({}, 7000) == 7000
