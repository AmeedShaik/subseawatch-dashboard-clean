"""
scorecards.py - SUBSEAWATCH v2.6: data-driven scores for BID MATRIX and TECHNOLOGY.

BID MATRIX
  data/bid_matrix.csv   your threat + capability scores (edit here, not in the HTML)
  -> page uses these scores; "SCORE CHECK" panel per region:
     * review flags where live awards disagree with your rating
     * analyst review notes from the CSV
     * operator incumbency (who each operator awarded work to, 24 months)

TECHNOLOGY
  data/tech_scores.csv  maturity level per company x topic (0 Absent .. 4 Commercial/Leading)
  -> "MATURITY SCORECARD" with change arrows, 90-day momentum + 12-month sparklines
     from data/tech_signals.json, and an EVIDENCE QUEUE of headlines suggesting a level
     change. Approve a change by editing tech_scores.csv (set level, since, prev_level).

data/report_meta.json  {"technology_reviewed": "YYYY-MM-DD", "bid_reviewed": "YYYY-MM-DD"}
"""
import csv
import html
import json
import logging
import os
from datetime import date

import config
import tech_intel as T

log = logging.getLogger("scorecards")
E = html.escape
BID_CSV = os.path.join(config.DATA_DIR, "bid_matrix.csv")
TECH_CSV = os.path.join(config.DATA_DIR, "tech_scores.csv")
META = os.path.join(config.DATA_DIR, "report_meta.json")
SHORT = ["NOR", "BRZ", "WAF", "GoM", "MEA"]          # same order as tech_intel.REGIONS
PAGE2AWARD = {"SLB": "SLB", "BKR": "BH", "SPM": "SAI", "S7": "S7"}
THREAT = ["", "Minimal", "Limited", "Moderate", "Strong", "Dominant"]
LEVEL = ["Absent", "Exploring", "Pilot", "Deployed", "Commercial / Leading"]
CO2SIG = {"TechnipFMC": "FTI", "SLB": "SLB", "Baker Hughes": "BH", "Subsea 7": "S7", "Aker Solutions": "AKSO"}
TOPIC2SIG = {"AI / Agentic Platform": "agentic", "Digital Twin": "digital-twin",
             "Autonomous ROV/AUV": "autonomous", "Quantum Computing": "quantum"}
VERB_LEVEL = [(("pilot", "trial", "test", "prototype", "qualif"), 2),
              (("deploy", "install", "first ", "goes live", "operational", "rolls out"), 3),
              (("commercial", "contract", "order", "award", "launch", "agreement"), 4)]
CSS = """<style>
.swc{font:13px/1.5 var(--sw-mono,Consolas,monospace);color:#d7e3e6;background:#0b1316;border:1px solid #1d2a2f;
 border-left:3px solid #f59e0b;margin:18px auto;padding:14px 18px;max-width:1200px;box-sizing:border-box}
.swc h4{margin:0 0 4px;font-size:11px;letter-spacing:2px;color:#f59e0b}.swc .m{color:#6f8a91;font-size:11px;margin-bottom:8px}
.swc table{width:100%;border-collapse:collapse;font-size:12px}.swc th,.swc td{padding:5px 8px;border-bottom:1px solid #1d2a2f;text-align:left;vertical-align:top}
.swc th{color:#6f8a91;font-weight:400;font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.swc .x{overflow-x:auto}.swc ul{margin:0;padding-left:16px}.swc li{margin:3px 0}
.swc .up{color:#22c55e}.swc .dn{color:#ef4444}.swc .w{color:#f97316}.swc a{color:#7dd3fc}
.swc .lv{display:inline-block;min-width:14px;text-align:center;border:1px solid #2a3a40;padding:0 4px;margin-right:4px}
</style>"""


