"""
help_page.py - SUBSEAWATCH v2.19: the HELP tab (output/help.html).

Built to teach by showing, not by long text, and to stay correct without anyone editing it:
  * "I want to ..." cards       question first -> which tab, what to click, one link
  * one card per tab            what it answers, what to look at, whether it updates by itself or needs you
  * LIVE data-health table      every data file: last updated, age, Fresh / Aging / Stale, how to update it
                                (computed from the content dates, so it is right on GitHub as well as on your PC)
  * worked score example        the #1 ranked opportunity today with its score broken into parts (live)
  * legend                      real sample badges: companies, levels, sourcing, stale / new
  * glossary and FAQ            searchable; one search box filters everything
Any tab in generate_pages.TABS that has no guide entry still gets a card, so a new tab never goes missing.
Python 3.8+. Everything is HTML-escaped; works without JavaScript except the search box.
"""
import csv
import html
import json
import logging
import os
from datetime import date, datetime

import config

log = logging.getLogger("help")
E = html.escape
OUTPUT = os.path.join(config.OUTPUT_DIR, "help.html")

# --------------------------------------------------------------------------- content
QUESTIONS = [
    ("See who just won a contract", "feed", "Left list - filter by company chip"),
    ("Check whether the Saipem7 merger has closed", "feed", "Red banner and the 5th number card"),
    ("See what is happening in subsea worldwide", "feed", "Right column - Subsea Market panel"),
    ("Compare competitors' market share over time", "analytics", "Market share table and quarterly chart"),
    ("See which operators favour which contractor", "analytics", "Win / loss vs TechnipFMC by operator"),
    ("Find out who is ahead in AI, digital twins or autonomy", "technology", "Maturity scorecard"),
    ("Judge how hard a region is", "bids", "Region tabs - threat scores and Score check"),
    ("Decide which upcoming projects to chase first", "opportunities", "Top 10 priority opportunities"),
    ("Find upcoming FIDs by region", "opportunities", "Regional summary and Timeline"),
    ("Check whether a project's facts can be trusted", "opportunities", "Sourcing check (Weak / Caution / OK)"),
    ("Make a bid / no-bid decision", "warroom", "Bid Scorecard - Score this, then adjust"),
    ("Test a delay or a price change", "warroom", "NPV & Schedule tab"),
]

