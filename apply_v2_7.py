"""
apply_v2_7.py - SUBSEAWATCH v2.7: TECHNOLOGY and BID MATRIX get the ANALYTICS design.
Copy sw_skin.py and test_sw_skin.py into sw-repo, then run once:  python apply_v2_7.py
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))

def main():
    if not os.path.exists(os.path.join(HERE, "sw_skin.py")):
        sys.exit("sw_skin.py not found - copy it into the repo folder first.")
    p = os.path.join(HERE, "generate_pages.py"); s = open(p, encoding="utf-8").read()
    if "sw_skin.skin(" in s:
        print("generate_pages.py: already patched")
    else:
        m = re.search(r"\n([ \t]+)html = inject_nav\(html, key, note=[^\n]*\n", s)
        if not m:
            sys.exit("generate_pages.py: inject_nav line in render_all not found. No changes written.")
        ind = m.group(1)
        s = s.replace(m.group(0), m.group(0) + ind + "import sw_skin                      # v2.7: analytics design\n"
                      + ind + "html = sw_skin.skin(html)\n", 1)
        open(p, "w", encoding="utf-8").write(s)
        print("generate_pages.py: patched (TECHNOLOGY + BID MATRIX use the analytics design)")
    w = os.path.join(HERE, ".github", "workflows", "update-dashboard.yml")
    if os.path.exists(w):
        s = open(w, encoding="utf-8").read()
        if "test_sw_skin" in s:
            print("workflow: already patched")
        elif "python test_scorecards.py" in s:
            open(w, "w", encoding="utf-8").write(s.replace("python test_scorecards.py", "python test_scorecards.py && python test_sw_skin.py", 1))
            print("workflow: patched (runs test_sw_skin.py)")
        else:
            print("workflow: test line not found - skipped")
    print("\nDone. Test:  python run_pipeline.py --no-scrape --serve 8000")

if __name__ == "__main__":
    main()
