"""
opportunities.py - SUBSEAWATCH v2.13: fifth tab "OPPORTUNITIES" (output/opportunities.html).

A project pipeline, not a headline list. Each project sits at one stage:
    Pre-FID -> Filed / approval -> FID taken -> Contracting -> Execution
and shows its next decision, scope, likely bidders (with reasons), TechnipFMC position and sources.

Your data (edit in Excel, keep CSV UTF-8):
    data/opportunities.csv          one row per project (stage, next milestone, scope, sources, TechnipFMC status ...)
    data/opportunity_bidders.csv    manual evidence per bidder (alliance, LOI, pre-FEED ...), with a reason + source
Computed on every run (nothing to maintain):
    * likely-bidder points = your manual evidence + tracked-award history (same operator 24m, same region 12m)
    * indicative scope fit  = your TechnipFMC capability scores in data/bid_matrix.csv
    * regional pressure     = your threat scores in data/bid_matrix.csv
    * new headlines per project and possible new opportunities from data/market_news.json + the award feed
Scores are evidence-based indicators, NOT win probabilities.
"""
import csv
import json
import logging
import os
import re
from datetime import date, datetime, timedelta

import config

log = logging.getLogger("opps")
OPP_CSV = os.path.join(config.DATA_DIR, "opportunities.csv")
BID_CSV = os.path.join(config.DATA_DIR, "opportunity_bidders.csv")
BIDMATRIX_CSV = os.path.join(config.DATA_DIR, "bid_matrix.csv")
MARKET_JSON = os.path.join(config.DATA_DIR, "market_news.json")
OUTPUT = os.path.join(config.OUTPUT_DIR, "opportunities.html")

STAGES = ["Pre-FID", "Filed / approval", "FID taken", "Contracting", "Execution"]
STATUSES = ["To assess", "Monitoring", "Pre-bid", "Bidding", "Won", "Lost", "No bid"]
REGIONS = {"NOR": "Norway / North Sea", "BRZ": "Brazil / Deepwater Americas", "WAF": "West Africa",
           "GoM": "Gulf of Mexico", "MEA": "Middle East & Asia Pacific", "Other": "Other regions"}
SHORT = ["NOR", "BRZ", "WAF", "GoM", "MEA"]               # = tech_intel.REGIONS order
TRACKED = {"FTI": "TechnipFMC", "SLB": "SLB / OneSubsea", "BH": "Baker Hughes", "S7": "Subsea7", "SAI": "Saipem"}
ALIASES = {"technipfmc": "FTI", "technip fmc": "FTI", "fti": "FTI", "slb": "SLB", "onesubsea": "SLB",
           "slb / onesubsea": "SLB", "baker hughes": "BH", "bh": "BH", "bkr": "BH", "subsea7": "S7",
           "subsea 7": "S7", "s7": "S7", "saipem": "SAI", "sai": "SAI", "spm": "SAI"}
THREAT_CO = {"AKSO": "Aker Solutions", "S7": "Subsea 7", "SLB": "SLB / OneSubsea", "BKR": "Baker Hughes",
             "SPM": "Saipem", "MDR": "McDermott"}
THREAT_LABEL = ["", "Minimal", "Limited", "Moderate", "Strong", "Dominant"]
SIGNAL_WEIGHTS = {"awarded_this_project": 5, "loi": 5, "alliance_framework": 4, "pre_feed_feed": 4,
                  "preferred_supplier": 3, "incumbent_in_field": 3, "local_presence": 2, "constraint": -2}
SIGNAL_TEXT = {"awarded_this_project": "Already awarded scope on this project", "loi": "Letter of intent",
               "alliance_framework": "Alliance / framework agreement", "pre_feed_feed": "Pre-FEED / FEED work",
               "preferred_supplier": "Selected / preferred supplier", "incumbent_in_field": "Incumbent in the field",
               "local_presence": "Local presence", "constraint": "Constraint / negative factor"}
TRIGGER = re.compile(r"final investment decision|\bfid\b|pre-feed|feed contract|feed study|front-end engineering|"
                     r"letter of intent|\bloi\b|sanction\w*|plan for development|\bpdo\b|concept select\w*|"
                     r"invitation to tender|\btender\b|notice to proceed", re.I)
SCOPE_DIMS = ["iEPCI", "SPS", "SURF", "Installation", "Services"]


# ------------------------------------------------------------------ helpers
def _read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh)]


def _num(v, default=None):
    try:
        return float(str(v).replace(",", ""))
    except Exception:
        return default


def _today():
    return date.today()


