"""Offline tests for tech_intel.py (no network)."""
import tech_intel as T

RSS = """<?xml version="1.0"?><rss><channel>
<item><title>SLB OneSubsea launches digital twin for subsea boosting - Offshore</title><link>https://x/1</link>
<pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate><source url="https://o">Offshore</source></item>
<item><title>Oil price rises on OPEC news - Reuters</title><link>https://x/2</link>
<pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"""

def test_parse_accept():
    rows = T.parse_rss(RSS)
    assert len(rows) == 2 and rows[0]["date"] == "2026-12-14" and rows[0]["source"] == "Offshore"
    assert T.accept(rows[0], "SLB", "digital-twin") and not T.accept(rows[1], "SLB", "digital-twin")
    print("[ok] parse + accept")

def test_merge_and_panels():
    a = dict(title="SLB OneSubsea launches digital twin - Offshore", url="u", date=T._iso(T._now()), source="o", co="SLB", topic="digital-twin")
    b = dict(a, title="SLB OneSubsea launches digital twin - Upstream")
    db = T.merge([a], [b])
    assert len(db) == 1
    page = '<html><head></head><body><section class="section" id="digital-twin">x</section></body></html>'
    out = T.inject_technology(page, db, "now")
    assert "LIVE TECHNOLOGY SIGNALS" in out and "LATEST DIGITAL TWINS SIGNALS" in out
    print("[ok] merge + technology panels")

def test_bid():
    items = [{"kind": "award", "co": "S7", "region": "Norway", "date": T._iso(T._now()), "operator": "Equinor", "scope": "x", "url": "u"},
             {"kind": "award", "co": "FTI", "region": "Brazil", "date": T._iso(T._now()), "operator": "Petrobras", "scope": "y", "url": "u"}]
    st = T.region_stats(items)
    assert st[0]["by"]["S7"] == 1 and st[1]["fti_share"] == 100
    out = T.inject_bid_matrix('<html><head></head><body><div class="body" id="body"></div></body></html>', items, "now")
    assert 'id="sw-live-bid"' in out and "__SW_" not in out
    print("[ok] bid-matrix regional stats")

if __name__ == "__main__":
    test_parse_accept(); test_merge_and_panels(); test_bid(); print("All tech tests passed.")
