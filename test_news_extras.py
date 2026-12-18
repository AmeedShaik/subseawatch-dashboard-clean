"""Offline tests for news_extras.py."""
import news_extras as N

def test_merge():
    it = [dict(co="SLB", operator="ExxonMobil", date="2026-12-16", region="Guyana / Suriname", url="u1",
               scope="SLB OneSubsea will supply 55 km of umbilical systems to ExxonMobil Guyana - Inspenet"),
          dict(co="SLB", operator="ExxonMobil", date="2026-12-16", region="Global", url="u2",
               scope="ExxonMobil awards Longtail umbilical contract to SLB OneSubsea - Offshore Technology"),
          dict(co="SLB", operator="ExxonMobil", date="2026-12-15", region="Guyana / Suriname", url="u3",
               scope="OneSubsea wins sixth consecutive ExxonMobil Guyana umbilical contract for Longtail - OGME"),
          dict(co="BH", operator="Petrobras", date="2026-12-15", region="Brazil", url="u4", scope="Baker Hughes trees for Petrobras")]
    out = N.merge_same_story(it)
    assert len(out) == 2 and max(o["n_sources"] for o in out) == 3, [o.get("n_sources") for o in out]
    print("[ok] same-story merging (3 Longtail items -> 1)")

def test_inject():
    h = N.inject("<html><head></head><body></body></html>")
    assert "window.SW_NEWS=" in h and "watch" in h
    print("[ok] inject")

if __name__ == "__main__":
    test_merge(); test_inject(); print("All news tests passed.")
