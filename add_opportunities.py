"""
add_opportunities.py - SUBSEAWATCH v2.14: adds researched projects and fixes stale rows in
data/opportunities.csv and data/opportunity_bidders.csv.   Research date: 2026-12-19.

Run from the repo folder (sw-repo):
    python add_opportunities.py --dry-run     # shows what would change, writes nothing
    python add_opportunities.py               # writes (after making a timestamped .bak copy of each file)

Rules (your own work is protected):
  * NEW project ids are added.   EXISTING ids are updated, but never your columns:
      tfmc_status (only changed from "To assess"/blank), tfmc_owner, tfmc_action, tfmc_action_due,
      and an analyst_note you have edited.
  * Bidder rows are added only if (id, company, signal) is not already there; one obsolete row is replaced.
  * Every row is checked (stage, region, status, scope tags, date formats) before anything is written.
Safe to run again: a second run changes nothing.
"""
import csv, os, re, shutil, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OPP = os.path.join(HERE, "data", "opportunities.csv")
BID = os.path.join(HERE, "data", "opportunity_bidders.csv")
STAGES = ["Pre-FID", "Filed / approval", "FID taken", "Contracting", "Execution"]
REGIONS = ["NOR", "BRZ", "WAF", "GoM", "MEA", "Other"]
STATUSES = ["To assess", "Monitoring", "Pre-bid", "Bidding", "Won", "Lost", "No bid"]
SCOPE = {"iEPCI", "SPS", "SURF", "Installation", "Services"}
SIGNALS = {"awarded_this_project", "loi", "alliance_framework", "pre_feed_feed", "preferred_supplier",
           "incumbent_in_field", "local_presence", "constraint"}
DATE_OK = re.compile(r"^(\d{4}|\d{4}-Q[1-4]|\d{4}-\d{2}|\d{4}-\d{2}-\d{2})?$")
USER_COLS = {"tfmc_status", "tfmc_owner", "tfmc_action", "tfmc_action_due"}
OLD_LONGTAIL_NOTE = "OneSubsea umbilical award taken from SUBSEAWATCH award-feed headlines, not from the source above."
TODAY = "2026-12-19"
COLS = ["id", "project", "operator", "country", "region", "stage", "stage_detail", "next_milestone", "next_date",
        "first_oil", "scope", "scope_tags", "water_depth_m", "wells", "capex_usd_m", "capex_note", "keywords",
        "tfmc_status", "tfmc_owner", "tfmc_action", "tfmc_action_due", "source_name", "source_url", "source_date",
        "as_of", "confidence", "analyst_note"]

