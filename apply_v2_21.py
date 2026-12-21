"""
apply_v2_21.py - SUBSEAWATCH v2.21: autopilot for company figures + watch-banner evidence, and team routing for the freshness alert.
Needs v2.8 (news_extras), v2.9, v2.19 (HELP) and v2.20 (freshness). Copy autopilot.py and test_autopilot.py into sw-repo, then run once:
    python apply_v2_21.py        (safe to run again; checks every file first and writes nothing if any is not recognised)
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda *a: os.path.join(HERE, *a)


def load(name):
    with open(P(name), encoding="utf-8", newline="") as fh:
        raw = fh.read()
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def save(name, s, crlf):
    with open(P(name), "w", encoding="utf-8", newline="") as fh:
        fh.write(s.replace("\n", "\r\n") if crlf else s)


# ---------------------------------------------------------------- (file, marker that means 'done', [(old, new)] exact one-match replacements)
HELP_BLOCK_OLD = '''        facts = _json(path) or {}
        d, n = _latest(list(facts.values()), "as_of", min)'''
HELP_BLOCK_NEW = '''        try:
            import autopilot                           # v2.21: automatic TechnipFMC figures count too
            facts = autopilot.merged_facts(dd)
        except Exception:
            facts = _json(path) or {}
        d, n = _latest(list(facts.values()), "as_of", min)'''
HELP_ROW_CO_OLD = '("Company figures", "company_facts.json", "you", "News feed (backlog, Saipem7)", (80, 100), "After each earnings release edit data/company_facts.json."),'
HELP_ROW_CO_NEW = ('("Company figures", "company_facts.json", "auto", "News feed (backlog, Saipem7)", (110, 130), '
                   '"Automatic from TechnipFMC\'s SEC earnings filings (needs repo variable SEC_CONTACT). If stale, read data/autopilot_log.json."),')
HELP_ROW_W_OLD = '("Watch banner", "watch_items.json", "you", "News feed banner, War-Room", (20, 30), "Edit data/watch_items.json: text and as_of date."),'
HELP_ROW_W_NEW = ('("Watch banner", "watch_items.json", "you", "News feed banner, War-Room", (20, 30), '
                  '"Edit data/watch_items.json: text and as_of date. The newest headlines are added under the banner automatically."),')
FRESH_OLD = '    watch, facts = _read(os.path.join(dd, "watch_items.json"), []), _read(os.path.join(dd, "company_facts.json"), {})'
FRESH_NEW = '    watch, facts = _read(os.path.join(dd, "watch_items.json"), []), _facts_for(dd)'
FRESH_DEF = '''def _facts_for(dd):
    """company_facts.json plus the automatic TechnipFMC block when it is newer (v2.21)."""
    try:
        import autopilot
        return autopilot.merged_facts(dd)
    except Exception:
        return _read(os.path.join(dd, "company_facts.json"), {})


def report('''
NEWS_FN = '''

def _merged_facts():
    """v2.21: company_facts.json plus the automatic TechnipFMC block when it is newer."""
    try:
        import autopilot
        return autopilot.merged_facts(config.DATA_DIR)
    except Exception:
        return _load(FACTS, {})
'''

PLAIN = [  # (file, marker, [(old, new)])
    ("news_extras.py", "_merged_facts", [('"facts": _load(FACTS, {})', '"facts": _merged_facts()')]),
    ("help_page.py", "autopilot.merged_facts", [(HELP_BLOCK_OLD, HELP_BLOCK_NEW), (HELP_ROW_CO_OLD, HELP_ROW_CO_NEW), (HELP_ROW_W_OLD, HELP_ROW_W_NEW)]),
    ("freshness.py", "_facts_for", [(FRESH_OLD, FRESH_NEW), ("def report(", FRESH_DEF)]),
]
RE_PIPE = re.compile(r"(?m)^([ \t]+)out = generate_dashboard\.render\(")
RE_DASH = re.compile(r"(?m)^([ \t]+)html = market_news\.inject\(html\)[ \t]*$")


def preflight():
    missing = []
    for f in ("autopilot.py", "freshness.py", "help_page.py", "news_extras.py", "run_pipeline.py", "generate_dashboard.py"):
        if not os.path.exists(P(f)):
            missing.append(f + " (file not found - apply the earlier versions first)")
    if missing:
        sys.exit("Cannot continue:\n  - " + "\n  - ".join(missing) + "\nNo changes written.")
    for f, marker, reps in PLAIN:
        s, _ = load(f)
        if marker in s:
            continue
        for old, _new in reps:
            if s.count(old) != 1:
                missing.append("%s: expected text not found exactly once: %s" % (f, old.strip().splitlines()[0][:80]))
    s, _ = load("run_pipeline.py")
    if "autopilot.run(" not in s and not RE_PIPE.search(s):
        missing.append("run_pipeline.py: the line 'out = generate_dashboard.render(' was not found")
    s, _ = load("generate_dashboard.py")
    if "autopilot.inject" not in s and not RE_DASH.search(s):
        missing.append("generate_dashboard.py: the line 'html = market_news.inject(html)' was not found (v2.9 missing?)")
    if missing:
        sys.exit("These files are not in the expected state (edited by hand, or an earlier version is missing):\n  - " + "\n  - ".join(missing) + "\nNo changes written.")


def apply_plain():
    out = []
    for f, marker, reps in PLAIN:
        s, crlf = load(f)
        if marker in s:
            out.append(f + ": already patched")
            continue
        for old, new in reps:
            s = s.replace(old, new, 1)
        if f == "news_extras.py":
            s = s.rstrip("\n") + "\n" + NEWS_FN
        save(f, s, crlf)
        out.append("%s: patched" % f)
    s, crlf = load("run_pipeline.py")
    if "autopilot.run(" in s:
        out.append("run_pipeline.py: already patched")
    else:
        m = RE_PIPE.search(s); i = m.group(1)
        add = (i + "try:                                          # v2.21: autopilot - company figures + watch evidence\n" + i + "    import autopilot\n"
               + i + "    autopilot.run(network=scrape)\n" + i + "except Exception as exc:\n" + i + "    log.warning(\"autopilot failed (%s)\", exc)\n")
        save("run_pipeline.py", s[:m.start()] + add + s[m.start():], crlf)
        out.append("run_pipeline.py: patched (autopilot runs before the pages are built)")
    s, crlf = load("generate_dashboard.py")
    if "autopilot.inject" in s:
        out.append("generate_dashboard.py: already patched")
    else:
        m = RE_DASH.search(s); i = m.group(1)
        save("generate_dashboard.py", s.replace(m.group(0), m.group(0) + "\n" + i + "import autopilot                   # v2.21: latest reports under the watch banner\n" + i + "html = autopilot.inject(html)", 1), crlf)
        out.append("generate_dashboard.py: patched (latest reports under the watch banner)")
    return out


def workflow():
    name = os.path.join(".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(P(name)):
        return ["workflow: not found - skipped (see README_v2_21.txt)"]
    s, crlf = load(name)
    done, todo = [], []
    old = "data/run_status.json docs/"
    if "company_facts_auto.json" in s:
        pass
    elif s.count(old) == 1:
        s = s.replace(old, "data/run_status.json data/company_facts_auto.json data/watch_auto.json data/autopilot_log.json docs/", 1); done.append("saves the autopilot files")
    else:
        todo.append("add data/company_facts_auto.json data/watch_auto.json data/autopilot_log.json to the 'git add' line")
    if "SEC_CONTACT" not in s:
        m = re.search(r'(?m)^([ \t]+)AI_MAX_ITEMS: "200"[ \t]*$', s)
        if m:
            s = s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + "SEC_CONTACT: ${{ vars.SEC_CONTACT }}", 1); done.append("passes SEC_CONTACT")
        else:
            todo.append("add  SEC_CONTACT: ${{ vars.SEC_CONTACT }}  to the env of the 'Run pipeline' step")
    if "FRESHNESS_ASSIGNEES" not in s:
        m = re.search(r"(?m)^([ \t]+)REPO_OWNER: \$\{\{ github\.repository_owner \}\}[ \t]*$", s)
        if m and s.count('--assignee "$REPO_OWNER"') == 1:
            s = s.replace(m.group(0), m.group(0) + "\n" + m.group(1) + "FRESHNESS_ASSIGNEES: ${{ vars.FRESHNESS_ASSIGNEES }}", 1)
            s = s.replace('--assignee "$REPO_OWNER"', '--assignee "${FRESHNESS_ASSIGNEES:-$REPO_OWNER}"', 1); done.append("alert goes to FRESHNESS_ASSIGNEES")
        else:
            todo.append("in the 'Freshness check and alert' step use  --assignee \"${FRESHNESS_ASSIGNEES:-$REPO_OWNER}\"")
    if done:
        save(name, s, crlf)
    msg = ["workflow: " + ("patched (" + ", ".join(done) + ")" if done else "already patched")]
    msg += ["workflow: still to do by hand - " + t for t in todo]
    return msg


if __name__ == "__main__":
    preflight()
    for line in apply_plain() + workflow():
        print(line)
    print("\nDone. Test:  python test_autopilot.py   then   python run_pipeline.py --source rss --serve 8000")
    print("Then, on GitHub: Settings > Secrets and variables > Actions > Variables > New repository variable:")
    print("   SEC_CONTACT          your work email (the SEC requires a contact for automated access)")
    print("   FRESHNESS_ASSIGNEES  optional: GitHub usernames, comma-separated, who should receive the freshness alert")
