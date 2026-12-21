"""
apply_v2_19.py - SUBSEAWATCH v2.19: adds the HELP tab (the last tab in the navigation bar).
Copy help_page.py and test_help_page.py into sw-repo, then run once:   python apply_v2_19.py   (safe to run again)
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
    if "help_page" in raw:
        return "generate_pages.py: already patched"
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    row = (re.search(r'\n([ \t]*)\(\s*"warroom"\s*,[^\n]*\),?', s) or re.search(r'\n([ \t]*)\(\s*"opportunities"\s*,[^\n]*\),?', s)
           or re.search(r'\n([ \t]*)\(\s*"bids"\s*,[^\n]*\),?', s))
    m2 = re.search(r'(?m)^([ \t]+)log\.info\("Rendered %d tab\(s\)', s)
    if not row or not m2:
        sys.exit("generate_pages.py: the TABS list or the end of render_all was not found (file edited by hand?). No changes written.")
    s = s.replace(row.group(0), row.group(0) + "\n" + row.group(1) + '("help", "HELP", "help.html", None),', 1)
    i = m2.group(1)
    hook = (i + "try:\n" + i + "    import help_page                           # v2.19: HELP tab\n"
            + i + "    help_page.render(items, os.path.join(output_dir, \"help.html\"))\n"
            + i + "except Exception as exc:\n" + i + "    log.warning(\"Help page failed (%s)\", exc)\n")
    m2 = re.search(r'(?m)^([ \t]+)log\.info\("Rendered %d tab\(s\)', s)
    s = s[:m2.start()] + hook + s[m2.start():]
    wr(p, s.replace("\n", "\r\n") if crlf else s)
    return "generate_pages.py: patched (HELP tab + render hook)"


def workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    s = rd(p)
    if "help.html" in s and "test_help_page" in s:
        return "workflow: already patched"
    if "help.html" not in s:
        m = (re.search(r"(?m)^([ \t]+)cp output/war-room\.html docs/[^\n]*", s) or re.search(r"(?m)^([ \t]+)cp output/opportunities\.html docs/[^\n]*", s))
        if m:
            s = s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + "cp output/help.html docs/", 1)
        else:
            return "workflow: copy line not found - add 'cp output/help.html docs/' by hand"
    for anchor in ("python test_warroom_live.py", "python test_priority.py", "python test_opportunities.py"):
        if "test_help_page" not in s and anchor in s:
            s = s.replace(anchor, anchor + " && python test_help_page.py", 1)
    wr(p, s)
    return "workflow: patched (publishes the page, runs the test)"


def bat():
    p = P("publish_local.bat")
    if not os.path.exists(p):
        return "publish_local.bat: not present - skipped"
    s = rd(p)
    if "help.html" in s:
        return "publish_local.bat: already patched"
    m = re.search(r"copy /y output\\(?:war-room|opportunities)\.html docs\\(?:war-room|opportunities)\.html >nul(\r?\n)", s)
    if not m:
        return "publish_local.bat: copy line not found - skipped"
    wr(p, s.replace(m.group(0), m.group(0) + "copy /y output\\help.html docs\\help.html >nul" + m.group(1), 1))
    return "publish_local.bat: patched"


if __name__ == "__main__":
    for f in ("help_page.py",):
        if not os.path.exists(P(f)):
            sys.exit(f + " not found - copy the v2.19 files into the repo folder first.")
    for fn in (pages, workflow, bat):
        print(fn())
    print("\nDone. Test:  python test_help_page.py   then   python run_pipeline.py --no-scrape --serve 8000")
    print("Open http://localhost:8000/help.html")
