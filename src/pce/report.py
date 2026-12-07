"""Turn a comparison + explanation into one answer procurement can use.

All numbers and every source come from code; the AI text is shown beside them.
"""
from __future__ import annotations

from .ai import Explanation
from .compare import ProductComparison

STATUS_LABEL = {"explained": "Explained", "partly_explained": "Partly explained",
                "contradictory": "Reason contradicts the price change",
                "no_reason_recorded": "No reason recorded", "fx_only": "Exchange rate only"}


def _m(x):
    return f"{x:+,.4f}"


def supplier_summary(it) -> str:
    """'2 up, 1 down, 1 same' for the item's suppliers (last year vs now)."""
    n = {"up": 0, "down": 0, "same": 0, "added": 0, "dropped": 0}
    for s in it.suppliers:
        if s.status in ("added", "dropped"):
            n[s.status] += 1
        elif s.change_pct is None or abs(s.change_pct) < 0.005:
            n["same"] += 1
        else:
            n["up" if s.change_pct > 0 else "down"] += 1
    return ", ".join(f"{v} {k}" for k, v in n.items() if v)


def supplier_table(it) -> list[str]:
    rows = sorted(it.suppliers, key=lambda s: -(s.change_pct if s.change_pct is not None else -1e9))
    L = ["| Supplier | Cur | Last year | Now | Change | MYR per unit (last year -> now) | 2026 changes |",
         "|---|---|---:|---:|---:|---|---|"]
    for s in rows:
        ch = "added" if s.status == "added" else "dropped" if s.status == "dropped" else \
            ("0%" if not s.change_pct else f"{s.change_pct:+.2f}%")
        moves = "; ".join(f"{e.effective[:7]} \"{e.reason_as_written or 'no reason recorded'}\""
                          for e in s.reasons_this_year if e.previous_price != e.new_price) or "-"
        conflict = " (CONFLICT)" if any("CONFLICT" in w and s.supplier in w for w in it.warnings) else ""
        L.append(f"| {s.supplier} | {s.currency} | {s.price_last_year if s.price_last_year is not None else '-'} | "
                 f"{s.price_now if s.price_now is not None else '-'}{conflict} | {ch} | "
                 f"{s.myr_per_unit_last_year} -> {s.myr_per_unit_now} | {moves} |")
    return L


def to_markdown(cmp: ProductComparison, ex: Explanation) -> str:
    a, idx = ex.answer, ex.index
    L = [f"# Why did {cmp.description} ({cmp.product}) change in cost?", ""]
    if ex.mode != "ai":
        L += ["> **AI not used for this answer.** " + a["headline"], ""]
    L += [f"**Material cost:** {cmp.cost_last_year:,.4f} MYR (FY2025, {cmp.last_year_costing_date}) -> "
          f"{cmp.cost_now:,.4f} MYR (SAP, {cmp.this_year_costing_date}) = **{_m(cmp.change_myr)} MYR "
          f"({cmp.change_pct:+.2f}%)**", "",
          f"- Supplier price changes: {_m(cmp.price_effect_myr)} MYR",
          f"- Exchange-rate movement (no supplier explains this): {_m(cmp.fx_effect_myr)} MYR "
          f"(USD {cmp.fx_last_year.get('USD')} -> {cmp.fx_now.get('USD')}, "
          f"EUR {cmp.fx_last_year.get('EUR')} -> {cmp.fx_now.get('EUR')}, "
          f"CNY {cmp.fx_last_year.get('CNY')} -> {cmp.fx_now.get('CNY')})"]
    if cmp.mix_effect_myr:
        L.append(f"- Suppliers added or dropped: {_m(cmp.mix_effect_myr)} MYR")
    L += ["", f"Sources: {cmp.sources['cost_last_year']}; {cmp.sources['cost_now']}", ""]
    if ex.mode == "ai" and a.get("headline"):
        L += ["## Summary (AI)", a["headline"], ""]
    L += ["## Reasons by theme", ""]
    for t in a["themes"]:
        refs = ", ".join(t["refs"])
        L.append(f"- **{t['theme']}**: {t['summary']}" + (f" ({refs})" if refs else ""))
    L += ["", "## Items that changed (largest first)", "",
          "| Item | Contribution MYR | of which price | of which FX | Suppliers | Status |", "|---|---:|---:|---:|---|---|"]
    by_c = {i["component"]: i for i in a["items"]}
    for it in cmp.items_changed:
        st = STATUS_LABEL.get(by_c.get(it.component, {}).get("status"), "?")
        L.append(f"| {it.component} {it.description} | {_m(it.contribution_myr)} | {_m(it.price_effect_myr)} | "
                 f"{_m(it.fx_effect_myr)} | {supplier_summary(it)} | {st} |")
    L.append("")
    for it in cmp.items_changed:
        ai = by_c.get(it.component, {})
        L += [f"### {it.component} {it.description}: {_m(it.contribution_myr)} MYR "
              f"({it.share_of_product_change}% of the change)", "",
              f"*{STATUS_LABEL.get(ai.get('status'), '')}*: {ai.get('explanation', '')}", ""]
        L += ["**Supplier summary: price last year -> now**", ""] + supplier_table(it) + [
            "", "**Evidence: each price change, the supplier's own words and where they were written**", ""]
        for qd in ai.get("quotes", []):
            e = idx[qd["ref"]]
            L.append(f"- [{qd['ref']}] {e['supplier']}, effective {e['effective']}: "
                     f"{e['previous_price']} -> {e['new_price']} {e['currency']}/{e['per']:g} "
                     f"({e['change_pct']:+}%): \"{e['reason_as_written']}\"  \n  Source: {e['source']}")
        for s in it.suppliers:
            for w in s.warnings:
                L.append(f"- Warning ({s.supplier}): {w}")
            for e in s.reasons_this_year:
                if "NO_REASON_RECORDED" in e.flags:
                    L.append(f"- [{e.ref}] {s.supplier}, effective {e.effective}: {e.previous_price} -> "
                             f"{e.new_price} {e.currency}: **no reason recorded**  \n  Source: {e.source}")
        for w in it.warnings:
            L.append(f"- Warning: {w}")
        L.append("")
    if cmp.items_unchanged:
        L += ["## Unchanged items", ", ".join(cmp.items_unchanged), ""]
    o = a.get("outlook_2027", {})
    L += ["## Looking ahead: 2027 quotes (not confirmed prices)", o.get("summary", ""), ""]
    for r in o.get("refs", []):
        e = idx.get(r)
        if e:
            fl = f" [{', '.join(e['flags'])}]" if e["flags"] else ""
            L.append(f"- [{r}] {e['supplier']} ({e['component']}): {e['previous_price']} -> {e['new_price']} "
                     f"{e['currency']}: \"{e['reason_as_written']}\"{fl}  \n  Source: {e['source']}")
    concerns = list(a.get("data_concerns", [])) + [w for w in cmp.warnings if w not in a.get("data_concerns", [])]
    L += ["", "## Data concerns"] + ([f"- {c}" for c in concerns] or ["- none"])
    if ex.validation_problems:
        L += ["", "## Checks on the AI answer (removed or corrected by code)"] + \
             [f"- {p}" for p in ex.validation_problems]
    L += ["", f"---\nmode: {ex.mode} | model: {ex.model} | prompt: {ex.prompt_version} | tokens in/out: "
              f"{ex.tokens_in}/{ex.tokens_out} | {ex.latency_ms} ms | est. cost USD {ex.cost_usd} | run {ex.run_id}"]
    return "\n".join(L)
