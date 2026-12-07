"""Compare last year's frozen BOM cost with SAP's current costed BOM and explain
every number in code (the AI never calculates).

Costing rule (stated on the old BOM sheet and verified against SAP):
    unit cost = simple average over the item's suppliers of
                price / per * exchange rate (MYR) valid on the costing date

For each item the change in unit cost is split into
    price effect  - suppliers changed their quoted price (valued at last year's FX)
    FX effect     - the same new quotes, revalued at this year's exchange rate
    mix effect    - suppliers added or dropped (whatever is left)
and each effect is multiplied by the BOM quantity to give the item's
contribution to the product's change. The parts always add up exactly.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field, asdict
from decimal import Decimal, ROUND_HALF_UP

from .loader import DataSet, SAP_RUN_DATE
from .sap_parsers import fx_on
from .suppliers import SupplierMatcher

ZERO = Decimal(0)
TINY = Decimal("0.00005")  # below this a change is rounding, not a change


def q(x: Decimal | None, places: str = "0.0001") -> float | None:
    return None if x is None else float(x.quantize(Decimal(places), rounding=ROUND_HALF_UP))


@dataclass
class Evidence:
    """One supplier price event with its reason, exactly as written."""
    ref: str
    effective: str
    previous_price: float | None
    new_price: float | None
    currency: str
    per: float
    change_pct: float | None
    reason_as_written: str
    flags: list[str]
    source: str


@dataclass
class SupplierChange:
    vendor_id: str | None
    supplier: str
    currency: str
    per: float
    price_last_year: float | None
    price_now: float | None
    change_pct: float | None
    myr_per_unit_last_year: float | None
    myr_per_unit_now: float | None
    status: str  # changed | unchanged | added | dropped
    reasons_this_year: list[Evidence] = field(default_factory=list)
    outlook_next_year: list[Evidence] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ItemChange:
    component: str
    description: str
    qty: float
    uom: str
    unit_cost_last_year: float
    unit_cost_now: float
    contribution_myr: float
    price_effect_myr: float
    fx_effect_myr: float
    mix_effect_myr: float
    share_of_product_change: float | None
    direction: str  # up | down | unchanged
    suppliers: list[SupplierChange] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sources: dict = field(default_factory=dict)


@dataclass
class ProductComparison:
    product: str
    description: str
    cost_last_year: float
    cost_now: float
    change_myr: float
    change_pct: float
    last_year_costing_date: str
    this_year_costing_date: str
    fx_last_year: dict
    fx_now: dict
    price_effect_myr: float
    fx_effect_myr: float
    mix_effect_myr: float
    items_changed: list[ItemChange]
    items_unchanged: list[str]
    reconstruction_ok: bool
    warnings: list[str]
    sources: dict

    def to_dict(self):
        return asdict(self)


def _pct(old, new):
    return None if not old or old is None or new is None else q((new - old) / old * 100, "0.01")


class Comparer:
    def __init__(self, ds: DataSet, run_date: dt.date = SAP_RUN_DATE):
        self.ds, self.run_date = ds, run_date
        self.matcher = SupplierMatcher(ds.vendors)
        self._ref = 0
        self._prices = {}
        for r in ds.prices:
            self._prices.setdefault(r.item, []).append(r)
        self._conds = {}
        for c in ds.conditions:
            self._conds.setdefault((c.vendor, c.material), []).append(c)

    def _evidence(self, r) -> Evidence:
        self._ref += 1
        return Evidence(f"R{self._ref}", str(r.effective), q(r.prev_price, "0.000001"),
                        q(r.price, "0.000001"), r.currency, float(r.per),
                        _pct(r.prev_price, r.price), r.reason,
                        [f for f in r.flags if f != "SUPPLIER_NAME_ABBREVIATION"], r.source)

    def _current_quotes(self, item: str):
        """Latest price-list quote per supplier, effective on or before the run date."""
        latest = {}
        for r in sorted(self._prices.get(item, []), key=lambda r: (r.effective or dt.date.min, r.row)):
            if r.effective and r.effective <= self.run_date and r.price is not None and not r.no_reply:
                latest[r.vendor_id or r.supplier_raw.upper()] = r
        return latest

    def _sap_price(self, vendor, item):
        for c in self._conds.get((vendor, item), []):
            if c.valid_from <= self.run_date <= c.valid_to:
                return c
        return None

    def compare(self, product: str) -> ProductComparison:
        self._ref = 0
        ds = self.ds
        self._since = None
        if product not in ds.costed:
            raise KeyError(f"Product {product} is not in the SAP costed BOM export")
        new = ds.costed[product]
        old = ds.old_boms.get(product)
        warnings = []
        if old is None:
            raise KeyError(f"No 'Old Product Bom' file found for product {product}")
        old_fx = old.fx
        self._since = old.costing_date  # 'this year' = after last year's costing date
        new_fx = {c: fx_on(ds.fx, c, self.run_date).myr_per_unit for c in ("USD", "EUR", "CNY")}
        old_lines = {l.component: l for l in old.lines}
        items, unchanged = [], []
        tot_p = tot_f = tot_m = ZERO
        recon_ok = True
        for nl in new.lines:
            ol = old_lines.get(nl.component)
            if ol is None:
                warnings.append(f"Item {nl.component} {nl.component_desc} is new in the BOM (not in last year's sheet)")
                continue
            if ol.qty != nl.qty:
                warnings.append(f"Quantity of {nl.component} changed from {ol.qty} to {nl.qty}")
            it, raw = self._item(nl, ol, old_fx, new_fx)
            recon_ok &= "RECONSTRUCTION_MISMATCH" not in " ".join(it.warnings)
            if abs(Decimal(str(it.contribution_myr))) < TINY and not any(s.status != "unchanged" for s in it.suppliers):
                unchanged.append(f"{nl.component} {nl.component_desc}")
            else:
                items.append(it)
            tot_p += raw[0]; tot_f += raw[1]; tot_m += raw[2]
        for c in set(old_lines) - {l.component for l in new.lines}:
            warnings.append(f"Item {c} {old_lines[c].description} was removed from the BOM")
        change = new.total - old.total_material
        for it in items:
            it.share_of_product_change = q(Decimal(str(it.contribution_myr)) / change * 100, "0.1") if change else None
        items.sort(key=lambda i: -abs(i.contribution_myr))
        n = 0  # number the evidence R1, R2, ... in the order it is shown
        for it in items:
            for sc in it.suppliers:
                for e in sc.reasons_this_year + sc.outlook_next_year:
                    n += 1; e.ref = f"R{n}"
        return ProductComparison(
            product, new.product_desc, q(old.total_material), q(new.total), q(change),
            q(change / old.total_material * 100, "0.01"), str(old.costing_date), str(self.run_date),
            {k: float(v) for k, v in old_fx.items()}, {k: float(v) for k, v in new_fx.items()},
            q(tot_p), q(tot_f), q(tot_m), items, unchanged, recon_ok, warnings,
            {"cost_last_year": old.total_source, "cost_now": new.total_source})

    def _item(self, nl, ol, old_fx, new_fx) -> ItemChange:
        item = nl.component
        warn = []
        # last year's suppliers from the frozen sheet
        old_sup = {}
        for s in ol.suppliers:
            m = self.matcher.match(s.supplier_raw)
            old_sup[m.vendor_id or s.supplier_raw.upper()] = (s, m)
        quotes = self._current_quotes(item)
        # SAP costs with what is in SAP: if the price list disagrees, use SAP's price
        new_sup = {}
        for key, r in quotes.items():
            price, per, cur = r.price, r.per, r.currency
            sap = self._sap_price(r.vendor_id, item)
            if any(f.startswith("DIFFERS_FROM_SAP") for f in r.flags) and sap:
                warn.append(f"CONFLICT: price list says {r.price} {r.currency} per {r.per} for "
                            f"{r.vendor_name or r.supplier_raw} from {r.effective} ({r.source}), "
                            f"but SAP has {sap.price} {sap.currency} per {sap.per} ({sap.source}). "
                            f"SAP's figure is used because it is what SAP costed.")
                price, per, cur = sap.price, sap.per, sap.currency
            if r.vendor_id and not sap:
                warn.append(f"Supplier {r.vendor_name} has a price-list quote but no SAP price for this item")
            new_sup[key] = (r, price, per, cur)
        n_old, n_new = len(old_sup), len(new_sup)
        if n_new == 0:
            warn.append("No current supplier quote found in the price list")
            return ItemChange(item, nl.component_desc, float(nl.qty), nl.uom, q(ol.unit_cost, "0.00001"),
                              q(nl.unit_cost, "0.00001"), q(nl.qty * (nl.unit_cost - ol.unit_cost)),
                              0.0, 0.0, q(nl.qty * (nl.unit_cost - ol.unit_cost)), None,
                              "up" if nl.unit_cost > ol.unit_cost else "down", warnings=warn), \
                (ZERO, ZERO, nl.qty * (nl.unit_cost - ol.unit_cost))
        rate_now = lambda c: Decimal(1) if c == "MYR" else new_fx.get(c)
        rate_old = lambda c: Decimal(1) if c == "MYR" else old_fx.get(c)
        new_myr = {k: p / per * rate_now(cur) for k, (r, p, per, cur) in new_sup.items()}
        recon = sum(new_myr.values()) / n_new
        if abs(recon - nl.unit_cost) > Decimal("0.00001"):
            warn.append(f"RECONSTRUCTION_MISMATCH: rebuilt unit cost {q(recon,'0.00001')} vs SAP {nl.unit_cost}")
        # split the change
        price_eff = fx_eff = ZERO
        sups = []
        for k in sorted(set(old_sup) | set(new_sup), key=str):
            o = old_sup.get(k); n = new_sup.get(k)
            if o and n:
                s_old, m = o
                r, p, per, cur = n
                old_myr = s_old.myr_per_unit
                at_old_fx = p / per * rate_old(cur)
                price_eff += (at_old_fx - old_myr) / n_new
                fx_eff += (new_myr[k] - at_old_fx) / n_new
                same = s_old.price is not None and s_old.currency == cur and \
                    abs(s_old.price / s_old.per - p / per) < Decimal("0.0000001")
                status = "unchanged" if same else "changed"
                sc = SupplierChange(r.vendor_id, r.vendor_name or r.supplier_raw, cur, float(per),
                                    q(s_old.price * per / s_old.per, "0.000001") if s_old.price is not None else None,
                                    q(p, "0.000001"), _pct(s_old.price / s_old.per, p / per) if s_old.price else None,
                                    q(old_myr, "0.00001"), q(new_myr[k], "0.00001"), status)
            elif n:
                r, p, per, cur = n
                sc = SupplierChange(r.vendor_id, r.vendor_name or r.supplier_raw, cur, float(per), None,
                                    q(p, "0.000001"), None, None, q(new_myr[k], "0.00001"), "added")
            else:
                s_old, m = o
                sc = SupplierChange(m.vendor_id, m.vendor_name or s_old.supplier_raw, s_old.currency,
                                    float(s_old.per), q(s_old.price, "0.000001"), None, None,
                                    q(s_old.myr_per_unit, "0.00001"), None, "dropped")
            # this year's reasons: every event after last year's costing date up to the run date
            vid = sc.vendor_id
            for r in sorted(self._prices.get(item, []), key=lambda r: (r.effective or dt.date.min, r.row)):
                if (r.vendor_id or r.supplier_raw.upper()) != (vid or k) or r.effective is None:
                    continue
                if self._since < r.effective <= self.run_date:
                    sc.reasons_this_year.append(self._evidence(r))
                elif r.effective > self.run_date:
                    sc.outlook_next_year.append(self._evidence(r))
            if sc.status == "changed" and not sc.reasons_this_year:
                sc.warnings.append("Price changed but no 2026 price-list entry was found")
            if sc.status == "changed" and sc.reasons_this_year and all(
                    "NO_REASON_RECORDED" in e.flags for e in sc.reasons_this_year):
                sc.warnings.append("NO REASON RECORDED for this year's change")
            if sc.status == "unchanged" and any(e.previous_price != e.new_price for e in sc.reasons_this_year):
                sc.warnings.append("Price moved during the year and came back to last year's level")
            sups.append(sc)  # every supplier is kept for the supplier table; ai.py sends only the relevant ones
        delta = nl.unit_cost - ol.unit_cost
        mix_eff = delta - price_eff - fx_eff
        if n_old != n_new or set(old_sup) != set(new_sup):
            warn.append(f"Supplier set changed: {n_old} supplier(s) last year, {n_new} now")
        else:
            # same suppliers: what is left is only the 5-decimal rounding on last
            # year's sheet, so it is kept in the price effect, not called 'mix'
            price_eff, mix_eff = price_eff + mix_eff, ZERO
        qty = nl.qty
        contribution = qty * delta
        p_, f_, m_ = qty * price_eff, qty * fx_eff, qty * mix_eff
        return ItemChange(item, nl.component_desc, float(qty), nl.uom, q(ol.unit_cost, "0.00001"),
                          q(nl.unit_cost, "0.00001"), q(contribution), q(p_), q(f_), q(m_), None,
                          "up" if delta > TINY else "down" if delta < -TINY else "unchanged",
                          sups, warn, {"last_year": ol.source, "now": nl.source}), (p_, f_, m_)
