#!/usr/bin/env bash
# CLI smoke test: run the real one-shot commands from a shell and check their
# exit codes. Run from the project folder. It uses a throwaway database (via
# BASKET_DATABASE), so the database named in config.ini is left untouched;
# charts and exports still go to the folders named in config.ini.
set -euo pipefail

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT
export BASKET_DATABASE="$TMP_DIR/cli_smoke.db"
PY="${PYTHON:-python}"

check() {  # check <expected exit code> <command args...>
  expected="$1"; shift
  set +e
  "$PY" main.py "$@" > "$TMP_DIR/out.txt" 2>&1
  status=$?
  set -e
  if [ "$status" != "$expected" ]; then
    echo "FAIL main.py $* -> exit $status (expected $expected)"; cat "$TMP_DIR/out.txt"; exit 1
  fi
  echo "ok   main.py $* -> exit $status"
}

check 1 summary                                  # empty database is refused
check 0 import
check 0 summary
check 0 records --month 7 --limit 5
check 0 sql "SELECT COUNT(*) AS n FROM basket_items"
check 1 sql "DELETE FROM items"                  # writes are refused
check 0 report top-items -k 5
check 0 pairs -k 3
check 0 itemsets --max-size 2 -k 3
check 0 also-bought "whole milk" -k 3
check 1 also-bought "no such item"
check 0 add 1000 2015-07-01 tea
check 1 delete-basket 1                          # needs --yes
check 2 records --month 13                       # argparse usage error
check 0 export csv
check 0 user add smoke@example.com --role manager
check 0 user set smoke@example.com --role staff
check 0 issues
check 0 similar-items
check 1 merge "whole milk" "yogurt"                # needs --yes
check 0 deals suggest -k 3
check 0 deals publish bundle sausage --trigger yogurt --discount 15
check 0 deals for-member 1000
check 0 layout -k 3
check 0 audit -k 5
echo "CLI smoke test passed"
