"""The project is written in American English with the US date order ("Dec 24, 2026"): the pages, the programs, their comments and the
guides. Left alone: what other people wrote (names, headlines, the exchange's own words) and lines marked us-ok, which read old data files."""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# other people's words: the exchange's headline categories, names and headlines of companies, words looked for in reports and headlines
THEIRS = {"site/news_words.json", "site/news_names.txt", "tests/test_filings.py", "tests/test_coverage.py", "tests/test_american.py"}
THEIR_LINE = re.compile(r"us-ok|SUMMARISED|Signal Centre|\"cancelled\"|\(Cancelled|\"Privatisation\"|annualised new premium|https?://|[A-Z][a-z]{2}, \d\d [A-Z][a-z]{2} \d{4} \d\d:")
WORDS = re.compile(r"\b(?:maths|towards|afterwards|gr[e]y|judgement|scept\w+|modell(?:ed|ing)|(?:un)?labell(?:ed|ing)|cancell(?:ed|ing)|centred?|centres|licences?|programmes?|defence|offence|catalogue|"
                   r"analys(?:ed|ing|er)|(?:it|they|site|page|program|model|which|that|who|we) analyses|whilst|learnt|cheques?|practis\w+|\w*(?:colour|favour|behaviour|neighbour|labour|honour|rumour)\w*|"
                   r"(?:annual|standard|normal|real|optim|recogn|organ|summar|general|special|capital|amort|util|minim|maxim|emphas|critic|stabil|regular|author|final|item|memor|penal|"
                   r"prior|categor|initial|synthes|visual|winsor|vector|popular|crystall|privat|local|character|apolog|custom|monet|equal)is(?:e[drs]?|ers|ing|ations?))\b", re.I)
MONTH = "(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
DAY_FIRST = re.compile(rf"(?<![\w.:/%$#-])(?:[12]\d|3[01]|0?[1-9]) {MONTH}\b(?!\w)(?! (?:[12]?\d|3[01])\b(?!\d))")


def files():
    names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    return [n for n in names if re.search(r"\.(js|py|md|html|css|yml|json|txt)$", n) and n not in THEIRS and not n.startswith(("tests/fixtures/", "site/vendor", ".github/"))
            and (ROOT / n).stat().st_size < 1_500_000]


def test_the_words_and_dates_are_american():
    names = files()
    if not names:
        pytest.skip("not a git checkout")
    bad = [f"{n}:{i}: {m.group(0)}" for n in names for i, line in enumerate((ROOT / n).read_text(encoding="utf8").split("\n"), 1) if not THEIR_LINE.search(line)
           for m in (WORDS.search(line), DAY_FIRST.search(line)) if m]
    assert not bad, f"{len(bad)}: " + " | ".join(bad[:40])


def test_the_rules_find_what_they_should():
    for x in ("the maths of it", "grey zone", "annualised", "favourable", "two programmes", "labelled", "centre", "optimisation", "towards", "the site analyses"):
        assert WORDS.search(x), x
    for x in ("math", "promise", "exercise", "noise", "rise", "surprises", "Budweiser", "analyst", "program", "center"):
        assert not WORDS.search(x), x
    assert DAY_FIRST.search("on 24 Dec 2026") and DAY_FIRST.search("since 4 April") and not DAY_FIRST.search("Dec 24, 2026") and not DAY_FIRST.search("in 2026 May")
