-- =====================================================
-- TABLE: postal_data
-- =====================================================

-- STEP 1: checking null values.
-- postal_code is NULL on the city-level rows and province is NULL outside Canada, both by design.
SELECT *
FROM location
WHERE city IS NULL
    OR latitude IS NULL
    OR longitude IS NULL;
    -- only 1 row returned, the 'Unknown' row.

-- STEP 2: checking text consistency in city, province and country.
SELECT city, COUNT(*)
FROM location
GROUP BY city
ORDER BY COUNT(*) DESC;
    -- the NULL city is the 'Unknown' row. a Canadian city appears once as a city-level row plus once for each of its postal codes.

SELECT province, COUNT(*)
FROM location
GROUP BY province
ORDER BY COUNT(*) DESC;
    -- the NULL province belongs to the rows outside Canada.

SELECT country, COUNT(*)
FROM location
GROUP BY country
ORDER BY COUNT(*) DESC;
    -- there are no typos, text is consistent.

-- STEP 3: checking sanity range of latitude and longitude.
SELECT MIN(latitude), MAX(latitude), MIN(longitude), MAX(longitude)
FROM location;
    --the values are between -90 and 90 (latitude) and between -180 and 180 (longitude).

-- STEP 4: checking that there is only one city-level row for each country and city.
-- the master table joins location on country and city (postal_code IS NULL),
-- so a duplicate here would multiply the rows of the master table.
SELECT country, city, COUNT(*)
FROM location
WHERE postal_code IS NULL
    AND city IS NOT NULL
GROUP BY country, city
HAVING COUNT(*) > 1;
    -- 0 rows returned.
