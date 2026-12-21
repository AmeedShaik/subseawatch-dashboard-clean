"""Offline tests for freshness.py (no network, no repo data needed). Works on Windows."""
import json
import os
import tempfile
from datetime import datetime, timezone

import freshness as F

NOW = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)


def ago(hours):
    from datetime import timedelta
    return F._iso(NOW - timedelta(hours=hours))


def row(label, status, age, stale, aging=10, howto="fix it", updated="2026-12-01"):
    return dict(label=label, file="x.json", kind="you", used="u", updated=updated, age=age, status=status, detail="", aging=aging, stale=stale, howto=howto)


def test_heartbeat():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "data", "run_status.json")
        s = F.record_scrape(120, p, NOW)
        assert s["last_scrape"] == F._iso(NOW) and s["last_scrape_items"] == 120 and s["failed_runs"] == 0
        later = F.record_scrape(0, p, NOW.replace(hour=14))
        assert later["last_scrape"] == F._iso(NOW) and later["failed_runs"] == 1 and later["last_run"].endswith("14:00:00Z")   # a 0-item scrape is NOT a success
        assert F.record_scrape(0, p, NOW.replace(hour=16))["failed_runs"] == 2
        assert F.record_scrape(40, p, NOW.replace(hour=18))["failed_runs"] == 0
        with open(p, "w") as fh:
            fh.write("not json")
        assert F.record_scrape(5, p, NOW)["last_scrape_items"] == 5                                                      # corrupt file recovers
    st = lambda h: F.scrape_state({"last_scrape": ago(h), "last_scrape_items": 9}, NOW)["level"]
    assert [st(1), st(6), st(7), st(12), st(13)] == ["ok", "ok", "late", "late", "stale"]
    assert F.scrape_state({}, NOW)["level"] == "unknown" and F.scrape_state({"last_scrape": "junk"}, NOW)["level"] == "unknown"
    print("[ok] heartbeat: success only when items arrive; ok / late / stale / unknown")


def test_prompts():
    news = [{"date": "2026-12-12", "title": "Saipem and Subsea7 secure EU approval for merger", "url": "u1"},
            {"date": "2026-11-10", "title": "Saipem Subsea7 antitrust update", "url": "old"},
            {"date": "2026-12-15", "title": "Brazil subsea tieback sanctioned", "url": "x"}]
    awards = [{"date": "2026-12-18", "scope": "TechnipFMC Announces Fourth-Quarter 2026 Results - Business Wire", "url": "u2"},
              {"date": "2026-12-19", "scope": "TechnipFMC Announces First-Quarter 2027 Earnings Release and Conference Call", "url": "u3"}]
    watch = [{"title": "SAIPEM7 MERGER", "text": "13 of 16 approvals", "as_of": "2026-12-05"}, {"title": "OTHER", "text": "unrelated", "as_of": "2026-01-01"}]
    p = F.prompts(awards, news, watch, {"fti": {"as_of": "2026-10-29"}}, [{"project": "Venus", "evidence": [{"title": "t"}]}, {"project": "B", "evidence": []}])
    ups = {x["file"]: x for x in p if x["kind"] == "update"}
    assert set(ups) == {"data/watch_items.json", "data/company_facts.json"}
    assert [e["url"] for e in ups["data/watch_items.json"]["evidence"]] == ["u1"]                     # older than as_of ignored; unrelated item skipped
    assert [e["url"] for e in ups["data/company_facts.json"]["evidence"]] == ["u2"]                   # 'Earnings Release and Conference Call' is not results
    assert [x for x in p if x["kind"] == "fyi"][0]["item"] == "1 tracked project(s)"
    assert F.prompts([], [], watch, {"fti": {"as_of": "2026-12-20"}}) == [] and F.prompts(None, None, None, None) == []
    print("[ok] update prompts: merger news, results headlines, no false trigger on announcements")


def test_report_and_text():
    rows = [row("Watch banner", "Stale", 32, 30, howto="Edit data/watch_items.json"), row("Company figures", "Aging", 85, 100, 80), row("Awards", "Fresh", 2, 21, 7)]
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "run_status.json"), "w") as fh:
            json.dump({"last_scrape": ago(30), "last_scrape_items": 12, "failed_runs": 3}, fh)
        rep = F.report(now=NOW, data_dir=d, rows=rows)
        assert len(rep["problems"]) == 2 and rep["aging"][0]["label"] == "Company figures" and F.needs_attention(rep)
        md = F.markdown(rep)
        assert "Watch banner is 32 days old (limit 30)" in md and "No scrape has returned data for 30 hours" in md and "Coming due soon" in md
        with open(os.path.join(d, "run_status.json"), "w") as fh:
            json.dump({"last_scrape": ago(1)}, fh)
        ok = F.report(now=NOW, data_dir=d, rows=[row("Awards", "Fresh", 2, 21, 7)])
        assert not F.needs_attention(ok) and ok["problems"] == []
        with open(os.path.join(d, "watch_items.json"), "w") as fh:
            json.dump([{"title": "SAIPEM7 MERGER", "text": "x", "as_of": "2026-12-01"}], fh)
        with open(os.path.join(d, "market_news.json"), "w") as fh:
            json.dump([{"date": "2026-12-15", "title": "Saipem7 deal completes", "url": "u"}], fh)
        assert F.needs_attention(F.report(now=NOW, data_dir=d, rows=[row("Awards", "Fresh", 2, 21, 7)]))           # an update prompt alone triggers an alert
    with tempfile.TemporaryDirectory() as d2:
        assert not F.needs_attention(F.report(now=NOW, data_dir=d2, rows=[]))                                      # nothing recorded yet: no false alarm
    print("[ok] report: stale rows, dead scrape, prompts, no false alarm on first run")


def test_chip():
    F.reset_cache()
    src = "<html><body><section><h2>Data health</h2></section></body></html>"
    R = [row("Awards", "Fresh", 2, 21, 7, updated="2026-12-19")]
    h = F.chip(src, now=NOW, rows=R)
    assert F.MARK in h and "window.SW_FRESH=" in h and 'id="health"' in h and h.count("</body>") == 1
    assert F.chip(h, now=NOW, rows=R) == h
    assert F.MARK in F.chip("<p>no body tag</p>", now=NOW, rows=R)
    print("[ok] chip: injected once, anchor id added, idempotent, no body tag tolerated")


if __name__ == "__main__":
    test_heartbeat(); test_prompts(); test_report_and_text(); test_chip()
    print("All freshness tests passed.")