TAB_GUIDE = {
    "feed": dict(
        purpose="Daily radar on the five competitors and the wider subsea market.",
        answers=["Who won what, where and for whom?", "What changed this week?", "What is the merger status?"],
        look=["Red banner = the one thing to know now", "Five number cards", "News list (left) and market panel (right)"],
        refresh="auto", you="data/watch_items.json (banner) and data/company_facts.json (TechnipFMC and Saipem7 figures)",
        tips=["Company colour = who it is about", "'Undisclosed' = value not stated", "'N outlets' = same story merged", "NEW = under 24 hours"]),
    "analytics": dict(
        purpose="Trends behind the news: who is winning, in what scope and where.",
        answers=["Is TechnipFMC gaining or losing share?", "Which scopes does each rival win?", "Which operators favour whom?"],
        look=["Awards per quarter", "Market share with change vs previous period", "Win / loss vs TechnipFMC by operator", "Review queue"],
        refresh="auto", you="Nothing - optional data/fti_bids.csv adds real tender win / loss",
        tips=["Filters: period, type, minimum confidence, company chips", "Change is hidden when the earlier period has too little data", "Value share counts only awards that state a value"]),
    "technology": dict(
        purpose="Expert technology report, kept honest by live headlines and a maturity scorecard.",
        answers=["Who leads in AI, digital twins, autonomy?", "Is a rival moving faster than we are?", "Which headlines suggest a level change?"],
        look=["Live signals table at the top", "Maturity scorecard: levels 0 to 4", "Evidence queue"],
        refresh="mixed", you="data/tech_scores.csv (levels) and data/report_meta.json (review date) - report text in pages/technology.html",
        tips=["Counts are headlines, not capability", "Arrow = level changed in the last 180 days", "Evidence queue never changes a level by itself"]),
    "bids": dict(
        purpose="Regional bid matrix: how strong each rival is in each region.",
        answers=["How hard is this region?", "Do the awards agree with my scores?", "Which operators favour which contractor?"],
        look=["Region tabs (NOR, BRZ, WAF, GoM, MEA)", "Threat score 1 to 5 per competitor", "Live regional activity", "Score check flags"],
        refresh="mixed", you="data/bid_matrix.csv (scores and review notes) and data/report_meta.json",
        tips=["Up arrow = rated low but winning here", "Down arrow = rated high but no awards seen (may be a news gap)", "Scores are your judgement, flags are evidence"]),
    "opportunities": dict(
        purpose="Pipeline of upcoming projects with next decision, likely bidders and a priority score.",
        answers=["What should we chase first?", "Which FIDs come next?", "Who is likely to bid, and why?"],
        look=["Top 10 priority", "Regional summary chart", "Stage board and table", "Sourcing check"],
        refresh="mixed", you="data/opportunities.csv and data/opportunity_bidders.csv (stages, dates, owner, action)",
        tips=["Score is a ranking aid, not a win probability", "Weak source = check before relying", "Flag icon = needs review"]),
    "warroom": dict(
        purpose="Working tool for bid / no-bid, NPV and schedule tests, basin intel and red-team traps.",
        answers=["Do we bid on this tender?", "What if the schedule slips?", "Which clarifications should we send?"],
        look=["Live Top 10 with Score this", "Presets, weights, knock-outs", "NPV & Schedule", "Fleet & Basin Intel"],
        refresh="mixed", you="Your scores in the browser; basin text in data/warroom_meta.json; baseline date after each review",
        tips=["Presets are starting points", "Saved cases stay in your browser only", "LIVE panels update, the written baseline does not"]),
    "help": dict(
        purpose="This page.", answers=["Where do I find it?", "Can I trust it?", "What do I have to update?"],
        look=["Search box", "Data health", "Legend"], refresh="auto", you="Nothing", tips=[]),
}

REFRESH_LABEL = {"auto": ("Updates by itself", "ok"), "mixed": ("Live panels + your input", "caution"), "you": ("You update it", "weak")}

GLOSSARY = [
    ("FID", "Final investment decision: the operator commits the money. Contracts follow."),
    ("FEED / pre-FEED", "Front-end engineering and design: the study stage before FID."),
    ("PDO", "Plan for development and operation: the Norwegian filing that precedes approval."),
    ("LOI / LNTP", "Letter of intent / limited notice to proceed: a contractor is chosen, the full award waits for FID."),
    ("EPC / EPCI", "Engineer, procure, construct (and install)."),
    ("iEPCI", "Integrated EPCI: one contractor delivers the whole subsea system. TechnipFMC's model."),
    ("SPS", "Subsea production system: trees, manifolds, controls."),
    ("Tree (XT)", "The valve assembly on top of a subsea well."),
    ("SURF", "Subsea umbilicals, risers and flowlines."),
    ("Umbilical", "A cable-hose bundle carrying power, signals and fluids to subsea equipment."),
    ("Flexibles", "Flexible pipe used for risers and flowlines."),
    ("Tie-back", "A subsea field linked to an existing platform or FPSO."),
    ("FPSO / FLNG", "Floating production, storage and offloading unit / floating LNG facility."),
    ("20K / HPHT", "20,000 psi, high-pressure high-temperature equipment."),
    ("Backlog", "Signed work not yet delivered or invoiced."),
    ("Inbound orders", "New contracts signed in a period."),
    ("TTM", "Trailing twelve months."),
    ("Frame agreement", "A long-term deal under which call-off orders are placed."),
    ("MEAT", "Most economically advantageous tender: price plus quality scoring."),
    ("CTO", "Configure-to-order: standardised subsea hardware assembled to order, shortening lead time."),
    ("NOC", "National oil company, for example Petrobras or Aramco."),
    ("LD", "Liquidated damages: contractual penalty for delay or shortfall."),
    ("NPV", "Net present value of the cash flows at a chosen discount rate."),
    ("Plateau", "The period of peak production."),
    ("Saipem7", "The planned combination of Saipem and Subsea7."),
    ("SIA", "Subsea Integration Alliance: SLB OneSubsea with Subsea7."),
    ("CADE", "Brazil's competition authority."),
    ("Pre-salt", "Deep Brazilian oil fields beneath a salt layer."),
    ("Threat score", "Your 1 to 5 rating of how strong a competitor is in a region."),
    ("Incumbency", "Which contractor an operator has been awarding work to."),
    ("Confidence", "How sure the data is about an item, 0 to 1 (news) or Low / Medium / High (projects)."),
]

