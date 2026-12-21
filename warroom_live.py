"""
warroom_live.py - SUBSEAWATCH v2.18: live data for the WAR-ROOM tab.

Runs on every pipeline refresh (every 2 hours on GitHub) when pages/war-room.html is rendered. Adds:

  Bid Scorecard tab
    * LIVE - TOP 10 OPPORTUNITIES  (ranking from the OPPORTUNITIES tab, same score and sourcing flags)
      each row has "Score this": loads the best-matching tender preset and pre-fills the saved-case name
  Fleet & Basin Intel tab
    * merger watch banner          (data/watch_items.json, flagged STALE after 30 days)
    * baseline notice              (how old the written intel is - flagged STALE after 90 days)
    * LIVE panel for each basin    (Brazil, Guyana / Suriname, North Sea / NCS, West Africa & Med):
        tracked awards by competitor (12 months), latest awards, latest market news, open opportunities
  Header
    * "Verified" wording and the baseline pill now show the baseline date and the live refresh time
    * optional text overrides for the basin cards from data/warroom_meta.json (so you edit JSON, not HTML)

What does NOT update by itself: the analyst baseline - written basin summaries, the bottleneck heatmap,
criterion weights and scores, and the Red-Team playbook. That is judgement; the page says so and shows its age.
Your file pages/war-room.html is never modified. Python 3.8+.
"""
import json
import os
import re
from datetime import date, datetime

import config

META = os.path.join(config.DATA_DIR, "warroom_meta.json")
WATCH = os.path.join(config.DATA_DIR, "watch_items.json")
MARKET = os.path.join(config.DATA_DIR, "market_news.json")
MARK = "<!--sw-warroom-live-->"
BASINS = ["Brazil", "Guyana / Suriname", "North Sea / NCS", "West Africa & Med"]
CODES = ["FTI", "SLB", "BH", "S7", "SAI"]
BASELINE_STALE_DAYS, WATCH_STALE_DAYS = 90, 30
DEFAULT_META = {"baseline_date": "2026-12-01", "basin_overrides": {}}
_OVERRIDE_KEYS = ("title", "summary", "watchpoint", "winnerText", "winner")

_BASIN_RULES = [
    ("Guyana / Suriname", ("guyana", "suriname", "stabroek")),
    ("Brazil", ("brazil", "brasil", "petrobras", "pre-salt", "búzios", "buzios", "sergipe")),
    ("North Sea / NCS", ("norway", "norwegian", "north sea", "ncs", "denmark", "aker bp", "vår energi", "var energi")),
    ("West Africa & Med", ("west africa", "angola", "nigeria", "namibia", "ghana", "senegal", "mauritania", "gabon", "congo",
                           "ivory", "côte", "cote d", "cyprus", "egypt", "mediterranean", "israel", "greece", "libya", "algeria")),
]
_REGION_BASIN = {"NOR": "North Sea / NCS", "WAF": "West Africa & Med"}


# ------------------------------------------------------------------ small helpers
def _today():
    return date.today()


def _days(d, today=None):
    try:
        return ((today or _today()) - date.fromisoformat(str(d)[:10])).days
    except Exception:
        return None


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def basin_of(*texts):
    """Map free text (country, region, headline ...) to one of the four basins, or ''."""
    for t in texts:
        low = " " + str(t or "").lower() + " "
        if not low.strip():
            continue
        for name, words in _BASIN_RULES:
            if any(w in low for w in words) or (name == "North Sea / NCS" and re.search(r"\buk\b|\bu\.k\.", low)):
                return name
    return ""


