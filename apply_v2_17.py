"""
apply_v2_17.py - SUBSEAWATCH v2.17: adds the sixth tab WAR-ROOM (your "Subsea Tender War-Room v2" tool).
Copy pages\war-room.html and this file into sw-repo, then run once:   python apply_v2_17.py   (safe to run again)
The page is a working tool (bid / no-bid scorecard, MEAT, NPV and schedule simulator, basin intel, red-team playbook).
It is published unchanged apart from: TechnipFMC teal and Baker Hughes purple colours, and the nav bar is hidden when printing.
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
    p = P("generate_pages.py"); s = rd(p)
    if "war-room.html" in s:
        return "generate_pages.py: already patched"
    m = re.search(r'\n([ \t]*)\(\s*"opportunities"\s*,\s*"OPPORTUNITIES"\s*,\s*"opportunities\.html"\s*,\s*None\s*\),?', s)
    if not m:
        m = re.search(r'\n([ \t]*)\(\s*"bids"\s*,\s*"BID MATRIX"\s*,\s*"bid-matrix\.html"\s*,\s*"bid-matrix\.html"\s*\),?', s)
    if not m:
        sys.exit("generate_pages.py: the TABS list was not found (file edited by hand?). No changes written.")
    s = s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + '("warroom", "WAR-ROOM", "war-room.html", "war-room.html"),', 1)
    note = 'note="REPORT: STATIC \u00b7 LIVE PANELS: " + stamp'
    if note in s:
        s = s.replace(note, 'note=("WORKING TOOL \u00b7 YOUR INPUTS, NOT LIVE DATA" if key == "warroom" else "REPORT: STATIC \u00b7 LIVE PANELS: " + stamp)', 1)
        extra = " + nav note"
    else:
        extra = " (nav note left as is - line not found)"
    wr(p, s)
    return "generate_pages.py: patched (6th tab" + extra + ")"


def workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    s = rd(p)
    if "war-room.html" in s:
        return "workflow: already patched"
    m = re.search(r"(?m)^([ \t]+)cp output/opportunities\.html docs/[^\n]*", s) or re.search(r"(?m)^([ \t]+)cp output/technology\.html output/bid-matrix\.html docs/[^\n]*", s)
    if not m:
        return "workflow: copy line not found - add 'cp output/war-room.html docs/' by hand"
    wr(p, s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + "cp output/war-room.html docs/", 1))
    return "workflow: patched (publishes the page)"


def bat():
    p = P("publish_local.bat")
    if not os.path.exists(p):
        return "publish_local.bat: not present - skipped"
    s = rd(p)
    if "war-room" in s:
        return "publish_local.bat: already patched"
    m = re.search(r"copy /y output\\opportunities\.html docs\\opportunities\.html >nul(\r?\n)", s)
    if not m:
        return "publish_local.bat: copy line not found - skipped"
    wr(p, s.replace(m.group(0), m.group(0) + "copy /y output\\war-room.html docs\\war-room.html >nul" + m.group(1), 1))
    return "publish_local.bat: patched"


if __name__ == "__main__":
    if not os.path.exists(P("pages", "war-room.html")):
        sys.exit("pages\\war-room.html not found - copy it into the repo's pages folder first.")
    for fn in (pages, workflow, bat):
        print(fn())
    print("\nDone. Test:  python run_pipeline.py --no-scrape --serve 8000   ->  http://localhost:8000/war-room.html")
