"""
config.py — SUBSEAWATCH pipeline configuration.

Central place to define:
  * which competitor sources to scrape (RSS + HTML newsrooms)
  * classification keyword maps (company / region / value band / tag)
  * file paths used across the pipeline

Edit SOURCES to add/remove feeds. Each source is either:
  type="rss"   -> parsed as an RSS/Atom XML feed
  type="html"  -> parsed as an HTML listing page using CSS selectors
"""

import os

# ----------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------
BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
DATA_DIR      = os.path.join(BASE_DIR, "data")
LOGS_DIR      = os.path.join(BASE_DIR, "logs")
OUTPUT_DIR    = os.path.join(BASE_DIR, "output")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

RAW_ITEMS_PATH   = os.path.join(DATA_DIR, "raw_items.json")     # freshly scraped, unclassified
AWARDS_DB_PATH   = os.path.join(DATA_DIR, "awards.json")        # deduped, classified store
TEMPLATE_PATH    = os.path.join(TEMPLATES_DIR, "dashboard_template.html")
DASHBOARD_OUTPUT = os.path.join(OUTPUT_DIR, "dashboard.html")
LOG_PATH         = os.path.join(LOGS_DIR, "pipeline.log")

# Fetch backend:
#   "auto"      -> use Scrapling if installed (stealth + adaptive), else requests
#   "scrapling" -> force Scrapling  (pip install "scrapling[fetchers]"; scrapling install)
#   "requests"  -> force the original lightweight requests path
FETCH_BACKEND = "auto"

# HTTP settings
USER_AGENT = ("Mozilla/5.0 (SubseaWatch/1.0; internal competitor-intel prototype) "
              "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36")
REQUEST_TIMEOUT = 20          # seconds per request
REQUEST_DELAY   = 1.0         # polite delay between requests (seconds)
MAX_ITEMS_PER_SOURCE = 40     # cap per feed to avoid runaway pages

# How many days back to keep an item in the live feed
LOOKBACK_DAYS = 540

# Browser auto-refresh: how often the rendered page reloads itself (seconds).
# Pair this with your cron/Task-Scheduler interval so the page picks up each
# fresh regeneration. Set to 0 to disable the meta-refresh tag.
AUTO_REFRESH_SECONDS = 900

# ----------------------------------------------------------------------
# Sources — competitor newsrooms
# ----------------------------------------------------------------------
# co codes must match CO_META in the dashboard: SLB, BH, S7, SAI
# (FTI is the benchmark and is not scraped as a "competitor".)
#
# Tip: RSS is far more reliable than HTML scraping. Where a company does
# not publish RSS, add an HTML source with the right selectors, or add a
# Google News RSS query as a fallback (already included below).
# ----------------------------------------------------------------------
# PRIMARY sources = each competitor's own newsroom (first-party, cleanest).
# These use the Scrapling backend with "stealth": True to get past
# Cloudflare/edge protection. Selectors are best-effort starting points —
# because they run with adaptive=True, Scrapling relocates the element if a
# site tweaks its markup. Verify/adjust selectors once against the live page
# (open the URL, inspect the news list container).
#
# FALLBACK sources = Google-News RSS per competitor (kept below, enabled=False
# by default). Flip enabled=True on any primary source you haven't tuned yet,
# or set USE_PRIMARY_SOURCES=False to run entirely on the RSS fallback.
# ----------------------------------------------------------------------
USE_PRIMARY_SOURCES = True   # False -> use the Google-News RSS fallback set
# If the primary newsrooms yield fewer than this many items total (e.g. a
# selector needs tuning, or the stealth browser isn't installed yet), the
# pipeline automatically re-runs on FALLBACK_SOURCES so you never get an
# empty dashboard. Set to 0 to disable auto-fallback.
PRIMARY_MIN_ITEMS = 8

