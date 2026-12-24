#!/usr/bin/env python3
"""The other names people type in the site's search: Google for GOOGL, 騰訊 or WeChat for 0700, China Construction Bank for CCB. Written to
data/names.json at every build of the website, from what the site already knows: the exchange's Chinese names (data/experts.json) and the
everyday names the news collector uses (site/news_names.txt, engine/names.py). Standard library only.   python3 scripts/search_names.py build/data

names.json: n: {id: "name;name"}, only names that the official name does not already give; t, s: the traditional Chinese characters in them and
their simplified forms, so that both ways of writing are found; same: {code that is not covered: the same company's listing that is}."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import names as N          # noqa: E402
from engine import newsnames as NN     # noqa: E402

# the same company on both exchanges: Hong Kong code, US ticker (used when only one of the two is covered)
PAIRS = [p.split() for p in """0005 HSBC, 0945 MFC, 1179 HTHT, 1698 TME, 2015 LI, 2057 ZTO, 2076 BZ, 2378 PUK, 2423 BEKE, 6160 ONC, 9618 JD, 9626 BILI, 9688 ZLAB,
9698 GDS, 9866 NIO, 9868 XPEV, 9888 BIDU, 9898 WB, 9901 EDU, 9961 TCOM, 9988 BABA, 9999 NTES""".replace("\n", " ").split(",")]

MORE = {"US:GOOGL": ["YouTube", "Android"], "US:BAC": ["BofA", "BoA"]}      # names that are no use for reading headlines


def bare(name: str) -> str:
    """A name of the news collector without its search pattern: 腾讯(?!音乐|网) → 腾讯."""
    out, depth = [], 0
    for c in name.replace("\\", ""):
        depth += c == "("
        if not depth:
            out.append(c)
        depth -= c == ")"
    return re.sub(r"\s+", " ", "".join(out)).strip()


def key(name: str) -> str:
    """How the search compares names (fold() in site/pagecore.js)."""
    return re.sub(r"[^a-z0-9\u3400-\u9fff]+", " ", re.sub(r"['’`.]", "", NN.fold(N.norm(name)).lower())).strip()


def build(index: list[dict], chinese: dict[str, str], table: dict | None = None) -> dict:
    table = NN.read_names() if table is None else table
    rows = {r["id"]: r for r in index}
    same = {}
    for hk, us in PAIRS:
        a, b = "HK:" + hk, "US:" + us
        if a not in rows and b in rows:
            same[hk] = b
        elif b not in rows and a in rows:
            same[us] = a
    of = {("HK:" + k if k.isdigit() else "US:" + k): v for k, v in same.items()}      # what is known about the one that is not covered
    found: dict[str, list[str]] = {}
    for src in ({k: [re.sub(r"-[A-Z]{1,3}$", "", N.norm(v))] for k, v in chinese.items()}, {k: v[1] for k, v in table.items()}, N.MANUAL, N.ZH_NAMES, MORE):
        for sid, names in src.items():
            sid = of.get(sid, sid)
            if sid in rows:
                found.setdefault(sid, []).extend(filter(None, (bare(x) for x in names)))
    for a, b in NN.TWINS:                                    # one company, two covered listings: its Chinese name finds both
        zh = {i: [x for x in found.get(i, []) if N.HAS_CJK.search(x)] for i in (a, b)}
        for i, other in ((a, b), (b, a)):
            if i in rows and other in rows:
                found.setdefault(i, []).extend(zh[other])
    out = {}
    for sid, names in sorted(found.items()):
        # a name inside a longer one of the same company is found anyway (騰訊 in 騰訊控股), and so is a part of the official name
        known, keep = [key(rows[sid]["n"])], []
        for x in sorted(dict.fromkeys(names), key=lambda x: -len(x)):
            k = key(x)
            if len(k) > 1 and not any(k in y if N.HAS_CJK.search(k) else re.search(rf"(?:^| ){re.escape(k)}", y) for y in known):
                known.append(k)
                keep.append(x)
        if keep:
            out[sid] = ";".join(keep)
    used = set(NN.fold("".join(out.values())))
    pairs = [(a, b) for a, b in zip(NN._T2S["t"], NN._T2S["s"]) if b in used]
    return {"n": out, "t": "".join(a for a, _ in pairs), "s": "".join(b for _, b in pairs), "same": same}


def main(data: str) -> None:
    d = Path(data)
    index = json.loads((d / "index.json").read_text(encoding="utf-8"))
    try:
        chinese = json.loads((d / "experts.json").read_text(encoding="utf-8")).get("zh") or {}
    except (OSError, ValueError):
        chinese = {}
    out = build(index, chinese)
    (d / "names.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"other names for the search: {len(out['n'])} securities, {(d / 'names.json').stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main(sys.argv[1])
