"""
apply_v2_1.py - SUBSEAWATCH v2.1 patch. Run once from the repo folder:
    python apply_v2_1.py

Fixes
 1. AI step: "AI batch failed (Expecting value: line 1 column 1)" - the model's reply was not
    plain JSON (e.g. wrapped in ```json fences) or the HTTP body was not JSON.
    -> tolerant JSON parsing, GitHub Models headers, retries + rate-limit wait, detailed error log.
 2. Scope mix: wider keyword lists so fewer awards fall into "Other".
 3. Analytics: value share labelled with how many awards actually disclose a value;
    period-over-period change hidden when the earlier period has too little data.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "# v2.1 patch applied"

NEW_SCOPE_MAP = '''SCOPE_MAP = [
    ("Umbilicals", ["umbilical"]),
    ("Flexibles", ["flexible pipe", "flexibles", "flexible riser", "flexible flowline"]),
    ("SPS", ["tree", "trees", "xmt", "manifold", "subsea production system", "production system",
             " sps", "wellhead", "control system", "controls", "boosting", "compression",
             "subsea system", "subsea systems", "subsea equipment", "subsea hardware",
             "onesubsea", "connector", "subsea processing", "multiphase pump"]),
    ("SURF", ["surf", "riser", "flowline", "pipeline", "pipelay", "pipe-lay", "spool", "jumper",
              "tieback", "tie-back", "installation", "transport and installation", "t&i",
              "lay vessel", "heavy lift", "subsea structures", "seven ", "castorone", "fds2",
              "subsea construction", "offshore construction"]),
    ("EPCI", ["epci", "iepci", "integrated", "fpso", "epc ", "engineering, procurement",
              "topsides", "platform", "fixed facilities", "jacket", "lng", "floating",
              "development", "greenfield", "brownfield", "hull"]),
    ("Services", ["service", "services", "intervention", "inspection", "maintenance", "decommission",
                  "imr", "life of field", "well ", "drilling", "survey", "vessel charter", "o&m"]),
]
'''

AI_BLOCK = '# ---------------------------------------------------------------- AI step (v2.1: robust)\nAI_PROMPT = (\n    "You classify subsea oil & gas news for a competitor-intelligence dashboard. "\n    "Competitors: SLB (OneSubsea), BH (Baker Hughes), S7 (Subsea7), SAI (Saipem), FTI (TechnipFMC). "\n    "For each item return JSON with keys: id, kind (award|merger|financial|corporate|noise), "\n    "operator (client oil company or \'—\'), region (short), scope_type "\n    "(SURF|SPS|Umbilicals|Flexibles|EPCI|Services|Other), value_usd_m (number or null, only if stated "\n    "and only the contractor\'s share), confidence (0-1). \'award\' = a commercial contract/order/LOI won "\n    "by the competitor. Prizes, people news, events, training and opinion are \'noise\'. "\n    "Always pick the closest scope_type; use Other only if nothing fits. "\n    \'Reply ONLY with raw JSON {"items":[...]} — no markdown, no code fences.\'\n)\n\n\ndef _ai_endpoint():\n    if os.getenv("AI_CLASSIFY", "0") != "1":\n        return None\n    if os.getenv("OPENAI_API_KEY"):\n        return ("https://api.openai.com/v1/chat/completions",\n                os.getenv("OPENAI_API_KEY"), os.getenv("AI_MODEL", "gpt-4o-mini"), False)\n    if os.getenv("GITHUB_TOKEN"):\n        return ("https://models.github.ai/inference/chat/completions",\n                os.getenv("GITHUB_TOKEN"), os.getenv("AI_MODEL", "openai/gpt-4o-mini"), True)\n    return None\n\n\ndef _parse_json_reply(text):\n    """Accept raw JSON, ```json fenced JSON, or JSON embedded in prose."""\n    t = (text or "").strip()\n    if t.startswith("```"):\n        t = re.sub(r"^```[a-zA-Z]*\\s*|\\s*```$", "", t).strip()\n    try:\n        return json.loads(t)\n    except Exception:\n        m = re.search(r"\\{.*\\}", t, re.S)\n        if m:\n            return json.loads(m.group(0))\n        raise ValueError(f"no JSON in reply: {t[:200]!r}")\n\n\ndef ai_classify(items, batch=15, max_items=None):\n    ep = _ai_endpoint()\n    if not ep:\n        log.info("AI classification off (set AI_CLASSIFY=1 + GITHUB_TOKEN or OPENAI_API_KEY)")\n        return 0\n    import time\n    import requests\n    url, key, model, is_gh = ep\n    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",\n               "Accept": "application/json"}\n    if is_gh:\n        headers["X-GitHub-Api-Version"] = "2022-11-28"\n    todo = [it for it in items if not it.get("ai")]\n    todo = todo[:(max_items or int(os.getenv("AI_MAX_ITEMS", "200")))]\n    log.info("AI: %d items to classify with %s", len(todo), model)\n    done, fails = 0, 0\n    for i in range(0, len(todo), batch):\n        chunk = todo[i:i + batch]\n        payload = [{"id": j, "co": it.get("co"), "date": it.get("date"),\n                    "headline": it.get("scope") or it.get("project")} for j, it in enumerate(chunk)]\n        body = {"model": model, "temperature": 0,\n                "messages": [{"role": "system", "content": AI_PROMPT},\n                             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]}\n        res = None\n        for attempt in range(3):\n            try:\n                r = requests.post(url, timeout=90, headers=headers, json=body)\n                if r.status_code == 429:\n                    wait = int(r.headers.get("retry-after", "20"))\n                    log.warning("AI rate-limited, waiting %ss", wait)\n                    time.sleep(min(wait, 60))\n                    continue\n                if r.status_code >= 400:\n                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")\n                try:\n                    data = r.json()\n                except Exception:\n                    raise RuntimeError(f"non-JSON HTTP body (status {r.status_code}): {r.text[:300]!r}")\n                content = data["choices"][0]["message"]["content"]\n                res = _parse_json_reply(content).get("items", [])\n                break\n            except Exception as exc:\n                log.warning("AI batch %d attempt %d failed: %s", i // batch + 1, attempt + 1, exc)\n                time.sleep(3)\n        if res is None:\n            fails += 1\n            if fails >= 2:\n                log.warning("AI: 2 batches failed - stopping, keeping rule results for the rest")\n                break\n            continue\n        for row in res:\n            try:\n                it = chunk[int(row["id"])]\n            except Exception:\n                continue\n            if row.get("kind") in ("award", "merger", "financial", "corporate", "noise"):\n                it["kind"] = row["kind"]\n            if row.get("operator") and row["operator"] != "—" and it.get("operator") in ("", "—", None):\n                it["operator"] = row["operator"]\n            if row.get("scope_type") in ("SURF", "SPS", "Umbilicals", "Flexibles", "EPCI", "Services", "Other"):\n                it["scope_type"] = row["scope_type"]\n            if isinstance(row.get("value_usd_m"), (int, float)) and 0 < row["value_usd_m"] <= 5000:\n                it["value_usd_m"] = float(row["value_usd_m"])\n                it["value_stated"] = True\n            try:\n                it["confidence"] = round(max(it.get("confidence", 0), float(row.get("confidence", 0))), 2)\n            except Exception:\n                pass\n            it["ai"] = True\n            done += 1\n        time.sleep(1)\n    log.info("AI classified %d items", done)\n    return done\n'

