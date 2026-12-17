"""Offline tests for enrich.py + generate_analytics.py (no network, no AI)."""
import os, tempfile
import enrich, generate_analytics

def mk(co, scope, date="2026-11-10", op="—", value="Undisclosed"):
    return {"co": co, "scope": scope, "project": scope, "date": date, "operator": op,
            "value": value, "url": "u:" + scope, "source": "t"}

def test_rules():
    a = enrich.enrich([mk("FTI", "25 students complete Subsea Engineering Program in Namibia")], use_ai=False)
    assert a[0]["kind"] == "noise" and a[0]["review"]
    b = enrich.enrich([mk("SLB", "ExxonMobil awards umbilical contract to SLB OneSubsea", op="ExxonMobil", value="$100–250M")], use_ai=False)
    assert b[0]["kind"] == "award" and b[0]["scope_type"] == "Umbilicals" and b[0]["value_usd_m"] == 175
    c = enrich.enrich([mk("S7", "Subsea7 announces CEO succession")], use_ai=False)
    assert c[0]["kind"] == "corporate"
    print("[ok] rules")

def test_cluster():
    it = [mk("SLB", "SLB OneSubsea wins Longtail umbilical contract ExxonMobil Guyana", "2026-12-16"),
          mk("SLB", "ExxonMobil Longtail umbilical contract to SLB OneSubsea Guyana", "2026-12-15"),
          mk("BH", "Baker Hughes wins Petrobras trees order", "2026-12-15")]
    out = enrich.enrich(it, use_ai=False)
    assert len(out) == 2 and max(o["n_sources"] for o in out) == 2
    print("[ok] cluster")

def test_analytics():
    items = enrich.enrich([mk("FTI", "Petrobras awards TechnipFMC flexible pipe contract", op="Petrobras")], use_ai=False)
    with tempfile.TemporaryDirectory() as d:
        p = generate_analytics.render(items, os.path.join(d, "a.html"))
        h = open(p, encoding="utf-8").read()
    assert "__ANALYTICS_DATA__" not in h and "Petrobras" in h
    print("[ok] analytics")

if __name__ == "__main__":
    test_rules(); test_cluster(); test_analytics(); print("\nAll enrich tests passed.")
