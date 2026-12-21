"""Offline tests for autopilot.py. The sample text is copied from TechnipFMC's real Q3 2026 earnings release. Works on Windows."""
import json
import os
import tempfile
from datetime import date, datetime, timezone

import autopilot as A

NOW = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)

Q3_TEXT = ("TechnipFMC Announces Third-Quarter 2026 Results October 29, 2026 Total Company inbound of $2.3 billion; Subsea orders of $2.1 billion "
           "Cash flow from operations of $531 million; free cash flow of $470 million Increased Subsea revenue guidance to a range of $9.6 - $9.8 billion for 2026 "
           "Anticipate Subsea inbound orders over the next five quarters to be at least $14.5 billion, when including expectations for 2027 "
           "Initiated Subsea financial guidance for 2027 Summary Financial Results from Continuing Operations Three Months Ended Change "
           "(In millions, except per share amounts) Sep. 30, 2026 Jun. 30, 2026 Sep. 30, 2025 Sequential Year-over-Year Revenue $2,895.8 $2,763.1 $2,647.3 4.8% 9.4% "
           "Net income $418.4 $362.7 $309.7 15.4% 35.1% Adjusted EBITDA $627.8 $581.9 $518.9 7.9% 21.0% Adjusted EBITDA margin 21.7% 21.1% 19.6% 60 bps 210 bps "
           "Inbound orders $2,319.5 $2,726.6 $2,648.1 (14.9%) (12.4%) Backlog $16,065.8 $16,440.0 $16,813.6 (2.3%) (4.4%) "
           "Total Company revenue in the third quarter was $2,895.8 million.")
Q3_HTML = ("<html><body><h1>TechnipFMC Announces Third-Quarter 2026 Results</h1><table><tr><td>Three Months Ended</td></tr><tr><td></td><td>Sep.&#160;30, 2026</td></tr>"
           "<tr><td>Revenue</td><td>$</td><td>2,895.8</td><td>$</td><td>2,763.1</td></tr><tr><td>Adjusted EBITDA margin</td><td>21.7</td><td>%</td></tr>"
           "<tr><td>Inbound orders</td><td>$</td><td>2,319.5</td></tr><tr><td>Backlog</td><td>$</td><td>16,065.8</td></tr></table>"
           "<p>Increased Subsea revenue guidance to a range of $9.6 &#8211; $9.8 billion for 2026</p><script>var x='Backlog 1';</script></body></html>")

SUBS = {"filings": {"recent": {
    "accessionNumber": ["0001628280-26-075503", "0001628280-26-068309", "0001628280-26-063228", "0001628280-26-063226"],
    "filingDate": ["2026-12-14", "2026-11-23", "2026-10-29", "2026-10-29"], "form": ["8-K", "8-K", "10-Q", "8-K"],
    "items": ["5.02,9.01", "1.01,2.03,9.01", "", "2.02,9.01"], "primaryDocument": ["a.htm", "b.htm", "c.htm", "fti-20261029.htm"]}}}
INDEX = {"directory": {"item": [{"name": "fti-20261029.htm"}, {"name": "R1.htm"}, {"name": "fti-20261029xex991.htm"}, {"name": "0001628280-26-063226-index.htm"}]}}


def fake_get(extra=None):
    base = "https://www.sec.gov/Archives/edgar/data/1681459/000162828026063226/"
    pages = {A.SUBS_URL: json.dumps(SUBS), base + "index.json": json.dumps(INDEX), base + "fti-20261029xex991.htm": Q3_HTML}
    pages.update(extra or {})

    def get(u):
        if u not in pages:
            raise IOError("404 " + u)
        return pages[u]
    return get


