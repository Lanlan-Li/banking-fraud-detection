-- =====================================================
-- TABLE: vendor
-- =====================================================

-- this file checks null values, text consistency and referential integrity in the vendor table.
-- the table doesn't have any numeric columns, so there is no need to check sanity range.

-- STEP 1: checking null values.
SELECT *
FROM vendor
WHERE vendor_category IS NULL
    OR vendor_type IS NULL
    OR location_id IS NULL
    OR acquiring_bank IS NULL;
    -- no rows returned.


-- STEP 2: checking text consistency in vendor_type and vendor_category.
SELECT vendor_type, COUNT(*) AS frequency
FROM vendor
GROUP BY vendor_type
ORDER BY frequency DESC;
    -- two vendor types: Physical and Online.
    -- there were no typos and no extra spaces.

SELECT vendor_category, COUNT(*) AS frequency
FROM vendor
GROUP BY vendor_category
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
    -- 0 rows returned, so every non-NULL vendor_id in customer_transactions has a matching vendor record.

   
