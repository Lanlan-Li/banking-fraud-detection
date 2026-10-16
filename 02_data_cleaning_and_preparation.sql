-- This notebook merge all the tables into one master table. 

-- Summary points from data_profiling:
    -- In the fraud_flags table, one single transaction only has one fraud flag, so it can be merged into the master table.  
    -- The columns below have null values:
    -- vendor_id, transaction_branch_number, gender, vendor_name
    -- vendor_category, vendor_type, vendor_region, vendor_postal_code
    -- acquiring_bank, transaction_branch_name,transaction_branch_size,transaction_branch_type
    -- transaction_branch_city, risk_score,flag_reason,flag_date.
-- Not all columns have null values that need to replace null values with Unknown
-- Replace the nulls with unknown in the following columns:




-- use customer_transaction table as an anchor table



DROP TABLE IF EXISTS transactions_master_table;

CREATE TABLE transactions_master_table AS
SELECT 
    -- customer_transactions table as the anchor table
    ct.transaction_id,
    ct.transaction_date,
    ct.transaction_time,
    ct.amount,
    ct.balance_after,
    ct.transaction_country,
    ct.transaction_region,
    tc.transaction_category_name,

    -- keys from the anchor table, not from left-joined tables
    ct.account_id,
    ct.customer_id,
    ct.vendor_id,
    ct.branch_number AS transaction_branch_number,

    -- account
    a.account_number,
    ac.account_category_name,
    a.date_opened AS account_date_opened,
    a.account_status,
    a.branch_number AS account_branch_number,

    -- customer
    c.customer_first_name,
    c.customer_last_name,
    c.date_of_birth,
    c.gender,
    c.citizenship,
    c.street_address AS customer_street_address,
    c.customer_postal_code,
    pd.city AS customer_city,
    pd.province AS customer_province,
    pd.region AS customer_area,
    c.branch_number AS customer_home_branch_number,
    c.id_document_type,
    c.occupation_status,
    c.immigration_status,
    c.account_opening_channel,

    -- vendor; null when vendor_id is null
    v.vendor_name,
    v.vendor_category,
    v.vendor_type,
    v.country AS vendor_country,
    v.region AS vendor_region,
    v.postal_code AS vendor_postal_code,
    v.acquiring_bank,

    -- branch where the transaction happened; null for non-branch transactions
    b.branch_name AS transaction_branch_name,
    b.branch_size AS transaction_branch_size,
    b.branch_type AS transaction_branch_type,
    dp.city AS transaction_branch_city,

    -- fraud flags; null for never flagged
    ff.flag_date,
    ff.risk_score,
    ff.flag_reason

    FROM customer_transactions ct 
    INNER JOIN account a 
        on a.account_id = ct.account_id
    INNER JOIN account_category ac 
        on ac.account_category_id = a.account_category_id
    INNER JOIN customer c 
        on c.customer_id = ct.customer_id
    INNER JOIN transaction_category tc
        on tc.transaction_category_id = ct.transaction_category_id
    LEFT JOIN postal_data pd 
        on pd.postal_code = c.customer_postal_code
    LEFT JOIN vendor v 
        on v.vendor_id = ct.vendor_id
    LEFT JOIN branch b 
        on b.branch_number = ct.branch_number
    LEFT JOIN postal_data dp
        on dp.postal_code = b.postal_code
    LEFT JOIN fraud_flags ff
        on ff.transaction_id = ct.transaction_id;

-- verify if the master table has the same number of rows with the customer transactions table

SELECT 
    (SELECT COUNT(*)
    FROM customer_transactions) AS base_rows,
    (SELECT COUNT(*)
    FROM transactions_master_table) AS master_rows;
    -- same numbers returned

-- verify if there are duplicated transactions
SELECT transaction_id, COUNT(*)
FROM transactions_master_table
GROUP BY transaction_id
HAVING COUNT(*) > 1; 
    -- zero rows returned; no duplicated transactions

-- view the table
SELECT *
FROM transactions_master_table
LIMIT 20;


-- confirm if the table was saved
SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'transactions_master_table';