def test_parse():
    for txt in (Q3_TEXT, A.html_to_text(Q3_HTML)):
        p = A.parse_results(txt)
        assert (p["quarter"], p["year"], p["backlog_m"], p["inbound_m"], p["revenue_m"]) == (3, 2026, 16065.8, 2319.5, 2895.8)
        assert p["ebitda_margin"] == 21.7 and p["guide"] == {"verb": "increased", "lo": "9.6", "hi": "9.8", "year": "2026"}
    p = A.parse_results(Q3_TEXT)
    assert p["subsea_inbound_b"] == 2.1 and p["five"] == {"quarters": "five", "min_b": "14.5"}
    for bad in ("nothing here", Q3_TEXT.replace("Backlog $16,065.8", "Backlog was high"), Q3_TEXT.replace("Three Months Ended", "").replace("Third-Quarter 2026", "")):
        try:
            A.parse_results(bad)
            raise AssertionError("should not parse")
        except A.ParseError:
            pass
    b = A.to_block(A.parse_results(Q3_TEXT), "2026-10-29", "https://s")
    assert b["tiles"][0] == ["Total backlog, Q3 2026", "$16.1B"] and b["tiles"][1] == ["Q3 inbound (Subsea $2.1B)", "$2.3B"]
    assert b["tiles"][2] == ["2026 Subsea revenue guide (raised)", "$9.6\u20139.8B"] and "21.7%" in b["note"] and "at least $14.5B" in b["note"] and b["auto"]
    nog = A.to_block(A.parse_results(Q3_TEXT.replace("Increased Subsea revenue guidance", "Revenue guidance")), "2026-10-29", "s")
    assert nog["tiles"][2] == ["Q3 revenue", "$2.9B"]                                              # no guidance sentence: falls back, nothing invented
    print("[ok] parse: plain text and SEC-style HTML tables; refuses incomplete text; tiles built only from parsed numbers")


def test_filing_and_sanity():
    f = A.latest_results_filing(SUBS)
    assert f["acc"] == "0001628280-26-063226" and f["date"] == "2026-10-29"                       # not the Dec CFO 8-K, not the 10-Q
    assert A.latest_results_filing({}) is None and A.latest_results_filing({"filings": {"recent": {"form": ["10-Q"], "items": [""], "filingDate": ["2026-10-29"], "accessionNumber": ["x"]}}}) is None
    assert A.exhibit_name(INDEX, "fti-20261029.htm") == "fti-20261029xex991.htm"
    assert A.exhibit_name({"directory": {"item": [{"name": "main.htm"}, {"name": "R2.htm"}, {"name": "press.htm"}]}}, "main.htm") == "press.htm"
    p = A.parse_results(Q3_TEXT)
    assert A.sanity(p, {"tiles": [["x", "$16.1B"]]}, "2026-10-29") == ""
    assert "moved from" in A.sanity(dict(p, backlog_m=30000.0), {"tiles": [["x", "$16.1B"]]}, "d")
    assert "outside" in A.sanity(dict(p, backlog_m=50.0), {}, "d") and A.sanity(p, {}, "d") == ""
    print("[ok] filing choice, exhibit choice, sanity band")