PROJECTS = [
    dict(id="longtail", project="Longtail", operator="ExxonMobil", country="Guyana", region="BRZ", stage="Contracting",
         stage_detail="FID 12 Nov 2026 (US$12.5B). TechnipFMC awarded the subsea production system and flexible risers on 19 Nov 2026; SBM Offshore builds, installs and operates the FPSO; Saipem holds the separate subsea EPCI scope",
         next_milestone="Remaining contract awards (not stated in sources)", next_date="", first_oil="2030",
         scope="Gas-condensate development: 45 subsea wells; FPSO for 1.2 Bcf/d gas and up to 250,000 bpd condensate in ~1,750 m of water",
         scope_tags="SPS;SURF;Installation", water_depth_m="1750", wells="45", capex_usd_m="12500", capex_note="$12.5B",
         keywords="longtail", tfmc_status="Won",
         source_name="TechnipFMC news release, 19 Nov 2026",
         source_url="https://www.technipfmc.com/en/investors/financial-news-releases/press-release/technipfmc-awarded-subsea-contracts-for-exxonmobil-guyana-s-longtail-project/",
         source_date="2026-11-19", confidence="high",
         analyst_note="TechnipFMC awards: subsea production system (a 'large' contract = USD 500M-1B by TechnipFMC's own definition) and flexible production risers ('significant' = USD 75-250M); both were booked in inbound orders in prior quarters. Saipem's scope value (USD 1-1.5B) is an estimate from a secondary source (Discovery Alert, 23 Nov 2026). The SLB OneSubsea umbilical award comes from SUBSEAWATCH award-feed headlines and is unverified."),
    dict(id="gjoa-subsea", project="Gjøa Subsea Projects (Ofelia, Gjøa Nord, Cerisa)", operator="Vår Energi", country="Norway",
         region="NOR", stage="FID taken",
         stage_detail="FID 25 Jun 2026; PDO for Ofelia and Gjøa Nord submitted to the Ministry of Energy (approval timing not stated)",
         next_milestone="PDO approval and subsea contract awards", next_date="", first_oil="2027-Q3",
         scope="Three subsea tie-backs to the Gjøa and Duva infrastructure (~76 MMboe gross). Cerisa first production Q3 2027; Ofelia and Gjøa Nord H2 2028. 'Project factory' approach: standardised subsea solutions, coordinated drilling and installation campaigns",
         scope_tags="SPS;SURF;Installation", keywords="gjøa;gjoa;ofelia;cerisa", tfmc_status="To assess",
         source_name="Vår Energi release, 25 Jun 2026",
         source_url="https://news.cision.com/var-energi-asa/r/var-energi-asa-submits-plan-for-development-and-operations-for-the-gjoa-subsea-projects,c4367124",
         source_date="2026-06-25", confidence="high",
         analyst_note="Contractors are not named in the sources. Vår Energi says it will draw on existing supplier collaborations - find out who holds its frame agreements before assuming an open tender."),
    dict(id="seap", project="Sergipe Deepwater (SEAP I and II)", operator="Petrobras", country="Brazil", region="BRZ",
         stage="Contracting",
         stage_detail="SEAP II FID Dec 2025; SEAP I FID 13 Apr 2026; SBM Offshore FPSO contracts (P-81 and P-87, build-operate-transfer) reported signed 29 May 2026",
         next_milestone="Subsea scope contracts (wells, subsea infrastructure, gas export pipeline) - awards not stated in sources",
         next_date="", first_oil="2030",
         scope="Two FPSOs (up to 240,000 bpd oil and 22 million m3/d gas); 32 wells with subsea infrastructure; 134-km gas export pipeline. SEAP II first oil 2030 and gas 2031; SEAP I follows after Petrobras' 2026-30 plan horizon",
         scope_tags="SPS;SURF;Installation", water_depth_m="2500", wells="32", capex_note="> R$60 billion (both modules)",
         keywords="sergipe;seap i;seap ii", tfmc_status="To assess",
         source_name="Petrobras Agency, 13 Apr 2026",
         source_url="https://agencia.petrobras.com.br/w/negocio/petrobras-aprova-novos-investimentos-em-seap-e-avan%C3%A7a-na-contrata%C3%A7%C3%A3o-de-duas-plataformas-para-a-bacia-sergipe-alagoas",
         source_date="2026-04-13", confidence="medium",
         analyst_note="Contract signing date and the ~2,500 m water depth come from a secondary source (Blackridge Research). Find out who holds the subsea (SPS and SURF) scopes."),
    dict(id="hammerhead", project="Hammerhead", operator="ExxonMobil", country="Guyana", region="BRZ", stage="Execution",
         stage_detail="FID Sept 2025; MODEC FPSO (Seatrium topside integration); Saipem holds the SURF contract",
         next_milestone="Start-up", next_date="2029", first_oil="2029",
         scope="FPSO of ~150,000 bpd in ~1,025 m of water; 18 production and injection wells",
         scope_tags="SPS;SURF", water_depth_m="1025", wells="18", capex_usd_m="6800", capex_note="$6.8B",
         keywords="hammerhead", tfmc_status="To assess",
         source_name="EPC Intel, 23 Sep 2025",
         source_url="https://epcintel.com/insight/exxonmobil-sanctions-68-billion-hammerhead-project-offshore-guyana-55",
         source_date="2025-09-23", confidence="high",
         analyst_note="Subsea production system supplier is not named in the sources."),
    dict(id="cronos", project="Cronos", operator="Eni", country="Cyprus", region="MEA", stage="Execution",
         stage_detail="FID 28 Jul 2026; main EPC and drilling contracts signed (announced 26 Oct 2026): floating control unit, transportation and installation, sealines, subsea production system, flexible lines, umbilicals, onshore line, rig",
         next_milestone="Start-up (H1 2028)", next_date="2028-Q2", first_oil="2028-Q2",
         scope="Subsea tie-back of a >3 Tcf (GIIP) gas field to Egypt's Zohr facilities and the Damietta LNG plant; plateau up to 500 mmscf/d",
         scope_tags="SPS;SURF;Installation", keywords="cronos", tfmc_status="To assess",
         source_name="Eni press release, 26 Oct 2026",
         source_url="https://www.eni.com/en-IT/media/press-release/2026/10/pr-eni-launches-execution-phase-cronos-project.html",
         source_date="2026-10-26", confidence="high",
         analyst_note="McDermott holds a 'substantial' (USD 500-750M) subsea contract (project management, engineering, procurement, installation support). Eni's release does not name the subsea production system, flexibles or umbilicals suppliers - find out who won them."),
]

BIDDERS = [  # id, company, signal, reason, source_url
    ("longtail", "TechnipFMC", "awarded_this_project", "Subsea production system (Subsea 2.0 trees, manifolds, controls) and flexible production risers awarded 19 Nov 2026",
     "https://www.technipfmc.com/en/investors/financial-news-releases/press-release/technipfmc-awarded-subsea-contracts-for-exxonmobil-guyana-s-longtail-project/"),
    ("longtail", "SBM Offshore", "awarded_this_project", "Awarded the FPSO: build and install, then operate for an initial 10 years",
     "https://www.offshore-mag.com/regional-reports/latin-america/news/55419775/exxonmobil-exxonmobil-launches-uaru-and-awards-major-longtail-contracts"),
    ("seap", "SBM Offshore", "awarded_this_project", "Two FPSOs (P-81 and P-87) on a build-operate-transfer basis",
     "https://agencia.petrobras.com.br/w/negocio/petrobras-aprova-novos-investimentos-em-seap-e-avan%C3%A7a-na-contrata%C3%A7%C3%A3o-de-duas-plataformas-para-a-bacia-sergipe-alagoas"),
    ("hammerhead", "MODEC", "awarded_this_project", "Awarded the FPSO contract",
     "https://epcintel.com/insight/exxonmobil-sanctions-68-billion-hammerhead-project-offshore-guyana-55"),
    ("hammerhead", "Saipem", "awarded_this_project", "Secured the SURF (umbilicals, risers, flowlines) contract",
     "https://epcintel.com/insight/exxonmobil-sanctions-68-billion-hammerhead-project-offshore-guyana-55"),
    ("cronos", "McDermott", "awarded_this_project", "Substantial subsea contract (USD 500-750M): project management, engineering, procurement and installation support; first subsea award from Eni",
     "https://www.mcdermott.com/press-release-detail/123078/mcdermott-awarded-subsea-contract-cronos-development-cyprus"),
]
OBSOLETE_BIDDERS = [("longtail", "SBM Offshore", "pre_feed_feed")]     # superseded by the award above


