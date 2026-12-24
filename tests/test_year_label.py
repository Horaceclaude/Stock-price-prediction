"""The one-year label comes from the score alone, by fixed ranges: a higher score never has a worse label. What the points can't show
(a dead price, a fund with built-in borrowing, less than cash) limits the score itself, with the reason in both wordings."""
import math
import re
from pathlib import Path

import pytest

from engine.pipeline import score as SC

ROOT = Path(__file__).resolve().parents[1]
ORDER = ["Avoid", "Reduce", "Hold", "Buy", "Strong Buy"]


def limits(excess=0.05, flags=(), odds=0.6, days=60, etf=None):
    return SC.score_limits({"traded_60": days, "etf": etf, "forecast": {"prob_beat_cash": odds}}, excess, list(flags))


def test_one_label_per_whole_number_and_never_a_worse_one_for_a_higher_score():
    seen, before = {}, 0
    for k in range(0, 1001):
        x = k / 10
        place = ORDER.index(SC.label(x))
        assert place >= before
        before = place
        seen.setdefault(math.floor(x + 0.5), set()).add(SC.label(x))
    assert all(len(v) == 1 for v in seen.values())
    assert [SC.label(x) for x in (29.4, 29.5, 44.4, 44.5, 59.4, 59.5, 74.4, 74.5)] == ["Avoid", "Reduce", "Reduce", "Hold", "Hold", "Buy", "Buy", "Strong Buy"]


@pytest.mark.parametrize("k,caps", [({}, []), ({"excess": 0.0}, [59]), ({"excess": -0.02}, [59]), ({"odds": 0.54}, [74]), ({"odds": None}, [74]),
                                    ({"flags": ["price data is 9 days old"]}, [74]), ({"flags": ["Altman Z in the distress zone", "Beneish M-score flags possible earnings manipulation"]}, [29, 74]),
                                    ({"days": 30}, []), ({"days": 29}, [59]), ({"days": 6}, [59]), ({"days": 5}, [29]), ({"days": 0}, [29]), ({"days": None}, []),
                                    ({"etf": {"leveraged_inverse": True}}, [59])])
def test_the_limits(k, caps):
    got = limits(**k)
    assert [x["at_most"] for x in got] == caps
    for x in got:
        assert len(x["why"]) == 2 and all(len(w) > 20 for w in x["why"]) and re.findall(r"\d+", x["why"][0]) == re.findall(r"\d+", x["why"][1])


def test_a_limit_keeps_the_label_in_its_range():
    for cap in (29, 59, 74):
        assert ORDER.index(SC.label(cap)) == ORDER.index(SC.label(cap + 1)) - 1          # the highest score of one range


def test_the_page_names_the_same_ranges_and_limits():
    app = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
    for low, name in SC.LABELS:
        high = min([x for x, _ in SC.LABELS if x > low] or [101]) - 1
        assert app.count(f"{name} {low}–{high}") == 2, name
    assert app.count(f"fewer than {SC.THIN_DAYS} of the last 60 days") == 2 and app.count(f"fewer than {SC.DEAD_DAYS} of them") == 2
    assert "limited(sc)" in app
