"""
generate_analytics.py — Phase B: analytics page (output/analytics.html).

Self-contained HTML (no CDN): charts are drawn as inline SVG with vanilla JS.
  * KPI strip            awards, est. value, FTI share, most active operator
  * Awards per quarter   stacked by competitor
  * Market share         award count + est. value share, with change vs previous period
  * Win / loss vs FTI    per operator: FTI awards vs competitor awards, FTI win-rate
  * Region heatmap       competitor x region
  * Scope mix            SURF / SPS / Umbilicals / Flexibles / EPCI / Services
  * Review queue         low-confidence or hidden items to check by hand
  * Bid tracker          optional data/fti_bids.csv  (true win/loss on tenders FTI bid)

fti_bids.csv columns: date,operator,project,region,outcome,winner,value_usd_m
  outcome = won | lost | pending ;  winner = FTI | SLB | BH | S7 | SAI | Other
"""
import csv
import json
import logging
import os
from datetime import datetime

import config

log = logging.getLogger("analytics")
ANALYTICS_OUTPUT = os.path.join(config.OUTPUT_DIR, "analytics.html")
BIDS_PATH = os.path.join(config.DATA_DIR, "fti_bids.csv")
FIELDS = ["date", "quarter", "co", "operator", "region", "scope", "scope_type", "kind",
          "value", "value_usd_m", "confidence", "review", "n_sources", "url", "ai"]


def load_bids():
    if not os.path.exists(BIDS_PATH):
        return []
    with open(BIDS_PATH, encoding="utf-8-sig") as fh:
        rows = [r for r in csv.DictReader(fh) if (r.get("operator") or "").strip()]
    log.info("Loaded %d bid rows from %s", len(rows), BIDS_PATH)
    return rows


def render(items, output_path=None):
    output_path = output_path or ANALYTICS_OUTPUT
    data = [{k: it.get(k) for k in FIELDS} for it in items]
    payload = json.dumps({"items": data, "bids": load_bids(),
                          "generated": datetime.now().strftime("%Y-%m-%d %H:%M")},
                         ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__ANALYTICS_DATA__", payload)
    import generate_pages                                   # v2.5: shared top bar + fonts
    html = generate_pages.adopt_page(html, "analytics")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    log.info("Rendered analytics (%d items) -> %s", len(data), output_path)
    return output_path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SUBSEAWATCH · Analytics</title>
<link rel="icon" href="favicon.ico">
<style>
:root{--bg:#0a0f11;--panel:#0f1619;--line:#1d2a2f;--txt:#d7e3e6;--mut:#6f8a91;--acc:#2dd4bf;--warn:#f97316;--bad:#ef4444;--ok:#22c55e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:13px/1.45 ui-monospace,"JetBrains Mono",Consolas,monospace}
header{display:flex;align-items:center;gap:16px;padding:14px 22px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.logo{font:700 20px Georgia,serif;letter-spacing:.5px}.logo b{color:var(--acc)}
.sub{color:var(--mut);font-size:10px;letter-spacing:3px;text-transform:uppercase}
nav{margin-left:auto;display:flex;gap:8px}nav a{color:var(--mut);text-decoration:none;border:1px solid var(--line);padding:6px 12px;font-size:11px;letter-spacing:1.5px}
nav a.on,nav a:hover{color:var(--acc);border-color:var(--acc)}
main{max-width:1280px;margin:0 auto;padding:18px 22px 40px}
.bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
.bar label{color:var(--mut);font-size:11px;letter-spacing:1px}
select,button.chip{background:var(--panel);color:var(--txt);border:1px solid var(--line);padding:6px 10px;font:inherit;font-size:11px;cursor:pointer}
button.chip.on{border-color:currentColor}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));border:1px solid var(--line);margin-bottom:16px}
.kpi{padding:14px 16px;border-right:1px solid var(--line)}.kpi:last-child{border-right:0}
.kpi .l{color:var(--mut);font-size:10px;letter-spacing:1.5px;text-transform:uppercase}.kpi .v{font:700 24px Georgia,serif;margin:6px 0 2px}.kpi .s{color:var(--mut);font-size:11px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(520px,1fr));gap:16px}
.card{background:var(--panel);border:1px solid var(--line);padding:14px 16px;min-width:0}
.card h3{margin:0 0 4px;font-size:12px;letter-spacing:2px}.card .h{color:var(--mut);font-size:11px;margin-bottom:10px}
.wide{grid-column:1/-1}svg{width:100%;height:auto;display:block}svg text{fill:var(--mut);font:10px ui-monospace,monospace}
table{width:100%;border-collapse:collapse;font-size:12px}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:400;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;cursor:pointer}
td.n,th.n{text-align:right}a{color:var(--acc)}.pill{display:inline-block;padding:1px 6px;border:1px solid;font-size:10px}
.legend{display:flex;gap:12px;flex-wrap:wrap;margin-top:8px;font-size:11px}.legend i{display:inline-block;width:10px;height:10px;margin-right:5px;vertical-align:-1px}
.up{color:var(--ok)}.dn{color:var(--bad)}.muted{color:var(--mut)}.scroll{max-height:420px;overflow:auto}
footer{color:var(--mut);font-size:11px;border-top:1px solid var(--line);margin-top:24px;padding-top:12px}
@media(max-width:600px){.grid{grid-template-columns:1fr}}
</style></head><body>
<header><div class="logo">SUBSEA<b>WATCH</b></div><div class="sub">Analytics · market intelligence</div>
<nav><a href="index.html">NEWS FEED</a><a class="on" href="analytics.html">ANALYTICS</a><a href="technology.html">TECHNOLOGY</a><a href="bid-matrix.html">BID MATRIX</a></nav></header>
<main>
<div class="bar">
 <label>PERIOD</label><select id="period"><option value="4">Last 4 quarters</option><option value="8" selected>Last 8 quarters</option><option value="0">All</option></select>
 <label>TYPE</label><select id="kind"><option value="award" selected>Awards only</option><option value="all">All news (excl. noise)</option></select>
 <label>MIN CONFIDENCE</label><select id="conf"><option value="0">Any</option><option value="0.6" selected>≥ 0.6</option><option value="0.8">≥ 0.8</option></select>
 <span id="chips"></span>
