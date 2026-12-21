"""
autopilot.py - SUBSEAWATCH v2.21: updates the hand-kept data that CAN be updated safely, and shows what it did.

1. COMPANY FIGURES  (fully automatic)
   Reads TechnipFMC's own quarterly earnings 8-K (Item 2.02, Exhibit 99.1) from SEC EDGAR, extracts backlog, inbound orders,
   revenue, EBITDA margin and Subsea guidance with fixed patterns, checks them, and writes data/company_facts_auto.json.
   The news feed, HELP and the freshness check use the NEWER of your file and the automatic one.
   Never overwrites your company_facts.json. If anything looks wrong (parse fails, numbers move >40%) it changes nothing and logs why.
   Needs the repo variable SEC_CONTACT (your email): the SEC requires a contact in the User-Agent. Without it this step is skipped.

2. WATCH BANNER  (automatic evidence layer)
   Writes data/watch_auto.json: the newest headlines about each watched item (the Saipem7 merger by default; add "track": ["regex"]
   to an item for others). The news feed shows them under the banner with a flag when they are newer than the analyst text.
   The analyst text itself is never rewritten: it is a judgement and goes stale visibly, but readers always see the latest reports.

Everything is logged in data/autopilot_log.json. Nothing here raises into the build.   Python 3.8+.
"""
import html as _html
import json
import logging
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

import config

log = logging.getLogger("autopilot")
CIK = "0001681459"                                            # TechnipFMC plc (SEC EDGAR)
SUBS_URL = "https://data.sec.gov/submissions/CIK%s.json" % CIK
FACTS = "company_facts.json"
AUTO_FACTS = "company_facts_auto.json"
WATCH_AUTO = "watch_auto.json"
LOG = "autopilot_log.json"
MARK = "<!--sw-autopilot-->"
MERGER_PAT = r"saipem7|saipem.{0,50}subsea ?7|subsea ?7.{0,50}saipem"
MAX_MOVE = (0.6, 1.6)                                         # new backlog must be within 60%-160% of the previous figure


class ParseError(Exception):
    pass


# ------------------------------------------------------------------ small helpers
def _now():
    return datetime.now(timezone.utc)


def _dd(dd=None):
    return dd or config.DATA_DIR


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def _save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _day(s):
    return str(s or "")[:10]


