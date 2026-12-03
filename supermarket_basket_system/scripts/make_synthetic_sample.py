"""Generate a SYNTHETIC CSV in the same format as the Kaggle Groceries dataset [R1].

It is only for trying the code before you download the real file. It is NOT
the assessment dataset and must not be reported as real results. It plants
known bundles (bread+butter, pasta+pasta sauce, ...) and deliberate dirty rows
(missing values, bad dates, odd spacing/case, duplicates) so the cleaner and
the algorithms have something to find.

    python scripts/make_synthetic_sample.py --rows 6000
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ITEMS = {  # item -> relative popularity
    "whole milk": 30, "other vegetables": 24, "rolls/buns": 22, "soda": 20, "yogurt": 17,
    "root vegetables": 14, "tropical fruit": 13, "bottled water": 13, "sausage": 12,
    "citrus fruit": 10, "pastry": 10, "pip fruit": 9, "shopping bags": 9, "canned beer": 9,
    "bread": 8, "butter": 6, "eggs": 7, "coffee": 6, "pasta": 5, "pasta sauce": 3,
    "beef": 6, "chicken": 5, "frozen vegetables": 5, "napkins": 5, "chocolate": 5,
    "cream cheese": 4, "onions": 4, "margarine": 6, "curd": 5, "brown bread": 6,
}
BUNDLES = [("bread", "butter"), ("pasta", "pasta sauce"), ("beef", "onions"),
           ("whole milk", "eggs", "butter"), ("coffee", "chocolate")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=6000)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "sample_groceries.csv")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    names, weights = list(ITEMS), list(ITEMS.values())
    start = date(2014, 1, 1)
    rows: list[list[str]] = []
    while len(rows) < args.rows:
        member = str(rng.randint(1000, 1400))
        day = (start + timedelta(days=rng.randint(0, 729))).strftime("%d-%m-%Y")
        basket = set(rng.choices(names, weights, k=rng.choice([1, 2, 2, 3, 3, 4, 5])))
        if rng.random() < 0.25:
            basket.update(rng.choice(BUNDLES))
        rows.extend([member, day, item] for item in basket)

    # deliberate quality problems for the cleaner to handle
    rows += [["", "01-01-2014", "whole milk"], ["1001", "", "bread"], ["1002", "03-02-2014", ""],
             ["abc", "05-02-2014", "soda"], ["1003", "31-02-2014", "yogurt"], ["1004", "2014/13/45", "coffee"],
             ["1005", "07/03/2014", "  Whole   Milk "], ["1006", "08-03-2014", "BREAD"]]
    rows += rng.sample(rows[:1000], 40)  # repeated member-date-item rows
    rng.shuffle(rows)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Member_number", "Date", "itemDescription"])
        writer.writerows(rows)
    print(f"wrote {len(rows)} synthetic rows to {args.out}")


if __name__ == "__main__":
    main()