def period_end(s):
    """'2027' -> 2027-12-31 ; '2027-Q2' -> 2027-06-30 ; '2027-03' -> 2027-03-31 ; '2027-03-15' -> that day."""
    s = (s or "").strip()
    try:
        if re.fullmatch(r"\d{4}", s):
            return date(int(s), 12, 31)
        m = re.fullmatch(r"(\d{4})-Q([1-4])", s, re.I)
        if m:
            mo = int(m.group(2)) * 3
            return date(int(m.group(1)), mo, 31 if mo in (3, 12) else 30)
        m = re.fullmatch(r"(\d{4})-(\d{2})", s)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            return (date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1))
        return date.fromisoformat(s[:10])
    except Exception:
        return None


def period_x(s):
    """Decimal year for the timeline ('2027' -> 2027.5, '2027-Q2' -> 2027.375)."""
    s = (s or "").strip()
    if re.fullmatch(r"\d{4}", s):
        return int(s) + 0.5
    m = re.fullmatch(r"(\d{4})-Q([1-4])", s, re.I)
    if m:
        return int(m.group(1)) + (int(m.group(2)) - 0.5) / 4
    e = period_end(s)
    return (e.year + (e.timetuple().tm_yday - 1) / 366.0) if e else None


def company_key(name):
    n = (name or "").strip().lower()
    return ALIASES.get(n, (name or "").strip())


def _is_award(a):
    return a.get("kind", a.get("tag")) == "award"


def _days_ago(d):
    try:
        return (_today() - date.fromisoformat((d or "")[:10])).days
    except Exception:
        return 9999


def _region_code(text):
    try:
        import tech_intel
        i = tech_intel.region_of(text)
        return SHORT[i] if i is not None else None
    except Exception:
        return None


