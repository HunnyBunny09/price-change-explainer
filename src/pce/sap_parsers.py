"""Readers for the files the legacy SAP system exports (read only).

The CSV exports are 'list output' printed to a file: page headers repeat,
there are dashed separator lines and '*' subtotal rows, numbers use a comma
for decimals and a trailing minus. We keep only the detail rows and remember
the line number of each, so every value can be traced back to the file.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from .util import (check_file, clean_text, material_id, parse_date,
                   sap_inverted_date, sap_number, vendor_id)


def _rows(path: Path, delimiter: str):
    check_file(path)
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for lineno, row in enumerate(csv.reader(fh, delimiter=delimiter), 1):
            yield lineno, [clean_text(c) for c in row]


_DETAIL = re.compile(r"^\d{6,18}$")


@dataclass
class CostedLine:
    product: str
    product_desc: str
    item_no: str
    component: str
    component_desc: str
    qty: Decimal
    uom: str
    unit_cost: Decimal
    value: Decimal
    currency: str
    source: str  # "file:line"


@dataclass
class CostedBom:
    product: str
    product_desc: str
    lines: list[CostedLine] = field(default_factory=list)
    total: Decimal | None = None          # SAP's own subtotal row
    total_source: str = ""


def read_costed_bom(path: Path) -> dict[str, CostedBom]:
    boms: dict[str, CostedBom] = {}
    for ln, r in _rows(path, ";"):
        if len(r) >= 10 and _DETAIL.match(r[0]):
            p = material_id(r[0])
            bom = boms.setdefault(p, CostedBom(p, r[1]))
            bom.lines.append(CostedLine(p, r[1], r[2], material_id(r[3]), r[4],
                                        sap_number(r[5]), r[6], sap_number(r[7]),
                                        sap_number(r[8]), r[9], f"{path.name}:{ln}"))
        elif r and r[0] == "*" and len(r) > 8 and "Material cost" in r[4]:
            p = material_id(r[4].split()[-1].rstrip(":"))
            if p in boms:
                boms[p].total = sap_number(r[8])
                boms[p].total_source = f"{path.name}:{ln}"
    return boms


@dataclass
class BomLine:
    product: str
    product_desc: str
    item_no: str
    component: str
    component_desc: str
    qty: Decimal
    uom: str
    valid_from: object
    source: str


def read_bom(path: Path) -> dict[str, list[BomLine]]:
    out: dict[str, list[BomLine]] = {}
    for ln, r in _rows(path, ";"):
        if len(r) >= 8 and _DETAIL.match(r[0]):
            p = material_id(r[0])
            out.setdefault(p, []).append(BomLine(p, r[1], r[2], material_id(r[3]), r[4],
                                                 sap_number(r[5]), r[6], parse_date(r[7]),
                                                 f"{path.name}:{ln}"))
    return out


@dataclass
class PriceCondition:
    vendor: str
    vendor_name: str
    material: str
    material_desc: str
    price: Decimal
    currency: str
    per: Decimal
    uom: str
    valid_from: object
    valid_to: object
    change_pct: Decimal | None
    source: str


def read_price_conditions(path: Path) -> list[PriceCondition]:
    out = []
    for ln, r in _rows(path, ";"):
        if len(r) >= 11 and re.fullmatch(r"\d{6,10}", r[0]):
            out.append(PriceCondition(vendor_id(r[0]), r[1], material_id(r[2]), r[3],
                                      sap_number(r[4]), r[5], sap_number(r[6]) or Decimal(1),
                                      r[7], parse_date(r[8]), parse_date(r[9]),
                                      sap_number(r[10]), f"{path.name}:{ln}"))
    return out


def _se16(path: Path) -> list[dict]:
    """SE16 table dumps: a few title lines, then a tab-separated header + rows."""
    rows, header = [], None
    for ln, r in _rows(path, "\t"):
        if header is None:
            if len(r) > 1 and all(c.isupper() for c in r if c):
                header = r
            continue
        if len(r) == len(header) and any(r):
            d = dict(zip(header, r)); d["_source"] = f"{path.name}:{ln}"
            rows.append(d)
    return rows


def read_vendors(path: Path) -> dict[str, dict]:
    return {vendor_id(d["LIFNR"]): {"id": vendor_id(d["LIFNR"]), "name": d["NAME1"],
                                    "country": d["LAND1"], "city": d["ORT01"],
                                    "currency": d["WAERS"]} for d in _se16(path)}


def read_materials(path: Path) -> dict[str, dict]:
    return {material_id(d["MATNR"]): {"id": material_id(d["MATNR"]), "type": d["MTART"],
                                      "group": d["MATKL"], "desc": d["MAKTX"], "uom": d["MEINS"]}
            for d in _se16(path)}


@dataclass
class FxRate:
    currency: str
    valid_from: object
    myr_per_unit: Decimal
    source: str


def read_fx(path: Path) -> list[FxRate]:
    out = []
    for d in _se16(path):
        if d["TCURR"] != "MYR":
            continue
        rate = Decimal(d["UKURS"]) * Decimal(d["TFACT"] or 1) / Decimal(d["FFACT"] or 1)
        out.append(FxRate(d["FCURR"], sap_inverted_date(d["GDATU"]), rate, d["_source"]))
    return sorted(out, key=lambda f: (f.currency, f.valid_from))


def fx_on(rates: list[FxRate], currency: str, on) -> FxRate | None:
    """The rate valid on a date = latest valid_from that is <= date."""
    if currency == "MYR":
        return FxRate("MYR", None, Decimal(1), "")
    best = None
    for f in rates:
        if f.currency == currency and f.valid_from and f.valid_from <= on:
            best = f
    return best
