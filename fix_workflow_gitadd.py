"""
fix_workflow_gitadd.py - fixes the build failure "Process completed with exit code 128" after v2.21.

Cause: the workflow's  git add  line named files one by one, including data/company_facts_auto.json, which does not exist
until the SEC step succeeds. git stops with exit code 128 when ANY named file is missing, so the build failed and never deployed.
Fix: stage the whole data and docs folders instead:   git add -A -- data docs
(ignored files such as raw_items.json are skipped by git; with nothing changed nothing is staged and no commit is made).

Run once from the repo folder (sw-repo):    python fix_workflow_gitadd.py     (safe to run again)
"""
import os
import re
import sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".github", "workflows", "update-dashboard.yml")
NEW = "git add -A -- data docs"


def main():
    if not os.path.exists(PATH):
        sys.exit("%s not found - run this from the sw-repo folder." % PATH)
    with open(PATH, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    if NEW in s and not re.search(r"(?m)^[ \t]+git add [^\n]*data/awards\.json", s):
        print("workflow: already fixed")
        return
    rx = re.compile(r"(?m)^([ \t]+)git add [^\n]*data/awards\.json[^\n]*$")
    found = rx.findall(s)
    if len(found) != 1:
        sys.exit("workflow: expected exactly one 'git add ... data/awards.json ...' line, found %d (file edited by hand?). "
                 "No changes written.\nEdit it by hand: replace that line with   %s" % (len(found), NEW))
    s = rx.sub(lambda m: m.group(1) + NEW, s, count=1)
    with open(PATH, "w", encoding="utf-8", newline="") as fh:
        fh.write(s.replace("\n", "\r\n") if crlf else s)
    print("workflow: fixed - the save step now runs:  " + NEW)
    print("Next: git add -A ; git commit -m \"Fix workflow git add\" ; git pull --rebase origin main ; git push")


if __name__ == "__main__":
    main()