# ------------------------------------------------------------------ computed parts
def bidders_for(opp, manual, awards):
    pool = {}

    def add(company, signal, weight, reason, url="", computed=False):
        key = company_key(company)
        pool.setdefault(key, []).append({"signal": signal, "w": weight, "reason": reason, "url": url, "computed": computed})

    for r in manual:
        if r.get("id") != opp["id"] or not r.get("company"):
            continue
        sig = r.get("signal", "")
        w = _num(r.get("weight"), SIGNAL_WEIGHTS.get(sig, 1))
        add(r["company"], sig, w, r.get("reason") or SIGNAL_TEXT.get(sig, sig), r.get("source_url", ""))
    op = (opp.get("operator") or "").lower()
    code = opp.get("region")
    for c in TRACKED:
        pool.setdefault(c, [])
        if len(op) >= 3 and op not in ("—", "-"):
            n = sum(1 for a in awards if _is_award(a) and a.get("co") == c and _days_ago(a.get("date")) <= 730
                    and (op in (a.get("operator") or "").lower() or ((a.get("operator") or "").lower() in op and len(a.get("operator") or "") >= 3)))
            if n:
                add(c, "operator_history", min(3, n),
                    "%d tracked award%s from %s in the last 24 months" % (n, "s" if n > 1 else "", opp.get("operator")), "", True)
        if code in SHORT:
            n = sum(1 for a in awards if _is_award(a) and a.get("co") == c and _days_ago(a.get("date")) <= 365
                    and _region_code(a.get("region") or "") == code)
            if n >= 2:
                add(c, "region_history", min(2, n // 2),
                    "%d tracked awards in %s in the last 12 months" % (n, REGIONS[code]), "", True)
    out = []
    for key, sigs in pool.items():
        pts = round(sum(s["w"] for s in sigs), 1)
        level = "Very likely" if pts >= 7 else "Likely" if pts >= 4 else "Possible" if pts >= 2 else "No signal yet"
        out.append({"company": TRACKED.get(key, key), "code": key if key in TRACKED else "", "points": pts,
                    "level": level, "signals": sigs})
    out.sort(key=lambda x: (-x["points"], x["company"]))
    return out


def tfmc_view(opp, bm):
    tags = [t.strip() for t in (opp.get("scope_tags") or "").split(";") if t.strip() in SCOPE_DIMS]
    scores = {r["dimension"]: _num(r["score"]) for r in bm if r.get("kind") == "capability" and r.get("company") == "TFMC"}
    got = [scores[t] for t in tags if scores.get(t) is not None]
    fit = round(sum(got) / len(got), 1) if got else None
    thr = [r for r in bm if r.get("kind") == "threat" and r.get("region") == opp.get("region")]
    top = None
    if thr:
        mx = max(_num(r["score"], 0) for r in thr)
        names = [THREAT_CO.get(r["company"], r["company"]) for r in thr if _num(r["score"], 0) == mx]
        top = {"score": int(mx), "label": THREAT_LABEL[int(mx)] if 0 <= mx <= 5 else "", "who": names}
    return {"fit": fit, "fit_dims": tags, "pressure": top}


def _norm_kw(opp):
    return [k.strip().lower() for k in (opp.get("keywords") or opp.get("project", "")).split(";") if k.strip()]


def evidence(opps, items):
    """Headlines per project (newer than the project's last check) + possible new opportunities."""
    kws = {o["id"]: _norm_kw(o) for o in opps}
    matched_any = set()
    per = {o["id"]: [] for o in opps}
    for it in items:
        title = it.get("title") or it.get("scope") or ""
        low = title.lower()
        hit = False
        for o in opps:
            if any(k in low for k in kws[o["id"]]):
                hit = True
                since = o.get("as_of") or ""
                if (it.get("date") or "") > since or not since:
                    per[o["id"]].append({"date": it.get("date", ""), "title": title, "url": it.get("url", ""),
                                         "source": it.get("source", "")})
        if hit:
            matched_any.add(id(it))
    for k in per:
        seen, uniq = set(), []
        for e in sorted(per[k], key=lambda x: x["date"], reverse=True):
            if e["title"] not in seen:
                seen.add(e["title"])
                uniq.append(e)
        per[k] = uniq[:6]
    cands, seen = [], set()
    for it in sorted(items, key=lambda x: x.get("date", ""), reverse=True):
        title = it.get("title") or ""
        if id(it) in matched_any or not TRIGGER.search(title) or _days_ago(it.get("date")) > 30 or title in seen:
            continue
        seen.add(title)
        cands.append({"date": it.get("date", ""), "title": title, "url": it.get("url", ""),
                      "source": it.get("source", ""), "cat": it.get("cat", "")})
    return per, cands[:12]


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


# ------------------------------------------------------------------ v2.16: priority score + sourcing check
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


# ------------------------------------------------------------------ build + render
def build(awards=None):
    awards = awards if awards is not None else _load_json(config.AWARDS_DB_PATH)
    rows = _read_csv(OPP_CSV)
    manual, bm = _read_csv(BID_CSV), _read_csv(BIDMATRIX_CSV)
    news = _load_json(MARKET_JSON)
    feed = [{"title": a.get("scope") or a.get("project") or "", "url": a.get("url", ""), "date": a.get("date", ""),
             "source": a.get("source", "SUBSEAWATCH award feed"), "cat": "Award"} for a in awards if _is_award(a)]
    per, cands = evidence(rows, list(news) + feed)
    today = _today()
    opps = []
    for r in rows:
        if not r.get("id") or not r.get("project"):
            continue
        r["stage"] = r["stage"] if r.get("stage") in STAGES else "Pre-FID"
        r["region"] = r["region"] if r.get("region") in REGIONS else "Other"
        r["tfmc_status"] = r.get("tfmc_status") if r.get("tfmc_status") in STATUSES else "To assess"
        bids = bidders_for(r, manual, awards)
        age = _days_ago(r.get("as_of"))
        ne = period_end(r.get("next_date"))
        flags = []
        if age > 90:
            flags.append("Not re-checked for %d days (limit 90)" % age)
        if ne and ne < today and r["stage"] != "Execution":
            flags.append("Next-milestone date %s has passed - update the stage" % r["next_date"])
        due = period_end(r.get("tfmc_action_due"))
        if r.get("tfmc_action") and due and due < today:
            flags.append("TechnipFMC action overdue (%s)" % r["tfmc_action_due"])
        if r.get("confidence", "").lower() == "low":
            flags.append("Low confidence - verify stage and facts")
        r.update(bidders=bids, tfmc=tfmc_view(r, bm), evidence=per[r["id"]], flags=flags, age=age,
                 next_x=period_x(r.get("next_date")), oil_x=period_x(r.get("first_oil")),
                 next_end=ne.isoformat() if ne else "", top=bids[0] if bids else None)
        opps.append(r)
    rank_and_quality(opps, today)                              # v2.16
    return {"today": today.isoformat(), "stages": STAGES, "statuses": STATUSES, "regions": REGIONS,
            "opps": opps, "candidates": cands, "generated": datetime.now().strftime("%Y-%m-%d %H:%M")}


def render(awards=None, output_path=None):
    output_path = output_path or OUTPUT
    data = build(awards)
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", " ").replace("\u2029", " ")
    html = TEMPLATE.replace("__OPP_DATA__", payload)
    try:
        import generate_pages
        html = generate_pages.adopt_page(html, "opportunities", note="PROJECT PIPELINE · " + data["generated"])
    except Exception as exc:
        log.warning("shared nav/theme not applied (%s)", exc)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    log.info("Rendered opportunities (%d projects, %d candidates) -> %s", len(data["opps"]), len(data["candidates"]), output_path)
    return output_path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SUBSEAWATCH · Opportunities</title><link rel="icon" href="favicon.ico">
<style>
:root{--bg:#0a0f11;--panel:#0f1619;--line:#1d2a2f;--txt:#d7e3e6;--mut:#6f8a91;--acc:#2dd4bf;--warn:#f97316;--bad:#ef4444;--ok:#22c55e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:13px/1.45 ui-monospace,"JetBrains Mono",Consolas,monospace}
main{max-width:1280px;margin:0 auto;padding:18px 22px 40px}
.pagehead{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin-bottom:14px}.pagehead h1{margin:0;font-size:20px}.pagehead span{color:var(--mut);font-size:11px;letter-spacing:2px;text-transform:uppercase}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}.bar label{color:var(--mut);font-size:11px;letter-spacing:1px}
select,input[type=search],button{background:var(--panel);color:var(--txt);border:1px solid var(--line);padding:6px 10px;font:inherit;font-size:11px}
button{cursor:pointer;color:var(--mut)}button[aria-pressed=true],button:hover,button:focus-visible,select:focus-visible,input:focus-visible{color:var(--acc);border-color:var(--acc);outline:none}
input[type=search]{min-width:200px}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));border:1px solid var(--line);margin-bottom:16px}
.kpi{padding:12px 16px;border-right:1px solid var(--line)}.kpi:last-child{border-right:0}.kpi .l{color:var(--mut);font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.kpi .v{font:700 24px Georgia,serif;margin:5px 0 2px}.kpi .s{color:var(--mut);font-size:11px}
.card{background:var(--panel);border:1px solid var(--line);padding:14px 16px;margin-bottom:16px;min-width:0}.card h3{margin:0 0 4px;font-size:12px;letter-spacing:2px}.card .h{color:var(--mut);font-size:11px;margin-bottom:10px}
.board{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(210px,1fr);gap:10px;overflow-x:auto;padding-bottom:6px}.col{border:1px solid var(--line);min-height:90px}
.col h4{margin:0;padding:7px 9px;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;color:var(--mut);border-bottom:1px solid var(--line)}
.cardbtn{display:block;width:100%;text-align:left;border:0;border-bottom:1px solid var(--line);padding:8px 9px;color:var(--txt);background:transparent}
.cardbtn:hover,.cardbtn:focus-visible{background:#132026}.cardbtn small{display:block;color:var(--mut);font-size:11px}.dot{display:inline-block;width:8px;height:8px;margin-right:5px;border-radius:50%}
table{width:100%;border-collapse:collapse;font-size:12px}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:400;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;cursor:pointer;white-space:nowrap}
.scroll{overflow-x:auto}.pill{display:inline-block;padding:0 6px;border:1px solid var(--line);font-size:10px;margin:0 3px 2px 0;color:var(--mut)}
.lvl-Very{color:var(--ok);border-color:var(--ok)}.lvl-Likely{color:var(--acc);border-color:var(--acc)}.lvl-Possible{color:var(--warn);border-color:var(--warn)}
.up{color:var(--ok)}.dn{color:var(--bad)}.w{color:var(--warn)}.mut{color:var(--mut)}a{color:var(--acc)}
.track{display:flex;gap:3px;margin:8px 0}.track i{flex:1;height:6px;background:var(--line)}.track i.on{background:var(--acc)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px 18px;margin:10px 0}.facts b{display:block;color:var(--mut);font-weight:400;font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:16px}.bars{height:6px;background:var(--line);min-width:90px}.bars i{display:block;height:6px;background:var(--acc)}
ul.clean{margin:4px 0;padding-left:16px}ul.clean li{margin:3px 0}svg{width:100%;height:auto;display:block}svg text{fill:var(--mut);font:10px ui-monospace,monospace}
footer{color:var(--mut);font-size:11px;border-top:1px solid var(--line);padding-top:12px;margin-top:20px}
@media(max-width:600px){.two{grid-template-columns:1fr}}
</style></head><body>
<main>
<div class="pagehead"><h1>OPPORTUNITIES</h1><span>FIDs, tenders and likely bidders by region</span></div>
<div class="kpis" id="kpis"></div>
<div class="bar" role="group" aria-label="Filters"><label for="q">SEARCH</label><input id="q" type="search" placeholder="Project, operator, country, scope…">
 <label for="stage">STAGE</label><select id="stage"></select><label for="status">TECHNIPFMC</label><select id="status"></select>
 <label><input type="checkbox" id="exec"> include execution stage</label> <label><input type="checkbox" id="weak"> weak sourcing only</label><button type="button" id="csv">Download CSV</button></div>
<div class="bar" id="regs" role="group" aria-label="Region"></div>
<style>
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
<div class="card"><h3>STAGE BOARD</h3><div class="h">Where each project is in the sequence · select a project for details</div><div class="board" id="board"></div></div>
<div class="card"><h3>PROJECTS</h3><div class="h">Click a column header to sort</div><div class="scroll" id="table"></div></div>
<div class="card"><h3>TIMELINE</h3><div class="h">● next decision &nbsp; ◆ first oil / first gas · projects with a date only</div><div id="tl"></div></div>
<div class="card" id="detail" tabindex="-1" aria-live="polite"><h3>PROJECT DETAIL</h3><div class="mut">Select a project above.</div></div>
<div class="two"><div class="card"><h3>DATA TO REVIEW</h3><div class="h">Stale rows, passed dates, overdue actions, low-confidence facts</div><div id="review"></div></div>
<div class="card"><h3>POSSIBLE NEW OPPORTUNITIES</h3><div class="h">Last 30 days · headlines about FIDs, FEED, LOIs, PDOs or tenders that match no tracked project. To track one, add a row to data/opportunities.csv.</div><div id="cands"></div></div></div>
<footer>Internal · Confidential. Likely-bidder points are evidence-based indicators, not win probabilities. Most subsea tenders are not public; stages come from announcements, regulator filings and company releases - check each source link. Generated <span id="gen"></span></footer>
</main>
<script>
const D=__OPP_DATA__;
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const url=u=>/^https?:\/\//i.test(u||'')?esc(u):'#';
const link=(u,t)=>u?'<a href="'+url(u)+'" target="_blank" rel="noopener">'+esc(t||'source')+'</a>':esc(t||'');
const RC={NOR:'#60a5fa',BRZ:'#2dd4bf',WAF:'#f59e0b',GoM:'#a78bfa',MEA:'#f472b6',Other:'#6f8a91'};
const S={region:'All',stage:'',status:'',exec:false,weak:false,q:'',k:'next',d:1,sel:null};
$('gen').textContent=D.generated;
const sidx=s=>D.stages.indexOf(s);
const lvlCls=l=>l==='Very likely'?'lvl-Very':l==='Likely'?'lvl-Likely':l==='Possible'?'lvl-Possible':'';
const fmtUsd=m=>m>=1000?'$'+(m/1000).toFixed(1)+'B':'$'+Math.round(m)+'M';
function vis(){const q=S.q.toLowerCase();return D.opps.filter(o=>(S.exec||o.stage!=='Execution'||S.stage==='Execution')&&(S.region==='All'||o.region===S.region)&&(!S.stage||o.stage===S.stage)&&(!S.status||o.tfmc_status===S.status)&&(!S.weak||(o.srcq&&o.srcq.level==='Weak'))
 &&(!q||[o.project,o.operator,o.country,o.scope,o.stage_detail,o.next_milestone].join(' ').toLowerCase().includes(q)));}
function kpis(){const open=D.opps.filter(o=>o.stage!=='Execution'),now=new Date(D.today),yr=+D.today.slice(0,4)+1;
 const fid=open.filter(o=>/fid/i.test(o.next_milestone||'')&&['Pre-FID','Filed / approval'].includes(o.stage));
 const dated=fid.filter(o=>o.next_end&&o.next_end>=D.today&&o.next_end<=yr+'-12-31');
 const cap=open.filter(o=>o.capex_usd_m);const sum=cap.reduce((a,o)=>a+(+o.capex_usd_m||0),0);
 const nh=D.opps.reduce((a,o)=>a+o.evidence.length,0);
 const b=(l,v,s)=>'<div class="kpi"><div class="l">'+l+'</div><div class="v">'+v+'</div><div class="s">'+s+'</div></div>';
 $('kpis').innerHTML=b('Open projects',open.length,'before execution · '+D.opps.length+' tracked')
 +b('FIDs due by end-'+yr,dated.length,(fid.length-dated.length)+' more FID decisions, later or undated')
 +b('Disclosed capex',cap.length?fmtUsd(sum):'—',cap.length+' of '+open.length+' open projects disclose USD capex')
 +b('To assess for TechnipFMC',open.filter(o=>o.tfmc_status==='To assess').length,'no decision recorded yet')
 +b('To review',D.candidates.length+nh,D.candidates.length+' possible new · '+nh+' new headlines on tracked projects');}
function chips(){const rs=['All',...Object.keys(D.regions)];$('regs').innerHTML=rs.map(r=>'<button type="button" data-r="'+r+'" aria-pressed="'+(S.region===r)+'">'+(r==='All'?'All regions':esc(D.regions[r]))+'</button>').join('');
 $('regs').querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{S.region=b.dataset.r;draw();}));}
