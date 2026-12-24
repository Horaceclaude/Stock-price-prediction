"""A trial of the news and video collector (engine/newsfeed.py) on GitHub's machines, by hand from the "Diagnose data" workflow
(what: collector). It works in an empty folder, prints what it read, how much that is and a sample of headlines, and publishes nothing."""
from __future__ import annotations

import json
import random
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(data: str, seconds: str = "300"):
    out, seconds = Path(tempfile.mkdtemp()), seconds if seconds.isdigit() else "300"
    for _ in range(2):                                                      # the second time: only what is new, and gaps
        subprocess.run([sys.executable, "-m", "engine.newsfeed", "--data", data, "--out", str(out), "--seconds", seconds], cwd=ROOT, check=True)
        seconds = "20"
    news = out / "news"
    state = json.loads((news / "state.json").read_text())
    for f in state["feeds"].values():
        print("source:", f["name"], "| read", f.get("read"), "| failed", f.get("failed"), f.get("why"))
    names = {r["id"]: r["n"] for r in json.loads((Path(data) / "index.json").read_text())}
    files = [p for p in news.glob("*.json") if p.stem != "state"]
    print(len(files), "files", sum(p.stat().st_size for p in files), "bytes; topics", sum(p.stat().st_size for p in news.glob("topic/*.json")), "bytes; days", state["days"])
    rows, per, kinds, sites = [], Counter(), Counter(), Counter()
    for p in files:
        d = json.loads(p.read_text())
        for x in d["items"]:
            rows.append((d["id"], x))
            per[d["id"]] += 1
            kinds[x["k"] + str(x["w"])] += 1
            sites[x["s"]] += 1
    print("kinds", kinds, "| names with something:", len(per), "of", len(names), "| most:", per.most_common(30))
    print("sites", sites.most_common(80))
    random.seed(7)
    for sid, x in random.sample(rows, min(220, len(rows))):
        print("ITEM", sid, names.get(sid, "")[:16], "|", x["d"], x["k"], x["w"], x.get("n", ""), x["s"], "|", x["t"][:140], "|", x["u"][:110])


if __name__ == "__main__":
    main(*sys.argv[1:])
