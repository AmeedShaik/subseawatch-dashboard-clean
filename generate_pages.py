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
v2.4  : live panels - TECHNOLOGY (tech news per competitor) and BID MATRIX (regional awards).
"""
import json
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
    ("opportunities", "OPPORTUNITIES", "opportunities.html", None),
    ("warroom", "WAR-ROOM", "war-room.html", "war-room.html"),
    ("help", "HELP", "help.html", None),
]
NAV_MARK = "<!--sw-nav-->"

NAV_CSS = (
    "<style>"
    ".sw-nav{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:8px 18px;"
    "background:#0a0f11;border-bottom:1px solid #1d2a2f;font:11px var(--sw-mono);"
    "position:relative;z-index:1000}"
    ".sw-nav-brand{font:700 15px var(--sw-sans);color:#d7e3e6;margin-right:12px;letter-spacing:.5px}"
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


# ------------------------------------------------------------------ v2.5 shared typography
# One font system on every page:
#   --sw-sans  body text + headings   (Segoe UI on Windows, system UI elsewhere)
#   --sw-mono  labels, nav, tags, numbers
# Every font declaration in a page is remapped to one of these two, keeping the page's own
# intent (mono stays mono, everything else becomes sans). External web fonts are removed.
SW_SANS = '"Segoe UI", "Segoe UI Variable", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif'
SW_MONO = '"Cascadia Mono", "Cascadia Code", Consolas, "SF Mono", Menlo, "DejaVu Sans Mono", monospace'
THEME_MARK = "<!--sw-theme-->"
THEME_CSS = (THEME_MARK + '<style id="sw-theme">'
             ':root{--sw-sans:' + SW_SANS + ';--sw-mono:' + SW_MONO + '}'
             'html,body{font-family:var(--sw-sans)}'
             'h1,h2,h3,h4,h5,h6{font-family:var(--sw-sans);letter-spacing:-.01em}'
             'code,kbd,pre,samp{font-family:var(--sw-mono)}'
             'button,input,select,textarea{font-family:inherit}'
             '</style>')

_MONO_HINTS = ("mono", "consolas", "courier", "menlo", "code")
_GENERIC = r"(?:serif|sans-serif|monospace|system-ui|ui-monospace|ui-sans-serif|cursive|fantasy)"
_SIZE = re.compile(r"(?:^|\s)(?:[\d.]+(?:px|em|rem|pt|%)|xx?-small|small|medium|large|xx?-large|smaller|larger)(?:/\S+)?\s+")
_BODY_SEL = re.compile(r"(?:^|[\s,>])(?:html|body|:root)(?=$|[\s,.:{\[>])")


def _family_var(families, force_sans=False):
    low = families.lower()
    if force_sans or not any(h in low for h in _MONO_HINTS):
        return "var(--sw-sans)"
    return "var(--sw-mono)"


def _fix_decls(decls, force_sans=False):
    # font-family: a, b, generic   and   --custom-prop: 'X', generic
    def fam(m):
        val = m.group(2).strip()
        if val.startswith("var(") or val in ("inherit", "initial", "unset"):
            return m.group(0)
        return m.group(1) + ":" + _family_var(val, force_sans)
    decls = re.sub(r"(font-family)\s*:\s*([^;}\"]+)", fam, decls)
    decls = re.sub(r"(--[\w-]+)\s*:\s*([^;}\"]*?,\s*" + _GENERIC + r")\s*(?=;|}|$)", fam, decls)

    # font: [style weight] size[/lh] families
    def short(m):
        val = m.group(1)
        sz = _SIZE.search(" " + val)
        if not sz:
            return m.group(0)
        cut = sz.end() - 1
        return "font:" + val[:cut].rstrip() + " " + _family_var(val[cut:], force_sans)
    decls = re.sub(r"(?<![\w-])font\s*:\s*([^;}\"]+)", short, decls)
    return decls


def _fix_css(css):
    def rule(m):
        sel, body = m.group(1), m.group(2)
        if "@font-face" in sel:
            return m.group(0)
        return sel + "{" + _fix_decls(body, bool(_BODY_SEL.search(sel.strip()))) + "}"
    css = re.sub(r"@import\s+url\([^)]*fonts\.(?:googleapis|gstatic)\.com[^)]*\)\s*;?", "", css)
    return re.sub(r"([^{}]+)\{([^{}]*)\}", rule, css)


def apply_theme(html):
    """Remap all page fonts to the shared SUBSEAWATCH typography. Idempotent."""
    if THEME_MARK in html:
        return html
    html = re.sub(r"<link[^>]+fonts\.(?:googleapis|gstatic)\.com[^>]*>\s*", "", html, flags=re.I)
    html = re.sub(r"(<style[^>]*>)(.*?)(</style>)",
                  lambda m: m.group(1) + _fix_css(m.group(2)) + m.group(3), html, flags=re.S | re.I)
    html = re.sub(r'(\sstyle=")([^"]*)(")',
                  lambda m: m.group(1) + _fix_decls(m.group(2)) + m.group(3), html)
    head = re.search(r"<head[^>]*>", html, re.I)
    if head:
        return html[:head.end()] + "\n" + THEME_CSS + html[head.end():]
    return THEME_CSS + html


def adopt_page(html, active, note=""):
    """For generated pages with their own header (analytics): drop it, add shared nav + theme."""
    html = re.sub(r"<header>.*?</header>", "", html, count=1, flags=re.S)
    return inject_nav(html, active, note)


def inject_nav(html, active, note=""):
    """Insert the shared nav right after <body>; idempotent."""
    if NAV_MARK in html:
        html = re.sub(re.escape(NAV_MARK) + r".*?</nav>", "", html, count=1, flags=re.S)
    m = re.search(r"<body[^>]*>", html, re.I)
    if not m:
        html = nav_html(active, note) + html
    else:
        html = html[:m.end()] + "\n" + nav_html(active, note) + "\n" + html[m.end():]
    import sw_labels                     # v2.9: FTI -> TechnipFMC on every page
    import freshness                       # v2.20: status chip on every page
    return freshness.chip(sw_labels.relabel(apply_theme(html)))


def _load_awards():
    try:
        with open(config.AWARDS_DB_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return []


def render_all(output_dir=None, items=None, scrape=False):
    """Render static tabs + live panels. items = award store; scrape = refresh tech signals."""
    import tech_intel
    from datetime import datetime
    output_dir = output_dir or config.OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)
    items = items if items is not None else _load_awards()
    db = tech_intel.update(scrape_now=scrape)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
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
        try:
            if key == "technology":
                html = tech_intel.inject_technology(html, db, stamp)
                import scorecards
                html = scorecards.inject_tech(html, db, stamp)
            elif key == "bids":
                html = tech_intel.inject_bid_matrix(html, items, stamp)
                import scorecards
                html = scorecards.inject_bid(html, items, stamp)
        except Exception as exc:
            log.warning("Live panel for %s failed (%s) - publishing report without it", label, exc)
        if key == "warroom":                                  # v2.18: live War-Room panels
            try:
                import warroom_live
                html = warroom_live.inject(html, items, stamp)
            except Exception as exc:
                log.warning("War-Room live data failed (%s) - publishing the page without it", exc)
        html = inject_nav(html, key, note=("WORKING TOOL · LIVE PANELS " + stamp if key == "warroom" else "REPORT: STATIC · LIVE PANELS: " + stamp))
        import sw_skin                      # v2.7: analytics design
        html = sw_skin.skin(html)
        out = os.path.join(output_dir, href)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(html)
        written.append(out)
    try:
        import opportunities                       # v2.13: OPPORTUNITIES tab
        opportunities.render(items, os.path.join(output_dir, "opportunities.html"))
    except Exception as exc:
        log.warning("Opportunities page failed (%s)", exc)
    try:
        import help_page                           # v2.19: HELP tab
        help_page.render(items, os.path.join(output_dir, "help.html"))
    except Exception as exc:
        log.warning("Help page failed (%s)", exc)
    log.info("Rendered %d tab(s) with live panels: %s", len(written),
             ", ".join(os.path.basename(w) for w in written))
    return written


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    render_all()
