"""
enrich.py — Phase A: smarter classification + story clustering.

Runs AFTER store.merge(), on the whole store, so old items are upgraded too.

Adds to every item:
  kind        award | merger | financial | corporate | noise
  confidence  0.0–1.0
  review      True when a human should check it
  value_usd_m numeric estimate (exact figure if found, else band midpoint, else None)
  scope_type  SURF | SPS | Umbilicals | Flexibles | EPCI | Services | Other
  sources     list of {url, source} merged from duplicate stories
  n_sources   len(sources)
  quarter     e.g. "2026-Q4"
  ai          True when the AI model classified it

AI step (optional, free in GitHub Actions):
  AI_CLASSIFY=1 and GITHUB_TOKEN set  -> GitHub Models (openai/gpt-4o-mini)
  AI_CLASSIFY=1 and OPENAI_API_KEY    -> OpenAI
  Results are cached in the item (ai=True) so each item is sent only once.
  If AI is off or fails, the rule engine result is kept.
"""
import json
import logging
import os
import re
from datetime import date, datetime

log = logging.getLogger("enrich")

# ---------------------------------------------------------------- rules
AWARD_VERBS = [
    "award", "awarded", "awards", "contract", "wins", "won", "secures", "secured",
    "selected", "order", "orders", "letter of intent", "loi", "frame agreement",
    "framework agreement", "call-off", "call off", "extension", "chosen", "picks",
    "hands", "lands", "bags", "scoops", "job", "deal", "work", "deploys", "supply", "to supply", "will supply",
    "feed", "epci", "iepci", "integrated", "agreement with",
]
MERGER_WORDS = ["merger", "acquire", "acquisition", "acquires", "takeover",
                "combination", "joint venture", " jv ", "divest", "stake in", "saipem7", "saipem 7"]
FIN_WORDS = ["quarter", "q1 ", "q2 ", "q3 ", "q4 ", "results", "earnings", "revenue",
             "backlog", "guidance", "dividend", "share buyback", "ebitda", "profit", "inbound"]
NOISE_WORDS = [
    "student", "students", "graduate", "internship", "scholarship", "training program",
    "engineering program", "workforce", "webinar", "exhibition", "booth",
    "award for", "wins award", "safety award", "prize", "recognition", "recognised",
    "recognized", "ranking", "best place to work", "sponsorship", "charity", "donat",
    "esg report", "sustainability report", "podcast", "interview", "opinion",
    "hiring", "layoff", "strike",
]
PEOPLE_WORDS = ["appoints", "appointed", "appointment", "names new", "ceo", "cfo",
                "succession", "transition", "board of directors", "steps down"]
SUBSEA_WORDS = ["subsea", "umbilical", "riser", "flowline", "surf", "tree", "manifold",
                "pipeline", "fpso", "offshore", "deepwater", "tieback", "tie-back",
                "flexible", "spool", "jumper", "compression", "boosting"]
