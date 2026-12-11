# Query plans for the record filters

Generated 2026-12-10 by `scripts/query_plans.py` on a database loaded from `Supermarket_dataset_PAI.csv`: 14,963 baskets, 38,006 basket lines. Times are the best of 5 runs on one machine.

`SCAN x` = every row of table x is read; `SEARCH x USING INDEX ...` = an index narrows the rows.

## member 1808

Rows: before 10, after 10. Time: before 17.4 ms, after 0.1 ms.

Before (view + function on the column):
```
CO-ROUTINE v_basket_lines
CO-ROUTINE (subquery-3)
SCAN bi
SEARCH i USING INTEGER PRIMARY KEY (rowid=?)
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
SCAN (subquery-3)
SCAN v_basket_lines
USE TEMP B-TREE FOR ORDER BY
```

After (`filter_lines`, WHERE part only):
```
SEARCH t USING COVERING INDEX sqlite_autoindex_transactions_1 (member_id=?)
SEARCH bi USING INDEX sqlite_autoindex_basket_items_1 (transaction_id=?)
```

## item contains 'whole milk'

Rows: before 2,363, after 2,363. Time: before 20.0 ms, after 2.7 ms.

Before (view + function on the column):
```
CO-ROUTINE v_basket_lines
CO-ROUTINE (subquery-3)
SCAN bi
SEARCH i USING INTEGER PRIMARY KEY (rowid=?)
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
SCAN (subquery-3)
SCAN v_basket_lines
USE TEMP B-TREE FOR ORDER BY
```

After (`filter_lines`, WHERE part only):
```
SEARCH bi USING INDEX idx_basket_items_item (item_id=?)
LIST SUBQUERY 1
SCAN items
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
```

## July 2015 (date range)

Rows: before 1,683, after 1,683. Time: before 22.9 ms, after 1.9 ms.

Before (view + function on the column):
```
CO-ROUTINE v_basket_lines
CO-ROUTINE (subquery-3)
SCAN bi
SEARCH i USING INTEGER PRIMARY KEY (rowid=?)
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
SCAN (subquery-3)
SCAN v_basket_lines
USE TEMP B-TREE FOR ORDER BY
```

After (`filter_lines`, WHERE part only):
```
SEARCH t USING INDEX idx_transactions_date (purchase_date>? AND purchase_date<?)
SEARCH bi USING INDEX sqlite_autoindex_basket_items_1 (transaction_id=?)
```

## month 7, any year

Rows: before 3,240, after 3,240. Time: before 29.3 ms, after 3.8 ms.

Before (view + function on the column):
```
CO-ROUTINE v_basket_lines
CO-ROUTINE (subquery-3)
SCAN bi
SEARCH i USING INTEGER PRIMARY KEY (rowid=?)
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
SCAN (subquery-3)
SCAN v_basket_lines
USE TEMP B-TREE FOR ORDER BY
```

After (`filter_lines`, WHERE part only):
```
SEARCH t USING INDEX idx_transactions_month (<expr>=?)
SEARCH bi USING INDEX sqlite_autoindex_basket_items_1 (transaction_id=?)
```

## year 2014

Rows: before 18,025, after 18,025. Time: before 42.2 ms, after 21.5 ms.

Before (view + function on the column):
```
CO-ROUTINE v_basket_lines
CO-ROUTINE (subquery-3)
SCAN bi
SEARCH i USING INTEGER PRIMARY KEY (rowid=?)
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
SCAN (subquery-3)
SCAN v_basket_lines
USE TEMP B-TREE FOR ORDER BY
```

After (`filter_lines`, WHERE part only):
```
SEARCH t USING INDEX idx_transactions_date (purchase_date>? AND purchase_date<?)
SEARCH bi USING INDEX sqlite_autoindex_basket_items_1 (transaction_id=?)
```

## basket size >= 8

Rows: before 949, after 949. Time: before 21.2 ms, after 11.5 ms.

Before (view + function on the column):
```
CO-ROUTINE v_basket_lines
CO-ROUTINE (subquery-3)
SCAN bi
SEARCH i USING INTEGER PRIMARY KEY (rowid=?)
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
USE TEMP B-TREE FOR ORDER BY
SCAN (subquery-3)
SCAN v_basket_lines
USE TEMP B-TREE FOR ORDER BY
```

After (`filter_lines`, WHERE part only):
```
SCAN bi
SEARCH t USING INTEGER PRIMARY KEY (rowid=?)
CORRELATED SCALAR SUBQUERY 1
SEARCH s USING COVERING INDEX sqlite_autoindex_basket_items_1 (transaction_id=?)
```