PRIMARY_SOURCES = [
    {
        "co": "FTI", "name": "TechnipFMC Newsroom", "type": "html",
        "url": "https://www.technipfmc.com/en/media/news/",
        "item_selector": "article, .news-item, .card, li.result, .views-row",
        "title_selector": "h2 a::text, h3 a::text, .title::text, a::text",
        "link_selector": "h2 a::attr(href), h3 a::attr(href), a::attr(href)",
        "date_selector": "time::attr(datetime), .date::text",
        "stealth": True,
    },
    {
        "co": "SLB", "name": "OneSubsea / SLB Newsroom", "type": "html",
        "url": "https://www.onesubsea.slb.com/newsroom",
        "item_selector": "article, .news-card, .card, li.news-item",
        "title_selector": "h2 a::text, h3 a::text, .title::text, a::text",
        "link_selector": "h2 a::attr(href), h3 a::attr(href), a::attr(href)",
        "date_selector": "time::attr(datetime), .date::text",
        "stealth": True,
    },
    {
        "co": "BH", "name": "Baker Hughes Investors — News", "type": "html",
        "url": "https://investors.bakerhughes.com/news-releases",
        "item_selector": ".views-row, article, .node--type-press-release",
        "title_selector": "a.news-title::text, h3 a::text, h2 a::text, a::text",
        "link_selector": "a.news-title::attr(href), h3 a::attr(href), a::attr(href)",
        "date_selector": "time::attr(datetime), .date-display-single::text",
        "stealth": True,
    },
    {
        "co": "S7", "name": "Subsea7 — Company News", "type": "html",
        "url": "https://www.subsea7.com/en/media/company-news.html",
        "item_selector": "article, .news-item, li.result, .media-list-item",
        "title_selector": "h2 a::text, h3 a::text, .title::text, a::text",
        "link_selector": "h2 a::attr(href), h3 a::attr(href), a::attr(href)",
        "date_selector": "time::attr(datetime), .date::text",
        "stealth": True,
    },
    {
        "co": "SAI", "name": "Saipem — Press Releases", "type": "html",
        "url": "https://www.saipem.com/en/media/press-releases",
        "item_selector": "article, .press-item, .card, li.result",
        "title_selector": "h2 a::text, h3 a::text, .title::text, a::text",
        "link_selector": "h2 a::attr(href), h3 a::attr(href), a::attr(href)",
        "date_selector": "time::attr(datetime), .date::text",
        "stealth": True,
    },
]

FALLBACK_SOURCES = [
    {"co": "FTI", "name": "TechnipFMC (Google News RSS)", "type": "rss",
     "url": "https://news.google.com/rss/search?q=%22TechnipFMC%22+subsea+OR+iEPCI+OR+award+OR+contract+when:540d&hl=en-US&gl=US&ceid=US:en"},
    {"co": "SLB", "name": "SLB Newsroom (Google News RSS)", "type": "rss",
     "url": "https://news.google.com/rss/search?q=%22OneSubsea%22+OR+%22SLB+subsea%22+award+when:540d&hl=en-US&gl=US&ceid=US:en"},
    {"co": "BH", "name": "Baker Hughes Subsea (Google News RSS)", "type": "rss",
     "url": "https://news.google.com/rss/search?q=%22Baker+Hughes%22+subsea+OR+Aptara+OR+SPS+award+when:540d&hl=en-US&gl=US&ceid=US:en"},
    {"co": "S7", "name": "Subsea7 (Google News RSS)", "type": "rss",
     "url": "https://news.google.com/rss/search?q=%22Subsea7%22+award+OR+contract+OR+Saipem+when:540d&hl=en-US&gl=US&ceid=US:en"},
    {"co": "SAI", "name": "Saipem (Google News RSS)", "type": "rss",
     "url": "https://news.google.com/rss/search?q=%22Saipem%22+offshore+award+OR+contract+when:540d&hl=en-US&gl=US&ceid=US:en"},
]

SOURCES = PRIMARY_SOURCES if USE_PRIMARY_SOURCES else FALLBACK_SOURCES

# ----------------------------------------------------------------------
# Classification keyword maps
# ----------------------------------------------------------------------
# Company detection (used to sanity-check / override the source's co code
# when a headline clearly names a different operator).
COMPANY_KEYWORDS = {
    "FTI": ["technipfmc", "technip fmc", "technip", "subsea 2.0"],
    "SLB": ["onesubsea", "slb ", "schlumberger"],
    "BH":  ["baker hughes", "aptara", "subsea production systems"],
    "S7":  ["subsea7", "subsea 7"],
    "SAI": ["saipem"],
}

