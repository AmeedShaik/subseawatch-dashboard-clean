"""
run_pipeline.py — one-shot orchestrator for SUBSEAWATCH.

Runs the full chain end to end:

    scrapers.py  ->  classify.py  ->  store.py  ->  generate_dashboard.py

Usage:
    python run_pipeline.py                # full run, render to output/dashboard.html
    python run_pipeline.py --serve 8000   # full run, then serve output/ on :8000
    python run_pipeline.py --no-scrape    # re-render from existing store only

Schedule this file (cron / Task Scheduler) to keep the dashboard "live".
See README.md for scheduling snippets and an optional auto-refresh meta tag.
"""

import os
import sys
import logging
import argparse

import config
import classify
import store
import generate_dashboard
import generate_analytics
import generate_pages
import enrich

# Prefer the upgraded fetcher (Scrapling stealth + adaptive) when available;
# it transparently falls back to the plain-requests scraper per source.
try:
    import scrapers_pro as scrapers
except Exception:
    import scrapers


def setup_logging():
    os.makedirs(config.LOGS_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(config.LOG_PATH, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def apply_source_choice(choice):
    """Override the active source set at runtime from --source primary|rss."""
    if not choice:
        return
    use_primary = (choice == "primary")
    config.USE_PRIMARY_SOURCES = use_primary
    config.SOURCES = config.PRIMARY_SOURCES if use_primary else config.FALLBACK_SOURCES
    logging.getLogger("pipeline").info(
        "Source set: %s (%d sources)",
        "PRIMARY newsrooms" if use_primary else "Google-News RSS fallback",
        len(config.SOURCES),
    )


def run(scrape=True):
    log = logging.getLogger("pipeline")
    log.info("=" * 60)
    log.info("SUBSEAWATCH pipeline start")

    if scrape:
        raw = scrapers.main()
        try:                                          # v2.20: heartbeat - did the scrape really return data?
            import freshness
            freshness.record_scrape(len(raw or []))
        except Exception as exc:
            log.warning("freshness heartbeat failed (%s)", exc)
        classified = classify.classify_all(raw)
        log.info("Classified %d competitor items", len(classified))
    else:
        classified = []
        log.info("--no-scrape: skipping fetch, re-rendering from store")

    merged = store.store(classified)

    # Phase A: AI/rule classification + story clustering (upgrades whole store)
    merged = enrich.enrich(merged, use_ai=os.getenv("AI_CLASSIFY", "0") == "1")
    store.save_db(merged)

    import market_news                     # v2.9
    market_news.update(scrape_now=scrape)
    try:                                          # v2.21: autopilot - company figures + watch evidence
        import autopilot
        autopilot.run(network=scrape)
    except Exception as exc:
        log.warning("autopilot failed (%s)", exc)
    out = generate_dashboard.render(enrich.visible(merged))   # noise hidden from feed
    generate_analytics.render(merged)                          # Phase B: analytics.html
    generate_pages.render_all(items=merged, scrape=scrape)                                 # v2.3: static tabs
    log.info("Pipeline complete -> %s", out)
    return out


def serve(port):
    import http.server
    import socketserver
    os.chdir(config.OUTPUT_DIR)
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", port), handler) as httpd:
        print(f"Serving {config.OUTPUT_DIR} at http://localhost:{port}/dashboard.html")
        httpd.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SUBSEAWATCH live pipeline")
    ap.add_argument("--no-scrape", action="store_true", help="skip scraping, re-render only")
    ap.add_argument("--serve", type=int, metavar="PORT", help="serve output/ after running")
    ap.add_argument("--source", choices=["primary", "rss"], default=None,
                    help="which source set to scrape: 'primary' (competitor newsrooms) "
                         "or 'rss' (Google-News fallback). Overrides config for this run.")
    args = ap.parse_args()

    setup_logging()
    apply_source_choice(args.source)
    run(scrape=not args.no_scrape)
    if args.serve:
        serve(args.serve)

# v2.3 patch applied
