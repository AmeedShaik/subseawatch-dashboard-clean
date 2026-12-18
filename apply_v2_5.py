"""
apply_v2_5.py - SUBSEAWATCH v2.5: one font system + one top bar on all four pages.
Copy the new generate_pages.py into the repo folder (replace the old one), then run once:
    python apply_v2_5.py
Needs v2.3 (tabs) and v2.4 (tech_intel.py) already applied.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "# v2.5 patch applied"


def main():
    gp = os.path.join(HERE, "generate_pages.py")
    if "def apply_theme" not in open(gp, encoding="utf-8").read():
        sys.exit("generate_pages.py is not v2.5 - copy the new file in first.")
    p = os.path.join(HERE, "generate_analytics.py")
    s = open(p, encoding="utf-8").read()
    if MARK in s:
        print("generate_analytics.py: already patched")
    else:
        old = '    html = TEMPLATE.replace("__ANALYTICS_DATA__", payload)\n'
        if old not in s:
            sys.exit("generate_analytics.py: expected line not found. No changes written.")
        new = old + ('    import generate_pages                                   # v2.5: shared top bar + fonts\n'
                     '    html = generate_pages.adopt_page(html, "analytics")\n')
        s = s.replace(old, new, 1).rstrip() + "\n\n" + MARK + "\n"
        open(p, "w", encoding="utf-8").write(s)
        print("generate_analytics.py: patched (shared top bar + fonts)")
    d = open(os.path.join(HERE, "generate_dashboard.py"), encoding="utf-8").read()
    print("generate_dashboard.py: " + ("OK - uses shared top bar + fonts" if "inject_nav" in d
          else "WARNING - inject_nav not found; apply v2.3 first"))
    print('\nDone. Test:  python run_pipeline.py --no-scrape --serve 8000')
    print('Then:  git add -A ; git commit -m "v2.5 consistent fonts" ; git pull --rebase origin main ; git push')


if __name__ == "__main__":
    main()
