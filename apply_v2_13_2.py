"""
apply_v2_13_2.py - SUBSEAWATCH v2.13.2: two fixes to the OPPORTUNITIES tab.
Run once from the repo folder (sw-repo):   python apply_v2_13_2.py     (safe to run again)

 1. KPI "FIDs due by end-<year>" showed 0 on PCs east of UTC (e.g. India): the date comparison mixed
    UTC and local midnight, so a decision dated 2027 fell one half-day outside the window.
    Now compared as plain YYYY-MM-DD text (no time zones). The note under it now reads
    "N more FID decisions, later or undated" (it used to say "without a date", which was inaccurate).
 2. Cards and the table showed a lead like "Baker Hughes - No signal yet" when a company had only 1 point
    of calculated regional history. A lead is now shown only when its level is Possible or higher.
"""
import os, sys
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "opportunities.py")
MARK = "# v2.13.2 applied"

EDITS = [  # (old, new, expected count)
    ("now=new Date(D.today),yr=now.getFullYear()+1,lim=new Date(yr,11,31);",
     "now=new Date(D.today),yr=+D.today.slice(0,4)+1;", 1),
    ("const dated=fid.filter(o=>o.next_end&&new Date(o.next_end)>=now&&new Date(o.next_end)<=lim);",
     "const dated=fid.filter(o=>o.next_end&&o.next_end>=D.today&&o.next_end<=yr+'-12-31');", 1),
    ("' FID decisions without a date'", "' more FID decisions, later or undated'", 1),
    ("o.top&&o.top.points>0?", "o.top&&o.top.level!=='No signal yet'?", 2),
]


def main():
    if not os.path.exists(P):
        sys.exit("opportunities.py not found - run this from the sw-repo folder.")
    with open(P, encoding="utf-8", newline="") as fh:
        s = fh.read()
    if MARK in s:
        print("opportunities.py: already patched"); return
    for old, new, n in EDITS:
        if s.count(old) != n:
            sys.exit("opportunities.py: expected %d match(es) of:\n  %s\nfound %d (file edited by hand?). No changes written."
                     % (n, old[:80], s.count(old)))
    for old, new, n in EDITS:
        s = s.replace(old, new)
    s = s.rstrip() + "\n\n" + MARK + "\n"
    with open(P, "w", encoding="utf-8", newline="") as fh:
        fh.write(s)
    print("opportunities.py: patched (KPI time-zone fix + no 'No signal yet' leads)")
    print("Test:  python test_opportunities.py   then   python run_pipeline.py --no-scrape --serve 8000")


if __name__ == "__main__":
    main()
