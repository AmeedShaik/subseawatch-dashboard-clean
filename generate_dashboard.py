"""
generate_dashboard.py — Stage 4 of the SUBSEAWATCH pipeline.

Reads the classified/deduped store (data/awards.json), builds the LIVE_AWARDS
JSON array, and injects it into templates/dashboard_template.html by replacing
the two placeholders the template ships with:

    const LIVE_AWARDS = __LIVE_AWARDS_JSON__;
    "Last scraper run: __LAST_RUN_TIMESTAMP__ ..."

The rendered file is written to output/dashboard.html. The template's own
SEED_AWARDS (curated benchmark + merger note) are preserved automatically —
we only swap the live array, exactly as the template comments describe.
"""

import os
import json
import logging
from datetime import datetime

import config

log = logging.getLogger("generate")

LIVE_PLACEHOLDER = "__LIVE_AWARDS_JSON__"
TS_PLACEHOLDER = "__LAST_RUN_TIMESTAMP__"
FEEDMAX_PLACEHOLDER = "__FEED_MAX__"


def _write_favicon(output_dir):
    """Write a tiny 16x16 teal favicon.ico so browsers stop logging 404s.
    Pure-stdlib: builds a minimal 32-bit BMP-in-ICO, no dependencies."""
    import struct
    path = os.path.join(output_dir, "favicon.ico")
    if os.path.exists(path):
        return
    w = h = 16
    # SUBSEAWATCH teal #4fd1c5 (BGRA, top-down rows for ICO/BMP)
    b, g, r, a = 0xC5, 0xD1, 0x4F, 0xFF
    px = bytes([b, g, r, a]) * (w * h)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(px), 0, 0, 0, 0)
    and_mask = b"\x00" * (h * 4)          # 1bpp AND mask, 4 bytes/row * 16
    img = dib + px + and_mask
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(img), 22)
    with open(path, "wb") as fh:
        fh.write(header + entry + img)

# only these keys are needed by the front-end (keep the payload lean)
LIVE_FIELDS = ["date", "co", "operator", "project", "region", "scope", "value", "band", "tag", "url"]


def build_live_array(items):
    live = []
    for it in items:
        live.append({k: it.get(k, "") for k in LIVE_FIELDS})
    return live


def render(items, template_path=None, output_path=None):
    template_path = template_path or config.TEMPLATE_PATH
    output_path = output_path or config.DASHBOARD_OUTPUT

    with open(template_path, encoding="utf-8") as fh:
        html = fh.read()

    live = build_live_array(items)
    live_json = json.dumps(live, ensure_ascii=False, indent=2)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if LIVE_PLACEHOLDER not in html:
        log.warning("Placeholder %s not found — template may already be rendered.",
                    LIVE_PLACEHOLDER)
    html = html.replace(LIVE_PLACEHOLDER, live_json)
    html = html.replace(TS_PLACEHOLDER, timestamp)
    html = html.replace(FEEDMAX_PLACEHOLDER, str(getattr(config, "FEED_MAX_ITEMS", 0)))

    # update the feed count meta text ("23 items · live web search, ...")
    html = _update_feed_count(html, len(live))

    # inject a browser auto-refresh so the page reloads after each regeneration
    html = _inject_auto_refresh(html, config.AUTO_REFRESH_SECONDS)

    # shared navigation bar (NEWS FEED / ANALYTICS / TECHNOLOGY / BID MATRIX)
    import generate_pages
    html = generate_pages.inject_nav(html, "feed")

    import news_extras                  # v2.8: watch items + company facts
    html = news_extras.inject(html)
    import market_news                  # v2.9: worldwide subsea market section
    html = market_news.inject(html)
    import autopilot                   # v2.21: latest reports under the watch banner
    html = autopilot.inject(html)
    out_dir = os.path.dirname(output_path)
    os.makedirs(out_dir, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(html)
    _write_favicon(out_dir)
    log.info("Rendered dashboard (%d live items, feed cap %s) -> %s",
             len(live), getattr(config, "FEED_MAX_ITEMS", 0), output_path)
    return output_path


def _inject_auto_refresh(html, seconds):
    if not seconds or seconds <= 0:
        return html
    tag = f'<meta http-equiv="refresh" content="{int(seconds)}">'
    if 'http-equiv="refresh"' in html:  # avoid duplicates on re-render
        return html
    return html.replace("<head>", "<head>\n" + tag, 1)


def _update_feed_count(html, n):
    import re
    return re.sub(
        r"(\d+ items · live web search,)[^<]*",
        f"{n} items · live web search, {datetime.now():%b %Y}",
        html,
        count=1,
    )


def main():
    with open(config.AWARDS_DB_PATH, encoding="utf-8") as fh:
        items = json.load(fh)
    return render(items)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    main()

# v2.3 patch applied
