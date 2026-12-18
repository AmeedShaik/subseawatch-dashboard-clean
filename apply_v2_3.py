"""
apply_v2_3.py - SUBSEAWATCH v2.3: TECHNOLOGY + BID MATRIX tabs with a shared nav bar.
Run once from the repo folder (after copying pages/ and generate_pages.py in):
    python apply_v2_3.py
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "# v2.3 patch applied"


def P(*p):
    return os.path.join(HERE, *p)


def load(p):
    return open(p, encoding="utf-8").read()


def save(p, s):
    open(p, "w", encoding="utf-8").write(s)


def patch_dashboard():
    p = P("generate_dashboard.py"); s = load(p)
    if MARK in s:
        return "generate_dashboard.py: already patched"
    new_block = ('    # shared navigation bar (NEWS FEED / ANALYTICS / TECHNOLOGY / BID MATRIX)\n'
                 '    import generate_pages\n'
                 '    html = generate_pages.inject_nav(html, "feed")\n\n')
    s2, n = re.subn(r"    # link to analytics page\n.*?\n\n(?=    out_dir = )", lambda m: new_block, s, count=1, flags=re.S)
    if n != 1:
        sys.exit("generate_dashboard.py: analytics-button block not found. No changes written.")
    save(p, s2.rstrip() + "\n\n" + MARK + "\n")
    return "generate_dashboard.py: patched (shared nav replaces floating button)"


def patch_analytics():
    p = P("generate_analytics.py"); s = load(p)
    if MARK in s:
        return "generate_analytics.py: already patched"
    old = '<nav><a href="index.html">NEWS FEED</a><a class="on" href="analytics.html">ANALYTICS</a></nav>'
    new = ('<nav><a href="index.html">NEWS FEED</a><a class="on" href="analytics.html">ANALYTICS</a>'
           '<a href="technology.html">TECHNOLOGY</a><a href="bid-matrix.html">BID MATRIX</a></nav>')
    if old not in s:
        sys.exit("generate_analytics.py: nav not found. No changes written.")
    save(p, s.replace(old, new, 1).rstrip() + "\n\n" + MARK + "\n")
    return "generate_analytics.py: patched (2 new tabs in nav)"


def patch_pipeline():
    p = P("run_pipeline.py"); s = load(p)
    if MARK in s:
        return "run_pipeline.py: already patched"
    s2, n = re.subn(r"(\n(\s*)generate_analytics\.render\(merged\)[^\n]*)",
                    lambda m: m.group(1) + "\n" + m.group(2) + "generate_pages.render_all()                                 # v2.3: static tabs",
                    s, count=1)
    if n != 1:
        sys.exit("run_pipeline.py: generate_analytics.render(merged) not found. No changes written.")
    s2 = s2.replace("import generate_analytics", "import generate_analytics\nimport generate_pages", 1)
    save(p, s2.rstrip() + "\n\n" + MARK + "\n")
    return "run_pipeline.py: patched (renders TECHNOLOGY + BID MATRIX)"


def patch_workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    s = load(p)
    if "bid-matrix.html" in s:
        return "workflow: already patched"
    old = "          cp output/analytics.html docs/analytics.html\n"
    if old not in s:
        sys.exit("workflow: analytics copy line not found. No changes written.")
    s = s.replace(old, old + "          cp output/technology.html output/bid-matrix.html docs/\n", 1)
    save(p, s)
    return "workflow: patched (publishes the 2 new tabs)"


def patch_bat():
    p = P("publish_local.bat")
    if not os.path.exists(p):
        return "publish_local.bat: not found - skipped"
    s = load(p)
    if "bid-matrix.html" in s:
        return "publish_local.bat: already patched"
    old = "copy /y output\\analytics.html docs\\analytics.html >nul\n"
    if old not in s:
        return "publish_local.bat: copy line not found - skipped (edit by hand if you use it)"
    s = s.replace(old, old + "copy /y output\\technology.html docs\\technology.html >nul\n"
                              "copy /y output\\bid-matrix.html docs\\bid-matrix.html >nul\n", 1)
    with open(p, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(s)
    return "publish_local.bat: patched"


if __name__ == "__main__":
    for need in ("generate_pages.py", os.path.join("pages", "technology.html"), os.path.join("pages", "bid-matrix.html")):
        if not os.path.exists(P(need)):
            sys.exit(f"{need} not found - copy the v2.3 files into the repo folder first.")
    for fn in (patch_dashboard, patch_analytics, patch_pipeline, patch_workflow, patch_bat):
        print(fn())
    print('\nDone. Test:  python run_pipeline.py --no-scrape --serve 8000')
    print('Then:  git add -A ; git commit -m "v2.3 tech + bid tabs" ; git pull --rebase origin main ; git push')
