"""Comparison and re-costing are done in code and must add up exactly."""
from decimal import Decimal

import pytest

from pce.compare import Comparer


@pytest.fixture(scope="module")
def comparer(ds):
    return Comparer(ds)


def test_rebuilt_cost_reproduces_sap_for_every_product(ds, comparer):
    for p in ds.costed:
        r = comparer.compare(p)
        assert r.reconstruction_ok, p


def test_contributions_add_up_to_product_change(ds, comparer):
    for p in ds.costed:
        r = comparer.compare(p)
        total = sum(Decimal(str(i.contribution_myr)) for i in r.items_changed)
        assert abs(total - Decimal(str(r.change_myr))) <= Decimal("0.001"), p


def test_effects_add_up(ds, comparer):
    for p in ds.costed:
        r = comparer.compare(p)
        parts = r.price_effect_myr + r.fx_effect_myr + r.mix_effect_myr
        assert abs(parts - r.change_myr) <= 0.001, p
        for i in r.items_changed:
            assert abs(i.price_effect_myr + i.fx_effect_myr + i.mix_effect_myr - i.contribution_myr) <= 0.0002


def test_change_matches_source_totals(ds, comparer):
    for p in ds.costed:
        r = comparer.compare(p)
        assert Decimal(str(r.cost_last_year)) == ds.old_boms[p].total_material.quantize(Decimal("0.0001"))
        assert Decimal(str(r.cost_now)) == ds.costed[p].total


def test_every_reason_is_traceable(ds, comparer):
    for p in ds.costed:
        for i in comparer.compare(p).items_changed:
            for s in i.suppliers:
                for e in s.reasons_this_year + s.outlook_next_year:
                    assert ".xlsx | sheet '" in e.source and "| row " in e.source


def test_refs_are_unique_and_sequential(comparer, ds):
    p = sorted(ds.costed)[0]
    refs = [e.ref for i in comparer.compare(p).items_changed for s in i.suppliers
            for e in s.reasons_this_year + s.outlook_next_year]
    assert refs == [f"R{n}" for n in range(1, len(refs) + 1)]


def test_sap_conflict_is_reported_not_hidden(ds, comparer):
    """Air fryer basket: price list 2.64 USD, SAP 2.46 USD."""
    for p in ds.costed:
        for i in comparer.compare(p).items_changed:
            if i.component == "100018":
                assert any(w.startswith("CONFLICT") for w in i.warnings)
                return
    pytest.skip("item 100018 not in this data set")


def test_supplier_summary_matches_rows(ds, comparer):
    from pce.report import supplier_summary
    for p in ds.costed:
        for it in comparer.compare(p).items_changed:
            s = supplier_summary(it)
            total = sum(int(part.split()[0]) for part in s.split(", ") if part)
            assert total == len(it.suppliers), (p, it.component, s)
            ups = sum(1 for x in it.suppliers if x.status not in ("added", "dropped") and x.change_pct and x.change_pct > 0.005)
            assert (f"{ups} up" in s) == (ups > 0)
