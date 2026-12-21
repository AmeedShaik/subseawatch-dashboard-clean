"""
news_extras.py - SUBSEAWATCH v2.8: keeps the NEWS FEED header current.
  * watch banner   <- data/watch_items.json   (flagged STALE when as_of > 30 days)
  * FTI tiles      <- data/company_facts.json (update once a quarter after earnings)
  * Saipem7 facts  <- data/company_facts.json
  * KPI cards      computed in the browser from the award data on every run
  * freshness      "updated Xh ago" badge, NEW tag (<24h), stale-run warning (>12h)
  * merge_same_story(): one story per competitor+operator+project within 7 days
"""
import json, os, re
from datetime import datetime, timezone, date
import config

WATCH = os.path.join(config.DATA_DIR, "watch_items.json")
FACTS = os.path.join(config.DATA_DIR, "company_facts.json")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def inject(html):
    payload = {"watch": _load(WATCH, []), "facts": _merged_facts(),
               "run": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    js = "<script>window.SW_NEWS=" + json.dumps(payload, ensure_ascii=False).replace("</", "<\\/") + ";</script>"
    return html.replace("</head>", js + "\n</head>", 1)


# ---------------------------------------------------------------- story merging
_GENERIC = set(("the a an of to for in on at by with and from its as is will new wins win won awarded award awards "
                "contract contracts order supply supplies systems system subsea offshore deal job work field project "
                "slb onesubsea baker hughes subsea7 saipem technipfmc news sixth consecutive").split())


def _key_tokens(it):
    t = (it.get("scope") or it.get("project") or "").lower()
    t = re.sub(r"\s+-\s+[^-]+$", "", t)
    return {w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in _GENERIC}


def _days(a, b):
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except Exception:
        return 999


def merge_same_story(items, window=7):
    """Merge items with the same competitor + operator that share 2+ key words within `window` days."""
    kept = []
    for it in sorted(items, key=lambda x: x.get("date", ""), reverse=True):
        op = (it.get("operator") or "—").lower()
        tk = _key_tokens(it)
        target = None
        if op not in ("—", "", "none"):
            for k in kept:
                if (k.get("co") == it.get("co") and (k.get("operator") or "").lower() == op
                        and _days(k.get("date", ""), it.get("date", "")) <= window
                        and len(k["_kt"] & tk) >= 2):
                    target = k
                    break
        if target is None:
            it["_kt"] = tk
            it.setdefault("sources", [{"url": it.get("url", ""), "source": it.get("source", "")}] if it.get("url") else [])
            kept.append(it)
            continue
        urls = {s.get("url") for s in target.get("sources", [])}
        for s in it.get("sources") or [{"url": it.get("url", ""), "source": it.get("source", "")}]:
            if s.get("url") and s["url"] not in urls:
                target.setdefault("sources", []).append(s)
        if target.get("region") in ("Global", "", None) and it.get("region") not in ("Global", "", None):
            target["region"] = it["region"]
        target["_kt"] |= tk
    for k in kept:
        k.pop("_kt", None)
        k["n_sources"] = len(k.get("sources", [])) or 1
    return kept


JS = r"""<style>
.feed-tag.new{color:#0a0f11;background:var(--teal);border-color:var(--teal);font-weight:700;margin-left:6px}
.sw-fresh{font-size:11px;padding:2px 8px;border:1px solid var(--line)}.sw-fresh.ok{color:var(--green)}.sw-fresh.bad{color:var(--red);border-color:var(--red)}
.sw-asof{font-size:10px;color:var(--text-faint);margin-top:8px}.sw-asof a{color:var(--text-dim)}
.alert .sw-stale{color:var(--red);font-weight:700;margin-left:8px}
</style>
<script>
(function(){
const N=window.SW_NEWS||{watch:[],facts:{},run:null};const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const today=new Date();const ago=d=>Math.floor((today-new Date(d+'T00:00:00Z'))/864e5);
const asof=(o)=>o&&o.as_of?'<div class="sw-asof">As of '+esc(o.as_of)+(o.source?' · <a href="'+esc(o.source)+'" target="_blank" rel="noopener">source</a>':'')+(ago(o.as_of)>100?' · <span style="color:var(--red)">over a quarter old — update data/company_facts.json</span>':'')+'</div>':'';
// watch banner
const w=$('swWatch');if(w)w.innerHTML=(N.watch||[]).map(x=>'<div class="alert '+(x.severity==='high'?'merger-alert':'')+'"><b>'+esc(x.title)+' —</b> '+esc(x.text)+' <span class="sw-asof" style="display:inline">(as of '+esc(x.as_of)+(x.source?', <a href="'+esc(x.source)+'" target="_blank" rel="noopener">source</a>':'')+')</span>'+(ago(x.as_of)>30?'<span class="sw-stale">STALE — review data/watch_items.json</span>':'')+'</div>').join('');
// KPI cards from data
const A=(typeof AWARDS!=='undefined'?AWARDS:[]).filter(a=>/^\d{4}-\d{2}-\d{2}$/.test(a.date||''));
const aw=A.filter(a=>a.tag==='award');const ttm=aw.filter(a=>ago(a.date)<=365);const wk=aw.filter(a=>ago(a.date)<=7);
const RANK={"$1B+":6,"$500M–1B":5,"$250–500M":4,"$100–250M":3,"$50–100M":2,"<$50M":1};
const big=ttm.filter(a=>RANK[a.value]).sort((a,b)=>RANK[b.value]-RANK[a.value]||b.date.localeCompare(a.date))[0];
const reg={};aw.filter(a=>ago(a.date)<=90&&a.region&&a.region!=='Global').forEach(a=>{reg[a.region]=reg[a.region]||{n:0,co:{}};reg[a.region].n++;reg[a.region].co[a.co]=1});
const top=Object.entries(reg).sort((a,b)=>b[1].n-a[1].n)[0];
const F=(N.facts||{}).fti||{},S=(N.facts||{}).saipem7||{};
const k=(l,v,s,c)=>'<div class="kpi"><div class="kpi-label">'+l+'</div><div class="kpi-val">'+v+'</div><div class="kpi-sub '+(c||'')+'">'+s+'</div></div>';
const kp=$('swKpis');if(kp)kp.innerHTML=
 k('Tracked Awards (TTM)',ttm.length,'+'+wk.length+' in last 7 days · FTI '+ttm.filter(a=>a.co==='FTI').length,wk.length?'up':'')+
 k('FTI Backlog',esc((F.tiles&&F.tiles[0]&&F.tiles[0][1])||'—'),esc(F.period||'update company_facts.json'))+
 k('Largest Award (12m)',big?esc(big.value):'—',big?esc(big.co+' · '+(big.operator&&big.operator!=='—'?big.operator+' · ':'')+big.date):'no disclosed value')+
 k('Most Active Region (90d)',top?esc(top[0]):'—',top?top[1].n+' awards · '+Object.keys(top[1].co).join(', '):'')+
 k('Saipem7 Merger',esc(S.status||'—'),esc(S.close?'Completion '+S.close:''),'down');
// FTI tiles + Saipem7 table
const ft=$('swFti');if(ft)ft.innerHTML='<div class="grid grid-3" style="gap:10px;">'+(F.tiles||[]).map(t=>'<div class="stat-tile"><div class="stat-tile-label">'+esc(t[0])+'</div><div class="stat-tile-val" style="color:var(--ftI-color)">'+esc(t[1])+'</div></div>').join('')+'</div><div style="margin-top:14px;font-size:11px;color:var(--text-dim);line-height:1.6;">'+esc(F.note||'')+'</div>'+asof(F);
const s7=$('swS7');if(s7)s7.innerHTML='<table>'+(S.rows||[]).map(r=>'<tr><td style="width:40%">'+esc(r[0])+'</td><td style="color:var(--text)">'+esc(r[1])+'</td></tr>').join('')+'</table>'+asof(S);
// freshness badge + NEW tags
const fr=$('swFresh');if(fr&&N.run){const h=Math.floor((today-new Date(N.run))/36e5);fr.className='sw-fresh '+(h>12?'bad':'ok');fr.textContent=h>12?'STALE · last update '+h+'h ago':'Updated '+(h<1?'<1':h)+'h ago';}
function tagNew(){document.querySelectorAll('#feedList .feed-item').forEach(el=>{const d=el.querySelector('.feed-date');if(d&&ago(d.textContent.trim())<=1&&!el.querySelector('.feed-tag.new')){const t=el.querySelector('.feed-tag');if(t)t.insertAdjacentHTML('afterend','<span class="feed-tag new">NEW</span>');}});}
tagNew();const fl=$('feedList');if(fl)new MutationObserver(tagNew).observe(fl,{childList:true});
})();
</script>"""


def _merged_facts():
    """v2.21: company_facts.json plus the automatic TechnipFMC block when it is newer."""
    try:
        import autopilot
        return autopilot.merged_facts(config.DATA_DIR)
    except Exception:
        return _load(FACTS, {})
