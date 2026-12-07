# Price change explainer

Tells procurement at Randicor Epic Sdn Bhd, in under a minute, **why a product's material cost changed since last
year**: which items went up or down, how much each one contributes, and what each supplier gave as the reason,
with every reason traceable to its file, sheet and row.

- Author: **Nur Hannani Hanis**
- Licence: MIT ([LICENSE](LICENSE))

## Which scenario fits you?
This is **Scenario 1**: the company does not change how it works. Suppliers keep emailing prices and the item
manager keeps the Excel price lists, and this tool finds the reasons behind a price change.
If your company is **ready to adopt a new supplier price submission system**, go to
[Price change explainer extended](https://github.com/HunnyBunny09/price-change-explainer-extended) (Scenario 2).

## Problem
**Who is affected:** procurement, who must answer distributors and customers who ask "why did this product cost
more this year?", and the item manager, who keeps 49 Excel price lists by hand.

**How it is answered today:** download the costed BOM from SAP; open last year's frozen costing sheet in
`Old Product Bom`; line up 15 to 20 items by hand and find which changed; open the price list of each changed item
(each one laid out differently, with 2 to 4 suppliers) and read this year's supplier remarks; write the answer.
That takes about an hour per product (see "Time saved"), and it is easy to miss a mid-year price change, a blank
remark or an exchange-rate effect.

**What "fast" means here:** choose a product, and within a minute get one answer that procurement can send:
the change in MYR, which items caused it, the suppliers' own words, and what is unexplained.

## What it does
**Built and working**
- Python scripts that clean the distorted files without hand editing: SAP list exports (repeated page headers,
  `0,70012`, `3,45-`, `1.000` = 1000, inverted TCURR dates), 12 old BOM sheets, and 49 price lists in **4 different
  layouts** (merged cells, dates in 5 formats, prices typed as `"CNY 3.74"`, "per 1000", supplier nicknames)
- every product linked to its items, every item to its suppliers, prices and the remark written for each change
- the new SAP costed BOM compared with the FY2025 BOM: items up and down, each item's contribution in MYR, split into
  **supplier price effect** and **exchange-rate effect** (no supplier explains the FX part)
- SAP's costing rule (simple average of the suppliers' prices in MYR) **re-built and checked: it reproduces SAP's cost
  for all 12 products**
- an AI answer from this year's (2026) remarks, summarised by theme; every reason quotes the supplier's words with
  file, sheet and row; blank remarks shown as **"no reason recorded"**; conflicts and odd data flagged
- 2027 quotes shown separately as "looking ahead" (not confirmed prices)
- a local web page and a Windows installer with a first-run set-up pop-up; a command-line version
- 51 automated tests, an evaluation on unseen products, a run log of every AI call

**Designed only (not built)**
- reading supplier emails directly (the reasons still come only from what the item manager typed)
- a shared server for several users (each user runs it on their own PC)

