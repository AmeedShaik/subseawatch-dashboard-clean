"""
apply_v2_16.py - SUBSEAWATCH v2.16: three additions to the OPPORTUNITIES tab.

  1. TOP 10 PRIORITY OPPORTUNITIES  - a transparent 0-100 score for every open project TechnipFMC can still pursue
       timing 30 + scope fit 25 + size 20 + openness 15 + evidence quality 10  (shown for each project, with the reason)
  2. REGIONAL SUMMARY               - stacked chart of projects per region by stage, plus a table
  3. SOURCING CHECK                 - every project gets OK / Caution / Weak; a "weak sourcing only" filter; a badge in
                                      the table and the project detail; a list of weak rows with the reasons

Run once from the repo folder (sw-repo):    python apply_v2_16.py        (safe to run again)
Then:  python test_priority.py  and  python run_pipeline.py --no-scrape --serve 8000
The score is a ranking aid, NOT a win probability. Change the weights in opportunities.py (PRIORITY_MAX and priority()).
Optional: add a column  source_type  (primary or secondary) to data/opportunities.csv to override the automatic guess.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, "opportunities.py")
MARK = "# v2.16 applied"

# ====================================================================================== Python block
PY_BLOCK = r'''# ------------------------------------------------------------------ v2.16: priority score + sourcing check
from urllib.parse import urlparse

PRIORITY_MAX = {"timing": 30, "fit": 25, "size": 20, "open": 15, "evidence": 10}
OPEN_STATUSES = ("To assess", "Monitoring", "Pre-bid", "Bidding")      # Won / Lost / No bid are not ranked
STAGE_TIMING = {"Pre-FID": 6, "Filed / approval": 12, "FID taken": 18, "Contracting": 18}
PRIMARY_DOMAINS = (
    "technipfmc.com", "eni.com", "azule-energy.com", "equinor.com", "petrobras.com.br", "saipem.com", "subsea7.com",
    "bp.com", "shell.com", "akerbp.com", "mcdermott.com", "slb.com", "conocophillips.com", "woodside.com",
    "totalenergies.com", "exxonmobil.com", "harbourenergy.com", "pemex.com", "cision.com", "sodir.no",
    "bakerhughes.com", "aramco.com", "adnoc.ae", "petronas.com", "ongcindia.com", "varenergi.no")
UNVERIFIED = re.compile(r"\b(verify|unverified|not confirmed)\b", re.I)


def source_type(o):
    t = (o.get("source_type") or "").strip().lower()
    if t in ("primary", "secondary"):
        return t
    try:
        host = (urlparse(o.get("source_url") or "").hostname or "").lower()
    except Exception:
        host = ""
    return "primary" if any(host == d or host.endswith("." + d) for d in PRIMARY_DOMAINS) else "secondary"


def source_quality(o, today=None):
    today = today or _today()
    weak, caution = [], []
    url = (o.get("source_url") or "").strip()
    if not url.lower().startswith("http"):
        weak.append("No source link")
    if (o.get("confidence") or "").strip().lower() == "low":
        weak.append("Low confidence recorded")
    age = None
    sd = (o.get("source_date") or "").strip()
    try:
        age = (today - date.fromisoformat(sd[:10])).days
    except Exception:
        caution.append("No usable source date")
    if age is not None and o.get("stage") != "Execution":
        if age > 365:
            weak.append("Source is %d days old (over 365)" % age)
        elif age > 180:
            caution.append("Source is %d days old (over 180)" % age)
    st = source_type(o)
    if st == "secondary":
        caution.append("Secondary source only (no company or regulator release linked)")
    if UNVERIFIED.search(o.get("analyst_note") or ""):
        caution.append("Analyst note says facts still need verifying")
    level = "Weak" if weak else "Caution" if caution else "OK"
    return {"level": level, "reasons": weak + caution, "source_type": st, "age_days": age}


def priority(o, today=None):
    today = today or _today()
    parts = {}
    ne = period_end(o.get("next_date"))
    if ne:
        d = (ne - today).days
        if d < 0:
            pts, note = 10, "decision date has passed"
        elif d <= 180:
            pts, note = 30, "decision due in %d days" % d
        elif d <= 365:
            pts, note = 22, "decision due in %d days" % d
        elif d <= 730:
            pts, note = 12, "decision in about %d months" % round(d / 30.0)
        else:
            pts, note = 6, "decision more than 2 years away"
    else:
        pts, note = STAGE_TIMING.get(o.get("stage"), 4), "no decision date; stage is %s" % o.get("stage")
    parts["timing"] = (pts, note)
    fit = (o.get("tfmc") or {}).get("fit")
    parts["fit"] = (round(fit / 5.0 * 25, 1), "scope fit %.1f/5" % fit) if fit else (10, "scope not scored")
    capex, wells = _num(o.get("capex_usd_m")), _num(o.get("wells"))
    if capex:
        pts = 20 if capex >= 10000 else 16 if capex >= 5000 else 12 if capex >= 2000 else 8
        note = "capex about $%.1fB" % (capex / 1000.0)
    elif wells:
        pts, note = (14 if wells >= 30 else 10 if wells >= 15 else 6), "%d wells" % wells
    else:
        pts, note = 6, "size not disclosed"
    parts["size"] = (pts, note)
    rivals = [b for b in (o.get("bidders") or []) if b.get("code") and b["code"] != "FTI" and b.get("signals")]
    rival = None
    if not rivals:
        pts, note = 10, "no rival evidence recorded"
    else:
        top = max(rivals, key=lambda b: b["points"])
        rival = {"company": top["company"], "level": top["level"], "points": top["points"]}
        pts = 3 if top["points"] >= 8 else 7 if top["points"] >= 5 else 11 if top["points"] >= 2 else 14
        note = "strongest rival %s (%s)" % (top["company"], top["level"])
    parts["open"] = (pts, note)
    conf = (o.get("confidence") or "").strip().lower()
    parts["evidence"] = ({"high": 10, "medium": 6, "low": 2}.get(conf, 4), "%s confidence" % (conf or "unrated"))
    total = round(sum(p for p, _ in parts.values()), 1)
    best = sorted(parts.items(), key=lambda kv: -(kv[1][0] / float(PRIORITY_MAX[kv[0]])))[:3]
    return {"score": total,
            "parts": dict((k, {"pts": v[0], "max": PRIORITY_MAX[k], "note": v[1]}) for k, v in parts.items()),
            "eligible": o.get("stage") != "Execution" and o.get("tfmc_status") in OPEN_STATUSES,
            "why": "; ".join(v[1] for _, v in best), "rival": rival, "rank": None}


def rank_and_quality(opps, today=None):
    today = today or _today()
    for o in opps:
        o["priority"] = priority(o, today)
        o["srcq"] = source_quality(o, today)
    ranked = sorted([o for o in opps if o["priority"]["eligible"]],
                    key=lambda o: (-o["priority"]["score"], o.get("next_x") if o.get("next_x") is not None else 9999))
    for i, o in enumerate(ranked, 1):
        o["priority"]["rank"] = i
    return opps


'''

# ====================================================================================== page (CSS + HTML + JS)
HTML_BLOCK = r'''<style>
.pill.dn{color:var(--bad);border-color:var(--bad)}.pill.w{color:var(--warn);border-color:var(--warn)}.pill.up{color:var(--ok);border-color:var(--ok)}
details.how{margin-top:10px;color:var(--mut);font-size:11px}details.how summary{cursor:pointer;color:var(--acc)}details.how li{margin:2px 0}
</style>
<div class="card" id="top10card"><h3>TOP 10 PRIORITY OPPORTUNITIES</h3>
<div class="h">Open projects TechnipFMC can still pursue (status To assess, Monitoring, Pre-bid or Bidding), ranked 0-100. Follows the region filter below. A ranking aid, not a win probability.</div>
<div class="scroll" id="top10"></div>
<details class="how"><summary>How the score works</summary><ul class="clean">
<li><b>Timing (30)</b> - next decision within 6 months 30, within a year 22, within 2 years 12; with no date the stage decides (FID taken or Contracting 18, Filed 12, Pre-FID 6)</li>
<li><b>Scope fit (25)</b> - your TechnipFMC capability scores for the project's scope tags (average of the scores, out of 5); 10 if not scored</li>
<li><b>Size (20)</b> - disclosed capex ($10B+ 20, $5B+ 16, $2B+ 12, less 8); otherwise well count; 6 if undisclosed</li>
<li><b>Openness (15)</b> - how much a tracked rival (SLB, Baker Hughes, Subsea7, Saipem) has already locked in: 3 if very likely, 7 if likely, 11 if possible, 14 if only a weak signal; 10 if nothing is known</li>
<li><b>Evidence (10)</b> - the confidence you recorded for the row: high 10, medium 6, low 2</li></ul></details></div>
<div class="two"><div class="card"><h3>REGIONAL SUMMARY</h3><div class="h">Projects per region by stage. Select a region name to filter the whole tab.</div><div id="regchart"></div><div class="scroll" id="regtable"></div></div>
<div class="card"><h3>SOURCING CHECK</h3><div class="h">Weak = low confidence, no link, or a source over a year old (before execution). Caution = secondary source only, a source over 6 months old, or a note asking for verification.</div><div id="srcpanel"></div></div></div>
'''

JS_BLOCK = r'''const STC={'Pre-FID':'#60a5fa','Filed / approval':'#a78bfa','FID taken':'#f59e0b','Contracting':'#2dd4bf','Execution':'#3a4a50'};
const qcls=l=>l==='Weak'?'dn':l==='Caution'?'w':'up';
function qpill(o){const q=o.srcq;return q?'<span class="pill '+qcls(q.level)+'" title="'+esc(q.reasons.join('; ')||'No concerns found')+'">'+esc(q.level)+'</span>':'';}
function srcDot(o){return o.srcq&&o.srcq.level==='Weak'?' <span class="pill dn" title="'+esc(o.srcq.reasons.join('; '))+'">weak source</span>':'';}
function srcBadge(o){const q=o.srcq;if(!q)return'';
 return '<h3 style="margin-top:12px">SOURCE CHECK</h3><div>'+qpill(o)+' <span class="mut">'+esc(q.source_type)+' source'+(q.age_days!=null?' · source '+q.age_days+' days old':'')+'</span></div>'+(q.reasons.length?'<ul class="clean">'+q.reasons.map(r=>'<li>'+esc(r)+'</li>').join('')+'</ul>':'');}
function top10(){
 const pool=D.opps.filter(o=>o.priority&&o.priority.eligible&&(S.region==='All'||o.region===S.region));
 const t=pool.slice().sort((a,b)=>b.priority.score-a.priority.score||(a.next_x==null?9999:a.next_x)-(b.next_x==null?9999:b.next_x)).slice(0,10);
 const skipped=D.opps.filter(o=>o.stage!=='Execution'&&!(o.priority&&o.priority.eligible)&&(S.region==='All'||o.region===S.region)).length;
 $('top10').innerHTML=t.length?'<table><tr><th>#</th><th>Project</th><th>Region</th><th>Stage</th><th>Score</th><th>Why it ranks here</th><th>Next decision</th><th>Strongest rival</th><th>Sourcing</th></tr>'+t.map((o,i)=>{const rv=o.priority.rival;
  return '<tr><td>'+(i+1)+'</td><td><button type="button" class="cardbtn" style="padding:0;border:0" data-id="'+esc(o.id)+'">'+esc(o.project)+'</button><div class="mut">'+esc(o.operator||'—')+' · '+esc(o.country||'')+'</div></td><td><span class="dot" style="background:'+RC[o.region]+'"></span>'+esc(D.regions[o.region])+'</td><td>'+esc(o.stage)+'</td><td><div class="bars"><i style="width:'+o.priority.score+'%"></i></div><b>'+Math.round(o.priority.score)+'</b></td><td class="mut">'+esc(o.priority.why)+'</td><td>'+esc(o.next_milestone||'—')+(o.next_date?' <span class="mut">('+esc(o.next_date)+')</span>':'')+'</td><td>'+(rv?esc(rv.company)+' <span class="mut">'+esc(rv.level)+'</span>':'<span class="mut">none recorded</span>')+'</td><td>'+qpill(o)+'</td></tr>';}).join('')+'</table>'+(skipped?'<div class="h" style="margin-top:8px">'+skipped+' open project(s) not ranked because TechnipFMC status is Won, Lost or No bid.</div>':''):'<div class="mut">No open projects to rank for this selection.</div>';}
function regsum(){
 const stg=D.stages.slice(0,4);
 const rows=Object.keys(D.regions).map(c=>{const m=D.opps.filter(o=>o.region===c),op=m.filter(o=>o.stage!=='Execution');
  const ncap=op.filter(o=>o.capex_usd_m).length,cap=op.reduce((a,o)=>a+(+o.capex_usd_m||0),0);
  const nxt=op.map(o=>o.next_end).filter(x=>x&&x>=D.today).sort()[0]||'';
  const pr=op.filter(o=>o.priority&&o.priority.eligible).sort((a,b)=>b.priority.score-a.priority.score)[0];
  return{c,n:m.length,op,ex:m.length-op.length,by:stg.map(s=>op.filter(o=>o.stage===s).length),cap,ncap,nxt,pr,weak:m.filter(o=>o.srcq&&o.srcq.level==='Weak').length};}).filter(r=>r.n>0);
 if(!rows.length){$('regchart').innerHTML='<div class="mut">No projects.</div>';$('regtable').innerHTML='';return;}
 const mx=Math.max(1,...rows.map(r=>r.n)),W=700,L=190,rh=30,H=rows.length*rh+34,X=v=>L+(v/mx)*(W-L-50);
 let s='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Projects per region by stage; the table below gives the same numbers">',lx=L;
 stg.concat(['Execution']).forEach(n=>{s+='<rect x="'+lx+'" y="4" width="10" height="10" fill="'+STC[n]+'"/><text x="'+(lx+14)+'" y="13">'+esc(n)+'</text>';lx+=n.length*6.4+36;});
 rows.forEach((r,i)=>{const y=26+i*rh;let x=L;
  s+='<text x="0" y="'+(y+14)+'"'+(S.region===r.c?' style="fill:#2dd4bf"':'')+'>'+esc(D.regions[r.c])+'</text>';
  r.by.forEach((v,k)=>{if(!v)return;const w=X(v)-L;s+='<rect x="'+x+'" y="'+y+'" width="'+w+'" height="18" fill="'+STC[stg[k]]+'"><title>'+esc(D.regions[r.c]+' · '+stg[k]+': '+v)+'</title></rect>';if(w>14)s+='<text x="'+(x+w/2)+'" y="'+(y+13)+'" text-anchor="middle" style="fill:#0a0f11;font-weight:700">'+v+'</text>';x+=w;});
  if(r.ex){const w=X(r.ex)-L;s+='<rect x="'+x+'" y="'+y+'" width="'+w+'" height="18" fill="'+STC.Execution+'"><title>'+esc(D.regions[r.c]+' · Execution: '+r.ex)+'</title></rect>';x+=w;}
  s+='<text x="'+(x+6)+'" y="'+(y+13)+'">'+r.n+'</text>';});
 $('regchart').innerHTML=s+'</svg>';
 const fm=m=>m>=1000?'$'+(m/1000).toFixed(1)+'B':'$'+Math.round(m)+'M';
 $('regtable').innerHTML='<table><tr><th>Region</th><th>Open</th><th>Execution</th><th>Capex disclosed</th><th>Next decision</th><th>Top-ranked project</th><th>Weak sources</th></tr>'+rows.map(r=>'<tr><td><button type="button" class="cardbtn" style="padding:0;border:0" data-reg="'+esc(r.c)+'">'+esc(D.regions[r.c])+'</button></td><td>'+r.op.length+'</td><td>'+r.ex+'</td><td>'+(r.ncap?fm(r.cap)+' <span class="mut">('+r.ncap+' of '+r.op.length+')</span>':'<span class="mut">none</span>')+'</td><td>'+(r.nxt?esc(r.nxt):'<span class="mut">no dated decision</span>')+'</td><td>'+(r.pr?'<button type="button" class="cardbtn" style="padding:0;border:0" data-id="'+esc(r.pr.id)+'">'+esc(r.pr.project)+'</button> <span class="mut">'+Math.round(r.pr.priority.score)+'</span>':'<span class="mut">—</span>')+'</td><td>'+(r.weak?'<span class="w">'+r.weak+'</span>':'<span class="mut">0</span>')+'</td></tr>').join('')+'</table>';
 $('regtable').querySelectorAll('[data-reg]').forEach(b=>b.addEventListener('click',()=>{S.region=b.dataset.reg;draw();}));}
function srcpanel(){
 const w=D.opps.filter(o=>o.srcq&&o.srcq.level==='Weak'),c=D.opps.filter(o=>o.srcq&&o.srcq.level==='Caution'),item=o=>'<li><button type="button" class="cardbtn" style="display:inline;width:auto;padding:0;border:0;color:var(--acc)" data-id="'+esc(o.id)+'">'+esc(o.project)+'</button> <span class="mut">'+esc(D.regions[o.region])+' · '+esc(o.stage)+'</span><div class="w">'+esc(o.srcq.reasons.join(' · '))+'</div></li>';
 $('srcpanel').innerHTML='<div><span class="pill dn">'+w.length+' weak</span> <span class="pill w">'+c.length+' caution</span> <span class="pill up">'+(D.opps.length-w.length-c.length)+' OK</span></div>'+
  (w.length?'<ul class="clean">'+w.map(item).join('')+'</ul>':'<div class="mut" style="margin-top:8px">No weak sources.</div>')+
  (c.length?'<details class="how"><summary>Caution ('+c.length+')</summary><ul class="clean">'+c.map(item).join('')+'</ul></details>':'');}
'''

# ====================================================================================== anchors
# (name, old, new, expected count).  new may use {HTML}, {JS}
REPLACEMENTS = [
    ("python hook", '        opps.append(r)\n    return {"today": today.isoformat()',
     '        opps.append(r)\n    rank_and_quality(opps, today)                              # v2.16\n    return {"today": today.isoformat()', 1),
    ("page cards", '<div class="card"><h3>STAGE BOARD</h3>', "{HTML}" + '<div class="card"><h3>STAGE BOARD</h3>', 1),
    ("weak filter box", '<label><input type="checkbox" id="exec"> include execution stage</label>',
     '<label><input type="checkbox" id="exec"> include execution stage</label> <label><input type="checkbox" id="weak"> weak sourcing only</label>', 1),
    ("state", "const S={region:'All',stage:'',status:'',exec:false,q:'',k:'next',d:1,sel:null};",
     "const S={region:'All',stage:'',status:'',exec:false,weak:false,q:'',k:'next',d:1,sel:null};", 1),
    ("filter rule", "&&(!S.status||o.tfmc_status===S.status)", "&&(!S.status||o.tfmc_status===S.status)&&(!S.weak||(o.srcq&&o.srcq.level==='Weak'))", 1),
    ("filter event", "$('exec').addEventListener('change',e=>{S.exec=e.target.checked;draw();});",
     "$('exec').addEventListener('change',e=>{S.exec=e.target.checked;draw();});$('weak').addEventListener('change',e=>{S.weak=e.target.checked;draw();});", 1),
    ("table badge", """'">⚑</span>':'')+'</td><td>'+esc(o.operator||'—')""", """'">⚑</span>':'')+srcDot(o)+'</td><td>'+esc(o.operator||'—')""", 1),
    ("detail badge", """'<h3 style="margin-top:12px">SOURCE AND FRESHNESS</h3><div>'""", """srcBadge(o)+'<h3 style="margin-top:12px">SOURCE AND FRESHNESS</h3><div>'""", 1),
    ("draw", "function draw(){chips();const l=vis();board(l);table(l);timeline(l);}",
     "{JS}" + "function draw(){chips();const l=vis();board(l);table(l);timeline(l);top10();regsum();srcpanel();}", 1),
]
PY_ANCHOR = re.compile(r"^# -{10,} build \+ render[ \t]*$", re.M)


def workflow():
    p = os.path.join(HERE, ".github", "workflows", "update-dashboard.yml")
    if not os.path.exists(p):
        return "workflow: not found - skipped"
    with open(p, encoding="utf-8", newline="") as fh:
        w = fh.read()
    if "test_priority" in w:
        return "workflow: already runs test_priority.py"
    if "python test_opportunities.py" not in w:
        return "workflow: test line not found - add 'python test_priority.py' by hand"
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(w.replace("python test_opportunities.py", "python test_opportunities.py && python test_priority.py", 1))
    return "workflow: patched (runs test_priority.py)"


def main():
    if not os.path.exists(TARGET):
        sys.exit("opportunities.py not found - run this from the sw-repo folder.")
    with open(TARGET, encoding="utf-8", newline="") as fh:
        raw = fh.read()
    crlf = "\r\n" in raw
    s = raw.replace("\r\n", "\n")
    if MARK in s:
        print("opportunities.py: already patched")
        print(workflow())
        return
    problems = []
    m = list(PY_ANCHOR.finditer(s))
    if len(m) != 1:
        problems.append("section line '# ---- build + render' (found %d)" % len(m))
    for name, old, new, n in REPLACEMENTS:
        if s.count(old) != n:
            problems.append("%s (found %d, expected %d)" % (name, s.count(old), n))
    if problems:
        sys.exit("opportunities.py does not look like the v2.13 file (edited by hand?). Missing anchors:\n  - "
                 + "\n  - ".join(problems) + "\nNo changes written.")
    s = s[:m[0].start()] + PY_BLOCK + s[m[0].start():]
    for name, old, new, n in REPLACEMENTS:
        s = s.replace(old, new.replace("{HTML}", HTML_BLOCK).replace("{JS}", JS_BLOCK), 1)
    s = s.rstrip("\n") + "\n\n" + MARK + "\n"
    if crlf:
        s = s.replace("\n", "\r\n")
    with open(TARGET, "w", encoding="utf-8", newline="") as fh:
        fh.write(s)
    print("opportunities.py: patched (top 10 priorities, regional summary chart, sourcing check)")
    print(workflow())
    print("Next:  python test_priority.py   then   python run_pipeline.py --no-scrape --serve 8000")


if __name__ == "__main__":
    main()
