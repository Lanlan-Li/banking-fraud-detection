-- =====================================================
-- TABLE: customer_transactions
-- =====================================================

-- STEP 1: checking null values.
-- the schema shows that vendor_id, branch_number, transaction_region and balance_after can be NULL.
SELECT *
FROM customer_transactions
WHERE vendor_id IS NULL;

SELECT *
FROM customer_transactions
WHERE branch_number IS NULL;

SELECT *
FROM customer_transactions
WHERE card_id IS NULL;

SELECT *
FROM customer_transactions
WHERE transaction_city IS NULL;

SELECT *
FROM customer_transactions
WHERE balance_after IS NULL;

    -- the result shows that vendor_id, branch_number, card_id and transaction_city have NULL values, which is expected.
    -- (the counts below are taken from the master table, which has the same rows.)
    -- there are 75000 transactions that don't have a vendor_id: vendor_id is NULL in every category except Card Purchase.
    -- there are 140347 transactions that don't have a branch_number, because most transactions are not made at a branch.
    -- there are 51378 transactions that don't have a card_id: e-Transfers, bill payments, interest credits and non-ATM deposits.
    -- there are 680 transactions that don't have a transaction_city: card purchases at vendors with the 'Unknown' country.
    -- balance_after has no NULL values.

-- STEP 2: checking text consistency of transaction_country and transaction_city.
SELECT transaction_country, COUNT(*)
FROM customer_transactions
GROUP BY transaction_country;
    -- there are 680 transactions with 'Unknown' as the country. all the other country names are consistent.

SELECT transaction_city, COUNT(*)
FROM customer_transactions
GROUP BY transaction_city;
    -- the city names are consistent (no typos, no extra spaces)

-- STEP 3: checking sanity range of transaction_date, transaction_time, amount and balance_after.
SELECT MIN(transaction_date), MAX(transaction_date)
FROM customer_transactions;
    -- MIN(transaction_date) is 2026-05-01, MAX(transaction_date) is 2026-10-31.

SELECT MIN(transaction_time), MAX(transaction_time)
FROM customer_transactions;
    -- MIN(transaction_time) is 00:00:06, MAX(transaction_time) is 23:59:59.

SELECT MIN(amount), MAX(amount)
FROM customer_transactions;
    -- MIN(amount) is -22881.99, MAX(amount) is 16619.11.

SELECT MIN(balance_after), MAX(balance_after)
FROM customer_transactions;
    -- MIN(balance_after) is 15.07, MAX(balance_after) is 121318.07.
    -- balance_after has two meanings: the available credit for a credit card purchase,
    -- and the account balance for every other transaction.


-- STEP 4: checking referential integrity.
-- the foreign keys are account_id, customer_id, vendor_id, transaction_category_id and branch_number.
-- only transaction_category_id needs to be checked here, since all the other foreign keys
-- were tested in their corresponding tables(card_id in card.sql).
-- any rows returned would be an orphan.
SELECT ct.transaction_id, ct.transaction_category_id
FROM customer_transactions ct
LEFT JOIN transaction_category tc
    ON ct.transaction_category_id = tc.transaction_category_id
WHERE tc.transaction_category_id IS NULL;
    -- it's confirmed that every transaction_category_id in customer_transactions matches a record in transaction_category (0 rows returned).


-- STEP 5: checking that every transaction_country and transaction_city has a city-level row in location.
-- the master table uses this match to find the transaction coordinates.
-- the 'Unknown' country has no city, so the rows with a NULL transaction_city are left out.
SELECT DISTINCT ct.transaction_country, ct.transaction_city
FROM customer_transactions ct
LEFT JOIN location l
    ON l.country = ct.transaction_country
    AND l.city = ct.transaction_city
    AND l.postal_code IS NULL
WHERE ct.transaction_city IS NOT NULL
    AND l.location_id IS NULL;
    -- 0 rows returned.