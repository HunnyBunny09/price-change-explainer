# Architecture and data flow

![Architecture](docs/architecture.png)

(Diagram source: `docs/architecture.dot`, rebuilt with `dot -Tpng -Gdpi=130 docs/architecture.dot -o docs/architecture.png`.)

## What comes from the legacy system (read only) and what is new

| From the legacy system (never changed, no database access) | Used for |
|---|---|
| `exports/SAP_EXPORT_COSTED_BOM.csv` | This year's cost per product and item (SAP's costing on 01.12.2026) |
| `exports/SAP_EXPORT_BOM.csv` | Check: same components as the costed BOM |
| `exports/SAP_EXPORT_PRICE_CONDITIONS.csv` | SAP's supplier prices: "per" quantity for layouts without it; conflict check against the Excel lists |
| `exports/SE16_LFA1.txt` | Vendor master: official supplier names, to match nicknames typed in Excel |
| `exports/SE16_MARA.txt` | Material master: flags items SAP does not know |
| `exports/SE16_TCURR.txt` | Exchange rates (inverted SAP dates); the rate valid on the costing date |
| `company_files/Old Product Bom/*.xlsx` | Last year's (FY2025) frozen cost per product, its suppliers and exchange rates |
| `company_files/price_lists/*.xlsx` | Every supplier's price history and the reason written for each change |

Everything else is new: the Python package `src/pce/`, the web page `src/web/`, the prompts, the tests and the run log.

## The path from the files to one answer

| Step | What happens | File |
|---|---|---|
| 1 | Check each file (type, size, not empty) and read it. SAP list exports: drop page headers, separators and subtotal rows; `0,70012`, `3,45-`, `1.000` converted; TCURR dates un-inverted | `src/pce/util.py`, `src/pce/sap_parsers.py` |
| 2 | Read the 12 old BOM sheets: items, every supplier row, FX sheet, totals | `src/pce/oldbom_parser.py` |
| 3 | Read the 49 price lists: find the header row by its words (4 layouts), fill merged supplier cells down, detect yellow "no reply" rows, keep file/sheet/row | `src/pce/pricelist_parser.py` |
| 4 | Match supplier names to SAP vendors (exact, abbreviation, fuzzy; unknown = flagged) | `src/pce/suppliers.py` |
| 5 | Flag reasons: blank, vague, uncertain, contradicting the price movement; flag Excel prices that differ from SAP | `src/pce/quality.py`, `src/pce/loader.py` |
| 6 | Compare: old BOM vs SAP costed BOM per item; re-build SAP's cost (average of suppliers x FX) and check it matches; split each change into price, FX and supplier-mix effect; attach 2026 reasons and 2027 quotes with ids R1, R2, ... | `src/pce/compare.py` |
| 7 | Build the evidence for the AI: changed items, effects, reasons with ids and flags; instruction-like text withheld; no paths | `src/pce/ai.py` `build_evidence()` |
| 8 | Call the model (server side only) with the versioned prompt and a strict JSON schema; timeout and retries; log the call | `src/pce/ai.py` `OpenAIClient`, `prompts/explain_v2.md`, `logs/run_log.jsonl` |
| 9 | Validate the answer: every reference exists and belongs to that item, every quote is in the source, blank reasons become "no reason recorded", outlook kept out of the themes; or a rule-based answer if the AI fails | `src/pce/ai.py` `validate()`, `rule_based_answer()` |
| 10 | Show one answer: figures from step 6, AI words beside them, each quote with file, sheet and row | `src/pce/report.py` (command line), `src/app.py` + `src/web/` (page) |

Command-line entry points: `src/clean.py` (clean CSV tables + data-quality report), `src/explain.py` (one answer),
`src/evaluate.py` (test set), `src/launcher.py` (web page).

## Two layouts

| | Running from source (developers) | Installed system (users) |
|---|---|---|
| Start | `python src\launcher.py` (or `src\app.py`, `src\explain.py`) | Start menu / desktop shortcut runs `PriceChangeExplainer.exe` (PyInstaller bundle of `src/launcher.py`) |
| Python and libraries | `.venv` from `requirements.txt` | Bundled inside the install folder; nothing to install |
| Settings | Environment variables / `.env` (copied from `.env.example`) | `%APPDATA%\PriceChangeExplainer\settings.json`, written by the first-run pop-up |
| Settings loader | `src/pce/settings.py` reads environment variables first, then `settings.json` (same names as `.env.example`) | same |
| Legacy data | `EXPORTS_DIR`, `COMPANY_DIR` in `.env`, or `sample_data/` | Folders chosen in the pop-up, or the bundled read-only `sample_data/` |
| Run log, answers | `logs/run_log.jsonl`, `data/answers/` | `%APPDATA%\PriceChangeExplainer\logs`, `...\answers` |
| Web server | uvicorn on 127.0.0.1:8765 (next free port if busy) | same; closing the black window stops it |

## Web endpoints (all on 127.0.0.1 only)

| Endpoint | Purpose |
|---|---|
| `GET /` and `/static/app.js`, `/static/style.css` | The page |
| `GET /api/status` | Whether set-up is complete; key shown masked only |
| `GET /api/products` | Products in the SAP export |
| `POST /api/explain` `{product, use_ai}` | Comparison + answer + the evidence rows cited |
| `POST /api/setup/test-key` | One cheap call to check the key and model |
| `POST /api/setup/check-folders` | Says in plain words what was found in the folders |
| `POST /api/setup/save` | Writes `settings.json` only |

## Protection points
- **Key:** only in `.env` or `settings.json` on the user's PC; read by `settings.py` and used in `ai.py` on the local
  server; never sent to the browser (masked `...abcd`), never logged, never in the installer (the release workflow
  fails the build if a key-like string is found).
- **Supplier text cannot steer the AI:** sent as JSON data with the instruction that it is untrusted; instruction-like
  text withheld in `build_evidence()`; the model can only cite evidence ids, and `validate()` drops anything that is
  not in the source. Tested with two planted injections (`src/evaluate.py` Q7, Q8; `tests/test_ai.py`).
- **Access:** the server binds to 127.0.0.1 and refuses other hosts and cross-site posts; inputs validated (product id
  pattern, field lengths, 64 KB body limit); security headers (CSP, nosniff, no framing).
- **Legacy system:** files are opened read only; the program never writes to the export or company folders and never
  connects to the database.
