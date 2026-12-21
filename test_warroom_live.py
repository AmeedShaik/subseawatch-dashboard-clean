"""Offline tests for warroom_live.py (no network, no repo data needed). Works on Windows."""
import json
import os
import re
from datetime import date

import warroom_live as W

TODAY = date(2026, 12, 21)


def opp(**k):
    base = dict(id="x", project="Test", operator="Op", country="Norway", region="NOR", stage="Pre-FID", tfmc_status="To assess",
                scope="", stage_detail="", next_milestone="", next_date="", first_oil="", as_of="2026-12-19",
                priority={"eligible": True, "rank": 1, "score": 70.0, "why": "w", "rival": None}, srcq={"level": "OK", "reasons": []})
    base.update(k)
    return base


def test_preset_suggestion():
    cases = [
        (dict(operator="Petrobras", country="Brazil", scope="FPSO and 32 wells"), "noc_split"),
        (dict(scope="20K Paleogene boosting"), "hpht_20k"),
        (dict(scope="offshore gas gathering and transportation pipelines"), "trunkline"),
        (dict(scope="Three subsea tie-backs to the Gjøa infrastructure"), "tieback"),
        (dict(scope="newbuild FPSO powered by a gas turbine", region="NOR"), "fpso"),
        (dict(scope="Large subsea production system tied back to an FPSO", region="WAF", country="Namibia"), "fpso"),
        (dict(scope="FPSO with phased subsea tiebacks; potential later tiebacks", region="Other", country="Canada"), "fpso"),
        (dict(scope="", region="GoM", country="Mexico"), "tieback"),
        (dict(scope="", region="WAF", country="Angola"), "fpso"),
    ]
    for o, want in cases:
        assert W.suggest_preset(opp(**o)) == want, (o, W.suggest_preset(opp(**o)), want)
    print("[ok] preset suggestion")


def test_basins():
    assert W.basin_of("Guyana", "") == "Guyana / Suriname" and W.basin_of("Brazil") == "Brazil"
    assert W.basin_of("Norway / North Sea") == "North Sea / NCS" and W.basin_of("UK continental shelf") == "North Sea / NCS"
    assert W.basin_of("Angola") == "West Africa & Med" and W.basin_of("Cyprus") == "West Africa & Med"
    assert W.basin_of("India") == "" and W.basin_of("Mozambique") == "" and W.basin_of("Ukraine war") == ""
    assert W.basin_of("", "ExxonMobil Guyana umbilicals") == "Guyana / Suriname"       # first non-empty match wins; empty text skipped
    assert W.basin_of("Equinor Bay du Nord FPSO") == "" and W.basin_of("Aker BP Yggdrasil") == "North Sea / NCS"   # operators that work worldwide do not decide
    print("[ok] basin mapping")


def test_build():
    opps = [opp(id="a", project="A", priority={"eligible": True, "rank": 2, "score": 60.0, "why": "", "rival": None}),
            opp(id="b", project="B", country="Brazil", operator="Petrobras", region="BRZ", tfmc_status="Won",
                priority={"eligible": False, "rank": None, "score": 80.0, "why": "", "rival": None}),
            opp(id="c", project="C", priority={"eligible": True, "rank": 1, "score": 75.0, "why": "", "rival": {"company": "Saipem", "level": "Likely", "points": 5}}),
            opp(id="d", project="D", stage="Execution", priority={"eligible": False, "rank": None, "score": 10.0, "why": "", "rival": None})]
    awards = [{"kind": "award", "co": "S7", "region": "Norway", "date": "2026-11-01", "scope": "x", "url": "u1"},
              {"kind": "award", "co": "SLB", "region": "Gulf of America", "date": "2026-11-02", "scope": "Equinor Gulf job", "operator": "Equinor", "url": "u9"},
              {"kind": "award", "co": "SAI", "region": "Global", "date": "2026-11-03", "scope": "Saipem wins Angola contract", "url": "u8"},
              {"kind": "award", "co": "SLB", "region": "Guyana / Suriname", "date": "2025-01-01", "scope": "old", "url": "u2"},
              {"kind": "merger", "co": "SAI", "region": "Norway", "date": "2026-12-01", "scope": "m"}]
    news = [{"title": "Equinor sanctions North Sea tie-back", "date": "2026-12-10", "url": "n1", "source": "S", "cat": "FID / Project"},
            {"title": "Old Angola story", "date": "2026-01-01", "url": "n2"}]
    watch = [{"title": "MERGER", "text": "t", "as_of": "2026-12-05", "severity": "high"}, {"title": "OLD", "text": "t", "as_of": "2026-01-01"}]
    p = W.build(items=awards, stamp="2026-12-21 12:00", opps=opps, today=TODAY, meta={"baseline_date": "2026-12-01"}, watch=watch, news=news)
    assert [r["id"] for r in p["opps"]] == ["c", "a"] and p["opps"][0]["rival"]["company"] == "Saipem"
    ca = W.build(items=[], opps=[opp(id="bdn", project="Bay du Nord", operator="Equinor", country="Canada", region="Other")], today=TODAY, meta={}, watch=[], news=[])
    assert ca["opps"][0]["basin"] == ""                                                                          # country decides
    blank = W.build(items=[], opps=[opp(id="n", country="", region="WAF", project="Unknown field")], today=TODAY, meta={}, watch=[], news=[])
    assert blank["opps"][0]["basin"] == "West Africa & Med"                                                      # region code only when country is blank
    assert p["wins"] == ["B"] and p["n_open"] == 3 and p["pipeline_checked"] == "2026-12-19"
    nor = [b for b in p["basins"] if b["name"] == "North Sea / NCS"][0]
    assert nor["counts"]["S7"] == 1 and sum(nor["counts"].values()) == 1 and nor["latest"][0]["url"] == "u1"   # mergers ignored; Equinor Gulf job is not NCS
    wa = [b for b in p["basins"] if b["name"] == "West Africa & Med"][0]
    assert wa["counts"]["SAI"] == 1 and wa["latest"][0]["url"] == "u8"                                          # 'Global' region falls back to the headline
    guy = [b for b in p["basins"] if b["name"] == "Guyana / Suriname"][0]
    assert sum(guy["counts"].values()) == 0 and len(guy["latest"]) == 1                                        # >12 months: shown as latest, not counted
    assert nor["news"][0]["url"] == "n1" and [b for b in p["basins"] if b["name"] == "West Africa & Med"][0]["news"] == []   # old news dropped
    assert p["baseline_age"] == 20 and not p["baseline_stale"]
    assert [w["stale"] for w in p["watch"]] == [False, True]                                   # 16 days vs 354 days
    assert W.build(items=[], opps=[], today=TODAY, meta={}, watch=[{"title": "E", "as_of": "2026-11-19"}], news=[])["watch"][0]["stale"]   # 32 days > 30
    old = W.build(items=[], opps=[], today=TODAY, meta={"baseline_date": "2026-06-01"}, watch=[], news=[])
    assert old["baseline_stale"] and old["opps"] == []
    bad = W.build(items=[], opps=[], today=TODAY, meta={"baseline_date": "garbage"}, watch=[], news=[])
    assert bad["baseline_stale"] and bad["baseline_age"] is None
    ov = W.build(items=[], opps=[], today=TODAY, meta={"basin_overrides": {"Brazil": {"summary": "new", "bogus": "x", "winner": 5}, "Nowhere": {"summary": "z"}}}, watch=[], news=[])
    assert ov["overrides"] == {"Brazil": {"summary": "new"}}
    print("[ok] payload: ranking, wins, awards, news, staleness, overrides")


