"""
generate_pages.py - extra static tabs + one shared navigation bar for every page.

Tabs:
  NEWS FEED   index.html       (generate_dashboard.py)
  ANALYTICS   analytics.html   (generate_analytics.py)
  TECHNOLOGY  technology.html  (pages/technology.html - competitor technology deep dive)
  BID MATRIX  bid-matrix.html  (pages/bid-matrix.html - regional bid strategy matrix)

To add another tab: drop an .html file in pages/ and add a row to TABS.
To update content: edit the file in pages/ and push - the workflow republishes it.

v2.3.1: no backslashes inside f-string expressions (Python 3.11 compatible).
"""
import logging
import os
import re

import config

log = logging.getLogger("pages")
PAGES_DIR = os.path.join(config.BASE_DIR, "pages")

# (key, label, published file name, source file in pages/ or None if generated elsewhere)
TABS = [
    ("feed", "NEWS FEED", "index.html", None),
    ("analytics", "ANALYTICS", "analytics.html", None),
    ("technology", "TECHNOLOGY", "technology.html", "technology.html"),
    ("bids", "BID MATRIX", "bid-matrix.html", "bid-matrix.html"),
]
NAV_MARK = "<!--sw-nav-->"

NAV_CSS = (
    "<style>"
    ".sw-nav{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:8px 18px;"
    "background:#0a0f11;border-bottom:1px solid #1d2a2f;font:11px ui-monospace,Consolas,monospace;"
    "position:relative;z-index:1000}"
    ".sw-nav-brand{font:700 14px Georgia,serif;color:#d7e3e6;margin-right:12px;letter-spacing:.5px}"
    ".sw-nav-brand b{color:#2dd4bf}"
    ".sw-nav-a{color:#6f8a91;text-decoration:none;border:1px solid #1d2a2f;padding:5px 11px;letter-spacing:1.5px}"
    ".sw-nav-a:hover,.sw-nav-a:focus-visible{color:#2dd4bf;border-color:#2dd4bf;outline:none}"
    ".sw-nav-a.sw-on{color:#2dd4bf;border-color:#2dd4bf}"
    ".sw-nav-note{margin-left:auto;color:#6f8a91;font-size:10px;letter-spacing:1px}"
    "</style>"
)


def nav_html(active, note=""):
    parts = []
    for key, label, href, _src in TABS:
        on = key == active
        cls = "sw-nav-a sw-on" if on else "sw-nav-a"
        cur = ' aria-current="page"' if on else ""
        parts.append('<a href="' + href + '" class="' + cls + '"' + cur + '>' + label + '</a>')
    note_html = '<span class="sw-nav-note">' + note + '</span>' if note else ""
    return (NAV_MARK + NAV_CSS +
            '<nav class="sw-nav" aria-label="SUBSEAWATCH sections">'
            '<span class="sw-nav-brand">SUBSEA<b>WATCH</b></span>'
            + "".join(parts) + note_html + '</nav>')


def inject_nav(html, active, note=""):
    """Insert the shared nav right after <body>; idempotent."""
    if NAV_MARK in html:
        html = re.sub(re.escape(NAV_MARK) + r".*?</nav>", "", html, count=1, flags=re.S)
    m = re.search(r"<body[^>]*>", html, re.I)
    if not m:
        return nav_html(active, note) + html
    return html[:m.end()] + "\n" + nav_html(active, note) + "\n" + html[m.end():]


def render_all(output_dir=None):
    output_dir = output_dir or config.OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)
    written = []
    for key, label, href, src in TABS:
        if not src:
            continue
        path = os.path.join(PAGES_DIR, src)
        if not os.path.exists(path):
            log.warning("Tab %s skipped - %s not found", label, path)
            continue
        with open(path, encoding="utf-8") as fh:
            html = fh.read()
        html = inject_nav(html, key, note="REFERENCE REPORT · NOT LIVE DATA")
        out = os.path.join(output_dir, href)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(html)
        written.append(out)
    log.info("Rendered %d static tab(s): %s", len(written), ", ".join(os.path.basename(w) for w in written))
    return written


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    render_all()
