"""Explain why a product's cost changed.

Usage:
  python src/explain.py 200001              # AI answer (needs LLM_API_KEY in .env)
  python src/explain.py 200001 --no-ai      # rule-based answer only
  python src/explain.py 200001 --model gpt-4.1-mini
  python src/explain.py --list              # list products
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pce.ai import explain  # noqa: E402
from pce.compare import Comparer  # noqa: E402
from pce.loader import load  # noqa: E402
from pce.report import to_markdown  # noqa: E402
from pce.settings import get_settings  # noqa: E402


class _NoAI:
    def complete(self, *a):
        raise RuntimeError("AI switched off (--no-ai)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("product", nargs="?")
    ap.add_argument("--model")
    ap.add_argument("--no-ai", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    s = get_settings()
    ds = load(Path(s.exports_dir), Path(s.company_dir))
    if a.list or not a.product:
        for p, b in sorted(ds.costed.items()):
            print(p, b.product_desc)
        return 0
    cmp = Comparer(ds).compare(a.product.lstrip("0"))
    ex = explain(cmp, client=_NoAI() if a.no_ai else None, model=a.model)
    md = to_markdown(cmp, ex)
    out = s.data_dir / "answers"; out.mkdir(parents=True, exist_ok=True)
    stem = f"{cmp.product}_{ex.mode}_{ex.model}_{ex.run_id}"
    (out / f"{stem}.md").write_text(md, encoding="utf-8")
    (out / f"{stem}.json").write_text(json.dumps({"comparison": cmp.to_dict(), "answer": ex.answer,
                                                  "validation_problems": ex.validation_problems},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    print(f"\nSaved to {out / (stem + '.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