def suggest_preset(o):
    """Best-matching tender preset id for a project. A suggestion only - the user can pick another."""
    t = " ".join(str(o.get(k) or "") for k in ("project", "scope", "stage_detail", "next_milestone")).lower()
    op = (o.get("operator") or "").lower()
    if any(w in t for w in ("paleogene", "20k", "20,000 psi", "hpht")):
        return "hpht_20k"
    if "petrobras" in op or (o.get("country") or "").strip().lower() == "brazil":
        return "noc_split"
    if any(w in t for w in ("trunkline", "gas gathering", "gas export", "export line", "export pipeline", "sealine")):
        return "trunkline"
    t2 = re.sub(r"existing\s+(?:\w+\s+){0,2}fpso", " ", t)
    fp = t2.count("fpso")
    tb = len(re.findall(r"tie-?backs?|tied back", t2))
    if tb > 2 * fp:
        return "tieback"
    if fp:
        return "fpso"
    return {"NOR": "tieback", "GoM": "tieback", "BRZ": "noc_split", "WAF": "fpso"}.get(o.get("region"), "tieback")


# ------------------------------------------------------------------ pieces of the payload
def _opp_rows(opps):
    out = []
    for o in opps:
        p = o.get("priority") or {}
        if not p.get("eligible") or p.get("rank") is None:
            continue
        sq = o.get("srcq") or {}
        if (o.get("country") or "").strip():
            basin = basin_of(o.get("country"))              # a stated country decides (Bay du Nord is Canada, not NCS)
        else:
            basin = basin_of(o.get("project")) or _REGION_BASIN.get(o.get("region"), "")
        out.append({"id": o.get("id"), "rank": p["rank"], "project": o.get("project", ""), "operator": o.get("operator") or "",
                    "country": o.get("country") or "", "region": o.get("region") or "", "stage": o.get("stage") or "",
                    "score": p.get("score"), "why": p.get("why", ""), "next_milestone": o.get("next_milestone") or "",
                    "next_date": o.get("next_date") or "", "first_oil": o.get("first_oil") or "", "rival": p.get("rival"),
                    "src": sq.get("level", "OK"), "src_reasons": sq.get("reasons", []), "preset": suggest_preset(o),
                    "basin": basin, "status": o.get("tfmc_status") or ""})
    out.sort(key=lambda r: r["rank"])
    return out


def _award_basin(a):
    """Region field first. Only a blank or 'Global' region falls back to the headline (never to an operator name)."""
    r = str(a.get("region") or "").strip()
    if r and r.lower() != "global":
        return basin_of(r)
    return basin_of(a.get("scope"), a.get("project"))


def _award_panels(items, today=None):
    res = dict((b, {"counts": dict((c, 0) for c in CODES), "latest": []}) for b in BASINS)
    for a in items or []:
        if (a.get("kind") or a.get("tag")) != "award":
            continue
        b = _award_basin(a)
        if not b:
            continue
        age = _days(a.get("date"), today)
        if age is not None and age <= 365 and a.get("co") in CODES:
            res[b]["counts"][a["co"]] += 1
        res[b]["latest"].append({"date": a.get("date", ""), "co": a.get("co", ""), "text": (a.get("scope") or a.get("project") or "")[:150],
                                 "operator": a.get("operator") or "", "url": a.get("url", "")})
    for b in res:
        res[b]["latest"].sort(key=lambda x: x["date"], reverse=True)
        res[b]["latest"] = res[b]["latest"][:3]
    return res


def _news_panels(news, today=None, per=3, max_age=60):
    res = dict((b, []) for b in BASINS)
    for n in sorted(news or [], key=lambda x: x.get("date", ""), reverse=True):
        age = _days(n.get("date"), today)
        b = basin_of(n.get("title"))
        if b and (age is None or age <= max_age) and len(res[b]) < per:
            res[b].append({"date": n.get("date", ""), "title": n.get("title", ""), "url": n.get("url", ""),
                           "source": n.get("source", ""), "cat": n.get("cat", "")})
    return res