</div>
<div class="kpis" id="kpis"></div>
<div class="grid">
 <div class="card wide"><h3>AWARDS PER QUARTER</h3><div class="h">Count of awards by competitor · stacked</div><div id="c_q"></div><div class="legend" id="lg"></div></div>
 <div class="card"><h3>MARKET SHARE</h3><div class="h">Share of awards (count) and estimated value · Δ vs previous equal period<span id="vnote"></span></div><div id="c_share"></div></div>
 <div class="card"><h3>SCOPE MIX</h3><div class="h">Awards by scope type and competitor</div><div id="c_scope"></div></div>
 <div class="card wide"><h3>WIN / LOSS VS FTI BY OPERATOR</h3><div class="h">Per operator: awards to FTI vs competitors in the period. FTI win-rate = FTI ÷ all tracked awards from that operator. Click headers to sort.</div><div class="scroll" id="t_wl"></div></div>
 <div class="card wide"><h3>REGIONAL HEATMAP</h3><div class="h">Awards by region × competitor</div><div id="c_heat"></div></div>
 <div class="card wide" id="bidcard"><h3>FTI BID TRACKER</h3><div class="h">From data/fti_bids.csv — real tender outcomes</div><div id="t_bids"></div></div>
 <div class="card wide"><h3>REVIEW QUEUE</h3><div class="h">Low-confidence or hidden (noise) items — verify against the source</div><div class="scroll" id="t_rev"></div></div>
</div>
<footer>SUBSEAWATCH · Internal prototype · Values are estimates (stated figure, else band midpoint) — verify before external use · Generated <span id="gen"></span></footer>
</main>
<script>
const D=__ANALYTICS_DATA__;
const CO={FTI:{n:"TechnipFMC",c:"#2dd4bf"},SLB:{n:"SLB / OneSubsea",c:"#60a5fa"},BH:{n:"Baker Hughes",c:"#a78bfa"},S7:{n:"Subsea7",c:"#f59e0b"},SAI:{n:"Saipem",c:"#f472b6"}};
const COS=Object.keys(CO);let active=new Set(COS);
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fmt$=m=>m==null||isNaN(m)?"—":m>=1000?"$"+(m/1000).toFixed(1)+"B":"$"+Math.round(m)+"M";
const allQ=[...new Set(D.items.map(i=>i.quarter).filter(q=>q&&q!=="unknown"))].sort();
$("gen").textContent=D.generated;

