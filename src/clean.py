"""Clean every legacy file into tidy CSV tables (no hand editing).

Usage:  python src/clean.py [--exports DIR] [--company DIR] [--out DIR]
Defaults come from .env (EXPORTS_DIR, COMPANY_DIR). The source files are only read.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pce.loader import load  # noqa: E402
from pce.settings import get_settings  # noqa: E402
from pce.util import csv_safe  # noqa: E402


def _write(path: Path, header: list[str], rows) -> int:
    n = 0
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for r in rows:
            w.writerow([csv_safe("" if v is None else str(v)) for v in r]); n += 1
    return n


def main(argv=None) -> int:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exports", default=s.exports_dir)
    ap.add_argument("--company", default=s.company_dir)
    ap.add_argument("--out", default=str(s.data_dir / "clean"))
    a = ap.parse_args(argv)
    ds = load(Path(a.exports), Path(a.company))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    counts = {}
    counts["sap_costed_bom.csv"] = _write(out / "sap_costed_bom.csv",
        ["product", "product_desc", "item_no", "component", "component_desc", "qty", "uom",
         "unit_cost_myr", "value_myr", "source"],
        ((l.product, l.product_desc, l.item_no, l.component, l.component_desc, l.qty, l.uom,
          l.unit_cost, l.value, l.source) for b in ds.costed.values() for l in b.lines))
    counts["sap_price_conditions.csv"] = _write(out / "sap_price_conditions.csv",
        ["vendor", "vendor_name", "material", "price", "currency", "per", "valid_from", "valid_to", "source"],
        ((c.vendor, c.vendor_name, c.material, c.price, c.currency, c.per, c.valid_from, c.valid_to, c.source)
         for c in ds.conditions))
    counts["fx_rates.csv"] = _write(out / "fx_rates.csv", ["currency", "valid_from", "myr_per_unit", "source"],
        ((f.currency, f.valid_from, f.myr_per_unit, f.source) for f in ds.fx))
    counts["old_bom.csv"] = _write(out / "old_bom.csv",
        ["product", "item_no", "component", "description", "category", "qty", "uom",
         "unit_cost_myr", "ext_cost_myr", "n_suppliers", "source"],
        ((b.product, l.item_no, l.component, l.description, l.category, l.qty, l.uom, l.unit_cost,
          l.ext_cost, len(l.suppliers), l.source) for b in ds.old_boms.values() for l in b.lines))
    counts["old_bom_supplier_prices.csv"] = _write(out / "old_bom_supplier_prices.csv",
        ["product", "component", "supplier_raw", "currency", "price", "per", "myr_per_unit", "source"],
        ((b.product, l.component, s_.supplier_raw, s_.currency, s_.price, s_.per, s_.myr_per_unit, s_.source)
         for b in ds.old_boms.values() for l in b.lines for s_ in l.suppliers))
    counts["price_history.csv"] = _write(out / "price_history.csv",
        ["item", "vendor_id", "vendor_name", "supplier_as_written", "effective", "currency", "per",
         "per_source", "prev_price", "price", "reason_as_written", "received", "no_reply_yet",
         "flags", "file", "sheet", "row"],
        ((r.item, r.vendor_id, r.vendor_name, r.supplier_raw, r.effective, r.currency, r.per, r.per_source,
          r.prev_price, r.price, r.reason, r.received, r.no_reply, ";".join(r.flags), r.file, r.sheet, r.row)
         for r in ds.prices))
    info_only = {"SUPPLIER_NAME_ABBREVIATION"}
    counts["data_quality_report.csv"] = _write(out / "data_quality_report.csv",
        ["flag", "item", "supplier", "effective", "reason_as_written", "source"],
        [(f, r.item, r.supplier_raw, r.effective, r.reason, r.source)
         for r in ds.prices for f in r.flags if f not in info_only]
        + [("FILE_PROBLEM", "", "", "", p, "") for p in ds.problems])
    for name, n in counts.items():
        print(f"  {name:32} {n:5} rows")
    print(f"Clean data written to {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
