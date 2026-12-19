"""Offline tests for the v2.16 priority score and sourcing check (opportunities.py). Works on Windows."""
from datetime import date

import opportunities as O

TODAY = date(2026, 12, 19)


def opp(**k):
    base = dict(id="x", stage="Pre-FID", region="WAF", tfmc_status="To assess", next_date="", capex_usd_m="", wells="",
                confidence="high", tfmc={"fit": 4.0}, bidders=[], source_url="https://www.eni.com/x", source_date="2026-11-01",
                analyst_note="")
    base.update(k)
    return base


def rival(points, level, code="SLB", company="SLB / OneSubsea"):
    return {"company": company, "code": code, "points": points, "level": level, "signals": [{"w": points}]}


def test_priority_parts():
    p = O.priority(opp(next_date="2027-03-31", capex_usd_m="12500", bidders=[rival(9, "Very likely")]), TODAY)
    pt = p["parts"]
    assert pt["timing"]["pts"] == 30 and pt["size"]["pts"] == 20 and pt["open"]["pts"] == 3 and pt["fit"]["pts"] == 20.0 and pt["evidence"]["pts"] == 10
    assert p["score"] == 83.0 and p["rival"]["company"] == "SLB / OneSubsea" and p["eligible"]
    q = O.priority(opp(tfmc={"fit": None}, confidence="", wells="17"), TODAY)["parts"]
    assert q["fit"]["pts"] == 10 and q["size"]["pts"] == 10 and q["open"]["pts"] == 10 and q["timing"]["pts"] == 6 and q["evidence"]["pts"] == 4
    assert O.priority(opp(stage="Contracting"), TODAY)["parts"]["timing"]["pts"] == 18          # no date: stage decides
    assert O.priority(opp(next_date="2026-06"), TODAY)["parts"]["timing"]["pts"] == 10           # date passed
    assert O.priority(opp(next_date="2029"), TODAY)["parts"]["timing"]["pts"] == 6
    # non-tracked contractors (code "") do not reduce openness
    assert O.priority(opp(bidders=[rival(9, "Very likely", code="", company="SBM Offshore")]), TODAY)["parts"]["open"]["pts"] == 10
    print("[ok] priority parts")


def test_eligibility_and_rank():
    rows = [opp(id="a", next_date="2027-03-31"), opp(id="b", next_date="2029"), opp(id="c", tfmc_status="Won"),
            opp(id="d", stage="Execution"), opp(id="e", tfmc_status="No bid"), opp(id="f", next_date="2027-03-31", tfmc_status="Bidding")]
    O.rank_and_quality(rows, TODAY)
    el = {r["id"]: r["priority"]["eligible"] for r in rows}
    assert el == {"a": True, "b": True, "c": False, "d": False, "e": False, "f": True}
    ranks = {r["id"]: r["priority"]["rank"] for r in rows}
    assert ranks["a"] in (1, 2) and ranks["f"] in (1, 2) and ranks["b"] == 3 and ranks["c"] is None
    print("[ok] eligibility + ranking")


def test_source_quality():
    ok = O.source_quality(opp(), TODAY)
    assert ok["level"] == "OK" and ok["source_type"] == "primary" and ok["age_days"] == 48
    assert O.source_quality(opp(confidence="low"), TODAY)["level"] == "Weak"
    assert O.source_quality(opp(source_url=""), TODAY)["level"] == "Weak"
    assert O.source_quality(opp(source_date="2025-06-01"), TODAY)["level"] == "Weak"                       # over 365 days
    assert O.source_quality(opp(source_date="2025-06-01", stage="Execution"), TODAY)["level"] == "OK"      # age ignored in execution
    assert O.source_quality(opp(source_date="2026-05-01"), TODAY)["level"] == "Caution"                    # 232 days
    c = O.source_quality(opp(source_url="https://epcintel.com/insight/x"), TODAY)
    assert c["level"] == "Caution" and c["source_type"] == "secondary"
    assert O.source_quality(opp(source_url="https://epcintel.com/x", source_type="primary"), TODAY)["level"] == "OK"
    assert O.source_quality(opp(analyst_note="Please verify the operator."), TODAY)["level"] == "Caution"
    assert O.source_quality(opp(source_date=""), TODAY)["level"] == "Caution"
    print("[ok] source quality")


def test_domains():
    assert O.source_type({"source_url": "https://agencia.petrobras.com.br/w/x"}) == "primary"
    assert O.source_type({"source_url": "https://static.conocophillips.com/f.pdf"}) == "primary"
    assert O.source_type({"source_url": "https://evilpetrobras.com.br/x"}) == "secondary"
    assert O.source_type({"source_url": "not a url"}) == "secondary"
    print("[ok] source domains")


if __name__ == "__main__":
    test_priority_parts(); test_eligibility_and_rank(); test_source_quality(); test_domains()
    print("All priority tests passed.")
