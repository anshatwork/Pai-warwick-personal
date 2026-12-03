# Learning Resources by Learning Objective

The supplied briefs list no formal learning outcomes. These objectives were derived from the main brief.
Video titles and channels were checked; the videos were not watched in full.

Every video link below was checked on 2 December 2026 against YouTube's oEmbed endpoint, which confirms the title and channel. Article links were checked with HTTP requests. Real Python pages block automated checks, so those links are **unverified**.

Work roughly in this order. Each objective lists where it appears in the code.

---

## LO1. Object-oriented programming and modular software design
*Used in:* every class; `app.py` (composition root); `repository.py` (Repository pattern)

| Type | Resource |
|---|---|
| 🎥 Video | Corey Schafer, *Python OOP Tutorial 1: Classes and Instances*: https://www.youtube.com/watch?v=ZDa-Z5JzLYM (the full 6-part series follows) |
| 🎥 Video | Corey Schafer, *Python OOP Tutorial 4: Inheritance – Creating Subclasses*: https://www.youtube.com/watch?v=RSl87lqOXDE |
| 🎥 Video | ArjanCodes, *Uncle Bob's SOLID Principles Made Easy – In Python!*: https://www.youtube.com/watch?v=pTB30aXS77U |
| 🎥 Video | ArjanCodes, *If You're Not Using Python DATA CLASSES Yet, You Should*: https://www.youtube.com/watch?v=vRVVyl9uaZc |
| 📄 Article | Python docs, *Tutorial – Classes*: https://docs.python.org/3/tutorial/classes.html |
| 📄 Article | Real Python, *Object-Oriented Programming in Python*: https://realpython.com/python3-object-oriented-programming/ |
| 📄 Article | Real Python, *SOLID Principles in Python*: https://realpython.com/solid-principles-python/ |
| 📘 Book (free) | Percival & Gregory, *Architecture Patterns with Python*, Ch. 2 Repository: https://www.cosmicpython.com/book/chapter_02_repository.html |

**Check yourself:** Can you explain why `BasketAnalytics` never writes SQL, and why `UserInterface` never touches pandas logic?

---

## LO2. Data loading, cleaning and preparation with pandas
*Used in:* `data_loader.py`, `data_cleaner.py`

| Type | Resource |
|---|---|
| 🎥 Video | Corey Schafer, *Pandas Tutorial Part 1: Getting Started*: https://www.youtube.com/watch?v=ZyhVh-qRZPA |
| 🎥 Video | Corey Schafer, *Pandas Part 8: Grouping and Aggregating*: https://www.youtube.com/watch?v=txMdrV1Ut64 |
| 🎥 Video | Corey Schafer, *Pandas Part 9: Cleaning Data – Casting Datatypes and Missing Values*: https://www.youtube.com/watch?v=KdmPHEnPJPs |
| 🎥 Video | Corey Schafer, *Pandas Part 10: Working with Dates and Time Series Data*: https://www.youtube.com/watch?v=UFuo7EHI8zc |
| 📄 Article | pandas, *10 minutes to pandas*: https://pandas.pydata.org/docs/user_guide/10min.html |
| 📄 Article | pandas, *Working with missing data*: https://pandas.pydata.org/docs/user_guide/missing_data.html |
| 📄 Article | pandas, *Group by: split-apply-combine*: https://pandas.pydata.org/docs/user_guide/groupby.html |
| 📄 Article | pandas, *to_datetime* (the `format`, `dayfirst` and `errors` arguments): https://pandas.pydata.org/docs/reference/api/pandas.to_datetime.html |

**Check yourself:** Why is `21-07-2015` dangerous to parse without `format=`? What does a repeated member-date-item row mean?

---

## LO3. Relational database design, SQL and CRUD
*Used in:* `sql/schema.sql`, `database.py`, `repository.py`

