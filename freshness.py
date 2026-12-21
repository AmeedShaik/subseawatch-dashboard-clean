"""
freshness.py - SUBSEAWATCH v2.20: keep the dashboard honestly fresh, and say so when it is not.

Four layers (each catches what the previous one cannot):
  1. HEARTBEAT   data/run_status.json records the last scrape that actually returned items.
                 (A run that falls back to --no-scrape still deploys and shows "Updated Xh ago" - the heartbeat tells the truth.)
  2. VIEW-TIME CHECK   every page carries a small status chip ("DATA FRESH" / "2 STALE" / "SCRAPE LATE 9h" / "UPDATES STOPPED?").
                 Status is recomputed in the browser when the page is OPENED, from embedded dates - so a page left on the server
                 after the schedule died cannot keep saying "Fresh". The HELP data-health table and the news badge use the same rule.
  3. UPDATE PROMPTS   headlines that mean a hand-kept file is now out of date (merger approvals, TechnipFMC quarterly results).
  4. ALERT       `python freshness.py check --md freshness.md` exits 3 when something needs attention; the workflow then opens ONE
                 GitHub issue (assigned to you), keeps it updated, and closes it when everything is fresh again.
Never edits your data. Never breaks a build: if anything here fails, pages are published unchanged.   Python 3.8+.
"""
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone

import config

log = logging.getLogger("fresh")
STATUS_PATH = os.path.join(config.DATA_DIR, "run_status.json")
SCRAPE_OK_H, SCRAPE_LATE_H, PAGE_OLD_H = 6, 12, 12        # scheduled every 2 h; GitHub may delay, so allow 3 missed runs before "late"
MARK = "<!--sw-fresh-->"

MERGER_RE = re.compile(r"saipem7|saipem.{0,50}subsea ?7|subsea ?7.{0,50}saipem", re.I)
MERGER_EVENT_RE = re.compile(r"approv|clear|complet|clos(?:e|ing)|antitrust|competition|\bcade\b|accc|european commission|long-?stop|divest", re.I)
RESULTS_RE = re.compile(r"technipfmc.{0,80}(?:quarter|q[1-4]).{0,40}results", re.I)
RESULTS_EXCLUDE_RE = re.compile(r"conference call|to announce|will announce|webcast|earnings release and", re.I)