FAQ = [
    ("Why does something say STALE?", "A hand-maintained file is older than its limit. The data-health table above names the file and how to update it."),
    ("An award or project I know about is missing.", "The feed is built from public headlines that name a tracked competitor. Add a project row to data/opportunities.csv; awards appear when a headline is published."),
    ("Why is a value 'Undisclosed'?", "Most contracts do not state a price. Value share and capex figures count only the ones that do, and say how many."),
    ("Why do two tabs show different numbers?", "They use different windows and filters. Analytics defaults to the last 8 quarters and confidence 0.6 or higher; the news feed lists everything."),
    ("Is the opportunity score a win probability?", "No. It ranks where to look first from timing, scope fit, size, openness and evidence quality."),
    ("How often does it refresh?", "News panels every 2 hours when the scheduled run works. GitHub can delay runs. The banner on the news feed turns red when it is over 12 hours."),
    ("Why 'TechnipFMC' and not 'FTI'?", "Pages show TechnipFMC. FTI is only the internal code used in the data."),
    ("How far can I trust the numbers?", "Fields are extracted from headlines by rules and AI, so treat them as first-pass. Every item links to its source: check it before external use."),
]

LEGEND_CO = [("TechnipFMC", "#2dd4bf"), ("SLB / OneSubsea", "#60a5fa"), ("Baker Hughes", "#a78bfa"), ("Subsea7", "#f59e0b"), ("Saipem", "#f472b6")]
STAGES = ["Pre-FID", "Filed / approval", "FID taken", "Contracting", "Execution"]

# --------------------------------------------------------------------------- data health
#            label, file, kind, used in, (aging, stale) days, how to update
SOURCES = [
    ("Awards feed", "awards.json", "auto", "News feed, Analytics, Bid matrix", (7, 21), "Automatic. If stale, check the Actions / pipeline run."),
    ("Subsea market news", "market_news.json", "auto", "News feed (right panel), War-Room", (3, 10), "Automatic. If stale, check the scheduled run."),
    ("Technology headlines", "tech_signals.json", "auto", "Technology", (14, 45), "Automatic. If stale, check the scheduled run."),
    ("Watch banner", "watch_items.json", "you", "News feed banner, War-Room", (20, 30), "Edit data/watch_items.json: text and as_of date. The newest headlines are added under the banner automatically."),
    ("Company figures", "company_facts.json", "auto", "News feed (backlog, Saipem7)", (110, 130), "Automatic from TechnipFMC's SEC earnings filings (needs repo variable SEC_CONTACT). If stale, read data/autopilot_log.json."),
    ("Technology scores", "report_meta.json:technology_reviewed", "you", "Technology", (120, 180), "Review data/tech_scores.csv, then set technology_reviewed in data/report_meta.json."),
    ("Bid matrix scores", "report_meta.json:bid_reviewed", "you", "Bid matrix, Opportunities", (120, 180), "Review data/bid_matrix.csv, then set bid_reviewed in data/report_meta.json."),
    ("Opportunity rows", "opportunities.csv", "you", "Opportunities, War-Room", (60, 90), "Re-check the oldest rows; update stage, dates and as_of in data/opportunities.csv."),
    ("War-Room baseline", "warroom_meta.json:baseline_date", "you", "War-Room", (60, 90), "Re-check the intel, then set baseline_date in data/warroom_meta.json."),
    ("Tender results (optional)", "fti_bids.csv", "you", "Analytics, Bid matrix", (90, 180), "Optional: add rows to data/fti_bids.csv when a tender is decided."),
]


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def _json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _rows(path):
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return None


