-- This notebook merges all the tables in banking_fraud.db into one master table.

-- Columns expected to have NULL values (by design, to be confirmed during profiling):
    -- card_id and card columns: deposits (non-ATM), e-Transfers, bill payments, interest
    -- vendor_id and vendor columns: all categories except Card Purchase
    -- transaction_branch_number: non-branch transactions
    -- credit_limit: debit cards
    -- transaction_city, transaction_latitude, transaction_longitude,
    -- vendor_city, vendor_latitude, vendor_longitude: 'Unknown' country vendors
    -- gender
    -- flag_date: transactions that are not fraud



-- use customer_transactions table as an anchor table

-- the risk score is not carried over into the master table
DROP TABLE IF EXISTS transactions_master_table;

CREATE TABLE transactions_master_table AS
SELECT
    -- customer_transactions table as the anchor table
    ct.transaction_id,
    ct.transaction_date,
    ct.transaction_time,
    ct.amount,
    ct.balance_after,    -- available credit for credit card purchases, account balance for all other rows
    ct.transaction_country,
    ct.transaction_city,
    tl.latitude AS transaction_latitude,    -- tl represents transaction location
    tl.longitude AS transaction_longitude,
    tc.transaction_category_name,

    -- keys from the anchor table, not from left-joined tables
    ct.account_id,
    ct.customer_id,
    ct.card_id,
    ct.vendor_id,
    ct.branch_number AS transaction_branch_number,

    -- account
    a.account_number,
    ac.account_category_name,
    a.date_opened AS account_date_opened,
    a.account_status,
    a.branch_number AS account_branch_number,

    -- card; null when card_id is null
    cd.card_type,
    cd.credit_limit,
    cd.issue_date AS card_issue_date,
    cd.expiration_date AS card_expiration_date,
    cd.card_status,

    -- customer; cl represents customer location
    c.customer_first_name,
    c.customer_last_name,
    c.date_of_birth,
    c.gender,
    c.citizenship,
    c.street_address AS customer_street_address,
    cl.postal_code AS customer_postal_code,
    cl.city AS customer_city,
    cl.province AS customer_province,
    cl.latitude AS customer_latitude,
    cl.longitude AS customer_longitude,
    c.branch_number AS customer_home_branch_number,
    c.id_document_type,
    c.occupation_status,
    c.immigration_status,
    c.account_opening_channel,

    -- vendor; vl represents vendor location
    -- null when vendor_id is null
    v.vendor_name,
    v.vendor_category,
    v.vendor_type,
    vl.country AS vendor_country,
    vl.city AS vendor_city,
    vl.latitude AS vendor_latitude,
    vl.longitude AS vendor_longitude,
    v.acquiring_bank,

    -- branch where the account is held; bl represents branch location
    b.branch_name AS account_branch_name,
    b.branch_size AS account_branch_size,
    b.branch_type AS account_branch_type,
    bl.city AS account_branch_city,

    -- fraud; null for non-fraud transactions
    ft.flag_date,
    CASE WHEN ft.fraud_id IS NOT NULL THEN 1 ELSE 0 END AS is_fraud

    FROM customer_transactions ct
    INNER JOIN account a
        ON a.account_id = ct.account_id
    INNER JOIN account_category ac
        ON ac.account_category_id = a.account_category_id
    INNER JOIN customer c
        ON c.customer_id = ct.customer_id
    INNER JOIN transaction_category tc
        ON tc.transaction_category_id = ct.transaction_category_id
    LEFT JOIN card cd
        ON cd.card_id = ct.card_id
    LEFT JOIN location cl
        ON cl.location_id = c.location_id
    -- transaction location: the city-level row (postal_code IS NULL) for the country and city.
    LEFT JOIN location tl
        ON tl.country = ct.transaction_country
        AND tl.city = ct.transaction_city
        AND tl.postal_code IS NULL
    LEFT JOIN vendor v
        ON v.vendor_id = ct.vendor_id
    LEFT JOIN location vl
        ON vl.location_id = v.location_id
    LEFT JOIN branch b
        ON b.branch_number = a.branch_number
    LEFT JOIN location bl
        ON bl.location_id = b.location_id
    LEFT JOIN fraud_transaction ft
        ON ft.transaction_id = ct.transaction_id;

-- verify if the master table has the same number of rows with the customer transactions table

SELECT
    (SELECT COUNT(*)
    FROM customer_transactions) AS base_rows,
    (SELECT COUNT(*)
    FROM transactions_master_table) AS master_rows;
    -- expected: 150000 and 150000

-- verify if there are duplicated transactions
SELECT transaction_id, COUNT(*)
FROM transactions_master_table
GROUP BY transaction_id
HAVING COUNT(*) > 1;
    -- expected: zero rows returned

-- verify that every fraud transaction was carried over
SELECT
    (SELECT COUNT(*)
    FROM fraud_transaction) AS fraud_rows,
    (SELECT SUM(is_fraud)
    FROM transactions_master_table) AS master_fraud_rows;
    -- expected: 1500 and 1500




-- view the table
SELECT *
FROM transactions_master_table
LIMIT 20;


-- confirm if the table was saved
SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'transactions_master_table';