| Type | Resource |
|---|---|
| 🎥 Video | freeCodeCamp, *SQL Tutorial – Full Database Course for Beginners*: https://www.youtube.com/watch?v=HXV3zeQKqGY |
| 🎥 Video | Corey Schafer, *Python SQLite Tutorial: Complete Overview*: https://www.youtube.com/watch?v=pd-0G0MigUA |
| 🎥 Video | Decomplexify, *Learn Database Normalization – 1NF, 2NF, 3NF, 4NF, 5NF*: https://www.youtube.com/watch?v=GFQaEYEc8_8 |
| 🎥 Video | Data with Baraa, *SQL Indexes (Visually Explained)*: https://www.youtube.com/watch?v=BxAj3bl00-o |
| 🎥 Video | Socratica, *SQL Index*: https://www.youtube.com/watch?v=fsG1XaZEa78 |
| 📄 Article | Python docs, *sqlite3* (read "How to use placeholders to bind values"): https://docs.python.org/3/library/sqlite3.html |
| 📄 Article | SQLite, *Foreign Key Support*: https://www.sqlite.org/foreignkeys.html |
| 📄 Interactive | SQLBolt (free interactive SQL lessons): https://sqlbolt.com/ |
| 📄 Interactive | SQLite Tutorial: https://www.sqlitetutorial.net/ |
| 📄 Article | Markus Winand, *Use The Index, Luke!*: https://use-the-index-luke.com/ |

**Check yourself:** Why is `basket_items` a separate table? What breaks if you forget `PRAGMA foreign_keys = ON`? Why `?` placeholders instead of f-strings?

---

## LO4. Data structures and algorithms: graphs, BFS and DFS
*Used in:* `structures/cooccurrence_graph.py`

| Type | Resource |
|---|---|
| 🎥 Video | mycodeschool, *Data structures: Introduction to graphs*: https://www.youtube.com/watch?v=gXgEDyodOJU |
| 🎥 Video | Abdul Bari, *Graph Traversals – BFS & DFS*: https://www.youtube.com/watch?v=pcKY4hjDrxk |
| 🎥 Video | freeCodeCamp, *Graph Algorithms for Technical Interviews – Full Course* (Python-friendly): https://www.youtube.com/watch?v=tWVWeAqZ0WU |
| 🎥 Video | freeCodeCamp (William Fiset), *Algorithms Course – Graph Theory Tutorial*: https://www.youtube.com/watch?v=09_LlHjoEiY |
| 📄 Article | Guido van Rossum, *Python Patterns – Implementing Graphs*: https://www.python.org/doc/essays/graphs/ |
| 📄 Interactive | VisuAlgo, *Graph Traversal (DFS/BFS)* animation: https://visualgo.net/en/dfsbfs |
| 📘 Book | Cormen *et al.*, *Introduction to Algorithms* (4th edn), Ch. 20. |

---

## LO5. Data structures and algorithms: heaps, priority queues and top-k
*Used in:* `structures/top_k_heap.py`

| Type | Resource |
|---|---|
| 🎥 Video | HackerRank, *Data Structures: Heaps*: https://www.youtube.com/watch?v=t0Cq6tVNRBA |
| 📄 Article | Python docs, *heapq*: https://docs.python.org/3/library/heapq.html |
| 📄 Article | Real Python, *The Python heapq Module*: https://realpython.com/python-heapq-module/ |
| 📄 Interactive | VisuAlgo, *Binary Heap*: https://visualgo.net/en/heap |
| 📄 Interactive | USFCA heap visualiser: https://www.cs.usfca.edu/~galles/visualization/Heap.html |

## LO5b (optional, Option C). Trees and binary search trees
| Type | Resource |
|---|---|
| 🎥 Video | HackerRank, *Data Structures: Trees*: https://www.youtube.com/watch?v=oSWTXtMglKE |
| 🎥 Video | mycodeschool, *Data structures: Binary Search Tree*: https://www.youtube.com/watch?v=pYT9F8_LFTM |
| 📄 Interactive | VisuAlgo, *BST*: https://visualgo.net/en/bst |

---

