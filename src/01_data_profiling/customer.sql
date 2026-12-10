-- =====================================================
-- TABLE: customer
-- =====================================================

-- STEP 1: checking null values in location_id, gender, street_address,
-- branch_number, id_document_type, immigration_status and account_opening_channel.
SELECT *
FROM customer
WHERE location_id IS NULL
    OR gender IS NULL
    OR street_address IS NULL
    OR branch_number IS NULL
    OR id_document_type IS NULL
    OR immigration_status IS NULL
    OR account_opening_channel IS NULL;
    -- the result returned 33 rows, all of them where gender is NULL.
    -- this doesn't cause data errors, as gender is not required information for fraud analysis.

-- STEP 2: checking text consistency in occupation_status and immigration_status.
SELECT occupation_status, COUNT(*) AS frequency
FROM customer
GROUP BY occupation_status
ORDER BY frequency DESC;
    -- there are four categories under occupation_status: Professional, Self-Employed, Student and Retiree.
    -- there are no typos and no extra spaces.

SELECT immigration_status, COUNT(*) AS frequency
FROM customer
GROUP BY immigration_status
ORDER BY frequency DESC;
    -- there are four categories under immigration_status: Citizen, Permanent Resident, Work Permit, Study Permit and Refugee Claimant.
    -- there are no typos and no extra spaces.




-- STEP 3: checking referential integrity.
-- location_id references location(location_id).
-- branch_number references branch(branch_number).
-- both columns are nullable, so only the non-NULL values are compared.
-- any rows returned would be an orphan.

-- checking location_id.
SELECT c.customer_id, c.location_id
FROM customer c
LEFT JOIN location l
    ON c.location_id = l.location_id
WHERE c.location_id IS NOT NULL
    AND l.location_id IS NULL;
    -- 0 rows returned, no integrity problems.

-- checking branch_number.
SELECT c.customer_id, c.branch_number
FROM customer c
LEFT JOIN branch b
    ON c.branch_number = b.branch_number
WHERE c.branch_number IS NOT NULL
    AND b.branch_number IS NULL;
    -- 0 rows returned, no integrity problems.
