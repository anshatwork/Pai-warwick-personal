# WM9QF-15 Programming for AI: Individual Assessment Guide

## 1. What the two documents are

| File | What it is | How to treat it |
|---|---|---|
| **PAI WM9QF-15 Individual Assessment Scenario.docx** | The full brief: build a *Supermarket Basket Data Management and AI-Ready Analytics System*, plus a 10-section reflective report | **This is the main assignment.** |
| **PAI Individual Assessment Scenario.docx** ("Task 2") | A shorter brief (its date is not stated) that covers only the data-structure and algorithm part, built around an item co-occurrence graph | Treat it as extra guidance for Section 5 of the main brief. Its important rule: *"only use the data structures and algorithms that you learnt during this module… not external machine learning libraries."* |

⚠️ **Ask your module tutor which document is current.** If both apply, the Task 2 rule means you should **write your own graph, heap and Apriori code** rather than call `mlxtend` or NetworkX algorithms. This starter code does exactly that, and uses NetworkX only to *lay out* the chart.

## 2. The assignment in plain English

You are the developer for a supermarket. They give you a CSV with **one row per item bought**:

```
Member_number,Date,itemDescription
1808,21-07-2015,tropical fruit
2552,05-01-2015,whole milk
```

There is **no basket or transaction column**. You must create one: *same member + same date = one basket*. There is also **no price, revenue, store, gender or rating**, so any analysis of money is out of scope. The brief says this explicitly.

You have to build a **complete, well-engineered Python application** that does seven things:

1. **Is properly designed with OOP.** Small classes, each with one job (loader, cleaner, DB manager, repository, analytics, algorithms, charts, exporter, logger, UI).
2. **Loads and cleans the data.** Check the columns, handle missing values, find duplicates, fix inconsistent item names, parse dates, build basket IDs, and **justify your duplicate policy**.
3. **Stores the data in SQL with full CRUD.** Normalised tables with primary keys, foreign keys and indexes, plus search by member, item, date and date range, plus summary queries.
4. **Produces analytics.** Counts; most and least popular items; most active members; daily and monthly activity; basket sizes; common combinations; "customers who bought X also bought Y"; **at least 3 filters**.
5. **Implements at least one advanced data structure and an algorithm that runs on it.** Choose a graph, heap or tree, then justify it, explain it and give its Big-O.
6. **Has a user-facing layer and at least 3 charts.** CLI, notebook, GUI or Streamlit.
7. **Has at least 3 extension features.** CSV/Excel export, logging, input validation, CRUD, config file, unit tests, README.

You then submit code, a DB file or schema, the cleaned data, screenshots, example SQL and outputs, charts, evidence of the algorithm, a README, and a **reflective report** (10 sections; see §7).

## 3. What the marker is probably looking for

*My interpretation of the brief. No marking rubric was supplied.*

- **Justification over features.** Each section asks you to *explain why*: why this data structure, why this duplicate policy, why these indexes. A smaller system that is well justified beats a large one you cannot explain.
- **Evidence.** Screenshots, test output, timing numbers and example queries. Plan to capture these as you build.
- **"AI-ready".** Clean, consistent, well-structured data that a future ML system could use (recommenders, segmentation). Mention this link in your analytics section.
- **Critical reflection.** What went wrong, what does not scale, and what you would change.
- **Honest AI use.** Section 8 explicitly asks how you used AI tools and how you checked their output.

## 4. Ideas explored (with recommendations)

### 4.1 Data structure options

| Option | Idea | Strengths | Weaknesses | Verdict |
|---|---|---|---|---|
| **A. Co-occurrence graph** (adjacency map `dict[item, dict[item, count]]`) | Nodes are items; edge weight is the number of baskets containing both | Answers every question in the brief directly: also-bought, top pairs, often-co-purchased in O(1), BFS for "related" items, DFS for clusters, hub items. Easy to draw. Easy to update. | Build cost is O(Σb²). Only pairs are stored, not full itemsets. | ✅ **Primary choice** |
| **B. Heap / priority queue** | Bounded min-heap for top-k | O(n log k) vs O(n log n) sorting; small and easy to explain | On its own it is "just ranking" and less interesting | ✅ **Use alongside A** for every top-k query |
| **C. Tree (BST / AVL) keyed by date** | Range queries such as "baskets between two dates" | Shows trees and range search | SQL already does this with an index (B-tree); hard to justify beyond showing you can | ➖ Optional extra, or a comparison point in the report |
| Trie of item names | Prefix search / autocomplete | Fun for a UI | Not about basket behaviour | ❌ Skip |
| Adjacency matrix | V×V counts | Simple | O(V²) memory; most cells are 0 | Discuss as the rejected alternative |

