"""
apply_v2_20.py - SUBSEAWATCH v2.20: freshness heartbeat, view-time status chip, update prompts and one self-closing alert issue.
Copy freshness.py and test_freshness.py into sw-repo, then run once:   python apply_v2_20.py    (safe to run again)
Needs v2.9 (sw_labels) and v2.19 (HELP tab) already applied.
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(HERE, *a)

STEP = """{i}- name: Freshness check and alert
{i}  if: always()
{i}  env:
{i}    GH_TOKEN: ${{{{ secrets.GITHUB_TOKEN }}}}
{i}    REPO_OWNER: ${{{{ github.repository_owner }}}}
{i}  run: |
{i}    NEED=0
{i}    python freshness.py check --md freshness.md || NEED=1
{i}    NUM=$(gh issue list --state open --label subseawatch-freshness --json number --jq '.[0].number' 2>/dev/null || true)
{i}    if [ "$NEED" = "1" ]; then
{i}      if [ -n "$NUM" ]; then
{i}        gh issue edit "$NUM" --body-file freshness.md || true
{i}      else
{i}        gh label create subseawatch-freshness --color D93F0B --description "SUBSEAWATCH data needs attention" --force || true
{i}        gh issue create --title "SUBSEAWATCH data needs attention" --label subseawatch-freshness --assignee "$REPO_OWNER" --body-file freshness.md \\
{i}          || gh issue create --title "SUBSEAWATCH data needs attention" --label subseawatch-freshness --body-file freshness.md || true
{i}      fi
{i}    elif [ -n "$NUM" ]; then
{i}      gh issue close "$NUM" --comment "All SUBSEAWATCH data is fresh again." || true
{i}    fi
"""


def rd(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return fh.read()


def wr(p, s, crlf):
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(s.replace("\n", "\r\n") if crlf else s)


def load(name):
    raw = rd(P(name))
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def pages():
    s, crlf = load("generate_pages.py")
    if "freshness.chip" in s:
        return "generate_pages.py: already patched"
    m = re.search(r"(?m)^([ \t]+)return sw_labels\.relabel\(apply_theme\(html\)\)[ \t]*$", s)
    if not m:
        sys.exit("generate_pages.py: the line 'return sw_labels.relabel(apply_theme(html))' was not found (v2.9 missing, or file edited by hand). No changes written.")
    i = m.group(1)
    s = s.replace(m.group(0), i + "import freshness                       # v2.20: status chip on every page\n" + i + "return freshness.chip(sw_labels.relabel(apply_theme(html)))", 1)
    wr(P("generate_pages.py"), s, crlf)
    return "generate_pages.py: patched (status chip on every page)"


def pipeline():
    s, crlf = load("run_pipeline.py")
    if "record_scrape" in s:
        return "run_pipeline.py: already patched"
    m = re.search(r"(?m)^([ \t]+)raw = scrapers\.main\(\)[ \t]*$", s)
    if not m:
        sys.exit("run_pipeline.py: the line 'raw = scrapers.main()' was not found (file edited by hand?). No changes written.")
    i = m.group(1)
    add = (i + "try:                                          # v2.20: heartbeat - did the scrape really return data?\n" + i + "    import freshness\n"
           + i + "    freshness.record_scrape(len(raw or []))\n" + i + "except Exception as exc:\n" + i + "    log.warning(\"freshness heartbeat failed (%s)\", exc)")
    wr(P("run_pipeline.py"), s.replace(m.group(0), m.group(0) + "\n" + add, 1), crlf)
    return "run_pipeline.py: patched (heartbeat after the scrape)"


def workflow():
    p = P(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped (see README_v2_20.txt to add the alert step by hand)"
    s, crlf = load(os.path.join(".github", "workflows", "update-dashboard.yml"))
    notes = []
    if "freshness.py check" in s:
        return "workflow: already patched"
    m = re.search(r"(?m)^([ \t]+)contents: write[ \t]*$", s)
    if m and "issues: write" not in s:
        s = s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + "issues: write", 1)
        notes.append("issues: write")
    s2 = re.sub(r"(git add [^\n]*?)(docs/)", lambda g: g.group(1) + ("" if "run_status.json" in g.group(1) or "git add data " in g.group(1) else "data/run_status.json ") + g.group(2), s, count=1)
    if s2 != s:
        s = s2
        notes.append("saves run_status.json")
    m = re.search(r"(?m)^([ \t]+)- name: (?:Save updated store|Commit updated data)[^\n]*$", s)
    if not m:
        wr(p, s, crlf)
        return "workflow: partly patched (%s) - the 'Save updated store' step was not found; add the 'Freshness check and alert' step by hand (README_v2_20.txt)" % ", ".join(notes)
    s = s.replace(m.group(0), STEP.format(i=m.group(1)) + m.group(0), 1)
    notes.append("alert step")
    wr(p, s, crlf)
    return "workflow: patched (" + ", ".join(notes) + ")"


def preflight():
    """Check every file BEFORE writing any of them, so a refusal never leaves a half-applied patch."""
    s, _ = load("generate_pages.py")
    if "freshness.chip" not in s and not re.search(r"(?m)^[ \t]+return sw_labels\.relabel\(apply_theme\(html\)\)[ \t]*$", s):
        sys.exit("generate_pages.py: the line 'return sw_labels.relabel(apply_theme(html))' was not found (v2.9 missing, or file edited by hand). No changes written.")
    r, _ = load("run_pipeline.py")
    if "record_scrape" not in r and not re.search(r"(?m)^[ \t]+raw = scrapers\.main\(\)[ \t]*$", r):
        sys.exit("run_pipeline.py: the line 'raw = scrapers.main()' was not found (file edited by hand?). No changes written.")


def checks():
    for f in ("freshness.py", "help_page.py", "sw_labels.py"):
        if not os.path.exists(P(f)):
            sys.exit(f + " not found - apply v2.9 and v2.19 first, and copy the v2.20 files in.")


if __name__ == "__main__":
    checks()
    preflight()
    print(pages())
    print(pipeline())
    print(workflow())
    print("\nDone. Test:  python test_freshness.py   then   python run_pipeline.py --source rss --serve 8000")
    print("Next: Settings > Actions > General > Workflow permissions must allow 'Read and write'. Check http://localhost:8000/help.html#health")
