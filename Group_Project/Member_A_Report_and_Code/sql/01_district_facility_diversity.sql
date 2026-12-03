-- Member A, extra question 1: How diverse and balanced is each district's
-- eight-category facility mix, and which categories are missing or dominant?
-- Prerequisites: public.facilities and public.hk_admin, EPSG:4326.
-- Run the whole file in ONE connection. Only session-local TEMP views are created.
-- No 15 m tolerance is applied. A point on a polygon boundary is covered.
-- Multiple matches are assigned once, to the smallest district_id, and audited.

CREATE OR REPLACE TEMP VIEW a_strict_assignment AS
SELECT f.facility_id, f.facility_type, f.facility_name,
       a.district_id, a.district_name, a.match_count
FROM public.facilities AS f
LEFT JOIN LATERAL (
    SELECT h.district_id, h.district_name, count(*) OVER () AS match_count
    FROM public.hk_admin AS h
    WHERE ST_Covers(h.geom, f.geom)
    ORDER BY h.district_id
    LIMIT 1
) AS a ON true;

CREATE OR REPLACE TEMP VIEW a_district_type_mix AS
WITH types(facility_type) AS (
    VALUES ('Badminton Court'), ('Basketball Court'), ('Tennis Court'),
           ('Country Park'), ('Fitness Room'), ('Parks, Zoos and Gardens'),
           ('Sports Ground'), ('Swimming Pool')
), counts AS (
    SELECT h.district_id, h.district_name, t.facility_type,
           count(f.facility_id) AS facility_count
    FROM public.hk_admin AS h
    CROSS JOIN types AS t
    LEFT JOIN a_strict_assignment AS f
      ON f.district_id = h.district_id AND f.facility_type = t.facility_type
    GROUP BY h.district_id, h.district_name, t.facility_type
)
SELECT *, sum(facility_count) OVER (PARTITION BY district_id) AS district_total,
       facility_count::double precision /
       nullif(sum(facility_count) OVER (PARTITION BY district_id), 0)::double precision AS p
FROM counts;

CREATE OR REPLACE TEMP VIEW a_diversity_summary AS
WITH metrics AS (
    SELECT district_id, district_name, max(district_total) AS facility_records,
           count(*) FILTER (WHERE facility_count > 0) AS types_present,
           coalesce(string_agg(facility_type, '; ' ORDER BY facility_type)
                    FILTER (WHERE facility_count = 0), 'None') AS missing_types,
           max(facility_count) AS dominant_type_records,
           -sum(CASE WHEN p > 0 THEN p * ln(p) ELSE 0 END) AS shannon_h
    FROM a_district_type_mix
    GROUP BY district_id, district_name
)
SELECT m.*,
       (SELECT string_agg(x.facility_type, '; ' ORDER BY x.facility_type)
        FROM a_district_type_mix AS x
        WHERE x.district_id = m.district_id
          AND x.facility_count = m.dominant_type_records
          AND x.facility_count > 0) AS dominant_types,
       100.0 * dominant_type_records / nullif(facility_records, 0) AS dominant_share_pct,
       shannon_h / ln(8.0::double precision) AS normalized_diversity,
       CASE WHEN facility_records > 0 THEN exp(shannon_h) ELSE 0 END AS effective_types
FROM metrics AS m;

-- RESULT 1: all 18 districts, sorted by normalized diversity (not by count).
SELECT district_name, facility_records, types_present, missing_types,
       dominant_types, round(dominant_share_pct, 2) AS dominant_share_pct,
       round(shannon_h::numeric, 6) AS shannon_h,
       round(normalized_diversity::numeric, 6) AS normalized_diversity,
       round(effective_types::numeric, 3) AS effective_types
FROM a_diversity_summary
ORDER BY normalized_diversity DESC, district_name;

-- RESULT 2: 18 x 8 = 144 rows, including zeros, for transparent calculation.
SELECT district_name, facility_type, facility_count, district_total,
       round((100.0 * p)::numeric, 3) AS share_pct
FROM a_district_type_mix
ORDER BY district_name, facility_type;

-- RESULT 3: unmatched or multiply-covered points; do not silently drop them.
SELECT facility_id, facility_type, facility_name, district_name,
       coalesce(match_count, 0) AS covering_districts
FROM a_strict_assignment
WHERE district_id IS NULL OR match_count > 1
ORDER BY facility_id;