def validate(r):
    errs = []
    if r["stage"] not in STAGES: errs.append("stage")
    if r["region"] not in REGIONS: errs.append("region")
    if r.get("tfmc_status") and r["tfmc_status"] not in STATUSES: errs.append("tfmc_status")
    for t in filter(None, r.get("scope_tags", "").split(";")):
        if t not in SCOPE: errs.append("scope tag " + t)
    for k in ("next_date", "first_oil", "tfmc_action_due"):
        if not DATE_OK.match(r.get(k, "")): errs.append(k)
    for k in ("id", "project", "source_url"):
        if not r.get(k): errs.append("missing " + k)
    return errs


def read(path):
    if not os.path.exists(path):
        sys.exit(path + " not found - run this from the sw-repo folder (it needs data\\opportunities.csv from v2.13).")
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        return list(rd), list(rd.fieldnames or [])


def write(path, rows, cols):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def merge_projects(rows, cols):
    byid = {r["id"]: r for r in rows}
    added, updated, kept = [], [], []
    for p in PROJECTS:
        p = dict(p, as_of=TODAY)
        bad = validate(p)
        if bad:
            sys.exit("Embedded data error in %s: %s" % (p["id"], ", ".join(bad)))
        cur = byid.get(p["id"])
        if cur is None:
            rows.append({c: p.get(c, "") for c in cols}); added.append(p["id"]); continue
        before = dict(cur)
        for c in cols:
            if c in USER_COLS:
                if c == "tfmc_status" and cur.get(c, "") in ("", "To assess") and p.get(c):
                    cur[c] = p[c]
                continue
            if c == "analyst_note":
                old = cur.get(c, "")
                if old and old != OLD_LONGTAIL_NOTE and old != p.get(c, ""):
                    kept.append(p["id"]); continue
            if c in p:
                cur[c] = p[c]
        if cur != before:
            updated.append(p["id"])
    return added, updated, kept


def merge_bidders(rows, cols):
    key = lambda r: (r.get("id", ""), r.get("company", ""), r.get("signal", ""))
    removed = [r for r in rows if key(r) in OBSOLETE_BIDDERS]
    rows[:] = [r for r in rows if key(r) not in OBSOLETE_BIDDERS]
    have = {key(r) for r in rows}
    added = []
    for i, c, s, reason, url in BIDDERS:
        if s not in SIGNALS: sys.exit("Embedded data error: signal " + s)
        if (i, c, s) not in have:
            rows.append({"id": i, "company": c, "signal": s, "weight": "", "reason": reason, "source_url": url})
            added.append("%s / %s" % (i, c))
    return added, [("%s / %s" % (r["id"], r["company"])) for r in removed]


def main():
    dry = "--dry-run" in sys.argv
    orows, ocols = read(OPP)
    brows, bcols = read(BID)
    for c in COLS:
        if c not in ocols: ocols.append(c)
    for c in ("id", "company", "signal", "weight", "reason", "source_url"):
        if c not in bcols: bcols.append(c)
    a, u, k = merge_projects(orows, ocols)
    ba, br = merge_bidders(brows, bcols)
    print("Projects added   (%d): %s" % (len(a), ", ".join(a) or "-"))
    print("Projects updated (%d): %s" % (len(u), ", ".join(u) or "-"))
    if k: print("Your own analyst notes kept on: %s" % ", ".join(k))
    print("Bidder rows added (%d): %s" % (len(ba), ", ".join(ba) or "-"))
    print("Bidder rows replaced (%d): %s" % (len(br), ", ".join(br) or "-"))
    if dry:
        print("\nDry run - nothing written."); return
    if not (a or u or ba or br):
        print("\nNothing to change."); return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for p in (OPP, BID):
        shutil.copy2(p, p + ".bak-" + stamp)
    write(OPP, orows, ocols); write(BID, brows, bcols)
    print("\nWritten. Backups: *.bak-%s (delete them when you are happy)." % stamp)
    print("Next: python run_pipeline.py --no-scrape --serve 8000  ->  http://localhost:8000/opportunities.html")


if __name__ == "__main__":
    main()
