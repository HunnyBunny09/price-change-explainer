// All text from the data (supplier remarks, names) is inserted with textContent,
// never innerHTML, so it can never run as code in the page.
"use strict";
const $ = (id) => document.getElementById(id);
function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (v !== null && v !== undefined) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false)
    e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
}
const myr = (x) => (x > 0 ? "+" : "") + Number(x).toFixed(4);
const dir = (x) => (x > 0.00005 ? "up" : x < -0.00005 ? "down" : "");
async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body) } : {});
  let data = null; try { data = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok) throw new Error((data && (data.detail || data.error)) || ("Server error " + r.status));
  return data;
}

// ------------------------------------------------------------------ setup dialog
let keyOk = false, foldersOk = false, sample = false;
function setMsg(id, text, ok) { const m = $(id); m.textContent = text; m.className = "msg " + (ok ? "ok" : "bad"); }
function updateSave() { $("saveSetup").disabled = !(keyOk && foldersOk); }
async function openSetup(reason) {
  const s = await api("/api/status");
  $("settingsPath").textContent = s.settings_file;
  $("maskedKey").textContent = s.has_key ? "(saved key: " + s.masked_key + ")" : "";
  $("model").value = s.model || "gpt-6-luna";
  $("exportsDir").value = s.using_sample ? "" : (s.exports_dir || "");
  $("companyDir").value = s.using_sample ? "" : (s.company_dir || "");
  $("useSample").hidden = !s.sample_available;
  keyOk = s.has_key; foldersOk = s.folders_ok; sample = s.using_sample;
  setMsg("keyMsg", reason || (s.has_key ? "A key is saved. Paste a new one only to replace it." : ""), !reason);
  setMsg("folderMsg", s.folders_ok ? (s.using_sample ? "Using the built-in sample data." : "Folders are set.") : (s.problem || ""), s.folders_ok);
  updateSave();
  $("setup").showModal();
}
$("testKey").onclick = async () => {
  setMsg("keyMsg", "Testing…", true);
  try {
    const r = await api("/api/setup/test-key", { api_key: $("apiKey").value, model: $("model").value });
    keyOk = r.ok; setMsg("keyMsg", r.message, r.ok);
  } catch (e) { keyOk = false; setMsg("keyMsg", e.message, false); }
  updateSave();
};
$("apiKey").oninput = () => { keyOk = false; updateSave(); setMsg("keyMsg", "Press Test key.", false); };
async function checkFolders(useSample) {
  sample = useSample;
  setMsg("folderMsg", "Checking…", true);
  try {
    const r = await api("/api/setup/check-folders", { exports_dir: $("exportsDir").value,
      company_dir: $("companyDir").value, use_sample: useSample });
    foldersOk = r.ok; setMsg("folderMsg", (useSample ? "Sample data: " : "") + r.message, r.ok);
  } catch (e) { foldersOk = false; setMsg("folderMsg", e.message, false); }
  updateSave();
}
$("checkFolders").onclick = () => checkFolders(false);
$("useSample").onclick = () => checkFolders(true);
$("saveSetup").onclick = async () => {
  try {
    const r = await api("/api/setup/save", { api_key: $("apiKey").value, model: $("model").value,
      exports_dir: $("exportsDir").value, company_dir: $("companyDir").value, use_sample: sample });
    if (!r.ok) { setMsg("folderMsg", r.message, false); return; }
    $("apiKey").value = ""; $("setup").close(); await loadProducts();
  } catch (e) { setMsg("folderMsg", e.message, false); }
};
$("cancelSetup").onclick = () => $("setup").close();
$("openSettings").onclick = () => openSetup();

// ------------------------------------------------------------------ products
async function loadProducts() {
  const sel = $("product");
  try {
    const list = await api("/api/products");
    sel.replaceChildren(...list.map((p) => el("option", { value: p.id }, p.id + "  " + p.name)));
    sel.disabled = false; $("go").disabled = false;
  } catch (e) {
    sel.replaceChildren(el("option", {}, "Set up the data folders first"));
    $("progress").textContent = e.message;
  }
}

// ------------------------------------------------------------------ explain
let timer = null;
$("go").onclick = async () => {
  const useAi = $("useAi").checked, started = Date.now();
  $("go").disabled = true; $("result").hidden = true;
  const tick = () => { $("progress").textContent = (useAi ? "Comparing the BOMs and asking the AI to summarise the reasons… " :
    "Comparing the BOMs… ") + Math.round((Date.now() - started) / 1000) + " s (usually 15-30 s with AI)"; };
  tick(); timer = setInterval(tick, 1000);
  try {
    const r = await api("/api/explain", { product: $("product").value, use_ai: useAi });
    render(r);
    $("progress").textContent = "Done in " + Math.round((Date.now() - started) / 1000) + " s.";
    if (r.key_problem) openSetup("The AI service rejected the key. Please enter a working key.");
  } catch (e) {
    $("progress").textContent = "Sorry, that did not work: " + e.message;
  } finally { clearInterval(timer); $("go").disabled = false; }
};

