"""One settings loader for everyone (SUBMISSION.md 3.3 rule 6).

Order: environment variables (developers, .env) first, then the installed
system's settings.json in %APPDATA%/PriceChangeExplainer. The key is never logged.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import sys

APP_NAME = "PriceChangeExplainer"
FROZEN = getattr(sys, "frozen", False)  # running from the Windows installer (PyInstaller)
# project folder when run from source; the unpacked bundle when installed
ROOT = Path(getattr(sys, "_MEIPASS", "")) if FROZEN else Path(__file__).resolve().parents[2]
SAMPLE_DIR = ROOT / "sample_data"


def user_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def settings_file() -> Path:
    return user_data_dir() / "settings.json"


@dataclass
class Settings:
    api_key: str
    model: str
    exports_dir: str
    company_dir: str
    timeout: float
    data_dir: Path

    @property
    def masked_key(self) -> str:
        return ("…" + self.api_key[-4:]) if self.api_key else ""


def get_settings() -> Settings:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    saved = {}
    if settings_file().is_file():
        try:
            saved = json.loads(settings_file().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = {}
    pick = lambda k, d="": os.environ.get(k) or saved.get(k) or d
    if saved.get("USE_SAMPLE") and not os.environ.get("EXPORTS_DIR"):
        saved = {**saved, "EXPORTS_DIR": str(SAMPLE_DIR / "exports"),
                 "COMPANY_DIR": str(SAMPLE_DIR / "company_files")}
    dev = (ROOT / ".env").is_file() and not FROZEN
    data_dir = (ROOT / "data") if dev else user_data_dir()
    def _abs(p):  # relative paths in .env are relative to the project folder
        return str((ROOT / p).resolve()) if p and not Path(p).is_absolute() else p
    return Settings(pick("LLM_API_KEY"), pick("LLM_MODEL", "gpt-4o-mini"),
                    _abs(pick("EXPORTS_DIR")), _abs(pick("COMPANY_DIR")),
                    float(pick("LLM_TIMEOUT", "30")), data_dir)


def log_dir() -> Path:
    """Run log: logs/ in the project when run from source, user data folder when installed."""
    return (user_data_dir() / "logs") if FROZEN else (ROOT / "logs")


def save_settings(values: dict) -> Path:
    """Write settings.json in the user's data folder (never the install folder)."""
    f = settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    current = {}
    if f.is_file():
        try:
            current = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            current = {}
    current.update({k: v for k, v in values.items() if v is not None})
    f.write_text(json.dumps(current, indent=1), encoding="utf-8")
    return f
