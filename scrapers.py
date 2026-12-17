"""
scrapers.py — Stage 1 of the SUBSEAWATCH pipeline.

Fetches competitor award/corporate news from the sources defined in
config.SOURCES and writes a flat list of RAW items to data/raw_items.json.

Each raw item:
{
    "co":       "S7",                 # source company code
    "source":   "Subsea7 ... (RSS)",  # human-readable source name
    "title":    "...",
    "url":      "https://...",
    "summary":  "...",                # short text (may be empty)
    "date":     "2026-05-14",         # ISO date (best effort)
}

Design notes
------------
* No third-party feed library required — RSS/Atom is parsed with the
  stdlib xml parser, HTML with BeautifulSoup.
* Every source is wrapped in try/except so one dead site never kills the run.
* Google News RSS is used as a resilient fallback per competitor; swap in
  direct company newsroom URLs (type="html") whenever you have stable
  selectors.
"""

import json
import time
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

import config

log = logging.getLogger("scrapers")


# ----------------------------------------------------------------------
# HTTP helper
# ----------------------------------------------------------------------
def _get(url):
    headers = {"User-Agent": config.USER_AGENT, "Accept": "*/*"}
    resp = requests.get(url, headers=headers, timeout=config.REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp


def _iso_date(value):
    """Best-effort parse of an RSS/HTML date string into 'YYYY-MM-DD'."""
    if not value:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    value = value.strip()
    # RFC-822 (RSS pubDate)
    try:
        return parsedate_to_datetime(value).strftime("%Y-%m-%d")
    except Exception:
        pass
    # ISO-ish
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d", "%d %b %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(value[:len(fmt) + 6], fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ----------------------------------------------------------------------
# RSS / Atom parser
# ----------------------------------------------------------------------
def scrape_rss(source):
    items = []
    resp = _get(source["url"])
    root = ET.fromstring(resp.content)

    # Strip namespaces for simpler matching
    def tag(el):
        return el.tag.split("}")[-1].lower()

    # RSS <item> and Atom <entry>
    nodes = [el for el in root.iter() if tag(el) in ("item", "entry")]
    for node in nodes[: config.MAX_ITEMS_PER_SOURCE]:
        title = url = summary = date_raw = ""
        for child in node:
            t = tag(child)
            if t == "title":
                title = (child.text or "").strip()
            elif t == "link":
                # Atom uses href attribute; RSS uses text
                url = (child.get("href") or child.text or "").strip()
            elif t in ("description", "summary", "content"):
                summary = BeautifulSoup(child.text or "", "html.parser").get_text(" ", strip=True)
            elif t in ("pubdate", "published", "updated", "date"):
                date_raw = (child.text or "").strip()
        if not title:
            continue
        items.append({
            "co": source["co"],
            "source": source["name"],
            "title": title,
            "url": url,
            "summary": summary[:400],
            "date": _iso_date(date_raw),
        })
    return items


# ----------------------------------------------------------------------
# Generic HTML listing parser
# ----------------------------------------------------------------------
def scrape_html(source):
    items = []
    resp = _get(source["url"])
    soup = BeautifulSoup(resp.text, "lxml")
    for node in soup.select(source["item_selector"])[: config.MAX_ITEMS_PER_SOURCE]:
        title_el = node.select_one(source.get("title_selector", "a"))
        link_el = node.select_one(source.get("link_selector", "a"))
        date_el = node.select_one(source.get("date_selector", "time"))
        if not title_el:
            continue
        title = title_el.get_text(" ", strip=True)
        url = ""
        if link_el:
            url = link_el.get("href", "")
            if url.startswith("/"):
                # make absolute
                base = "/".join(source["url"].split("/")[:3])
                url = base + url
        date_raw = ""
        if date_el:
            date_raw = date_el.get("datetime") or date_el.get_text(strip=True)
        items.append({
            "co": source["co"],
            "source": source["name"],
            "title": title,
            "url": url,
            "summary": "",
            "date": _iso_date(date_raw),
        })
    return items


# ----------------------------------------------------------------------
# Orchestration
# ----------------------------------------------------------------------
def scrape_all():
    all_items = []
    for source in config.SOURCES:
        try:
            log.info("Scraping %s (%s)", source["name"], source["type"])
            if source["type"] == "rss":
                items = scrape_rss(source)
            elif source["type"] == "html":
                items = scrape_html(source)
            else:
                log.warning("Unknown source type: %s", source["type"])
                items = []
            log.info("  -> %d items", len(items))
            all_items.extend(items)
        except Exception as exc:  # never let one source kill the run
            log.error("  !! failed: %s", exc)
        time.sleep(config.REQUEST_DELAY)
    return all_items


def main():
    items = scrape_all()
    with open(config.RAW_ITEMS_PATH, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    log.info("Wrote %d raw items -> %s", len(items), config.RAW_ITEMS_PATH)
    return items


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    main()