function evidenceLine(ref, ev) {
  const e = ev[ref]; if (!e) return null;
  const pct = e.change_pct === null ? "" : " (" + (e.change_pct > 0 ? "+" : "") + e.change_pct + "%)";
  return el("div", { class: "quote" },
    el("strong", {}, "[" + ref + "] " + e.supplier), ", effective " + e.effective + ": " +
      e.previous_price + " → " + (e.new_price ?? "no price yet") + " " + e.currency + pct + ": ",
    e.reason_as_written ? el("q", {}, e.reason_as_written) : el("span", { class: "noreason" }, "no reason recorded"),
    e.flags.length ? el("span", { class: "meta" }, "  [" + e.flags.map((f) => f.split("(")[0]).join(", ") + "]") : null,
    el("span", { class: "src" }, "Source: " + e.source));
}

function supplierTable(i) {
  const pct = (s) => (s.change_pct === null || s.change_pct === undefined ? -1e9 : s.change_pct);
  const rows = [...i.suppliers].sort((a, b) => pct(b) - pct(a)).map((s) => {
    const conflict = i.warnings.some((w) => w.includes("CONFLICT") && w.includes(s.supplier));
    const ch = s.status === "added" ? "added" : s.status === "dropped" ? "dropped" :
      (!s.change_pct ? "0%" : (s.change_pct > 0 ? "▲ +" : "▼ ") + s.change_pct.toFixed(2) + "%");
    const moves = s.reasons_this_year.filter((e) => e.previous_price !== e.new_price)
      .map((e) => e.effective.slice(0, 7) + ": " + (e.reason_as_written || "no reason recorded"));
    return el("tr", {},
      el("td", {}, s.supplier), el("td", {}, s.currency),
      el("td", { class: "n" }, s.price_last_year ?? "-"),
      el("td", { class: "n" }, (s.price_now ?? "-") + (conflict ? " ⚠" : "")),
      el("td", { class: "n " + (s.change_pct > 0 ? "up" : s.change_pct < 0 ? "down" : "") }, ch),
      el("td", { class: "n" }, (s.myr_per_unit_last_year ?? "-") + " → " + (s.myr_per_unit_now ?? "-")),
      el("td", {}, moves.length ? el("ul", { class: "moves" }, moves.map((m) => el("li", {}, m))) : "-"));
  });
  return el("div", { class: "suppliers" }, el("p", { class: "evhead" }, "Supplier summary: price last year → now (" + i.suppliers.length + " suppliers)"),
    el("div", { class: "tablewrap" }, el("table", {},
      el("thead", {}, el("tr", {}, ["Supplier", "Cur", "Last year", "Now", "Change", "MYR per unit", "2026 price changes"]
        .map((h, n) => el("th", { scope: "col", class: n >= 2 && n <= 5 ? "n" : null }, h)))),
      el("tbody", {}, rows))),
    el("p", { class: "hint" }, "Last year = FY2025 costing sheet; now = price SAP costs with on " +
      "the costing date (⚠ = the price list disagrees with SAP). Sorted by largest increase."));
}

