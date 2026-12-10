"""Write EXPLAIN QUERY PLAN output and timings for the record filters, before
and after the index-friendly rewrite, as report evidence.

"Before" is the old query, the view v_basket_lines filtered with strftime();
"after" is BasketRepository.filter_lines. Both run on the same database, which
is the one in config.ini unless BASKET_CONFIG / BASKET_DATABASE say otherwise.
Timings are best of --repeats runs and depend on the machine.

    python scripts/query_plans.py --out evidence/query_plans.md
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from basket_system.app import BasketApplication  # noqa: E402
from basket_system.config import AppConfig  # noqa: E402

CASES = [  # (label, filter_lines arguments, the old view WHERE clause, its parameters)
    ("member 1808", {"member_id": 1808}, "member_id = ?", [1808]),
    ("item contains 'whole milk'", {"item": "whole milk"}, "item_name LIKE ?", ["%whole milk%"]),
    ("July 2015 (date range)", {"start": "2015-07-01", "end": "2015-07-31"},
     "purchase_date >= ? AND purchase_date <= ?", ["2015-07-01", "2015-07-31"]),
    ("month 7, any year", {"month": 7}, "CAST(strftime('%m', purchase_date) AS INTEGER) = ?", [7]),
    ("year 2014", {"year": 2014}, "CAST(strftime('%Y', purchase_date) AS INTEGER) = ?", [2014]),
    ("basket size >= 8", {"min_size": 8}, "basket_size >= ?", [8]),
]
ORDER = " ORDER BY purchase_date, member_id, transaction_id, item_name"


def best_ms(fn, repeats: int) -> float:
    runs = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        runs.append(time.perf_counter() - start)
    return min(runs) * 1000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, help="write Markdown here (default: print it)")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()

    app = BasketApplication(AppConfig.load())
    repo = app.repo
    counts = repo.counts()
    lines = [
        "# Query plans for the record filters",
        "",
        f"Generated {date.today().isoformat()} by `scripts/query_plans.py` on a database loaded from "
        f"`{app.config.raw_csv.name}`: "
        f"{counts['baskets']:,} baskets, {counts['basket_lines']:,} basket lines. "
        f"Times are the best of {args.repeats} runs on one machine.",
        "",
        "`SCAN x` = every row of table x is read; `SEARCH x USING INDEX ...` = an index narrows the rows.",
        "",
    ]
    for label, filters, old_where, old_params in CASES:
        old_sql = f"SELECT * FROM v_basket_lines WHERE {old_where}{ORDER}"
        old_rows = len(repo.run_select(old_sql, tuple(old_params)))
        new_rows = len(repo.filter_lines(limit=None, **filters))
        old_ms = best_ms(lambda s=old_sql, p=tuple(old_params): repo.run_select(s, p), args.repeats)
        new_ms = best_ms(lambda f=filters: repo.filter_lines(limit=None, **f), args.repeats)
        lines += [f"## {label}", "",
                  f"Rows: before {old_rows:,}, after {new_rows:,}. "
                  f"Time: before {old_ms:.1f} ms, after {new_ms:.1f} ms.", "",
                  "Before (view + function on the column):", "```"]
        lines += list(repo.explain(old_sql, old_params)["detail"])
        lines += ["```", "", "After (`filter_lines`, WHERE part only):", "```"]
        lines += list(repo.filter_plan(**filters)["detail"])
        lines += ["```", ""]
    app.close()

    text = "\n".join(lines)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
