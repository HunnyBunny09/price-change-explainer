"""Small, well-tested helpers for reading the messy legacy values.

Every helper is defensive: it never raises on bad input, it returns None and
lets the caller record a data-quality flag instead.
"""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

ALLOWED_SUFFIXES = {".xlsx", ".csv", ".txt"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB: the real files are < 100 KB
CURRENCIES = {"MYR", "USD", "EUR", "CNY"}


class UnsafeFileError(ValueError):
    """Raised when a file fails the type or size check."""


def check_file(path: Path) -> None:
    """Reject files that are not an expected type or are suspiciously large."""
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        raise UnsafeFileError(f"{path.name}: file type {path.suffix} not accepted")
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise UnsafeFileError(f"{path.name}: {size} bytes is over the {MAX_FILE_BYTES} limit")
    if size == 0:
        raise UnsafeFileError(f"{path.name}: file is empty")


def clean_text(value) -> str:
    """Return a trimmed string. Text that looks like a spreadsheet formula
    (=, +, -, @ at the start) is kept as plain text and never evaluated; when it
    is written back to CSV it is prefixed with a quote so Excel will not run it."""
    if value is None:
        return ""
    s = str(value).replace(" ", " ").strip()
    return re.sub(r"\s+", " ", s)


def csv_safe(s: str) -> str:
    """Neutralise CSV/formula injection for files we write."""
    if s and s[0] in "=+-@\t\r" and not re.fullmatch(r"[-+]?\d+(\.\d+)?", s):
        return "'" + s
    return s


def sap_number(text: str) -> Decimal | None:
    """SAP list numbers: '0,70012' -> 0.70012, '3,45-' -> -3.45,
    '1.000' -> 1000 (dot = thousands separator), '' -> None."""
    s = clean_text(text)
    if not s:
        return None
    neg = s.endswith("-")
    s = s.rstrip("-").replace(".", "").replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return -d if neg else d


_CUR_PREFIX = re.compile(r"^\s*(MYR|USD|EUR|CNY|RM)\s*([-+]?\d[\d,]*\.?\d*)\s*$", re.I)


def excel_number(value) -> tuple[Decimal | None, str | None, bool]:
    """Read a price cell. Returns (number, currency-written-in-cell, was_text).
    Handles 2.12, '2.12', 'CNY 3.74', 'USD 1.97'."""
    if value is None or value == "":
        return None, None, False
    if isinstance(value, bool):
        return None, None, True
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)), None, False
    s = clean_text(value)
    m = _CUR_PREFIX.match(s)
    if m:
        cur = m.group(1).upper()
        return Decimal(m.group(2).replace(",", "")), ("MYR" if cur == "RM" else cur), True
    try:
        return Decimal(s.replace(",", "")), None, True
    except InvalidOperation:
        return None, None, True


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(value) -> dt.date | None:
    """Excel dates, '01/09/2024' (day first, Malaysian style), '01-Sep-24',
    '01.01.2024' (SAP), '20240101'."""
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    s = clean_text(value)
    try:
        if m := re.fullmatch(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})", s):
            return dt.date(int(m[3]), int(m[2]), int(m[1]))
        if m := re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{2}|\d{4})", s):
            y = int(m[3]); y = y + 2000 if y < 100 else y
            return dt.date(y, _MONTHS[m[2].lower()], int(m[1]))
        if m := re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s):
            return dt.date(int(m[1]), int(m[2]), int(m[3]))
    except (ValueError, KeyError):
        return None
    return None


def sap_inverted_date(gdatu: str) -> dt.date | None:
    """TCURR stores dates inverted: 99999999 - GDATU = YYYYMMDD."""
    try:
        return parse_date(str(99999999 - int(gdatu)))
    except ValueError:
        return None


def material_id(value) -> str:
    """'000000000000100005' or 100005 or ' 100005 ' -> '100005'."""
    s = clean_text(value)
    s = s.split(".")[0] if re.fullmatch(r"\d+\.0", s) else s
    return s.lstrip("0") or s


def vendor_id(value) -> str:
    return clean_text(value).lstrip("0")