def _latest(items, key, pick=max):
    ds = [x for x in (_d(i.get(key)) for i in items or [] if isinstance(i, dict)) if x]
    return (pick(ds), len(items)) if ds else (None, len(items or []))


def _measure(file, dd):
    """Return (date or None, detail, exists)."""
    name, _, field = file.partition(":")
    path = os.path.join(dd, name)
    if not os.path.exists(path):
        return None, "file not found", False
    if name in ("awards.json", "market_news.json", "tech_signals.json"):
        d, n = _latest(_json(path), "date")
        return d, "%d items, newest item" % n, True
    if name == "watch_items.json":
        d, n = _latest(_json(path), "as_of", min)
        return d, "%d item(s), oldest as_of" % n, True
    if name == "company_facts.json":
        try:
            import autopilot                           # v2.21: automatic TechnipFMC figures count too
            facts = autopilot.merged_facts(dd)
        except Exception:
            facts = _json(path) or {}
        d, n = _latest(list(facts.values()), "as_of", min)
        return d, "oldest as_of", True
    if name in ("report_meta.json", "warroom_meta.json"):
        v = (_json(path) or {}).get(field)
        return _d(v), field.replace("_", " "), True
    if name == "opportunities.csv":
        rows = [r for r in (_rows(path) or []) if r.get("stage") != "Execution"]
        d, n = _latest(rows, "as_of", min)
        return d, "%d open rows, oldest as_of" % n, True
    if name == "fti_bids.csv":
        d, n = _latest(_rows(path) or [], "date")
        return d, "%d rows, newest" % n, True
    return None, "", True


def health(data_dir=None, today=None):
    dd, today, out = data_dir or config.DATA_DIR, today or date.today(), []
    for label, file, kind, used, (aging, stale), howto in SOURCES:
        d, detail, exists = _measure(file, dd)
        age = (today - d).days if d else None
        if not exists:
            status = "Not set up"
        elif age is None:
            status = "Unknown"
        else:
            status = "Fresh" if age <= aging else "Aging" if age <= stale else "Stale"
        out.append(dict(label=label, file=file.split(":")[0], kind=kind, used=used, updated=d.isoformat() if d else "", age=age,
                        status=status, detail=detail, aging=aging, stale=stale, howto=howto))
    return out


# --------------------------------------------------------------------------- worked example
PART_LABEL = {"timing": "Timing", "fit": "Scope fit", "size": "Size", "open": "Openness", "evidence": "Evidence"}


def example(items=None, opps=None):
    """The #1 ranked opportunity with its score parts, or None if the priority score is not installed."""
    try:
        if opps is None:
            import opportunities
            opps = opportunities.build(items)["opps"]
        ranked = [o for o in opps if (o.get("priority") or {}).get("rank") == 1]
        if not ranked:
            return None
        o, p = ranked[0], ranked[0]["priority"]
        return {"project": o.get("project", ""), "score": p["score"], "parts": [
            {"name": PART_LABEL.get(k, k), "pts": v["pts"], "max": v["max"], "note": v["note"]} for k, v in p["parts"].items()]}
    except Exception as exc:
        log.info("worked example skipped (%s)", exc)
        return None


# --------------------------------------------------------------------------- build + render
def _tabs(tabs):
    if tabs is None:
        try:
            import generate_pages
            tabs = generate_pages.TABS
        except Exception:
            tabs = []
    return [(t[0], t[1], t[2]) for t in tabs]


