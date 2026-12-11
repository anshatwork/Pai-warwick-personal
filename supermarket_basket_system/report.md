# WM9QF-15 Reflective Report: Supermarket Basket Data Management and AI-Ready Analytics System

> **Status: draft skeleton.** Sections are written from the code as it stands. Anything marked **TODO** needs real evidence (numbers from the real dataset, screenshots, test output) before submission. Nothing here is a finding from the real data: `data/sample_groceries.csv` is synthetic.

> **Note on testing the backend.** Before the UI was incorporated, the backend (the FastAPI layer in `api/`) was tested with **Postman**. Each endpoint was called directly and its response checked, so the data, algorithm and API layers were working before any front end depended on them. The UI was added afterwards as a thin client over the same endpoints. **TODO:** add 2-3 Postman screenshots or an exported collection to `evidence/`.

---

## 1. Overview

**Scenario.** A supermarket supplies a CSV with one row per item bought (`Member_number, Date, itemDescription`). There is no basket ID, price, quantity, store or rating, so money-based analysis is out of scope (as the brief says).

**What was built.** A layered Python application that:

1. Loads, validates and cleans the CSV, and **derives a basket** as *same member + same date*.
2. Stores the result in a normalised SQLite database with full CRUD, search and summary queries.
3. Produces descriptive analytics (counts, popularity, activity over time, basket sizes, filters).
4. Builds a hand-written **item co-occurrence graph**, a **bounded top-k heap** and **Apriori** mining to answer "bought together" questions.
5. Exposes everything through a **FastAPI REST backend** (and a CLI menu), with charts, CSV/Excel export, logging and tests.

**Dataset (TODO, fill from the real file).** Rows: `__`; members: `__`; distinct items: `__`; date range: `__`; baskets: `__`.

---

## 2. Requirements

### Functional

| # | Requirement (brief section) | Where it lives |
|---|---|---|
| F1 | Load CSV, check columns (2) | `data_loader.py` |
| F2 | Handle missing values, dates, names, duplicates; build basket IDs (2) | `data_cleaner.py` |
| F3 | SQL storage with PK/FK/indexes and CRUD (3) | `sql/schema.sql`, `database.py`, `repository.py`, `api/routers/edits.py` |
| F4 | Search by member, item, date, date range (3) | `repository.py`, `api/routers/records.py` |
| F5 | Analytics and at least 3 filters (4) | `analytics.py`, `api/routers/analytics.py` |
| F6 | Advanced data structure plus an algorithm on it (5) | `structures/`, `algorithm_service.py`, `api/routers/algorithms.py` |
| F7 | User-facing layer and at least 3 charts (6) | REST API + UI, `ui_cli.py`, `visualisation.py`, `api/routers/charts.py` |
| F8 | At least 3 extensions (7) | Export, logging, validation, config file, tests, CI, README |

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

| # | Extension requirement | Where it lives |
|---|---|---|
| F9 | Tiered sign-in: customer, staff, manager; email one-time code or Google | `basket_system/auth.py`, `mailer.py`, `google_auth.py`, `api/auth.py`, `api/routers/auth.py` |
| F10 | Manager adds and disables staff; every write is audited | `api/routers/users.py`, `audit_log` table |
| F11 | Manager repairs malformed input (rejected rows, duplicate item names) | `data_cleaner.py` (`rejected`), `data_fixes.py`, `api/routers/data_fixes.py` |
| F12 | Deals that benefit shoppers and the store, personalised per member | `deals.py`, `api/routers/deals.py` |
| F13 | Store-layout insights: which items to shelve together | `placement.py`, `api/routers/layout.py`, `frontend/src/pages/Layout.tsx` |

### Non-functional

| Quality | How it is addressed |
|---|---|
| Usability | Interactive API docs at `/docs`; clear 4xx errors (e.g. 409 on rename/date collisions); CLI menu |
| Maintainability | One class per responsibility; SQL kept in one layer; `ruff` lint and CI |
| Efficiency | Heap for top-k (O(n log k)); indexed searches; adjacency map (sparse) |
| Reliability | Foreign keys, `CHECK` constraints, guarded import (`confirm=true`), unit and API tests |
| Scalability | Per-request connections; known limits discussed in section 9 |
| Error handling | Pydantic schemas validate input; typed HTTP errors; activity log |

---

## 3. Design

### Layers