function board(l){const cols=D.stages.filter(s=>S.exec||s!=='Execution'||S.stage==='Execution');
 $('board').innerHTML=cols.map(s=>{const m=l.filter(o=>o.stage===s);return '<div class="col"><h4>'+esc(s)+' · '+m.length+'</h4>'+(m.map(o=>'<button type="button" class="cardbtn" data-id="'+esc(o.id)+'"><span class="dot" style="background:'+RC[o.region]+'"></span>'+esc(o.project)+'<small>'+esc(o.operator||'—')+' · '+esc(o.country||'')+'</small>'
  +(o.top&&o.top.level!=='No signal yet'?'<small>'+esc(o.top.company)+' · '+esc(o.top.level)+'</small>':'')+'</button>').join('')||'<div class="mut" style="padding:8px 9px">none</div>')+'</div>';}).join('');}
const KEY={project:o=>o.project.toLowerCase(),operator:o=>(o.operator||'').toLowerCase(),region:o=>D.regions[o.region],stage:o=>sidx(o.stage),next:o=>o.next_x==null?9999:o.next_x,oil:o=>o.oil_x==null?9999:o.oil_x,lead:o=>-(o.top?o.top.points:0),fit:o=>-(o.tfmc.fit||0)};
function table(l){const cols=[['project','Project'],['operator','Operator'],['region','Region'],['stage','Stage'],['next','Next decision'],['oil','First oil'],['lead','Likely lead'],['fit','TechnipFMC']];
 const f=KEY[S.k];const r=l.slice().sort((a,b)=>{const x=f(a),y=f(b);return(x<y?-1:x>y?1:0)*S.d;});
 $('table').innerHTML='<table><tr>'+cols.map(c=>'<th data-k="'+c[0]+'">'+c[1]+(S.k===c[0]?(S.d>0?' ▲':' ▼'):'')+'</th>').join('')+'</tr>'+(r.map(o=>'<tr><td><button type="button" class="cardbtn" style="padding:0;border:0" data-id="'+esc(o.id)+'">'+esc(o.project)+'</button>'+(o.flags.length?' <span class="w" title="'+esc(o.flags.join('; '))+'">⚑</span>':'')+srcDot(o)+'</td><td>'+esc(o.operator||'—')+'</td><td><span class="dot" style="background:'+RC[o.region]+'"></span>'+esc(D.regions[o.region])+'</td><td>'+esc(o.stage)+'</td><td>'+esc(o.next_milestone||'—')+(o.next_date?' <span class="mut">('+esc(o.next_date)+')</span>':'')+'</td><td>'+esc(o.first_oil||'—')+'</td><td>'+(o.top&&o.top.level!=='No signal yet'?esc(o.top.company)+' <span class="pill '+lvlCls(o.top.level)+'">'+esc(o.top.level)+'</span>':'<span class="mut">no signal yet</span>')+'</td><td>'+esc(o.tfmc_status)+(o.tfmc.fit?' <span class="mut">· fit '+o.tfmc.fit+'/5</span>':'')+'</td></tr>').join('')||'<tr><td colspan="8" class="mut">No projects match.</td></tr>')+'</table>';
 $('table').querySelectorAll('th').forEach(th=>th.addEventListener('click',()=>{const k=th.dataset.k;S.d=S.k===k?-S.d:1;S.k=k;draw();}));}
