"""Offline tests for market_news.py and sw_labels.py."""
import market_news as M, sw_labels as L, tech_intel as T

def test_filter_classify():
    assert M.accept("Equinor takes FID on subsea tieback in North Sea - Upstream")
    assert not M.accept("TechnipFMC shares rise 3% - Zacks") and not M.accept("Oil price falls on demand fears")
    assert M.category("Petrobras takes final investment decision on Sepia FPSO") == "FID / Project"
    assert M.category("Oceaneering wins ROV contract offshore Angola") == "Contract"
    assert M.category("Allseas to acquire subsea vessel owner") == "M&A"
    assert "Oceaneering" in M.companies("Oceaneering wins ROV contract") and M.region("subsea work offshore Angola") == "West Africa"
    print("[ok] filter + category + company + region")

def test_merge_score_inject():
    d = T._iso(T._now())
    a = dict(title="Equinor sanctions Fram Sor subsea tieback development - Upstream", url="u1", date=d, source="U", cat="FID / Project", cos=["Equinor"], region="Norway / North Sea")
    b = dict(a, title="Equinor sanctions Fram Sor subsea tieback development project - Offshore", url="u2", source="O")
    c = dict(a, title="SLB OneSubsea wins Longtail umbilical award - X", url="u3", cat="Contract")
    out = M.merge([a], [b, c], awards=[{"scope": "SLB OneSubsea wins Longtail umbilical award - Y"}])
    assert len(out) == 1 and out[0]["n_sources"] == 2 and M.score(out[0]) >= 4
    h = M.inject("<html><head></head><body><div class='card'><div id='feedList'></div></div></body></html>")
    assert "window.SW_MARKET=" in h and M.MARK in h and M.inject(h) == h
    print("[ok] merge + award dedupe + score + inject")

def test_labels():
    h = L.relabel("<html><body>FTI</body></html>")
    assert L.MARK in h and L.relabel(h) == h
    print("[ok] labels")

if __name__ == "__main__":
    test_filter_classify(); test_merge_score_inject(); test_labels(); print("All market tests passed.")
