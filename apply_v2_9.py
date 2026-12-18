"""
apply_v2_9.py - SUBSEAWATCH v2.9: "TechnipFMC" labels + worldwide subsea market news section.
Copy sw_labels.py, market_news.py, test_market_news.py into sw-repo, then run once:  python apply_v2_9.py
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def P(*p):
    return os.path.join(HERE, *p)


def edit(rel, fn):
    p = P(*rel.split("/"))
    if not os.path.exists(p):
        return rel + ": not found - skipped"
    s = open(p, encoding="utf-8").read()
    out = fn(s)
    if isinstance(out, str) and out.startswith("!"):
        return rel + ": " + out[1:]
    if out == s:
        return rel + ": already patched"
    open(p, "w", encoding="utf-8").write(out)
    return rel + ": patched"


def pages(s):
    if "sw_labels.relabel" in s:
        return s
    m = re.search(r"\n([ \t]+)return apply_theme\(html\)[^\n]*\n", s)
    if not m:
        sys.exit("generate_pages.py: 'return apply_theme(html)' not found. No changes written.")
    i = m.group(1)
    return s.replace(m.group(0), "\n" + i + "import sw_labels                     # v2.9: FTI -> TechnipFMC on every page\n"
                     + i + "return sw_labels.relabel(apply_theme(html))\n", 1)


def dashboard(s):
    if "market_news.inject" in s:
        return s
    m = re.search(r"\n([ \t]+)html = news_extras\.inject\(html\)[^\n]*\n", s) or \
        re.search(r"\n([ \t]+)out_dir = os\.path\.dirname\(output_path\)\n", s)
    if not m:
        sys.exit("generate_dashboard.py: anchor not found. No changes written.")
    i = m.group(1)
    add = i + "import market_news                  # v2.9: worldwide subsea market section\n" + i + "html = market_news.inject(html)\n"
    return s.replace(m.group(0), m.group(0) + add, 1) if "news_extras" in m.group(0) else s.replace(m.group(0), "\n" + add + m.group(0)[1:], 1)


def pipeline(s):
    if "market_news.update" in s:
        return s
    m = re.search(r"\n([ \t]+)out = generate_dashboard\.render\(", s)
    if not m:
        sys.exit("run_pipeline.py: 'out = generate_dashboard.render(' not found. No changes written.")
    i = m.group(1)
    return s.replace(m.group(0), "\n" + i + "import market_news                     # v2.9\n" + i +
                     "market_news.update(scrape_now=scrape)" + m.group(0), 1)


def workflow(s):
    if "market_news.json" not in s:
        if "data/tech_signals.json" not in s:
            return "!git add line not found - add data/market_news.json by hand"
        s = s.replace("data/tech_signals.json", "data/tech_signals.json data/market_news.json", 1)
    if "test_market_news" not in s:
        for anchor in ("python test_news_extras.py", "python test_sw_skin.py", "python test_scorecards.py"):
            if anchor in s:
                s = s.replace(anchor, anchor + " && python test_market_news.py", 1)
                break
    return s


if __name__ == "__main__":
    for f in ("sw_labels.py", "market_news.py", "tech_intel.py"):
        if not os.path.exists(P(f)):
            sys.exit(f + " not found - copy the v2.9 files in (tech_intel.py comes from v2.4).")
    print(edit("generate_pages.py", pages))
    print(edit("generate_dashboard.py", dashboard))
    print(edit("run_pipeline.py", pipeline))
    print(edit(".github/workflows/update-dashboard.yml", workflow))
    print("\nDone. Test:  python run_pipeline.py --source rss --serve 8000")
