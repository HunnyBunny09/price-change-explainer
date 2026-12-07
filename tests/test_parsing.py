"""The cleaned output must match the source files."""
import datetime as dt
from decimal import Decimal

import pytest

from pce.util import (UnsafeFileError, check_file, csv_safe, excel_number, parse_date,
                      sap_inverted_date, sap_number)


@pytest.mark.parametrize("text,expected", [
    ("0,70012", Decimal("0.70012")), ("3,45-", Decimal("-3.45")), ("1.000", Decimal("1000")),
    ("12,000", Decimal("12.000")), ("", None), ("abc", None)])
def test_sap_number(text, expected):
    assert sap_number(text) == expected


def test_excel_number_with_currency_prefix():
    assert excel_number("CNY 3.74") == (Decimal("3.74"), "CNY", True)
    assert excel_number(2.12) == (Decimal("2.12"), None, False)


@pytest.mark.parametrize("v,expected", [
    ("01/09/2024", dt.date(2024, 9, 1)), ("01-Jan-27", dt.date(2027, 1, 1)),
    ("01.10.2025", dt.date(2025, 10, 1)), (dt.datetime(2026, 4, 1), dt.date(2026, 4, 1)),
    ("not a date", None)])
def test_parse_date(v, expected):
    assert parse_date(v) == expected


def test_tcurr_inverted_date():
    assert sap_inverted_date("79738998") == dt.date(2026, 10, 1)


def test_formula_text_is_neutralised():
    assert csv_safe("=HYPERLINK(\"http://x\")").startswith("'")
    assert csv_safe("-5.2") == "-5.2"


def test_file_checks(tmp_path):
    bad = tmp_path / "evil.exe"; bad.write_bytes(b"MZ")
    with pytest.raises(UnsafeFileError):
        check_file(bad)
    empty = tmp_path / "empty.xlsx"; empty.write_bytes(b"")
    with pytest.raises(UnsafeFileError):
        check_file(empty)


def test_sap_costed_lines_add_up_to_sap_subtotal(ds):
    for p, bom in ds.costed.items():
        assert bom.total is not None, p
        assert sum(l.value for l in bom.lines) == bom.total, p


def test_old_bom_lines_add_up_to_sheet_total(ds):
    for p, bom in ds.old_boms.items():
        assert abs(sum(l.ext_cost for l in bom.lines) - bom.total_material) < Decimal("0.001"), p


def test_old_bom_unit_cost_is_average_of_suppliers(ds):
    """The sheet's own rule: unit cost = simple average of suppliers in MYR."""
    for bom in ds.old_boms.values():
        for l in bom.lines:
            avg = sum(s.myr_per_unit for s in l.suppliers) / len(l.suppliers)
            assert abs(avg - l.unit_cost) < Decimal("0.0001"), (bom.product, l.component)


def test_same_components_in_sap_bom_and_costed_bom(ds):
    for p, lines in ds.bom.items():
        assert {l.component for l in lines} == {l.component for l in ds.costed[p].lines}


def test_every_price_list_file_read(ds, dirs):
    files = {p.name for p in (dirs[1] / "price_lists").glob("*.xlsx")}
    assert {r.file for r in ds.prices} == files
    assert ds.problems == []


def test_known_row_traceable(ds):
    """Thermostat 85C, Maju Trading, 2026: 'Promo price ?' on row 18."""
    rows = [r for r in ds.prices if r.item == "100021" and r.vendor_id == "100001"
            and r.effective == dt.date(2026, 1, 1)]
    if not rows:
        pytest.skip("item not in this data set")
    r = rows[0]
    assert (r.price, r.prev_price, r.reason, r.row) == (Decimal("2.51"), Decimal("2.65"), "Promo price ?", 18)
    assert "REASON_UNCERTAIN" in r.flags
