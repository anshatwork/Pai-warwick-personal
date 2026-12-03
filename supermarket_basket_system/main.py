"""Entry point.

    python main.py                 # interactive menu
    python main.py --demo          # non-interactive: import, analyse, chart, export
    python main.py --csv path.csv  # use a different CSV than config.ini

Command-line flags are parsed with argparse [R33].
"""

from __future__ import annotations

import argparse
from pathlib import Path

from basket_system.app import BasketApplication
from basket_system.config import PROJECT_ROOT, AppConfig
from basket_system.ui_cli import UserInterface


def run_demo(app: BasketApplication, csv: Path | None) -> None:
    """Runs every feature once; handy for screenshots and report evidence."""
    report = app.import_csv(csv)
    print("Cleaning report:", report.as_dict())
    print("\nOverview\n", app.analytics.overview().to_string(index=False))
    cfg = app.config
    print("\nTop pairs (graph + heap)\n", app.algorithms.top_pairs(3, cfg.min_pair_support).to_string(index=False))
    top_item = app.analytics.most_frequent_items(1)["item_name"].iloc[0]
    print(f"\nAlso bought with '{top_item}'\n", app.algorithms.also_bought(top_item, 5).to_string(index=False))
    print("\nFrequent itemsets (Apriori)\n",
          app.algorithms.frequent_itemsets(cfg.min_itemset_support, cfg.max_itemset_size, 5).to_string(index=False))
    print("\nTimings (s):", {k: round(v, 4) for k, v in app.algorithms.timings.items()})
    for path in app.generate_all_charts():
        print("chart:", path)
    print("excel:", app.exporter.to_excel(app.full_report(), "basket_report"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Supermarket Basket Analytics System")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config.ini")
    parser.add_argument("--csv", type=Path, help="override the CSV path from config.ini")
    parser.add_argument("--demo", action="store_true", help="run the full pipeline without the menu")
    args = parser.parse_args()

    app = BasketApplication(AppConfig.from_file(args.config))
    try:
        if args.demo:
            run_demo(app, args.csv)
        else:
            if args.csv:
                app.import_csv(args.csv)
            UserInterface(app).run()
    finally:
        app.close()


if __name__ == "__main__":
    main()
