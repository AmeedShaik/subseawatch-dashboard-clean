"""
apply_v2_6.py - SUBSEAWATCH v2.6: data-driven scorecards + content refresh.
Copy into sw-repo: scorecards.py, test_scorecards.py, the pages folder (2 html), the data folder (2 csv + report_meta.json)
Then run once:  python apply_v2_6.py
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))

def main():
    for f in ("scorecards.py", "tech_intel.py", "generate_pages.py"):
        if not os.path.exists(os.path.join(HERE, f)):
            sys.exit(f + " not found - apply v2.4/v2.5 first and copy the v2.6 files in.")
    p = os.path.join(HERE, "generate_pages.py"); s = open(p, encoding="utf-8").read()
    if "scorecards.inject_" in s:
        print("generate_pages.py: already patched")
    else:
        n = 0
        for call, new in (("tech_intel.inject_technology(html, db, stamp)", "inject_tech(html, db, stamp)"),
                          ("tech_intel.inject_bid_matrix(html, items, stamp)", "inject_bid(html, items, stamp)")):
            m = re.search(r"\n([ \t]+)html = " + re.escape(call) + r"\n", s)
            if not m:
                sys.exit("generate_pages.py: line not found: " + call + "\nNo changes written.")
            ind = m.group(1)
            s = s.replace(m.group(0), m.group(0) + ind + "import scorecards\n" + ind + "html = scorecards." + new + "\n", 1)
            n += 1
        open(p, "w", encoding="utf-8").write(s)
        print("generate_pages.py: patched (%d hooks)" % n)
    w = os.path.join(HERE, ".github", "workflows", "update-dashboard.yml")
    if os.path.exists(w):
        s = open(w, encoding="utf-8").read()
        if "test_scorecards" in s:
            print("workflow: already patched")
        elif "python test_tech_intel.py" in s:
            open(w, "w", encoding="utf-8").write(s.replace("python test_tech_intel.py", "python test_tech_intel.py && python test_scorecards.py", 1))
            print("workflow: patched (runs test_scorecards.py)")
        else:
            print("workflow: test line not found - skipped")
    print('\nDone. Test:  python run_pipeline.py --no-scrape --serve 8000')

if __name__ == "__main__":
    main()
