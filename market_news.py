"""
market_news.py - SUBSEAWATCH v2.9: "SUBSEA MARKET - MAJOR NEWS WORLDWIDE" on the NEWS FEED tab.

All companies, all regions (not only the five tracked competitors):
  * Google-News RSS, 12 market queries, last 7 days on every run
  * keeps headlines about subsea / offshore / deepwater / FPSO / tie-backs / umbilicals ...
  * drops share-price, job and opinion noise, and anything already in the competitor feed
  * category: FID/Project, Contract, M&A, Discovery/E&P, Vessel/Fleet, Technology, Cables & Power, Market
  * the same story from several outlets is merged (sources counted)
  * "major" score = outlets reporting it + FID/M&A + stated value + record/first + recency
Stored in data/market_news.json (120 days, max 400 stories).
"""
import hashlib, json, logging, os, re, time
from datetime import date
from urllib.parse import quote_plus

import config
import tech_intel as T

log = logging.getLogger("market")
DB = os.path.join(config.DATA_DIR, "market_news.json")
KEEP_DAYS, MAX_ITEMS, MARK = 120, 400, "<!--sw-market-->"
QUERIES = [
    'subsea contract', 'subsea tieback OR "subsea tie-back"', 'FPSO contract OR FPSO "final investment decision"',
    'offshore "final investment decision" OR "first oil"', 'deepwater discovery offshore',
    'umbilical OR riser OR flowline offshore', 'offshore oil gas acquisition OR merger subsea',
    'subsea vessel OR ROV OR pipelay', '"subsea cable" OR interconnector contract',
    'offshore "carbon storage" OR CCS subsea', 'subsea Brazil OR Guyana OR Norway OR Angola OR "Gulf of Mexico"',
    'subsea Australia OR Asia OR "Middle East" OR Mediterranean',
]
RELEVANT = ["subsea", "offshore", "deepwater", "deep-water", "fpso", "tieback", "tie-back", "umbilical", "riser",
            "flowline", "rov", "pipelay", "seabed", "ultra-deep", "interconnector", "fixed platform", "flng"]
NOISE = ["shares", "stock", "price target", "zacks", "motley", "nasdaq:", "nyse:", "dividend", "short interest",
         "hiring", "jobs", "salary", "opinion", "podcast", "webinar", "how to", "should you buy", "etf"]
CATS = [
    ("M&A", ["acquire", "acquisition", "merger", "takeover", "stake", "divest", "buys ", "sells "]),
    ("FID / Project", ["final investment decision", " fid", "sanction", "first oil", "first gas", "start-up", "startup",
                       "starts production", "plan for development", " pdo", "approves development"]),
    ("Contract", ["contract", "award", "wins", "secures", "order", "letter of intent", " loi", "frame agreement", "selected"]),
    ("Discovery / E&P", ["discovery", "discovers", "exploration", "licence", "license", "block", "appraisal", "spud"]),
    ("Vessel / Fleet", ["vessel", "rov", "fleet", "newbuild", "charter", "ship", "rig "]),
    ("Cables & Power", ["cable", "interconnector", "electrification", "power from shore"]),
    ("Technology", ["digital", " ai ", "autonomous", "all-electric", "robot", "technology", "launches", "innovation"]),
]
COMPANIES = {
    "TechnipFMC": ["technipfmc", "technip fmc"], "SLB / OneSubsea": ["onesubsea", "slb"],
    "Baker Hughes": ["baker hughes"], "Subsea7": ["subsea7", "subsea 7"], "Saipem": ["saipem"],
    "Aker Solutions": ["aker solutions"], "Oceaneering": ["oceaneering"], "McDermott": ["mcdermott"],
    "Helix": ["helix energy"], "DOF": ["dof "], "Allseas": ["allseas"], "Prysmian": ["prysmian"], "Nexans": ["nexans"],
    "NKT": ["nkt "], "Kongsberg": ["kongsberg"], "Wood": ["wood plc", "wood group"], "SBM Offshore": ["sbm offshore"],
    "MODEC": ["modec"], "Petrobras": ["petrobras"], "Equinor": ["equinor"], "ExxonMobil": ["exxonmobil", "exxon"],
    "Shell": ["shell"], "bp": ["bp "], "TotalEnergies": ["totalenergies"], "Chevron": ["chevron"], "Eni": ["eni "],
    "Woodside": ["woodside"], "Aramco": ["aramco"], "ConocoPhillips": ["conocophillips"], "Aker BP": ["aker bp"],
    "Var Energi": ["var energi", "vår energi"], "Harbour": ["harbour energy"], "Murphy": ["murphy oil"],
}
COMPETITORS = {"TechnipFMC", "SLB / OneSubsea", "Baker Hughes", "Subsea7", "Saipem"}