## LO6. Algorithm efficiency and Big-O
*Used in:* every structure's docstring; `AlgorithmService.timings`

| Type | Resource |
|---|---|
| 🎥 Video | CS Dojo, *Introduction to Big O Notation and Time Complexity*: https://www.youtube.com/watch?v=D6xkbGLQesk |
| 📄 Article | Python Wiki, *TimeComplexity* (costs of list, dict and set operations): https://wiki.python.org/moin/TimeComplexity |
| 📄 Article | *Big-O Cheat Sheet*: https://www.bigocheatsheet.com/ |

**Check yourself:** Why does building the graph cost O(Σ b²), and why is that acceptable when baskets average about 2–3 items?

---

## LO7. Market basket analysis and association rules (support, confidence, lift, Apriori)
*Used in:* `structures/frequent_itemsets.py`, graph metrics, `recommend()`

| Type | Resource |
|---|---|
| 🎥 Video | Super Data Science, *Apriori Algorithm – Association Rule Learning*: https://www.youtube.com/watch?v=T3Pd_3QP9J4 |
| 🎥 Video | Varsha's engineering stuff, *Association Rule Mining, Apriori Algorithm, Support, Confidence, Examples*: https://www.youtube.com/watch?v=d9xd1qV64Wo |
| 📄 Article | Wikipedia, *Association rule learning* (good definitions and a worked example): https://en.wikipedia.org/wiki/Association_rule_learning |
| 📄 Paper | Agrawal & Srikant (1994), *Fast Algorithms for Mining Association Rules* (the Apriori paper): https://www.vldb.org/conf/1994/P487.PDF |
| 📘 Book | Tan *et al.*, *Introduction to Data Mining*, Ch. 5. Book site: https://www-users.cse.umn.edu/~kumar001/dmbook/index.php |

---

## LO8. Visualisation (matplotlib, NetworkX, optional Streamlit)
*Used in:* `visualisation.py`

| Type | Resource |
|---|---|
| 🎥 Video | Corey Schafer, *Matplotlib Tutorial Part 1*: https://www.youtube.com/watch?v=UO98lJQ3QGI (the series covers bar charts, histograms and time series) |
| 🎥 Video | freeCodeCamp, *Build 12 Data Science Apps with Python and Streamlit*: https://www.youtube.com/watch?v=JwSS70SZdyM |
| 📄 Article | matplotlib, *Pyplot tutorial*: https://matplotlib.org/stable/tutorials/pyplot.html |
| 📄 Article | NetworkX, *Tutorial*: https://networkx.org/documentation/stable/tutorial.html |
| 📄 Article | Streamlit, *Get started*: https://docs.streamlit.io/get-started |

---

## LO9. Professional practice: logging, configuration, error handling, testing, README and Git
*Used in:* `activity_logger.py`, `config.py`, `ui_cli.py`, `tests/`, `README.md`

| Type | Resource |
|---|---|
| 🎥 Video | Corey Schafer, *Logging Basics*: https://www.youtube.com/watch?v=-ARI4Cz-awo |
| 🎥 Video | Corey Schafer, *Unit Testing with unittest*: https://www.youtube.com/watch?v=6tNS--WetLI |
| 🎥 Video | freeCodeCamp, *Pytest Tutorial – How to Test Python Code*: https://www.youtube.com/watch?v=cHYq1MRoyI0 |
| 🎥 Video | freeCodeCamp, *Git and GitHub for Beginners – Crash Course*: https://www.youtube.com/watch?v=RGOj5yH7evk |
| 📄 Article | Python docs, *Logging HOWTO*: https://docs.python.org/3/howto/logging.html |
| 📄 Article | Python docs, *configparser*: https://docs.python.org/3/library/configparser.html |
| 📄 Article | pytest, *Get started*: https://docs.pytest.org/en/stable/getting-started.html |
| 📄 Article | Real Python, *Getting Started With Testing in Python*: https://realpython.com/python-testing/ |
| 📄 Article | *Make a README*: https://www.makeareadme.com/ |
