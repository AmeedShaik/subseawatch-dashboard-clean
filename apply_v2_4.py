"""
apply_v2_4.py - SUBSEAWATCH v2.4: live data on the TECHNOLOGY and BID MATRIX tabs.
Copy tech_intel.py, test_tech_intel.py, generate_pages.py into the repo folder, then run once:
    python apply_v2_4.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def edit(rel, old, new, done_marker):
    p = os.path.join(HERE, *rel.split("/"))
    if not os.path.exists(p):
        return rel + ": not found - skipped"
    s = open(p, encoding="utf-8").read()
    if done_marker in s:
        return rel + ": already patched"
    if old not in s:
        sys.exit(rel + ": expected text not found:\n  " + old.strip()[:90] + "\nNo changes written.")
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(s.replace(old, new, 1))
    return rel + ": patched"


if __name__ == "__main__":
    for f in ("tech_intel.py", "test_tech_intel.py", "generate_pages.py"):
        if not os.path.exists(os.path.join(HERE, f)):
            sys.exit(f + " not found - copy the v2.4 files into the repo folder first.")
    print(edit("run_pipeline.py", "generate_pages.render_all()",
               "generate_pages.render_all(items=merged, scrape=scrape)", "render_all(items=merged"))
    print(edit(".github/workflows/update-dashboard.yml", "git add data/awards.json docs/",
               "git add data/awards.json data/tech_signals.json docs/", "tech_signals.json"))
    print(edit(".github/workflows/update-dashboard.yml", "python test_enrich.py\n",
               "python test_enrich.py && python test_tech_intel.py\n", "test_tech_intel"))
    print('\nDone. Test:  python run_pipeline.py --serve 8000')
    print('Then:  git add -A ; git commit -m "v2.4 live tech + bid data" ; git pull --rebase origin main ; git push')
