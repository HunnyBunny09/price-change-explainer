# Developing

## Requirements
- Windows 10/11 (PowerShell) or Linux/macOS
- **Python 3.12**
- Optional: the course's legacy SAP system (Docker) for the full data; otherwise `sample_data/` is used

## Get the code
```powershell
git clone https://github.com/HunnyBunny09/price-change-explainer.git
cd price-change-explainer
```
To suggest a change to someone else's copy: fork it on GitHub, clone your fork, work on a branch, open a pull request.

## Run from source
1. Settings (never share or commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   notepad .env          # set LLM_API_KEY; optionally LLM_MODEL, EXPORTS_DIR, COMPANY_DIR
   ```
2. Install:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Data: point `EXPORTS_DIR` at the legacy system's `exports` folder and `COMPANY_DIR` at its `company_files` folder
   (relative paths are relative to this folder). Leave them empty and use **Use sample data** in the page, or run the
   tests, to work with `sample_data/`.
4. Start:
   ```powershell
   python src\launcher.py                 # opens http://127.0.0.1:8765/
   python src\explain.py --list           # command line
   python src\explain.py 200001           # one answer (add --no-ai, or --model gpt-6.2-sol)
   python src\clean.py                    # cleaned CSV tables + data_quality_report.csv in data\clean
   ```

## Tests
```powershell
python -m pytest -q
```
54 tests: parsing (the cleaned output matches the source totals), comparison and re-costing, data-quality rules,
the AI harness with a **stand-in model** (no network, no cost), and the web API (headers, input checks, key masking).
They use the real folders if `.env` points at them, otherwise `sample_data/`. CI (`.github/workflows/ci.yml`) runs them
on every push.

## Evaluation (costs a few cents)
```powershell
python src\evaluate.py --models gpt-6-luna gpt-6.2-sol   # each model can be run separately; results merge
python src\evaluate.py --models gpt-6-luna --rescore      # re-score saved answers, no AI calls
```
Writes `submission/evaluation_results.md` and `.json`. Uses products 200007, 200011, 200012, which are kept out of
`sample_data/`.

## Sample data
`sample_data/` is cut from the legacy files by a script, never by hand:
```powershell
python sample_data\make_sample.py ..\Capstone1_student\exports ..\Capstone1_student\company_files
```

## Build the Windows installer
**Automatic (recommended):** push a version tag; `.github/workflows/release.yml` builds on a Windows runner, runs the
tests, checks that no key is inside, and attaches `PriceChangeExplainer-Setup-<version>.exe` to the GitHub Release.
```powershell
git tag v1.0.0
git push origin v1.0.0
```
**By hand (on Windows):**
```powershell
pip install pyinstaller==6.11.1
python -m PyInstaller --noconfirm installer\pce.spec        # -> dist\PriceChangeExplainer\
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DMyAppVersion=1.0.0 installer\setup.iss
```
Test the result on a clean Windows machine with no Python (SUBMISSION.md section 7).

## Working rules
- Work on a branch and merge through a pull request; commit small.
- Never commit `.env`, a key, installer files or the company's files. Before pushing, both must print nothing:
  ```powershell
  git ls-files | Select-String -Pattern '(^|/)\.env$'
  git grep -n -I -E "sk-[A-Za-z0-9_-]{20,}"
  ```
- A pull request says what changed and how you checked it (tests, evaluation re-run if the prompt or model changed).
- Changing a prompt: copy it to a new version file (`prompts/explain_v3.md`), change `PROMPT_VERSION` in `src/pce/ai.py`,
  re-run the evaluation.

## Where things live
| To change | Edit |
|---|---|
| The prompt | `prompts/explain_vN.md` and `PROMPT_VERSION` in `src/pce/ai.py` |
| Which model, timeout | `.env` (`LLM_MODEL`, `LLM_TIMEOUT`); prices for the cost log in `PRICES` in `src/pce/ai.py` |
| Cleaning SAP exports | `src/pce/sap_parsers.py`, `src/pce/util.py` |
| A new price-list layout (new column names) | `HEADER_MAP` in `src/pce/pricelist_parser.py` |
| Supplier name matching | `src/pce/suppliers.py` |
| Blank / vague / contradiction rules | `src/pce/quality.py` |
| The costing rule and price/FX split | `src/pce/compare.py` |
| What is sent to the AI, answer checks | `build_evidence()` and `validate()` in `src/pce/ai.py` |
| The page | `src/web/index.html`, `app.js`, `style.css`; endpoints in `src/app.py` |
| Settings and where they are saved | `src/pce/settings.py` |
| The installer | `installer/pce.spec`, `installer/setup.iss`, `.github/workflows/release.yml` |
| The test set | `src/evaluate.py` |