**Recommended story for the report:** "I modelled baskets as a weighted undirected graph (adjacency map) because the questions are relational. I used a bounded heap for every top-k ranking. I used Apriori-style frequent-itemset mining for bundles larger than pairs. I compared the graph against a pure-SQL self-join to show the trade-off."

### 4.2 Algorithm ideas (all implemented in the starter code)

| Brief question | Algorithm | Complexity |
|---|---|---|
| "Most frequently bought with bread?" | Scan bread's neighbours and push them into a top-k heap | O(deg · log k) |
| "Top three product bundles?" | Push every edge through a heap (pairs); Apriori (triples) | O(E log k); Apriori is per-level |
| "Are two items often co-purchased?" | Dict lookup of the edge weight, plus a lift threshold | O(1) |
| "Customers who bought X (and Y) also bought…" | Sum confidences across seeds, then heap | O(Σ deg + C log k) |
| "Related items" | BFS with an edge-weight threshold and a depth limit | O(V + E) |
| "Product clusters" | Iterative DFS for connected components above a weight threshold | O(V + E) |
| "Hub products" | Weighted degree centrality, then heap | O(V + E) |

**Metrics to explain:** *support*, *confidence* and *lift* ([R24], [R26]). Lift above 1 means the items are bought together more than chance. This matters because "whole milk" pairs with everything simply because it is popular. That is a good insight to discuss: high count is not the same as a strong association.

### 4.3 Duplicate-row policy (you must justify this)

Repeated member-date-item rows may exist; count them in your file. Two readings are possible:
- **Data-entry duplicates:** drop them.
- **The same item bought twice** (there is no quantity column): keep a count.

The starter code's default is `aggregate`: keep one row and store `quantity = repeats`. No information is lost, and the basket-as-set algorithms give the same result either way. It is switchable in `config.ini`. **Report the count you found and your reasoning.**

### 4.4 Other ideas to stand out (pick one or two at most)

- **Streamlit dashboard** on top of `BasketApplication`. It needs no changes to the core classes, which demonstrates your layered design.
- **Benchmark section:** time graph build and queries at 10%, 25%, 50% and 100% of the data and plot time against size to compare with the Big-O. `AlgorithmService.timings` already records times.
- **SQL vs graph comparison:** `repo.sql_top_pairs()` gives the same answer as `graph.top_pairs()`. Discuss repeated query cost against one-off build cost.
- **Incremental updates:** `graph.remove_basket` and `add_basket` could keep the graph in sync after CRUD changes. The UI currently rebuilds it instead, so wiring this up is a good task.
- **Seasonality:** compare monthly top items, for example in December against July.
- **Repeat purchase rate** per item (already in `analytics.py`) as a "loyalty" signal.
- **Future AI (report Section 6):** association-rule recommenders, collaborative filtering on member × item matrices, RFM-style segmentation using only dates and counts, and graph embeddings.

## 5. How the starter code maps to the brief

| Brief requirement | Where it lives |
|---|---|
| §1 OOP and modular design | `basket_system/` (one class per responsibility); `app.py` composition root |
| §2 Load, validate, clean, basket ID, duplicates | `data_loader.py`, `data_cleaner.py` (`CleaningReport`) |
| §3 Schema, PK/FK, indexes, CRUD, search, summaries | `sql/schema.sql`, `database.py`, `repository.py` |
| §4 Analytics and ≥3 filters | `analytics.py`; `repository.filter_lines` (member, item, date range, basket size, month, year) |
| §5 Advanced data structure and algorithm | `structures/cooccurrence_graph.py`, `top_k_heap.py`, `frequent_itemsets.py`, `algorithm_service.py` |
| §6 UI and ≥3 charts | `ui_cli.py` (menu); `visualisation.py` (5 charts) |
| §7 Extensions (≥3) | CSV and Excel export, activity log, input validation, CRUD, `config.ini`, 21 pytest tests, README (7 of 8) |

