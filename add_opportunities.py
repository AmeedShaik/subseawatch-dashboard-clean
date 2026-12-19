"""
add_opportunities.py - SUBSEAWATCH v2.15: researched projects for ALL regions.   Research date: 2026-12-19.

Run from the repo folder (sw-repo):
    python add_opportunities.py --dry-run     # shows what would change, writes nothing
    python add_opportunities.py               # writes (after a timestamped .bak copy of each file)

This is a superset of v2.14: it works whether or not you ran v2.14 before.

What it does
  * adds new projects and refreshes the research columns of existing ones
    (Venus, Greater PAJ, Rovuma LNG, Bay du Nord, Longtail ... were out of date)
  * adds bidder evidence rows (who has already won what) and replaces one superseded row
  * NEVER overwrites your own work:
      tfmc_owner, tfmc_action, tfmc_action_due are never touched; tfmc_status only moves off
      "To assess"/blank; an analyst_note you edited is kept (only my earlier seed notes are replaced)
  * checks every row (stage, region, status, scope tags, date formats) before writing anything
Safe to run again: a second run changes nothing.
"""
import csv
import os
import re
import shutil
import sys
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
# notes I wrote in earlier versions - safe to replace; anything else in analyst_note is yours and is kept
SEED_NOTES = {
    "",
    "OneSubsea umbilical award taken from SUBSEAWATCH award-feed headlines, not from the source above.",
    "Exact engineering stage not stated in the source - verify.",
    "Operator and stage not in the source. Low confidence until verified.",
}
TODAY = "2026-12-19"
COLS = ["id", "project", "operator", "country", "region", "stage", "stage_detail", "next_milestone", "next_date",
        "first_oil", "scope", "scope_tags", "water_depth_m", "wells", "capex_usd_m", "capex_note", "keywords",
        "tfmc_status", "tfmc_owner", "tfmc_action", "tfmc_action_due", "source_name", "source_url", "source_date",
        "as_of", "confidence", "analyst_note"]

# ----------------------------------------------------------------------------------------------- source URLs
U_LONGTAIL_FTI = "https://www.technipfmc.com/en/investors/financial-news-releases/press-release/technipfmc-awarded-subsea-contracts-for-exxonmobil-guyana-s-longtail-project/"
U_LONGTAIL_OFFSHORE = "https://www.offshore-mag.com/regional-reports/latin-america/news/55419775/exxonmobil-exxonmobil-launches-uaru-and-awards-major-longtail-contracts"
U_GJOA = "https://news.cision.com/var-energi-asa/r/var-energi-asa-submits-plan-for-development-and-operations-for-the-gjoa-subsea-projects,c4367124"
U_SEAP = "https://agencia.petrobras.com.br/w/negocio/petrobras-aprova-novos-investimentos-em-seap-e-avan%C3%A7a-na-contrata%C3%A7%C3%A3o-de-duas-plataformas-para-a-bacia-sergipe-alagoas"
U_HAMMER = "https://epcintel.com/insight/exxonmobil-sanctions-68-billion-hammerhead-project-offshore-guyana-55"
U_CRONOS = "https://www.eni.com/en-IT/media/press-release/2026/10/pr-eni-launches-execution-phase-cronos-project.html"
U_CRONOS_MCD = "https://www.mcdermott.com/press-release-detail/123078/mcdermott-awarded-subsea-contract-cronos-development-cyprus"
U_PAJ = "https://www.azule-energy.com/news-articles/anpg-azule-energy-fid-greater-paj-project"
U_PAJ_OGME = "https://www.oilandgasmiddleeast.com/news/azule-awards-offshore-contracts"
U_PAJ_SAIPEM = "https://www.saipem.com/sites/default/files/2026-06/PR%20Saipem%2022.06.2026.pdf"
U_PAJ_ONESUBSEA = "https://www.onesubsea.slb.com/resources/news/2026/slb-onesubsea-azule-greater-paj-angola"
U_VENUS = "https://oilfieldafricareview.com/totalenergies-plans-final-investment-decision-fid-on-venus-in-2026/"
U_ROVUMA_OFFSHORE = "https://www.saipem.com/en/media/press-releases/2026-09-10/saipem-and-jan-de-nul-signed-letter-intent-rovuma-lng-offshore"
U_ROVUMA_ONSHORE = "https://www.saipem.com/en/media/press-releases/2026-08-07/saipem-signed-letter-intent-rovuma-lng-onshore-project-mozambique"
U_ROVUMA_FA = "https://furtherafrica.com/2026/09/17/rovuma-lng-mozambique-draws-over-1-3bn-in-new-contracts/"
U_BDN = "https://www.equinor.com/news/20261204-petronas-joins-the-bay-du-nord-partnership"
U_BDN_JPT = "https://jpt.spe.org/equinor-operated-deepwater-bay-du-nord-inches-closer-to-fid"
U_WISTING = "https://ocean-energyresources.com/2026/12/19/wisting-partnership-has-chosen-development-concept/"
U_AKERBP = "https://akerbp.com/wp-content/uploads/2026/07/aker-bp-2026-q2-presentation.pdf"
U_SEPIA2 = "https://www.subsea7.com/en/media/company-news/2026/Subsea7_awarded_offshore_contract_for_Sepia_2_in_Brazil.html"
U_GRANMORGU = "https://oilnow.gy/featured/granmorgu-moves-from-blueprint-to-buildout-as-suriname-targets-first-oil"
U_ZAMA = "https://www.offshore-mag.com/field-development/news/55391459/harbour-energy-launches-international-tender-for-zama-field-fpso"
U_TRION = "https://pgjonline.com/news/2026/october/woodside-s-scarborough-hits-99-complete-first-lng-on-track-for-q4"
U_MONUMENT = "https://www.offshore-energy.biz/2026/08/05/us-gulf-subsea-tie-back-on-track-for-first-oil-by-year-end-as-development-drilling-progresses"
U_TIBER = "https://www.bp.com/en-US/about-us/what-we-do/oil-and-gas/gulf-of-america/our-next-chapter-in-the-gulf-of-america"
U_BONGA = "https://www.shell.com/news-and-insights/newsroom/news-and-media-releases/2024/shell-invests-in-bonga-north-deep-water-project-nigeria.html"
U_SANGOMAR = "https://www.offshore-mag.com/field-development/news/55423291/woodside-energy-senegalese-government-woodside-to-assess-second-phase-sangomar-oilfield-development"
U_KUTEI = "https://www.eni.com/en-IT/media/press-release/2026/03/eni-moves-forward-with-major-deep-water-gas-hubs-in-indonesia-with-dual-fids.html"
U_KUTEI_SKK = "https://www.suara.com/bisnis/2026/03/18/195841/eni-kucurkan-rp-230-triliun-untuk-proyek-gas-di-kalimantan-timur"
U_LIMBAYONG = "https://www.technipfmc.com/en/investors/financial-news-releases/press-release/technipfmc-awarded-iepci-contract-for-petronas-limbayong-project-offshore-malaysia/"
U_ARAMCO_TENDERS = "https://www.oilandgasmiddleeast.com/news/aramco-offshore-tenders"
U_ARAMCO_CW = "https://www.constructionweeksaudi.com/news/aramco-offshore-contract-awards-2026"
U_ARAMCO_SAIPEM = "https://www.worldoil.com/news/2026/11/25/saipem-wins-650-million-in-aramco-offshore-contracts-across-five-saudi-fields/"
U_KG = "https://jpt.spe.org/ongc-awards-contracts-for-flagship-block-in-the-krishna-godavari-basin"

