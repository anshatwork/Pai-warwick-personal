-- Relational schema for the Supermarket Basket system (SQLite dialect).
--
-- Design notes (see ASSIGNMENT_GUIDE.md, section "Database design"):
--   * Normalised to 3NF: each fact is stored once [R9][R10].
--   * A "transaction" (basket) = one member shopping on one date, enforced by
--     UNIQUE(member_id, purchase_date).
--   * Foreign keys need `PRAGMA foreign_keys = ON` per connection in SQLite [R8].
--   * Dates are stored as ISO-8601 text ('YYYY-MM-DD') so string order equals
--     date order and SQLite's date functions work on them [R7].

-- members has one column because the dataset records nothing about a member
-- except their number. Facts such as first visit or number of baskets can be
-- derived from transactions, so storing them here would duplicate data that
-- could go out of step after an edit (a 3NF violation). They are computed on
-- demand by the v_member_profile view below. The table still earns its place:
-- it is the target of the transactions foreign key, and the natural home for
-- member attributes if the supermarket ever supplies them.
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
-- Month-of-any-year searches: an index on the expression itself. SQLite uses it
-- only when the query repeats the same expression, which _where() does [R11].
CREATE INDEX IF NOT EXISTS idx_transactions_month ON transactions(substr(purchase_date, 6, 2));

-- Clean-up rules kept in the database, so they hold for every delete path
-- (CLI, API or a future tool), not only for code that remembers them [R7]:
--   * a basket whose last item is deleted is deleted too;
--   * a member whose last basket is deleted is deleted too, so the
--     unique_members count only includes members with at least one basket.
-- An AFTER DELETE trigger whose DELETE matches no row does nothing, so the
-- cascade from transactions to basket_items cannot loop.
CREATE TRIGGER IF NOT EXISTS trg_drop_empty_basket
AFTER DELETE ON basket_items
WHEN NOT EXISTS (SELECT 1 FROM basket_items WHERE transaction_id = OLD.transaction_id)
BEGIN
    DELETE FROM transactions WHERE transaction_id = OLD.transaction_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_drop_member_without_baskets
AFTER DELETE ON transactions
WHEN NOT EXISTS (SELECT 1 FROM transactions WHERE member_id = OLD.member_id)
BEGIN
    DELETE FROM members WHERE member_id = OLD.member_id;
END;

-- Derived member facts (see the note on the members table).
CREATE VIEW IF NOT EXISTS v_member_profile AS
SELECT  m.member_id,
        COUNT(DISTINCT t.transaction_id)  AS baskets,
        MIN(t.purchase_date)              AS first_visit,
        MAX(t.purchase_date)              AS last_visit,
        COUNT(bi.item_id)                 AS basket_lines,
        COALESCE(SUM(bi.quantity), 0)     AS units,
        COUNT(DISTINCT bi.item_id)        AS distinct_items
FROM members m
LEFT JOIN transactions t  ON t.member_id       = m.member_id
LEFT JOIN basket_items bi ON bi.transaction_id = t.transaction_id
GROUP BY m.member_id;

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

-- ---------------------------------------------------------------------------
-- Accounts, sign-in, audit and deals (docs/ROLES_LOGIN_DEALS.md).
-- DatabaseManager.reset() drops only the basket tables above, so these tables
-- survive a CSV re-import. users.member_id has no FOREIGN KEY on purpose:
-- members is dropped and rebuilt on import, and a customer's account must not
-- be deleted (or block the import) when that happens.
-- Timestamps are UTC ISO-8601 text written by Python ('YYYY-MM-DDTHH:MM:SS'),
-- so string comparison is time comparison.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    email          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    role           TEXT    NOT NULL CHECK (role IN ('customer', 'staff', 'manager')),
    member_id      INTEGER UNIQUE,
    display_name   TEXT,
    active         INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at     TEXT    NOT NULL,
    created_by     INTEGER REFERENCES users(user_id) ON DELETE SET NULL
);

-- Only a SHA-256 hash of each session token is stored [R7].
CREATE TABLE IF NOT EXISTS sessions (
    token_hash     TEXT    PRIMARY KEY,
    user_id        INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    created_at     TEXT    NOT NULL,
    expires_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- At most one live code per email; a new request replaces the old one.
CREATE TABLE IF NOT EXISTS otp_codes (
    email          TEXT    PRIMARY KEY COLLATE NOCASE,
    salt           TEXT    NOT NULL,
    code_hash      TEXT    NOT NULL,
    sent_at        TEXT    NOT NULL,
    expires_at     TEXT    NOT NULL,
    attempts       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    at             TEXT    NOT NULL,
    user_id        INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    action         TEXT    NOT NULL,
    detail         TEXT    NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_at ON audit_log(at);

-- Rows the cleaner rejected on the last import, kept for a manager to repair
-- (status 'fixed', with the basket it went into) or discard. Rebuilt on every
-- import, like the basket tables, because it describes the current CSV.
CREATE TABLE IF NOT EXISTS rejected_rows (
    row_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    line_no        INTEGER NOT NULL,
    member_raw     TEXT    NOT NULL,
    date_raw       TEXT    NOT NULL,
    item_raw       TEXT    NOT NULL,
    reason         TEXT    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'fixed', 'discarded')),
    transaction_id INTEGER,
    resolved_by    INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    resolved_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_rejected_status ON rejected_rows(status);

-- Deals a manager has published (docs/ROLES_LOGIN_DEALS.md section 4).
-- Kept across imports. Item names are stored as text, not item_id, because
-- items is rebuilt on import; a deal whose item no longer exists is simply
-- not shown.
CREATE TABLE IF NOT EXISTS deals (
    deal_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind            TEXT    NOT NULL CHECK (kind IN ('bundle', 'slow_mover', 'winback')),
    trigger_item    TEXT,
    target_item     TEXT    NOT NULL,
    discount_pct    INTEGER NOT NULL CHECK (discount_pct BETWEEN 1 AND 90),
    title           TEXT    NOT NULL,
    status          TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    est_reach       INTEGER NOT NULL DEFAULT 0,
    est_extra_sales REAL    NOT NULL DEFAULT 0,
    created_by      INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
    created_at      TEXT    NOT NULL
);
-- At most one live (active) copy of the same deal; ended and paused copies may repeat.
CREATE UNIQUE INDEX IF NOT EXISTS idx_deals_one_active
    ON deals(kind, IFNULL(trigger_item, ''), target_item) WHERE status = 'active';
