"""
apply_v2_2.py - SUBSEAWATCH v2.2 patch (run once from the repo folder, AFTER v2.1):
    python apply_v2_2.py

Fix: GitHub Models replied HTTP 200 with body 'OK' instead of a chat completion.
 * Use the headers GitHub documents (Accept: application/vnd.github+json).
 * If the reply is still not JSON, automatically try the alternative GitHub Models
   endpoint (models.inference.ai.azure.com, model "gpt-4o-mini") before giving up.
 * Log which endpoint worked.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "# v2.2 patch applied"
EDITS = [
    # 1) documented Accept header
    ('''headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "Accept": "application/json"}''',
     '''headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "Accept": "application/vnd.github+json" if is_gh else "application/json"}
    # alternative endpoints to try when the primary one returns a non-JSON body
    alts = [(url, model)]
    if is_gh:
        alts.append(("https://models.inference.ai.azure.com/chat/completions",
                     model.split("/", 1)[-1]))'''),
    # 2) try each endpoint inside the retry loop
    ('''        for attempt in range(3):
            try:
                r = requests.post(url, timeout=90, headers=headers, json=body)''',
     '''        for attempt in range(3):
            try:
                url, model = alts[min(attempt, len(alts) - 1)]
                body["model"] = model
                r = requests.post(url, timeout=90, headers=headers, json=body)'''),
    ('''                res = _parse_json_reply(content).get("items", [])
                break''',
     '''                res = _parse_json_reply(content).get("items", [])
                if alts[0][0] != url:
                    log.info("AI: using alternative endpoint %s (%s)", url, model)
                    alts = [(url, model)]          # stick with the one that works
                break'''),
]

def main():
    p = os.path.join(HERE, "enrich.py")
    if not os.path.exists(p):
        sys.exit("enrich.py not found - run this from the repo folder (sw-repo).")
    s = open(p, encoding="utf-8").read()
    if MARK in s:
        print("enrich.py: v2.2 already applied"); return
    if "# v2.1 patch applied" not in s:
        sys.exit("Run apply_v2_1.py first.")
    for old, new in EDITS:
        if old not in s:
            sys.exit("enrich.py: expected text not found:\n  " + old[:80] + "\nNo changes written.")
        s = s.replace(old, new, 1)
    s = s.rstrip() + "\n" + MARK + "\n"
    open(p, "w", encoding="utf-8").write(s)
    print("enrich.py: patched (GitHub headers + alternative endpoint)")
    print('Next: git add -A ; git commit -m "v2.2 AI endpoint fix" ; git pull --rebase origin main ; git push')

if __name__ == "__main__":
    main()
