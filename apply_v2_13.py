"""
apply_v2_13.py - SUBSEAWATCH v2.13: adds the fifth tab OPPORTUNITIES.
Copy opportunities.py, test_opportunities.py and the two CSV files from the data folder into sw-repo,
then run once:   python apply_v2_13.py
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def P(*p):
    return os.path.join(HERE, *p)


def rd(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def wr(p, s):
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(s)


def pages():
    p = P("generate_pages.py"); s = rd(p)
    if "opportunities.html" in s:
        return "generate_pages.py: already patched"
    m = re.search(r'\n([ \t]*)\(\s*"bids"\s*,\s*"BID MATRIX"\s*,\s*"bid-matrix\.html"\s*,\s*"bid-matrix\.html"\s*\),?', s)
    if not m:
        sys.exit("generate_pages.py: the BID MATRIX row of TABS was not found (file edited by hand?). No changes written.")
    s = s.replace(m.group(0), m.group(0) + '\n' + m.group(1) + '("opportunities", "OPPORTUNITIES", "opportunities.html", None),', 1)
    m2 = re.search(r'\n([ \t]+)log\.info\("Rendered %d tab\(s\)', s)
    if not m2:
        sys.exit("generate_pages.py: the end of render_all was not found. No changes written.")
    i = m2.group(1)
    hook = ("\n" + i + "try:\n" + i + "    import opportunities                       # v2.13: OPPORTUNITIES tab\n"
            + i + "    opportunities.render(items, os.path.join(output_dir, \"opportunities.html\"))\n"
            + i + "except Exception as exc:\n" + i + "    log.warning(\"Opportunities page failed (%s)\", exc)")
    s = s.replace(m2.group(0), hook + m2.group(0), 1)
    wr(p, s)
    return "generate_pages.py: patched (5th tab + render hook)"


def workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    s = rd(p)
    if "opportunities.html" in s and "test_opportunities" in s:
        return "workflow: already patched"
    m = re.search(r"\n([ \t]+)cp output/technology\.html output/bid-matrix\.html docs/[^\n]*", s)
    if m and "opportunities.html" not in s:
        s = s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + "cp output/opportunities.html docs/", 1)
    for anchor in ("python test_market_news.py", "python test_news_extras.py", "python test_sw_skin.py", "python test_scorecards.py"):
        if "test_opportunities" not in s and anchor in s:
            s = s.replace(anchor, anchor + " && python test_opportunities.py", 1)
    wr(p, s)
    return "workflow: patched (publishes the page, runs the tests)"


def azure():
    p = P("azure-pipelines.yml")
    if not os.path.exists(p):
        return "azure-pipelines.yml: not present - skipped"
    s = rd(p)
    if "opportunities" in s:
        return "azure-pipelines.yml: already patched"
    if "for f in analytics technology bid-matrix; do" not in s:
        return "azure-pipelines.yml: copy loop not found - add opportunities by hand"
    wr(p, s.replace("for f in analytics technology bid-matrix; do", "for f in analytics technology bid-matrix opportunities; do", 1))
    return "azure-pipelines.yml: patched"


def bat():
    p = P("publish_local.bat")
    if not os.path.exists(p):
        return "publish_local.bat: not present - skipped"
    s = rd(p)
    if "opportunities" in s:
        return "publish_local.bat: already patched"
    m = re.search(r"copy /y output\\bid-matrix\.html docs\\bid-matrix\.html >nul(\r?\n)", s)
    if not m:
        return "publish_local.bat: copy line not found - skipped"
    wr(p, s.replace(m.group(0), m.group(0) + "copy /y output\\opportunities.html docs\\opportunities.html >nul" + m.group(1), 1))
    return "publish_local.bat: patched"


if __name__ == "__main__":
    for f in ("opportunities.py", os.path.join("data", "opportunities.csv"), os.path.join("data", "opportunity_bidders.csv")):
        if not os.path.exists(P(f)):
            sys.exit(f + " not found - copy the v2.13 files into the repo folder first.")
    for fn in (pages, workflow, azure, bat):
        print(fn())
    print("\nDone. Test:  python test_opportunities.py   then   python run_pipeline.py --no-scrape --serve 8000")
    print("Open http://localhost:8000/opportunities.html")
