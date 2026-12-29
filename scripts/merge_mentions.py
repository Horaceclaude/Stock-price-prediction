"""Union two mention archives (experts/mentions.csv.gz) so that two jobs writing the data branch never lose rows.
    python scripts/merge_mentions.py OURS THEIRS   (writes the union into OURS)"""
import sys
from pathlib import Path

import pandas as pd

ours, theirs = Path(sys.argv[1]), Path(sys.argv[2])
if not theirs.exists():
    raise SystemExit(0)
a = pd.read_csv(ours) if ours.exists() else pd.DataFrame()
b = pd.read_csv(theirs)
m = pd.concat([b, a], ignore_index=True)            # ours last: on a clash our (newer) reading wins
if len(m) and {"video_id", "id"} <= set(m.columns):
    first = [c for c in ("tone0", "only_if", "ref", "ref_day") if c in m.columns]      # how a call was read on its first night: the older reading wins
    if first:
        m[first] = m.groupby(["video_id", "id"])[first].transform("first")
    m = m.drop_duplicates(subset=["video_id", "id"], keep="last").sort_values("published")
ours.parent.mkdir(parents=True, exist_ok=True)
m.to_csv(ours, index=False, compression="gzip")
print(f"mentions: {len(a)} ours + {len(b)} theirs -> {len(m)}")