```
 Client (UI / Postman / curl)
          │  HTTP + JSON
 ┌────────▼─────────┐
 │  api/ (FastAPI)  │  routers + Pydantic schemas; no SQL, no algorithms
 └────────┬─────────┘
 ┌────────▼──────────────────────────────────────────────┐
 │ basket_system/                                         │
 │  AlgorithmService ──► structures/ (graph, heap, Apriori)│
 │  BasketAnalytics  ──► BasketRepository ──► DatabaseManager ──► SQLite
 │  DataLoader ► DataCleaner (import)                     │
 │  VisualisationService, ReportExporter, ActivityLogger  │
 └────────────────────────────────────────────────────────┘
```

### Class responsibilities

| Class | One-line responsibility |
|---|---|
| `AppConfig` | Read `config.ini` into a typed object |
| `DataLoader` | Read the CSV and check required columns |
| `DataCleaner` / `CleaningReport` | Clean rows, resolve duplicates, derive baskets, count every change |
| `DatabaseManager` | Open connections, apply schema, bulk insert |
| `BasketRepository` | **All** SQL: search, filter, summary, CRUD |
| `BasketAnalytics` | Descriptive statistics built on the repository |
| `ItemCooccurrenceGraph` | Weighted undirected item graph and graph algorithms |
| `TopKHeap` | Bounded min-heap for every top-k ranking |
| `apriori_frequent_itemsets` | Frequent bundles larger than pairs |
| `AlgorithmService` | Builds the structures from the DB, times queries, returns DataFrames |
| `VisualisationService` | Charts (matplotlib) |
| `ReportExporter` | CSV and Excel export |
| `ActivityLogger` | Standard-library logging |
| `api/` routers | HTTP translation only |

### Design choices and why

| Choice | Reason | Rejected alternative |
|---|---|---|
| **Layered, one class per job** | Each layer can be tested alone, and the UI can be swapped without touching the core | One script or notebook: quick, but untestable and hard to extend |
| **Composition root** (`app.py`, `api/dependencies.py`) | Dependencies are injected, so tests swap in a temporary DB | Global singletons |
| **FastAPI REST backend before the UI** | The backend can be tested on its own (Postman, pytest `TestClient`) and any front end can reuse it | UI calling the classes directly: tighter coupling, nothing to test independently |
| **SQL only in `repository.py`/`database.py`/`sql/`** | One place to audit and to bind parameters with `?` (prevents SQL injection) | SQL scattered through the UI |
| **SQLite** | Zero setup, one file to submit, supports FKs, indexes and window functions | PostgreSQL (better for concurrency; needless for one user) |
| **Standard `sqlite3` rather than an ORM** | Shows the SQL explicitly, which the brief asks to explain | SQLAlchemy |
| **One connection per request** | FastAPI runs sync routes on a thread pool; sharing a connection is unsafe | Single shared connection |
| **`config.ini`** | Paths, duplicate policy and thresholds change without editing code | Hard-coded constants |
| **Pydantic response schemas** | Documented, validated API contract | Returning raw dicts |

### Roles and access (added)

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

- Roles are ordered **customer < staff < manager**. Every route checks the role on the server (`require_role` in `api/auth.py`); the frontend only hides what a role cannot use, which is not security on its own.
- Customers see only their own member number's data (`/me/*`). Staff see the dashboards and can record a sale. Managers can change existing data, reload the CSV, manage staff, publish deals and see layout insights.
- **Sign-in without passwords.** A 6-digit code from `secrets`, stored only as a salted SHA-256 hash, valid 10 minutes, 5 tries; or a Google ID token checked for audience, issuer and expiry. Sessions are random tokens stored hashed, so they can be revoked at once (sign-out, disabling staff). *Rejected:* passwords (storage, resets and strength rules to get right) and JWTs (cannot be revoked without a deny-list).
- **Members to emails.** The data has no emails, so `user seed-customers` gives each member `member<ID>@example.com`, a domain reserved by RFC 2606, so no code can reach a real person by mistake. A manager can replace it with a real address.
- **Log in vs sign up.** Separate pages. Both methods end in one function that reads the role from the stored account, so an emailed code and Google can never give different roles. Logging in with no account is refused without spending the code; signing up with an existing account just logs in. A demo sign-in (any role, or any member number) exists only when `BASKET_MOCK_LOGIN=1`, for demonstrations.
- **Linking.** The verified email is the identity, so an emailed code and Google sign-in reach the same account. Every sign-up continues to a member page: claim an unclaimed member number, join the member directory with a new one, or keep or switch the account's current number. *Limitation:* nothing proves ownership of a number, so a claim could expose someone else's history; it is audited and a manager can unlink it. A real shop would require proof, such as a code on the loyalty card.
- Account, deal and audit tables survive a CSV re-import; basket tables are rebuilt.

