"""
tech_intel.py - SUBSEAWATCH v2.4: live data for the TECHNOLOGY and BID MATRIX tabs.

TECHNOLOGY tab
  * Scrapes Google-News RSS for each competitor x technology topic
    (Agentic AI, Digital Twins, Quantum, Autonomous Ops, Edge AI, Org Changes).
  * Keeps an item only if the headline names the competitor AND a topic keyword.
  * Stores everything in data/tech_signals.json (de-duplicated, pruned after 365 days).
  * Injects into pages/technology.html:
      - a LIVE SIGNALS panel (competitor x topic heat table, 90 days) at the top
      - the latest 5 signals at the start of each topic section (#agentic, #digital-twin ...)

BID MATRIX tab
  * Uses the award store (data/awards.json) - no extra scraping.
  * For each of the 5 regions: awards by competitor (last 12 months vs previous 12),
    FTI share, top operators, scope mix, latest awards with source links.
  * Panel follows the region tab the user clicks.

Your written analysis in pages/*.html is kept unchanged; live panels are added around it.
"""
import hashlib
import html
import json
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import config

log = logging.getLogger("tech")
TECH_DB = os.path.join(config.DATA_DIR, "tech_signals.json")
LOOKBACK_DAYS = 365
RSS = "https://news.google.com/rss/search?q={q}+when:{d}d&hl=en-US&gl=US&ceid=US:en"

COMPETITORS = {
    "FTI": ("TechnipFMC", ["technipfmc", "technip fmc"]),
    "SLB": ("SLB / OneSubsea", ["slb", "onesubsea", "schlumberger"]),
    "BH": ("Baker Hughes", ["baker hughes"]),
    "S7": ("Subsea7", ["subsea7", "subsea 7"]),
    "SAI": ("Saipem", ["saipem"]),
    "AKSO": ("Aker Solutions", ["aker solutions", "aker bp"]),
}
COLORS = {"FTI": "#2dd4bf", "SLB": "#60a5fa", "BH": "#a78bfa", "S7": "#f59e0b",
          "SAI": "#f472b6", "AKSO": "#34d399"}

# topic id = section id in technology.html
TOPICS = {
    "agentic": ("Agentic AI", '"AI" OR "artificial intelligence" OR "agentic" OR "generative AI"',
                ["ai ", "ai-", "a.i.", "artificial intelligence", "agentic", "generative", "machine learning",
                 "copilot", "llm", "chatgpt", "openai", "nvidia"]),
    "digital-twin": ("Digital Twins", '"digital twin" OR "digitalisation" OR "digitalization"',
                     ["digital twin", "digitali", "digital platform", "virtual model", "simulation"]),
    "quantum": ("Quantum", '"quantum"', ["quantum"]),
    "autonomous": ("Autonomous Ops", '"autonomous" OR "resident ROV" OR "robotic" OR "uncrewed" OR "remote operations"',
                   ["autonomous", "rov", "robot", "uncrewed", "unmanned", "remote operat", "drone", "auv", "usv"]),
    "edge-ai": ("Edge AI", '"edge" OR "all-electric" OR "sensor" OR "IoT"',
                ["edge", "all-electric", "electric subsea", "sensor", "iot", "monitoring", "data analytics"]),
    "org-change": ("Org Changes", '"restructuring" OR "reorganization" OR "appoints" OR "chief digital" OR "chief technology" OR "partnership"',
                   ["restructur", "reorgani", "appoint", "chief digital", "chief technology", "cto", "cdo",
                    "partnership", "joins", "names", "spin", "merger", "acquire", "collaborat", "venture"]),
}

REGIONS = [  # same order as the bid-matrix tabs
    ("Norway / North Sea", ["norway", "north sea", "uk", "united kingdom", "barents", "norwegian", "denmark", "netherlands"]),
    ("Brazil / Deepwater Americas", ["brazil", "guyana", "suriname", "americas", "argentina", "colombia", "trinidad"]),
    ("West Africa", ["west africa", "angola", "nigeria", "namibia", "ghana", "senegal", "ivory", "congo", "mauritania", "gabon", "equatorial"]),
    ("Gulf of Mexico", ["gulf of mexico", "gulf of america", "gom", "us gulf", "mexico", "u.s. gulf"]),
    ("Middle East and Asia Pacific", ["middle east", "saudi", "uae", "qatar", "oman", "asia", "australia", "india", "malaysia",
                                      "indonesia", "china", "egypt", "mediterranean", "cyprus", "israel", "mozambique",
                                      "east africa", "brunei", "vietnam", "thailand", "turkey", "black sea", "caspian", "apac"]),
]
CO_FULL = {"FTI": "TechnipFMC", "SLB": "SLB / OneSubsea", "BH": "Baker Hughes", "S7": "Subsea7", "SAI": "Saipem"}
E = html.escape


