"""
scrapers_pro.py — upgraded Stage-1 fetcher for SUBSEAWATCH.

Drop-in replacement for scrapers.py that adds a pluggable FETCH BACKEND:

    config.FETCH_BACKEND = "auto"      # scrapling if installed, else requests
                         = "scrapling"  # force Scrapling (stealth + adaptive)
                         = "requests"   # force the original lightweight path

Why this matters for THIS dashboard
------------------------------------
1. Anti-bot 403s  — competitor newsrooms (SLB, Baker Hughes, Saipem) sit behind
   Cloudflare/edge protection. Scrapling's Fetcher impersonates a real browser
   TLS fingerprint, and StealthyFetcher solves Cloudflare Turnstile, so the
   scrape stops returning empty. (Plain requests returned 403 in testing.)
2. Selectors that survive redesigns — mark elements with auto_save=True, then
   pass adaptive=True on later runs; Scrapling relocates the element by what it
   learned instead of a brittle CSS path that silently breaks after a redesign.

Everything downstream (classify.py -> store.py -> generate_dashboard.py) is
unchanged: this module emits the SAME raw-item dict shape as scrapers.py.
"""

import json
import time
import logging
from datetime import datetime, timezone

import config
from scrapers import _iso_date, scrape_rss as _requests_rss, scrape_html as _requests_html

log = logging.getLogger("scrapers_pro")

# ---- detect Scrapling once ------------------------------------------------
try:
    from scrapling.parser import Selector          # adaptive parser
    _HAS_SCRAPLING = True
except Exception:                                   # pragma: no cover
    _HAS_SCRAPLING = False

try:
    from scrapling.fetchers import Fetcher, StealthyFetcher, DynamicFetcher
    _HAS_FETCHERS = True
except Exception:
    _HAS_FETCHERS = False


def _backend():
    choice = getattr(config, "FETCH_BACKEND", "auto")
    if choice == "requests":
        return "requests"
    if choice == "scrapling":
        return "scrapling" if _HAS_SCRAPLING else "requests"
    # auto
    return "scrapling" if _HAS_SCRAPLING else "requests"


# ---------------------------------------------------------------------------
# Scrapling-powered fetch
# ---------------------------------------------------------------------------
def _scrapling_get(url, source):
    """
    Fetch a page with the right tier of Scrapling fetcher.
    source['stealth'] == True  -> StealthyFetcher (Cloudflare Turnstile)
    source['dynamic'] == True  -> DynamicFetcher  (JS-rendered listings)
    else                       -> Fetcher         (fast static + TLS impersonate)
    Returns a Scrapling Response (which behaves like a Selector).
    """
    if not _HAS_FETCHERS:
        raise RuntimeError("scrapling[fetchers] not installed")
    if source.get("stealth"):
        return StealthyFetcher.fetch(url, headless=True, network_idle=True)
    if source.get("dynamic"):
        return DynamicFetcher.fetch(url, headless=True, network_idle=True)
    return Fetcher.get(url, impersonate="chrome", stealthy_headers=True)


def _scrapling_html(source):
    """HTML listing scrape using adaptive selectors that survive redesigns."""
    page = _scrapling_get(source["url"], source)
    items = []
    nodes = page.css(source["item_selector"], auto_save=True, adaptive=True)
    for node in nodes[: config.MAX_ITEMS_PER_SOURCE]:
        title_el = node.css(source.get("title_selector", "a::text"), adaptive=True)
        title = (title_el.get() if hasattr(title_el, "get") else None) or ""
        href = node.css(source.get("link_selector", "a::attr(href)"), adaptive=True)
        url = (href.get() if hasattr(href, "get") else None) or ""
        if url.startswith("/"):
            url = "/".join(source["url"].split("/")[:3]) + url
        date_sel = node.css(source.get("date_selector", "time::attr(datetime)"), adaptive=True)
        date_raw = (date_sel.get() if hasattr(date_sel, "get") else None) or ""
        if not title.strip():
            continue
        items.append({
            "co": source["co"], "source": source["name"],
            "title": title.strip(), "url": url,
            "summary": "", "date": _iso_date(date_raw),
        })
    return items


def _scrapling_rss(source):
    """Fetch an RSS feed via Scrapling (browser-grade headers dodge feed 403s)."""
    page = _scrapling_get(source["url"], source)
    xml = page.body if hasattr(page, "body") else str(page)
    from xml.etree import ElementTree as ET
    from bs4 import BeautifulSoup
    root = ET.fromstring(xml if isinstance(xml, (bytes, str)) else xml.encode())
    tag = lambda el: el.tag.split("}")[-1].lower()
    out = []
    for node in [e for e in root.iter() if tag(e) in ("item", "entry")][: config.MAX_ITEMS_PER_SOURCE]:
        title = url = summary = date_raw = ""
        for c in node:
            t = tag(c)
            if t == "title":
                title = (c.text or "").strip()
            elif t == "link":
                url = (c.get("href") or c.text or "").strip()
            elif t in ("description", "summary", "content"):
                summary = BeautifulSoup(c.text or "", "html.parser").get_text(" ", strip=True)
            elif t in ("pubdate", "published", "updated", "date"):
                date_raw = (c.text or "").strip()
        if title:
            out.append({"co": source["co"], "source": source["name"], "title": title,
                        "url": url, "summary": summary[:400], "date": _iso_date(date_raw)})
    return out


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def _scrape_sources(sources, backend):
    all_items = []
    for source in sources:
        try:
            log.info("Scraping %s [%s/%s]", source["name"], source["type"], backend)
            if backend == "scrapling" and _HAS_FETCHERS:
                items = _scrapling_rss(source) if source["type"] == "rss" else _scrapling_html(source)
            else:
                items = _requests_rss(source) if source["type"] == "rss" else _requests_html(source)
            log.info("  -> %d items", len(items))
            all_items.extend(items)
        except Exception as exc:
            log.error("  !! %s failed: %s — retrying on requests backend", source["name"], exc)
            try:  # graceful fallback per-source
                items = _requests_rss(source) if source["type"] == "rss" else _requests_html(source)
                all_items.extend(items)
                log.info("  -> %d items (fallback)", len(items))
            except Exception as exc2:
                log.error("  !! fallback also failed: %s", exc2)
        time.sleep(config.REQUEST_DELAY)
    return all_items


def scrape_all():
    backend = _backend()
    log.info("Fetch backend: %s (scrapling=%s, fetchers=%s)",
             backend, _HAS_SCRAPLING, _HAS_FETCHERS)
    items = _scrape_sources(config.SOURCES, backend)

    # Auto-fallback: if the primary newsrooms under-deliver (untuned selectors,
    # stealth browser not installed, site down), re-run on the RSS fallback set.
    min_items = getattr(config, "PRIMARY_MIN_ITEMS", 0)
    using_primary = getattr(config, "USE_PRIMARY_SOURCES", False)
    fallback = getattr(config, "FALLBACK_SOURCES", [])
    if using_primary and min_items and len(items) < min_items and fallback:
        log.warning("Primary sources yielded only %d (<%d) items — "
                    "auto-falling back to Google-News RSS set.", len(items), min_items)
        items = _scrape_sources(fallback, backend)
    return items


def main():
    items = scrape_all()
    with open(config.RAW_ITEMS_PATH, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    log.info("Wrote %d raw items -> %s", len(items), config.RAW_ITEMS_PATH)
    return items


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    main()
