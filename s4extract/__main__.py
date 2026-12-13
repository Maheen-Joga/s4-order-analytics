"""python -m s4extract {synthetic|sandbox|report}"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def _date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="s4extract", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("synthetic", help="write seeded S/4HANA-shaped CSVs")
    g.add_argument("--out", type=Path, default=Path("data/raw"))
    g.add_argument("--orders", type=int, default=1200)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--as-of", type=_date, help="extract cut-off, YYYY-MM-DD (default: 2026-12-01)")
    s = sub.add_parser("sandbox", help="pull sales orders from the SAP API sandbox (needs SAP_API_KEY)")
    s.add_argument("--out", type=Path, default=Path("data/raw"))
    s.add_argument("--max-pages", type=int, default=20)
    r = sub.add_parser("report", help="write the KPI report as Markdown")
    r.add_argument("--db", type=Path, default=Path("target/o2c.duckdb"))
    r.add_argument("--out", type=Path)
    r.add_argument("--note", help="line printed under the title, e.g. where the data came from")
    a = p.parse_args(argv)

    if a.cmd == "synthetic":
        from .synthetic import generate, write
        print(json.dumps(write(generate(orders=a.orders, seed=a.seed, as_of=a.as_of), a.out)))
    elif a.cmd == "sandbox":
        from .sandbox import extract
        print(json.dumps(extract(a.out, max_pages=a.max_pages)))
    else:
        from .report import build
        md = build(a.db, note=a.note)
        if a.out:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(md, encoding="utf-8")
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