SCOPE_MAP = [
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
BAND_MID = {"<$50M": 25, "$50–100M": 75, "$100–250M": 175, "$250–500M": 375,
            "$500M–1B": 750, "$1B+": 1250}
_VAL_RE = re.compile(
    r"(?:us)?\$\s?(\d+(?:[.,]\d+)?)\s*(billion|bn|b|million|mn|m)\b"
    r"|(\d+(?:[.,]\d+)?)\s*(billion|million)\s*(?:usd|dollars|\$)", re.I)


def _text(it):
    return f" {it.get('scope','')} {it.get('project','')} ".lower()


def _hits(text, words):
    return [w for w in words if w in text]


def parse_value_usd_m(text):
    m = _VAL_RE.search(text or "")
    if not m:
        return None
    num = float((m.group(1) or m.group(3)).replace(",", "."))
    unit = (m.group(2) or m.group(4)).lower()
    return round(num * 1000 if unit.startswith("b") else num, 1)


def scope_type(text):
    for name, words in SCOPE_MAP:
        if any(w in text for w in words):
            return name
    return "Other"


def quarter_of(d):
    try:
        dt = datetime.strptime(d[:10], "%Y-%m-%d")
        return f"{dt.year}-Q{(dt.month - 1) // 3 + 1}"
    except Exception:
        return "unknown"


def rule_classify(it):
    """Return (kind, confidence) using weighted keyword evidence."""
    t = _text(it)
    noise, award = _hits(t, NOISE_WORDS), _hits(t, AWARD_VERBS)
    merger, fin, subsea = _hits(t, MERGER_WORDS), _hits(t, FIN_WORDS), _hits(t, SUBSEA_WORDS)
    has_op = it.get("operator") not in (None, "", "—")

    if "conference call" in t or "earnings release" in t:
        return "financial", 0.85
    if noise and not (award and has_op):
        return "noise", min(0.9, 0.6 + 0.1 * len(noise))
    if _hits(t, PEOPLE_WORDS) and not award:
        return "corporate", 0.7
    if merger:
        return "merger", min(0.95, 0.65 + 0.1 * len(merger))
    if fin and not (award and has_op) and "conference call" not in t:
        return "financial", min(0.9, 0.6 + 0.1 * len(fin))
    if award:
        score = 0.45 + 0.1 * min(len(award), 2) + 0.15 * has_op + 0.1 * bool(subsea)
        score += 0.1 * (it.get("value") not in ("", "Undisclosed"))
        return "award", round(min(score, 0.95), 2)
    return "corporate", 0.5


# ---------------------------------------------------------------- AI step (v2.1: robust)
AI_PROMPT = (
    "You classify subsea oil & gas news for a competitor-intelligence dashboard. "
    "Competitors: SLB (OneSubsea), BH (Baker Hughes), S7 (Subsea7), SAI (Saipem), FTI (TechnipFMC). "
    "For each item return JSON with keys: id, kind (award|merger|financial|corporate|noise), "
    "operator (client oil company or '—'), region (short), scope_type "
    "(SURF|SPS|Umbilicals|Flexibles|EPCI|Services|Other), value_usd_m (number or null, only if stated "
    "and only the contractor's share), confidence (0-1). 'award' = a commercial contract/order/LOI won "
    "by the competitor. Prizes, people news, events, training and opinion are 'noise'. "
    "Always pick the closest scope_type; use Other only if nothing fits. "
    'Reply ONLY with raw JSON {"items":[...]} — no markdown, no code fences.'
)


def _ai_endpoint():
    if os.getenv("AI_CLASSIFY", "0") != "1":
        return None
    if os.getenv("OPENAI_API_KEY"):
        return ("https://api.openai.com/v1/chat/completions",
                os.getenv("OPENAI_API_KEY"), os.getenv("AI_MODEL", "gpt-4o-mini"), False)
    if os.getenv("GITHUB_TOKEN"):
        return ("https://models.github.ai/inference/chat/completions",
                os.getenv("GITHUB_TOKEN"), os.getenv("AI_MODEL", "openai/gpt-4o-mini"), True)
    return None


def _parse_json_reply(text):
    """Accept raw JSON, ```json fenced JSON, or JSON embedded in prose."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", t).strip()
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            return json.loads(m.group(0))
        raise ValueError(f"no JSON in reply: {t[:200]!r}")


def ai_classify(items, batch=15, max_items=None):
    ep = _ai_endpoint()
    if not ep:
        log.info("AI classification off (set AI_CLASSIFY=1 + GITHUB_TOKEN or OPENAI_API_KEY)")
        return 0
    import time
    import requests
    url, key, model, is_gh = ep
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
               "Accept": "application/vnd.github+json" if is_gh else "application/json"}
    # alternative endpoints to try when the primary one returns a non-JSON body
    alts = [(url, model)]
    if is_gh:
        alts.append(("https://models.inference.ai.azure.com/chat/completions",
                     model.split("/", 1)[-1]))
    if is_gh:
        headers["X-GitHub-Api-Version"] = "2022-11-28"
    todo = [it for it in items if not it.get("ai")]
    todo = todo[:(max_items or int(os.getenv("AI_MAX_ITEMS", "200")))]
    log.info("AI: %d items to classify with %s", len(todo), model)
    done, fails = 0, 0
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        payload = [{"id": j, "co": it.get("co"), "date": it.get("date"),
                    "headline": it.get("scope") or it.get("project")} for j, it in enumerate(chunk)]
        body = {"model": model, "temperature": 0,
                "messages": [{"role": "system", "content": AI_PROMPT},
                             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]}
        res = None
        for attempt in range(3):
            try:
                url, model = alts[min(attempt, len(alts) - 1)]
                body["model"] = model
                r = requests.post(url, timeout=90, headers=headers, json=body)
                if r.status_code == 429:
                    wait = int(r.headers.get("retry-after", "20"))
                    log.warning("AI rate-limited, waiting %ss", wait)
                    time.sleep(min(wait, 60))
                    continue
                if r.status_code >= 400:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
                try:
                    data = r.json()
                except Exception:
                    raise RuntimeError(f"non-JSON HTTP body (status {r.status_code}): {r.text[:300]!r}")
                content = data["choices"][0]["message"]["content"]
                res = _parse_json_reply(content).get("items", [])
                if alts[0][0] != url:
                    log.info("AI: using alternative endpoint %s (%s)", url, model)
                    alts = [(url, model)]          # stick with the one that works
                break
            except Exception as exc:
                log.warning("AI batch %d attempt %d failed: %s", i // batch + 1, attempt + 1, exc)
                time.sleep(3)
        if res is None:
            fails += 1
            if fails >= 2:
                log.warning("AI: 2 batches failed - stopping, keeping rule results for the rest")
                break
            continue
        for row in res:
            try:
                it = chunk[int(row["id"])]
            except Exception:
                continue
            if row.get("kind") in ("award", "merger", "financial", "corporate", "noise"):
                it["kind"] = row["kind"]
            if row.get("operator") and row["operator"] != "—" and it.get("operator") in ("", "—", None):
                it["operator"] = row["operator"]
            if row.get("scope_type") in ("SURF", "SPS", "Umbilicals", "Flexibles", "EPCI", "Services", "Other"):
                it["scope_type"] = row["scope_type"]
            if isinstance(row.get("value_usd_m"), (int, float)) and 0 < row["value_usd_m"] <= 5000:
                it["value_usd_m"] = float(row["value_usd_m"])
                it["value_stated"] = True
            try:
                it["confidence"] = round(max(it.get("confidence", 0), float(row.get("confidence", 0))), 2)
            except Exception:
                pass
            it["ai"] = True
            done += 1
        time.sleep(1)
    log.info("AI classified %d items", done)
    return done


# ---------------------------------------------------------------- clustering
_STOP = set("the a an of to for in on at by with and from its as is will new wins win awarded award "
            "contract contracts slb onesubsea baker hughes subsea7 saipem technipfmc - news".split())


def _tokens(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in _STOP and len(w) > 2}


def _days(a, b):
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except Exception:
        return 999


def cluster(items, threshold=0.5, window_days=14):
    """Merge items that report the same story (same competitor, similar words, close dates)."""
    items = sorted(items, key=lambda x: (x.get("date", ""), x.get("confidence", 0)), reverse=True)
    kept = []
    for it in items:
        tk = _tokens(it.get("project") or it.get("scope"))
        src = {"url": it.get("url", ""), "source": it.get("source", "")}
        for k in kept:
            if k["co"] != it["co"] or _days(k.get("date", ""), it.get("date", "")) > window_days:
                continue
            kt = k["_tk"]
            if tk and kt and len(tk & kt) / len(tk | kt) >= threshold:
                urls = {s["url"] for s in k["sources"]}
                for s in it.get("sources") or [src]:
                    if s.get("url") and s["url"] not in urls:
                        k["sources"].append(s)
                if k.get("operator") in ("", "—") and it.get("operator") not in ("", "—", None):
                    k["operator"] = it["operator"]
                if not k.get("value_usd_m") and it.get("value_usd_m"):
                    k["value_usd_m"], k["value"], k["band"] = it["value_usd_m"], it.get("value"), it.get("band")
                break
        else:
            it["sources"] = it.get("sources") or ([src] if src["url"] else [])
            it["_tk"] = tk
            kept.append(it)
    for k in kept:
        k.pop("_tk", None)
        k["n_sources"] = len(k["sources"])
        if k["n_sources"] >= 2:
            k["confidence"] = round(min(0.99, k.get("confidence", 0.5) + 0.05 * (k["n_sources"] - 1)), 2)
    log.info("Clustering: %d -> %d stories", len(items), len(kept))
    return kept


# ---------------------------------------------------------------- main entry
def enrich(items, use_ai=True):
    for it in items:
        t = _text(it)
        if not it.get("ai"):
            it["kind"], it["confidence"] = rule_classify(it)
            it["scope_type"] = scope_type(t)
            # prefer the classified band; stated figures above $5B are usually the
            # whole project/development value, not the contractor's scope
            v = parse_value_usd_m(t)
            band_v = BAND_MID.get(it.get("value"))
            it["value_usd_m"] = band_v if band_v else (v if v and v <= 5000 else None)
        it["quarter"] = quarter_of(it.get("date", ""))
    if use_ai:
        ai_classify(items)
    for it in items:
        # keep the dashboard's tag in sync with kind (template knows award|merger|financial)
        if it["kind"] in ("award", "merger", "financial"):
            it["tag"] = it["kind"]
        it["review"] = it["kind"] == "noise" or it.get("confidence", 0) < 0.6
    items = cluster(items)
    import news_extras
    items = news_extras.merge_same_story(items)   # v2.8
    items.sort(key=lambda x: x.get("date", ""), reverse=True)
    return items


def visible(items):
    """Items shown in the news feed (noise hidden)."""
    return [it for it in items if it.get("kind") != "noise"]


if __name__ == "__main__":
    import collections
    import config
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    data = json.load(open(config.AWARDS_DB_PATH, encoding="utf-8"))
    out = enrich(data)
    print(collections.Counter(i["kind"] for i in out))
    for i in [x for x in out if x["kind"] == "noise"][:10]:
        print("NOISE:", i["co"], i["scope"][:90])

# v2.1 patch applied
# v2.2 patch applied
