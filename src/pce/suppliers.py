"""Match the supplier names people typed in Excel to SAP's vendor master (LFA1).

'Ho Chi' -> HO CHI MINH HARDWARE JSC, 'Texas Polymer' -> TEXAS POLYMER RESINS INC.
A name that matches no vendor (e.g. a new supplier SAP does not know yet) is
returned as unmatched so it can be flagged, never silently dropped or guessed.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

_SUFFIXES = r"\b(SDN|BHD|CO|LTD|GMBH|INC|JSC|CORP|LIMITED|BERHAD)\b"


def _norm(name: str) -> list[str]:
    s = re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper())
    s = re.sub(_SUFFIXES, " ", s)
    return s.split()


@dataclass
class Match:
    vendor_id: str | None
    vendor_name: str | None
    method: str  # exact | abbreviation | fuzzy | none


class SupplierMatcher:
    def __init__(self, vendors: dict[str, dict]):
        self.vendors = vendors
        self._norm = {vid: _norm(v["name"]) for vid, v in vendors.items()}
        self._cache: dict[str, Match] = {}

    def match(self, raw: str) -> Match:
        if raw in self._cache:
            return self._cache[raw]
        toks = _norm(raw)
        m = Match(None, None, "none")
        if toks:
            exact = [v for v, t in self._norm.items() if t == toks]
            if len(exact) == 1:
                m = Match(exact[0], self.vendors[exact[0]]["name"], "exact")
            else:
                # every typed word is the start of the vendor's words, in order
                abbr = [v for v, t in self._norm.items()
                        if len(toks) <= len(t) and all(t[i].startswith(w) for i, w in enumerate(toks))]
                if len(abbr) == 1:
                    m = Match(abbr[0], self.vendors[abbr[0]]["name"], "abbreviation")
                else:
                    joined = " ".join(toks)
                    scored = sorted(((difflib.SequenceMatcher(None, joined, " ".join(t)).ratio(), v)
                                     for v, t in self._norm.items()), reverse=True)
                    if scored and scored[0][0] >= 0.85 and (len(scored) == 1 or scored[1][0] < scored[0][0] - 0.1):
                        m = Match(scored[0][1], self.vendors[scored[0][1]]["name"], "fuzzy")
        self._cache[raw] = m
        return m
