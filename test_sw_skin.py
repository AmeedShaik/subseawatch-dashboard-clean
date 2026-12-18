"""Offline tests for sw_skin.py."""
import sw_skin as S

def test_palette():
    t = S.TOKENS
    for k in ("bg", "panel", "line", "txt", "mut"):
        assert S.map_rgb(*S._rgb_of(t[k])) == t[k], k          # tokens map to themselves
    assert S.map_rgb(*S._rgb_of(t["acc"])) is None              # teal accent kept
    assert S.map_rgb(*S._rgb_of("#030712")) == t["bg"]          # navy page bg
    assert S.map_rgb(*S._rgb_of("#1e293b")) == t["line"]        # slate border
    assert S.map_rgb(*S._rgb_of("#94a3b8")) == t["mut"]         # muted text
    assert S.map_rgb(*S._rgb_of("#4fc3f7")) == t["acc"]         # blue accent -> teal
    assert S.map_rgb(*S._rgb_of("#ef4444")) is None             # status red kept
    print("[ok] palette mapping")

def test_skin():
    page = ('<html><head><style>body{background:#030712;color:#cbd5e1}.card{border:1px solid #1e293b;border-radius:12px}'
            '.dot{border-radius:50%}.glow{background:rgba(79,195,247,0.08)}</style></head><body>'
            '<div style="background:#0b1a2b;border-radius:8px">x</div><script>const COMP_META={SLB:{ full:"SLB", color:"#00B8D9" },'
            'BKR:{ full:"Baker Hughes", color:"#2DD4BF" }};</script></body></html>')
    out = S.skin(page)
    assert "#030712" not in out and "#1e293b" not in out and "border-radius:2px" in out and "border-radius:50%" in out
    assert "rgba(45,212,191,0.08)" in out and 'color:"#60a5fa"' in out and 'color:"#a78bfa"' in out
    assert S.skin(out) == out
    print("[ok] skin page")

if __name__ == "__main__":
    test_palette(); test_skin(); print("All skin tests passed.")
