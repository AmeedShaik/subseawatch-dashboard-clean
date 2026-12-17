"""
scrapy_spider.py — optional Scrapy variant of Stage 1 for SUBSEAWATCH.

Use this instead of scrapers.py when you want Scrapy's production-grade engine:
  * AutoThrottle (adaptive politeness) + concurrency
  * automatic retries, redirect & robots handling
  * per-domain throttling for broad crawls across many competitor sources
  * a mature middleware/extension ecosystem (scrapy-playwright for JS,
    scrapy-zyte-api for anti-ban, spidermon for monitoring)

Run standalone (writes the same data/raw_items.json the pipeline expects):

    python scrapy_spider.py

The output feeds classify.py -> store.py -> generate_dashboard.py unchanged.
"""

import json
import logging

import scrapy
from scrapy.crawler import CrawlerProcess

import config
from scrapers import _iso_date

log = logging.getLogger("scrapy_spider")


class SubseaNewsSpider(scrapy.Spider):
    name = "subseawatch"

    # Production-grade politeness / robustness baked in.
    custom_settings = {
        "USER_AGENT": config.USER_AGENT,
        "ROBOTSTXT_OBEY": True,
        "AUTOTHROTTLE_ENABLED": True,
        "AUTOTHROTTLE_START_DELAY": 1.0,
        "AUTOTHROTTLE_MAX_DELAY": 10.0,
        "AUTOTHROTTLE_TARGET_CONCURRENCY": 2.0,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 2,
        "RETRY_ENABLED": True,
        "RETRY_TIMES": 3,
        "DOWNLOAD_TIMEOUT": config.REQUEST_TIMEOUT,
        "LOG_LEVEL": "INFO",
        "FEEDS": {config.RAW_ITEMS_PATH: {"format": "json", "overwrite": True, "indent": 2}},
    }

    def start_requests(self):
        for source in config.SOURCES:
            yield scrapy.Request(
                source["url"],
                callback=self.parse_rss if source["type"] == "rss" else self.parse_html,
                cb_kwargs={"source": source},
                dont_filter=True,
            )

    # ---- RSS / Atom ----
    def parse_rss(self, response, source):
        # Scrapy's selector handles XML namespaces; strip them for simplicity.
        response.selector.remove_namespaces()
        nodes = response.xpath("//item | //entry")[: config.MAX_ITEMS_PER_SOURCE]
        for n in nodes:
            title = (n.xpath("./title/text()").get() or "").strip()
            url = (n.xpath("./link/@href").get() or n.xpath("./link/text()").get() or "").strip()
            summary = (n.xpath("./description/text() | ./summary/text()").get() or "").strip()
            date_raw = (n.xpath("./pubDate/text() | ./published/text() | ./updated/text()").get() or "").strip()
            if not title:
                continue
            yield {
                "co": source["co"], "source": source["name"], "title": title,
                "url": url, "summary": summary[:400], "date": _iso_date(date_raw),
            }

    # ---- HTML listing ----
    def parse_html(self, response, source):
        for node in response.css(source["item_selector"])[: config.MAX_ITEMS_PER_SOURCE]:
            title = node.css(source.get("title_selector", "a::text")).get()
            url = node.css(source.get("link_selector", "a::attr(href)")).get() or ""
            if url.startswith("/"):
                url = response.urljoin(url)
            date_raw = node.css(source.get("date_selector", "time::attr(datetime)")).get() or ""
            if not title:
                continue
            yield {
                "co": source["co"], "source": source["name"], "title": title.strip(),
                "url": url, "summary": "", "date": _iso_date(date_raw),
            }


def main():
    process = CrawlerProcess()
    process.crawl(SubseaNewsSpider)
    process.start()  # blocks until finished; writes config.RAW_ITEMS_PATH via FEEDS
    with open(config.RAW_ITEMS_PATH, encoding="utf-8") as fh:
        return json.load(fh)


if __name__ == "__main__":
    main()
