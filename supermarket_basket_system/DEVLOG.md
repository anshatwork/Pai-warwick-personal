# Development log

Entries record what was decided or went wrong while building, and why. Written up on
2026-12-05 from the commit and build history, so entries are grouped by topic, not by
the exact day they happened. Review and correct anything that does not match what you remember.

## How the backend is tested (what was actually run)
- `python -m pytest`: unit tests for cleaning, structures and repository, plus API tests that
  call every route through FastAPI's `TestClient` against a small hand-made dataset whose answers can be worked out by hand.
- `scripts/smoke_test.sh`: starts a real `uvicorn` server, imports the CSV and checks status codes of the main routes.
- CLI tests: `tests/test_cli_menu.py` scripts whole menu sessions (typed answers in, printed text out) and
  `tests/test_cli_commands.py` runs every one-shot command through `main(argv)`. `scripts/cli_smoke.sh` runs the real
  commands from a shell and checks exit codes.
- Manual `curl` calls against the running server while building each layer.
- CI (`.github/workflows/ci.yml`) runs ruff, pytest, the smoke test and a gitleaks secret scan on pull requests to `main`.
- A GUI API client such as Postman has **not** been used. Do not claim it in the report.

## Decisions
- **One SQLite connection per request** (`api/dependencies.py`). A shared connection is unsafe because FastAPI runs plain
  `def` routes on a thread pool. Needed `check_same_thread=False` on the connection because the dependency and the route can run on different threads.
- **Routes contain no SQL.** They validate input, call one repository or service method and map exceptions to status codes
  (404 not found, 409 conflict, 422 bad value). Kept to the project rule that SQL lives in `repository.py`.
- **Item filter uses `LIKE '%text%'`**, so `bread` also matches `brown bread`. Good for a search box, wrong if exact product
  results are wanted. Left as is; mention as a limitation.
- **Exports are built in memory** and streamed, not written to `output/exports/`, so a download has no file to clean up.
- **Charts are served as PNG** by the existing matplotlib service. The pyplot interface is not thread-safe and the service saves
  to a fixed file name, so drawing is serialised with a lock. A frontend can ignore the PNGs and draw from the JSON routes instead.
- **Graph cache keyed on SQLite's file change counter** (4 bytes at offset 24 of the database file). Chosen over file modification
  time, which can miss two writes inside one clock tick, and over clearing on API writes only, which would miss edits from the CLI.
  Writes through the API also clear the cache straight away.
  Measured on the synthetic sample: first request about 34 ms (builds the graph), later requests about 2 ms.
- **`/benchmarks` compares every pair count** of the graph with the SQL self-join, not only the top k, so ties at the cut-off
  cannot cause a false mismatch. Timings are best of n runs. They are machine-dependent; quote them with the dataset size.
- **CLI input and output are injected** (`UserInterface(app, input_fn, output)`), so the menu can be tested without a person
  typing. Chosen over patching the built-in `input`, which would tie the tests to how the menu reads keys.
- **One-shot commands next to the menu**, not instead of it. Both call the same `BasketApplication` methods, so neither has its
  own SQL. An unknown item is an error (exit 1), like the API's 404, rather than an empty table.
- **`BASKET_CONFIG` / `BASKET_DATABASE` moved into `basket_system/config.py`** (`AppConfig.load`). They were first written in
  `api/settings.py`, which meant the CLI ignored them; `api/settings.py` now only holds the CORS origins.
- **One error shape** (`{"error": {status, message, fields, request_id}}`) so a frontend needs one handler. Request logs record the path
  only, not the query string, because query strings can contain search text.
- **"Also bought" ranked by shared baskets above chance, not by count** (2026-12-10). On the module dataset every one of the
  top pairs by count has lift < 1 (whole milk + other vegetables: 222 baskets, lift 0.769), so the old list recommended
  popular items rather than associated ones. Of the 2,880 pairs sharing at least 3 baskets, 1,098 have lift > 1.
  Ranking by lift alone was tried and rejected: pairs seen in only 3 baskets reach lift 10-15
  (e.g. seasonal products + soups, 5 baskets, lift 14.7). Excess = observed - expected shared baskets (leverage x N,
  [R36]) needs no threshold and puts brandy (+7.0, lift 2.17) first for whole milk. Top pairs keep count as their default,
  because "most common bundles" is a different question. The network chart and dashboard use excess.

## Problems found
- **Renaming an item to an existing name raised `sqlite3.IntegrityError`** (found while writing the edit routes). Same for moving a basket onto a
  date where the member already has a basket. Both now raise `RecordConflictError`, which the API returns as 409 and the CLI shows as a message.
- **Graph and SQL pair counts looked different on the real dataset** (`Supermarket_dataset_PAI.csv`), though they matched on the
  sample. The counts were identical for all 6,260 pairs; the SQL self-join named each pair in item-ID order (the order items first
  appear in the CSV) while the graph names pairs alphabetically, so the comparison keys did not line up. On the sample the two orders
  happened to coincide, which is why the tests missed it. Fixed by naming pairs with `MIN`/`MAX` in the SQL, with a test that inserts
  items out of alphabetical order.
- **Lint run found 29 problems** in code that already passed its tests. Real ones: `zip()` without `strict=`, several statements per line in the
  filter builder. Rules for FastAPI's `Query()`/`Depends()` defaults were relaxed deliberately (documented in `ruff.toml`).
- **Wrong assumption while testing the cache:** expected a freshly created empty database to have no change counter, so not to be cached.
  Creating the tables already writes to the file, so it is cached. The test was rewritten to check the real risk (an empty cached graph must be replaced after an import).

- **A menu test passed with the bug it was meant to catch.** Deleting the line that rebuilds the graph after a CRUD edit did not
  fail the "add item" test, because the test never built the graph before the edit, so there was nothing stale. Found by removing
  lines on purpose to see whether tests fail; the test now queries the graph first.

## Known limitations (not fixed)
- Re-importing the CSV rebuilds the tables and discards all edits.
- `analytics.repeat_purchase_rate` still contains SQL outside the repository.
- The cache timings above come from `data/sample_groceries.csv`, which is synthetic. The real dataset (`data/Supermarket_dataset_PAI.csv`)
  has been profiled and timed, but its results are not written up yet.

## SQL and CRUD fixes (2026-12-10, branch `fix/sql-crud-and-indexes`)
- **CRUD read '01-02-2015' as 2 January.** `pd.to_datetime` is month-first, the CSV is day-first. CRUD now accepts only
  `YYYY-MM-DD` (the CLI and API already sent that) and rejects anything else instead of guessing.
- **Member numbers <= 0 were accepted by `add_basket_item`** though the cleaner drops them. Refused in the repository and by
  a CHECK constraint.
- **Deleting a member's only basket left the member behind**, so `unique_members` grew after a delete. Two AFTER DELETE
  triggers now remove an emptied basket and a member with no baskets.
- **No filter used an index.** `EXPLAIN QUERY PLAN` showed `SCAN bi` (all 38,006 lines) for every filter, because the view's
  window function runs before the WHERE and month/year wrapped the column in `strftime()`. Filters now query the tables
  directly; month has an expression index. Plans and timings are in `evidence/query_plans.md`
  (`scripts/query_plans.py`); e.g. member 17.4 ms -> 0.1 ms on the module dataset. Basket-size-only filters still scan.
- **`members` has one column on purpose**: the dataset has no member attributes and derived ones would break 3NF, so
  `v_member_profile` computes them.