# ----------------------------------------------------------------------------------------------- projects
PROJECTS = [
    # ===================================================================== from v2.14 (kept so this script is a superset)
    dict(id="longtail", project="Longtail", operator="ExxonMobil", country="Guyana", region="BRZ", stage="Contracting",
         stage_detail="FID 12 Nov 2026 (US$12.5B). TechnipFMC awarded the subsea production system and flexible risers on 19 Nov 2026; SBM Offshore builds, installs and operates the FPSO; Saipem holds the separate subsea EPCI scope",
         next_milestone="Remaining contract awards (not stated in sources)", next_date="", first_oil="2030",
         scope="Gas-condensate development: 45 subsea wells; FPSO for 1.2 Bcf/d gas and up to 250,000 bpd condensate in ~1,750 m of water",
         scope_tags="SPS;SURF;Installation", water_depth_m="1750", wells="45", capex_usd_m="12500", capex_note="$12.5B",
         keywords="longtail", tfmc_status="Won", source_name="TechnipFMC news release, 19 Nov 2026", source_url=U_LONGTAIL_FTI,
         source_date="2026-11-19", confidence="high",
         analyst_note="TechnipFMC awards: subsea production system (a 'large' contract = USD 500M-1B by TechnipFMC's own definition) and flexible production risers ('significant' = USD 75-250M); both were booked in inbound orders in prior quarters. Saipem's scope value (USD 1-1.5B) is an estimate from a secondary source (Discovery Alert, 23 Nov 2026). The SLB OneSubsea umbilical award comes from SUBSEAWATCH award-feed headlines and is unverified."),
    dict(id="gjoa-subsea", project="Gjøa Subsea Projects (Ofelia, Gjøa Nord, Cerisa)", operator="Vår Energi", country="Norway",
         region="NOR", stage="FID taken",
         stage_detail="FID 25 Jun 2026; PDO for Ofelia and Gjøa Nord submitted to the Ministry of Energy (approval timing not stated)",
         next_milestone="PDO approval and subsea contract awards", next_date="", first_oil="2027-Q3",
         scope="Three subsea tie-backs to the Gjøa and Duva infrastructure (~76 MMboe gross). Cerisa first production Q3 2027; Ofelia and Gjøa Nord H2 2028. 'Project factory' approach: standardised subsea solutions, coordinated drilling and installation campaigns",
         scope_tags="SPS;SURF;Installation", keywords="gjøa;gjoa;ofelia;cerisa", tfmc_status="To assess",
         source_name="Vår Energi release, 25 Jun 2026", source_url=U_GJOA, source_date="2026-06-25", confidence="high",
         analyst_note="Contractors are not named in the sources. Vår Energi says it will draw on existing supplier collaborations - find out who holds its frame agreements before assuming an open tender."),
    dict(id="seap", project="Sergipe Deepwater (SEAP I and II)", operator="Petrobras", country="Brazil", region="BRZ",
         stage="Contracting",
         stage_detail="SEAP II FID Dec 2025; SEAP I FID 13 Apr 2026; SBM Offshore FPSO contracts (P-81 and P-87, build-operate-transfer) reported signed 29 May 2026",
         next_milestone="Subsea scope contracts (wells, subsea infrastructure, gas export pipeline) - awards not stated in sources",
         next_date="", first_oil="2030",
         scope="Two FPSOs (up to 240,000 bpd oil and 22 million m3/d gas); 32 wells with subsea infrastructure; 134-km gas export pipeline. SEAP II first oil 2030 and gas 2031; SEAP I follows after Petrobras' 2026-30 plan horizon",
         scope_tags="SPS;SURF;Installation", water_depth_m="2500", wells="32", capex_note="> R$60 billion (both modules)",
         keywords="sergipe;seap i;seap ii", tfmc_status="To assess", source_name="Petrobras Agency, 13 Apr 2026",
         source_url=U_SEAP, source_date="2026-04-13", confidence="medium",
         analyst_note="Contract signing date and the ~2,500 m water depth come from a secondary source (Blackridge Research). Find out who holds the subsea (SPS and SURF) scopes."),
    dict(id="hammerhead", project="Hammerhead", operator="ExxonMobil", country="Guyana", region="BRZ", stage="Execution",
         stage_detail="FID Sept 2025; MODEC FPSO (Seatrium topside integration); Saipem holds the SURF contract",
         next_milestone="Start-up", next_date="2029", first_oil="2029",
         scope="FPSO of ~150,000 bpd in ~1,025 m of water; 18 production and injection wells",
         scope_tags="SPS;SURF", water_depth_m="1025", wells="18", capex_usd_m="6800", capex_note="$6.8B",
         keywords="hammerhead", tfmc_status="To assess", source_name="EPC Intel, 23 Sep 2025", source_url=U_HAMMER,
         source_date="2025-09-23", confidence="high", analyst_note="Subsea production system supplier is not named in the sources."),
    dict(id="cronos", project="Cronos", operator="Eni", country="Cyprus", region="MEA", stage="Execution",
         stage_detail="FID 28 Jul 2026; main EPC and drilling contracts signed (announced 26 Oct 2026): floating control unit, transportation and installation, sealines, subsea production system, flexible lines, umbilicals, onshore line, rig",
         next_milestone="Start-up (H1 2028)", next_date="2028-Q2", first_oil="2028-Q2",
         scope="Subsea tie-back of a >3 Tcf (GIIP) gas field to Egypt's Zohr facilities and the Damietta LNG plant; plateau up to 500 mmscf/d",
         scope_tags="SPS;SURF;Installation", keywords="cronos", tfmc_status="To assess", source_name="Eni press release, 26 Oct 2026",
         source_url=U_CRONOS, source_date="2026-10-26", confidence="high",
         analyst_note="McDermott holds a 'substantial' (USD 500-750M) subsea contract (project management, engineering, procurement, installation support). Eni's release does not name the subsea production system, flexibles or umbilicals suppliers - find out who won them."),

    # ===================================================================== existing projects that were out of date
    dict(id="venus", project="Venus", operator="TotalEnergies", country="Namibia", region="WAF", stage="Pre-FID",
         stage_detail="FEED completed and all major contractors selected (per source, Aug 2026). TotalEnergies says it is technically ready for FID, subject to concluding fiscal-terms talks with the Government of Namibia. FID had not been taken at the date of the source",
         next_milestone="FID (TotalEnergies: targeted within 2026, subject to fiscal terms)", next_date="2026-Q4", first_oil="2030",
         scope="Large subsea production system tied back to an FPSO; plateau ~150,000 bpd; phase 1 ~750 million bbl. Up to 40 subsea wells in ~3,000 m of water (well count from secondary sources)",
         scope_tags="SPS;SURF;Installation", water_depth_m="3000", wells="40", keywords="venus;total namibia;orange basin",
         source_name="Oilfield Africa Review, 12 Aug 2026", source_url=U_VENUS, source_date="2026-08-12", confidence="medium",
         analyst_note="The source says all major contractors are already selected but does not name them - find out who holds the SPS and SURF scopes; the open scope may be small. Not confirmed since Aug 2026 whether FID was taken: check before relying on this row. First oil is quoted as 2029 or 2030 by different sources. Gas will be reinjected, not exported (secondary source)."),
    dict(id="greater-paj", project="Greater PAJ", operator="Azule Energy (bp / Eni)", country="Angola", region="WAF", stage="Execution",
         stage_detail="FID 22 Jun 2026 (USD 5.1B), partners Sonangol E&P and Equinor. Six main contracts signed: FPSO (CIMC Raffles), subsea production systems (Baker Hughes), umbilicals (SLB OneSubsea), risers and flowlines (TechnipFMC), rigid pipe (Vallourec), transportation and installation (Saipem)",
         next_milestone="First oil (H1 2029)", next_date="2029-Q2", first_oil="2029-Q2",
         scope="Five fields (Palas, Astraea, Juno, Urano, Dione); 17 wells (10 oil producers, 7 water injectors) tied to a new 95,000 bpd FPSO in 1,500-2,000 m of water; gas export line to Angola LNG; 252 MMstb reserves",
         scope_tags="SPS;SURF;Installation", water_depth_m="1500-2000", wells="17", capex_usd_m="5100", capex_note="$5.1B",
         keywords="greater paj;palas;astraea", tfmc_status="Won", source_name="Azule Energy press release, 22 Jun 2026",
         source_url=U_PAJ, source_date="2026-06-22", confidence="high",
         analyst_note="TechnipFMC won the flexible flowlines and risers only ('significant' = USD 75-250M by TechnipFMC's definition); Baker Hughes won the subsea production systems. Saipem's T&I contract is about USD 1B over ~40 months (180 km rigid pipelines, 38 km flexible flowlines and jumpers, 54 km umbilicals; FDS and Castorone vessels). SLB OneSubsea supplies ~46 km of umbilicals. Contract values for Baker Hughes' SPS are not stated."),
    dict(id="rovuma-lng", project="Rovuma LNG (Phase 1)", operator="ExxonMobil", country="Mozambique", region="Other", stage="Pre-FID",
         stage_detail="FID targeted in 2026 and not confirmed in the sources found. About US$1.1B of pre-investment contracts for long-lead upstream equipment (incl. subsea production systems, large-bore valves, offshore line pipe) awarded Aug 2026. Offshore EPCI: Saipem and Jan De Nul letter of intent (about EUR 11M initially), final award subject to FID. Onshore: SMDC joint venture letter of intent (USD 32M)",
         next_milestone="FID and government approvals (expected 2026 per partners)", next_date="2026-Q4", first_oil="2031",
         scope="Offshore: 18 subsea wells, subsea pipelines and manifolds feeding the onshore plant. Onshore: 18.6 Mtpa LNG (12 modular liquefaction modules). Start-up anticipated 2031",
         scope_tags="SPS;SURF;Installation", wells="18", capex_note="Roughly US$24-30B (market estimates, not company-stated)",
         keywords="rovuma", source_name="Saipem press release, 10 Sep 2026", source_url=U_ROVUMA_OFFSHORE, source_date="2026-09-10",
         confidence="medium",
         analyst_note="Who won the US$1.1B long-lead packages (including the subsea production systems) is not named in the sources I found - find out. Check whether FID has since been taken."),
    dict(id="bay-du-nord", project="Bay du Nord", operator="Equinor", country="Canada", region="Other", stage="Filed / approval",
         stage_detail="Development plan approved by the federal and Newfoundland and Labrador governments on 18 Nov 2026 (completes the regulatory approvals before FID). Partners after closing: Equinor 40% (operator), Shell 30% (agreed 9 Oct), Petronas 30% (agreed 4 Dec). FEED being finalised (Oct 2026)",
         next_milestone="FID (Equinor: early 2027)", next_date="2027", first_oil="2031",
         scope="FPSO with phased subsea tiebacks (Bay du Nord and Cambriol; potential later tiebacks Cappahayden, Harpoon, Baccalieu); >400 million bbl recoverable in the first phase; 600-1,170 m of water",
         scope_tags="SPS;SURF;Installation", water_depth_m="600-1170", capex_usd_m="9800", capex_note="About C$14B (~US$9.8B)",
         keywords="bay du nord;cambriol", source_name="Equinor release, 4 Dec 2026", source_url=U_BDN, source_date="2026-12-04",
         confidence="high",
         analyst_note="Pre-FEED went to BW Offshore and Altera (FPSO) and the SLB-Subsea7 alliance is in a long-term collaboration agreement (JPT, Mar 2026). The approval date is 18 Nov per Equinor; some outlets report 20 Nov."),

    # ===================================================================== NEW - Brazil / Deepwater Americas
    dict(id="sepia2", project="Sépia 2", operator="Petrobras", country="Brazil", region="BRZ", stage="Contracting",
         stage_detail="Subsea7 won the SURF scope after a competitive tender (a 'supermajor' contract = over USD 1.25B by Subsea7's definition), announced 9 Apr 2026. Other subsea scopes (e.g. subsea production systems) are not stated in the sources",
         next_milestone="Remaining subsea scope awards (not stated in sources)", next_date="", first_oil="",
         scope="SURF for 17 wells (including two from Sépia 1) and one gas export line with 18 risers; ~2,170 m of water, ~280 km southeast of Rio de Janeiro; offshore operations from 2029",
         scope_tags="SPS;SURF;Installation", water_depth_m="2170", wells="17", keywords="sépia;sepia",
         source_name="Subsea7 news release, 9 Apr 2026", source_url=U_SEPIA2, source_date="2026-04-09", confidence="medium",
         analyst_note="Subsea7 is merging with Saipem (Saipem7). Find out who supplies the subsea production systems; the sources do not say."),
    dict(id="granmorgu", project="GranMorgu (Block 58)", operator="TotalEnergies", country="Suriname", region="BRZ", stage="Execution",
         stage_detail="FID Oct 2024. In execution: subsea trees being built (trees 1-4 complete and 5-7 under way by late Mar 2026), FPSO hull in dry dock in China (Apr 2026). Partners (Jun 2026): TotalEnergies 40%, APA 40%, Staatsolie 20%",
         next_milestone="First oil (2028)", next_date="2028", first_oil="2028",
         scope="220,000 bpd all-electric FPSO (SBM Offshore with Technip Energies) with subsea wells tied back; Sapakara and Krabdagu fields, over 750 million bbl recoverable, ~150 km offshore",
         scope_tags="SPS;SURF", water_depth_m="100-1000", capex_usd_m="10500", capex_note="~$10.5B",
         keywords="granmorgu;block 58", source_name="OilNOW, 16 Jun 2026", source_url=U_GRANMORGU, source_date="2026-06-16",
         confidence="high",
         analyst_note="The subsea tree supplier and the installation contractors are not named in the sources. In Feb 2026 TotalEnergies' CEO said it was looking at a more integrated contracting model for wells in Suriname. Technip Energies is a separate company from TechnipFMC."),

    # ===================================================================== NEW - Gulf of Mexico (US and Mexico)
    dict(id="zama", project="Zama", operator="Harbour Energy", country="Mexico", region="GoM", stage="Pre-FID",
         stage_detail="Harbour became operator in late Dec 2025 (Harbour 32.2%, Pemex ~50.4%, Talos ~17.4%). FEED due to complete in 2026. Harbour has launched tenders for an FPSO FEED (with lease-and-operate option), SURF and subsea production systems (Jul 2026)",
         next_milestone="FID (late 2026 or 2027) and SURF / subsea production system tender outcomes", next_date="2027", first_oil="",
         scope="Phased FPSO-centred development of 600-800 million bbl recoverable; SURF and subsea production systems tendered; earlier estimates put capital needs above US$4B",
         scope_tags="SPS;SURF;Installation", keywords="zama", source_name="Offshore Magazine, 16 Jul 2026", source_url=U_ZAMA,
         source_date="2026-07-16", confidence="medium",
         analyst_note="This is an open tender stage: the SURF and subsea production system packages were launched in Jul 2026. Check who has been invited and the bid dates. An older source (Jan 2026) describes shallow-water platforms rather than an FPSO - the concept may have changed."),
    dict(id="trion", project="Trion", operator="Woodside", country="Mexico", region="GoM", stage="Execution",
         stage_detail="71% complete (Q3 2026). 10 of 24 wells drilled, first subsea tree installed, subsea equipment and the disconnectable turret mooring buoy delivered, offshore installation started; FPU fabrication 96% complete",
         next_milestone="First oil (2028)", next_date="2028", first_oil="2028", scope="Floating production unit with 24 wells and subsea equipment",
         scope_tags="SPS;SURF;Installation", wells="24", keywords="trion", source_name="PGJ Online (Woodside Q3 2026 report), 21 Oct 2026",
         source_url=U_TRION, source_date="2026-10-21", confidence="high", analyst_note="Subsea contractors are not named in the source."),
    dict(id="monument", project="Monument (tie-back to Shenandoah)", operator="Beacon Offshore Energy", country="US - Gulf of America", region="GoM",
         stage="Execution",
         stage_detail="First development well drilled and second about to be drilled (Aug 2026); completion operations to follow on both wells",
         next_milestone="First oil (year-end 2026)", next_date="2026-12", first_oil="2026-12",
         scope="Wilcox discovery in Walker Ridge developed as a subsea tie-back to the Shenandoah production facility; Beacon 41.7%, Talos 29.7%, Navitas 28.6%",
         scope_tags="SPS;SURF", keywords="monument field;shenandoah;beacon offshore", source_name="Offshore Energy, 5 Aug 2026",
         source_url=U_MONUMENT, source_date="2026-08-05", confidence="medium",
         analyst_note="Subsea contractors are not named in the source. First oil may already have happened - check."),
    dict(id="tiber", project="Tiber", operator="BP", country="US - Gulf of America", region="GoM", stage="Execution",
         stage_detail="FID Sept 2025; BP says it will use more than 85% of Kaskida's design",
         next_milestone="First production (2030)", next_date="2030", first_oil="2030",
         scope="Floating production platform of 80,000 bopd in the Paleogene (Keathley Canyon, about 300 miles southwest of New Orleans); 20K (20,000 psi) equipment",
         scope_tags="SPS;SURF", keywords="tiber", source_name="BP, Our next chapter in the Gulf of America", source_url=U_TIBER,
         source_date="2026-12-19", confidence="high",
         analyst_note="BP expects to invest around USD 10B across Kaskida and Tiber. Subsea contractors are not named in the source."),

    # ===================================================================== NEW - West Africa
    dict(id="bonga-north", project="Bonga North", operator="Shell (SNEPCo)", country="Nigeria", region="WAF", stage="FID taken",
         stage_detail="FID 16 Dec 2024. Subsea tie-back to the existing Bonga FPSO. The sources found do not say whether the subsea contracts have been awarded",
         next_milestone="Subsea contract awards (status not found)", next_date="", first_oil="",
         scope="16 wells (8 production, 8 water injection), modifications to the Bonga Main FPSO and new subsea hardware; more than 300 million boe; peak 110,000 bopd; first oil 'by the end of the decade'; water depth over 1,000 m",
         scope_tags="SPS;SURF;Installation", wells="16", keywords="bonga north", source_name="Shell news release, 16 Dec 2024",
         source_url=U_BONGA, source_date="2024-12-16", confidence="medium",
         analyst_note="First oil is only given as 'by the end of the decade', so no date is entered. Check who holds the subsea scopes and whether any work is still open."),
    dict(id="sangomar-ph2", project="Sangomar Phase 2", operator="Woodside", country="Senegal", region="WAF", stage="Pre-FID",
         stage_detail="Woodside and the Government of Senegal agreed on 4 Dec 2026 to run additional studies on the technical and commercial potential of a Phase 2 and gas monetisation. Phase 1 facilities were designed to accommodate further phases",
         next_milestone="Phase 2 studies; FID not yet scheduled", next_date="", first_oil="",
         scope="Possible Phase 2 targeting the upper S400 reservoirs (about 250 million bbl additional recoverable, per Jun 2026 reports); Phase 1 is 23 wells tied back to the FPSO",
         scope_tags="SPS;SURF", keywords="sangomar", source_name="Offshore Magazine, 4 Dec 2026", source_url=U_SANGOMAR,
         source_date="2026-12-04", confidence="medium", analyst_note="Early stage: no FID date or concept in the sources."),

    # ===================================================================== NEW - Norway / North Sea
    dict(id="wisting", project="Wisting", operator="Equinor", country="Norway", region="NOR", stage="Pre-FID",
         stage_detail="Development concept chosen and the authorities informed on 18 Dec 2026: newbuild FPSO powered by an energy-efficient gas turbine; new gas export pipeline to Snøhvit via Johan Castberg; CCS being matured. Impact assessment to go to public consultation towards the end of Q2 2027",
         next_milestone="FID (planned end of 2027)", next_date="2027-Q4", first_oil="",
         scope="Largest undeveloped oil discovery on the Norwegian shelf (nearly 500 MMboe recoverable). Equinor says drilling and wells plus the subsea development are about half of total investment. Licensees: Equinor 42.5%, Aker BP 27.5%, Petoro 20%, INPEX Idemitsu 10%",
         scope_tags="SPS;SURF;Installation", water_depth_m="390-418", keywords="wisting", source_name="Ocean Energy Resources, 19 Dec 2026 (Equinor, 18 Dec)",
         source_url=U_WISTING, source_date="2026-12-19", confidence="high",
         analyst_note="Water depth is from a secondary source (Blackridge Research). The same source lists FPSO-related awards to Aibel (FEED) and Kongsberg Maritime - verify before use."),
    dict(id="js-phase4", project="Johan Sverdrup Phase 4", operator="", country="Norway", region="NOR", stage="Pre-FID",
         stage_detail="Aker BP reports Phase 4 is maturing with potential start-up in 2029 (Phase 3 is sanctioned, start-up end 2027, subsea templates installed)",
         next_milestone="FID for Phase 4 (timing not stated)", next_date="", first_oil="2029",
         scope="Further subsea development phase at Johan Sverdrup; Aker BP holds 31.7163%", scope_tags="SPS;SURF", keywords="johan sverdrup phase 4;sverdrup phase 4",
         source_name="Aker BP Q2 2026 presentation, 15 Jul 2026", source_url=U_AKERBP, source_date="2026-07-15", confidence="low",
         analyst_note="Only one line in the presentation. The operator and sanction timing are not stated there - verify before relying on this row."),
    dict(id="yggdrasil", project="Yggdrasil", operator="Aker BP", country="Norway", region="NOR", stage="Execution",
         stage_detail="Progressing towards 2027 start-up: power-from-shore commissioned, Hugin B installed, Hugin A sailaway scheduled for December. East Frigg discovery added; Omega Alfa still in planning",
         next_milestone="Start-up (2027)", next_date="2027", first_oil="2027",
         scope="New area hub, about 450 mmboe net to Aker BP; updated investment estimate USD 12.5-13.0B (pre-tax)",
         scope_tags="SPS;SURF", capex_usd_m="12750", capex_note="USD 12.5-13.0B (midpoint used)", keywords="yggdrasil",
         source_name="Aker BP Q2 2026 presentation, 15 Jul 2026", source_url=U_AKERBP, source_date="2026-07-15", confidence="high",
         analyst_note="Tracked as a record of competitor wins; Omega Alfa and East Frigg tie-ins may still be open."),

    # ===================================================================== NEW - Middle East / Asia-Pacific
    dict(id="kutei-hubs", project="Kutei Basin deepwater gas hubs (Gendalo-Gandang and Geng North-Gehem)", operator="Eni", country="Indonesia", region="MEA",
         stage="FID taken",
         stage_detail="FID 18 Mar 2026. Indonesia's upstream regulator (SKK Migas) said Eni is running goods-and-services tenders in parallel and has bought long-lead items. No contract awards found in the sources",
         next_milestone="Subsea, FPSO and installation contract awards (tenders in progress)", next_date="", first_oil="2028",
         scope="South Hub: 7 producing wells in 1,000-1,800 m tied back to the Jangkrik FPU. North Hub: 16 wells in 1,700-2,000 m tied to a new FPSO (>1 bscfd gas, 90,000 bpd condensate, 1.4 MMbbl storage). Plateau 2 bscfd gas in 2029; ~10 Tcf gas in place",
         scope_tags="SPS;SURF;Installation", water_depth_m="1000-2000", wells="23", capex_usd_m="15000", capex_note="USD 15B (SKK Migas)",
         keywords="gendalo;gandang;geng north;gehem;kutei", source_name="Eni press release, 18 Mar 2026", source_url=U_KUTEI, source_date="2026-03-18",
         confidence="high",
         analyst_note="One of the clearest live tender stages in the region. Find out who has been invited for the subsea production systems, SURF and installation. The Ganal PSC is among assets to be combined into Searah, an Eni-Petronas company created in Jun 2026 (Offshore Technology)."),
    dict(id="limbayong", project="Limbayong", operator="PETRONAS Carigali", country="Malaysia", region="MEA", stage="Execution",
         stage_detail="FID earlier in 2026. TechnipFMC awarded the integrated EPCI (iEPCI) contract for the full subsea scope on 15 Sep 2026",
         next_milestone="Execution (first production date not stated)", next_date="", first_oil="",
         scope="Greenfield deepwater oil and non-associated gas development about 120 km offshore Sabah in 900-1,200 m of water; fast-track using Subsea 2.0 configure-to-order",
         scope_tags="iEPCI;SPS;SURF", water_depth_m="900-1200", keywords="limbayong", tfmc_status="Won",
         source_name="TechnipFMC news release, 15 Sep 2026", source_url=U_LIMBAYONG, source_date="2026-09-15", confidence="high",
         analyst_note="A 'significant' contract (USD 75-250M by TechnipFMC's definition), booked in Q3 2026 inbound orders. Water depth and location are from Offshore Energy."),
    dict(id="aramco-crpo-181-184", project="Aramco offshore EPCI tenders (CRPO 181-184)", operator="Saudi Aramco", country="Saudi Arabia", region="MEA",
         stage="Contracting",
         stage_detail="Four offshore EPCI tenders (CRPO 181, 182, 183, 184) issued around Dec 2026, open to bid until June 2027. Earlier 2026 awards: 12 offshore contracts worth over USD 3B (down from nearly USD 11B in 2025)",
         next_milestone="Bids and awards (bids open until June 2027)", next_date="2027-Q2", first_oil="",
         scope="Engineering, procurement, construction and installation of structures at key Saudi offshore fields. Saipem and NMDC Energy took the largest disclosed shares of Aramco's 2026 offshore awards",
         scope_tags="", keywords="crpo", source_name="Oil & Gas Middle East, 10 Dec 2026", source_url=U_ARAMCO_TENDERS, source_date="2026-12-10",
         confidence="medium",
         analyst_note="Mostly platform and jacket structures, outside TechnipFMC's core subsea scope - tracked to follow where Saipem, NMDC Energy and McDermott are winning. Earlier tender rounds went to the contractors in Aramco's long-term agreement pool."),
    dict(id="kg-dwn-cluster1", project="KG-DWN-98/2 Cluster-1 and nearby assets (ONGC)", operator="ONGC", country="India", region="MEA", stage="Pre-FID",
         stage_detail="Latest development-engineering award found is from Apr 2024: pre-FEED, FEED and project management consultancy for the integrated development of DWN-E1 and DWN-F1 (Cluster-1) with the nearby GS29 asset. ONGC and Reliance signed a deepwater resource-sharing agreement on 27 Jan 2026",
         next_milestone="Concept / FID (no date found)", next_date="", first_oil="",
         scope="Integrated subsea development in the Krishna Godavari basin: DWN-E1 and DWN-F1 wells in Cluster-1 plus the nearby GS29 asset. Cluster-2 of the block is already producing",
         scope_tags="SPS;SURF", keywords="kg-dwn;dwn-e1;dwn-f1;gs29", source_name="JPT, 22 Apr 2024", source_url=U_KG, source_date="2024-04-22", confidence="low",
         analyst_note="LOW CONFIDENCE: the newest development-stage source is from 2024. In May 2025 ONGC was reported to be in early talks with foreign majors about partnering on the block's Cluster-2. Check current status before assigning anyone to this."),
]

