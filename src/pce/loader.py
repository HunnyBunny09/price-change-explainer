"""Load every legacy file into one in-memory data set (read only)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import sap_parsers as sap
from .oldbom_parser import read_all_old_boms
from .pricelist_parser import read_price_list
from .quality import classify_reason
from .suppliers import SupplierMatcher
import datetime as _dt
from decimal import Decimal

SAP_RUN_DATE = _dt.date(2026, 12, 1)  # run date printed on the SAP exports

EXPORT_FILES = ["SAP_EXPORT_COSTED_BOM.csv", "SAP_EXPORT_BOM.csv", "SAP_EXPORT_PRICE_CONDITIONS.csv",
                "SE16_LFA1.txt", "SE16_MARA.txt", "SE16_TCURR.txt"]


@dataclass
class DataSet:
    costed: dict
    bom: dict
    conditions: list
    vendors: dict
    materials: dict
    fx: list
    old_boms: dict
    prices: list
    problems: list = field(default_factory=list)


def check_folders(exports_dir: Path, company_dir: Path) -> list[str]:
    """Plain-language list of what is missing (empty list = OK)."""
    missing = [f"export file {f}" for f in EXPORT_FILES if not (exports_dir / f).is_file()]
    if not (company_dir / "Old Product Bom").is_dir():
        missing.append("folder 'Old Product Bom'")
    if not (company_dir / "price_lists").is_dir():
        missing.append("folder 'price_lists'")
    return missing


def load(exports_dir: Path, company_dir: Path) -> DataSet:
    exports_dir, company_dir = Path(exports_dir), Path(company_dir)
    missing = check_folders(exports_dir, company_dir)
    if missing:
        raise FileNotFoundError("Missing: " + ", ".join(missing))
    vendors = sap.read_vendors(exports_dir / "SE16_LFA1.txt")
    conditions = sap.read_price_conditions(exports_dir / "SAP_EXPORT_PRICE_CONDITIONS.csv")
    sap_per = {}
    for c in conditions:
        sap_per[(c.vendor, c.material)] = c.per
        sap_per.setdefault((None, c.material), c.per)
    matcher = SupplierMatcher(vendors)
    prices, problems = [], []
    for p in sorted((company_dir / "price_lists").glob("*.xlsx")):
        if p.name.startswith("~$"):
            continue
        try:
            recs, probs = read_price_list(p, matcher, sap_per)
            prices += recs; problems += probs
        except Exception as exc:  # a broken file must not stop the others
            problems.append(f"{p.name}: could not be read ({type(exc).__name__}: {exc})")
    for rec in prices:
        if rec.prev_price is not None and not rec.no_reply:
            rec.flags += classify_reason(rec.reason, rec.prev_price, rec.price)
    ds = DataSet(sap.read_costed_bom(exports_dir / "SAP_EXPORT_COSTED_BOM.csv"),
                 sap.read_bom(exports_dir / "SAP_EXPORT_BOM.csv"), conditions, vendors,
                 sap.read_materials(exports_dir / "SE16_MARA.txt"),
                 sap.read_fx(exports_dir / "SE16_TCURR.txt"),
                 read_all_old_boms(company_dir / "Old Product Bom"), prices, problems)
    _reconcile_with_sap(ds)
    return ds


def _reconcile_with_sap(ds: DataSet) -> None:
    """Flag price-list rows that disagree with SAP's info record for the same
    supplier, item and date, and items/suppliers that SAP does not know."""
    by_key = {}
    for c in ds.conditions:
        by_key.setdefault((c.vendor, c.material), []).append(c)
    for rec in ds.prices:
        if rec.item not in ds.materials:
            rec.flags.append("ITEM_NOT_IN_SAP")
        if rec.vendor_id is None or rec.price is None or rec.effective is None:
            continue
        conds = by_key.get((rec.vendor_id, rec.item))
        if not conds:
            if rec.effective.year <= 2026:
                rec.flags.append("SUPPLIER_NOT_IN_SAP_FOR_ITEM")
            continue
        if rec.effective > SAP_RUN_DATE:
            continue  # future quote (e.g. 2027): not in SAP yet, nothing to compare
        valid = [c for c in conds if c.valid_from <= rec.effective <= c.valid_to]
        if not valid:
            rec.flags.append("NO_SAP_PRICE_FOR_DATE")
            continue
        c = valid[0]
        quoted_in_sap_units = rec.price * c.per / rec.per
        # SAP keeps 2 decimals, so allow half a cent of rounding
        if c.currency != rec.currency or abs(quoted_in_sap_units - c.price) > Decimal("0.0051"):
            rec.flags.append(f"DIFFERS_FROM_SAP(SAP {c.price} {c.currency} per {c.per}, {c.source})")
