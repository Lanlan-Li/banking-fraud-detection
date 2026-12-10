-- =====================================================
-- TABLE: account_balances
-- =====================================================

-- STEP 1: checking the sanity range of balance_date.
-- expecting all dates to fall inside the data period (2026-05-01 to 2026-10-31).

SELECT MIN(balance_date), MAX(balance_date)
FROM account_balances;
    -- MIN(2026-05-01) and MAX(2026-10-31).

-- STEP 2: checking referential integrity of account_id, which references the ACCOUNT table.
-- any row returned would be an orphan (an account_id with no match in account).
SELECT ab.account_id
FROM account_balances ab
LEFT JOIN account a
    ON ab.account_id = a.account_id
WHERE a.account_id IS NULL;
    -- 0 rows returned (no orphans).