"""Rule-based checks on the supplier reasons.

These run in code, before any AI, so the 'no reason recorded', 'vague' and
'contradicts the price movement' warnings never depend on the model.
"""
from __future__ import annotations

import re

BLANK = {"", "-", "--", "- ?", "?", "n/a", "na", "nil", "tbc", "tba"}
VAGUE = {"see email", "price up", "increase", "price increase", "supplier said cost up",
         "cost up", "price revision for next year", "price revision", "revised price"}
NO_CHANGE = re.compile(r"(?<!cannot )(?<!can't )\b(no change|same as last year|unchanged|hold price|maintain price)\b", re.I)
UP = re.compile(r"(\bup\b|increas|hike|higher|surge|surcharge|inflation|tariff|duty|"
                r"\bnaik\b|stronger|passed to buyer|cost up)", re.I)
DOWN = re.compile(r"(\bdown\b|reduc|discount|promo|competitive|lower|better price|cheaper|turun)", re.I)


def classify_reason(reason: str, prev_price, new_price) -> list[str]:
    """Flags for one price change. prev/new are numbers or None."""
    flags = []
    r = (reason or "").strip()
    low = re.sub(r"\s+", " ", r.lower()).strip(" .")
    if low in BLANK:
        # a blank remark only matters when the price actually moved
        if prev_price is not None and new_price is not None and prev_price == new_price:
            return []
        return ["NO_REASON_RECORDED"]
    if low.rstrip(" ?") in VAGUE:
        flags.append("VAGUE_REASON")
    if "?" in r:
        flags.append("REASON_UNCERTAIN")
    if prev_price is None or new_price is None or prev_price == 0:
        return flags
    change = (new_price - prev_price) / prev_price
    up, down = bool(UP.search(r)), bool(DOWN.search(r))
    if NO_CHANGE.search(r) and abs(change) > 0.001:
        flags.append("REASON_CONTRADICTS_CHANGE")
    elif change > 0.001 and down and not up:
        flags.append("REASON_CONTRADICTS_CHANGE")
    elif change < -0.001 and up and not down:
        flags.append("REASON_CONTRADICTS_CHANGE")
    return flags
