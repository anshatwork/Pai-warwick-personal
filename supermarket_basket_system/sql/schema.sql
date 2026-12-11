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
    member_id      INTEGER PRIMARY KEY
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