function render(r) {
  const c = r.comparison, a = r.answer, ev = r.evidence, L = r.status_labels;
  const byItem = Object.fromEntries(a.items.map((i) => [i.component, i]));
  const out = $("result"); out.replaceChildren(); out.hidden = false;

  const head = el("section", { class: "card", "aria-labelledby": "resTitle" },
    el("h2", { id: "resTitle" }, c.product + " " + c.description));
  if (r.meta.mode !== "ai") head.append(el("p", { class: "banner" }, a.headline));
  head.append(el("div", { class: "kpis" },
    el("div", { class: "kpi" }, el("span", {}, "Last year (FY2025 sheet)"), el("b", {}, c.cost_last_year.toFixed(4) + " MYR")),
    el("div", { class: "kpi" }, el("span", {}, "Now (SAP costed BOM, " + c.this_year_costing_date + ")"), el("b", {}, c.cost_now.toFixed(4) + " MYR")),
    el("div", { class: "kpi" }, el("span", {}, "Change"), el("b", { class: dir(c.change_myr) }, myr(c.change_myr) + " MYR (" + (c.change_pct > 0 ? "+" : "") + c.change_pct + "%)")),
    el("div", { class: "kpi" }, el("span", {}, "of which supplier prices / exchange rates"),
      el("b", {}, myr(c.price_effect_myr) + " / " + myr(c.fx_effect_myr)))));
  head.append(el("p", { class: "hint" }, "Exchange rates USD " + c.fx_last_year.USD + " → " + c.fx_now.USD +
    ", EUR " + c.fx_last_year.EUR + " → " + c.fx_now.EUR + ", CNY " + c.fx_last_year.CNY + " → " + c.fx_now.CNY +
    ". No supplier remark explains the exchange-rate part."));
  head.append(el("p", { class: "src" }, "Sources: " + c.sources.cost_last_year + "; " + c.sources.cost_now));
  if (r.meta.mode === "ai" && a.headline) head.append(el("p", {}, el("strong", {}, "Summary: "), a.headline));
  out.append(head);

  out.append(el("section", { class: "card" }, el("h3", {}, "Reasons by theme"),
    el("ul", {}, a.themes.map((t) => el("li", {}, el("strong", {}, t.theme + ": "), t.summary,
      t.refs.length ? el("span", { class: "meta" }, " (" + t.refs.join(", ") + ")") : null)))));

  const rows = c.items_changed.map((i) => el("tr", {},
    el("td", {}, i.component + " " + i.description),
    el("td", { class: "n " + dir(i.contribution_myr) }, myr(i.contribution_myr)),
    el("td", { class: "n" }, myr(i.price_effect_myr)), el("td", { class: "n" }, myr(i.fx_effect_myr)),
    el("td", { class: "n" }, i.share_of_product_change === null ? "" : i.share_of_product_change + "%"),
    el("td", {}, (r.supplier_summary || {})[i.component] || ""),
    el("td", {}, el("span", { class: "badge b-" + (byItem[i.component] || {}).status }, L[(byItem[i.component] || {}).status] || ""))));
  out.append(el("section", { class: "card" }, el("h3", {}, "Items that changed (largest first)"),
    el("div", { class: "tablewrap" }, el("table", {},
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Item"), el("th", { scope: "col", class: "n" }, "Change MYR"),
        el("th", { scope: "col", class: "n" }, "from prices"), el("th", { scope: "col", class: "n" }, "from FX"),
        el("th", { scope: "col", class: "n" }, "share"), el("th", { scope: "col" }, "Suppliers (vs last year)"),
        el("th", { scope: "col" }, "Reason status"))),
      el("tbody", {}, rows))),
    c.items_unchanged.length ? el("p", { class: "hint" }, "Unchanged: " + c.items_unchanged.join(", ")) : null));

  const det = el("section", { class: "card" }, el("h3", {}, "Each item, with the suppliers' own words"));
  for (const i of c.items_changed) {
    const ai = byItem[i.component] || { quotes: [] };
    const box = el("div", { class: "item" },
      el("h4", {}, i.component + " " + i.description + ": ", el("span", { class: dir(i.contribution_myr) }, myr(i.contribution_myr) + " MYR"),
        " ", el("span", { class: "badge b-" + ai.status }, L[ai.status] || "")),
      el("p", {}, ai.explanation || ""), supplierTable(i));
    // warnings always visible; the evidence (quotes with file | sheet | row) one click away
    for (const s of i.suppliers) for (const w of s.warnings) box.append(el("p", { class: "warn" }, s.supplier + ": " + w));
    for (const w of i.warnings) box.append(el("p", { class: "warn" }, w));
    const shown = new Set(), lines = [];
    for (const q of ai.quotes) { shown.add(q.ref); lines.push(evidenceLine(q.ref, ev)); }
    for (const s of i.suppliers) for (const e of s.reasons_this_year)
      if (!shown.has(e.ref) && e.flags.includes("NO_REASON_RECORDED")) lines.push(evidenceLine(e.ref, ev));
    if (lines.length) box.append(el("details", { class: "evidence" },
      el("summary", {}, "Show evidence: " + lines.length + " price change(s), the supplier's own words and where they were written"),
      lines));
    det.append(box);
  }
  out.append(det);

  const o = a.outlook_2027 || { summary: "", refs: [] };
  out.append(el("section", { class: "card" }, el("h3", {}, "Looking ahead: 2027 quotes (not confirmed prices)"),
    el("p", {}, o.summary), o.refs.map((ref) => evidenceLine(ref, ev))));

  const concerns = [...(a.data_concerns || []), ...c.warnings];
  out.append(el("section", { class: "card" }, el("h3", {}, "Data concerns"),
    concerns.length ? el("ul", {}, concerns.map((x) => el("li", {}, x))) : el("p", {}, "None.")));
  if (r.checks.length) out.append(el("section", { class: "card" },
    el("h3", {}, "Checks on the AI answer (removed or corrected by code)"), el("ul", {}, r.checks.map((x) => el("li", {}, x)))));
  const m = r.meta;
  out.append(el("p", { class: "meta" }, "mode: " + m.mode + " | model: " + m.model + " | prompt: " + m.prompt +
    " | tokens " + m.tokens_in + "/" + m.tokens_out + " | " + m.latency_ms + " ms | est. USD " + m.cost_usd + " | run " + m.run_id));
  $("resTitle").focus?.();
}

// ------------------------------------------------------------------ start
(async () => {
  try {
    const s = await api("/api/status");
    if (!s.configured) await openSetup(s.has_key ? "" : "");
    if (s.folders_ok) await loadProducts();
  } catch (e) { $("progress").textContent = e.message; }
})();
