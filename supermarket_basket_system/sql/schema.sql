-- Relational schema for the Supermarket Basket system (SQLite dialect).
--
-- Design notes (see ASSIGNMENT_GUIDE.md, section "Database design"):
--   * Normalised to 3NF: each fact is stored once [R9][R10].
--   * A "transaction" (basket) = one member shopping on one date, enforced by
--     UNIQUE(member_id, purchase_date).
--   * Foreign keys need `PRAGMA foreign_keys = ON` per connection in SQLite [R8].
--   * Dates are stored as ISO-8601 text ('YYYY-MM-DD') so string order equals
--     date order and SQLite's date functions work on them [R7].

CREATE TABLE IF NOT EXISTS members (
    member_id      INTEGER PRIMARY KEY CHECK (member_id > 0)
);

CREATE TABLE IF NOT EXISTS items (
    item_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name      TEXT    NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id      INTEGER NOT NULL
                   REFERENCES members(member_id) ON DELETE CASCADE,
    purchase_date  TEXT    NOT NULL CHECK (purchase_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    UNIQUE (member_id, purchase_date)
);

CREATE TABLE IF NOT EXISTS basket_items (
    transaction_id INTEGER NOT NULL
                   REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    item_id        INTEGER NOT NULL
                   REFERENCES items(item_id) ON DELETE RESTRICT,
    quantity       INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    PRIMARY KEY (transaction_id, item_id)
);

-- Indexes for the searches the brief asks for (member, date, item) [R11].
-- UNIQUE(member_id, purchase_date) already gives an index that starts with
-- member_id, so member searches are covered; date and item need their own.
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(purchase_date);
CREATE INDEX IF NOT EXISTS idx_basket_items_item ON basket_items(item_id);

-- Convenience view: one row per item in a basket, with the basket size.
-- Uses a window function (SQLite >= 3.25) [R7].
CREATE VIEW IF NOT EXISTS v_basket_lines AS
SELECT  t.transaction_id,
        t.member_id,
        t.purchase_date,
        i.item_name,
        bi.quantity,
        COUNT(*) OVER (PARTITION BY t.transaction_id) AS basket_size
FROM basket_items bi
JOIN transactions t ON t.transaction_id = bi.transaction_id
JOIN items        i ON i.item_id        = bi.item_id;
