#!/usr/bin/env python3
"""Independent WGS84 reference for Member A question 2 (requires pyproj).

Run from any directory: python3 /absolute/path/to/scripts/reference_q2.py
Optional --sql-links/--sql-summary/--sql-thresholds compare raw CSV exports of
a_court_links/a_court_summary/a_court_thresholds. IDs must follow one-based input
CSV row order, as in the project's import. All generated files go to tmp/a_extra.
Geod reference: https://pyproj4.github.io/pyproj/stable/api/geod.html
"""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import pyproj


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT / "source_data" / "Facilities_master_781.csv"
OUTPUT = PROJECT / "tmp" / "a_extra"
OPPOSITE = {"Badminton Court": "Basketball Court", "Basketball Court": "Badminton Court"}
THRESHOLDS_M = (500.0, 800.0)
COLOCATION_TOLERANCE_M = 0.1
DISTANCE_CHECK_TOLERANCE_M = 0.00001


def read_sources(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        records = list(csv.DictReader(stream))
    selected = []
    for facility_id, row in enumerate(records, 1):
        if row["facility_type"] not in OPPOSITE:
            continue
        item = dict(row, facility_id=facility_id)
        for coordinate in ("longitude", "latitude"):
            item[coordinate] = float(item[coordinate])
            if not math.isfinite(item[coordinate]):
                raise ValueError(f"Nonfinite {coordinate} at source row {facility_id}")
        if not (-180 <= item["longitude"] <= 180 and -90 <= item["latitude"] <= 90):
            raise ValueError(f"Invalid WGS84 coordinates at source row {facility_id}")
        selected.append(item)
    return records, selected


def compute_links(sources):
    geod = pyproj.Geod(ellps="WGS84")
    by_type = {kind: [r for r in sources if r["facility_type"] == kind] for kind in OPPOSITE}
    links = []
    for source in sources:
        opposite_type = OPPOSITE[source["facility_type"]]
        candidates = []
        for target in by_type[opposite_type]:
            _, _, distance = geod.inv(source["longitude"], source["latitude"],
                                      target["longitude"], target["latitude"])
            candidates.append((distance, target["facility_id"], target))
        if candidates:
            distance, _, nearest = min(candidates, key=lambda x: (x[0], x[1]))
        else:
            distance, nearest = None, None
        link = {f"source_{key}": source[key] for key in
                ("facility_id", "facility_type", "facility_name", "address", "latitude", "longitude")}
        link["opposite_facility_type"] = opposite_type
        link.update({f"nearest_{key}": nearest[key] if nearest else None for key in
                     ("facility_id", "facility_type", "facility_name", "address", "latitude", "longitude")})
        link["nearest_distance_m"] = distance
        link["is_colocated_proxy"] = distance <= COLOCATION_TOLERANCE_M if distance is not None else None
        links.append(link)
    assert len(links) == len(sources)
    assert len({r["source_facility_id"] for r in links}) == len(sources)
    return links


def percentile_cont(values, probability):
    """Linear interpolation equivalent to PostgreSQL percentile_cont."""
    if not values:
        return None
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower, upper = math.floor(position), math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def aggregate(links):
    summaries, thresholds = [], []
    for kind in sorted({row["source_facility_type"] for row in links}):
        rows = [r for r in links if r["source_facility_type"] == kind]
        distances = [r["nearest_distance_m"] for r in rows if r["nearest_distance_m"] is not None]
        denominator = len(rows)
        colocated = sum(r["is_colocated_proxy"] is True for r in rows)
        common = {"source_facility_type": kind, "opposite_facility_type": OPPOSITE[kind]}
        summaries.append(dict(common,
            source_record_count=denominator,
            measured_nearest_count=len(distances),
            no_measured_nearest_count=denominator-len(distances),
            colocated_record_count=colocated,
            colocated_pct=100.0*colocated/denominator,
            min_nearest_distance_m=min(distances) if distances else None,
            mean_nearest_distance_m=math.fsum(distances)/len(distances) if distances else None,
            median_nearest_distance_m=percentile_cont(distances, 0.5),
            p90_nearest_distance_m=percentile_cont(distances, 0.9),
            max_nearest_distance_m=max(distances) if distances else None))
        for threshold in THRESHOLDS_M:
            within = sum(d <= threshold for d in distances)
            outside = sum(d > threshold for d in distances)
            assert within + outside + denominator - len(distances) == denominator
            thresholds.append(dict(common, threshold_m=threshold,
                source_record_count=denominator, within_threshold_count=within,
                within_threshold_pct=100.0*within/denominator,
                outside_threshold_count=outside,
                no_measured_nearest_count=denominator-len(distances)))
    return summaries, thresholds


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No rows available for {path.name}")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def check_sql_csv(path, reference, key_fields):
    """Check every exported value, allowing only negligible geodesic differences."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        observed = list(csv.DictReader(stream))
    if len(observed) != len(reference):
        raise AssertionError(f"{path.name}: {len(observed)} rows, expected {len(reference)}")

    def key(row):
        return tuple(float(row[k]) if k.endswith("_id") or k == "threshold_m" else row[k]
                     for k in key_fields)

    actual = {key(row): row for row in observed}
    if len(actual) != len(observed):
        raise AssertionError(f"{path.name}: duplicated row keys")
    max_distance_error = 0.0
    for expected in reference:
        actual_row = actual.get(key(expected))
        if actual_row is None:
            raise AssertionError(f"{path.name}: missing key {key(expected)}")
        for column, value in expected.items():
            if column not in actual_row:
                raise AssertionError(f"{path.name}: missing column {column}")
            raw = actual_row[column]
            if value is None:
                equal = raw in ("", "NULL", "\\N")
            elif isinstance(value, bool):
                equal = raw.lower() in (("t", "true", "1") if value else ("f", "false", "0"))
            elif isinstance(value, (int, float)):
                actual_number = float(raw)
                tolerance = DISTANCE_CHECK_TOLERANCE_M if column.endswith("distance_m") else 1e-10
                equal = math.isfinite(actual_number) and abs(actual_number-value) <= tolerance
                if column.endswith("distance_m"):
                    max_distance_error = max(max_distance_error, abs(actual_number-value))
            else:
                equal = raw == value
            if not equal:
                raise AssertionError(f"{path.name}: key={key(expected)}, {column}: {raw!r} != {value!r}")
    return {"csv": str(path.resolve()), "rows_verified": len(reference),
            "max_distance_error_m": max_distance_error, "status": "passed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--sql-links", type=Path)
    parser.add_argument("--sql-summary", type=Path)
    parser.add_argument("--sql-thresholds", type=Path)
    args = parser.parse_args()
    original, sources = read_sources(args.source)
    links = compute_links(sources)
    summary, thresholds = aggregate(links)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    tables = [("q2_reference_links.csv", links), ("q2_reference_summary.csv", summary),
              ("q2_reference_thresholds.csv", thresholds)]
    for filename, rows in tables:
        write_csv(OUTPUT / filename, rows)
    checks = []
    for path, rows, keys in (
            (args.sql_links, links, ("source_facility_id",)),
            (args.sql_summary, summary, ("source_facility_type",)),
            (args.sql_thresholds, thresholds, ("source_facility_type", "threshold_m"))):
        if path is not None:
            checks.append(check_sql_csv(path, rows, keys))
    report = {
        "source": str(args.source.resolve()),
        "source_sha256": hashlib.sha256(args.source.read_bytes()).hexdigest(),
        "total_input_records": len(original), "selected_source_records": len(sources),
        "selected_counts_by_type": dict(Counter(r["facility_type"] for r in sources)),
        "facility_id_rule": "one-based source CSV row order",
        "distance_method": "pyproj.Geod(ellps='WGS84').inv, metres, no pre-comparison rounding",
        "pyproj_version": pyproj.__version__,
        "thresholds_m": THRESHOLDS_M, "colocation_tolerance_m": COLOCATION_TOLERANCE_M,
        "distance_check_tolerance_m": DISTANCE_CHECK_TOLERANCE_M,
        "summary": summary, "thresholds": thresholds, "sql_csv_checks": checks,
        "limitation": "Independent CSV/calculation path; pyproj and PostGIS may share underlying geodesic algorithms.",
    }
    report_path = OUTPUT / "q2_reference.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Reference outputs: {OUTPUT}")


if __name__ == "__main__":
    main()