# ------------------------------------------------------------------ helpers
def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%d")


def _days_ago(iso_date):
    try:
        d = datetime.strptime(iso_date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return (_now() - d).days
    except Exception:
        return 9999


def _norm_title(t):
    t = re.sub(r"\s+-\s+[^-]+$", "", t or "")          # drop " - Publisher"
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def _has_any(text, words):
    t = " " + text.lower() + " "
    return any(w in t for w in words)


def parse_rss(xml_text):
    """Return list of {title,url,date,source} from a Google-News RSS document."""
    out = []
    root = ET.fromstring(xml_text)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        source = src_el.text.strip() if src_el is not None and src_el.text else ""
        try:
            dt = parsedate_to_datetime(it.findtext("pubDate") or "")
            date = _iso(dt)
        except Exception:
            date = _iso(_now())
        if title:
            out.append({"title": title, "url": link, "date": date, "source": source})
    return out


def accept(item, co, topic):
    """Keep only headlines that name the competitor and a topic keyword."""
    t = item["title"]
    return _has_any(t, COMPETITORS[co][1]) and _has_any(t, TOPICS[topic][2])


# ------------------------------------------------------------------ store
def load_db():
    if os.path.exists(TECH_DB):
        try:
            with open(TECH_DB, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception as exc:
            log.warning("tech_signals.json unreadable (%s) - starting empty", exc)
    return []


def save_db(items):
    os.makedirs(os.path.dirname(TECH_DB), exist_ok=True)
    with open(TECH_DB, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=1)


def merge(existing, new):
    seen = {}
    for it in existing + new:
        k = (it["co"], it["topic"], _norm_title(it["title"]))
        if k not in seen:
            seen[k] = it
    out = [it for it in seen.values() if _days_ago(it["date"]) <= LOOKBACK_DAYS]
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


# ------------------------------------------------------------------ scrape
def scrape(days=90, delay=0.8):
    import requests
    ua = getattr(config, "USER_AGENT", "Mozilla/5.0 SubseaWatch")
    found, ok, failed = [], 0, 0
    for co, (name, aliases) in COMPETITORS.items():
        for topic, (label, q, _kw) in TOPICS.items():
            query = '"%s" (%s)' % (aliases[0] if co != "SLB" else "OneSubsea OR SLB", q)
            url = RSS.format(q=quote_plus(query), d=days)
            try:
                r = requests.get(url, timeout=20, headers={"User-Agent": ua})
                r.raise_for_status()
                rows = parse_rss(r.text)
                ok += 1
            except Exception as exc:
                failed += 1
                log.warning("tech feed %s/%s failed: %s", co, topic, exc)
                continue
            for row in rows:
                if accept(row, co, topic):
                    row.update(co=co, topic=topic,
                               id=hashlib.md5((co + topic + _norm_title(row["title"])).encode()).hexdigest()[:12])
                    found.append(row)
            time.sleep(delay)
    log.info("Tech signals: %d feeds ok, %d failed, %d relevant headlines", ok, failed, len(found))
    return found


def update(scrape_now=True):
    db = load_db()
    if scrape_now:
        try:
            db = merge(db, scrape())
            save_db(db)
        except Exception as exc:
            log.warning("tech scrape skipped: %s", exc)
    log.info("Tech store: %d signals", len(db))
    return db


# ------------------------------------------------------------------ TECHNOLOGY page
CSS_T = """<style>
.swl{font:13px/1.5 ui-monospace,Consolas,monospace;color:#d7e3e6;background:#0b1316;border:1px solid #1d2a2f;
 border-left:3px solid #2dd4bf;margin:18px auto;padding:14px 18px;max-width:1200px;box-sizing:border-box}
.swl h4{margin:0 0 4px;font-size:11px;letter-spacing:2px;color:#2dd4bf}
.swl .m{color:#6f8a91;font-size:11px;margin-bottom:8px}
.swl table{width:100%;border-collapse:collapse;font-size:12px}
.swl th,.swl td{padding:5px 8px;border-bottom:1px solid #1d2a2f;text-align:left;vertical-align:top}
.swl th{color:#6f8a91;font-weight:400;font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.swl td.n,.swl th.n{text-align:center}
.swl a{color:#7dd3fc;text-decoration:none}.swl a:hover{text-decoration:underline}
.swl .co{font-weight:700;font-size:11px}.swl ul{margin:0;padding:0;list-style:none}
.swl li{padding:4px 0;border-bottom:1px dashed #1d2a2f}.swl li:last-child{border:0}
.swl .d{color:#6f8a91;font-size:11px;margin-right:6px}
.swl .x{overflow-x:auto}
</style>"""


def _heat(n, mx):
    a = 0 if not n else 0.15 + 0.6 * n / max(mx, 1)
    return "background:rgba(45,212,191,%.2f);color:%s" % (a, "#e6fffb" if n else "#3a4a50")


def tech_summary_panel(db, stamp):
    recent = [s for s in db if _days_ago(s["date"]) <= 90]
    cos = list(COMPETITORS)
    cnt = {(c, t): sum(1 for s in recent if s["co"] == c and s["topic"] == t) for c in cos for t in TOPICS}
    mx = max(cnt.values()) if cnt else 1
    head = "".join('<th class="n">%s</th>' % E(TOPICS[t][0]) for t in TOPICS)
    rows = ""
    for c in cos:
        tot = sum(cnt[(c, t)] for t in TOPICS)
        cells = "".join('<td class="n" style="%s">%d</td>' % (_heat(cnt[(c, t)], mx), cnt[(c, t)]) for t in TOPICS)
        rows += '<tr><td class="co" style="color:%s">%s</td>%s<td class="n">%d</td></tr>' % (
            COLORS[c], E(COMPETITORS[c][0]), cells, tot)
    return ('<div class="swl" id="sw-live-tech"><h4>LIVE TECHNOLOGY SIGNALS · LAST 90 DAYS</h4>'
            '<div class="m">Headlines naming each competitor and a technology topic · auto-updated %s · '
            '%d signals stored (12 months) · counts show news activity, not capability</div>'
            '<div class="x"><table><tr><th>Competitor</th>%s<th class="n">Total</th></tr>%s</table></div></div>'
            % (E(stamp), len(db), head, rows))


def tech_section_panel(db, topic, n=5):
    items = [s for s in db if s["topic"] == topic][:n]
    if not items:
        body = '<div class="m">No new headlines for this topic yet.</div>'
    else:
        body = "<ul>" + "".join(
            '<li><span class="d">%s</span><span class="co" style="color:%s">%s</span> · '
            '<a href="%s" target="_blank" rel="noopener">%s</a></li>'
            % (E(s["date"]), COLORS.get(s["co"], "#fff"), E(s["co"]), E(s["url"]), E(s["title"]))
            for s in items) + "</ul>"
    return '<div class="swl"><h4>LATEST %s SIGNALS</h4>%s</div>' % (E(TOPICS[topic][0].upper()), body)


def inject_technology(page_html, db, stamp):
    page_html = page_html.replace("</head>", CSS_T + "\n</head>", 1)
    first = re.search(r'<section class="section" id="[^"]+">', page_html)
    if first:
        page_html = page_html[:first.start()] + tech_summary_panel(db, stamp) + "\n" + page_html[first.start():]
    for topic in TOPICS:
        tag = '<section class="section" id="%s">' % topic
        if tag in page_html:
            page_html = page_html.replace(tag, tag + "\n" + tech_section_panel(db, topic), 1)
    return page_html


# ------------------------------------------------------------------ BID MATRIX page
def region_of(region_text):
    t = " " + (region_text or "").lower() + " "
    for i, (_name, words) in enumerate(REGIONS):
        if any(w in t for w in words):
            return i
    return None


def region_stats(items):
    awards = [a for a in items if a.get("kind", a.get("tag")) == "award"]
    out = []
    for i, (name, _w) in enumerate(REGIONS):
        reg = [a for a in awards if region_of(a.get("region")) == i]
        cur = [a for a in reg if _days_ago(a.get("date", "")) <= 365]
        prev = [a for a in reg if 365 < _days_ago(a.get("date", "")) <= 730]
        by = {c: sum(1 for a in cur if a.get("co") == c) for c in CO_FULL}
        byp = {c: sum(1 for a in prev if a.get("co") == c) for c in CO_FULL}
        ops, scopes = {}, {}
        for a in cur:
            if a.get("operator") not in (None, "", "—"):
                ops[a["operator"]] = ops.get(a["operator"], 0) + 1
            s = a.get("scope_type") or "Other"
            scopes[s] = scopes.get(s, 0) + 1
        out.append({
            "name": name, "n": len(cur), "n_prev": len(prev), "by": by, "by_prev": byp,
            "fti_share": round(100 * by["FTI"] / len(cur)) if cur else 0,
            "ops": sorted(ops.items(), key=lambda x: -x[1])[:5],
            "scopes": sorted(scopes.items(), key=lambda x: -x[1])[:5],
            "latest": [{"date": a.get("date", ""), "co": a.get("co", ""), "op": a.get("operator", ""),
                        "t": a.get("scope") or a.get("project", ""), "u": a.get("url", "")}
                       for a in sorted(cur, key=lambda x: x.get("date", ""), reverse=True)[:6]],
        })
    return out


BID_JS = r"""<script>
(function(){
const R=__SW_REGIONS__,CO=__SW_CO__,C=__SW_COLORS__,STAMP=__SW_STAMP__;
const root=document.getElementById('sw-live-bid');if(!root)return;
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function draw(i){const r=R[i]||R[0];const mx=Math.max(1,...Object.values(r.by));
 let bars=Object.keys(CO).sort((a,b)=>r.by[b]-r.by[a]).map(c=>{const d=r.by[c]-r.by_prev[c];
  return '<tr><td class="co" style="color:'+C[c]+'">'+esc(CO[c])+'</td><td><div style="height:8px;width:'+(r.by[c]/mx*100).toFixed(0)+'%;background:'+C[c]+'"></div></td><td class="n">'+r.by[c]+'</td><td class="n" style="color:'+(d>0?'#22c55e':d<0?'#ef4444':'#6f8a91')+'">'+(d>0?'+':'')+d+'</td></tr>'}).join('');
 const ops=r.ops.length?r.ops.map(o=>esc(o[0])+' ('+o[1]+')').join(' · '):'—';
 const sc=r.scopes.length?r.scopes.map(o=>esc(o[0])+' ('+o[1]+')').join(' · '):'—';
 const lat=r.latest.length?'<ul>'+r.latest.map(a=>'<li><span class="d">'+esc(a.date)+'</span><span class="co" style="color:'+(C[a.co]||'#fff')+'">'+esc(a.co)+'</span> · '+(a.u?'<a href="'+esc(a.u)+'" target="_blank" rel="noopener">'+esc(a.t)+'</a>':esc(a.t))+(a.op&&a.op!=='—'?' <span class="d">('+esc(a.op)+')</span>':'')+'</li>').join('')+'</ul>':'<div class="m">No awards tracked in this region in the last 12 months.</div>';
 root.innerHTML='<h4>LIVE REGIONAL DATA · '+esc(r.name.toUpperCase())+'</h4><div class="m">From the SUBSEAWATCH award feed · last 12 months vs previous 12 · updated '+esc(STAMP)+'</div>'+
 '<div class="g"><div><table><tr><th>Competitor</th><th>Awards (12m)</th><th class="n">#</th><th class="n">Δ</th></tr>'+bars+'</table></div>'+
 '<div><div class="k"><b>'+r.n+'</b> awards (prev. '+r.n_prev+')</div><div class="k"><b>'+r.fti_share+'%</b> FTI share</div>'+
 '<div class="m" style="margin-top:8px">TOP OPERATORS</div><div>'+ops+'</div><div class="m" style="margin-top:8px">SCOPE MIX</div><div>'+sc+'</div></div></div>'+
 '<div class="m" style="margin-top:10px">LATEST AWARDS</div>'+lat;}
let cur=0;draw(cur);
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('.tab[data-i]');if(b){cur=+b.dataset.i;draw(cur);}});
})();
</script>"""

CSS_B = CSS_T.replace("</style>", """
#sw-live-bid .g{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:18px}
#sw-live-bid .k{display:inline-block;margin-right:18px}#sw-live-bid .k b{font:700 20px Georgia,serif;color:#e6fffb}
@media(max-width:700px){#sw-live-bid .g{grid-template-columns:1fr}}
</style>""")


def inject_bid_matrix(page_html, items, stamp):
    stats = region_stats(items)
    js = (BID_JS.replace("__SW_REGIONS__", json.dumps(stats, ensure_ascii=False).replace("</", "<\\/"))
          .replace("__SW_CO__", json.dumps(CO_FULL))
          .replace("__SW_COLORS__", json.dumps(COLORS))
          .replace("__SW_STAMP__", json.dumps(stamp)))
    panel = '<div class="swl" id="sw-live-bid"></div>'
    anchor = '<div class="body" id="body"></div>'
    page_html = page_html.replace("</head>", CSS_B + "\n</head>", 1)
    if anchor in page_html:
        page_html = page_html.replace(anchor, anchor + "\n" + panel, 1)
    else:
        page_html = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + panel, page_html, count=1)
    return page_html.replace("</body>", js + "\n</body>", 1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    db = update(scrape_now=True)
    for s in db[:15]:
        print(s["date"], s["co"], s["topic"], s["title"][:90])
