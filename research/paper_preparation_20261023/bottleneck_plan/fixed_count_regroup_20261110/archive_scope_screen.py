"""Classify already audited RC groups by the proposed search domain."""
import csv
import json
from pathlib import Path


def fits_source_orders(sources, targets):
    for target in targets:
        target_members = set(target)
        for source in sources:
            source_members = set(source)
            if [c for c in source if c in target_members] != [c for c in target if c in source_members]:
                return False
    return True


def main():
    directory = Path(__file__).resolve().parents[1] / 'split_endpoint_attribution_20261110'
    for batch in ('rbs', 'ofs', 'rds'):
        with (directory / f'{batch}_rc_route_groups.csv').open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        pairs = {(row['case'], row['seed']) for row in rows if row['row_type'] == 'pair_total'}
        if len(pairs) != 30:
            raise ValueError(f'{batch}: expected 30 archived RC pairs')
        by_count = {2: [], 3: []}
        for row in rows:
            if row['row_type'] != 'group' or row['customer_reassigned'] != 'True':
                continue
            source = json.loads(row['baseline_routes'])
            target = json.loads(row['candidate_routes'])
            count = len(source)
            if count not in by_count or len(target) != count or sum(map(len, source)) > 10:
                continue
            if fits_source_orders(source, target):
                by_count[count].append(row)
        print(batch.upper())
        for count, groups in by_count.items():
            positive = [row for row in groups if float(row['delta_net_benefit_U']) > 1e-7]
            above_one = [row for row in positive if float(row['delta_net_benefit_U']) >= 1]
            peak = max(groups, key=lambda row: float(row['delta_net_benefit_U']))
            print(f'  {count} routes: {len(groups)} in-domain, {len(positive)} positive, '
                  f'{len(above_one)} at least 1 U; peak {float(peak["delta_net_benefit_U"]):.6f} U '
                  f'[{peak["case"]}/{peak["seed"]}/group {peak["group"]}]')


if __name__ == '__main__':
    main()
