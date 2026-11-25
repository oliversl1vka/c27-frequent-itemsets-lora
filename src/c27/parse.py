"""C27 transaction-row parser / normaliser — FROZEN at G1a-data v1 (2026-10-25, decided by Research under Oliver's
2026-10-25 standing order; spec/TASK_SPEC_G1a_v1.md). Logic identical to draft-0; only this header, the version
string and the resolved-questions list changed. PLAN_FINAL_v4 §2, §3.5.

Rules implemented (all rule-based; no synonym map tuned on corpus strings):
  DSLD : items = top-level Supplement Facts rows (`ingredientRows[*]`, NOT `nestedRows`), excluding
         "Other ingredients" (`otheringredients` block is never read). Item text = row `name`.
         Optional external-authority synonym map: DSLD `ingredientGroup` (mode="group"); default mode="name".
  FDC  : items = comma/semicolon-separated ingredients at parenthesis depth 0 ("outside parentheses");
         parenthesised / bracketed sub-ingredient lists are dropped.
  Both : NFC; strip ®, ™, ©, (R), (TM); strip amounts + units and % figures; drop allergen statements
         ("contains: …", "allergen…") and "may contain…" tails; drop label boilerplate prefixes
         ("ingredients:", "contains 2% or less of:"); lower-case; collapse whitespace; trim punctuation.
         Missing tokens ("", "?", "n/a", "na", "null", "none") produce no item. Items longer than 64 chars
         are DROPPED and counted (spec: 64-char max per item; truncation would fabricate strings).
         Duplicates removed keeping first occurrence; row capped at the first 20 items in label order
         (cap recorded in the returned stats). Rendering/escaping of '=', ',', quotes is the renderer's job.
G1a resolutions are listed in G1A_RESOLUTIONS at the bottom.
"""
from __future__ import annotations
import re, unicodedata
PARSER_VERSION = "c27-parse-g1a-1"
MAX_ITEM_CHARS = 64
ROW_CAP = 20
MISSING = {"", "?", "n/a", "na", "null", "none", "-"}
_MARKS = re.compile(r"(®|™|©|℠|\((?:r|tm|c)\)|\[(?:r|tm)\])", re.I)
_UNITS = r"(?:mcg|µg|μg|ug|mg|g|kg|gm|grams?|milligrams?|micrograms?|iu|i\.u\.|ml|l|oz|lbs?|kcal|cal|cfu|billion|million|dfe|rae|ne|ate|%\s*dv|%)"
_AMOUNT = re.compile(r"(?<![a-z])[<>≤≥~]?\s*\d+(?:[.,]\d+)?(?:\s*(?:-|–|to)\s*\d+(?:[.,]\d+)?)?(?:\s*" + _UNITS + r"(?![a-z]))+", re.I)
_BARE_PCT = re.compile(r"\d+(?:[.,]\d+)?\s*%")
_PREFIX = re.compile(r"^\s*(?:ingredients?|ingred\.)\s*[:\-]\s*", re.I)
_LESS_THAN = re.compile(r"\b(?:contains?|containing)\s+(?:\d+(?:\.\d+)?\s*%|two percent|2 percent)\s+(?:or\s+)?less\s+of(?:\s+(?:each\s+of\s+)?the\s+following)?\s*[:\-]?\s*", re.I)
_LESS_THAN2 = re.compile(r"\b(?:less\s+than\s+\d+(?:\.\d+)?\s*%\s+of\s*[:\-]?\s*)", re.I)
_ALLERGEN_TAIL = re.compile(r"\b(?:may\s+contain|allergens?\b|contains\s*:|contains\s+(?:milk|wheat|soy|egg|eggs|peanuts?|tree\s+nuts?|fish|shellfish|sesame)\b|manufactured\s+(?:in|on)\s+(?:a\s+)?(?:facility|equipment)|produced\s+in\s+a\s+facility|processed\s+in\s+a\s+facility)", re.I)
_OPEN, _CLOSE = "([{", ")]}"

def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)

