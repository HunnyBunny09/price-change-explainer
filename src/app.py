"""Local web page for procurement: pick a product, read why its cost changed.

Runs on 127.0.0.1 only. Start with:  python src/app.py   (or the launcher / installer)
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from pce import ai  # noqa: E402
from pce.compare import Comparer  # noqa: E402
from pce.loader import check_folders, load  # noqa: E402
from pce.report import STATUS_LABEL, supplier_summary  # noqa: E402
from pce.settings import SAMPLE_DIR, get_settings, save_settings, settings_file  # noqa: E402

WEB = Path(__file__).resolve().parent / "web"
if not WEB.is_dir():  # installed (PyInstaller) layout
    from pce.settings import ROOT
    WEB = ROOT / "web"
MAX_BODY = 64 * 1024
app = FastAPI(title="Price change explainer", docs_url=None, redoc_url=None, openapi_url=None)

_cache: dict = {}
_lock = threading.Lock()


# ----------------------------------------------------------------- protection
@app.middleware("http")
async def protect(request: Request, call_next):
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"error": "Request too large"}, status_code=413)
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        return JSONResponse({"error": "Only local access is allowed"}, status_code=403)
    if request.method == "POST":  # block other web sites posting to this local server
        origin = request.headers.get("origin")
        if origin and not origin.startswith(("http://127.0.0.1", "http://localhost")):
            return JSONResponse({"error": "Cross-site request refused"}, status_code=403)
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
                                               "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ----------------------------------------------------------------- data
def dataset():
    s = get_settings()
    key = (s.exports_dir, s.company_dir)
    with _lock:
        if _cache.get("key") != key:
            ds = load(Path(s.exports_dir), Path(s.company_dir))
            _cache.update(key=key, ds=ds, comparer=Comparer(ds))
        return _cache["ds"], _cache["comparer"]


def configured() -> tuple[bool, str]:
    s = get_settings()
    if not s.exports_dir or not s.company_dir:
        return False, "Folders not chosen yet"
    missing = check_folders(Path(s.exports_dir), Path(s.company_dir))
    if missing:
        return False, "Missing: " + ", ".join(missing)
    return True, ""


# ----------------------------------------------------------------- pages
@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/static/{name}")
def static(name: str):
    if name not in {"app.js", "style.css"}:
        raise HTTPException(404)
    return FileResponse(WEB / name)


@app.get("/api/status")
def status():
    s = get_settings()
    ok, why = configured()
    return {"configured": ok and bool(s.api_key), "folders_ok": ok, "problem": why,
            "has_key": bool(s.api_key), "masked_key": s.masked_key, "model": s.model,
            "exports_dir": s.exports_dir, "company_dir": s.company_dir,
            "using_sample": str(SAMPLE_DIR) in (s.exports_dir or ""),
            "sample_available": (SAMPLE_DIR / "exports").is_dir(),
            "settings_file": str(settings_file())}


@app.get("/api/products")
def products():
    ok, why = configured()
    if not ok:
        raise HTTPException(409, why)
    ds, _ = dataset()
    return [{"id": p, "name": b.product_desc, "has_old_bom": p in ds.old_boms}
            for p, b in sorted(ds.costed.items())]


class ExplainIn(BaseModel):
    product: str = Field(pattern=r"^\d{1,18}$")
    use_ai: bool = True


class _NoAI:
    def complete(self, *a):
        raise RuntimeError("AI switched off by the user")


@app.post("/api/explain")
def explain_product(body: ExplainIn):
    ok, why = configured()
    if not ok:
        raise HTTPException(409, why)
    _, comparer = dataset()
    try:
        cmp = comparer.compare(body.product.lstrip("0"))
    except KeyError as exc:
        raise HTTPException(404, str(exc).strip("'\""))
    ex = ai.explain(cmp, client=None if body.use_ai else _NoAI())
    used = {q["ref"] for i in ex.answer["items"] for q in i["quotes"]} | \
           {r for t in ex.answer["themes"] for r in t["refs"]} | set(ex.answer["outlook_2027"]["refs"])
    no_reason = {e.ref for it in cmp.items_changed for s in it.suppliers for e in s.reasons_this_year
                 if "NO_REASON_RECORDED" in e.flags}
    key_problem = ex.mode == "fallback" and any("key" in p.lower() for p in ex.validation_problems)
    summaries = {it.component: supplier_summary(it) for it in cmp.items_changed}
    return {"comparison": cmp.to_dict(), "answer": ex.answer, "status_labels": STATUS_LABEL,
            "supplier_summary": summaries,
            "evidence": {r: ex.index[r] for r in used | no_reason if r in ex.index},
            "checks": ex.validation_problems, "key_problem": key_problem,
            "meta": {"mode": ex.mode, "model": ex.model, "prompt": ex.prompt_version,
                     "tokens_in": ex.tokens_in, "tokens_out": ex.tokens_out,
                     "latency_ms": ex.latency_ms, "cost_usd": ex.cost_usd, "run_id": ex.run_id}}


# ----------------------------------------------------------------- first-run setup (local only)
class KeyIn(BaseModel):
    api_key: str = Field(default="", max_length=300)
    model: str = Field(default="", max_length=60, pattern=r"^[A-Za-z0-9._:-]*$")


@app.post("/api/setup/test-key")
def test_key(body: KeyIn):
    s = get_settings()
    key = body.api_key.strip() or s.api_key
    if not key:
        return {"ok": False, "message": "Please paste your API key."}
    try:
        ai.OpenAIClient(key, body.model or s.model, timeout=15, retries=0).test_key()
        return {"ok": True, "message": f"Key works and model '{body.model or s.model}' is available."}
    except Exception as exc:
        msg = str(exc)
        if "401" in msg or "invalid" in msg.lower():
            return {"ok": False, "message": "The AI service rejected this key. Check it and try again."}
        if "404" in msg or "model" in msg.lower():
            return {"ok": False, "message": "The key works but this model name was not found."}
        return {"ok": False, "message": "Could not reach the AI service. Check your internet connection."}


class FoldersIn(BaseModel):
    exports_dir: str = Field(default="", max_length=500)
    company_dir: str = Field(default="", max_length=500)
    use_sample: bool = False


def _describe(body: FoldersIn) -> dict:
    e, c = (SAMPLE_DIR / "exports", SAMPLE_DIR / "company_files") if body.use_sample else \
        (Path(body.exports_dir.strip().strip('"')), Path(body.company_dir.strip().strip('"')))
    if not body.use_sample and (not body.exports_dir.strip() or not body.company_dir.strip()):
        return {"ok": False, "message": "Please choose both folders, or press Use sample data."}
    missing = check_folders(e, c)
    if missing:
        return {"ok": False, "message": "Not found: " + ", ".join(missing) + "."}
    n_pl = len(list((c / "price_lists").glob("*.xlsx")))
    n_ob = len(list((c / "Old Product Bom").glob("*.xlsx")))
    return {"ok": True, "exports_dir": str(e), "company_dir": str(c),
            "message": f"Found the 6 SAP export files, {n_ob} old product BOM sheets and {n_pl} price lists."}


@app.post("/api/setup/check-folders")
def check(body: FoldersIn):
    return _describe(body)


class SaveIn(KeyIn, FoldersIn):
    pass


@app.post("/api/setup/save")
def save(body: SaveIn):
    folders = _describe(body)
    if not folders["ok"]:
        return folders
    s = get_settings()
    if not (body.api_key.strip() or s.api_key):
        return {"ok": False, "message": "Please paste and test your API key first."}
    values = {"EXPORTS_DIR": None if body.use_sample else folders["exports_dir"],
              "COMPANY_DIR": None if body.use_sample else folders["company_dir"],
              "USE_SAMPLE": body.use_sample, "LLM_MODEL": body.model or None}
    if body.api_key.strip():
        values["LLM_API_KEY"] = body.api_key.strip()
    save_settings(values)
    _cache.clear()
    return {"ok": True, "message": "Saved.", "masked_key": get_settings().masked_key}


def run(port: int = 8765, open_browser: bool = False):
    import uvicorn
    if open_browser:
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}/")).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    run(open_browser="--open" in sys.argv)