def build(items=None, stamp=None, opps=None, today=None, meta=None, watch=None, news=None):
    today = today or _today()
    meta = dict(DEFAULT_META, **(meta if meta is not None else _load(META, {})))
    watch = watch if watch is not None else _load(WATCH, [])
    news = news if news is not None else _load(MARKET, [])
    if opps is None:
        import opportunities
        opps = opportunities.build(items)["opps"]
        if opps and "priority" not in opps[0]:
            raise RuntimeError("opportunities.py is older than v2.16 (no priority score) - apply v2.16 first")
    rows = _opp_rows(opps)
    base_age = _days(meta.get("baseline_date"), today)
    ov = dict((b, dict((k, v) for k, v in (vals or {}).items() if k in _OVERRIDE_KEYS and isinstance(v, str)))
              for b, vals in (meta.get("basin_overrides") or {}).items() if b in BASINS)
    wl = []
    for w in watch:
        age = _days(w.get("as_of"), today)
        wl.append({"title": w.get("title", ""), "text": w.get("text", ""), "as_of": w.get("as_of", ""), "source": w.get("source", ""),
                   "severity": w.get("severity", ""), "stale": age is None or age > WATCH_STALE_DAYS})
    awards, nws = _award_panels(items, today), _news_panels(news, today)
    open_total = len([o for o in opps if o.get("stage") != "Execution"])
    return {"generated": stamp or datetime.now().strftime("%Y-%m-%d %H:%M"), "today": today.isoformat(),
            "baseline_date": meta.get("baseline_date", ""), "baseline_age": base_age,
            "baseline_stale": base_age is None or base_age > BASELINE_STALE_DAYS, "overrides": ov, "watch": wl,
            "opps": rows, "n_open": open_total,
            "wins": [o.get("project", "") for o in opps if o.get("tfmc_status") == "Won"],
            "pipeline_checked": max([str(o.get("as_of") or "") for o in opps] or [""]),
            "basins": [{"name": b, "counts": awards[b]["counts"], "latest": awards[b]["latest"], "news": nws[b]} for b in BASINS]}


def _labels(html, p):
    base = datetime.strptime(p["baseline_date"][:10], "%Y-%m-%d").strftime("%b %Y").upper() if _days(p["baseline_date"]) is not None else "BASELINE"
    age = " (%d DAYS OLD)" % p["baseline_age"] if p["baseline_stale"] and p["baseline_age"] is not None else ""
    html = html.replace("DEC 2026 INTEL BASELINE", "%s BASELINE%s · LIVE PANELS %s" % (base, age, p["generated"]), 1)
    return html.replace("Filter Deepwater Basin (Verified Dec 2026 Intelligence)",
                        "Filter Deepwater Basin (analyst baseline %s · LIVE panels update automatically)" % base.title(), 1)