def _read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _meta():
    try:
        with open(META, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _fmt(d):
    try:
        return date.fromisoformat(d).strftime("%d %b %Y").upper()
    except Exception:
        return d or "NOT SET"


def _int(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


# ------------------------------------------------------------------ BID MATRIX
def bid_overrides(rows):
    caps, threats = {}, {}
    for r in rows:
        if r.get("kind") == "capability" and r.get("dimension"):
            caps.setdefault(r["company"], {})[r["dimension"]] = _int(r["score"])
        elif r.get("kind") == "threat" and r.get("region"):
            threats.setdefault(r["region"], []).append({"id": r["company"], "threat": _int(r["score"]), "note": r.get("note", "")})
    for t in threats.values():
        t.sort(key=lambda x: -x["threat"])
    return {"caps": caps, "threats": threats}


def bid_checks(rows, awards, reviewed):
    awards = [a for a in awards if a.get("kind", a.get("tag")) == "award"]
    out = []
    for i, short in enumerate(SHORT):
        reg = [a for a in awards if T.region_of(a.get("region")) == i]
        n12 = lambda c: sum(1 for a in reg if a.get("co") == c and T._days_ago(a.get("date", "")) <= 365)
        n24 = lambda c: sum(1 for a in reg if a.get("co") == c and T._days_ago(a.get("date", "")) <= 730)
        flags = []
        for r in rows:
            if r.get("kind") != "threat" or r.get("region") != short or r["company"] not in PAGE2AWARD:
                continue
            c, s = PAGE2AWARD[r["company"]], _int(r["score"])
            if s <= 2 and n12(c) >= 3:
                flags.append(("up", "%s rated %s, but won %d tracked awards here in 12 months — consider raising"
                              % (r["company"], THREAT[s], n12(c))))
            if s >= 4 and n24(c) == 0:
                flags.append(("dn", "%s rated %s, but no tracked awards here in 24 months — check (may be a news-coverage gap)"
                              % (r["company"], THREAT[s])))
        for r in rows:
            if r.get("analyst_review") and (r.get("region") in ("", short)):
                flags.append(("w", "%s %s: %s" % (r["company"], r.get("dimension") or "threat", r["analyst_review"])))
        if T._days_ago(reviewed or "1900-01-01") > 180:
            flags.append(("w", "Scores last reviewed %s — over 6 months ago" % _fmt(reviewed)))
        inc = {}
        for a in reg:
            op = a.get("operator")
            if op in (None, "", "—") or T._days_ago(a.get("date", "")) > 730:
                continue
            inc.setdefault(op, {}).setdefault(a["co"], [0, ""])
            inc[op][a["co"]][0] += 1
            inc[op][a["co"]][1] = max(inc[op][a["co"]][1], a.get("date", ""))
        incl = sorted(inc.items(), key=lambda x: -sum(v[0] for v in x[1].values()))[:6]
        out.append({"flags": flags, "inc": [[op, sorted(([c, v[0], v[1]] for c, v in d.items()), key=lambda x: -x[1])] for op, d in incl]})
    return out


BID_JS = r"""<script>
(function(){const C=__SWC__,COL=__COL__;const root=document.getElementById('sw-score-bid');if(!root)return;
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function draw(i){const r=C[i]||C[0];
 const fl=r.flags.length?'<ul>'+r.flags.map(f=>'<li class="'+f[0]+'">'+(f[0]=='up'?'▲ ':f[0]=='dn'?'▼ ':'! ')+esc(f[1])+'</li>').join('')+'</ul>':'<div class="m">No conflicts between your scores and the award data.</div>';
 const inc=r.inc.length?'<table><tr><th>Operator</th><th>Awarded to (24 months · latest)</th></tr>'+r.inc.map(o=>'<tr><td>'+esc(o[0])+'</td><td>'+o[1].map(c=>'<span style="color:'+(COL[c[0]]||'#fff')+'">'+esc(c[0])+'</span> '+c[1]+' <span class="m">('+esc(c[2])+')</span>').join(' · ')+'</td></tr>').join('')+'</table>':'<div class="m">No operator-named awards tracked in this region yet.</div>';
 root.innerHTML='<h4>SCORE CHECK · REVIEW FLAGS</h4><div class="m">Your scores (data/bid_matrix.csv) compared with tracked awards</div>'+fl+'<h4 style="margin-top:12px">OPERATOR INCUMBENCY</h4>'+inc;}
let cur=0;draw(cur);document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('.tab[data-i]');if(b){cur=+b.dataset.i;draw(cur);}});})();
</script>"""


def inject_bid(page_html, awards, stamp):
    rows, meta = _read_csv(BID_CSV), _meta()
    reviewed = meta.get("bid_reviewed", "")
    page_html = page_html.replace("__SW_BID_REVIEWED__", E(_fmt(reviewed)))
    if not rows:
        log.warning("bid_matrix.csv missing - page keeps its built-in scores")
        return page_html
    ovr = json.dumps(bid_overrides(rows), ensure_ascii=False).replace("</", "<\\/")
    checks = json.dumps(bid_checks(rows, awards, reviewed), ensure_ascii=False).replace("</", "<\\/")
    page_html = page_html.replace("</head>", CSS + "<script>window.SW_OVR=" + ovr + ";</script>\n</head>", 1)
    anchor = 'id="sw-live-bid"></div>'
    panel = '<div class="swc" id="sw-score-bid"></div>'
    if anchor in page_html:
        page_html = page_html.replace(anchor, anchor + "\n" + panel, 1)
    else:
        page_html = page_html.replace('<div class="body" id="body"></div>', '<div class="body" id="body"></div>\n' + panel, 1)
    js = BID_JS.replace("__SWC__", checks).replace("__COL__", json.dumps(T.COLORS))
    return page_html.replace("</body>", js + "\n</body>", 1)


# ------------------------------------------------------------------ TECHNOLOGY
def _spark(counts):
    mx = max(counts) or 1
    pts = " ".join("%d,%d" % (i * 6, 16 - int(14 * c / mx)) for i, c in enumerate(counts))
    return '<svg width="72" height="18" viewBox="0 0 72 18" aria-hidden="true"><polyline fill="none" stroke="#2dd4bf" stroke-width="1.5" points="%s"/></svg>' % pts


def momentum(db, co, topic):
    sig = [s for s in db if s["co"] == co and s["topic"] == topic]
    a = sum(1 for s in sig if T._days_ago(s["date"]) <= 90)
    b = sum(1 for s in sig if 90 < T._days_ago(s["date"]) <= 180)
    months = [sum(1 for s in sig if 30 * (11 - m) <= T._days_ago(s["date"]) < 30 * (12 - m)) for m in range(12)]
    return a, b, months


def evidence_queue(rows, db, days=45):
    cur = {(r["company"], r["topic"]): _int(r["level"]) for r in rows}
    q = []
    for s in db:
        if T._days_ago(s["date"]) > days:
            continue
        co = next((k for k, v in CO2SIG.items() if v == s["co"]), None)
        topic = next((k for k, v in TOPIC2SIG.items() if v == s["topic"]), None)
        if not co or not topic:
            continue
        t, sug = s["title"].lower(), 0
        for words, lvl in VERB_LEVEL:
            if any(w in t for w in words):
                sug = max(sug, lvl)
        now = cur.get((co, topic), 0)
        if sug > now:
            q.append((s["date"], co, topic, now, sug, s))
    q.sort(key=lambda x: x[0], reverse=True)
    return q[:15]


def tech_panel(rows, db, reviewed, stamp):
    topics = list(dict.fromkeys(r["topic"] for r in rows))
    cos = list(dict.fromkeys(r["company"] for r in rows))
    by = {(r["company"], r["topic"]): r for r in rows}
    head = "".join("<th>%s</th>" % E(t) for t in topics)
    body = ""
    for c in cos:
        cells = ""
        for t in topics:
            r = by.get((c, t))
            if not r:
                cells += '<td class="m">n/a</td>'
                continue
            lv, prev = _int(r["level"]), r.get("prev_level", "")
            arrow = ""
            if prev != "" and T._days_ago(r.get("since", "")) <= 180:
                arrow = ' <span class="up">▲</span>' if lv > _int(prev) else (' <span class="dn">▼</span>' if lv < _int(prev) else "")
            mom = ""
            if c in CO2SIG and t in TOPIC2SIG:
                a, b, months = momentum(db, CO2SIG[c], TOPIC2SIG[t])
                d = a - b
                mom = '<br>%s <span class="%s">%d (%+d)</span>' % (_spark(months), "up" if d > 0 else "dn" if d < 0 else "m", a, d)
            cells += '<td title="%s"><span class="lv">%d</span>%s%s%s</td>' % (
                E(r.get("evidence") or LEVEL[min(lv, 4)]), lv, E(r.get("label") or LEVEL[min(lv, 4)]), arrow, mom)
        body += "<tr><td><b>%s</b></td>%s</tr>" % (E(c), cells)
    q = evidence_queue(rows, db)
    ql = "".join('<li>%s · <b>%s</b> · %s: %s → <span class="up">%s</span> — <a href="%s" target="_blank" rel="noopener">%s</a></li>'
                 % (E(d), E(c), E(t), LEVEL[n], LEVEL[s], E(x["url"]), E(x["title"])) for d, c, t, n, s, x in q)
    ql = "<ul>%s</ul>" % ql if ql else '<div class="m">No headlines in the last 45 days suggest a level change.</div>'
    return ('<div class="swc" id="sw-scorecard"><h4>MATURITY SCORECARD · DATA-DRIVEN</h4>'
            '<div class="m">Levels from data/tech_scores.csv (0 Absent · 1 Exploring · 2 Pilot · 3 Deployed · 4 Commercial/Leading) · '
            'scores reviewed %s · ▲▼ = changed in last 180 days · sparkline = 12-month headline activity, number = last 90 days (Δ vs previous 90) · updated %s</div>'
            '<div class="x"><table><tr><th>Company</th>%s</tr>%s</table></div>'
            '<h4 style="margin-top:12px">EVIDENCE QUEUE · NEEDS YOUR APPROVAL</h4>'
            '<div class="m">Headlines suggesting a higher level. To approve: edit data/tech_scores.csv (level, since, prev_level, evidence). Nothing changes automatically.</div>%s</div>'
            % (E(_fmt(reviewed)), E(stamp), head, body, ql))


def inject_tech(page_html, db, stamp):
    rows, meta = _read_csv(TECH_CSV), _meta()
    reviewed = meta.get("technology_reviewed", "")
    page_html = page_html.replace("__SW_TECH_REVIEWED__", E(_fmt(reviewed)))
    if not rows:
        log.warning("tech_scores.csv missing - scorecard skipped")
        return page_html
    page_html = page_html.replace("</head>", CSS + "\n</head>", 1)
    panel = tech_panel(rows, db, reviewed, stamp)
    anchor = '<table class="comp-table" style="margin-top:28px">'
    if anchor in page_html:
        return page_html.replace(anchor, panel + "\n" + anchor, 1)
    return page_html.replace('<section class="section" id="competitors">', '<section class="section" id="competitors">\n' + panel, 1)
