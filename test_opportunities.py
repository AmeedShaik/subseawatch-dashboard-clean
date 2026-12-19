"""Offline tests for opportunities.py (no network). Works on Windows, macOS and Linux."""
import os
import tempfile
from datetime import date, timedelta

import opportunities as O


def test_periods():
    assert O.period_end("2027") == date(2027, 12, 31) and O.period_end("2027-Q2") == date(2027, 6, 30)
    assert O.period_end("2027-02") == date(2027, 2, 28) and O.period_end("2026-12-15") == date(2026, 12, 15)
    assert O.period_end("soon") is None and O.period_x("2027") == 2027.5 and abs(O.period_x("2027-Q2") - 2027.375) < 1e-9
    print("[ok] period parsing")


def test_bidders():
    opp = {"id": "x", "operator": "Equinor", "region": "NOR"}
    manual = [{"id": "x", "company": "SLB / OneSubsea", "signal": "alliance_framework", "weight": "", "reason": "alliance"},
              {"id": "x", "company": "Subsea 7", "signal": "constraint", "weight": "", "reason": "vessel sold"},
              {"id": "y", "company": "Saipem", "signal": "loi", "weight": "", "reason": "other project"}]
    d = (date.today() - timedelta(days=30)).isoformat()
    awards = [{"co": "S7", "operator": "Equinor", "date": d, "kind": "award", "region": "Norway"}] * 3
    b = {x["code"] or x["company"]: x for x in O.bidders_for(opp, manual, awards)}
    assert b["SLB"]["points"] == 4 and b["SLB"]["level"] == "Likely"
    assert b["S7"]["points"] == 3 + 1 - 2 and any(s["signal"] == "constraint" for s in b["S7"]["signals"])
    assert b["SAI"]["points"] == 0 and b["SAI"]["level"] == "No signal yet"      # signal for another project ignored
    print("[ok] bidder scoring")


def test_tfmc_and_evidence():
    bm = [{"kind": "capability", "company": "TFMC", "dimension": "SPS", "score": "5"},
          {"kind": "capability", "company": "TFMC", "dimension": "SURF", "score": "3"},
          {"kind": "threat", "region": "NOR", "company": "AKSO", "score": "5"},
          {"kind": "threat", "region": "NOR", "company": "SLB", "score": "4"}]
    v = O.tfmc_view({"scope_tags": "SPS;SURF;FPSO", "region": "NOR"}, bm)
    assert v["fit"] == 4.0 and v["pressure"]["who"] == ["Aker Solutions"] and v["pressure"]["label"] == "Dominant"
    opps = [{"id": "a", "keywords": "bay du nord", "project": "Bay du Nord", "as_of": "2026-12-01"}]
    items = [{"title": "Equinor edges Bay du Nord toward FID", "date": "2026-12-10", "url": "u1"},
             {"title": "Old Bay du Nord story", "date": "2026-11-01", "url": "u2"},
             {"title": "Operator X takes final investment decision on Field Y", "date": date.today().isoformat(), "url": "u3"},
             {"title": "Share price rises", "date": date.today().isoformat(), "url": "u4"}]
    per, cands = O.evidence(opps, items)
    assert [e["url"] for e in per["a"]] == ["u1"] and [c["url"] for c in cands] == ["u3"]
    print("[ok] TechnipFMC view + evidence + candidates")


def test_build_render():
    d = O.build(awards=[])
    assert len(d["opps"]) >= 1 and all(o["stage"] in O.STAGES for o in d["opps"])
    with tempfile.TemporaryDirectory() as tmp:                       # portable temp folder (was: /tmp)
        out = os.path.join(tmp, "opp_test.html")
        p = O.render(awards=[], output_path=out)
        with open(p, encoding="utf-8") as fh:
            h = fh.read()
    assert "__OPP_DATA__" not in h and "OPPORTUNITIES" in h
    print("[ok] build + render")


if __name__ == "__main__":
    test_periods(); test_bidders(); test_tfmc_and_evidence(); test_build_render()
    print("All opportunity tests passed.")
