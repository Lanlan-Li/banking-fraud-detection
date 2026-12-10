-- =====================================================
-- TABLE: card
-- =====================================================

-- credit_limit is NULL for debit cards.

-- STEP 1: checking text consistency in the columns card_status and card_type.
SELECT card_status
FROM card
GROUP BY card_status;
    -- two categories, Active and Blocked.
    -- there are no inconsistencies.

SELECT card_type, COUNT(*) AS frequency
FROM card
GROUP BY card_type;
    -- two categories, Debit (1800) and Credit (1200).
    -- there are no inconsistencies.

-- STEP 2: checking sanity range of credit_limit, issue_date and expiration_date.
SELECT MIN(credit_limit), MAX(credit_limit)
FROM card;
    -- NULL values (debit cards) are ignored by MIN and MAX.
    -- credit_limit is between 1000 and 25000

SELECT MIN(issue_date), MAX(issue_date)
FROM card;
    -- expected: issue_date is between 2022-11-01 and about 2026-10-05 (cards of the new accounts are issued after the account opens).


SELECT MIN(expiration_date), MAX(expiration_date)
FROM card;
    -- expected: expiration_date is between 2026-11-01 and about 2030-10-01 (four years after issue_date).

-- STEP 3: checking referential integrity.
-- customer_id references customer(customer_id).
-- account_id references account(account_id).
-- any row returned would be an orphan.

-- checking customer_id.
SELECT cd.card_id, cd.customer_id
FROM card cd
LEFT JOIN customer c
    ON cd.customer_id = c.customer_id
WHERE c.customer_id IS NULL;
    -- 0 rows returned, no integrity issues.

-- checking account_id.
SELECT cd.card_id, cd.account_id
FROM card cd
LEFT JOIN account a
    ON cd.account_id = a.account_id
WHERE a.account_id IS NULL;
    -- 0 rows returned, no integrity issues.

-- checking if every card_id in customer_transactions matches a card_id in the card table.
-- only the non-NULL card_id values are compared, since card_id is nullable in customer_transactions.
SELECT ct.transaction_id, ct.card_id
FROM customer_transactions ct
LEFT JOIN card cd
    ON ct.card_id = cd.card_id
WHERE ct.card_id IS NOT NULL
    AND cd.card_id IS NULL;
    --0 rows returned, no integrity issues.

-- STEP 4: checking if the card belongs to the same customer as its linked account.
SELECT cd.card_id, cd.customer_id AS card_customer, a.customer_id AS account_customer
FROM card cd
JOIN account a
    ON cd.account_id = a.account_id
WHERE cd.customer_id <> a.customer_id;
    -- 0 rows returned.