## 6. Step-by-step plan

| Phase | Tasks | Output / evidence to capture |
|---|---|---|
| **0. Setup** | Confirm with your tutor which brief is current and whether this dataset is the one provided. Download the CSV into `data/`. Create a venv and install requirements. Start a Git repo. | Git history (good evidence of process) |
| **1. Learn and understand the code** | Work through LEARNING_RESOURCES.md LO1–LO3. Read each module and run `pytest`. | Notes for the report |
| **2. Data and DB** | Point `config.ini` at the real CSV and run option 1. Record the cleaning report numbers. Inspect inconsistent names (e.g. check the item list for near-duplicates) and add aliases if needed. | Screenshot of the cleaning report; DB file; example SQL plus outputs |
| **3. Analytics** | Run every report and look at the results. Write 1–2 sentences of insight for each. | Tables and screenshots |
| **4. Algorithms** | Study LO4–LO7. Run every algorithm option. Time it. Compare with the SQL self-join. Try different thresholds. | Algorithm outputs, timings table, Big-O table |
| **5. Visuals** | Generate the charts. Make the network focus on an interesting item. | 3–5 PNGs |
| **6. Make it yours** | Rename, restructure and extend at least one feature in your own direction (for example Streamlit, a BST, benchmarks or seasonality). Add tests for what you add. | Code you can fully explain in a viva |
| **7. Report** | Write the 10 sections (see §7). Include a class diagram. | Report |
| **8. Package** | README, `requirements.txt`, schema, cleaned export, screenshots folder. Do a final clean-clone test run. | Submission zip |

## 7. Reflective report outline (follows the brief's 10 sections)

1. **Overview:** scenario, dataset (rows, members, items, date range), and the features you built.
2. **Requirements:** a table of functional requirements and one of non-functional requirements (usability, maintainability, efficiency, reliability, scalability, error handling).
3. **Design:** class diagram (draw.io or Mermaid), one line of responsibility per class, how the classes interact, and why this design helps testing and extension.
4. **Data and DB:** each cleaning step with its counts; the duplicate policy; any assumptions (for example "same member, same day = one basket", though a member could shop twice in a day); an ER diagram; key SQL queries; the CRUD design.
5. **DSA:** the graph representation, why an adjacency map rather than a matrix, the algorithms, a Big-O table, measured timings, and the SQL baseline comparison.
6. **Analytics and AI relevance:** insights drawn from the charts, why lift matters more than raw counts, and future AI uses.
7. **Testing and debugging:** a test table (input, expected result, actual result); real bugs you hit. Use bugs you encountered yourself.
8. **Tools, libraries and AI:** pandas vs plain csv, sqlite3 vs SQLAlchemy, matplotlib vs Plotly, and **an honest account of AI use** (see the REFERENCES.md statement).
9. **Critical reflection:** the limits of pairwise recommendations, the build cost for very large baskets, single-file SQLite under concurrency, and scaling paths (PostgreSQL, Spark FP-Growth, Dask, approximate counting).
10. **Conclusion.**

## 8. Version-control plan

Use this folder; a fresh project is not needed. Git records work from now on and should not be made to imitate earlier work.

1. Initialise Git and commit the current state as `chore: import AI-assisted starter scaffold`.
2. Add `AI_USE.md` and `DEVLOG.md`, and record what the AI produced.
3. Make each later change yourself: one behaviour, its test, then a commit explaining why.

Genuine next tasks, each worth one or more commits:

| Task | Why |
|---|---|
| Use the real dataset; record cleaning counts | Current results are synthetic |
| Handle rename and date-move collisions | They raise `sqlite3.IntegrityError`, which the menu does not catch |
| Expose month and year filters in the menu | The repository supports them; the UI does not ask |
| Add cleaned-dataset export | It is an expected deliverable |
| Warn before re-import | Import discards CRUD edits |
| Move repeat-purchase SQL to the repository | Keeps the layers consistent |
| Use incremental graph updates after CRUD | Currently a full rebuild |
| Benchmark graph against SQL at several sizes | Evidence for report section 5 |
| Replace one scaffold component with your own design | Shows your understanding; e.g. date BST or Streamlit UI |

Example messages: `fix: report item rename collisions`, `test: cover month and year filters`.
