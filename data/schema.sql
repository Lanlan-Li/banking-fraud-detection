-- =====================================================================
-- Banking Transactions Database Schema (SQLite)
--
-- Data window: 2026-05-01 to 2026-10-31 (6 months)
-- =====================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE location (
    location_id   INTEGER PRIMARY KEY,
    postal_code   TEXT UNIQUE,           -- Canadian FSA; NULL for city-level rows
    city          TEXT,                  -- NULL only for the 'Unknown' row
    province      TEXT,                  -- Canadian rows only
    country       TEXT NOT NULL,
    latitude      REAL,
    longitude     REAL
);

CREATE TABLE account_category (
    account_category_id    INTEGER PRIMARY KEY,
    account_category_name  TEXT NOT NULL      -- Chequing, Savings
);

CREATE TABLE transaction_category (
    transaction_category_id    INTEGER PRIMARY KEY,
    transaction_category_name  TEXT NOT NULL
);

CREATE TABLE vendor (
    vendor_id         INTEGER PRIMARY KEY,
    vendor_name       TEXT NOT NULL,
    vendor_category   TEXT,
    vendor_type       TEXT NOT NULL CHECK (vendor_type IN ('Physical', 'Online')),
    location_id       INTEGER NOT NULL,
    acquiring_bank    TEXT,
    FOREIGN KEY (location_id) REFERENCES location(location_id)
);

CREATE TABLE branch (
    branch_number       INTEGER PRIMARY KEY,
    branch_name         TEXT NOT NULL,
    branch_size         TEXT,            -- Small / Medium / Large
    branch_description  TEXT,
    branch_type         TEXT,            -- Full Service / ATM Only / Commercial
    location_id         INTEGER,
    FOREIGN KEY (location_id) REFERENCES location(location_id)
);

CREATE TABLE customer (
    customer_id              INTEGER PRIMARY KEY,
    customer_first_name      TEXT NOT NULL,
    customer_last_name       TEXT NOT NULL,
    date_of_birth            TEXT NOT NULL,
    gender                   TEXT,
    citizenship              TEXT NOT NULL,
    location_id              INTEGER,
    street_address           TEXT,
    branch_number            INTEGER,
    id_document_type         TEXT,
    occupation_status        TEXT,
    immigration_status       TEXT,
    account_opening_channel  TEXT,            -- Online / In Person
    FOREIGN KEY (location_id) REFERENCES location(location_id),
    FOREIGN KEY (branch_number) REFERENCES branch(branch_number)
);

CREATE TABLE account (
    account_id             INTEGER PRIMARY KEY,
    account_number         TEXT UNIQUE NOT NULL,
    account_category_id    INTEGER NOT NULL,
    customer_id            INTEGER NOT NULL,
    branch_number          INTEGER,
    date_opened            TEXT,
    account_status         TEXT DEFAULT 'Active',   -- Active / Dormant / Frozen
    FOREIGN KEY (account_category_id) REFERENCES account_category(account_category_id),
    FOREIGN KEY (customer_id) REFERENCES customer(customer_id),
    FOREIGN KEY (branch_number) REFERENCES branch(branch_number)
);

-- A debit card draws on its linked account. A credit card's account_id is
-- the Chequing account that pays its bill.
CREATE TABLE card (
    card_id             INTEGER PRIMARY KEY,
    customer_id         INTEGER NOT NULL,
    account_id          INTEGER NOT NULL,
    card_type           TEXT NOT NULL CHECK (card_type IN ('Debit', 'Credit')),
    card_number_masked  TEXT NOT NULL,
    credit_limit        NUMERIC,             -- NULL for debit cards
    issue_date          TEXT NOT NULL,
    expiration_date     TEXT NOT NULL,
    card_status         TEXT DEFAULT 'Active',   -- Active / Blocked
    FOREIGN KEY (customer_id) REFERENCES customer(customer_id),
    FOREIGN KEY (account_id) REFERENCES account(account_id)
);

--   amount         : positive = money in, negative = money out, CAD
--   balance_after  : credit card purchase -> available credit on that card
--                    every other row      -> balance of account_id
--   paid_card_id   : credit card being paid (Bill Payment rows only)
CREATE TABLE customer_transactions (
    transaction_id           INTEGER PRIMARY KEY,
    account_id               INTEGER NOT NULL,
    customer_id              INTEGER NOT NULL,
    card_id                  INTEGER,
    vendor_id                INTEGER,
    transaction_category_id  INTEGER NOT NULL,
    branch_number            INTEGER,
    transaction_date         TEXT NOT NULL,
    transaction_time         TEXT NOT NULL,
    transaction_country      TEXT NOT NULL,
    transaction_city         TEXT,
    amount                   NUMERIC NOT NULL,
    balance_after            NUMERIC NOT NULL,
    paid_card_id             INTEGER,
    FOREIGN KEY (account_id) REFERENCES account(account_id),
    FOREIGN KEY (customer_id) REFERENCES customer(customer_id),
    FOREIGN KEY (card_id) REFERENCES card(card_id),
    FOREIGN KEY (paid_card_id) REFERENCES card(card_id),
    FOREIGN KEY (vendor_id) REFERENCES vendor(vendor_id),
    FOREIGN KEY (transaction_category_id) REFERENCES transaction_category(transaction_category_id),
    FOREIGN KEY (branch_number) REFERENCES branch(branch_number)
);

-- Month-end snapshots of ACCOUNT balances (credit cards not included).
CREATE TABLE account_balances (
    account_id      INTEGER NOT NULL,
    balance_date    TEXT NOT NULL,
    ending_balance  NUMERIC NOT NULL,
    PRIMARY KEY (account_id, balance_date),
    FOREIGN KEY (account_id) REFERENCES account(account_id)
);

CREATE TABLE fraud_transaction (
    fraud_id        INTEGER PRIMARY KEY,
    transaction_id  INTEGER NOT NULL UNIQUE,
    risk_score      INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    flag_date       TEXT NOT NULL,
    FOREIGN KEY (transaction_id) REFERENCES customer_transactions(transaction_id)
);

CREATE INDEX idx_txn_account ON customer_transactions(account_id);
CREATE INDEX idx_txn_customer ON customer_transactions(customer_id);
CREATE INDEX idx_txn_card ON customer_transactions(card_id);
CREATE INDEX idx_txn_date ON customer_transactions(transaction_date);
CREATE INDEX idx_txn_vendor ON customer_transactions(vendor_id);
CREATE INDEX idx_txn_country ON customer_transactions(transaction_country);
CREATE INDEX idx_balances_account ON account_balances(account_id);
CREATE INDEX idx_card_account ON card(account_id);
CREATE INDEX idx_vendor_location ON vendor(location_id);