function chips(){$("chips").innerHTML=COS.map(c=>`<button type="button" class="chip ${active.has(c)?"on":""}" data-c="${c}" style="color:${CO[c].c}">${c}</button>`).join(" ");
 $("chips").querySelectorAll("button").forEach(b=>b.addEventListener("click",()=>{const c=b.dataset.c;active.has(c)&&active.size>1?active.delete(c):active.add(c);chips();draw();}));}

function sel(offset){const n=+$("period").value,k=$("kind").value,cf=+$("conf").value;
 let qs=allQ;if(n){const end=allQ.length-n*offset;qs=allQ.slice(Math.max(0,end-n),end);}
 const qset=new Set(qs);
 return{qs,items:D.items.filter(i=>qset.has(i.quarter)&&active.has(i.co)&&i.kind!=="noise"&&(k==="all"||i.kind==="award")&&(i.confidence??0)>=cf)};}

function kpis(it,prev){const v=it.reduce((s,i)=>s+(i.value_usd_m||0),0);const fti=it.filter(i=>i.co==="FTI").length;
 const ops={};it.forEach(i=>{if(i.operator&&i.operator!=="—")ops[i.operator]=(ops[i.operator]||0)+1});
 const top=Object.entries(ops).sort((a,b)=>b[1]-a[1])[0];
 const thin=prev.length<it.length*0.5;const d=(prev.length&&!thin)?Math.round((it.length-prev.length)/prev.length*100):null;
 const box=(l,v,s)=>`<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
 $("kpis").innerHTML=box("Tracked awards",it.length,d==null?(prev.length?"earlier period too thin to compare":"no prior period"):`<span class="${d>=0?"up":"dn"}">${d>=0?"▲":"▼"} ${Math.abs(d)}%</span> vs prev. period`)
 +box("Est. award value",fmt$(v),`${it.filter(i=>i.value_usd_m).length} with value`)
 +box("FTI share",it.length?Math.round(fti/it.length*100)+"%":"—",`${fti} of ${it.length} awards`)
 +box("Top operator",top?esc(top[0]):"—",top?top[1]+" awards":"")
 +box("Multi-source",it.filter(i=>(i.n_sources||1)>1).length,"stories confirmed by 2+ outlets");}

function stacked(qs,it){const W=960,H=260,P=34,bw=(W-P-10)/Math.max(qs.length,1);
 const m=qs.map(q=>{const r={};COS.forEach(c=>r[c]=it.filter(i=>i.quarter===q&&i.co===c).length);return r});
 const mx=Math.max(1,...m.map(r=>COS.reduce((s,c)=>s+r[c],0)));let s=`<svg viewBox="0 0 ${W} ${H+24}" role="img" aria-label="Awards per quarter">`;
 for(let g=0;g<=4;g++){const y=H-(H-10)*g/4;s+=`<line x1="${P}" x2="${W}" y1="${y}" y2="${y}" stroke="#1d2a2f"/><text x="${P-6}" y="${y+3}" text-anchor="end">${Math.round(mx*g/4)}</text>`}
 m.forEach((r,i)=>{let y=H;const x=P+i*bw+bw*.15;COS.forEach(c=>{if(!active.has(c)||!r[c])return;const h=(H-10)*r[c]/mx;y-=h;s+=`<rect x="${x}" y="${y}" width="${bw*.7}" height="${h}" fill="${CO[c].c}"><title>${qs[i]} · ${c}: ${r[c]}</title></rect>`});
  const t=COS.reduce((a,c)=>a+r[c],0);s+=`<text x="${x+bw*.35}" y="${y-4}" text-anchor="middle" style="fill:#d7e3e6">${t||""}</text><text x="${x+bw*.35}" y="${H+16}" text-anchor="middle">${qs[i]}</text>`});
 $("c_q").innerHTML=s+"</svg>";$("lg").innerHTML=COS.filter(c=>active.has(c)).map(c=>`<span><i style="background:${CO[c].c}"></i>${CO[c].n}</span>`).join("");}

function share(it,prev){const tot=it.length||1,tv=it.reduce((s,i)=>s+(i.value_usd_m||0),0)||1,pt=prev.length||1;
 let s='<table><tr><th>Competitor</th><th>Share (count)</th><th class="n">Awards</th><th class="n">Est. value</th><th class="n">Value share</th><th class="n">Δ share</th></tr>';
 COS.filter(c=>active.has(c)).map(c=>{const n=it.filter(i=>i.co===c).length,v=it.filter(i=>i.co===c).reduce((a,i)=>a+(i.value_usd_m||0),0),p=prev.filter(i=>i.co===c).length;return{c,n,v,sh:n/tot*100,d:(prev.length>=it.length*0.5)?n/tot*100-p/pt*100:null}})
 .sort((a,b)=>b.n-a.n).forEach(r=>{s+=`<tr><td style="color:${CO[r.c].c}">${CO[r.c].n}</td><td><svg viewBox="0 0 100 8" style="width:120px"><rect width="100" height="8" fill="#1d2a2f"/><rect width="${r.sh}" height="8" fill="${CO[r.c].c}"/></svg> ${r.sh.toFixed(0)}%</td><td class="n">${r.n}</td><td class="n">${fmt$(r.v)}</td><td class="n">${(r.v/tv*100).toFixed(0)}%</td><td class="n ${r.d==null?"muted":r.d>=0?"up":"dn"}">${r.d==null?"—":(r.d>=0?"+":"")+r.d.toFixed(1)+" pp"}</td></tr>`});
 $("c_share").innerHTML=s+"</table>";const nv=it.filter(i=>i.value_usd_m).length;$("vnote").innerHTML=` · <b style="color:#f97316">value share based on ${nv} of ${it.length} awards with a disclosed value</b> · Δ hidden when the earlier period has &lt;50% as many items`;}

function scopeMix(it){const types=["SURF","SPS","Umbilicals","Flexibles","EPCI","Services","Other"];const W=480,rh=24;let s=`<svg viewBox="0 0 ${W} ${types.length*rh+6}">`;
 const mx=Math.max(1,...types.map(t=>it.filter(i=>i.scope_type===t).length));
 types.forEach((t,k)=>{let x=90;const y=k*rh+4;s+=`<text x="84" y="${y+13}" text-anchor="end">${t}</text>`;COS.forEach(c=>{if(!active.has(c))return;const n=it.filter(i=>i.scope_type===t&&i.co===c).length;if(!n)return;const w=(W-130)*n/mx;s+=`<rect x="${x}" y="${y}" width="${w}" height="${rh-8}" fill="${CO[c].c}"><title>${t} · ${c}: ${n}</title></rect>`;x+=w});
  s+=`<text x="${x+6}" y="${y+13}">${it.filter(i=>i.scope_type===t).length}</text>`});$("c_scope").innerHTML=s+"</svg>";}

let wlSort={k:"total",d:-1};
function winLoss(it){const ops={};it.forEach(i=>{const o=i.operator&&i.operator!=="—"?i.operator:null;if(!o)return;ops[o]=ops[o]||{op:o,total:0,FTI:0,SLB:0,BH:0,S7:0,SAI:0,val:0};ops[o][i.co]++;ops[o].total++;ops[o].val+=i.value_usd_m||0});
 const rows=Object.values(ops).map(r=>({...r,comp:r.total-r.FTI,rate:r.total?r.FTI/r.total*100:0}));
 rows.sort((a,b)=>{const x=a[wlSort.k],y=b[wlSort.k];return(typeof x==="string"?x.localeCompare(y):x-y)*wlSort.d});
 const cols=[["op","Operator"],["total","Awards"],["FTI","FTI won"],["comp","Competitors won"],...COS.filter(c=>c!=="FTI").map(c=>[c,c]),["val","Est. value"],["rate","FTI win-rate"]];
 let s="<table><tr>"+cols.map(([k,l])=>`<th class="${k==="op"?"":"n"}" data-k="${k}">${l}${wlSort.k===k?(wlSort.d>0?" ▲":" ▼"):""}</th>`).join("")+"</tr>";
 rows.forEach(r=>{s+=`<tr><td>${esc(r.op)}</td><td class="n">${r.total}</td><td class="n" style="color:${CO.FTI.c}">${r.FTI}</td><td class="n">${r.comp}</td>`+COS.filter(c=>c!=="FTI").map(c=>`<td class="n" style="color:${r[c]?CO[c].c:"#3a4a50"}">${r[c]}</td>`).join("")+`<td class="n">${fmt$(r.val)}</td><td class="n ${r.rate>=50?"up":r.rate>0?"":"dn"}">${r.rate.toFixed(0)}%</td></tr>`});
 if(!rows.length)s+='<tr><td colspan="11" class="muted">No awards with a named operator in this selection.</td></tr>';
 $("t_wl").innerHTML=s+"</table>";$("t_wl").querySelectorAll("th").forEach(th=>th.addEventListener("click",()=>{const k=th.dataset.k;wlSort=wlSort.k===k?{k,d:-wlSort.d}:{k,d:-1};winLoss(it)}));}

