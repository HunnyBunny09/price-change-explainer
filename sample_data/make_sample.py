"""Cut the legacy files down to a small sample (3 products) with the same layout.

Usage:  python sample_data/make_sample.py <exports_dir> <company_dir>
Writes sample_data/exports and sample_data/company_files. The source files are
only read; the sample keeps their messy formatting so the same code reads both.
The products used for the evaluation (200007, 200011, 200012) are NOT included.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

PRODUCTS = {"200001", "200002", "200003"}
HERE = Path(__file__).resolve().parent


def strip0(s: str) -> str:
    return s.strip().lstrip("0")


def main(exports: Path, company: Path) -> None:
    out_e, out_c = HERE / "exports", HERE / "company_files"
    for d in (out_e, out_c):
        if d.exists():
            shutil.rmtree(d)
    out_e.mkdir(parents=True)
    (out_c / "Old Product Bom").mkdir(parents=True)
    (out_c / "price_lists").mkdir(parents=True)

    def read(name):
        return (exports / name).read_text(encoding="utf-8-sig", errors="replace").splitlines()

    items = set()
    for line in read("SAP_EXPORT_BOM.csv"):
        f = line.split(";")
        if len(f) > 3 and re.fullmatch(r"\d{18}", f[0]) and strip0(f[0]) in PRODUCTS:
            items.add(strip0(f[3]))

    def keep_bom(line):  # BOM and costed BOM: header lines + our products' rows
        f = line.split(";")
        if re.fullmatch(r"\d{18}", f[0]):
            return strip0(f[0]) in PRODUCTS
        if f[0] == "*":
            m = re.search(r"(\d{18})", line)
            return bool(m) and strip0(m.group(1)) in PRODUCTS
        return True

    for name in ("SAP_EXPORT_BOM.csv", "SAP_EXPORT_COSTED_BOM.csv"):
        (out_e / name).write_text("\r\n".join(l for l in read(name) if keep_bom(l)) + "\r\n", encoding="utf-8")

    def keep_cond(line):
        f = line.split(";")
        if re.fullmatch(r"\d{10}", f[0]):
            return strip0(f[2]) in items
        return f[0] != "*"  # vendor subtotal counts would be wrong: drop them

    name = "SAP_EXPORT_PRICE_CONDITIONS.csv"
    (out_e / name).write_text("\r\n".join(l for l in read(name) if keep_cond(l)) + "\r\n", encoding="utf-8")

    mara = [l for l in read("SE16_MARA.txt")
            if not re.match(r"^\d{18}\t", l) or strip0(l.split("\t")[0]) in items | PRODUCTS]
    n = sum(1 for l in mara if re.match(r"^\d{18}\t", l))
    mara = [re.sub(r"(Number of entries selected:\s+)\d+", rf"\g<1>{n}", l) for l in mara]
    (out_e / "SE16_MARA.txt").write_text("\r\n".join(mara) + "\r\n", encoding="utf-8")
    for name in ("SE16_LFA1.txt", "SE16_TCURR.txt"):
        shutil.copyfile(exports / name, out_e / name)

    for p in (company / "Old Product Bom").glob("*.xlsx"):
        if any(f"_{pid}_" in p.name for pid in PRODUCTS):
            shutil.copyfile(p, out_c / "Old Product Bom" / p.name)
    for p in (company / "price_lists").glob("*.xlsx"):
        m = re.search(r"_(\d{6})_", p.name)
        if m and m.group(1) in items:
            shutil.copyfile(p, out_c / "price_lists" / p.name)
    print(f"Sample written: {len(PRODUCTS)} products, {len(items)} items -> {HERE}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
