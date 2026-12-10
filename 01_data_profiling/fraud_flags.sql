-- =====================================================
-- TABLE: fraud_transaction
-- =====================================================

-- STEP 1: checking sanity range of risk_score and flag_date.
SELECT MIN(risk_score), MAX(risk_score)
FROM fraud_transaction;
    -- MIN(risk_score) is 25, MAX(risk_score) is 99

SELECT MIN(flag_date), MAX(flag_date)
FROM fraud_transaction;
    -- flag_date is inside the data window, between 2026-05-02 and 2026-10-30.

-- STEP 2: checking referential integrity.
-- transaction_id references transaction_id in the customer_transactions table.
-- any row returned would be an orphan.
SELECT ft.fraud_id, ft.transaction_id
FROM fraud_transaction ft
LEFT JOIN customer_transactions ct
    ON ft.transaction_id = ct.transaction_id
WHERE ct.transaction_id IS NULL;
    -- 0 rows returned, so every transaction_id in fraud_transaction matches a transaction_id in customer_transactions.

-- STEP 3: checking if one transaction has multiple fraud rows
SELECT transaction_id, COUNT(*)
FROM fraud_transaction
GROUP BY transaction_id
HAVING COUNT(*)> 1;
    -- zero rows returned.

-- STEP 4: checking that no transaction was flagged before it happened.
SELECT ft.fraud_id, ct.transaction_date, ft.flag_date
FROM fraud_transaction ft
JOIN customer_transactions ct
    ON ft.transaction_id = ct.transaction_id
WHERE ft.flag_date < ct.transaction_date;
    -- 0 rows returned (flag_date is 0 to 30 days after the transaction).