function timeline(l){const pts=l.filter(o=>o.next_x!=null||o.oil_x!=null).slice(0,28);if(!pts.length){$('tl').innerHTML='<div class="mut">No dated projects in this selection.</div>';return;}
 const xs=pts.flatMap(o=>[o.next_x,o.oil_x]).filter(x=>x!=null),y0=Math.floor(Math.min(...xs,+D.today.slice(0,4))),y1=Math.ceil(Math.max(...xs))+0,W=960,L=250,rh=22,H=pts.length*rh+26,X=x=>L+(x-y0)/(y1-y0)*(W-L-10);
 let s='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Timeline of next decisions and first oil">';
 for(let y=y0;y<=y1;y++)s+='<line x1="'+X(y)+'" x2="'+X(y)+'" y1="14" y2="'+(H-4)+'" stroke="#1d2a2f"/><text x="'+(X(y)+3)+'" y="10">'+y+'</text>';
 const tx=new Date(D.today),tn=tx.getFullYear()+(tx.getMonth())/12;s+='<line x1="'+X(tn)+'" x2="'+X(tn)+'" y1="14" y2="'+(H-4)+'" stroke="#f97316" stroke-dasharray="3 3"/>';
 pts.forEach((o,i)=>{const y=20+i*rh;s+='<text x="0" y="'+(y+8)+'">'+esc(o.project.slice(0,38))+'</text>';
  if(o.next_x!=null)s+='<circle cx="'+X(o.next_x)+'" cy="'+(y+5)+'" r="5" fill="'+RC[o.region]+'"><title>'+esc(o.project+' · '+(o.next_milestone||'next decision')+' · '+o.next_date)+'</title></circle>';
  if(o.oil_x!=null)s+='<polygon points="'+X(o.oil_x)+','+y+' '+(X(o.oil_x)+6)+','+(y+5)+' '+X(o.oil_x)+','+(y+10)+' '+(X(o.oil_x)-6)+','+(y+5)+'" fill="'+RC[o.region]+'" opacity=".6"><title>'+esc(o.project+' · first oil/gas '+o.first_oil)+'</title></polygon>';});
 $('tl').innerHTML=s+'</svg>';}