def norm_item(raw: str | None) -> str | None:
    """Normalise one candidate item string; None if it yields no item."""
    if raw is None:
        return None
    s = _nfc(str(raw))
    s = _MARKS.sub("", s)
    s = _AMOUNT.sub(" ", s)
    s = _BARE_PCT.sub(" ", s)
    s = s.replace("*", " ").replace("†", " ").replace("‡", " ")
    s = s.lower()
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip(" .,:;-–—/&+'\"")
    s = re.sub(r"^(?:and|or|and/or)\s+", "", s)
    s = re.sub(r"\s+(?:and|or|and/or)$", "", s)
    s = s.strip(" .,:;-–—/&+'\"")
    if s in MISSING or not re.search(r"[a-z0-9]", s):
        return None
    return s

def split_top_level(text: str) -> list[str]:
    """Split on ',' or ';' at bracket depth 0; drop bracketed content entirely."""
    out, buf, depth = [], [], 0
    for ch in text:
        if ch in _OPEN:
            depth += 1; continue
        if ch in _CLOSE:
            depth = max(0, depth - 1); continue
        if depth > 0:
            continue
        if ch in ",;":
            out.append("".join(buf)); buf = []
        else:
            buf.append(ch)
    out.append("".join(buf))
    return out

def _finish(cands, stats):
    items, seen = [], set()
    for c in cands:
        it = norm_item(c)
        if it is None:
            stats["dropped_empty"] += 1; continue
        if len(it) > MAX_ITEM_CHARS:
            stats["dropped_too_long"] += 1; continue
        if it in seen:
            stats["dropped_dup"] += 1; continue
        seen.add(it); items.append(it)
    stats["n_before_cap"] = len(items)
    stats["capped"] = len(items) > ROW_CAP
    return items[:ROW_CAP], items  # (capped row, full row) — leakage keys use both (§3.3)

def _new_stats():
    return {"dropped_empty": 0, "dropped_too_long": 0, "dropped_dup": 0, "n_before_cap": 0, "capped": False, "allergen_tail_cut": False}

def parse_fdc_ingredients(text: str | None):
    """FDC Branded `ingredients` string -> (capped_items, full_items, stats)."""
    stats = _new_stats()
    if not text:
        return [], [], stats
    s = _nfc(text)
    s = _PREFIX.sub("", s)
    m = _ALLERGEN_TAIL.search(s)
    if m:
        s = s[: m.start()]; stats["allergen_tail_cut"] = True
    s = _LESS_THAN.sub(", ", s)
    s = _LESS_THAN2.sub(", ", s)
    s = s.replace(":", ",")  # residual "X: a, b" headings become separate tokens
    cands = split_top_level(s)
    cands = [c[: -1] if c.endswith(".") else c for c in cands]
    capped, full = _finish(cands, stats)
    return capped, full, stats

def parse_dsld_label(label: dict, mode: str = "name"):
    """DSLD label JSON -> (capped_items, full_items, stats). Top-level ingredientRows only."""
    assert mode in ("name", "group")
    stats = _new_stats()
    rows = sorted(label.get("ingredientRows") or [], key=lambda r: (r.get("order") is None, r.get("order") or 0))
    cands = []
    for r in rows:
        v = r.get("ingredientGroup") if mode == "group" else r.get("name")
        if mode == "group" and not v:
            v = r.get("name")
        cands.append(v)
    capped, full = _finish(cands, stats)
    return capped, full, stats

G1A_RESOLUTIONS = [
 "DSLD: all top-level ingredientRows are items (plan §3.5 wording); no category-based drop. 'Other ingredients' is never read.",
 "DSLD: item = row `name` (mode='name'). mode='group' stays available for diagnostics only; it is not used for items or keys.",
 "FDC: qualifier words ('organic', 'enriched', 'natural') are KEPT (no corpus-tuned synonym map).",
 "Both: items > 64 chars are DROPPED and counted, never truncated.",
 "FDC: 'X and Y' inside one top-level token is NOT split.",
 "FDC: text after the allergen markers in _ALLERGEN_TAIL is cut; marker list frozen as written.",
]
