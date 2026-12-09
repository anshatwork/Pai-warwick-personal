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

**TODO: fill from the real data's cleaning report.**

| Step | Rows affected |
|---|---|
| Rows read | `__` |
| Missing values dropped | `__` |
| Invalid dates dropped | `__` |
| Item names standardised | `__` |
| Repeated rows found | `__` |
| Rows after cleaning | `__` |

### 4.2 Duplicate policy (must be justified)

Default `aggregate`: keep one row and store the repeat count as `quantity`.

- A repeated `(member, date, item)` row is ambiguous. It could be a data-entry error **or** the same item bought twice (there is no quantity column).
- `aggregate` loses no information, and the basket-as-set algorithms behave identically under either reading.
- `drop` is available in `config.ini` for the data-entry reading.

### 4.3 Assumptions

- Same member + same day = one basket. A member could shop twice in a day; the data cannot tell us.
- Item names are made consistent by normalisation and aliases; near-duplicates should be checked in the real file. **TODO.**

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

---

## 6. Analytics and AI Relevance

Endpoints: `/summary`, `/items`, `/members/top`, `/activity`, `/basket-sizes`, `/items/search`, `/items/repeat-rate`, with filters on member, item, date range, basket size, month and year. Charts are served as PNG from `/api/charts/{name}.png`.

**TODO:** at least 3 charts, with 1-2 sentences of real insight each (popularity, monthly activity, basket sizes, co-occurrence network, top pairs by lift).

**AI relevance.** The system turns raw rows into clean, consistent, relational data and a co-occurrence graph, which are the inputs recommenders need. Possible next steps:

- Association-rule recommenders (the confidence and lift already computed).
- Collaborative filtering on a member × item matrix.
- RFM-style segmentation from dates and counts only.
- Graph embeddings of the item graph.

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

**AI use (be honest).** The starter scaffold was AI-assisted. **TODO:** describe what AI produced, how you checked it, and what you changed. See `AI_USE.md` once created.

---

## 9. Critical Reflection

- **Pairwise limit.** The graph stores pairs only; bundles of 3+ need Apriori.
- **Build cost.** O(Σ b²) grows quickly for very large baskets.
- **Rebuild per request** is simple and correct but wasteful at scale (incremental update is the fix).
- **SQLite** is a single file with limited write concurrency; PostgreSQL would suit many users.
- **Basket definition.** "Same member + same date" may merge two shopping trips.
- **No prices or quantities**, so no revenue analysis.
- **Scaling paths.** PostgreSQL, Spark FP-Growth, Dask, approximate counting.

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
