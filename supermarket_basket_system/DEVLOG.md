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

- **Sign-in by emailed code or Google, not passwords** (2026-12-11). No password storage, reset flow or strength rules to get
  wrong. Codes and session tokens are stored only as SHA-256 hashes; codes expire in 10 minutes and lock after 5 wrong tries.
  Rejected: JWTs, because a stored, hashed session can be revoked at once (sign-out, disabling a member of staff) without a
  deny-list. `POST /auth/otp/request` answers 202 for every well-formed email so it cannot reveal who has an account.
- **Roles checked on the server per router** (`require_role`), ordered customer < staff < manager. Staff may add a basket line
  (recording a sale) but not change existing data; that is a manager's job and every write goes to `audit_log`.
- **Account tables survive a CSV re-import.** `reset()` drops only the basket tables. `users.member_id` has no foreign key,
  because `members` is dropped and rebuilt on import.
- **Dataset members get `member<ID>@example.com`** (`user seed-customers`). The domain is reserved (RFC 2606), so a code can
  never reach a real person by accident.

- **Rejected rows are quarantined, not just counted** (`rejected_rows`, rebuilt on each import). A manager fixes a row by
  re-entering typed values (member >= 1, ISO date, item), which go through the normal add-line path. Re-parsing the corrected
  text with the importer was rejected: its day-first fallback would read `2015-03-01` as 3 January.
- **Near-duplicate item names are suggestions only.** On `Supermarket_dataset_PAI.csv` (run 2026-12-11): 0 rejected rows and no
  name pairs at similarity >= 0.85 (difflib ratio, 0.075 s for 167 names). At 0.75-0.85 every match was a different product
  (`bottled beer` / `bottled water`, `curd cheese` / `hard cheese`), so names are never merged automatically; the default
  threshold is 0.85 and a manager confirms each merge.

- **Deals are percentages and are valued in baskets, not money**, because the data has no prices (out of scope in the brief).
  The discount falls as confidence(A->B) rises (people who already buy B need no payment to do so) and rises with lift.
  Rejected: a flat discount on the top pairs by count, which would mostly discount whole milk because it is in everything.
- **Bundle lifts on the real dataset are weak.** On `Supermarket_dataset_PAI.csv` (run 2026-12-11) the top bundle suggestions
  have lift about 1.1-1.2 (e.g. yogurt / sausage, lift 1.109), so the estimated extra sales are modest. The suggestions are a
  starting point for a manager, who publishes each one by hand.
- **Personalised ranking is a hand-set score** (share of the member's baskets with the trigger, + 0.5 x with the target,
  + 0.3 if the graph recommends the target; win-back first for lapsed members). Simple to explain and test; the weights are
  a judgement, not fitted, which is a limitation to discuss.

- **The landing page shows real baskets only to staff and managers.** Before sign-in it cycled through members' real baskets for
  anyone; now visitors and customers see a sign-in prompt instead. Downloads became fetches with the token, because a plain
  link cannot send an `Authorization` header.
- **Session token in `localStorage`, not an HttpOnly cookie.** Simpler and needs no CSRF protection; the cost is that a
  cross-site-scripting bug could read it. Sessions expire after 7 days and can be revoked.
- **Roles in the frontend only choose what to show.** Hiding a tab is not access control; every route checks the role again.

- **Layout zones by size-capped Kruskal + union-find** (`placement.py`). Pairs are ranked by lift with at least 20 shared
  baskets, then joined strongest first unless the zone would pass 6 items. Rejected: DFS connected components above a weight
  threshold (the existing clusters), because they use counts (popularity) rather than lift. Measured on the real dataset: at
  every threshold from 10 to 120 shared baskets DFS finds exactly one cluster, always containing whole milk (97 items at 10,
  29 at 50, 7 at 120), which is no help for placing shelves. On `Supermarket_dataset_PAI.csv` (run 2026-12-11) the defaults give 33 links
  and 11 zones covering 36 of 167 items, in under 1 ms after the graph is built.

- **A new shopper chooses their member number** (claim an unclaimed one, or join as new) instead of being given one silently.
  Rejected: automatic numbering, which could never connect a shopper to their history. The cost: nothing proves ownership,
  so someone could claim another member's history. Limited to one audited choice that a manager can undo.
- **Secrets go in `.env`, loaded by uvicorn's `--env-file`.** No loading code of our own, and tests never pick up real SMTP
  settings by accident.

- **Log in and sign up are separate**, but forgiving: signing up with an existing account just logs in, and a log-in that
  finds no account leaves the emailed code unused so it can be used to sign up. Found while testing: the first version spent
  the code before saying "no account", which would have forced a second email.
- **Demo sign-in behind `BASKET_MOCK_LOGIN=1`**, off by default, so a server someone forgets to configure is not open to
  anyone choosing to be a manager.