def patch_enrich(path):
    s = open(path, encoding="utf-8").read()
    if MARK in s:
        print("enrich.py: already patched"); return
    a = s.index("# ---------------------------------------------------------------- AI step")
    b = s.index("# ---------------------------------------------------------------- clustering")
    s = s[:a] + AI_BLOCK + "\n\n" + s[b:]
    s = re.sub(r"SCOPE_MAP = \[.*?\n\]\n", lambda m: NEW_SCOPE_MAP, s, count=1, flags=re.S)
    s = s.rstrip() + "\n\n" + MARK + "\n"
    open(path, "w", encoding="utf-8").write(s)
    print("enrich.py: patched (robust AI + wider scope keywords)")


ANALYTICS_EDITS = [
    ('const d=prev.length?Math.round((it.length-prev.length)/prev.length*100):null;',
     'const thin=prev.length<it.length*0.5;const d=(prev.length&&!thin)?Math.round((it.length-prev.length)/prev.length*100):null;'),
    ('d==null?"no prior period":',
     'd==null?(prev.length?"earlier period too thin to compare":"no prior period"):'),
    ('d:prev.length?n/tot*100-p/pt*100:null',
     'd:(prev.length>=it.length*0.5)?n/tot*100-p/pt*100:null'),
    ('Share of awards (count) and estimated value · Δ vs previous equal period</div>',
     'Share of awards (count) and estimated value · Δ vs previous equal period<span id="vnote"></span></div>'),
    ('$("c_share").innerHTML=s+"</table>";}',
     '$("c_share").innerHTML=s+"</table>";const nv=it.filter(i=>i.value_usd_m).length;'
     '$("vnote").innerHTML=` · <b style="color:#f97316">value share based on ${nv} of ${it.length} awards with a disclosed value</b>'
     ' · Δ hidden when the earlier period has &lt;50% as many items`;}'),
]


def patch_analytics(path):
    s = open(path, encoding="utf-8").read()
    if MARK in s:
        print("generate_analytics.py: already patched"); return
    for old, new in ANALYTICS_EDITS:
        if old not in s:
            sys.exit(f"generate_analytics.py: could not find expected text:\n  {old[:80]}\nNo changes written.")
        s = s.replace(old, new, 1)
    s = s.rstrip() + "\n\n" + MARK + "\n"
    open(path, "w", encoding="utf-8").write(s)
    print("generate_analytics.py: patched (value note + thin-period guard)")


if __name__ == "__main__":
    for f in ("enrich.py", "generate_analytics.py"):
        if not os.path.exists(os.path.join(HERE, f)):
            sys.exit(f"{f} not found - run this from the repo folder (sw-repo).")
    patch_enrich(os.path.join(HERE, "enrich.py"))
    patch_analytics(os.path.join(HERE, "generate_analytics.py"))
    print("\nDone. Next: git add -A ; git commit -m \"v2.1 fixes\" ; git pull --rebase origin main ; git push")
