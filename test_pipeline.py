"""
test_pipeline.py — offline self-test for the SUBSEAWATCH pipeline.

Runs classify -> store -> generate against a bundled fixture (no network),
then asserts the rendered dashboard has no leftover placeholders and that
classification produced sensible fields.

Run:  python test_pipeline.py
"""

import os
import json
import tempfile

import config
import classify
import store
import generate_dashboard

FIXTURE = [
    {"co": "S7", "source": "t", "title": "Subsea7 awarded $900 million iEPCI contract by Equinor for Bay du Nord offshore Canada",
     "url": "https://x/1", "summary": "", "date": "Wed, 14 May 2026 08:00:00 GMT"},
    {"co": "SAI", "source": "t", "title": "Saipem secures $1.0 billion offshore contract in Angola Greater PAJ",
     "url": "https://x/2", "summary": "", "date": "2026-04-22"},
    {"co": "BH", "source": "t", "title": "Baker Hughes reports Q1 2026 backlog and book-to-bill results",
     "url": "https://x/3", "summary": "", "date": "2026-04-24"},
    {"co": "S7", "source": "t", "title": "Subsea7 Saipem merger integration pending Brazil antitrust clearance",
     "url": "https://x/4", "summary": "", "date": "2026-05-01"},
]


def test_classification():
    out = classify.classify_all(FIXTURE)
    assert len(out) == 4, "all items should classify"
    by_url = {i["url"]: i for i in out}
    assert by_url["https://x/1"]["region"] == "Canada"
    assert by_url["https://x/1"]["operator"] == "Equinor"
    assert by_url["https://x/1"]["value"] in ("$500M–1B", "$1B+")
    assert by_url["https://x/2"]["region"] == "West Africa"
    assert by_url["https://x/2"]["value"] == "$1B+"
    assert by_url["https://x/3"]["tag"] == "financial"
    assert by_url["https://x/4"]["tag"] == "merger"
    # dates normalized to ISO
    assert by_url["https://x/1"]["date"] == "2026-05-14"
    print("[ok] classification")


def test_dedup():
    dupes = classify.classify_all(FIXTURE + FIXTURE)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "awards.json")
        old = config.AWARDS_DB_PATH
        config.AWARDS_DB_PATH = path
        try:
            merged = store.store(dupes)
            assert len(merged) == 4, f"dedup failed, got {len(merged)}"
        finally:
            config.AWARDS_DB_PATH = old
    print("[ok] dedup")


def test_render():
    items = classify.classify_all(FIXTURE)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "dash.html")
        generate_dashboard.render(items, output_path=out)
        html = open(out, encoding="utf-8").read()
    assert "__LIVE_AWARDS_JSON__" not in html, "live placeholder not replaced"
    assert "__LAST_RUN_TIMESTAMP__" not in html, "timestamp placeholder not replaced"
    assert ("const LIVE_AWARDS = [" in html) or ("const LIVE_AWARDS = (typeof [" in html)
    assert "http-equiv=\"refresh\"" in html, "auto-refresh not injected"
    print("[ok] render")


def test_relevance_and_reassign():
    noisy = FIXTURE + [
        # off-topic opinion piece -> should be dropped by relevance gate
        {"co": "S7", "source": "t", "title": "Opinion: why oil executives feel optimistic about the future",
         "url": "https://x/opinion", "summary": "", "date": "2026-05-02"},
        # feed says SLB but headline is clearly Saipem -> reassign to SAI
        {"co": "SLB", "source": "t", "title": "Saipem wins offshore EPCI contract in Angola",
         "url": "https://x/reassign", "summary": "", "date": "2026-05-03"},
        # names no competitor at all -> cross-mention, dropped
        {"co": "BH", "source": "t", "title": "Oil price rises on OPEC supply news",
         "url": "https://x/xmention", "summary": "", "date": "2026-05-04"},
    ]
    out = classify.classify_all(noisy)
    urls = {i["url"]: i for i in out}
    assert "https://x/opinion" not in urls, "off-topic item should be filtered"
    assert "https://x/xmention" not in urls, "cross-mention should be dropped"
    assert urls["https://x/reassign"]["co"] == "SAI", "should reassign to Saipem"
    print("[ok] relevance + reassign")


def test_fuzzy_dedup():
    items = classify.classify_all([
        {"co": "SAI", "source": "a", "title": "Saipem secures $1 billion offshore contract in Angola Greater PAJ",
         "url": "https://a/1", "summary": "", "date": "2026-04-22"},
        {"co": "SAI", "source": "b", "title": "Saipem wins $1bn Angola Greater PAJ offshore contract award",
         "url": "https://b/2", "summary": "", "date": "2026-04-23"},
    ])
    with tempfile.TemporaryDirectory() as d:
        old = config.AWARDS_DB_PATH
        config.AWARDS_DB_PATH = os.path.join(d, "awards.json")
        try:
            merged = store.store(items)
            assert len(merged) == 1, f"cross-outlet dupes should collapse, got {len(merged)}"
        finally:
            config.AWARDS_DB_PATH = old
    print("[ok] fuzzy dedup")


if __name__ == "__main__":
    test_classification()
    test_dedup()
    test_render()
    test_relevance_and_reassign()
    test_fuzzy_dedup()
    print("\nAll tests passed.")