# ------------------------------------------------------------------ time + files
def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(s):
    try:
        return datetime.strptime(str(s), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _day(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _read(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


# ------------------------------------------------------------------ 1. heartbeat
def record_scrape(n_items, path=None, now=None):
    """Called by run_pipeline right after the scrape. n_items = number of raw items fetched (0 = the scrape got nothing)."""
    path, now = path or STATUS_PATH, now or _now()
    s = _read(path, {})
    s = s if isinstance(s, dict) else {}
    s["last_run"] = _iso(now)
    n = int(n_items or 0)
    if n > 0:
        s["last_scrape"], s["last_scrape_items"], s["failed_runs"] = _iso(now), n, 0
    else:
        s["last_scrape_items"], s["failed_runs"] = 0, int(s.get("failed_runs", 0)) + 1
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=1)
    return s


def scrape_state(status=None, now=None):
    now = now or _now()
    st = status if isinstance(status, dict) else _read(STATUS_PATH, {})
    last = _parse(st.get("last_scrape", ""))
    if not last:
        return {"level": "unknown", "hours": None, "items": None, "failed_runs": int(st.get("failed_runs", 0) or 0), "last": None}
    h = (now - last).total_seconds() / 3600.0
    return {"level": "ok" if h <= SCRAPE_OK_H else "late" if h <= SCRAPE_LATE_H else "stale", "hours": round(h, 1),
            "items": st.get("last_scrape_items"), "failed_runs": int(st.get("failed_runs", 0) or 0), "last": st.get("last_scrape")}


# ------------------------------------------------------------------ 3. update prompts
def _headlines(awards, news):
    for a in awards or []:
        yield (a.get("date", ""), a.get("scope") or a.get("project") or "", a.get("url", ""))
    for n in news or []:
        yield (n.get("date", ""), n.get("title", ""), n.get("url", ""))


def _hits(heads, since, test):
    out, seen = [], set()
    for d, t, u in sorted(heads, key=lambda x: x[0], reverse=True):
        if d > since and t not in seen and test(t):
            seen.add(t)
            out.append({"date": d, "title": t, "url": u})
    return out[:3]


def prompts(awards=None, news=None, watch=None, facts=None, opps=None):
    """Hand-kept files that newer headlines say are out of date. Suggestions only - nothing is changed."""
    heads, out = list(_headlines(awards, news)), []
    for w in watch or []:
        if not MERGER_RE.search(" ".join(str(w.get(k, "")) for k in ("title", "text"))) or not w.get("as_of"):
            continue
        ev = _hits(heads, str(w["as_of"])[:10], lambda t: MERGER_RE.search(t) and MERGER_EVENT_RE.search(t))
        if ev:
            out.append({"kind": "update", "file": "data/watch_items.json", "item": w.get("title", ""),
                        "why": "Headlines about the Saipem7 merger are newer than this banner (as of %s)." % str(w["as_of"])[:10],
                        "action": "Read them, then update the text and as_of date.", "evidence": ev})
    fti = (facts or {}).get("fti") or {}
    if fti.get("as_of"):
        ev = _hits(heads, str(fti["as_of"])[:10], lambda t: RESULTS_RE.search(t) and not RESULTS_EXCLUDE_RE.search(t))
        if ev:
            out.append({"kind": "update", "file": "data/company_facts.json", "item": "TechnipFMC quarterly figures",
                        "why": "A newer TechnipFMC results headline exists than the figures here (as of %s)." % str(fti["as_of"])[:10],
                        "action": "Update backlog, inbound orders and guidance, the period and the as_of date.", "evidence": ev})
    n = [o for o in (opps or []) if o.get("evidence")]
    if n:
        out.append({"kind": "fyi", "file": "data/opportunities.csv", "item": "%d tracked project(s)" % len(n),
                    "why": "New headlines since each project was last checked: " + ", ".join(o.get("project", "") for o in n[:5]) + ("..." if len(n) > 5 else ""),
                    "action": "Open OPPORTUNITIES, read the headlines, update stage / dates / as_of.", "evidence": []})
    return out


# ------------------------------------------------------------------ report + alert text
def _facts_for(dd):
    """company_facts.json plus the automatic TechnipFMC block when it is newer (v2.21)."""
    try:
        import autopilot
        return autopilot.merged_facts(dd)
    except Exception:
        return _read(os.path.join(dd, "company_facts.json"), {})


def report(today=None, now=None, data_dir=None, opps=None, rows=None):
    now = now or _now()
    today = today or now.date()
    dd = data_dir or config.DATA_DIR
    if rows is None:
        import help_page
        rows = help_page.health(dd, today)
    scr = scrape_state(_read(os.path.join(dd, "run_status.json"), {}), now)
    watch, facts = _read(os.path.join(dd, "watch_items.json"), []), _facts_for(dd)
    pr = prompts(_read(os.path.join(dd, "awards.json"), []), _read(os.path.join(dd, "market_news.json"), []),
                 watch if isinstance(watch, list) else [], facts if isinstance(facts, dict) else {}, opps)
    problems = []
    for r in rows:
        if r["status"] == "Stale":
            problems.append({"what": "%s is %s days old (limit %s)" % (r["label"], r["age"], r["stale"]), "fix": r["howto"], "file": r["file"]})
    if scr["level"] in ("late", "stale"):
        problems.append({"what": "No scrape has returned data for %.0f hours (last good scrape %s; %d failed run(s) since)" % (scr["hours"], scr["last"], scr["failed_runs"]),
                         "fix": "Open the latest Actions run, find the 'Fetch news' step and read its log. Re-run the workflow. If there are no recent runs at all, the schedule may be disabled: Actions tab > Enable workflow.",
                         "file": "run_status.json"})
    elif scr["level"] == "unknown":
        pass                                                        # not recorded yet (first run after v2.20) - not a problem
    return {"generated": _iso(now), "today": str(today), "scrape": scr, "rows": rows, "problems": problems,
            "aging": [r for r in rows if r["status"] == "Aging"], "prompts": pr}


def needs_attention(rep):
    return bool(rep["problems"] or any(p["kind"] == "update" for p in rep["prompts"]))


def markdown(rep):
    L = ["## SUBSEAWATCH data needs attention", "", "_Checked %s (UTC). This issue updates itself and closes when everything is fresh._" % rep["generated"], ""]
    if rep["problems"]:
        L += ["### Out of date", ""]
        for p in rep["problems"]:
            L += ["- [ ] **%s**" % p["what"], "  - Fix: %s" % p["fix"]]
        L.append("")
    ups = [p for p in rep["prompts"] if p["kind"] == "update"]
    if ups:
        L += ["### Newer news says these need an update", ""]
        for p in ups:
            L += ["- [ ] **%s** (`%s`) - %s %s" % (p["item"], p["file"], p["why"], p["action"])]
            L += ["  - [%s](%s) (%s)" % (e["title"][:110], e["url"] or "#", e["date"]) for e in p["evidence"]]
        L.append("")
    if rep["aging"]:
        L += ["### Coming due soon", ""] + ["- %s - %s days old. %s" % (r["label"], r["age"], r["howto"]) for r in rep["aging"]] + [""]
    fyi = [p for p in rep["prompts"] if p["kind"] == "fyi"]
    if fyi:
        L += ["### For information", ""] + ["- %s: %s" % (p["item"], p["why"]) for p in fyi] + [""]
    s = rep["scrape"]
    L.append("Last successful scrape: %s (%s items)" % (s["last"] or "not recorded yet", s["items"] if s["items"] is not None else "?"))
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ 2. view-time chip (every page)
_CACHE = {}


def reset_cache():
    _CACHE.clear()


def _payload(now=None, rows=None):
    now = now or _now()
    key = (config.DATA_DIR, now.strftime("%Y-%m-%dT%H"))
    if rows is not None or key not in _CACHE:
        rep = report(now=now, rows=rows)
        _CACHE[key] = {"built": _iso(now), "last": rep["scrape"]["last"], "limits": {"ok": SCRAPE_OK_H, "late": SCRAPE_LATE_H, "page": PAGE_OLD_H},
                       "updates": sum(1 for p in rep["prompts"] if p["kind"] == "update"),
                       "rows": [{"l": r["label"], "u": r["updated"], "a": r["aging"], "s": r["stale"], "b": r["status"]} for r in rep["rows"]]}
    return _CACHE[key]


def chip(html, now=None, rows=None):
    """Add the status chip + view-time recalculation to a page. Idempotent. Never raises."""
    if MARK in html:
        return html
    try:
        data = json.dumps(_payload(now, rows), ensure_ascii=False).replace("</", "<\\/").replace("\u2028", " ").replace("\u2029", " ")
    except Exception as exc:
        log.warning("freshness chip skipped (%s)", exc)
        return html
    html = html.replace("<section><h2>Data health", '<section id="health"><h2>Data health', 1)
    block = MARK + CSS + "<script>window.SW_FRESH=" + data + ";</script><script>" + JS + "</script>"
    i = html.lower().rfind("</body>")
    return html[:i] + block + "\n" + html[i:] if i >= 0 else html + block


CSS = """<style>
.sw-fresh-chip{margin-left:12px;font:700 10px/1 var(--sw-mono,ui-monospace,Consolas,monospace);letter-spacing:1px;text-transform:uppercase;text-decoration:none;
 padding:4px 8px;border:1px solid #22c55e;color:#22c55e;white-space:nowrap}
.sw-fresh-chip.caution{border-color:#f97316;color:#f97316}.sw-fresh-chip.bad{border-color:#ef4444;color:#ef4444}
.sw-fresh-chip:focus-visible,.sw-fresh-chip:hover{outline:none;background:rgba(255,255,255,.06)}
.sw-fresh-line{margin:6px 0 10px;font-size:12px;color:var(--mut,#6f8a91)}.sw-fresh-line b{color:var(--txt,#d7e3e6)}
</style>"""

JS = r"""
(function(){
var F=window.SW_FRESH;if(!F)return;
var DAY=864e5,HOUR=36e5;
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]});}
function stat(r,now){if(!r.u)return r.b;var t=Date.parse(r.u+'T00:00:00Z');if(isNaN(t))return 'Unknown';var d=Math.floor((now-t)/DAY);return d<=r.a?'Fresh':d<=r.s?'Aging':'Stale';}
function ageOf(r,now){var t=Date.parse(r.u+'T00:00:00Z');return isNaN(t)?null:Math.floor((now-t)/DAY);}
function compute(){
 var now=Date.now(),st=0,ag=0,rows=F.rows.map(function(r){var s=stat(r,now);if(s==='Stale')st++;if(s==='Aging')ag++;return{r:r,s:s,age:r.u?ageOf(r,now):null};});
 var built=Date.parse(F.built),pageH=isNaN(built)?0:Math.floor((now-built)/HOUR);
 var last=F.last?Date.parse(F.last):NaN,scrH=isNaN(last)?null:Math.floor((now-last)/HOUR);
 var cls='',txt='DATA FRESH';
 if(pageH>F.limits.page){cls='bad';txt='UPDATES STOPPED? PAGE BUILT '+pageH+'H AGO';}
 else if(scrH!==null&&scrH>F.limits.late){cls='bad';txt='SCRAPE STALE '+scrH+'H';}
 else if(scrH!==null&&scrH>F.limits.ok){cls='caution';txt='SCRAPE LATE '+scrH+'H';}
 else if(st){cls='bad';txt=st+' STALE';}
 else if(F.updates){cls='caution';txt=F.updates+' UPDATE'+(F.updates>1?'S':'')+' DUE';}
 else if(ag){cls='caution';txt=ag+' AGING';}
 return{rows:rows,cls:cls,txt:txt,pageH:pageH,scrH:scrH,st:st,ag:ag};
}
function draw(){
 var c=compute(),nav=document.querySelector('.sw-nav'),el=document.getElementById('swFreshChip');
 if(!el){el=document.createElement('a');el.id='swFreshChip';el.href='help.html#health';el.setAttribute('role','status');
  if(nav)nav.appendChild(el);else{el.style.cssText='position:fixed;top:8px;right:8px;z-index:1001;background:#0a0f11';document.body.appendChild(el);}}
 el.className='sw-fresh-chip '+c.cls;el.textContent=c.txt;
 el.title='Page built '+c.pageH+'h ago'+(c.scrH!==null?' - last successful scrape '+c.scrH+'h ago':'')+' - '+c.st+' stale, '+c.ag+' aging. Select for details.';
 var sec=document.getElementById('health');
 if(sec){
  var trs=sec.querySelectorAll('tbody tr');
  c.rows.forEach(function(x,i){var tr=trs[i];if(!tr||tr.cells.length<4)return;
   if(x.r.u)tr.cells[2].innerHTML=esc(x.r.u)+(x.age!==null?' <span class="m">('+x.age+' days old)</span>':'');
   tr.cells[3].innerHTML='<span class="pill '+(x.s==='Fresh'?'ok':x.s==='Aging'?'caution':x.s==='Stale'?'weak':'')+'">'+esc(x.s)+'</span>';});
  var b=sec.querySelector('.banner');
  if(b){b.className='banner '+(c.st?'bad':'ok');b.textContent=c.st?c.st+' of '+F.rows.length+' data sources are stale - fix the red rows first.':'Nothing stale right now.';}
  var line=document.getElementById('swFreshLine');
  if(!line){line=document.createElement('div');line.id='swFreshLine';line.className='sw-fresh-line';var h=sec.querySelector('h2');if(h&&h.parentNode)h.parentNode.insertBefore(line,h.nextSibling);}
  line.innerHTML='Last successful scrape: <b>'+(c.scrH===null?'not recorded yet':c.scrH+' h ago')+'</b> &middot; this page was built <b>'+c.pageH+' h ago</b>'
   +(c.pageH>F.limits.page?' &middot; <b style="color:#ef4444">the scheduled update may have stopped (Actions tab)</b>':'')+' &middot; status recalculated when you opened the page';
 }
 var fr=document.getElementById('swFresh');
 if(fr&&c.scrH!==null){var late=c.scrH>F.limits.late;fr.className='sw-fresh '+(late?'bad':'ok');fr.textContent=late?'STALE \u00b7 last data refresh '+c.scrH+'h ago':'Data refreshed '+(c.scrH<1?'<1':c.scrH)+'h ago';}
}
window.addEventListener('load',draw);
document.addEventListener('visibilitychange',function(){if(!document.hidden)draw();});
setInterval(draw,600000);
})();
"""


# ------------------------------------------------------------------ CLI
def main(argv):
    md = None
    if "--md" in argv:
        md = argv[argv.index("--md") + 1]
    if not argv or argv[0] != "check":
        print("usage: python freshness.py check [--md freshness.md]")
        return 2
    try:
        rep = report()
        text, need = markdown(rep), needs_attention(rep)
    except Exception as exc:                                       # the check itself failed: say so instead of staying silent
        text, need, rep = "## SUBSEAWATCH freshness check failed\n\n%s\n" % exc, True, None
    if md:
        with open(md, "w", encoding="utf-8") as fh:
            fh.write(text)
    if rep is not None:
        print("Freshness: %d problem(s), %d update prompt(s), %d aging; last scrape %s" % (
            len(rep["problems"]), sum(1 for p in rep["prompts"] if p["kind"] == "update"), len(rep["aging"]), rep["scrape"]["last"] or "not recorded"))
        for p in rep["problems"]:
            print("  PROBLEM:", p["what"])
    else:
        print(text)
    return 3 if need else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    sys.exit(main(sys.argv[1:]))
