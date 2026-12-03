#!/usr/bin/env python3
"""Check all SQL-exported results independently; requires shapely>=2 and pyproj.
Run from the member folder: python3 code/verify_analysis.py
Checks the bundled SQL result exports and writes verification/data_validation.json.
No database connection is needed.
"""
from pathlib import Path
import csv,json,math
from datetime import datetime
from zoneinfo import ZoneInfo
import reference_q1 as q1
import reference_q2 as q2
P=Path(__file__).resolve().parents[1]
(P/'verification').mkdir(exist_ok=True)
def read(name):
 with (P/'source_data'/name).open() as f:return list(csv.DictReader(f))
def close(a,b,tol=1e-10):assert math.isclose(float(a),float(b),abs_tol=tol,rel_tol=tol),(a,b)
r=q1.calculate(P/'source_data');actual=read('q1_district_diversity.csv')
assert len(actual)==len(r['summary'])==18
lookup={x['district_name']:x for x in r['summary']}
for x in actual:
 expected=lookup[x['district_name']]
 for key in ['facility_records','types_present']:assert int(x[key])==expected[key]
 for key in ['missing_types','dominant_types']:assert x[key]==expected[key],(x,expected)
 for key in ['shannon_h','normalized_diversity','effective_types']:close(x[key],expected[key])
 close(x['dominant_share_pct'],expected['dominant_share_pct'],.005001)
mix=read('q1_type_mix.csv');refmix={(x['district_name'],x['facility_type']):x for x in r['district_type_mix']}
assert len(mix)==144
for x in mix:
 e=refmix[(x['district_name'],x['facility_type'])]
 assert int(x['facility_count'])==e['facility_count']
 assert int(x['district_total'])==e['district_total']
 close(x['p'],e['share_pct']/100)
exceptions=read('q1_assignment_exceptions.csv')
assert {int(x['facility_id']) for x in exceptions}=={601,687}
assert all(int(x['covering_districts'])==0 for x in exceptions)
assert r['strictly_assigned_records']==779
assert not r['make_valid_sensitivity_assignment_changes']
original,sources=q2.read_sources(P/'source_data/Facilities_master_781.csv')
links=q2.compute_links(sources);summary,thresholds=q2.aggregate(links)
checks=[]
for filename,expected,keys in [('q2_facility_links.csv',links,('source_facility_id',)),('q2_direction_summary.csv',summary,('source_facility_type',)),('q2_threshold_coverage.csv',thresholds,('source_facility_type','threshold_m'))]:
 check=q2.check_sql_csv(P/'source_data'/filename,expected,keys)
 check['csv']='source_data/'+filename
 checks.append(check)
assert len(links)==422
for typ in q2.OPPOSITE:
 a=[x for x in thresholds if x['source_facility_type']==typ]
 a.sort(key=lambda x:x['threshold_m'])
 assert a[0]['within_threshold_count']<=a[1]['within_threshold_count']
 assert all(x['within_threshold_count']+x['outside_threshold_count']+x['no_measured_nearest_count']==x['source_record_count'] for x in a)
report={'status':'PASS','verification_date':datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat(),'q1':{'district_rows_verified':18,'district_type_cells_verified':144,'input_facilities':781,'strict_matches':779,'exceptions':exceptions,'raw_geometry_issues':r['invalid_district_geometries'],'assignment_changes_after_repair':r['make_valid_sensitivity_assignment_changes'],'numeric_tolerance':1e-10},'q2':{'links_verified':422,'checks':checks,'threshold_monotonicity':'PASS','distance_tolerance_m':q2.DISTANCE_CHECK_TOLERANCE_M},'methods':'Independent CSV path with Shapely and pyproj.Geod; these can share underlying GEOS/geodesic algorithms with PostGIS.'}
(P/'verification/data_validation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print(json.dumps(report,indent=2,ensure_ascii=False))