---

## 4. Data and Database

### 4.1 Cleaning pipeline

Steps in `DataCleaner.clean` (all counted in `CleaningReport`):

1. Validate columns.
2. Drop rows with missing values.
3. Clean member numbers.
4. Parse dates (`%d-%m-%Y`) to ISO-8601; reject invalid dates.
5. Standardise item names (case, spacing, optional alias map).
6. Resolve repeated `(member, date, item)` rows by the **duplicate policy**.
7. Derive baskets: **same member + same date = one basket**.

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.** Values from `CleaningReport` on an import run on 11 December 2026. "Item names standardised" is not counted by the code yet, so it is left blank.

| Step | Rows affected |
|---|---|
| Rows read | 38,765 |
| Missing values dropped | 0 |
| Invalid member numbers dropped | 0 |
| Invalid dates dropped | 0 |
| Item names standardised | `__` (not counted) |
| Repeated rows found | 759 (aggregated into `quantity`) |
| Rows after cleaning | 38,006 |
| Baskets | 14,963 (3,898 members, 167 items) |

**Rejected rows are now kept, not just counted.** The cleaner returns each dropped row with its CSV line number and reason, and the import stores them in `rejected_rows`. A manager re-enters corrected values as typed fields (member >= 1, ISO date, item name), which go through the same add-line path as any edit. *Rejected alternative:* re-parsing the corrected text with the importer, because its day-first fallback would read `2015-03-01` as 3 January. The real file has **0** rejected rows; the synthetic sample has 6, which is what the Manage page was tested with.

### 4.2 Duplicate policy (must be justified)

Default `aggregate`: keep one row and store the repeat count as `quantity`.

- A repeated `(member, date, item)` row is ambiguous. It could be a data-entry error **or** the same item bought twice (there is no quantity column).
- `aggregate` loses no information, and the basket-as-set algorithms behave identically under either reading.
- `drop` is available in `config.ini` for the data-entry reading.

### 4.3 Assumptions

- Same member + same day = one basket. A member could shop twice in a day; the data cannot tell us.
- Item names are made consistent by normalisation and aliases. Near-duplicates were checked in the real file (added 2026-12-11): at difflib similarity >= 0.85 there are **none**; between 0.75 and 0.85 every match is a different product (`bottled beer` / `bottled water`, `curd cheese` / `hard cheese`). So the Manage page only *suggests* merges and a manager confirms each one; `POST /api/items/merge` then moves every line onto the kept name, adding quantities where a basket holds both.

### 4.4 Schema (`sql/schema.sql`)

```
members(member_id PK)
items(item_id PK, item_name UNIQUE)
transactions(transaction_id PK, member_id FK→members, purchase_date, UNIQUE(member_id, purchase_date))
basket_items(transaction_id FK→transactions, item_id FK→items, quantity, PK(transaction_id, item_id))
```

- Normalised (3NF): each fact is stored once.
- `ON DELETE CASCADE` from members and transactions; `ON DELETE RESTRICT` on items so a used item cannot be deleted.
- `CHECK` constraints on the date format and `quantity > 0`.
- Dates are ISO text, so string order equals date order and range queries work.
- Indexes: `idx_transactions_date` (date and range search) and `idx_basket_items_item` (item search). `UNIQUE(member_id, purchase_date)` already indexes member search.
- View `v_basket_lines` joins everything and adds `basket_size` with a window function.

**TODO:** ER diagram, two or three example SQL queries with real output, and an `EXPLAIN QUERY PLAN` showing index use.

### 4.5 CRUD design

| Operation | Endpoint |
|---|---|
| Create | `POST /api/baskets/items` |
| Read | `GET /api/records`, `GET /api/baskets/{id}` |
| Update | `PATCH /api/baskets/{id}/items/{item}`, `PATCH /api/baskets/{id}` (move date), `PATCH /api/items/{item}` (rename) |
| Delete | `DELETE /api/baskets/{id}/items/{item}`, `DELETE /api/baskets/{id}` |
| Import | `POST /api/import?confirm=true` (guarded because it discards CRUD edits) |

