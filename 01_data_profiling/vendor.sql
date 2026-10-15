-- =====================================================
-- TABLE: vendor
-- =====================================================

-- this file checks null values, text consistency and referential integrity in the vendor table.
-- the table doesn't have any numeric columns, so there is no sanity range to check.

-- STEP 1: checking null values.
SELECT *
FROM vendor
WHERE vendor_category IS NULL
    OR vendor_type IS NULL
    OR country IS NULL
    OR region IS NULL
    OR postal_code IS NULL
    OR acquiring_bank IS NULL;
    -- the results show there are 33 rows that have null values in the columns country, region and postal code. 
    -- In these rows, country is the placeholder text 'Unknown', not NULL.


-- STEP 2: checking text consistency in region.
SELECT region, COUNT(*) AS frequency
FROM vendor
GROUP BY region
ORDER BY frequency DESC;
    -- there were no typos and no extra spaces.

-- STEP 3: checking referential integrity.
-- checking if every vendor_id in customer_transactions matches a vendor_id in the vendor table.
-- need to use LEFT JOIN, and only the non-NULL vendor_id values are compared,
-- since vendor_id is nullable in customer_transactions.
SELECT ct.*
FROM customer_transactions ct
LEFT JOIN vendor v
    ON ct.vendor_id = v.vendor_id
WHERE ct.vendor_id IS NOT NULL
    AND v.vendor_id IS NULL;
    -- it's confirmed that every non-NULL vendor_id in customer_transactions has a matching vendor record.

-- STEP 4: checking for duplicate vendors.
-- if two rows are the same vendor, their vendor_name and country should be the same.
SELECT vendor_name, country, COUNT(*)
FROM vendor
GROUP BY vendor_name, country
HAVING COUNT(*) > 1;
    -- it's confirmed that there are no duplicate vendor_name + country combinations.
