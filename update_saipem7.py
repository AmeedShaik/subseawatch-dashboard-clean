"""
update_saipem7.py - refreshes the Saipem7 merger entries (research date 2026-12-21).

Run from the repo folder (sw-repo):
    python update_saipem7.py --dry-run     # shows what would change, writes nothing
    python update_saipem7.py               # writes (after a timestamped .bak copy of each file)

Updates ONLY the Saipem7 entries:
  data/watch_items.json     the item titled SAIPEM7 MERGER (added if missing); your other items are kept
  data/company_facts.json   the "saipem7" block; the "fti" block is not touched
Never overwrites anything newer: if an entry's as_of is already 2026-12-21 or later, it is left alone.
Safe to run again: a second run changes nothing.
"""
import json
import os
import shutil
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
WATCH = os.path.join(HERE, "data", "watch_items.json")
FACTS = os.path.join(HERE, "data", "company_facts.json")
AS_OF = "2026-12-21"

U_ACCC = "https://www.accc.gov.au/media-release/accc-approves-saipem-and-subsea7-merger"
U_EU = "https://www.barsacross.com/saipem-subsea7-merger-eu-competition-scrutiny"

WATCH_ITEM = {
    "title": "SAIPEM7 MERGER",
    "severity": "high",
    "as_of": AS_OF,
    "text": ("Australia's ACCC approved the Saipem-Subsea7 merger on 1 Dec 2026. Brazil's CADE approved on 4 Nov on condition Seven Borealis is sold, "
             "and 13 of 16 approvals were in by mid-Nov. The European Commission's Phase II review (opened 22 Jul, clock suspended since 25 Aug) had no "
             "clearance announced in the sources found; ECOWAS was also still open in Nov. Completion is targeted for early 2027. ExxonMobil and "
             "Petrobras oppose the deal. Treat S7 and SAI rows as pre-merger baseline."),
    "source": U_ACCC,
}

SAIPEM7_FACTS = {
    "as_of": AS_OF,
    "status": "EU pending",
    "close": "Early 2027",
    "source": U_ACCC,
    "rows": [
        ["Antitrust approvals", "13 of 16 as of mid-Nov 2026; Australia (ACCC) cleared it on 1 Dec 2026"],
        ["Still open (Nov reports)", "European Commission (Phase II; clock suspended since 25 Aug); ECOWAS - current status not found"],
        ["Expected completion", "Early 2027"],
        ["Australia (ACCC), 1 Dec 2026", "Approved after an in-depth Phase 2 review"],
        ["Brazil (CADE), 4 Nov 2026", "Approved, on condition Seven Borealis is divested"],
        ["Long-stop date", "A 31 Dec 2026 deadline was reported in Nov, but completion is now targeted for early 2027 - check whether it was extended (not found)"],
        ["Deal value / headcount / backlog / CEO", "From earlier template - verify before use"],
    ],
}


def read(path):
    if not os.path.exists(path):
        sys.exit(path + " not found - run this from the sw-repo folder.")
    with open(path, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    try:
        return json.loads(raw), "\r\n" in raw
    except ValueError as exc:
        sys.exit("%s is not valid JSON (%s). Fix or restore it first. No changes written." % (path, exc))


def write(path, obj, crlf):
    text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text.replace("\n", "\r\n") if crlf else text)


def newer(old_as_of):
    return str(old_as_of or "")[:10] >= AS_OF


def plan():
    watch, wcrlf = read(WATCH)
    facts, fcrlf = read(FACTS)
    if not isinstance(watch, list):
        sys.exit(WATCH + " should hold a list of items. No changes written.")
    if not isinstance(facts, dict):
        sys.exit(FACTS + " should hold an object. No changes written.")
    msgs, changed_w, changed_f = [], False, False
    idx = next((i for i, w in enumerate(watch) if isinstance(w, dict) and "saipem7" in str(w.get("title", "")).lower().replace(" ", "")), None)
    if idx is None:
        watch.append(dict(WATCH_ITEM)); changed_w = True
        msgs.append("watch_items.json: SAIPEM7 MERGER item added")
    elif newer(watch[idx].get("as_of")):
        msgs.append("watch_items.json: SAIPEM7 item is already dated %s - left alone" % str(watch[idx]["as_of"])[:10])
    elif watch[idx] == WATCH_ITEM:
        msgs.append("watch_items.json: already up to date")
    else:
        msgs.append("watch_items.json: SAIPEM7 item updated (as_of %s -> %s)" % (watch[idx].get("as_of", "?"), AS_OF))
        watch[idx] = dict(WATCH_ITEM); changed_w = True
    cur = facts.get("saipem7")
    if isinstance(cur, dict) and newer(cur.get("as_of")):
        msgs.append("company_facts.json: saipem7 block is already dated %s - left alone" % str(cur["as_of"])[:10])
    elif cur == SAIPEM7_FACTS:
        msgs.append("company_facts.json: already up to date")
    else:
        msgs.append("company_facts.json: saipem7 block %s (fti block untouched)" % ("updated" if cur else "added"))
        facts["saipem7"] = json.loads(json.dumps(SAIPEM7_FACTS)); changed_f = True
    return watch, wcrlf, facts, fcrlf, changed_w, changed_f, msgs


def main():
    dry = "--dry-run" in sys.argv
    watch, wcrlf, facts, fcrlf, cw, cf, msgs = plan()
    for m in msgs:
        print(m)
    if dry:
        print("\nDry run - nothing written.")
        return
    if not (cw or cf):
        print("\nNothing to change.")
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if cw:
        shutil.copy2(WATCH, WATCH + ".bak-" + stamp); write(WATCH, watch, wcrlf)
    if cf:
        shutil.copy2(FACTS, FACTS + ".bak-" + stamp); write(FACTS, facts, fcrlf)
    print("\nWritten. Backups: *.bak-%s (delete them before 'git add -A')." % stamp)


if __name__ == "__main__":
    main()