Rename and date-move collisions return **409 Conflict** instead of an unhandled `IntegrityError`.

---

## 5. Data Structures and Algorithms

### 5.1 Main choice: item co-occurrence graph

**Representation.** An adjacency map, `dict[item, dict[neighbour, weight]]`. Nodes are products; the edge weight between two items is the number of baskets containing both. Per-item basket counts are kept so support, confidence and lift need no rescan.

**Why a graph.** The brief's questions are about *relationships between items* ("bought with bread", "often co-purchased", "top bundles", "related products"). A graph answers each directly.

**Why an adjacency map and not a matrix.**

| | Adjacency map (chosen) | Adjacency matrix |
|---|---|---|
| Memory | O(V + E) | O(V²) |
| Edge lookup | O(1) average (hash) | O(1) |
| Neighbours of an item | O(degree) | O(V) |
| Fit | Sparse data: most item pairs are never bought together | Wasteful: mostly zeros |

### 5.2 Supporting structures

- **Bounded min-heap (`TopKHeap`).** Every top-k ranking uses it: O(n log k) time and O(k) memory against O(n log n) for a full sort. The weakest of the current top-k sits at the root and is replaced only when beaten.
- **Apriori.** Finds bundles of 3+ items (the graph stores pairs only). The Apriori property (every subset of a frequent itemset is frequent) prunes candidates level by level.

All three are written by hand with only the standard library (`heapq`, `itertools`, `dict`, `deque`), following the module rule of no ML libraries. NetworkX is used **only** for chart layout.

### 5.3 Algorithms and complexity

V = items, E = edges, deg = neighbours of an item, k = results wanted, N = baskets, b = items in a basket, C = candidate items.

| Brief question | Algorithm | Time |
|---|---|---|
| Most often bought with X? | Scan X's neighbours into a top-k heap | O(deg · log k) |
| Top bundles (pairs) | Push every edge into a heap | O(E log k) |
| Bundles of 3+ | Apriori | per level O(N · C(b′, size)) |
| Are A and B often co-purchased? | Edge-weight lookup plus threshold | O(1) |
| Customers who bought X (and Y) also bought… | Sum confidence across seeds, then heap | O(Σ deg + C log k) |
| Related items | BFS with depth and weight limits | O(V + E) |
| Product clusters | Iterative DFS for connected components above a weight threshold | O(V + E) |
| Hub products | Weighted degree centrality, then heap | O(V + E) |
| **Build the graph** | Add every pair in every basket | O(Σ b²) |

### 5.4 Metrics

- **Support** = baskets with A and B ÷ all baskets.
- **Confidence** (A→B) = baskets with A and B ÷ baskets with A.
- **Lift** = confidence ÷ support(B). Above 1 means bought together more than chance.

Lift matters because a very popular item (e.g. whole milk) co-occurs with everything simply by being popular. High count is not the same as strong association.

### 5.5 Known trade-off

`api/dependencies.py` rebuilds the graph on each request. This keeps it correct after CRUD edits at the cost of O(Σ b²) per call. `ItemCooccurrenceGraph.add_basket/remove_basket` already support incremental updates; wiring them in is a follow-up.

**TODO (evidence):** measured timings (`AlgorithmService.timings`) at 10/25/50/100% of the real data, and a comparison against the SQL self-join (`repo.sql_top_pairs()`).

### 5.6 Deal engine (added): which discounts, how big, for whom

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

All deals are built on the co-occurrence graph from 5.1 and the measures in 5.4 (association rules, Agrawal *et al.* [R24]; Tan *et al.* [R26]). The data has no prices, so a deal is a percentage and its value is estimated in **baskets**, never money.

**Definitions** for "buy A, get B at d% off": N = all baskets, n_A = baskets with A, w_AB = baskets with both (edge weight), confidence(A→B) = w_AB / n_A, lift = confidence / (n_B / N), **reach** = n_A − w_AB (A baskets without B: chances of an extra sale), **estimated extra sales** = reach × confidence.

| Deal type | How candidates are found | Ranked by | Time |
|---|---|---|---|
| Bundle | Every graph edge with >= 10 shared baskets, both directions, lift >= 1.1 | estimated extra sales, bounded heap | O(E log k) |
| Slow mover | Bottom 25% of items by basket count, each paired with its highest-lift partner from the more popular half | estimated extra sales; full discount | O(V log V + E) |
| Win-back | Members whose last basket is > 180 days before the latest date; their most-bought item (one SQL window-function query) | number of lapsed members with that favourite | O(M) after the query |