PAGE = ("<html><head></head><body><span class=\"baseline-pill\"><span class=\"baseline-dot\"></span>DEC 2026 INTEL BASELINE</span>"
        "<div class=\"section-eyebrow\">Filter Deepwater Basin (Verified Dec 2026 Intelligence)</div></body></html>")


def test_inject():
    h = W.inject(PAGE, items=[], stamp="2026-12-21 12:00", opps=[opp()], today=TODAY, meta={"baseline_date": "2026-12-01"}, watch=[], news=[])
    assert W.MARK in h and "window.SW_WR=" in h and "Verified Dec 2026" not in h and "analyst baseline Dec 2026" in h
    assert "DEC 2026 BASELINE · LIVE PANELS 2026-12-21 12:00" in h and h.count("</body>") == 1
    assert W.inject(h, items=[], opps=[], today=TODAY) == h                                     # idempotent
    tricky = W.inject(PAGE, items=[], opps=[opp(project="</script><b>x\u2028y")], today=TODAY, meta={}, watch=[], news=[])
    payload = re.search(r"window\.SW_WR=(.*?);</script>", tricky, re.S).group(1)
    assert "</script" not in payload and "\u2028" not in payload and json.loads(payload.replace("<\\/", "</"))["opps"][0]["project"].startswith("</script>")
    stale = W.inject(PAGE, items=[], opps=[], today=TODAY, meta={"baseline_date": "2026-06-01"}, watch=[], news=[])
    assert "(203 DAYS OLD)" in stale
    plain = W.inject("<html><body>no anchors</body></html>", items=[], opps=[], today=TODAY, meta={}, watch=[], news=[])   # missing anchors: no crash
    assert W.MARK in plain
    print("[ok] inject: labels, idempotent, script-safe JSON, stale label, missing anchors")


def test_real_page_if_present():
    here = os.path.dirname(os.path.abspath(__file__))
    page = os.path.join(here, "pages", "war-room.html")
    if not os.path.exists(page):
        print("[skip] pages/war-room.html not found")
        return
    with open(page, encoding="utf-8") as fh:
        src = fh.read()
    for anchor in ('id="tab-scorecard"', 'id="tab-intel"', 'id="basinCardsGrid"', 'id="presetGrid"', "function renderIntel",
                   "const SCENARIOS", "const BASIN_INTEL", "const state ="):
        assert anchor in src, "War-Room page no longer has: " + anchor
    h = W.inject(src, items=[], opps=[opp()], today=TODAY, meta={}, watch=[], news=[])
    assert "INTEL BASELINE" not in h.replace("BASELINE", "BASELINE") or W.MARK in h
    print("[ok] your pages/war-room.html still has every hook the live panels use")


if __name__ == "__main__":
    test_preset_suggestion(); test_basins(); test_build(); test_inject(); test_real_page_if_present()
    print("All War-Room tests passed.")
