"""
classify.py — Stage 2 of the SUBSEAWATCH pipeline.

Turns RAW scraped items into structured AWARD records that match the shape
the dashboard's JS expects:

{
    "date":     "2026-05-14",
    "co":       "S7",
    "operator": "Equinor",              # best-effort
    "project":  "Bay du Nord FEED",     # derived from title
    "region":   "Canada",
    "scope":    "<full headline text>",
    "value":    "$1B+",                 # value band or "Undisclosed"
    "band":     "award",
    "tag":      "award",                # award | merger | financial
    "url":      "https://...",
}

Extraction is deliberately simple keyword/regex matching — a "first pass".
The dashboard's Sources tab already warns that fields must be verified
against the linked source before any external use.
"""

import re
import json
import logging

import config
from scrapers import _iso_date  # reuse the robust date normalizer

log = logging.getLogger("classify")

_MONEY_RE = re.compile(
    r"\$?\s*([\d]+(?:\.\d+)?)\s*(billion|bn|b|million|mn|m)\b", re.IGNORECASE
)

# A small operator gazetteer for pulling the likely operator out of a headline.
OPERATORS = [
    "bp", "Shell", "Equinor", "Petrobras", "ExxonMobil", "Exxon", "Chevron",
    "TotalEnergies", "Total", "Woodside", "Aramco", "Saudi Aramco", "PETRONAS",
    "Petronas", "Vår Energi", "Var Energi", "ENI", "Eni", "ConocoPhillips",
    "Wintershall", "OMV", "PTTEP", "CNOOC", "QatarEnergy", "bp/Equinor",
]


def detect_company(item):
    """Confirm or override the source's company code from the text."""
    text = (item["title"] + " " + item.get("summary", "")).lower()
    for co, kws in config.COMPANY_KEYWORDS.items():
        if any(k in text for k in kws):
            return co
    return item["co"]  # fall back to source code


def is_fti_noise(item):
    # FTI is now a tracked entity by default; only treat TechnipFMC mentions as
    # noise if DROP_FTI is explicitly re-enabled (benchmark-only mode).
    if not getattr(config, "DROP_FTI", False):
        return False
    text = (item["title"] + " " + item.get("summary", "")).lower()
    return any(k in text for k in config.FTI_KEYWORDS)


def is_relevant(item):
    """Relevance gate — keep only items with an award/corporate signal word."""
    if not getattr(config, "RELEVANCE_FILTER", False):
        return True
    text = (item["title"] + " " + item.get("summary", "")).lower()
    return any(k in text for k in config.RELEVANCE_KEYWORDS)


def resolve_company(item):
    """
    Company sanity-check. Returns a co code, or None to DROP the item.
    - If the headline names a competitor, trust the headline (reassign).
    - If it names no known competitor, fall back to the source's co code
      only when reassignment is disabled; otherwise drop as a cross-mention.
    """
    text = (item["title"] + " " + item.get("summary", "")).lower()
    named = [co for co, kws in config.COMPANY_KEYWORDS.items()
             if any(k in text for k in kws)]
    if not getattr(config, "COMPANY_REASSIGN", False):
        return named[0] if named else item["co"]
    if not named:
        return None                      # no competitor named -> drop
    if item["co"] in named:
        return item["co"]                # source agrees -> keep
    return named[0]                      # reassign to the named competitor


def detect_region(text):
    low = text.lower()
    for region, kws in config.REGION_KEYWORDS:
        if any(k in low for k in kws):
            return region
    return "Global"


def detect_operator(text):
    for op in OPERATORS:
        if re.search(r"\b" + re.escape(op) + r"\b", text, re.IGNORECASE):
            return op
    return "—"


def detect_value(text):
    """Return (value_label, band_label). Band mirrors 'award'/'deal' etc."""
    m = _MONEY_RE.search(text)
    if not m:
        return "Undisclosed", "n/a"
    num = float(m.group(1))
    unit = m.group(2).lower()
    millions = num * 1000 if unit in ("billion", "bn", "b") else num
    for threshold, label in config.VALUE_BANDS:
        if millions >= threshold:
            return label, "value"
    return "Undisclosed", "n/a"


def detect_tag(text):
    low = text.lower()
    # priority: merger > award > financial (a merger headline may also say "deal")
    if any(k in low for k in config.TAG_KEYWORDS["merger"]):
        return "merger"
    if any(k in low for k in config.TAG_KEYWORDS["award"]):
        return "award"
    if any(k in low for k in config.TAG_KEYWORDS["financial"]):
        return "financial"
    return "award"


def derive_project(title):
    """Trim source suffixes (' - Reuters', ' | Offshore') from Google-News titles."""
    clean = re.split(r"\s[-|–]\s", title)[0].strip()
    return clean[:120] if clean else title[:120]


def classify_item(item, co=None):
    text = item["title"] + " " + item.get("summary", "")
    value, band = detect_value(text)
    return {
        "date": _iso_date(item["date"]),
        "co": co or detect_company(item),
        "operator": detect_operator(text),
        "project": derive_project(item["title"]),
        "region": detect_region(text),
        "scope": item["title"],
        "value": value,
        "band": band,
        "tag": detect_tag(text),
        "url": item.get("url", ""),
        "source": item.get("source", ""),
    }


def classify_all(raw_items):
    out = []
    dropped_fti = dropped_rel = dropped_co = 0
    for item in raw_items:
        if is_fti_noise(item):
            dropped_fti += 1
            continue
        if not is_relevant(item):
            dropped_rel += 1
            continue
        co = resolve_company(item)
        if co is None:                      # no competitor named -> cross-mention
            dropped_co += 1
            continue
        try:
            out.append(classify_item(item, co=co))
        except Exception as exc:
            log.warning("classify failed for %r: %s", item.get("title"), exc)
    log.info("Filtered: -%d FTI, -%d off-topic, -%d cross-mention  => %d kept",
             dropped_fti, dropped_rel, dropped_co, len(out))
    return out


def main():
    with open(config.RAW_ITEMS_PATH, encoding="utf-8") as fh:
        raw = json.load(fh)
    classified = classify_all(raw)
    log.info("Classified %d / %d raw items", len(classified), len(raw))
    return classified


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    print(json.dumps(main()[:5], indent=2))