**Discount size.**

    discount = clamp(round_to_5(25 × (1 − confidence) × min(lift, 2) / 2), 5, 25)

The discount *falls* as confidence rises, because paying people for something they already do costs the store and changes nothing. It *rises* with lift, because a strong link means a nudge is more likely to work. *Rejected:* a flat discount on the top pairs by count, which would mostly discount whole milk, which is in everything.

**Personalised ranking for one member** (`for_member`, O(D log k) over D live deals):

    relevance = share of the member's baskets with the trigger
              + 0.5 × share with the discounted item      (a saving on something they buy)
              + 0.3 if the graph recommends the discounted item from their top 5 items (a new sale for the store)

Lapsed members get their win-back deal first (score 1 + share). A member with no history sees the deals with the widest reach. The weights are a judgement, not fitted to data: see section 9.

### 5.7 Store-layout zones (added): union-find and a size-capped Kruskal

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

Agrawal and Srikant list store layout as an application of association rules [R25, p. 487]. `placement.py` turns the graph into shelf suggestions:

1. **Candidate links**: pairs with at least 20 shared baskets and lift >= 1.1, sorted by **lift**, not count.
2. **Zones**: take links strongest first and join the two items' zones, unless they are already one zone or the joined zone would pass 6 items (about one bay). Zones are tracked with a hand-written **disjoint-set forest** (union by size, path compression) [R36]. Without the cap this is Kruskal's maximum spanning forest; with it, it is single-linkage clustering stopped at a size limit.
3. **Anchors**: the 5 items in the most baskets (bounded heap).

| Step | Time | Space |
|---|---|---|
| Filter edges | O(E) | O(L) |
| Sort L candidate links | O(L log L) | |
| Union-find over L links | O(L · α(V)), α ≤ 4 in practice | O(V) |
| Anchors | O(V log k) | O(k) |

*Rejected alternative:* the existing DFS clusters (connected components above a weight threshold). They use counts, so popularity dominates. Measured on the real data: at every threshold from 10 to 120 shared baskets DFS finds exactly **one** cluster, always containing whole milk (97 items at 10, 29 at 50, 7 at 120), which is no use for placing shelves.

---

## 6. Analytics and AI Relevance

Endpoints: `/summary`, `/items`, `/members/top`, `/activity`, `/basket-sizes`, `/items/search`, `/items/repeat-rate`, with filters on member, item, date range, basket size, month and year. Charts are served as PNG from `/api/charts/{name}.png`.

**TODO:** at least 3 charts, with 1-2 sentences of real insight each (popularity, monthly activity, basket sizes, co-occurrence network, top pairs by lift).

**AI relevance.** The system turns raw rows into clean, consistent, relational data and a co-occurrence graph, which are the inputs recommenders need. Possible next steps:

- Association-rule recommenders (the confidence and lift already computed). *Started:* the personalised deal ranking in 5.6 is a first, hand-weighted recommender; learning the weights from how members respond to deals is the next step.
- Collaborative filtering on a member × item matrix.
- RFM-style segmentation from dates and counts only.
- Graph embeddings of the item graph.

### 6.1 Deal insights and how a manager uses them (added)

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

**What the engine suggests on the real data** (run 11 December 2026):

| Type | Top suggestion | Evidence |
|---|---|---|
| Bundle | Buy yogurt, get 15% off sausage | 6.7% of yogurt baskets already have sausage; lift 1.109; reach 1,199 baskets; est. 80 extra sausage sales |
| Bundle (reverse) | Buy sausage, get 15% off yogurt | confidence 9.5%; reach 817; est. 78 |
| Slow mover | 25% off snack products when you buy soda | lift 1.907 but confidence 0.3%; reach 1,448; est. 5 |
| Win-back | 25% off bottled water | favourite of 137 members with no basket in the last 180 days of the data |

**Insight.** Links in this dataset are weak: the best bundles have lift of only about 1.1–1.2. Even the strongest associations are only slightly above chance, so deals should be expected to move small numbers, and each one needs checking after it runs. Slow-mover pairs can have high lift on very few baskets, so their estimated extra sales are tiny.

