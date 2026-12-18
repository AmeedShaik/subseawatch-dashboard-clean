"""
apply_v2_8.py - SUBSEAWATCH v2.8: up-to-date NEWS FEED header.
Copy news_extras.py, test_news_extras.py, data/watch_items.json, data/company_facts.json into sw-repo,
then run once:  python apply_v2_8.py
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "<!--sw-v2.8-->"


def P(*p):
    return os.path.join(HERE, *p)


def rd(p):
    return open(p, encoding="utf-8").read()


def wr(p, s):
    open(p, "w", encoding="utf-8").write(s)


def sub1(s, pattern, repl, label):
    s2, n = re.subn(pattern, lambda m: repl, s, count=1, flags=re.S)
    if n != 1:
        sys.exit("template: could not find " + label + ". No changes written.")
    return s2


def patch_template():
    p = P("templates", "dashboard_template.html"); s = rd(p)
    if MARK in s:
        return "template: already patched"
    s = sub1(s, r'<div class="alert merger-alert">.*?(?=<div class="tabs">)',
             '<div id="swWatch"></div>\n  <div class="kpi-row" id="swKpis"></div>\n  ', "watch banner + KPI row")
    s = sub1(s, r'<div class="grid grid-3" style="gap:10px;">.*?reconcile against the original 10-Q before external use\.\s*</div>',
             '<div id="swFti"></div>', "FTI quarterly tiles")
    s = sub1(s, r'(<div class="card-title">Saipem 7 Integration — Key Facts</div></div>)\s*<table>.*?</table>',
             '<div class="card-head"><div class="card-title">Saipem7 Integration — Key Facts</div></div><div id="swS7"></div>',
             "Saipem 7 facts table")
    s = s.replace('<div class="card-head"><div class="card-head">', '<div class="card-head">', 1)
    s = re.sub(r'\n[^\n]*project:"Subsea7 / Saipem integration update"[^\n]*', "", s, count=1)
    s = s.replace('<div id="liveDate">—</div>', '<div id="liveDate">—</div>\n      <div id="swFresh" class="sw-fresh"></div>', 1)
    import news_extras
    s = s.replace("</body>", news_extras.JS + "\n" + MARK + "\n</body>", 1)
    wr(p, s)
    return "template: patched (live watch banner, KPI cards, FTI + Saipem7 facts, freshness, NEW tags)"


def patch_dashboard():
    p = P("generate_dashboard.py"); s = rd(p)
    if "news_extras.inject" in s:
        return "generate_dashboard.py: already patched"
    m = re.search(r"\n([ \t]+)out_dir = os\.path\.dirname\(output_path\)\n", s)
    if not m:
        sys.exit("generate_dashboard.py: out_dir line not found. No changes written.")
    ind = m.group(1)
    s = s.replace(m.group(0), "\n" + ind + "import news_extras                  # v2.8: watch items + company facts\n"
                  + ind + "html = news_extras.inject(html)" + m.group(0), 1)
    wr(p, s)
    return "generate_dashboard.py: patched"


def patch_enrich():
    p = P("enrich.py"); s = rd(p)
    if "merge_same_story" in s:
        return "enrich.py: already patched"
    if "    items = cluster(items)\n" not in s:
        return "enrich.py: cluster line not found - story merging skipped"
    wr(p, s.replace("    items = cluster(items)\n",
                    "    items = cluster(items)\n    import news_extras\n    items = news_extras.merge_same_story(items)   # v2.8\n", 1))
    return "enrich.py: patched (same-story merging)"


def patch_workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    s = rd(p)
    s = s.replace('cron: "0 */6 * * *"', 'cron: "0 */2 * * *"')
    if "test_news_extras" not in s and "python test_sw_skin.py" in s:
        s = s.replace("python test_sw_skin.py", "python test_sw_skin.py && python test_news_extras.py", 1)
    wr(p, s)
    return "workflow: every 2 hours" + (" + runs test_news_extras.py" if "test_news_extras" in s else "")


if __name__ == "__main__":
    for f in ("news_extras.py", os.path.join("data", "watch_items.json"), os.path.join("data", "company_facts.json")):
        if not os.path.exists(P(f)):
            sys.exit(f + " not found - copy the v2.8 files in first.")
    for fn in (patch_template, patch_dashboard, patch_enrich, patch_workflow):
        print(fn())
    print("\nDone. Test:  python run_pipeline.py --no-scrape --serve 8000")
