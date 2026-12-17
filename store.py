"""
store.py — Stage 3 of the SUBSEAWATCH pipeline.

Merges freshly classified items into a persistent JSON store
(data/awards.json), de-duplicating and pruning old entries.

Dedup key: normalized (url) OR normalized (co + project) when url missing.
This lets the same story from two feeds collapse into one row, and lets a
re-run update an existing item's fields without creating a duplicate.
"""

import os
import re
import json
import logging
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone

import config

log = logging.getLogger("store")

_STOPWORDS = {"the", "a", "an", "for", "of", "in", "on", "to", "and", "with",
              "by", "at", "as", "its", "from", "offshore", "subsea", "contract",
              "award", "awarded", "wins", "won", "project"}


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _title_key(text):
    """Normalized bag of significant words for fuzzy story matching."""
    words = re.findall(r"[a-z0-9]+", _norm(text))
    return " ".join(w for w in words if w not in _STOPWORDS)


def _similar(a, b):
    """Robust title similarity: max of sequence ratio and token-set overlap.
    Sequence ratio catches near-identical wire copy; token overlap catches
    reworded-but-same-facts headlines from different outlets."""
    seq = SequenceMatcher(None, a, b).ratio()
    ta, tb = set(a.split()), set(b.split())
    if ta and tb:
        # overlap coefficient (intersection / smaller set) — tolerant of length diffs
        overlap = len(ta & tb) / min(len(ta), len(tb))
    else:
        overlap = 0.0
    return max(seq, overlap)


def fuzzy_dedup(items):
    """Collapse 'same story, different publisher' by title similarity.
    Keeps the earliest-dated / most-complete record of each cluster."""
    if not getattr(config, "FUZZY_DEDUP", False):
        return items
    thresh = getattr(config, "FUZZY_THRESHOLD", 0.82)
    kept = []
    keys = []
    removed = 0
    # process newest-first so the surviving record keeps richest metadata
    for it in sorted(items, key=lambda x: x.get("date", ""), reverse=True):
        k = _title_key(it.get("project") or it.get("scope") or "")
        dup_idx = None
        for i, existing_k in enumerate(keys):
            if kept[i]["co"] == it["co"] and _similar(k, existing_k) >= thresh:
                dup_idx = i
                break
        if dup_idx is None:
            kept.append(it)
            keys.append(k)
        else:
            removed += 1
            # keep the earliest date across the cluster
            kept[dup_idx]["date"] = min(kept[dup_idx]["date"], it["date"])
    if removed:
        log.info("Fuzzy dedup: collapsed %d cross-outlet duplicates", removed)
    return kept


def _key(item):
    url = _norm(item.get("url"))
    if url:
        # drop query/fragment noise from google-news redirects
        return url.split("?")[0]
    return f"{item.get('co')}::{_norm(item.get('project'))}"


def load_db():
    if not os.path.exists(config.AWARDS_DB_PATH):
        return []
    try:
        with open(config.AWARDS_DB_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        log.warning("Could not read DB (%s) — starting fresh", exc)
        return []


def prune(items):
    cutoff = datetime.now(timezone.utc) - timedelta(days=config.LOOKBACK_DAYS)
    kept = []
    for it in items:
        try:
            d = datetime.strptime(it["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if d >= cutoff:
                kept.append(it)
        except Exception:
            kept.append(it)  # keep undated items rather than lose them
    return kept


def merge(existing, incoming):
    index = {_key(it): it for it in existing}
    added = updated = 0
    for it in incoming:
        k = _key(it)
        if k in index:
            # refresh mutable fields but keep earliest seen date
            old = index[k]
            old_date = old.get("date", it["date"])
            it_merged = {**old, **it}
            it_merged["date"] = min(old_date, it["date"])
            index[k] = it_merged
            updated += 1
        else:
            index[k] = it
            added += 1
    merged = prune(list(index.values()))
    merged = fuzzy_dedup(merged)
    merged.sort(key=lambda x: x.get("date", ""), reverse=True)
    log.info("Merge complete: +%d new, %d updated, %d total after prune+dedup",
             added, updated, len(merged))
    return merged


def save_db(items):
    os.makedirs(config.DATA_DIR, exist_ok=True)
    with open(config.AWARDS_DB_PATH, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    log.info("Saved %d items -> %s", len(items), config.AWARDS_DB_PATH)


def store(classified_items):
    existing = load_db()
    merged = merge(existing, classified_items)
    save_db(merged)
    return merged


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    import classify
    store(classify.main())
