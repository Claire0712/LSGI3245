-- Member A, extra question 2: How close are badminton and basketball records
-- to the nearest record of the OTHER type, in each direction? What shares
-- have an opposite-type option within 500 m or 800 m, including co-locations?
-- Prerequisite: public.facilities with geom geometry(Point, 4326).
-- Run this whole file in ONE connection; only session-local TEMP views are created.
-- All 116 badminton + 306 basketball source records are retained. No district
-- join or district-assignment filter is used. Records are not physical court counts.
-- Distances are WGS84 spheroidal geodesic metres, NOT walking-route distances.
-- A <= 0.1 m distance is a coordinate co-location PROXY, not proof of venue identity.
-- Equal computed nearest distances are resolved by the smaller facility_id.
-- References: https://postgis.net/docs/ST_Distance.html

CREATE OR REPLACE TEMP VIEW a_court_links AS
WITH parameters AS (
    SELECT 0.1::double precision AS colocation_tolerance_m
), sources AS (
    SELECT f.*,
           CASE f.facility_type
               WHEN 'Badminton Court' THEN 'Basketball Court'
               WHEN 'Basketball Court' THEN 'Badminton Court'
           END AS opposite_facility_type
    FROM public.facilities AS f
    WHERE f.facility_type IN ('Badminton Court', 'Basketball Court')
)
SELECT s.facility_id AS source_facility_id,
       s.facility_type AS source_facility_type,
       s.facility_name AS source_facility_name,
       s.address AS source_address,
       s.latitude AS source_latitude,
       s.longitude AS source_longitude,
       s.opposite_facility_type,
       n.facility_id AS nearest_facility_id,
       n.facility_type AS nearest_facility_type,
       n.facility_name AS nearest_facility_name,
       n.address AS nearest_address,
       n.latitude AS nearest_latitude,
       n.longitude AS nearest_longitude,
       n.nearest_distance_m,
       n.nearest_distance_m <= p.colocation_tolerance_m AS is_colocated_proxy
FROM sources AS s
CROSS JOIN parameters AS p
LEFT JOIN LATERAL (
    SELECT t.facility_id, t.facility_type, t.facility_name,
           t.address, t.latitude, t.longitude,
           ST_Distance(s.geom::geography, t.geom::geography, true)
               AS nearest_distance_m
    FROM public.facilities AS t
    WHERE t.facility_type = s.opposite_facility_type
      AND s.geom IS NOT NULL AND t.geom IS NOT NULL
    ORDER BY nearest_distance_m, t.facility_id
    LIMIT 1
) AS n ON true;

CREATE OR REPLACE TEMP VIEW a_court_summary AS
SELECT source_facility_type, opposite_facility_type,
       count(*) AS source_record_count,
       count(nearest_distance_m) AS measured_nearest_count,
       count(*) FILTER (WHERE nearest_distance_m IS NULL) AS no_measured_nearest_count,
       count(*) FILTER (WHERE is_colocated_proxy) AS colocated_record_count,
       100.0 * count(*) FILTER (WHERE is_colocated_proxy) / nullif(count(*), 0)
           AS colocated_pct,
       min(nearest_distance_m) AS min_nearest_distance_m,
       avg(nearest_distance_m) AS mean_nearest_distance_m,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY nearest_distance_m)
           AS median_nearest_distance_m,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY nearest_distance_m)
           AS p90_nearest_distance_m,
       max(nearest_distance_m) AS max_nearest_distance_m
FROM a_court_links
GROUP BY source_facility_type, opposite_facility_type;

CREATE OR REPLACE TEMP VIEW a_court_thresholds AS
WITH thresholds(threshold_m) AS (
    VALUES (500.0::double precision), (800.0::double precision)
)
SELECT l.source_facility_type, l.opposite_facility_type, t.threshold_m,
       count(*) AS source_record_count,
       count(*) FILTER (WHERE l.nearest_distance_m <= t.threshold_m)
           AS within_threshold_count,
       100.0 * count(*) FILTER (WHERE l.nearest_distance_m <= t.threshold_m)
           / nullif(count(*), 0) AS within_threshold_pct,
       count(*) FILTER (WHERE l.nearest_distance_m > t.threshold_m)
           AS outside_threshold_count,
       count(*) FILTER (WHERE l.nearest_distance_m IS NULL)
           AS no_measured_nearest_count
FROM a_court_links AS l
CROSS JOIN thresholds AS t
GROUP BY l.source_facility_type, l.opposite_facility_type, t.threshold_m;

-- RESULT 1: direction aggregate; percentage denominator is ALL source records
-- of that direction. Distance summaries use measured nearest distances only.
-- Nearest distance is NULL if no measurable opposite-type record exists.
SELECT *
FROM a_court_summary
ORDER BY source_facility_type;

-- RESULT 2: threshold aggregate; <= is inclusive and co-locations are included.
-- Percentage denominator is ALL source records of that direction (116 or 306),
-- not only matched records. Unknown distances are reported separately.
-- Comparisons use the original distance; rounding is for presentation only.
SELECT *
FROM a_court_thresholds
ORDER BY source_facility_type, threshold_m;

-- RESULT 3: full per-facility details; preserve unrounded distances for checking.
-- The 422 rows describe directed links, not 422 distinct venue pairs.
SELECT *
FROM a_court_links
ORDER BY source_facility_id;