- **Every manager feature is also a one-shot CLI command** (`user set/member`, `audit`, `issues`, `fix-row`, `discard-row`,
  `similar-items`, `merge`, `deals ...`, `layout`). The deal-publishing rules moved from the API route into
  `deals.prepare_deal`, so the CLI and the API cannot disagree. The CLI needs no sign-in; its writes are audited as `CLI`.
  Not added to the interactive menu (`ui_cli.py`), which still covers the original brief features only.

- **Demo member picker.** With `BASKET_MOCK_LOGIN=1`, `GET /auth/members` lists the member numbers in the data (prefix search,
  30 at a time) so a demo user picks a real one instead of guessing. It is off otherwise (404), because it lists members to
  anyone who asks; the box then falls back to a plain number field.

- **Every sign-up lands on the member page**, even for an account that already has a number (it can keep or switch it).
  Found when signing up again with a Gmail account that had claimed a number earlier: it went straight in and the page
  never showed. Switching is one transaction, so if the new number is taken the old one is kept.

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
- **Graph and algorithm claims that did not hold** (found in a review on 2026-12-10, fixed on branch `fix/graph-algorithm-claims`):
  - BFS sorted every neighbour list while searching, so it was O(V + E log D), not the O(V + E) documented. Now only the
    results are sorted, after the search.
  - The docstring called the graph sparse; on the module dataset it has 6,260 of 13,861 possible pairs (density 0.45), and a
    2-hop BFS from whole milk reached 159 of 166 items. Related items now follow only above-chance pairs with 10+ shared
    baskets (17 items from whole milk).
  - "Apriori" skipped the join/prune candidate generation. Replaced with the paper's version; it matches brute force on the
    real data (2,880 pairs, 1,299 triples at support 3) but is slower there (0.053 s vs 0.035 s, best of 5).
  - add_basket/remove_basket were only used by tests; CLI edits rebuilt the whole graph. They now update it in place.
    The API still clears its cache, because its graph is shared between threads.
  - Multi-item recommendations averaged pairwise scores. An inverted index (item -> baskets) now gives exact answers.

- **Adding sign-in turned 60 API tests red (401)**, as expected, since they called routes anonymously. The shared test client
  now signs in as a manager; new tests check each role, including that anonymous calls get 401 and staff get 403 on fixes.

- **Deal heap results were unpacked the wrong way round.** `TopKHeap.top_k` returns `(label, score)`, but the first draft of
  `deals.py` read `(score, label)`. Caught when running the engine on the real dataset, before any test was written.
- **A personalised-deal test expected the wrong order.** It assumed the bundle would rank first for member 1; by the scoring
  rule the win-back deal (1.5) beats it (1.25) because member 1 is lapsed. The rule was right; the test was corrected.

- **The first sign-in code never reached the server log, and the activity log went silent** (found 2026-12-11 while signing in
  through the dashboard). The API's cached mailer was created before any request had made the file-backed `ActivityLogger`, and
  creating an `ActivityLogger` with no file puts a do-nothing handler on the shared logger, so every later log line in that
  process was dropped. The console mailer now has its own stderr logger; a regression test fails on the old code and passes now.

- **The top bar overflowed after adding the account controls** (search box pushed 140 px past the edge at 1024 px; the Deals page
  447 px wide on a 375 px phone). Seen in the browser, not by any test. Fixed with a fourth grid column, hiding the email on
  narrow screens, and letting panels and tables shrink.

- **A seventh tab (Layout) pushed the manager's Sign out button 59 px off screen at 1024 px.** Seen in the browser. The top bar
  now moves the tabs to a second row below 1100 px instead of 900 px.

- **`main` broke after PRs #6, #7 and #8 were merged one after another** (found 2026-12-11 when merging `main` into a
  feature branch: the test suite could not even start). Each PR passed on its own; the merges combined them wrongly:
  `structures/__init__.py` lost the `RANKINGS` export that `cli.py` imports; resolving #7's conflicts in `repository.py`
  dropped #8's `basket_item_names`, which every CLI edit calls; and #8's exact `recommend` replaced #6's version, losing its
  `by` ranking option and `excess` column, which the API and CLI still used. Fixed by restoring the export and the method,
  and teaching the exact recommender all four rankings, so neither PR's behaviour is lost. Lesson: after merging several
  PRs that touch the same files, run the suite on `main` itself, not only on each branch.

- **A mistyped address like `#/mez` showed the landing page and kept the bad address**, while `#/me` went to Log in, so two
  typos behaved differently. Found by trying both in the browser. Unknown addresses now redirect to `#/`, replacing the history
  entry so Back does not return to the typo.

- **The Google button was drawn twice in development.** React runs effects twice in development, and each run added a
  button to the same box. The box is now cleared before drawing.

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