BIDDERS = [  # id, company, signal, reason, source_url
    ("longtail", "TechnipFMC", "awarded_this_project", "Subsea production system (Subsea 2.0 trees, manifolds, controls) and flexible production risers awarded 19 Nov 2026", U_LONGTAIL_FTI),
    ("longtail", "SBM Offshore", "awarded_this_project", "Awarded the FPSO: build and install, then operate for an initial 10 years", U_LONGTAIL_OFFSHORE),
    ("seap", "SBM Offshore", "awarded_this_project", "Two FPSOs (P-81 and P-87) on a build-operate-transfer basis", U_SEAP),
    ("hammerhead", "MODEC", "awarded_this_project", "Awarded the FPSO contract", U_HAMMER),
    ("hammerhead", "Saipem", "awarded_this_project", "Secured the SURF (umbilicals, risers, flowlines) contract", U_HAMMER),
    ("cronos", "McDermott", "awarded_this_project", "Substantial subsea contract (USD 500-750M): project management, engineering, procurement and installation support; first subsea award from Eni", U_CRONOS_MCD),
    ("greater-paj", "Baker Hughes", "awarded_this_project", "Subsea production systems", U_PAJ),
    ("greater-paj", "SLB / OneSubsea", "awarded_this_project", "Umbilicals: about 46 km of dynamic and static umbilical, ancillaries and installation support (16 Jul 2026)", U_PAJ_ONESUBSEA),
    ("greater-paj", "TechnipFMC", "awarded_this_project", "Flexible flowlines and risers ('significant' contract, USD 75-250M)", U_PAJ_OGME),
    ("greater-paj", "Saipem", "awarded_this_project", "Transportation and installation, about USD 1B over ~40 months", U_PAJ_SAIPEM),
    ("rovuma-lng", "Jan De Nul", "loi", "Letter of intent with Saipem for offshore EPCI (initial value about EUR 11M); final award subject to FID", U_ROVUMA_OFFSHORE),
    ("sepia2", "Subsea7", "awarded_this_project", "SURF for 17 wells and one gas export line (supermajor contract, over USD 1.25B by Subsea7's definition), Apr 2026", U_SEPIA2),
    ("granmorgu", "SBM Offshore", "awarded_this_project", "FPSO (with Technip Energies, which is not TechnipFMC)", U_GRANMORGU),
    ("limbayong", "TechnipFMC", "awarded_this_project", "Integrated EPCI for the full subsea scope ('significant' contract), 15 Sep 2026", U_LIMBAYONG),
    ("aramco-crpo-181-184", "Saipem", "incumbent_in_field", "Won CRPO 168 and 170 (about USD 650M) and other Aramco offshore packages in 2026; five contracts worth about USD 1.6B in total", U_ARAMCO_SAIPEM),
    ("aramco-crpo-181-184", "NMDC Energy", "incumbent_in_field", "Won three offshore packages worth about AED 2.8B (about USD 763M) in Oct 2026", U_ARAMCO_CW),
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
    if not str(r.get("source_url", "")).startswith("http"): errs.append("source_url")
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
        unknown = set(p) - set(COLS)
        if unknown:
            sys.exit("Embedded data error in %s: unknown column(s) %s" % (p["id"], ", ".join(sorted(unknown))))
        cur = byid.get(p["id"])
        if cur is None:
            rows.append({c: p.get(c, "") for c in cols})
            added.append(p["id"])
            continue
        before = dict(cur)
        for c in cols:
            if c in USER_COLS:
                if c == "tfmc_status" and cur.get(c, "") in ("", "To assess") and p.get(c):
                    cur[c] = p[c]
                continue
            if c == "analyst_note":
                old = cur.get(c, "")
                if old not in SEED_NOTES and old != p.get(c, ""):
                    kept.append(p["id"])
                    continue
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
        if s not in SIGNALS:
            sys.exit("Embedded data error: signal " + s)
        if (i, c, s) not in have:
            rows.append({"id": i, "company": c, "signal": s, "weight": "", "reason": reason, "source_url": url})
            have.add((i, c, s))
            added.append("%s / %s" % (i, c))
    return added, ["%s / %s" % (r["id"], r["company"]) for r in removed]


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
    if k:
        print("Your own analyst notes kept on: %s" % ", ".join(k))
    print("Bidder rows added    (%d): %d new" % (len(ba), len(ba)))
    print("Bidder rows replaced (%d): %s" % (len(br), ", ".join(br) or "-"))
    reg = {}
    for r in orows:
        if r.get("stage") != "Execution":
            reg[r.get("region", "")] = reg.get(r.get("region", ""), 0) + 1
    print("Open (non-execution) projects by region after this run: " + ", ".join("%s %d" % (x, reg[x]) for x in REGIONS if x in reg))
    if dry:
        print("\nDry run - nothing written.")
        return
    if not (a or u or ba or br):
        print("\nNothing to change.")
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for p in (OPP, BID):
        shutil.copy2(p, p + ".bak-" + stamp)
    write(OPP, orows, ocols)
    write(BID, brows, bcols)
    print("\nWritten. Backups: *.bak-%s (delete them when you are happy)." % stamp)
    print("Next: python run_pipeline.py --no-scrape --serve 8000  ->  http://localhost:8000/opportunities.html")


if __name__ == "__main__":
    main()
