"""Write data/quick.json (the Quick trades ranking) from an already published data folder.

Used by the website-only deploy, so a design update can show the ranking without waiting for the nightly run:
    python scripts/quick_from_site_data.py build/data
Standard library only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.pipeline import quick  # noqa: E402

folder = Path(sys.argv[1] if len(sys.argv) > 1 else "build/data")
data = quick.from_site_data(folder)
(folder / "quick.json").write_text(json.dumps(data, separators=(",", ":"), allow_nan=False))
print(f"quick.json: {len(data['rows'])} securities")