function heat(it){const regs=[...new Set(it.map(i=>i.region||"Global"))];const cnt=(r,c)=>it.filter(i=>(i.region||"Global")===r&&i.co===c).length;
 regs.sort((a,b)=>COS.reduce((s,c)=>s+cnt(b,c),0)-COS.reduce((s,c)=>s+cnt(a,c),0));const mx=Math.max(1,...regs.flatMap(r=>COS.map(c=>cnt(r,c))));
 let s='<table><tr><th>Region</th>'+COS.filter(c=>active.has(c)).map(c=>`<th class="n" style="color:${CO[c].c}">${c}</th>`).join("")+'<th class="n">Total</th></tr>';
 regs.forEach(r=>{let t=0;s+=`<tr><td>${esc(r)}</td>`+COS.filter(c=>active.has(c)).map(c=>{const n=cnt(r,c);t+=n;return`<td class="n" style="background:rgba(45,212,191,${(n/mx*.75).toFixed(2)});color:${n?"#e6fffb":"#3a4a50"}">${n}</td>`}).join("")+`<td class="n">${t}</td></tr>`});
 $("c_heat").innerHTML=s+"</table>";}

function bids(){if(!D.bids.length){$("t_bids").innerHTML='<span class="muted">No data/fti_bids.csv yet. Add one (columns: date,operator,project,region,outcome,winner,value_usd_m) to see real FTI tender win/loss.</span>';return}
 const won=D.bids.filter(b=>/won/i.test(b.outcome)).length,lost=D.bids.filter(b=>/lost/i.test(b.outcome)).length;const lostTo={};D.bids.filter(b=>/lost/i.test(b.outcome)).forEach(b=>lostTo[b.winner||"Other"]=(lostTo[b.winner||"Other"]||0)+1);
 let s=`<p>Decided bids: <b>${won+lost}</b> · Won <b class="up">${won}</b> · Lost <b class="dn">${lost}</b> · Win-rate <b>${won+lost?Math.round(won/(won+lost)*100):0}%</b> · Lost to: ${Object.entries(lostTo).map(([k,v])=>`${esc(k)} ${v}`).join(", ")||"—"}</p>`;
 s+='<table><tr><th>Date</th><th>Operator</th><th>Project</th><th>Region</th><th>Outcome</th><th>Winner</th><th class="n">Value</th></tr>'+D.bids.map(b=>`<tr><td>${esc(b.date)}</td><td>${esc(b.operator)}</td><td>${esc(b.project)}</td><td>${esc(b.region)}</td><td class="${/won/i.test(b.outcome)?"up":/lost/i.test(b.outcome)?"dn":"muted"}">${esc(b.outcome)}</td><td>${esc(b.winner)}</td><td class="n">${fmt$(parseFloat(b.value_usd_m))}</td></tr>`).join("")+"</table>";
 $("t_bids").innerHTML=s;}