# Region detection — first match wins, order matters (specific -> general).
REGION_KEYWORDS = [
    ("Gulf of America",   ["gulf of america", "gulf of mexico", "u.s. gulf", "us gulf", "gom"]),
    ("Brazil",            ["brazil", "petrobras", "buzios", "búzios", "campos", "santos basin"]),
    ("Guyana / Suriname", ["guyana", "suriname", "stabroek", "block 58"]),
    ("West Africa",       ["angola", "nigeria", "congo", "namibia", "west africa", "kaminho", "likembe"]),
    ("North Sea",         ["north sea", "norway", "norwegian", "uk continental", "goliat", "var energi", "vår energi"]),
    ("Canada",            ["canada", "bay du nord", "newfoundland"]),
    ("Middle East",       ["saudi", "aramco", "qatar", "uae", "abu dhabi", "middle east"]),
    ("Asia Pacific",      ["australia", "malaysia", "petronas", "indonesia", "asia pacific", "timor"]),
    ("Mediterranean",     ["mediterranean", "egypt", "cyprus", "zohr"]),
]

# Value band detection from any $-figure in the headline/summary.
# (thresholds in USD millions)
VALUE_BANDS = [
    (1000, "$1B+"),
    (500,  "$500M–1B"),
    (250,  "$250–500M"),
    (100,  "$100–250M"),
    (50,   "$50–100M"),
    (0,    "<$50M"),
]

# Tag detection — award vs merger/financial/other.
TAG_KEYWORDS = {
    "merger":    ["merger", "acquisition", "acquire", "combine", "integration", "antitrust", "saipem 7", "saipem7"],
    "financial": ["earnings", "backlog", "revenue", "results", "guidance", "quarter", "q1", "q2", "q3", "q4", "book-to-bill", "order intake"],
    "award":     ["award", "awarded", "contract", "wins", "won", "epci", "iepci", "secures", "letter of award", "loa", "feed"],
}

# TechnipFMC (FTI) is now tracked as its OWN entity across all sections
# (News Feed, Award Tracker, Market Position, Regional Map). Set DROP_FTI = True
# to revert to benchmark-only behavior (FTI scraped items excluded from feed).
DROP_FTI = False
FTI_KEYWORDS = ["technipfmc", "technip fmc", " fti ", "iepci® the", "flexibles"]

# ----------------------------------------------------------------------
# Quality filters (applied in classify.py / store.py)
# ----------------------------------------------------------------------
# 1) Relevance gate: an item is kept only if its text contains at least one
#    of these signal words. Kills opinion/analysis/roundup noise from the
#    broad Google-News queries. Set RELEVANCE_FILTER = False to disable.
RELEVANCE_FILTER = True
RELEVANCE_KEYWORDS = [
    "award", "awarded", "contract", "wins", "won", "secures", "secured",
    "epci", "iepci", "letter of award", "loa", "feed", "tie-back", "tieback",
    "subsea", "offshore", "field development", "flexible", "umbilical",
    "merger", "acquisition", "integration", "antitrust",
    "backlog", "order intake", "book-to-bill", "earnings", "results", "guidance",
]

# 2) Company sanity-check: if the headline clearly names a DIFFERENT competitor
#    than the feed it came from, reassign it. If it names no known competitor
#    at all, drop it (likely a cross-mention / unrelated story).
COMPANY_REASSIGN = True

# 3) Cross-outlet dedup: collapse "same story, different publisher" by comparing
#    normalized title similarity (0-1). 0.82 is a good default.
FUZZY_DEDUP = True
FUZZY_THRESHOLD = 0.80

# 4) News-feed cap: how many of the newest items the dashboard's News Feed tab
#    shows. The full set still populates the Award Tracker table. 0 = no cap.
FEED_MAX_ITEMS = 50


# Ensure working folders exist (fresh clone / CI runner safe)
for _d in (DATA_DIR, LOGS_DIR, OUTPUT_DIR):
    os.makedirs(_d, exist_ok=True)