function detail(o){if(!o)return;const bm=o.bidders.filter(b=>b.points!==0||b.code==='FTI');const mx=Math.max(1,...bm.map(b=>b.points));
 const sg=b=>b.signals.length?'<ul class="clean">'+b.signals.map(s=>'<li>'+(s.computed?'<span class="mut">calc · </span>':'')+esc(s.reason)+' <span class="mut">('+(s.w>0?'+':'')+s.w+')</span> '+(s.url?link(s.url,'source'):'')+'</li>').join('')+'</ul>':'<span class="mut">No evidence recorded.</span>';
 const t=o.tfmc,facts=[['Scope',o.scope],['Water depth',o.water_depth_m?o.water_depth_m+' m':''],['Wells',o.wells],['Capex',o.capex_note||(o.capex_usd_m?fmtUsd(+o.capex_usd_m):'')],['First oil / gas',o.first_oil],['Confidence',o.confidence]].filter(f=>f[1]);
 $('detail').innerHTML='<h3>'+esc(o.project).toUpperCase()+'</h3><div class="h">'+esc(o.operator||'Operator not stated')+' · '+esc(o.country||'')+' · '+esc(D.regions[o.region])+'</div>'
 +'<div class="track" aria-label="Stage '+esc(o.stage)+'">'+D.stages.map((s,i)=>'<i class="'+(i<=sidx(o.stage)?'on':'')+'" title="'+esc(s)+'"></i>').join('')+'</div>'
 +'<div><b>'+esc(o.stage)+'</b>'+(o.stage_detail?' — '+esc(o.stage_detail):'')+'</div>'
 +'<div class="facts">'+facts.map(f=>'<div><b>'+f[0]+'</b>'+esc(f[1])+'</div>').join('')+'</div>'
 +'<div><b class="mut">NEXT DECISION</b> '+esc(o.next_milestone||'not stated')+(o.next_date?' · '+esc(o.next_date):' · date not known')+'</div>'
 +'<div class="two" style="margin-top:12px"><div><h3>LIKELY BIDDERS · WHY</h3><div class="scroll"><table><tr><th>Company</th><th>Points</th><th>Level</th></tr>'+bm.map(b=>'<tr><td>'+esc(b.company)+(b.code==='FTI'?' <span class="mut">(us)</span>':'')+'</td><td><div class="bars"><i style="width:'+Math.max(0,b.points/mx*100)+'%"></i></div>'+b.points+'</td><td><span class="pill '+lvlCls(b.level)+'">'+esc(b.level)+'</span></td></tr><tr><td colspan="3">'+sg(b)+'</td></tr>').join('')+'</table></div></div>'
 +'<div><h3>TECHNIPFMC POSITION</h3><ul class="clean"><li>Status: <b>'+esc(o.tfmc_status)+'</b></li>'
 +'<li>Indicative scope fit: '+(t.fit?'<b>'+t.fit+'/5</b> <span class="mut">(your TechnipFMC scores for '+esc(t.fit_dims.join(', '))+')</span>':'<span class="mut">not scored — add scope_tags</span>')+'</li>'
 +'<li>Regional pressure: '+(t.pressure?esc(t.pressure.who.join(', '))+' — '+esc(t.pressure.label)+' ('+t.pressure.score+'/5)':'<span class="mut">no bid-matrix scores for this region</span>')+'</li>'
 +'<li>Owner: '+esc(o.tfmc_owner||'—')+'</li><li>Next action: '+esc(o.tfmc_action||'—')+(o.tfmc_action_due?' · due '+esc(o.tfmc_action_due):'')+'</li></ul>'
 +(o.analyst_note?'<h3 style="margin-top:12px">ANALYST NOTE</h3><div>'+esc(o.analyst_note)+'</div>':'')
 +'<h3 style="margin-top:12px">NEW HEADLINES SINCE LAST CHECK</h3>'+(o.evidence.length?'<ul class="clean">'+o.evidence.map(e=>'<li><span class="mut">'+esc(e.date)+'</span> '+link(e.url,e.title)+' <span class="mut">'+esc(e.source)+'</span></li>').join('')+'</ul>':'<span class="mut">None.</span>')+'</div></div>'
 +srcBadge(o)+'<h3 style="margin-top:12px">SOURCE AND FRESHNESS</h3><div>'+link(o.source_url,o.source_name||'source')+' <span class="mut">· source dated '+esc(o.source_date||'?')+' · checked '+esc(o.as_of||'?')+' ('+o.age+' days ago)</span></div>'
 +(o.flags.length?'<ul class="clean w">'+o.flags.map(f=>'<li>'+esc(f)+'</li>').join('')+'</ul>':'');}
