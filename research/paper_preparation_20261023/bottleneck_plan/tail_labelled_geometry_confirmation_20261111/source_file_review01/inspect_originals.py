"""Inspect published fields and spatial identity without evaluating a route."""
from collections import Counter
from fractions import Fraction
from functools import reduce
from itertools import combinations
from math import gcd, lcm
from pathlib import Path
import csv
import json
import re

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
EXT = ROOT / 'C-VRP_Cold-chainVehicleRoutingProblem'


def shape_spectrum(points):
    """Exact squared-distance ratios, invariant to similarity and reindexing."""
    xy = [[Fraction(str(x)), Fraction(str(y))] for x, y in points]
    scale = lcm(*(v.denominator for pair in xy for v in pair))
    ints = [(int(x * scale), int(y * scale)) for x, y in xy]
    squares = sorted((x - u) ** 2 + (y - v) ** 2
                     for (x, y), (u, v) in combinations(ints, 2))
    return tuple(Fraction(s, squares[-1]) for s in squares)


def read_xtw():
    lines = (HERE / 'originals/XTW-n101.vrp').read_text().splitlines()
    fields, sections = {}, {}
    section = None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.endswith('_SECTION'):
            section = line
            sections[section] = []
        elif section and line not in ('EOF', '-1'):
            sections[section].append(line.split())
        elif not section and ':' in line:
            key, value = line.split(':', 1)
            fields[key.strip()] = value.strip()
    return fields, sections


def old_geometries():
    manifest = json.loads((EXT / 'results/static_delivery/publication_protocol_v1_preflight_20261021/dataset_manifest.json').read_text())
    representatives = {}
    for record in manifest['files']:
        representatives.setdefault(record['geometry_sha256'], record)
    result = []
    for record in representatives.values():
        path = EXT / record['path']
        rows = [line.split() for line in path.read_text().splitlines() if line.strip()]
        customers = [row for row in rows if int(row[0]) != 0]
        result.append((record['name'], shape_spectrum([(r[1], r[2]) for r in customers])))
    return result


def main():
    fields, sections = read_xtw()
    table = pq.read_table(HERE / 'originals/svrp_original.parquet')
    records = table.to_pylist()
    hundred = [row for row in records if re.search(r'_(100)_', row['subset_name'])]
    old = old_geometries()
    xtw_xy = [(r[1], r[2]) for r in sections['NODE_COORD_SECTION']][1:]
    xtw_spectrum = shape_spectrum(xtw_xy)
    spatial_rows = []
    groups = []
    for row in hundred:
        # The published subset identity declares depot count; zero demand is
        # recorded separately because it can also occur at a declared customer.
        depots = 2 if 'multi_depot' in row['subset_name'] or 'depots_equal_city' in row['subset_name'] else 1
        points = row['locations'][depots:]
        if len(points) != 100:
            raise ValueError('Published 100-customer shape differs: ' + row['subset_name'])
        signature = shape_spectrum(points)
        exact_group = next((i for i, (_, xy) in enumerate(groups)
                            if sorted(map(tuple, points)) == xy), None)
        if exact_group is None:
            exact_group = len(groups)
            groups.append((row['subset_name'], sorted(map(tuple, points))))
        same_old = [name for name, old_sig in old if signature == old_sig]
        zero_customers = [i for i in range(depots, len(row['demands'])) if row['demands'][i] == 0]
        spatial_rows.append(dict(subset=row['subset_name'], instance_id=row['instance_id'],
            declared_depots=depots, customers=len(points), geometry_group=exact_group,
            zero_demand_customer_count=len(zero_customers), zero_demand_customer_ids=zero_customers,
            vehicle_capacities=row['vehicle_capacities'], num_vehicles=row['num_vehicles'],
            old_shape_spectrum_matches=same_old, xtw_shape_spectrum_match=signature == xtw_spectrum))
    # Count shape-equivalence classes independently of exact-coordinate groups.
    signatures = []
    for _, xy in groups:
        signature = shape_spectrum(xy)
        if signature not in signatures:
            signatures.append(signature)
    sizes = sorted(set(int(n) - 1 for n in re.findall(r'XTW-n(\d+)', (HERE / 'xtw_generation.pdf.txt').read_text())))
    summary = {
        'review_kind': 'schema, units evidence and coordinate identity only; no route evaluation',
        'xtw': {'header': fields, 'customers': len(xtw_xy),
            'depot_window': sections['TIME_WINDOW_SECTION'][0],
            'demand_sum': sum(int(r[1]) for r in sections['DEMAND_SECTION'][1:]),
            'service_min_max': [min(int(r[1]) for r in sections['SERVICE_TIME_SECTION'][1:]), max(int(r[1]) for r in sections['SERVICE_TIME_SECTION'][1:])],
            'old_shape_spectrum_matches': [name for name, sig in old if sig == xtw_spectrum],
            'dataset_instance_count': len(sizes), 'exact_100_customer_instances': sizes.count(100),
            'customers_100_through_199': [n for n in sizes if 100 <= n <= 199]},
        'svrp': {'revision': json.loads((HERE / 'originals/svrp_hf_metadata.json').read_text())['sha'],
            'rows': table.num_rows, 'columns': table.column_names, 'schema': str(table.schema),
            'subsets': dict(Counter(r['subset_name'] for r in records)),
            'rows_with_time_window_field': sum('time_windows' in r for r in records),
            'rows_with_service_field': sum(any('service' in k for k in r) for r in records),
            'rows_with_time_matrix': sum('time_matrix' in r for r in records),
            'hundred_customer_rows': len(hundred), 'hundred_customer_coordinate_groups': len(groups),
            'hundred_customer_shape_spectrum_groups': len(signatures),
            'declared_tw_100_rows': sum(r['subset'].startswith('twvrp') for r in spatial_rows),
            'declared_tw_single_100_coordinate_groups': len({r['geometry_group'] for r in spatial_rows if r['subset'] == 'twvrp_100_single_depot'}),
            'declared_tw_single_100_zero_demand_rows': sum(r['zero_demand_customer_count'] > 0 for r in spatial_rows if r['subset'] == 'twvrp_100_single_depot'),
            'shape_matches_old_four': sum(bool(r['old_shape_spectrum_matches']) for r in spatial_rows)},
        'geometry_test': {'scope': '100 declared customer coordinates, excluding declared depots',
            'old_representatives': [name for name, _ in old],
            'method': 'exact rational sorted pairwise squared distances normalized by largest squared distance',
            'interpretation': 'different spectra exclude similarity by translation, rotation, reflection, uniform scale and permutation; equal spectra alone do not prove geometric equivalence',
            'ancestry_or_statistical_independence_certification': False,
            'performance_or_feasibility_evaluation': False},
    }
    (HERE / 'original_file_findings.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (HERE / 'svrp_100_geometry_records.json').write_text(json.dumps(spatial_rows, indent=2) + '\n', encoding='utf-8')
    with (HERE / 'svrp_100_geometry_records.csv').open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.DictWriter(target, fieldnames=list(spatial_rows[0]))
        writer.writeheader()
        writer.writerows(spatial_rows)
    print(json.dumps({k: summary[k] for k in ('xtw',)}, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in summary['svrp'].items() if k not in ('schema', 'subsets')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