def _norm(t):
    t = re.sub(r"\s+-\s+[^-]+$", "", t or "")
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def _has(t, words):
    t = " " + t.lower() + " "
    return any(w in t for w in words)


def accept(title):
    return _has(title, RELEVANT) and not _has(title, NOISE)


def category(title):
    for name, words in CATS:
        if _has(title, words):
            return name
    return "Market / Outlook"


def companies(title):
    t = " " + title.lower() + " "
    return [n for n, al in COMPANIES.items() if any(a in t for a in al)]


def region(title):
    i = T.region_of(title)
    return T.REGIONS[i][0] if i is not None else "Global"


def score(it):
    t = it["title"].lower()
    s = (it.get("n_sources", 1) - 1) + (2 if it["cat"] in ("FID / Project", "M&A") else 0)
    s += 1 if re.search(r"\$|billion|\bbn\b|million|nok |usd", t) else 0
    s += 1 if re.search(r"record|largest|first|biggest|major", t) else 0
    s += 1 if T._days_ago(it["date"]) <= 2 else 0
    return s


def load():
    try:
        with open(DB, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


def save(items):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with open(DB, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=1)


def _tok(t):
    return {w for w in _norm(t).split() if len(w) > 3}


def _days(a, b):
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except Exception:
        return 999


def merge(existing, new, awards=()):
    seen_award = {_norm(a.get("scope") or a.get("project") or "") for a in awards} | {a.get("url") for a in awards if a.get("url")}
    pool, keys = [], set()
    for it in existing + new:
        k = _norm(it["title"])
        if k in keys or k in seen_award or it.get("url") in seen_award or T._days_ago(it["date"]) > KEEP_DAYS:
            continue
        keys.add(k)
        pool.append(it)
    kept = []
    for it in sorted(pool, key=lambda x: x["date"], reverse=True):
        tk = _tok(it["title"])
        for k in kept:
            kt = k["_t"]
            if _days(k["date"], it["date"]) <= 3 and len(tk & kt) >= 3 and len(tk & kt) / max(1, len(tk | kt)) >= 0.45:
                urls = {s["url"] for s in k["sources"]}
                for s in it.get("sources") or [{"url": it["url"], "source": it.get("source", "")}]:
                    if s["url"] not in urls:
                        k["sources"].append(s)
                k["cos"] = sorted(set(k["cos"]) | set(it.get("cos", [])))
                break
        else:
            it["sources"] = it.get("sources") or [{"url": it["url"], "source": it.get("source", "")}]
            it["_t"] = tk
            kept.append(it)
    for k in kept:
        k.pop("_t", None)
        k["n_sources"] = len(k["sources"])
    return kept[:MAX_ITEMS]


def scrape(days=7, delay=0.8):
    import requests
    ua = getattr(config, "USER_AGENT", "Mozilla/5.0 SubseaWatch")
    out, ok = [], 0
    for q in QUERIES:
        try:
            r = requests.get(T.RSS.format(q=quote_plus(q), d=days), timeout=20, headers={"User-Agent": ua})
            r.raise_for_status()
            rows = T.parse_rss(r.text)
            ok += 1
        except Exception as exc:
            log.warning("market feed failed (%s): %s", q, exc)
            continue
        for row in rows:
            if accept(row["title"]):
                row.update(id=hashlib.md5(_norm(row["title"]).encode()).hexdigest()[:12],
                           cat=category(row["title"]), cos=companies(row["title"]), region=region(row["title"]))
                out.append(row)
        time.sleep(delay)
    log.info("Market news: %d/%d feeds ok, %d relevant headlines", ok, len(QUERIES), len(out))
    return out


def _awards():
    try:
        with open(config.AWARDS_DB_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


def update(scrape_now=True):
    db = load()
    if scrape_now:
        try:
            db = merge(db, scrape(), _awards())
            save(db)
        except Exception as exc:
            log.warning("market news skipped: %s", exc)
    log.info("Market news store: %d stories", len(db))
    return db


def inject(html):
    if MARK in html:
        return html
    items = load()
    for it in items:
        it["score"] = score(it)
        it["comp"] = [c for c in it.get("cos", []) if c in COMPETITORS]
    data = json.dumps({"items": items}, ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("</head>", "<script>window.SW_MARKET=" + data + ";</script>\n</head>", 1)
    i = html.lower().rfind("</body>")
    return html[:i] + MARK + UI + "\n" + html[i:]


UI = r"""<style>
.swm{border:1px solid var(--line,#1d2a2f);margin-top:18px;padding:16px 18px;background:var(--panel,transparent)}
.swm h3{margin:0;font-size:13px;letter-spacing:2px;color:var(--text,#d7e0df)}.swm .sub{color:var(--text-faint,#6f8a91);font-size:11px;margin:4px 0 12px}
.swm .bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:10px}
.swm button,.swm select,.swm input{font:inherit;font-size:11px;background:transparent;color:var(--text-dim,#7c9290);border:1px solid var(--line,#1d2a2f);padding:5px 10px}
.swm button.on,.swm button:hover,.swm button:focus-visible,.swm select:focus-visible,.swm input:focus-visible{color:var(--teal,#2dd4bf);border-color:var(--teal,#2dd4bf);outline:none}
.swm input{flex:1;min-width:160px;color:var(--text,#d7e0df)}.swm label{font-size:10px;letter-spacing:1px;color:var(--text-faint,#6f8a91)}
.swm .it{display:grid;grid-template-columns:96px 1fr;gap:12px;padding:10px 0;border-top:1px solid var(--line,#1d2a2f)}
.swm .d{color:var(--text-faint,#6f8a91);font-size:12px}.swm a{color:var(--text,#d7e0df);text-decoration:none}.swm a:hover{color:var(--teal,#2dd4bf);text-decoration:underline}
.swm .m{color:var(--text-faint,#6f8a91);font-size:11px;margin-top:3px}.swm .cat{font-size:10px;letter-spacing:1px;border:1px solid var(--line,#1d2a2f);padding:1px 6px;margin-right:6px;color:var(--text-dim,#7c9290)}
.swm .co{font-size:10px;border:1px solid var(--line,#1d2a2f);padding:0 5px;margin-left:4px}.swm .top{border-left:3px solid var(--teal,#2dd4bf);padding:8px 12px;margin-bottom:12px}
.swm .top .it{grid-template-columns:96px 1fr;border-top:0;padding:4px 0}.swm .more{margin-top:10px}
/* v2.10 side-by-side layout */
.swm-cols{display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:18px;align-items:start}
.swm-cols>.card{margin:0}
.swm-cols .swm{margin:0;position:sticky;top:12px;max-height:calc(100vh - 24px);overflow-y:auto;scrollbar-width:thin;box-sizing:border-box}
.swm-cols .swm .it,.swm-cols .swm .top .it{grid-template-columns:1fr;gap:2px;padding:9px 0}
.swm-cols .swm .top .it{padding:5px 0}
.swm-cols .swm .d{font-size:11px}
.swm-cols .swm input{min-width:0;width:100%;flex:1 1 100%}
@media(max-width:1100px){.swm-cols{grid-template-columns:1fr}.swm-cols .swm{position:static;max-height:none;margin-top:18px}}
@media(max-width:600px){.swm .it{grid-template-columns:1fr;gap:2px}}
</style>
<script>
(function(){
const M=window.SW_MARKET||{items:[]};const fl=document.getElementById('feedList');
const host=fl?(fl.closest('.card')||fl.parentNode):null;const root=document.createElement('section');root.className='swm';root.id='swMarket';
if(host&&host.parentNode){const cols=document.createElement('div');cols.className='swm-cols';host.parentNode.insertBefore(cols,host);cols.appendChild(host);cols.appendChild(root);}else(document.querySelector('.wrap')||document.body).appendChild(root);
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ago=d=>Math.floor((new Date()-new Date(d+'T00:00:00Z'))/864e5);
const COL={"TechnipFMC":"#2dd4bf","SLB / OneSubsea":"#60a5fa","Baker Hughes":"#a78bfa","Subsea7":"#f59e0b","Saipem":"#f472b6"};
const items=(M.items||[]).slice().sort((a,b)=>b.date.localeCompare(a.date));
const cats=['All',...Array.from(new Set(items.map(i=>i.cat))).sort()];
const regs=Array.from(new Set(items.map(i=>i.region))).sort();
let cat='All',reg='',q='',limit=30;
const row=i=>'<div class="it"><div class="d">'+esc(i.date)+'</div><div><span class="cat">'+esc(i.cat)+'</span><a href="'+esc(i.url)+'" target="_blank" rel="noopener">'+esc(i.title)+'</a><div class="m">'+esc(i.source||'')+' · '+esc(i.region)+(i.n_sources>1?' · '+i.n_sources+' outlets':'')+(i.cos||[]).map(c=>'<span class="co" style="color:'+(COL[c]||'inherit')+'">'+esc(c)+'</span>').join('')+'</div></div></div>';
const top=items.filter(i=>ago(i.date)<=7).sort((a,b)=>b.score-a.score||b.date.localeCompare(a.date)).slice(0,5);
root.innerHTML='<h3>SUBSEA MARKET — MAJOR NEWS WORLDWIDE</h3><div class="sub">All companies and regions · FIDs, contracts, M&amp;A, discoveries, fleet, technology · auto-updated with the feed · '+items.length+' stories (120 days)</div>'+
 (top.length?'<div class="top"><div class="sub" style="margin:0 0 4px">TOP STORIES THIS WEEK</div>'+top.map(row).join('')+'</div>':'')+
 '<div class="bar" role="group" aria-label="Category">'+cats.map(c=>'<button type="button" data-c="'+esc(c)+'" class="'+(c==='All'?'on':'')+'">'+esc(c)+'</button>').join('')+'</div>'+
 '<div class="bar"><label for="swmReg">REGION</label><select id="swmReg"><option value="">All regions</option>'+regs.map(r=>'<option>'+esc(r)+'</option>').join('')+'</select>'+
 '<label for="swmQ">SEARCH</label><input id="swmQ" type="search" placeholder="Company, field, country…"></div>'+
 '<div class="sub" id="swmN" aria-live="polite"></div><div id="swmList"></div><button type="button" class="more" id="swmMore">Show more</button>';
const list=root.querySelector('#swmList'),more=root.querySelector('#swmMore'),cnt=root.querySelector('#swmN');
function draw(){const f=items.filter(i=>(cat==='All'||i.cat===cat)&&(!reg||i.region===reg)&&(!q||(i.title+' '+(i.cos||[]).join(' ')+' '+i.region).toLowerCase().includes(q)));
 list.innerHTML=f.length?f.slice(0,limit).map(row).join(''):'<div class="sub">No stories match.</div>';
 more.hidden=f.length<=limit;cnt.textContent='Showing '+Math.min(limit,f.length)+' of '+f.length;}
root.querySelectorAll('.bar button').forEach(b=>b.addEventListener('click',()=>{cat=b.dataset.c;limit=30;root.querySelectorAll('.bar button').forEach(x=>x.classList.toggle('on',x===b));draw();}));
root.querySelector('#swmReg').addEventListener('change',e=>{reg=e.target.value;limit=30;draw();});
root.querySelector('#swmQ').addEventListener('input',e=>{q=e.target.value.trim().toLowerCase();limit=30;draw();});
more.addEventListener('click',()=>{limit+=30;draw();});draw();
})();
</script>"""
