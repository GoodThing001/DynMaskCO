"""Rebuild the pilot pairs from recovered, fully audited production cells."""
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import fmean

from screen import ARMS

HERE = Path(__file__).resolve().parent
EPS = 1e-7
COMPARATORS = tuple(a for a in ARMS if a != 'TAIL_ACTIVE')
KEYS = ('U', 'quality_loss_U', 'distance_fee_U', 'depot_km', 'internal_km', 'refrigeration_U', 'vehicles')


def read(path):
    if path.suffix == '.gz':
        with gzip.open(path, 'rt', encoding='utf8') as stream:
            return json.load(stream)
    return json.loads(path.read_text(encoding='utf8'))


def endpoint(result):
    score = result['final']
    parts = result['distance_decomposition']
    return dict(U=score['net_benefit_U'], quality_loss_U=score['quality_loss_value_U'],
                distance_fee_U=score['distance_km'], depot_km=parts['roundtrip_depot_km'],
                internal_km=parts['customer_internal_km'], refrigeration_U=score['refrigeration_cost_U'],
                vehicles=score['used_vehicles'])


def main():
    recovered = HERE/'recovered'
    receipt = read(recovered/'recovery.json')
    if not (receipt['exit'] == 0 and receipt['download_verified'] and receipt['inputs_verified']):
        raise ValueError('pilot recovery or exit incomplete')
    out = recovered/'outputs'
    completed = read(out/'completion.json')
    cells = read(HERE/'plan.json')['cells']
    if (completed['status'] != 'COMPLETE' or completed['accounting']['status'] != 'PASS'
            or len(cells) != completed['ledger']['search_starts'] or len(cells) != completed['ledger']['complete']):
        raise ValueError('pilot matrix or fee closure incomplete')
    results, groups = defaultdict(dict), {}
    mechanisms, audit = defaultdict(Counter), Counter()
    for cell in cells:
        cid, arm, case = cell['id'], cell['arm'], cell['case']
        state = read(out/'cells'/cid/'controller.json')
        result = read(out/'cells'/cid/'terminal.json.gz')
        post = read(out/'audit'/f'{cid}_receipt.json')
        if state['status'] != 'COMPLETE' or post['status'] != 'COMPLETE' or not result['final']['independently_audited']:
            raise ValueError('unaudited comparison cell ' + cid)
        if result['anytime']['60']['incumbent']['score'] != result['final']:
            raise ValueError('final score differs from audited 60-second incumbent')
        if arm in results[case]:
            raise ValueError('duplicate result')
        results[case][arm] = result
        groups[case] = cell['geometry']
        stats = mechanisms[arm]
        stats.update(cells=1, outer_s=state['elapsed_s'], online_s=result['timing']['search_finished_s'],
                     base_rebuilds=result['iterations'], post_s=post['elapsed_s'],
                     independently_audited_states=post['states'])
        audit.update(states=post['states'], routes=post['cost']['independent'], wall_s=post['elapsed_s'])
        if arm.startswith('TAIL_'):
            t = result['tail']
            stats.update(t['counts'])
            stats.update(tail_s=t['actual_wall_s'], tail_gain_U=t['gain_U'], tail_accepts=len(t['history']),
                         tail_late=int(t['late']))

    by_geometry, pairs = {}, []
    for g in ('RC', 'R'):
        cases = [c for c in sorted(results) if groups[c] == g]
        if len(cases) != 4 or any(set(results[c]) != set(ARMS) for c in cases):
            raise ValueError('paired pilot incomplete')
        differences = {}
        for arm in COMPARATORS:
            ds = []
            for c in cases:
                active, other = results[c]['TAIL_ACTIVE'], results[c][arm]
                a, b = endpoint(active), endpoint(other)
                row = dict(geometry=g, case=c, comparator=arm, **{k: a[k]-b[k] for k in KEYS})
                if abs(math.fsum(row[k] for k in ('U', 'quality_loss_U', 'distance_fee_U', 'refrigeration_U'))) > EPS:
                    raise ValueError('paired fee decomposition does not close')
                if arm == 'OFS_C':
                    c55 = [h for h in other['history'] if h['elapsed_s'] <= 55][-1]['score']['net_benefit_U']
                    row.update(tail_gain_U=active['tail']['gain_U'],
                               base55_difference_U=active['tail']['base_net_benefit_U']-c55,
                               foregone_C_gain_U=b['U']-c55)
                    if abs(row['U'] - row['tail_gain_U'] - row['base55_difference_U'] + row['foregone_C_gain_U']) > EPS:
                        raise ValueError('timing and trajectory decomposition does not close')
                ds.append(row)
            pairs.extend(ds)
            differences[arm] = dict(mean={k:fmean(r[k] for r in ds) for k in KEYS},
                                    improved=sum(r['U'] > EPS for r in ds), worst=min(r['U'] for r in ds))
        by_geometry[g] = differences
    rc, r = by_geometry['RC'], by_geometry['R']
    checks = dict(rc_C=rc['OFS_C']['mean']['U'] >= 25, rc_improved=rc['OFS_C']['improved'] >= 3,
                  rc_worst=rc['OFS_C']['worst'] >= -25, r_C=r['OFS_C']['mean']['U'] >= -EPS,
                  rc_ORDERED=rc['TAIL_ORDERED']['mean']['U'] > EPS, rc_ONCE=rc['TAIL_ONCE']['mean']['U'] > EPS,
                  both_ALNS=all(g['ALNS']['mean']['U'] > EPS for g in (rc, r)),
                  macro_ALNS=fmean(g['ALNS']['mean']['U'] for g in (rc, r)) >= 25)
    status = dict(status='COMPLETE', decision='ADVANCE_FULL_DEVELOPMENT' if all(checks.values()) else 'STOP_ONLINE_PILOT',
                  checks=checks, geometry=by_geometry, mechanisms=mechanisms, post_audit=audit,
                  elapsed_s=completed['elapsed_s'], counts=completed['accounting']['known_receipt_totals'])
    with (HERE/'paired.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)
    with (HERE/'summary.json').open('x', encoding='utf8') as stream:
        json.dump(status, stream, indent=2, allow_nan=False)
    for g, differences in by_geometry.items():
        print(g, {a: (v['mean']['U'], v['improved'], v['worst']) for a, v in differences.items()})
    print(status['decision'], checks, status['counts'], status['elapsed_s'])


if __name__ == '__main__':
    main()
