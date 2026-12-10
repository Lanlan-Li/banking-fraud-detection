-- =====================================================
-- TABLE: branch
-- =====================================================

-- checking the null values and referential integrity.

-- STEP 1: checking the null values in these columns:
-- branch_size, branch_description, branch_type and location_id.
SELECT *
FROM branch
WHERE branch_size IS NULL
    OR branch_description IS NULL
    OR branch_type IS NULL
    OR location_id IS NULL;
    -- there were no null values in the table.

-- STEP 2: checking referential integrity.
-- checking if location_id in this table is consistent with location_id in the postal_data table.
-- location_id is nullable, so only the non-NULL values are compared.
SELECT b.branch_number, b.location_id
FROM branch b
LEFT JOIN location l
    ON b.location_id = l.location_id
WHERE l.location_id IS NULL IS NOT NULL
    AND l.location_id IS NULL;
    -- the query returned 0 orphan foreign keys, so there are no integrity problems.

-- STEP 3: checking that every branch points to a Canadian postal code row,
-- not to a city-level row (city-level rows have postal_code NULL).
SELECT b.branch_number, b.location_id
FROM branch b
JOIN location l
    ON b.location_id = l.location_id
WHERE l.postal_code IS NULL;
    -- 0 rows returned.

-- STEP 4: checking if branch_name is duplicated.
SELECT branch_name, COUNT(*)
FROM branch
GROUP BY branch_name
HAVING COUNT(*) > 1;
    -- 0 rows returned (the generator makes every branch_name unique).