def build(items=None, opps=None, today=None, tabs=None, data_dir=None):
    tabs = _tabs(tabs)
    keys = [k for k, _, _ in tabs]
    if "help" not in keys:
        tabs.append(("help", "HELP", "help.html"))
    return {"today": (today or date.today()).isoformat(), "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "tabs": tabs, "health": health(data_dir, today), "example": example(items, opps)}


def _pill(text, cls):
    return '<span class="pill %s">%s</span>' % (cls, E(text))


def _section_questions(d):
    href = dict((k, h) for k, _, h in d["tabs"])
    label = dict((k, l) for k, l, _ in d["tabs"])
    cards = "".join('<a class="q hl-item" href="%s" data-t="%s"><b>%s</b><span>%s &rarr; %s</span></a>'
                    % (E(href.get(k, "index.html")), E((q + " " + label.get(k, k) + " " + w).lower()), E(q), E(label.get(k, k)), E(w))
                    for q, k, w in QUESTIONS if k in href)
    return '<section><h2>I want to&hellip;</h2><div class="qgrid">%s</div></section>' % cards


def _section_tabs(d):
    cards = []
    for key, label, href in d["tabs"]:
        g = TAB_GUIDE.get(key, {})
        rl, rc = REFRESH_LABEL.get(g.get("refresh", "mixed"))
        ul = lambda xs: "<ul>%s</ul>" % "".join("<li>%s</li>" % E(x) for x in xs) if xs else ""
        body = ("<p class=\"lead\">%s</p>" % E(g.get("purpose", "No guide entry yet for this tab - see the tab itself."))
                + ("<h4>Answers</h4>" + ul(g.get("answers")) if g.get("answers") else "")
                + ("<h4>Look at</h4>" + ul(g.get("look")) if g.get("look") else "")
                + ("<h4>Read it like this</h4>" + ul(g.get("tips")) if g.get("tips") else "")
                + ("<h4>You maintain</h4><p>%s</p>" % E(g["you"]) if g.get("you") else ""))
        text = (label + " " + " ".join(str(v) for v in g.values())).lower()
        cards.append('<article class="tabcard hl-item" id="tab-%s" data-t="%s"><header><h3><a href="%s">%s</a></h3>%s</header>%s</article>'
                     % (E(key), E(text), E(href), E(label), _pill(rl, rc), body))
    return '<section><h2>The tabs</h2><div class="cards">%s</div></section>' % "".join(cards)


def _section_health(d):
    rows = []
    for h in d["health"]:
        cls = {"Fresh": "ok", "Aging": "caution", "Stale": "weak"}.get(h["status"], "")
        age = "%d days old" % h["age"] if h["age"] is not None else ""
        rows.append('<tr class="hl-item" data-t="%s"><td><b>%s</b><div class="m">%s</div></td><td>%s</td><td>%s%s</td><td>%s</td><td>%s</td><td class="m">%s</td></tr>'
                    % (E((h["label"] + " " + h["file"] + " " + h["used"] + " " + h["howto"]).lower()), E(h["label"]), E(h["file"]),
                       E("You" if h["kind"] == "you" else "Automatic"), E(h["updated"]) if h["updated"] else "&mdash;",
                       " <span class=\"m\">(%s)</span>" % age if h["age"] is not None else "", _pill(h["status"], cls),
                       E(h["used"]), E(h["howto"])))
    stale = sum(1 for h in d["health"] if h["status"] == "Stale")
    head = ('<div class="banner bad">%d of %d data sources are stale - fix the red rows first.</div>' % (stale, len(d["health"]))
            if stale else '<div class="banner ok">Nothing stale right now.</div>')
    return ('<section><h2>Data health <span class="m">live &middot; checked %s</span></h2>%s<div class="scroll"><table><thead><tr><th>Data</th><th>Who updates</th><th>Last updated</th>'
            '<th>Status</th><th>Used in</th><th>How to update</th></tr></thead><tbody>%s</tbody></table></div>'
            '<p class="m">Dates come from the data itself, not from file dates. Fresh / Aging / Stale limits differ by file: news-based data goes stale in days, hand-kept scores in months.</p></section>'
            % (E(d["generated"]), head, "".join(rows)))


def _section_example(d):
    ex = d["example"]
    if not ex:
        return ""
    bars = "".join('<tr><td>%s</td><td><div class="bar"><i style="width:%.0f%%"></i></div></td><td>%s / %s</td><td class="m">%s</td></tr>'
                   % (E(p["name"]), 100.0 * p["pts"] / p["max"], E("%g" % p["pts"]), E(str(p["max"])), E(p["note"])) for p in ex["parts"])
    return ('<section class="hl-item" data-t="score priority example opportunities rank"><h2>How a score is built <span class="m">live example</span></h2>'
            '<p>Today\'s #1 opportunity: <b>%s</b> scores <b>%s</b> out of 100.</p><div class="scroll"><table><thead><tr><th>Part</th><th></th><th>Points</th><th>Why</th></tr></thead>'
            '<tbody>%s</tbody></table></div><p class="m">Same method for every project. A ranking aid, not a win probability.</p></section>'
            % (E(ex["project"]), E("%.0f" % ex["score"]), bars))


def _section_legend():
    co = "".join('<span class="chip" style="border-color:%s;color:%s">%s</span>' % (c, c, E(n)) for n, c in LEGEND_CO)
    lv = "".join(_pill(t, c) for t, c in (("Very likely", "ok"), ("Likely", "ok"), ("Possible", "caution"), ("No signal yet", "")))
    sq = "".join(_pill(t, c) for t, c in (("OK", "ok"), ("Caution", "caution"), ("Weak", "weak")))
    st = "".join('<span class="step">%s</span>' % E(s) for s in STAGES)
    fl = _pill("NEW", "ok") + _pill("STALE", "weak") + _pill("Updated 1h ago", "ok") + '<span class="pill caution">&#9873; needs review</span>'
    rows = [("Company colours (every page)", co), ("Likely bidder level", lv), ("Source quality", sq), ("Project stages, left to right", st),
            ("Freshness flags", fl), ("Threat score", "1 Minimal &middot; 2 Limited &middot; 3 Moderate &middot; 4 Strong &middot; 5 Dominant"),
            ("Maturity level", "0 Absent &middot; 1 Exploring &middot; 2 Pilot &middot; 3 Deployed &middot; 4 Commercial / leading")]
    return ('<section class="hl-item" data-t="legend colour badge stale new level source stage threat maturity"><h2>Legend</h2><table><tbody>%s</tbody></table></section>'
            % "".join("<tr><td class=\"m\">%s</td><td>%s</td></tr>" % (E(a), b) for a, b in rows))


def _section_glossary():
    rows = "".join('<div class="g hl-item" data-t="%s"><dt>%s</dt><dd>%s</dd></div>' % (E((t + " " + x).lower()), E(t), E(x)) for t, x in GLOSSARY)
    return '<section><h2>Glossary</h2><dl class="gl">%s</dl></section>' % rows


def _section_faq():
    rows = "".join('<details class="hl-item" data-t="%s"><summary>%s</summary><p>%s</p></details>' % (E((q + " " + a).lower()), E(q), E(a)) for q, a in FAQ)
    return '<section><h2>Common questions</h2>%s</section>' % rows


def render(items=None, output_path=None, opps=None, today=None, tabs=None, data_dir=None):
    d = build(items, opps, today, tabs, data_dir)
    body = "".join([_section_questions(d), _section_tabs(d), _section_health(d), _section_example(d), _section_legend(), _section_glossary(), _section_faq()])
    page = TEMPLATE.replace("__BODY__", body).replace("__GENERATED__", E(d["generated"]))
    try:
        import generate_pages
        page = generate_pages.adopt_page(page, "help", note="SELF-SERVICE GUIDE · " + d["generated"])
    except Exception as exc:
        log.warning("shared nav/theme not applied (%s)", exc)
    output_path = output_path or OUTPUT
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(page)
    log.info("Rendered help page -> %s", output_path)
    return output_path


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SUBSEAWATCH · Help</title><link rel="icon" href="favicon.ico">
<style>
:root{--bg:#0a0f11;--panel:#0f1619;--line:#1d2a2f;--txt:#d7e3e6;--mut:#6f8a91;--acc:#2dd4bf;--warn:#f97316;--bad:#ef4444;--ok:#22c55e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:13px/1.5 ui-monospace,"JetBrains Mono",Consolas,monospace}
main{max-width:1180px;margin:0 auto;padding:18px 22px 50px}h1{margin:0 0 4px;font-size:22px}h2{font-size:13px;letter-spacing:2px;text-transform:uppercase;margin:26px 0 10px;border-bottom:1px solid var(--line);padding-bottom:6px}
h3{margin:0;font-size:14px}h4{margin:10px 0 3px;font-size:10px;letter-spacing:1.5px;text-transform:uppercase;color:var(--mut);font-weight:400}
a{color:var(--acc)}.m{color:var(--mut);font-size:11px;font-weight:400;letter-spacing:0;text-transform:none}p{margin:4px 0}ul{margin:2px 0;padding-left:16px}li{margin:2px 0}
.find{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0 4px}.find input{flex:1;min-width:240px;background:var(--panel);color:var(--txt);border:1px solid var(--line);padding:9px 12px;font:inherit}
.find input:focus-visible{outline:none;border-color:var(--acc)}#hlcount{color:var(--mut);font-size:11px}
.qgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:10px}.q{display:block;text-decoration:none;color:var(--txt);background:var(--panel);border:1px solid var(--line);padding:10px 12px}
.q:hover,.q:focus-visible{border-color:var(--acc);outline:none}.q b{display:block;margin-bottom:3px}.q span{color:var(--mut);font-size:11px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:12px}.tabcard{background:var(--panel);border:1px solid var(--line);padding:12px 14px;min-width:0}
.tabcard header{display:flex;justify-content:space-between;gap:8px;align-items:center}.tabcard a{text-decoration:none}.lead{font-weight:700}
.pill{display:inline-block;padding:0 7px;border:1px solid var(--line);font-size:10px;letter-spacing:.5px;color:var(--mut);margin:0 4px 2px 0;white-space:nowrap}
.pill.ok{color:var(--ok);border-color:var(--ok)}.pill.caution{color:var(--warn);border-color:var(--warn)}.pill.weak{color:var(--bad);border-color:var(--bad)}
.chip{display:inline-block;border:1px solid;padding:1px 8px;margin:0 6px 4px 0}.step{display:inline-block;border:1px solid var(--line);padding:1px 8px;margin:0 2px 2px 0}.step:not(:last-child):after{content:"\2192";margin-left:8px;color:var(--mut)}
table{width:100%;border-collapse:collapse}th,td{padding:7px 9px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{color:var(--mut);font-weight:400;font-size:10px;letter-spacing:1.5px;text-transform:uppercase}
.scroll{overflow-x:auto}.bar{height:7px;background:var(--line);min-width:120px}.bar i{display:block;height:7px;background:var(--acc)}
.banner{border:1px solid;padding:9px 12px;margin:6px 0 10px}.banner.ok{border-color:var(--ok);color:var(--ok)}.banner.bad{border-color:var(--bad);color:var(--bad)}
.gl{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:2px 24px;margin:0}.g{padding:6px 0;border-bottom:1px solid var(--line)}dt{font-weight:700;color:var(--acc)}dd{margin:2px 0 0;color:var(--txt)}
details{border:1px solid var(--line);background:var(--panel);margin:6px 0;padding:8px 12px}summary{cursor:pointer;font-weight:700}summary:focus-visible{outline:2px solid var(--acc)}
.hl-hide{display:none!important}footer{color:var(--mut);font-size:11px;border-top:1px solid var(--line);margin-top:30px;padding-top:12px}
</style></head><body><main>
<h1>HELP</h1><div class="m">Find it, read it, trust it. Page built __GENERATED__</div>
<div class="find"><label for="hlq" class="m">SEARCH THIS PAGE</label><input id="hlq" type="search" placeholder="Try: backlog, stale, FID, score, merger, Brazil&hellip;" autocomplete="off"><span id="hlcount" aria-live="polite"></span></div>
__BODY__
<footer>SUBSEAWATCH &middot; internal and confidential &middot; fields are first-pass extractions from public headlines: check the source link before external use.</footer>
</main>
<script>
(function(){var q=document.getElementById('hlq'),c=document.getElementById('hlcount'),it=[].slice.call(document.querySelectorAll('.hl-item'));
function go(){var v=q.value.trim().toLowerCase(),n=0;it.forEach(function(e){var hit=!v||(e.getAttribute('data-t')||e.textContent).toLowerCase().indexOf(v)>=0;e.classList.toggle('hl-hide',!hit);if(hit)n++;});
c.textContent=v?n+' match'+(n===1?'':'es'):'';}q.addEventListener('input',go);})();
</script></body></html>
"""

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    print(render())
