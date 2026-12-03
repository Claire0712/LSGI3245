#!/usr/bin/env python3
"""Independent Shapely reference for A's district composition question.

Reads the frozen CSV inputs; never connects to or modifies the database.
Each input row is one facility record. District polygons are made valid to match
the database loader. Assignment uses polygon covers and the lowest numeric
district_id if several polygons cover the same point.
"""

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path

from shapely import wkt
from shapely.geometry import Point
from shapely.validation import explain_validity, make_valid


TYPES = (
    "Badminton Court",
    "Basketball Court",
    "Tennis Court",
    "Country Park",
    "Fitness Room",
    "Parks, Zoos and Gardens",
    "Sports Ground",
    "Swimming Pool",
)


def calculate(data_dir):
    # The detailed coastline WKT exceeds Python csv's default 128 KiB field cap.
    csv.field_size_limit(20_000_000)
    with (data_dir / "hk_admin_wkt.csv").open(newline="", encoding="utf-8-sig") as stream:
        districts = [
            {"district_id": int(row["district_id"]),
             "district_name": row["district_name"],
             "polygon": wkt.loads(row["geom"])}
            for row in csv.DictReader(stream)
        ]
    districts.sort(key=lambda item: item["district_id"])
    assert len(districts) == 18, "Expected 18 district polygons"
    assert len({item["district_id"] for item in districts}) == 18
    invalid_geometries = [
        {"district_id": item["district_id"],
         "district_name": item["district_name"],
         "reason": explain_validity(item["polygon"])}
        for item in districts if not item["polygon"].is_valid
    ]
    # Match the database loader's ST_MakeValid without changing the source CSV.
    # Retain the original geometries for an explicit repair sensitivity check.
    repaired_polygons = {
        item["district_id"]: make_valid(item["polygon"]) if not item["polygon"].is_valid else item["polygon"]
        for item in districts
    }
    counts = {item["district_id"]: Counter({name: 0 for name in TYPES})
              for item in districts}
    assignments = []
    repair_assignment_changes = []
    all_types = Counter()
    with (data_dir / "Facilities_master_781.csv").open(newline="", encoding="utf-8-sig") as stream:
        for row_number, row in enumerate(csv.DictReader(stream), start=1):
            kind = row["facility_type"]
            assert kind in TYPES, f"Unexpected category: {kind}"
            all_types[kind] += 1
            point = Point(float(row["longitude"]), float(row["latitude"]))
            original_matches = [district["district_id"] for district in districts
                                if district["polygon"].covers(point)]
            matches = [district for district in districts
                       if repaired_polygons[district["district_id"]].covers(point)]
            repaired_matches = [item["district_id"] for item in matches]
            if repaired_matches != original_matches:
                repair_assignment_changes.append({
                    "csv_row_number": row_number,
                    "facility_name": row["facility_name"],
                    "original_matches": original_matches,
                    "repaired_matches": repaired_matches,
                })
            selected = matches[0] if matches else None
            if selected:
                counts[selected["district_id"]][kind] += 1
            assignments.append({
                "csv_row_number": row_number,
                "facility_type": kind,
                "facility_name": row["facility_name"],
                "district_id": selected["district_id"] if selected else None,
                "district_name": selected["district_name"] if selected else None,
                "covering_districts": len(matches),
                "covering_district_ids": [item["district_id"] for item in matches],
            })

    summary = []
    mix = []
    for district in districts:
        district_counts = counts[district["district_id"]]
        total = sum(district_counts.values())
        fractions = [value / total for value in district_counts.values() if value] if total else []
        shannon = -math.fsum(p * math.log(p) for p in fractions)
        maximum = max(district_counts.values())
        summary.append({
            "district_id": district["district_id"],
            "district_name": district["district_name"],
            "facility_records": total,
            "types_present": len(fractions),
            "missing_types": "; ".join(sorted(name for name, value in district_counts.items() if value == 0)) or "None",
            "dominant_types": "; ".join(sorted(name for name, value in district_counts.items() if value == maximum and value > 0)) or None,
            "dominant_type_records": maximum,
            "dominant_share_pct": 100 * maximum / total if total else None,
            "shannon_h": shannon,
            "normalized_diversity": shannon / math.log(len(TYPES)),
            "effective_types": math.exp(shannon) if total else 0,
        })
        for kind, value in sorted(district_counts.items()):
            mix.append({
                "district_id": district["district_id"],
                "district_name": district["district_name"],
                "facility_type": kind,
                "facility_count": value,
                "district_total": total,
                "share_pct": 100 * value / total if total else None,
            })
    summary.sort(key=lambda row: (-row["normalized_diversity"], row["district_name"]))
    mix.sort(key=lambda row: (row["district_name"], row["facility_type"]))
    audit = [row for row in assignments if row["covering_districts"] != 1]
    assert len(assignments) == 781
    assert len(mix) == 18 * 8
    assert sum(row["facility_records"] for row in summary) == sum(row["covering_districts"] > 0 for row in assignments)
    return {
        "method": "Shapely make_valid(polygon).covers(Point(longitude, latitude)); smallest numeric district_id on ties; no tolerance",
        "facility_records": len(assignments),
        "strictly_assigned_records": sum(row["facility_records"] for row in summary),
        "category_counts": dict(sorted(all_types.items())),
        "summary": summary,
        "district_type_mix": mix,
        "assignment_exceptions": audit,
        "invalid_district_geometries": invalid_geometries,
        "make_valid_sensitivity_assignment_changes": repair_assignment_changes,
        "assignments": assignments,
    }


def main():
    project_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=project_dir / "source_data")
    parser.add_argument("--output", type=Path, default=project_dir / "verification/reference_q1.json")
    args = parser.parse_args()
    result = calculate(args.data_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {args.output}")
    print(f"Assigned {result['strictly_assigned_records']} of {result['facility_records']}; 144 district-category cells")
    for row in result["summary"]:
        print(f"{row['district_name']:20} n={row['facility_records']:3} types={row['types_present']} H={row['shannon_h']:.6f} H/ln8={row['normalized_diversity']:.6f} expH={row['effective_types']:.3f} dominant={row['dominant_types']} ({row['dominant_share_pct']:.2f}%) missing={row['missing_types']}")
    print("Assignment exceptions:", json.dumps(result["assignment_exceptions"], ensure_ascii=False))
    print("Invalid input polygons:", json.dumps(result["invalid_district_geometries"], ensure_ascii=False))
    print("make_valid sensitivity changes:", json.dumps(result["make_valid_sensitivity_assignment_changes"], ensure_ascii=False))


if __name__ == "__main__":
    main()
