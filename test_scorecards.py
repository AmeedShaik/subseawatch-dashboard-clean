"""Offline tests for scorecards.py."""
import scorecards as S, tech_intel as T
today = T._iso(T._now())

def test_bid():
    rows = [{"kind": "threat", "region": "WAF", "company": "SLB", "dimension": "", "score": "1", "note": "n", "analyst_review": ""},
            {"kind": "threat", "region": "NOR", "company": "S7", "dimension": "", "score": "5", "note": "n", "analyst_review": ""},
            {"kind": "capability", "region": "", "company": "AKSO", "dimension": "SPS", "score": "4", "note": "", "analyst_review": "review me"}]
    aw = [{"kind": "award", "co": "SLB", "region": "Angola", "date": today, "operator": "TotalEnergies"} for _ in range(3)]
    o = S.bid_overrides(rows); assert o["caps"]["AKSO"]["SPS"] == 4 and o["threats"]["WAF"][0]["threat"] == 1
    c = S.bid_checks(rows, aw, today)
    assert any(f[0] == "up" for f in c[2]["flags"]) and any(f[0] == "dn" for f in c[0]["flags"])
    assert any("review me" in f[1] for f in c[0]["flags"]) and c[2]["inc"][0][0] == "TotalEnergies"
    print("[ok] bid overrides + review flags + incumbency")

def test_tech():
    rows = [{"company": "SLB", "topic": "Digital Twin", "level": "2", "label": "PILOT", "since": today, "prev_level": "1", "evidence": ""}]
    db = [{"co": "SLB", "topic": "digital-twin", "date": today, "title": "SLB deploys digital twin at Equinor field", "url": "u"}]
    q = S.evidence_queue(rows, db); assert q and q[0][4] == 3
    h = S.tech_panel(rows, db, today, "now"); assert "MATURITY SCORECARD" in h and "▲" in h
    print("[ok] scorecard + momentum + evidence queue")

if __name__ == "__main__":
    test_bid(); test_tech(); print("All scorecard tests passed.")
