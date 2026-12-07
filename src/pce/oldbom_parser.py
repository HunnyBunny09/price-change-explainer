"""Reader for the frozen FY2025 costing sheets in 'Old Product Bom'.

Layout (sheet 1): a header block, then sections (PLASTIC PARTS, METAL PARTS, ...).
An item row has Item/Part No in columns A/B; the rows under it that have only a
supplier in column F are that item's other suppliers. Sub-total and total rows
are read too, so we can check that our parse adds up to the sheet's own total.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import openpyxl

from .util import check_file, clean_text, excel_number, material_id, parse_date


@dataclass
class OldSupplierPrice:
    supplier_raw: str
    origin: str
    currency: str
    price: Decimal | None
    per: Decimal
    myr_per_unit: Decimal | None
    source: str


@dataclass
class OldBomLine:
    item_no: str
    component: str
    description: str
    category: str
    qty: Decimal
    uom: str
    unit_cost: Decimal | None      # average of suppliers, MYR
    ext_cost: Decimal | None       # qty * unit cost
    suppliers: list[OldSupplierPrice] = field(default_factory=list)
    source: str = ""


@dataclass
class OldBom:
    product: str
    product_desc: str
    costing_date: object
    lines: list[OldBomLine] = field(default_factory=list)
    total_material: Decimal | None = None
    total_source: str = ""
    fx: dict[str, Decimal] = field(default_factory=dict)
    fx_date: object = None
    file: str = ""


def _d(v):
    n, _, _ = excel_number(v)
    return n


def read_old_bom(path: Path) -> OldBom:
    check_file(path)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    ws = wb.worksheets[0]
    ref = lambda r: f"{path.name}|{ws.title}|row {r}"
    bom = OldBom(material_id(ws["C2"].value), clean_text(ws["F2"].value),
                 parse_date(ws["G3"].value), file=path.name)
    category, current = "", None
    for r in range(8, ws.max_row + 1):
        a, b = clean_text(ws.cell(r, 1).value), clean_text(ws.cell(r, 2).value)
        f = clean_text(ws.cell(r, 6).value)
        if re.fullmatch(r"\d{6}", b):  # item row
            current = OldBomLine(a, material_id(b), clean_text(ws.cell(r, 3).value), category,
                                 _d(ws.cell(r, 4).value) or Decimal(1), clean_text(ws.cell(r, 5).value),
                                 _d(ws.cell(r, 12).value), _d(ws.cell(r, 13).value), source=ref(r))
            bom.lines.append(current)
        elif a.upper().startswith("TOTAL MATERIAL COST"):
            bom.total_material, bom.total_source = _d(ws.cell(r, 13).value), ref(r)
            current = None
        elif a and not b and not f and a.isupper() and not a.startswith("SUB-TOTAL"):
            category, current = a.title(), None
        elif a.lower().startswith("sub-total"):
            current = None
        if current is not None and f:
            current.suppliers.append(OldSupplierPrice(
                f, clean_text(ws.cell(r, 7).value), clean_text(ws.cell(r, 8).value).upper(),
                _d(ws.cell(r, 9).value), _d(ws.cell(r, 10).value) or Decimal(1),
                _d(ws.cell(r, 11).value), ref(r)))
    if "FX Rates" in wb.sheetnames:
        fxs = wb["FX Rates"]
        for row in fxs.iter_rows(min_row=3, values_only=True):
            if row[0] and row[1] is not None:
                bom.fx[clean_text(row[0]).upper()] = _d(row[1])
                bom.fx_date = parse_date(row[2]) or bom.fx_date
    return bom


def read_all_old_boms(folder: Path) -> dict[str, OldBom]:
    out = {}
    for p in sorted(folder.glob("*.xlsx")):
        if p.name.startswith("~$"):
            continue
        b = read_old_bom(p)
        out[b.product] = b
    return out