def test_update_flow():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "company_facts.json"), "w") as fh:
            json.dump({"fti": {"as_of": "2026-07-30", "tiles": [["Total backlog, Q2 2026", "$16.4B"]]}, "saipem7": {"as_of": "2026-12-21"}}, fh)
        assert A.merged_facts(d)["fti"]["as_of"] == "2026-07-30"
        assert A.update_company_facts(d, "")["status"] == "skipped"                                # no contact: never calls the SEC
        r = A.update_company_facts(d, "x@y.z", fake_get())
        assert r["status"] == "updated" and "$16.1B" in r["detail"], r
        m = A.merged_facts(d)
        assert m["fti"]["as_of"] == "2026-10-29" and m["fti"]["auto"] and m["saipem7"]["as_of"] == "2026-12-21"      # saipem7 block untouched
        with open(os.path.join(d, "company_facts.json")) as fh:
            assert json.load(fh)["fti"]["as_of"] == "2026-07-30"                                    # YOUR file is never written
        assert A.update_company_facts(d, "x@y.z", fake_get())["status"] == "unchanged"
        with open(os.path.join(d, "company_facts.json"), "w") as fh:                                # you update later than the auto data: yours wins
            json.dump({"fti": {"as_of": "2026-11-15", "note": "mine"}}, fh)
        assert A.merged_facts(d)["fti"]["note"] == "mine"
        os.remove(os.path.join(d, A.AUTO_FACTS))
        with open(os.path.join(d, "company_facts.json"), "w") as fh:                                # back to an older figure so the filing counts as new
            json.dump({"fti": {"as_of": "2026-07-30", "tiles": [["b", "$16.4B"]]}}, fh)
        base = "https://www.sec.gov/Archives/edgar/data/1681459/000162828026063226/"
        bad = A.update_company_facts(d, "x@y.z", fake_get({base + "fti-20261029xex991.htm": "<html>garbled</html>"}))
        assert bad["status"] == "error" and "could not read" in bad["detail"] and not os.path.exists(os.path.join(d, A.AUTO_FACTS))
        big = Q3_HTML.replace("16,065.8", "60,065.8")
        with open(os.path.join(d, "company_facts.json"), "w") as fh:
            json.dump({"fti": {"as_of": "2026-07-30", "tiles": [["b", "$16.4B"]]}}, fh)
        rej = A.update_company_facts(d, "x@y.z", fake_get({base + "fti-20261029xex991.htm": big}))
        assert rej["status"] == "rejected" and not os.path.exists(os.path.join(d, A.AUTO_FACTS))
        assert A.update_company_facts(d, "x@y.z", lambda u: (_ for _ in ()).throw(IOError("offline")))["status"] == "error"
    print("[ok] update: updated / unchanged / skipped / error / rejected; your file never written; newest wins")


def test_watch_and_inject():
    news = [{"date": "2026-12-18", "title": "Saipem and Subsea7 get EU nod for merger", "url": "https://e/1", "source": "OE"},
            {"date": "2026-12-01", "title": "Saipem7 CEO named", "url": "https://e/2"},
            {"date": "2026-09-01", "title": "Saipem Subsea7 old story", "url": "https://e/3"},
            {"date": "2026-12-19", "title": "Unrelated subsea tieback", "url": "https://e/4"}]
    watch = [{"title": "SAIPEM7 MERGER", "as_of": "2026-12-05"}, {"title": "OTHER", "as_of": "2026-12-01"}, {"title": "CUSTOM", "as_of": "2026-12-01", "track": ["tieback", "(bad"]}]
    out = {x["title"]: x for x in A.watch_auto(watch, [], news, date(2026, 12, 21))}
    s = out["SAIPEM7 MERGER"]
    assert [h["url"] for h in s["latest"]] == ["https://e/1", "https://e/2"] and s["newer"] == 1          # >45 days old dropped; only 12-18 is newer than as_of
    assert "OTHER" not in out and out["CUSTOM"]["latest"][0]["url"] == "https://e/4"                    # no track: skipped; bad regex ignored, good one kept
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "watch_items.json"), "w") as fh:
            json.dump(watch, fh)
        with open(os.path.join(d, "market_news.json"), "w") as fh:
            json.dump(news, fh)
        r = A.run(network=False, dd=d, now=NOW)
        assert r["sec"]["status"] == "skipped" and r["watch"]["items"] == 2 and r["watch"]["newer"] == 2
        for f in (A.WATCH_AUTO, A.LOG):
            assert os.path.exists(os.path.join(d, f))
        h = A.inject("<html><body><div id=swWatch></div></body></html>", d)
        assert A.MARK in h and "window.SW_AUTO=" in h and A.inject(h, d) == h and h.count("</body>") == 1
        evil = A.inject("<body></body>", tempfile.mkdtemp())
        assert A.MARK in evil                                                                           # no data file: still safe
    print("[ok] watch evidence, tracks, bad regex ignored, run() writes files, inject idempotent")


if __name__ == "__main__":
    test_parse(); test_filing_and_sanity(); test_update_flow(); test_watch_and_inject()
    print("All autopilot tests passed.")