def fetch(url, contact, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "SUBSEAWATCH internal dashboard %s" % contact, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ------------------------------------------------------------------ merged view (used by the news feed, HELP and freshness)
def merged_facts(dd=None):
    """company_facts.json, with the automatic TechnipFMC block used when it is newer than yours."""
    d = _dd(dd)
    facts = _load(os.path.join(d, FACTS), {})
    facts = facts if isinstance(facts, dict) else {}
    auto = _load(os.path.join(d, AUTO_FACTS), {})
    a, h = (auto.get("fti") if isinstance(auto, dict) else None), facts.get("fti")
    if isinstance(a, dict) and a.get("as_of") and (not isinstance(h, dict) or _day(a["as_of"]) > _day(h.get("as_of"))):
        facts = dict(facts)
        facts["fti"] = a
    return facts


# ------------------------------------------------------------------ 1. company figures from SEC EDGAR
def latest_results_filing(subs):
    """Newest 8-K that reports Item 2.02 (results of operations) - not the other 8-Ks, not the 10-Q."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    forms, items, dates, accs = rec.get("form") or [], rec.get("items") or [], rec.get("filingDate") or [], rec.get("accessionNumber") or []
    best = None
    for i in range(min(len(forms), len(items), len(dates), len(accs))):
        if forms[i] == "8-K" and "2.02" in [x.strip() for x in str(items[i]).split(",")]:
            if best is None or dates[i] > best["date"]:
                best = {"date": dates[i], "acc": accs[i], "primary": (rec.get("primaryDocument") or [""] * (i + 1))[i]}
    return best


def exhibit_name(index, primary=""):
    names = [str(x.get("name", "")) for x in (((index or {}).get("directory") or {}).get("item") or [])]
    htm = [n for n in names if n.lower().endswith((".htm", ".html"))]
    for n in htm:
        if re.search(r"ex-?99|xex99|ex991", n, re.I):
            return n
    rest = [n for n in htm if n != primary and not re.match(r"R\d+\.htm", n, re.I) and "index" not in n.lower()]
    return rest[0] if rest else None


def html_to_text(h):
    h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)</?(?:br|p|div|tr|td|th|li|table)[^>]*>", " ", h)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", _html.unescape(h).replace("\xa0", " ")).strip()


def _num(pattern, text):
    m = re.search(pattern, text)
    return float(m.group(1).replace(",", "")) if m else None


_Q = {"Mar": 1, "Jun": 2, "Sep": 3, "Dec": 4}
_QN = {"First": 1, "Second": 2, "Third": 3, "Fourth": 4}


def parse_results(text):
    """Extract the figures from the earnings release text. Raises ParseError if anything essential is missing."""
    t = re.sub(r"\s+", " ", text)
    q = re.search(r"Three Months Ended\s+([A-Z][a-z]{2})\.?\s+\d{1,2},?\s+(\d{4})", t)
    if q and q.group(1) in _Q:
        quarter, year = _Q[q.group(1)], int(q.group(2))
    else:
        q = re.search(r"(First|Second|Third|Fourth)[- ]Quarter\s+(\d{4})", t)
        if not q:
            raise ParseError("reporting period not found")
        quarter, year = _QN[q.group(1)], int(q.group(2))
    backlog = _num(r"\bBacklog\s+\$?\s*([\d,]{4,}(?:\.\d+)?)", t)
    inbound = _num(r"\bInbound orders\s+\$?\s*([\d,]{3,}(?:\.\d+)?)", t)
    revenue = _num(r"\bRevenue\s+\$?\s*([\d,]{3,}(?:\.\d+)?)", t)
    if backlog is None or inbound is None or revenue is None:
        raise ParseError("table rows not found (backlog=%s inbound=%s revenue=%s)" % (backlog, inbound, revenue))
    g = re.search(r"(Increased|Raised|Maintained|Reaffirmed|Lowered|Narrowed|Updated)\s+(?:[\w ]{0,30}?)Subsea revenue guidance\s+(?:to|of)\s+(?:a range of\s+)?"
                  r"\$([\d.]+)\s*[-\u2013\u2014]\s*\$?([\d.]+)\s*billion\s+for\s+(\d{4})", t)
    five = re.search(r"Anticipate Subsea inbound orders over the next (\w+) quarters to be at least \$([\d.]+) billion", t)
    return {"quarter": quarter, "year": year, "backlog_m": backlog, "inbound_m": inbound, "revenue_m": revenue,
            "subsea_inbound_b": _num(r"Subsea orders of \$([\d.]+) billion", t), "ebitda_margin": _num(r"Adjusted EBITDA margin\s+([\d.]+)\s*%", t),
            "guide": {"verb": g.group(1).lower(), "lo": g.group(2), "hi": g.group(3), "year": g.group(4)} if g else None,
            "five": {"quarters": five.group(1), "min_b": five.group(2)} if five else None}


def _b(m):
    return "$%.1fB" % (m / 1000.0)


def to_block(p, filing_date, source_url):
    label = "Q%d %d" % (p["quarter"], p["year"])
    sub = " (Subsea $%.1fB)" % p["subsea_inbound_b"] if p.get("subsea_inbound_b") else ""
    tiles = [["Total backlog, %s" % label, _b(p["backlog_m"])], ["Q%d inbound%s" % (p["quarter"], sub), _b(p["inbound_m"])]]
    g = p.get("guide")
    tiles.append(["%s Subsea revenue guide (%s)" % (g["year"], {"increased": "raised"}.get(g["verb"], g["verb"])), "$%s\u2013%sB" % (g["lo"], g["hi"])] if g
                 else ["Q%d revenue" % p["quarter"], _b(p["revenue_m"])])
    bits = []
    if p.get("five"):
        bits.append("Company expects at least $%sB of Subsea inbound over the next %s quarters." % (p["five"]["min_b"], p["five"]["quarters"]))
    if p.get("ebitda_margin"):
        bits.append("%s adjusted EBITDA margin %.1f%%." % (label, p["ebitda_margin"]))
    bits.append("Backlog shown is total company. Figures extracted automatically from TechnipFMC's earnings release (SEC Form 8-K, Exhibit 99.1).")
    return {"as_of": filing_date, "period": label, "source": source_url, "tiles": tiles, "note": " ".join(bits), "auto": True}


def sanity(p, prev, filing_date):
    """Return a reason string if the figures must not be used, else ''."""
    if not (1000 <= p["backlog_m"] <= 100000):
        return "backlog %.0f million is outside 1,000-100,000" % p["backlog_m"]
    if p["inbound_m"] <= 0 or p["revenue_m"] <= 0:
        return "inbound or revenue is not positive"
    if not (2000 <= p["year"] <= 2100):
        return "year %s not plausible" % p["year"]
    old = None
    try:
        old = float(str(((prev or {}).get("tiles") or [[0, ""]])[0][1]).replace("$", "").replace("B", "")) * 1000.0
    except Exception:
        pass
    if old and not (MAX_MOVE[0] <= p["backlog_m"] / old <= MAX_MOVE[1]):
        return "backlog moved from %.0f to %.0f million (more than the allowed %.0f%%-%.0f%% band)" % (old, p["backlog_m"], MAX_MOVE[0] * 100, MAX_MOVE[1] * 100)
    return ""


def update_company_facts(dd=None, contact="", get=None):
    """Returns {"status": updated|unchanged|skipped|rejected|error, "detail": str}. Never raises."""
    d = _dd(dd)
    if not contact and get is None:
        return {"status": "skipped", "detail": "SEC_CONTACT is not set (repo variable with your email; the SEC requires a contact)."}
    get = get or (lambda u: fetch(u, contact))
    try:
        prev = merged_facts(d).get("fti") or {}
        filing = latest_results_filing(json.loads(get(SUBS_URL)))
        if not filing:
            return {"status": "error", "detail": "no earnings 8-K (Item 2.02) found in the SEC filing list"}
        if _day(filing["date"]) <= _day(prev.get("as_of")):
            return {"status": "unchanged", "detail": "latest results filing %s is not newer than the figures (as of %s)" % (filing["date"], _day(prev.get("as_of")))}
        base = "https://www.sec.gov/Archives/edgar/data/%d/%s/" % (int(CIK), filing["acc"].replace("-", ""))
        name = exhibit_name(json.loads(get(base + "index.json")), filing.get("primary", ""))
        if not name:
            return {"status": "error", "detail": "no exhibit document found in filing %s" % filing["acc"]}
        parsed = parse_results(html_to_text(get(base + name)))
        why = sanity(parsed, prev, filing["date"])
        if why:
            return {"status": "rejected", "detail": "figures not used: " + why}
        _save(os.path.join(d, AUTO_FACTS), {"fti": to_block(parsed, filing["date"], base + name)})
        return {"status": "updated", "detail": "Q%d %d: backlog %s, filing %s" % (parsed["quarter"], parsed["year"], _b(parsed["backlog_m"]), filing["date"])}
    except ParseError as exc:
        return {"status": "error", "detail": "could not read the release: %s" % exc}
    except Exception as exc:
        return {"status": "error", "detail": "%s: %s" % (type(exc).__name__, exc)}


# ------------------------------------------------------------------ 2. watch banner evidence
def _tracks(w):
    pats = [p for p in (w.get("track") or []) if isinstance(p, str)]
    if not pats and "saipem7" in str(w.get("title", "")).lower().replace(" ", ""):
        pats = [MERGER_PAT]
    out = []
    for p in pats:
        try:
            out.append(re.compile(p, re.I))
        except re.error:
            pass
    return out


def watch_auto(watch, awards, news, today=None, window_days=45, per=3):
    today = today or _now().date()
    heads = [(str(a.get("date", ""))[:10], a.get("scope") or a.get("project") or "", a.get("url", ""), a.get("source", "")) for a in awards or []]
    heads += [(str(n.get("date", ""))[:10], n.get("title", ""), n.get("url", ""), n.get("source", "")) for n in news or []]
    out = []
    for w in watch or []:
        pats = _tracks(w) if isinstance(w, dict) else []
        if not pats:
            continue
        seen, hits = set(), []
        for d, t, u, s in sorted(heads, key=lambda x: x[0], reverse=True):
            try:
                age = (today - datetime.strptime(d, "%Y-%m-%d").date()).days
            except ValueError:
                continue
            if age <= window_days and t and t not in seen and any(p.search(t) for p in pats):
                seen.add(t)
                hits.append({"date": d, "title": t, "url": u, "source": s})
        since = _day(w.get("as_of"))
        out.append({"title": w.get("title", ""), "as_of": since, "newer": sum(1 for h in hits if h["date"] > since), "latest": hits[:per]})
    return out


def run(network=True, dd=None, contact=None, now=None, get=None):
    """Called by run_pipeline after the scrape. Never raises."""
    d, now = _dd(dd), now or _now()
    contact = os.environ.get("SEC_CONTACT", "").strip() if contact is None else contact
    res = {"run": now.strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        res["sec"] = update_company_facts(d, contact, get) if network else {"status": "skipped", "detail": "offline run"}
    except Exception as exc:
        res["sec"] = {"status": "error", "detail": str(exc)}
    try:
        w = _load(os.path.join(d, "watch_items.json"), [])
        wa = watch_auto(w if isinstance(w, list) else [], _load(os.path.join(d, "awards.json"), []), _load(os.path.join(d, "market_news.json"), []), now.date())
        _save(os.path.join(d, WATCH_AUTO), {"built": res["run"], "items": wa})
        res["watch"] = {"items": len(wa), "newer": sum(x["newer"] for x in wa)}
    except Exception as exc:
        res["watch"] = {"error": str(exc)}
    try:
        _save(os.path.join(d, LOG), res)
    except Exception:
        pass
    log.info("autopilot: SEC %s (%s); watch %s", res["sec"]["status"], res["sec"].get("detail", ""), res.get("watch"))
    return res


# ------------------------------------------------------------------ page injection (news feed)
def inject(html, dd=None):
    """Adds 'LATEST REPORTS (auto)' under each tracked watch banner. Idempotent. Never raises."""
    if MARK in html:
        return html
    try:
        data = _load(os.path.join(_dd(dd), WATCH_AUTO), {"items": []})
        payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", " ").replace("\u2029", " ")
    except Exception as exc:
        log.warning("autopilot inject skipped (%s)", exc)
        return html
    block = MARK + "<script>window.SW_AUTO=" + payload + ";</script><script>" + JS + "</script>"
    i = html.lower().rfind("</body>")
    return html[:i] + block + "\n" + html[i:] if i >= 0 else html + block


JS = r"""
(function(){
var A=window.SW_AUTO;if(!A||!A.items||!A.items.length)return;
var host=document.getElementById('swWatch');if(!host)return;
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]});}
function url(u){return /^https?:\/\//i.test(u||'')?esc(u):'#';}
function draw(){
 var els=[].slice.call(host.querySelectorAll('.alert'));
 A.items.forEach(function(w){
  els.forEach(function(el){
   if(el.textContent.indexOf(w.title)<0||el.querySelector('.sw-auto'))return;
   var flag=w.newer?'<div style="color:#f97316;font-weight:700;margin:4px 0">NEWER REPORTS since '+esc(w.as_of)+' ('+w.newer+') &mdash; the analyst text above may be out of date</div>':'';
   var list=w.latest&&w.latest.length?'<ul style="margin:4px 0 0;padding-left:18px">'+w.latest.map(function(h){return '<li><span style="opacity:.7">'+esc(h.date)+'</span> <a href="'+url(h.url)+'" target="_blank" rel="noopener">'+esc(h.title)+'</a>'+(h.source?' <span style="opacity:.7">'+esc(h.source)+'</span>':'')+'</li>';}).join('')+'</ul>':'<div style="opacity:.7">No reports in the last 45 days.</div>';
   var d=document.createElement('div');d.className='sw-auto';d.style.cssText='margin-top:8px;padding-top:6px;border-top:1px dashed rgba(255,255,255,.2);font-size:.92em';
   d.innerHTML='<b style="letter-spacing:1px">LATEST REPORTS</b> <span style="opacity:.7">auto-collected, not reviewed &middot; updated '+esc(String(A.built||'').slice(0,16).replace('T',' '))+' UTC</span>'+flag+list;
   el.appendChild(d);
  });
 });
}
draw();
})();
"""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    r = run(network="--offline" not in sys.argv)
    print(json.dumps(r, indent=1))
    sys.exit(0)
