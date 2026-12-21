"""
apply_v2_18.py - SUBSEAWATCH v2.18: live data and a Top 10 in the WAR-ROOM tab.
Needs v2.16 (priority score) and v2.17 (WAR-ROOM tab) already applied.
Copy warroom_live.py, test_warroom_live.py and data\\warroom_meta.json into sw-repo, then run once:
    python apply_v2_18.py        (safe to run again)
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(HERE, *a)


def rd(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def wr(p, s):
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(s)


def pages():
    p = P("generate_pages.py"); raw = rd(p)
    if "warroom_live" in raw:
        return "generate_pages.py: already patched"
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    if '"war-room.html"' not in s:
        sys.exit("generate_pages.py has no WAR-ROOM tab - apply v2.17 first. No changes written.")
    m = re.search(r"(?m)^([ \t]+)html = inject_nav\(html, key, note=", s)
    if not m:
        sys.exit("generate_pages.py: the inject_nav line in render_all was not found (file edited by hand?). No changes written.")
    i = m.group(1)
    hook = (i + 'if key == "warroom":                                  # v2.18: live War-Room panels\n'
            + i + "    try:\n" + i + "        import warroom_live\n"
            + i + "        html = warroom_live.inject(html, items, stamp)\n"
            + i + "    except Exception as exc:\n"
            + i + '        log.warning("War-Room live data failed (%s) - publishing the page without it", exc)\n')
    s = s.replace(m.group(0), hook + m.group(0), 1)
    old = '"WORKING TOOL \u00b7 YOUR INPUTS, NOT LIVE DATA"'
    note = ""
    if old in s:
        s = s.replace(old, '"WORKING TOOL \u00b7 LIVE PANELS " + stamp', 1)
        note = " + nav note"
    wr(p, s.replace("\n", "\r\n") if crlf else s)
    return "generate_pages.py: patched (War-Room live panels" + note + ")"


def checks():
    o = P("opportunities.py")
    if not os.path.exists(o) or "def rank_and_quality" not in rd(o):
        sys.exit("opportunities.py has no priority score - apply v2.16 first. No changes written.")
    for f in ("warroom_live.py", os.path.join("data", "warroom_meta.json")):
        if not os.path.exists(P(f)):
            sys.exit(f + " not found - copy the v2.18 files into the repo folder first.")


def workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    s = rd(p)
    if "test_warroom_live" in s:
        return "workflow: already runs test_warroom_live.py"
    for anchor in ("python test_priority.py", "python test_opportunities.py"):
        if anchor in s:
            wr(p, s.replace(anchor, anchor + " && python test_warroom_live.py", 1))
            return "workflow: patched (runs test_warroom_live.py)"
    return "workflow: test line not found - add 'python test_warroom_live.py' by hand"


if __name__ == "__main__":
    checks()
    print(pages())
    print(workflow())
    print("\nDone. Test:  python test_warroom_live.py   then   python run_pipeline.py --no-scrape --serve 8000")
    print("Open http://localhost:8000/war-room.html")