def _js_json(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", " ").replace("\u2029", " ")


def inject(html, items=None, stamp=None, opps=None, today=None, meta=None, watch=None, news=None):
    """Add the live panels to the War-Room page. Idempotent."""
    if MARK in html:
        return html
    p = build(items, stamp, opps, today, meta, watch, news)
    html = _labels(html, p)
    block = MARK + CSS + "<script>window.SW_WR=" + _js_json(p) + ";</script>\n<script>" + JS + "</script>"
    i = html.lower().rfind("</body>")
    return html[:i] + block + "\n" + html[i:] if i >= 0 else html + block


CSS = """<style>
#swTop10,.swl-intel{margin-bottom:16px}
.swl-note{font-size:.76rem;color:var(--text-muted);margin:6px 0}
.swl-pill{display:inline-block;font-size:.66rem;font-weight:700;text-transform:uppercase;padding:2px 6px;border-radius:4px;border:1px solid var(--border-strong);color:var(--text-muted)}
.swl-pill.ok{color:var(--win);border-color:var(--win)}.swl-pill.caution{color:var(--warn);border-color:var(--warn)}.swl-pill.weak{color:var(--alert);border-color:var(--alert)}
.swl-bar{height:6px;background:var(--border-subtle);border-radius:3px;min-width:70px;margin-bottom:3px}.swl-bar i{display:block;height:6px;background:var(--b1);border-radius:3px}
.swl-banner{border:1px solid var(--warn);background:var(--warn-dim);border-radius:var(--radius-md);padding:10px 12px;margin:8px 0;font-size:.78rem;color:var(--text-secondary)}
.swl-banner.high{border-color:var(--alert);background:var(--alert-dim)}.swl-banner.ok{border-color:var(--b1);background:var(--b1-dim)}
.swl-banner b{color:var(--text-primary)}.swl-stale{color:var(--alert);font-weight:700;margin-left:6px}
.swl-live{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin:12px 0}
.swl-basin{background:var(--bg-panel);border:1px solid var(--border-subtle);border-left:3px solid var(--b1);border-radius:var(--radius-md);padding:12px;font-size:.76rem;color:var(--text-secondary)}
.swl-basin h4{margin:0 0 6px;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:var(--b1)}
.swl-basin h5{margin:10px 0 4px;font-size:.66rem;letter-spacing:.08em;text-transform:uppercase;color:var(--text-muted)}
.swl-basin ul{margin:0;padding-left:16px}.swl-basin li{margin:3px 0}.swl-basin a,#swTop10 a,.swl-banner a{color:var(--b1)}
.swl-co{display:inline-block;margin:0 8px 3px 0;white-space:nowrap}.swl-co i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:4px}
.swl-mut{color:var(--text-muted)}.swl-go{padding:3px 8px;font-size:.68rem;white-space:nowrap}
#swTop10 td,#swTop10 th{vertical-align:top}
</style>"""

JS = r"""
(function(){
const W=window.SW_WR;
if(!W||typeof state==='undefined'||typeof SCENARIOS==='undefined'){return;}
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const url=u=>/^https?:\/\//i.test(u||'')?esc(u):'#';
const CO={FTI:['TechnipFMC','#2dd4bf'],SLB:['SLB / OneSubsea','#60a5fa'],BH:['Baker Hughes','#a78bfa'],S7:['Subsea7','#f59e0b'],SAI:['Saipem','#f472b6']};
const pill=l=>'<span class="swl-pill '+(l==='Weak'?'weak':l==='Caution'?'caution':'ok')+'">'+esc(l)+'</span>';
const scn=id=>SCENARIOS.find(s=>s.id===id)||SCENARIOS[0];
let scoring=null;

/* optional text overrides for the basin cards (data/warroom_meta.json) - applied before the page first renders */
if(W.overrides&&typeof BASIN_INTEL!=='undefined'){BASIN_INTEL.forEach(b=>{const o=W.overrides[b.basin];if(o)Object.keys(o).forEach(k=>{b[k]=o[k];});});}

/* ---------------- Bid Scorecard: live top 10 ---------------- */
const sc=$('tab-scorecard');
if(sc){const host=document.createElement('section');host.className='panel';host.id='swTop10';sc.insertBefore(host,sc.firstChild);
 host.addEventListener('click',e=>{const b=e.target.closest('[data-score]');if(b)scoreThis(b.dataset.score);const c=e.target.closest('[data-clear]');if(c){scoring=null;renderTop10();}});}
function scoreThis(id){
 const o=W.opps.find(x=>x.id===id);if(!o)return;const s=scn(o.preset);
 const btn=[].slice.call(document.querySelectorAll('#presetGrid .preset-pill')).find(b=>b.textContent===s.name);
 if(btn)btn.click();
 const n=$('saveCaseName');if(n)n.value=o.project+' - '+s.name.split(' (')[0];
 scoring={project:o.project,operator:o.operator,country:o.country,preset:s.name};renderTop10();
 const h=$('swTop10');if(h&&h.scrollIntoView)h.scrollIntoView({behavior:'smooth',block:'start'});
}
function renderTop10(){
 const host=$('swTop10');if(!host)return;const rows=W.opps.slice(0,10);
 const head='<div class="panel-header"><div><h2 class="panel-title">LIVE &middot; Top 10 Opportunities</h2><div class="panel-subtitle">Ranked 0-100 from the OPPORTUNITIES tab (timing, scope fit, size, openness, evidence) &middot; updated '+esc(W.generated)+' &middot; pipeline last checked '+esc(W.pipeline_checked||'?')+' &middot; '+W.n_open+' open projects &middot; <a href="opportunities.html">full list and scoring</a> &middot; a ranking aid, not a win probability</div></div></div>';
 const ban=scoring?'<div class="swl-banner ok" role="status"><b>Scoring for:</b> '+esc(scoring.project)+(scoring.operator?' &middot; '+esc(scoring.operator):'')+(scoring.country?' &middot; '+esc(scoring.country):'')+' &mdash; preset <b>'+esc(scoring.preset)+'</b> loaded as a starting point. Adjust the weights and scores for this tender. <button type="button" class="btn swl-go" data-clear="1">Clear</button></div>':'';
 const tbl=rows.length?'<div class="data-table-wrap"><table><thead><tr><th>#</th><th>Project</th><th>Stage</th><th>Score</th><th>Why it ranks here</th><th>Next decision</th><th>Strongest rival</th><th>Sourcing</th><th>Tender preset</th><th></th></tr></thead><tbody>'+
  rows.map((o,i)=>'<tr><td>'+(i+1)+'</td><td><b style="color:var(--text-primary)">'+esc(o.project)+'</b><div class="swl-mut">'+esc(o.operator||'&mdash;')+' &middot; '+esc(o.country)+'</div></td><td>'+esc(o.stage)+'</td><td><div class="swl-bar"><i style="width:'+Math.max(0,Math.min(100,o.score))+'%"></i></div><b>'+Math.round(o.score)+'</b></td><td class="swl-mut">'+esc(o.why)+'</td><td>'+esc(o.next_milestone||'&mdash;')+(o.next_date?' <span class="swl-mut">('+esc(o.next_date)+')</span>':'')+'</td><td>'+(o.rival?esc(o.rival.company)+' <span class="swl-mut">'+esc(o.rival.level)+'</span>':'<span class="swl-mut">none recorded</span>')+'</td><td><span title="'+esc((o.src_reasons||[]).join('; '))+'">'+pill(o.src)+'</span></td><td class="swl-mut">'+esc(scn(o.preset).name)+'</td><td><button type="button" class="btn swl-go" data-score="'+esc(o.id)+'">Score this &rarr;</button></td></tr>').join('')+'</tbody></table></div>'
  :'<div class="swl-note">No ranked opportunities yet. Check data/opportunities.csv.</div>';
 const wins=W.wins&&W.wins.length?'<div class="swl-note">TechnipFMC wins already recorded (not ranked): '+W.wins.map(esc).join(', ')+'</div>':'';
 host.innerHTML=head+ban+tbl+wins;
}
renderTop10();

/* ---------------- Fleet & Basin Intel: live panels ---------------- */
const intel=$('tab-intel');
if(intel){
 const eyebrow=intel.querySelector('.section-eyebrow');
 const top=document.createElement('div');top.className='swl-intel';top.id='swIntelTop';
 if(eyebrow&&eyebrow.parentNode)eyebrow.parentNode.insertBefore(top,eyebrow);else intel.insertBefore(top,intel.firstChild);
 const merger=(W.watch||[]).map(w=>'<div class="swl-banner'+(w.severity==='high'?' high':'')+'" role="status"><b>LIVE &middot; '+esc(w.title)+' &mdash;</b> '+esc(w.text)+' <span class="swl-mut">(as of '+esc(w.as_of)+(w.source?', <a href="'+url(w.source)+'" target="_blank" rel="noopener">source</a>':'')+')</span>'+(w.stale?'<span class="swl-stale">STALE &mdash; review data/watch_items.json</span>':'')+'</div>').join('');
 const age=W.baseline_age;
 const base='<div class="swl-banner'+(W.baseline_stale?' high':' ok')+'" role="status"><b>Baseline:</b> the written basin summaries, the bottleneck heatmap, the scores and the playbook are the analyst baseline dated <b>'+esc(W.baseline_date||'unknown')+'</b>'+(age!=null?' ('+age+' days old)':'')+'. Panels marked LIVE update automatically with every dashboard refresh.'+(W.baseline_stale?'<span class="swl-stale">STALE &mdash; re-check, then update baseline_date in data/warroom_meta.json</span>':'')+'</div>';
 top.innerHTML=merger+base;
 const grid=$('basinCardsGrid');const live=document.createElement('div');live.id='swLiveBasin';
 if(grid&&grid.parentNode)grid.parentNode.insertBefore(live,grid.nextSibling);
 live.addEventListener('click',e=>{const b=e.target.closest('[data-score]');if(b){const t=document.querySelector('.tab-btn[data-tab="tab-scorecard"]');if(t)t.click();scoreThis(b.dataset.score);}});
}
function renderLive(){
 const live=$('swLiveBasin');if(!live)return;
 const sel=state.activeBasin&&state.activeBasin!=='All'?W.basins.filter(b=>b.name===state.activeBasin):W.basins;
 live.innerHTML='<div class="swl-live">'+sel.map(b=>{
  const mx=Math.max.apply(null,Object.keys(b.counts).map(k=>b.counts[k]).concat([0]));
  const total=Object.keys(b.counts).reduce((a,k)=>a+b.counts[k],0);
  const counts=Object.keys(CO).map(k=>'<span class="swl-co"><i style="background:'+CO[k][1]+'"></i>'+esc(CO[k][0])+' <b style="color:var(--text-primary)">'+b.counts[k]+'</b></span>').join('');
  const aw=b.latest.length?'<ul>'+b.latest.map(a=>'<li><span class="swl-mut">'+esc(a.date)+'</span> <b style="color:'+(CO[a.co]?CO[a.co][1]:'inherit')+'">'+esc(CO[a.co]?CO[a.co][0]:a.co)+'</b> '+(a.url?'<a href="'+url(a.url)+'" target="_blank" rel="noopener">'+esc(a.text)+'</a>':esc(a.text))+'</li>').join('')+'</ul>':'<div class="swl-mut">No tracked awards.</div>';
  const nw=b.news.length?'<ul>'+b.news.map(n=>'<li><span class="swl-mut">'+esc(n.date)+'</span> '+(n.cat?'<span class="swl-pill">'+esc(n.cat)+'</span> ':'')+'<a href="'+url(n.url)+'" target="_blank" rel="noopener">'+esc(n.title)+'</a> <span class="swl-mut">'+esc(n.source)+'</span></li>').join('')+'</ul>':'<div class="swl-mut">No market news in the last 60 days.</div>';
  const op=W.opps.filter(o=>o.basin===b.name);
  const ol=op.length?'<ul>'+op.map(o=>'<li><b style="color:var(--text-primary)">'+esc(o.project)+'</b> <span class="swl-mut">'+esc(o.stage)+' &middot; score '+Math.round(o.score)+'</span> '+pill(o.src)+' <button type="button" class="btn swl-go" data-score="'+esc(o.id)+'">Score this &rarr;</button></li>').join('')+'</ul>':'<div class="swl-mut">No open opportunities tracked here.</div>';
  return '<article class="swl-basin"><h4>LIVE &middot; '+esc(b.name)+'</h4><div class="swl-mut">Tracked awards, last 12 months ('+total+')</div><div>'+counts+'</div><h5>Latest awards</h5>'+aw+'<h5>Market news</h5>'+nw+'<h5>Open opportunities</h5>'+ol+'</article>';}).join('')+'</div>';
}
if(typeof window.renderIntel==='function'){const _ri=window.renderIntel;window.renderIntel=function(){const r=_ri.apply(this,arguments);renderLive();return r;};}
window.addEventListener('DOMContentLoaded',function(){renderTop10();renderLive();});
})();
"""