**How a manager reads a suggestion** (also shown on the Deals page):
- *High reach, low confidence* (e.g. yogurt → sausage): many chances to add B, and few people do it yet. The best case for the store.
- *High confidence*: shoppers mostly buy both already, so they save money but the store gains little. The small discount reflects that.
- *Lift near 1*: weak link, so expect a small effect.
- *Win-back reach*: how many lapsed members one offer could bring back.

**Using them for the store:** start with high-reach, low-confidence bundles; shelve the two items of a live bundle near each other (6.2); run a few deals at a time and compare how often B is bought with A before and after, pausing those that change nothing; check margins first, since the data has none.

### 6.2 Layout insights (added)

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

Defaults (>= 20 shared baskets, lift >= 1.1, zones up to 6 items) give **33** candidate links and **11** zones covering **36 of 167** items, computed in under 1 ms once the graph exists. At >= 10 shared baskets: 147 links, 14 zones, 77 items.

| | Items | Mean lift |
|---|---|---|
| Zone 1 | beverages, bottled beer, curd, frozen vegetables, sausage, whipped/sour cream | 1.313 |
| Zone 2 | beef, butter, coffee, frankfurter, margarine, newspapers | 1.267 |
| Zone 3 | citrus fruit, napkins, pastry, specialty chocolate, tropical fruit | 1.401 |
| Zone 4 | brown bread, canned beer, pork, white bread | 1.309 |

Strongest pairs: citrus fruit + specialty chocolate (21 baskets, lift 1.654), beverages + sausage (23, 1.537), napkins + pastry (26, 1.519), curd + sausage (44, 1.447). **Anchors:** whole milk (in 15.8% of baskets), other vegetables (12.2%), rolls/buns (11.0%), soda (9.7%), yogurt (8.6%).

**How a manager would use it:** put a zone's items in one bay or at an aisle end; keep anchors where shoppers must pass other zones to reach them, *or* together for a quick shop. The data cannot say which is better, so trial one change. Some zones mix categories that would never share a shelf (newspapers with butter), which shows the method finds *co-purchase*, not *product type*; a manager would use such a pair for a cross-promotion display rather than a permanent move.

**Limits:** association is not causation (moving a shelf may not change buying); "same member, same day" may merge two trips; no prices, so no effect on takings.

---

## 7. Testing and Debugging

**Testing approach.**

1. **Manual API testing with Postman**, before the UI was built. Every endpoint was exercised against the running backend and its status code and JSON body were checked. **TODO:** record a table of requests and results from your actual runs.
2. **Automated tests (pytest)**: `test_cleaning.py`, `test_structures.py`, `test_repository.py` and `test_api*.py` (admin, charts, edits, exports, insights).
3. **Smoke test** (`scripts/smoke_test.sh`) and **GitHub Actions CI** (lint, unit tests, smoke test).

| Input | Expected | Actual |
|---|---|---|
| **TODO** (e.g. rename an item to an existing name) | 409 Conflict | `__` |
| **TODO** | | |

**TODO:** latest `python -m pytest` output (pass count). **Bugs hit:** list only ones you genuinely met (the git history, e.g. the 409 handling commit, is a good source).

**Added 2026-12-11.** **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

- `python -m pytest -q`: **277 passed** (11 December 2026, on branch `feat/frontend-layout-insights` after merging the repaired `main`), plus `ruff check .`, `npm run build`, `scripts/smoke_test.sh` and `scripts/cli_smoke.sh`.
- Each role was tested: anonymous calls get **401**, a customer calling a staff route gets **403**, staff fixing data get **403**, a disabled account's session stops working at once.
- Hand-worked expected values: the deal and layout tests use tiny baskets whose lift and confidence can be checked on paper (`tests/test_deals.py`, `tests/test_placement.py`).
- Manual browser checks against a scratch copy of the real data: email-code sign-in as manager and as a seeded customer, publishing deals, fixing a rejected row (loaded from the synthetic sample, which has bad rows), the Layout page at 1024 px and 375 px.

**Bugs genuinely met while building these features** (details in `DEVLOG.md`):