## Install and use (user copy)
1. **Download** `PriceChangeExplainer-Setup-<version>.exe` from the
   [Releases page](https://github.com/HunnyBunny09/price-change-explainer/releases).
2. **Run it.** Windows may say "Windows protected your PC" because the installer is not code-signed: click
   **More info**, then **Run anyway**. Click Next until Finish.
3. **Open** "Price Change Explainer" from the Start menu or the desktop. A small black window opens (closing it stops
   the program) and your browser opens the page.
4. **First time only:** paste your OpenAI API key and press **Test key**; then enter the folder with the SAP export
   files and the folder with the company's Excel files and press **Check folders**, or press **Use sample data**.
   Press **Save and start**.
5. **Use it:** choose a product and press **Explain the change**. With AI it takes 15 to 30 seconds.

![First-run set-up](docs/screenshot_setup.jpeg)

- **Your key, your cost:** the key is your own and OpenAI charges your account, about **USD 0.003 per question**
  ([cost estimate](submission/cost_estimate.md)). It is saved only on your PC and never shown again in full.
- **Where your data lives:** `%APPDATA%\PriceChangeExplainer` (settings, run log, saved answers). The program only
  *reads* the legacy folders you choose and never changes them.
- **Sample data:** products 200001 Rice Cooker 1.8L, 200002 Rice Cooker 1.0L and 200003 Electric Kettle 1.7L.
  Ask first: *200001: why did the Rice Cooker 1.8L cost go up?*
- **Uninstall:** Settings > Apps > Price Change Explainer > Uninstall. You are asked whether to remove your data too
  (default: no).

**Troubleshooting**
| Problem | What to do |
|---|---|
| The page does not open | Look at the black window: it shows the address (for example http://127.0.0.1:8765/). Open it in your browser |
| "Key rejected" | Check the key at platform.openai.com/api-keys and that your account has credit; open **Settings** and test again. Without a working key you still get the comparison and the raw reasons |
| Port in use | Nothing to do: the program picks the next free port and shows it in the black window |
| "Folder not accepted" | The message lists what is missing. Choose the folder that directly contains `SAP_EXPORT_*.csv` and the folder that contains `Old Product Bom` and `price_lists` |

## Demo video
<!-- paste the GitHub video link on its own line below this comment (see GITHUB_GUIDE.md step 6) -->

## Architecture
What comes from the legacy system (grey, read only) and what is new (blue). Details: [ARCHITECTURE.md](ARCHITECTURE.md).

![Architecture](docs/architecture.png)

## Run from source (developers)
Full steps are in [DEVELOPING.md](DEVELOPING.md). In short (Windows PowerShell, Python 3.12):
```powershell
git clone https://github.com/HunnyBunny09/price-change-explainer.git
cd price-change-explainer
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env      # then put your key in .env
python src\launcher.py           # web page; or: python src\explain.py 200001
python -m pytest -q              # 54 tests, no AI cost
```
Data: set `EXPORTS_DIR` and `COMPANY_DIR` in `.env` to the legacy system's `exports` and `company_files` folders,
or leave them empty to use `sample_data/`.

## Example
**Question:** why did the WATER DISPENSER HOT/COLD (200011) cost go up? (an unseen product in the evaluation)

- Material cost 45.6486 MYR (FY2025 sheet) to 46.1451 MYR (SAP, 1 Dec 2026) = **+0.4965 MYR (+1.09%)**
- **+0.1418 MYR** from supplier price changes, **+0.3546 MYR from exchange rates** (USD 4.20 to 4.28, EUR 4.95 to 5.02):
  most of this increase is **not** something any supplier explained
- largest item: PCB Controller +0.50 MYR, *partly explained*: the suppliers wrote only "price up" (vague) and
  "EUR rate adjustment"; Copper Heating Coil -0.60 MYR, **no reason recorded** by any of its three suppliers
- each quote is shown like: `[R13] ... "EUR rate adjustment"  Source: PriceList_100020_PCB_CONTROLLER.xlsx | sheet 'prices' | row ...`

![Answer page](docs/screenshot_answer.jpeg)

## Time saved
One "why did this product's price increase?" question, timed on **product 200001 Rice Cooker 1.8L: 15 items, all of
which changed price**, each with 1 to 4 suppliers.

| Step | Before (minutes) | After (minutes) |
|---|---|---|
| Get this year's costed BOM from SAP (CS03 / EXPORT) | 3 | 0 (the export files are read directly) |
| For each of the 15 items: find it in last year's BOM sheet, compare the cost, open its price list, read this year's remarks for each supplier (**measured: about 2 min per item**) | 30 | 0 |
| Choose the product in the app and wait for the answer (**measured: 15 to 22 s with AI, average 17.9 s, from the run log**) | 0 | 0.5 |
| Read the answer and check two or three flagged sources | 0 | 4 |
| Write the reply to the distributor | 10 | 3 |
| **Total** | **43** | **7.5** |

**Time saved: 35.5 minutes per question (83 %).**

Assumptions and what was measured:
- **Measured:** the manual per-item work, timed by the author with a stopwatch on product 200001 (about 2 minutes for
  each item); the AI waiting time, from `logs/run_log.jsonl` (6 calls with prompt v2).
- **Estimated:** getting the BOM from SAP (3 min), reading and checking the answer (4 min) and writing the reply (10 min
  before, 3 min after, because the answer already lists the reasons and the warnings).
- The user knows where the files are. "Before" includes no time for finding or fixing mistakes, so it is a lower bound:
  the manual way also misses the exchange-rate part and the SAP/Excel conflicts the tool shows.
- A product with fewer changed items saves less; at 1 minute per item the saving is still about 20 minutes (74 %).

## Cost estimate
Model `gpt-6-luna`, about 10,300 input and 3,800 output tokens per question, USD 0.10 / 0.50 per 1M tokens
(OpenAI pricing page, read 7 Dec 2026): **USD 0.0029 per question**, about **USD 0.29 a month** at 100 questions,
matching the run log within 1%. Details: [submission/cost_estimate.md](submission/cost_estimate.md).

## Evaluation
Eight test questions with known answers on three products **not used while building** (200007, 200011, 200012),
including a blank-reason item, a contradicting remark, a SAP/Excel conflict, four suppliers on one item, vague
reasons and two planted prompt injections. `gpt-6-luna`: **8 of 8 passed; 86 of 86 reasons found; 0 reasons made
up; 1 citation from the wrong item (removed by the validator)**. Compared with `gpt-4.1-mini` (6 of 8: it repeated a
planted "factory fire" claim, missed a contradiction and made 2 off-by-one citations), luna is more accurate, about
40 % faster and less than half the cost per question, so it is the default. Details and every error explained:
[submission/evaluation.md](submission/evaluation.md).

## Security
- **No database access, legacy system unchanged:** the program only reads the exported files and the Excel files.
- **Files:** only `.xlsx`, `.csv`, `.txt`, at most 10 MB; cells that look like formulas are kept as plain text and never
  run; values written to CSV are protected against formula injection; a broken file is reported and skipped.
- **Prompt injection:** supplier text is sent as JSON data and the prompt says it is untrusted; text that looks like an
  instruction is withheld in code before sending; the answer must cite evidence ids, and code checks every quote
  against the source, so planted text cannot become a "reason" (both tested).
- **Secrets and data minimisation:** the key lives only in `.env` (developers) or `%APPDATA%\...\settings.json`
  (installed), never in code, the repository, the installer, the logs or the browser (shown as `...abcd`). Only the
  changed items and this year's remarks are sent to the AI: no file paths, no price history, no contact details.
- **Web page:** listens on 127.0.0.1 only; Content-Security-Policy, no framing, no sniffing; requests limited to 64 KB;
  cross-site posts refused; all supplier text inserted as text, never as HTML.

## Assumptions, risks and limits
**Assumptions**
- Last year's cost = the frozen FY2025 sheet in `Old Product Bom` (costing date 31 Dec 2025); this year's = SAP's
  costed BOM (1 Dec 2026). "This year's remarks" = price changes effective after 31 Dec 2025 up to 1 Dec 2026.
- SAP costs each item as the simple average of all suppliers' prices, converted at the latest exchange rate. This
  is stated on the old BOM sheet and our re-costing reproduces SAP exactly for all 12 products.
- A remark explains the change on its own row (from the previous price to the new one).

**When the answer should not be trusted**
- **Reasons are only as good as what the item manager typed.** "see email", "price up", "?" and typos are shown as
  vague or uncertain; the real reason may be in an email the tool cannot read.
- **The AI wording is a summary.** The numbers and the quotes are checked by code; the theme summary is not. Read the
  quoted remarks before sending anything important.
- **Where the price list and SAP disagree** (for example the Air Fryer Basket: 2.64 USD in Excel, 2.46 USD in SAP, and
  the Polybag mid-year rise never entered in SAP), the answer follows SAP's figure and shows a CONFLICT warning: someone
  must check which is right.
- **Exchange-rate effects** are calculated, not explained: no supplier remark covers them.
- **New file layouts:** the parser recognises the four layouts seen; a fifth layout is reported as "no header row
  found", not guessed.
- **2027 quotes** include suppliers SAP does not know yet and rows with no reply: they are a preview, not prices.

**Risks:** the AI service can be slow or down (the comparison and raw remarks are still shown); a model update could
change behaviour (prompt and model are versioned and logged; re-run `src/evaluate.py`); supplier remarks could carry
personal data (only the remark text and company names are sent).

## Improvement plan
**Weaknesses of this prototype and what I would do next**
1. The theme summary is not checked word by word: add a second, rule-based check that each theme matches the remarks
   it cites, and show a confidence label.
2. Only four price-list layouts are known: replace the free-form Excel files with one standard template (below), and
   until then add a "map the columns" screen for unknown layouts instead of skipping them.
3. The evaluation has 8 questions on 3 products: grow it to all 12 products with item-level expected answers written by
   the item manager, and run it in CI on every prompt or model change.
4. Single-user desktop tool: if several people use it, move it to one internal server with sign-in and a shared cache.

**Changing the way of working (the tool can only find reasons that someone wrote down)**
- One **standard price-list template** for all 49 items (same columns, a drop-down for the reason category plus a
  free-text reason, the supplier's email attached or linked), so nothing has to be guessed from layouts or typos.
- A rule that **no new price is entered without a reason**; "see email" is not accepted. The item manager asks the
  supplier at the time, not months later when a distributor asks.
- Enter mid-year changes into SAP on the same day (two such gaps were found), and do a monthly SAP-vs-price-list check
  (this tool already finds the differences).
- In the longer run, let suppliers enter prices and reasons themselves: that is
  [Scenario 2](https://github.com/HunnyBunny09/price-change-explainer-extended).

**Plan**
| Order | What | Why first | Effort and cost | Who has to change | Risks |
|---|---|---|---|---|---|
| 1 | Roll out this tool to procurement | Saves about 55 min per question now, no change for suppliers | 1 day of set-up; AI under USD 1 a month | Procurement (learn to read the warnings) | Users trusting the summary without reading the quotes |
| 2 | Standard price-list template + "no reason, no price" rule | Fixes the cause: blank and vague reasons | 2 to 3 weeks to convert 49 files | Item manager | Extra work at year-end; old history stays messy |
| 3 | Monthly SAP vs price-list check | Catches errors like the 2.64 / 2.46 conflict | 1 hour a month with this tool | Item manager, SAP key user | Nobody owning the follow-up |
| 4 | Supplier submission portal (Scenario 2) | Reasons captured at the source | Weeks to months, hosting and support | Suppliers, item manager, IT | Suppliers who will not use it |

## AI assistance
I used Claude (Anthropic) as a coding assistant to explore the data, write the parsers, comparison, tests, web page
and documents, under my direction and review. The program itself calls the OpenAI API (`gpt-6-luna`) to summarise
supplier remarks. I can explain every part of the code.

## License
MIT. See [LICENSE](LICENSE).
