"""
sw_skin.py - SUBSEAWATCH v2.7: one visual design for every page (the ANALYTICS look).

Applied at publish time to TECHNOLOGY and BID MATRIX (your files in pages/ are not changed):
  1. Colours   - every colour in the page's CSS is mapped onto the analytics palette:
                 dark backgrounds -> bg / panel, borders -> line, greys -> text / muted,
                 blue-cyan accents -> teal accent. Brand / status colours (red, amber, green,
                 purple...) are kept so the content still reads the same.
  2. Company colours - identical to ANALYTICS on every page
                 (FTI teal, SLB blue, Baker Hughes purple, Subsea7 amber, Saipem pink).
  3. Shape     - rounded cards/buttons become the analytics square style (dots stay round).
  4. Type      - analytics scale: compact headings, uppercase spaced table headers and
                 labels, the same nav/tab "chip" style, same panels for the live sections.
Change the look for all pages in one place: TOKENS and COMPANY below.
"""
import colorsys
import re

TOKENS = {  # = generate_analytics.py :root
    "bg": "#0a0f11", "panel": "#0f1619", "line": "#1d2a2f",
    "txt": "#d7e3e6", "mut": "#6f8a91", "acc": "#2dd4bf",
    "warn": "#f97316", "bad": "#ef4444", "ok": "#22c55e",
}
COMPANY = {  # same as ANALYTICS charts
    "FTI": "#2dd4bf", "TFMC": "#2dd4bf", "SLB": "#60a5fa", "BH": "#a78bfa", "BKR": "#a78bfa",
    "S7": "#f59e0b", "SAI": "#f472b6", "SPM": "#f472b6", "AKSO": "#34d399", "MDR": "#fb923c",
}
MARK = "<!--sw-skin-->"

_HEX = re.compile(r"#([0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_RGB = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*([\d.]+%?)\s*)?\)")


def _rgb_of(hexstr):
    h = hexstr.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def map_rgb(r, g, b):
    """Return the analytics-palette hex for a colour, or None to keep it."""
    mx, mn = max(r, g, b) / 255, min(r, g, b) / 255
    light, chroma = (mx + mn) / 2, mx - mn
    hue = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)[0] * 360
    if light < 0.2 and chroma < 0.25:                       # dark surfaces
        if light < 0.075:
            return TOKENS["bg"]
        if light < 0.13:
            return TOKENS["panel"]
        return TOKENS["line"]
    if chroma < 0.2:                                        # greys / slate
        if light > 0.7:
            return TOKENS["txt"]
        if light > 0.3:
            return TOKENS["mut"]
        return TOKENS["line"]
    if 185 <= hue <= 210 and 0.35 <= light <= 0.85:         # blue-cyan accents
        return TOKENS["acc"]
    return None


def recolor_css(css):
    def hx(m):
        h = m.group(1)
        new = map_rgb(*_rgb_of(h))
        if not new:
            return m.group(0)
        return new + (h[6:8] if len(h) == 8 else "")

    def rg(m):
        new = map_rgb(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if not new:
            return m.group(0)
        r, g, b = _rgb_of(new)
        return "rgba(%d,%d,%d,%s)" % (r, g, b, m.group(4)) if m.group(4) else "rgb(%d,%d,%d)" % (r, g, b)

    return _RGB.sub(rg, _HEX.sub(hx, css))


def square_corners(css):
    """Cards/buttons -> 2px corners (analytics style); circles and pills stay as they are."""
    def one(v):
        n = re.fullmatch(r"([\d.]+)px", v)
        return "2px" if n and 3 <= float(n.group(1)) <= 30 else v
    return re.sub(r"(border-radius\s*:\s*)([^;}!]+)",
                  lambda m: m.group(1) + " ".join(one(x) for x in m.group(2).split()), css)


def company_colors(html):
    """Bid matrix COMP_META / TFMC colours -> analytics company colours."""
    for code, col in COMPANY.items():
        html = re.sub(r'(\b%s\s*:\s*\{[^{}]*?color\s*:\s*")#[0-9A-Fa-f]{3,6}"' % re.escape(code),
                      lambda m, c=col: m.group(1) + c + '"', html)
    return html


SKIN_CSS = """<style id="sw-skin">
:root{--sw-bg:%(bg)s;--sw-panel:%(panel)s;--sw-line:%(line)s;--sw-txt:%(txt)s;--sw-mut:%(mut)s;--sw-acc:%(acc)s}
html,body{background:var(--sw-bg)!important;color:var(--sw-txt)}
h1{font-size:clamp(26px,3vw,38px)!important;line-height:1.15!important;font-weight:700!important;letter-spacing:-.01em!important}
h2{font-size:clamp(18px,1.7vw,22px)!important;line-height:1.25!important;font-weight:700!important}
h3{font-size:15px!important;line-height:1.3!important}
th{font-family:var(--sw-mono)!important;font-weight:400!important;font-size:10px!important;letter-spacing:1.5px!important;text-transform:uppercase!important;color:var(--sw-mut)!important}
td,th{border-color:var(--sw-line)!important}
a{color:var(--sw-acc)}
.nav-link,.tab{font-family:var(--sw-mono)!important;font-size:11px!important;letter-spacing:1.5px!important;text-transform:uppercase;
 color:var(--sw-mut)!important;background:transparent!important;border:1px solid var(--sw-line)!important;border-radius:0!important;
 padding:6px 12px!important;margin:0 6px 0 0!important;box-shadow:none!important}
.nav-link:hover,.tab:hover,.nav-link:focus-visible,.tab:focus-visible{color:var(--sw-acc)!important;border-color:var(--sw-acc)!important;outline:none}
.nav-link.active,.tab.active{color:var(--sw-acc)!important;border-color:var(--sw-acc)!important;background:transparent!important}
.nav-link::after,.tab::after,.nav-link::before,.tab::before{display:none!important}
.swl,.swc{background:var(--sw-panel)!important;border:1px solid var(--sw-line)!important;border-radius:0!important}
.swl h4,.swc h4{color:var(--sw-txt)!important;font-size:12px!important;letter-spacing:2px!important}
.swl .m,.swc .m{color:var(--sw-mut)!important}
::selection{background:rgba(45,212,191,.25)}
</style>""" % TOKENS


def skin(html):
    """Apply the analytics design to a page. Idempotent."""
    if MARK in html:
        return html
    html = re.sub(r"(<style[^>]*>)(.*?)(</style>)",
                  lambda m: m.group(1) + square_corners(recolor_css(m.group(2))) + m.group(3),
                  html, flags=re.S | re.I)
    html = re.sub(r'(\sstyle=")([^"]*)(")',
                  lambda m: m.group(1) + square_corners(recolor_css(m.group(2))) + m.group(3), html)
    html = company_colors(html)
    if re.search(r"</head>", html, re.I):
        return re.sub(r"</head>", lambda m: MARK + SKIN_CSS + "\n</head>", html, count=1, flags=re.I)
    return MARK + SKIN_CSS + html