function review(){const f=D.opps.filter(o=>o.flags.length);$('review').innerHTML=f.length?'<ul class="clean">'+f.map(o=>'<li><button type="button" class="cardbtn" style="display:inline;width:auto;padding:0;border:0;color:var(--acc)" data-id="'+esc(o.id)+'">'+esc(o.project)+'</button> <span class="w">'+esc(o.flags.join(' · '))+'</span></li>').join('')+'</ul>':'<span class="mut">Nothing to review.</span>';
 $('cands').innerHTML=D.candidates.length?'<ul class="clean">'+D.candidates.map(c=>'<li><span class="mut">'+esc(c.date)+'</span> '+link(c.url,c.title)+' <span class="mut">'+esc(c.source)+'</span></li>').join('')+'</ul>':'<span class="mut">No unmatched headlines in the last 30 days.</span>';}
function csv(){const l=vis(),q=v=>'"'+String(v==null?'':v).replace(/"/g,'""')+'"';const h=['Project','Operator','Country','Region','Stage','Next decision','Date','First oil','Scope','Likely lead','Level','TechnipFMC status','Source'];
 const rows=l.map(o=>[o.project,o.operator,o.country,D.regions[o.region],o.stage,o.next_milestone,o.next_date,o.first_oil,o.scope,o.top?o.top.company:'',o.top?o.top.level:'',o.tfmc_status,o.source_url]);
 const b=new Blob(['\ufeff'+[h,...rows].map(r=>r.map(q).join(',')).join('\r\n')],{type:'text/csv'});const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='subseawatch-opportunities-'+D.today+'.csv';document.body.appendChild(a);a.click();a.remove();}
function pick(id){const o=D.opps.find(x=>x.id===id);S.sel=id;detail(o);const d=$('detail');d.scrollIntoView({behavior:'smooth',block:'start'});d.focus({preventScroll:true});}
const STC={'Pre-FID':'#60a5fa','Filed / approval':'#a78bfa','FID taken':'#f59e0b','Contracting':'#2dd4bf','Execution':'#3a4a50'};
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
function draw(){chips();const l=vis();board(l);table(l);timeline(l);top10();regsum();srcpanel();}
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-id]');if(b)pick(b.dataset.id);});
$('stage').innerHTML='<option value="">All stages</option>'+D.stages.map(s=>'<option>'+esc(s)+'</option>').join('');
$('status').innerHTML='<option value="">All</option>'+D.statuses.map(s=>'<option>'+esc(s)+'</option>').join('');
$('stage').addEventListener('change',e=>{S.stage=e.target.value;draw();});$('status').addEventListener('change',e=>{S.status=e.target.value;draw();});
$('exec').addEventListener('change',e=>{S.exec=e.target.checked;draw();});$('weak').addEventListener('change',e=>{S.weak=e.target.checked;draw();});$('q').addEventListener('input',e=>{S.q=e.target.value.trim();draw();});$('csv').addEventListener('click',csv);
kpis();review();draw();
</script></body></html>
"""


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    print(render())

# v2.13.2 applied

# v2.16 applied
