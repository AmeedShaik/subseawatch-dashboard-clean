"""Offline tests for help_page.py. Works on Windows; needs no repo data."""
import json
import os
import tempfile
from datetime import date

import help_page as H

TODAY = date(2026, 12, 21)
TABS = [("feed", "NEWS FEED", "index.html", None), ("analytics", "ANALYTICS", "analytics.html", None),
        ("brandnew", "BRAND NEW", "brandnew.html", None), ("help", "HELP", "help.html", None)]


def write(d, name, content):
    with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as fh:
        fh.write(content if isinstance(content, str) else json.dumps(content))


def test_guide_complete():
    keys = set(H.TAB_GUIDE)
    for k in ("feed", "analytics", "technology", "bids", "opportunities", "warroom", "help"):
        assert k in keys, k
    for k, _, _ in H.QUESTIONS and [(q[1], 0, 0) for q in H.QUESTIONS]:
        assert k in keys
    assert len({t for t, _ in H.GLOSSARY}) == len(H.GLOSSARY)
    print("[ok] guide covers every tab; glossary unique")


def test_health():
    with tempfile.TemporaryDirectory() as d:
        write(d, "awards.json", [{"date": "2026-12-19"}, {"date": "2026-12-01"}])
        write(d, "market_news.json", [{"date": "2026-11-01"}])                                   # 50 days: stale (limit 10)
        write(d, "watch_items.json", [{"as_of": "2026-12-10"}, {"as_of": "2026-11-19"}])         # oldest 32 days: stale (limit 30)
        write(d, "company_facts.json", {"fti": {"as_of": "2026-10-29"}, "saipem7": {"as_of": "2026-11-19"}})   # 53 days: fresh
        write(d, "report_meta.json", {"technology_reviewed": "2026-12-18", "bid_reviewed": "garbage"})
        write(d, "opportunities.csv", "id,stage,as_of\na,Pre-FID,2026-12-19\nb,Pre-FID,2026-12-15\nc,Execution,2025-01-01\n")
        h = dict((x["label"], x) for x in H.health(d, TODAY))
        assert h["Awards feed"]["status"] == "Fresh" and h["Awards feed"]["age"] == 2          # newest item
        assert h["Subsea market news"]["status"] == "Stale" and h["Subsea market news"]["age"] == 50
        assert h["Watch banner"]["status"] == "Stale" and h["Watch banner"]["age"] == 32        # oldest item
        assert h["Company figures"]["status"] == "Fresh" and h["Company figures"]["age"] == 53
        assert h["Technology scores"]["status"] == "Fresh" and h["Bid matrix scores"]["status"] == "Unknown"
        assert h["Opportunity rows"]["age"] == 6 and h["Opportunity rows"]["status"] == "Fresh"   # execution rows ignored
        assert h["Technology headlines"]["status"] == "Not set up" and h["Tender results (optional)"]["status"] == "Not set up"
        assert h["War-Room baseline"]["status"] == "Not set up"
    with tempfile.TemporaryDirectory() as d3:
        assert all(x["status"] == "Not set up" for x in H.health(d3, TODAY))                     # empty folder: no crash
    print("[ok] data health: content dates, oldest-vs-newest rules, missing and bad files")


def test_example_and_render():
    parts = dict((k, {"pts": 10, "max": 20, "note": "n"}) for k in ("timing", "fit", "size", "open", "evidence"))
    opps = [{"project": "Venus <b>", "priority": {"rank": 1, "score": 82.0, "parts": parts}}, {"project": "B", "priority": {"rank": 2, "score": 50, "parts": parts}}]
    ex = H.example(opps=opps)
    assert ex["project"] == "Venus <b>" and len(ex["parts"]) == 5 and H.example(opps=[]) is None and H.example(opps=[{"project": "x"}]) is None
    with tempfile.TemporaryDirectory() as d:
        write(d, "watch_items.json", [{"as_of": "2026-01-01"}])
        out = os.path.join(d, "help.html")
        H.render(items=[], output_path=out, opps=opps, today=TODAY, tabs=TABS, data_dir=d)
        with open(out, encoding="utf-8") as fh:
            page = fh.read()
    assert "__BODY__" not in page and "BRAND NEW" in page and "No guide entry yet" in page      # unknown tab still gets a card
    assert "Venus &lt;b&gt;" in page and "Venus <b>" not in page                                 # escaped
    assert page.count('id="tab-help"') == 1 and "stale" in page.lower() and "How a score is built" in page
    with tempfile.TemporaryDirectory() as d2:
        no_ex = os.path.join(d2, "h.html")
        H.render(items=[], output_path=no_ex, opps=[], today=TODAY, tabs=TABS, data_dir=d2)
        with open(no_ex, encoding="utf-8") as fh:
            assert "How a score is built" not in fh.read()                                        # no example when none exists
    print("[ok] render: escaping, unknown tab card, worked example optional")


if __name__ == "__main__":
    test_guide_complete(); test_health(); test_example_and_render()
    print("All help-page tests passed.")
