"""Download the forecast data currently published on GitHub Pages (used when the data branch has no
copy yet), so that a design-only update can be deployed without rerunning the model."""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

out = Path(sys.argv[1] if len(sys.argv) > 1 else "build/data")
owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
base = f"https://{owner.lower()}.github.io/{repo}/data/"
s = requests.Session()


def get(rel: str) -> bool:
    r = s.get(base + rel, timeout=60)
    if r.status_code != 200:
        return False
    p = out / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(r.content)
    return True


if not get("index.json"):
    sys.exit(f"No published data found at {base} - run the 'Nightly forecast' workflow first.")
for rel in ("meta.json", "markets/US.json", "markets/HK.json"):
    get(rel)
ids = [x["id"] for x in json.loads((out / "index.json").read_text())]
with ThreadPoolExecutor(16) as ex:
    ok = sum(ex.map(lambda i: get("stocks/" + i.replace(":", "_") + ".json"), ids))
print(f"downloaded {ok}/{len(ids)} stock files from {base}")