function review(){const r=D.items.filter(i=>i.review&&active.has(i.co)).slice(0,150);
 $("t_rev").innerHTML='<table><tr><th>Date</th><th>Co</th><th>Kind</th><th class="n">Conf.</th><th>Headline</th></tr>'+r.map(i=>`<tr><td>${esc(i.date)}</td><td style="color:${CO[i.co]?.c||"#fff"}">${esc(i.co)}</td><td><span class="pill">${esc(i.kind)}</span></td><td class="n">${(i.confidence??0).toFixed(2)}</td><td>${i.url?`<a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.scope)}</a>`:esc(i.scope)}</td></tr>`).join("")+(r.length?"":'<tr><td colspan="5" class="muted">Nothing to review.</td></tr>')+"</table>";}

function draw(){const cur=sel(0),prev=+$("period").value?sel(1).items:[];kpis(cur.items,prev);stacked(cur.qs,cur.items);share(cur.items,prev);scopeMix(cur.items);winLoss(cur.items);heat(cur.items);bids();review();}
["period","kind","conf"].forEach(id=>$(id).addEventListener("change",draw));chips();draw();
</script></body></html>
"""

if __name__ == "__main__":
    import enrich
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    data = json.load(open(config.AWARDS_DB_PATH, encoding="utf-8"))
    print(render(enrich.enrich(data, use_ai=False)))

# v2.1 patch applied

# v2.3 patch applied

# v2.5 patch applied