| Bug | How found | Fix |
|---|---|---|
| Sign-in codes never appeared, and `activity.log` went silent for the whole process | Signing in through the browser | The console mailer's first logger put a do-nothing handler on the shared logger; it now has its own. A regression test fails on the old code |
| Deal rankings read `TopKHeap.top_k` as `(score, label)`; it returns `(label, score)` | Running the engine on the real data | Fixed the unpacking |
| Two tests had wrong hand-worked expectations (win-back outranks a bundle for a lapsed member; jam + milk is a real link with lift 1.25) | The tests failed; I re-checked by hand | The code was right; the tests were corrected |
| Top bar wider than the screen (account controls; then a seventh tab) | Viewing at 1024 px and 375 px | Fourth grid column; two-row bar below 1100 px |
| A DEVLOG claim about DFS clusters had not been measured | Re-reading before commit | Measured it and replaced the claim with the numbers |

---

## 8. Tools, Libraries and AI Use

| Need | Chosen | Alternative and why not |
|---|---|---|
| Cleaning and tabular work | pandas | Plain `csv`: more code for the same result |
| Database | `sqlite3` | SQLAlchemy: hides the SQL the brief wants explained |
| API | FastAPI + Pydantic | Flask: no built-in validation or docs |
| Charts | matplotlib (+ NetworkX layout) | Plotly: interactive but heavier |
| Testing | pytest, FastAPI `TestClient`, Postman | |
| Quality | ruff, GitHub Actions | |

**AI use (be honest).** The starter scaffold was AI-assisted. **TODO:** describe what AI produced, how you checked it, and what you changed.

> Added 2026-12-11 (AI-drafted): `AI_USE.md` now logs each AI-assisted change by date, tool, task, output used, how it was checked and what changed. The sign-in, roles, data-fix, deal and layout features were built with Claude Code (Claude Opus 5.5). Checks were the test suite, lint, smoke scripts, runs on the real dataset and manual browser use. The AI's own mistakes that the checks caught are in the testing table in section 7. **Write this section yourself:** what you asked for, what you changed, and what you would not trust without checking.

---

## 9. Critical Reflection

- **Pairwise limit.** The graph stores pairs only; bundles of 3+ need Apriori.
- **Build cost.** O(Σ b²) grows quickly for very large baskets.
- **Rebuild per request** is simple and correct but wasteful at scale (incremental update is the fix).
- **SQLite** is a single file with limited write concurrency; PostgreSQL would suit many users.
- **Basket definition.** "Same member + same date" may merge two shopping trips.
- **No prices or quantities**, so no revenue analysis.
- **Scaling paths.** PostgreSQL, Spark FP-Growth, Dask, approximate counting.

> **Added 2026-12-11: AI-drafted notes (Claude Code). Facts and numbers are from runs on `Supermarket_dataset_PAI.csv`; rewrite in your own words before submitting.**

- **Deal weights are hand-set.** The 0.5 and 0.3 in the personal ranking and the 25% maximum discount are judgements. Fitting them needs data on which deals members actually used, which this dataset does not have.
- **Association is not causation.** A high-lift pair shows past co-purchase. It does not prove that a discount or a shelf move will change buying. The honest evaluation is a before/after (or A/B) comparison, which the system cannot do yet.
- **Weak signal in this data.** Among pairs with at least 20 shared baskets the highest lift is 1.654; the top bundles by reach have lift 1.1–1.2. Higher lifts (1.907 for soda + snack products) rest on very few baskets. Expected effects are small.
- **No prices or margins.** Deals are judged in baskets. A real store must check that a discount still makes money.
- **Security trade-offs.** The session token sits in `localStorage` (readable by any script on the page if there were an XSS bug); the code resend limit is per email, not per IP; rate limits are in memory.
- **Layout zones** mix product types (newspapers with butter) because they follow co-purchase only. A real layout also has to respect chilled, frozen and safety constraints the data does not know about.

---

## 10. Conclusion

**TODO** once results are in: restate what was built, the headline findings from the real data, and what you would do next.

---

## Evidence checklist

- [ ] Real dataset loaded, cleaning counts recorded (section 4.1)
- [ ] Postman screenshots or collection in `evidence/`
- [ ] ER diagram and example SQL with output
- [ ] 3+ charts with insights
- [ ] Algorithm outputs and timings table; SQL baseline comparison
- [ ] `pytest` output
- [ ] `AI_USE.md` and `DEVLOG.md`
- [ ] Screenshots: sign-in, customer "My deals", Deals page with suggestions, Layout page zones, Manage > Fix data (added 2026-12-11)
- [ ] Rewrite the AI-drafted notes marked "Added 2026-12-11" in your own words
