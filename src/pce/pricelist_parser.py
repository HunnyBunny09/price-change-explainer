"""Reader for the item managers' master price lists (one Excel file per item).

The 49 files use (at least) four different layouts. Instead of hard-coding
cell positions we find the header row by its words and map each column to a
standard field. Anything odd is kept and flagged, never fixed silently.
Every record keeps file, sheet and row so a reason can be traced back.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import openpyxl

from .suppliers import SupplierMatcher
from .util import check_file, clean_text, excel_number, material_id, parse_date, CURRENCIES

# header text (lower case) -> standard field
HEADER_MAP = {
    "date": "date", "eff. date": "date", "effective": "date",
    "supplier": "supplier", "vendor": "supplier", "supplier name": "supplier",
    "local/os": "origin", "origin": "origin",
    "cur": "currency", "curr": "currency", "ccy": "currency",
    "per": "per", "uom qty": "per",
    "old price": "old_price", "before": "old_price",
    "price": "price", "new price": "price", "after": "price", "unit price": "price",
    "%": "pct", "chg": "pct", "chg %": "pct",
    "why": "reason", "reason (supplier)": "reason", "remarks": "reason", "supplier remarks": "reason",
    "date rec'd": "received", "recv": "received",
    "no.": "no",
}
YELLOW = {"FFFFF2CC", "00FFF2CC", "FFFFFF00", "00FFFF00"}


@dataclass
class PriceRecord:
    item: str
    item_desc: str
    supplier_raw: str
    vendor_id: str | None
    vendor_name: str | None
    match_method: str
    origin: str
    effective: object
    currency: str
    per: Decimal
    per_source: str          # sheet | sap | assumed
    price: Decimal | None    # price for 'per' units, as quoted
    old_price_written: Decimal | None
    pct_written: object
    reason: str              # exactly as written
    received: str
    no_reply: bool           # yellow row: supplier has not replied yet
    file: str
    sheet: str
    row: int
    flags: list[str] = field(default_factory=list)
    prev_price: Decimal | None = None  # previous price from the same supplier (computed)

    @property
    def source(self) -> str:
        return f"{self.file} | sheet '{self.sheet}' | row {self.row}"

    @property
    def unit_price(self) -> Decimal | None:
        return None if self.price is None else self.price / self.per


def _find_header(ws):
    for r in range(1, min(ws.max_row, 15) + 1):
        cols = {}
        for c in range(1, ws.max_column + 1):
            key = clean_text(ws.cell(r, c).value).lower()
            if key in HEADER_MAP and HEADER_MAP[key] not in cols:
                cols[HEADER_MAP[key]] = c
        if "supplier" in cols and "price" in cols:
            return r, cols
    return None, None


def _item_from(path: Path, ws) -> str:
    m = re.search(r"(\d{6})", path.name)
    return m.group(1) if m else ""


def read_price_list(path: Path, matcher: SupplierMatcher, sap_per: dict) -> tuple[list[PriceRecord], list[str]]:
    """Returns (records, file-level problems)."""
    check_file(path)
    problems: list[str] = []
    wb = openpyxl.load_workbook(path, data_only=True)
    records: list[PriceRecord] = []
    for ws in wb.worksheets:
        hdr, cols = _find_header(ws)
        if not hdr:
            problems.append(f"{path.name} | sheet '{ws.title}': no header row with Supplier and Price found")
            continue
        item = _item_from(path, ws)
        desc = re.sub(r"^PriceList_\d+_|\.xlsx$", "", path.name).replace("_", " ")
        last_supplier, last_origin = "", ""
        get = lambda r, f: ws.cell(r, cols[f]).value if f in cols else None
        for r in range(hdr + 1, ws.max_row + 1):
            values = [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
            if all(v is None or clean_text(v) == "" for v in values):
                continue
            first = clean_text(values[0])
            if re.fullmatch(r"-+\s*\d{4}\s*-+", first):
                continue  # year separator row, e.g. '--- 2025 ---'
            flags: list[str] = []
            supplier = clean_text(get(r, "supplier"))
            if supplier:
                last_supplier = supplier
                last_origin = clean_text(get(r, "origin")) or ""
            else:
                supplier = last_supplier  # merged cell / filled-down block layout
            if not supplier:
                problems.append(f"{path.name} | row {r}: row without supplier skipped")
                continue
            origin = clean_text(get(r, "origin")) or last_origin
            m = matcher.match(supplier)
            if m.method == "none":
                flags.append("UNKNOWN_SUPPLIER")
            elif m.method in ("abbreviation", "fuzzy"):
                flags.append(f"SUPPLIER_NAME_{m.method.upper()}")
            raw_date = get(r, "date")
            eff = parse_date(raw_date)
            if eff is None:
                flags.append("BAD_DATE")
            cur = clean_text(get(r, "currency")).upper()
            price, cell_cur, was_text = excel_number(get(r, "price"))
            if was_text:
                flags.append("PRICE_TYPED_AS_TEXT")
            if cell_cur and cur and cell_cur != cur:
                flags.append("CURRENCY_CONFLICT")
            cur = cur or cell_cur or ""
            if cur not in CURRENCIES:
                flags.append("UNKNOWN_CURRENCY")
            old_written, _, _ = excel_number(get(r, "old_price"))
            # quantity the price is for
            per, per_src = None, "sheet"
            if "per" in cols:
                pv = get(r, "per")
                if isinstance(pv, (int, float)) and pv > 0:
                    per = Decimal(str(pv))
                elif clean_text(pv).lower() in ("pc", "pcs", "ea", "1"):
                    per = Decimal(1)
            if per is None:
                per = sap_per.get((m.vendor_id, item)) or sap_per.get((None, item))
                per_src = "sap" if per else "assumed"
                per = per or Decimal(1)
                if per_src == "assumed":
                    flags.append("PER_ASSUMED_1")
            fill = {ws.cell(r, c).fill.fgColor.rgb for c in range(1, ws.max_column + 1)
                    if ws.cell(r, c).fill.fill_type}
            no_reply = bool(fill & YELLOW)
            if no_reply:
                flags.append("NO_REPLY_YET")
            elif price is None:
                flags.append("MISSING_PRICE")
            rec = get(r, "received")
            records.append(PriceRecord(
                item, desc, supplier, m.vendor_id, m.vendor_name, m.method, origin, eff, cur,
                per, per_src, price, old_written, get(r, "pct"), clean_text(get(r, "reason")),
                clean_text(parse_date(rec) or rec), no_reply, path.name, ws.title, r, flags))
    _link_history(records)
    return records, problems


def _link_history(records: list[PriceRecord]) -> None:
    """Sort each supplier's rows by date and attach the previous price."""
    by_sup: dict[str, list[PriceRecord]] = {}
    for rec in records:
        by_sup.setdefault(rec.vendor_id or rec.supplier_raw.upper(), []).append(rec)
    for rows in by_sup.values():
        rows.sort(key=lambda x: (x.effective is None, x.effective or 0, x.row))
        prev = None
        for rec in rows:
            if prev is not None and prev.unit_price is not None:
                rec.prev_price = prev.price * rec.per / prev.per if prev.per != rec.per else prev.price
                if (rec.old_price_written is not None and rec.prev_price
                        and abs(rec.old_price_written - rec.prev_price) / rec.prev_price > Decimal("0.005")):
                    rec.flags.append("OLD_PRICE_DISAGREES_WITH_HISTORY")
            if rec.price is not None:
                prev = rec
