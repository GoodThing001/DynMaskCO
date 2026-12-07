"""Artificial decision and activation cases; no route evaluation or transport."""
import copy
import csv
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'online'))
import report


def blocks(phase='dev', gain=40, timing=20):
    matrix = list(csv.DictReader((ROOT / 'online' / f'matrix_{phase}.csv').open()))
    result = {}
    for row in matrix:
        key = row['geometry'], row['case'], int(row['block_seed'])
        result.setdefault(key, {})[row['arm']] = {
            'U': 0 if row['arm'] == 'ALNS' else gain - timing if row['arm'] == 'RESET_BOTH' else gain}
    return result


results = []
def expect(name, phase, data, outcome, failed_check=None):
    try:
        actual = report.decision(phase, data)
    except ValueError:
        assert outcome == 'ValueError', name
    else:
        assert actual['decision'] == outcome, (name, actual['decision'])
        if failed_check:
            assert actual['checks'][failed_check] is False, name
    results.append({'case': name, 'status': 'PASS'})


expect('dev_positive', 'dev', blocks(), 'RUN_CONFIRMATION')
expect('dev_mean_failure', 'dev', blocks(gain=20), 'STOP_DEVELOPMENT', 'alns_mean')
expect('dev_timing_failure', 'dev', blocks(timing=5), 'STOP_DEVELOPMENT', 'feedback_mean')
data = blocks()
for key, arms in data.items():
    gain = -5 if key[2] == 17100 else 100
    arms['SELECTED']['U'] = gain
    arms['RESET_BOTH']['U'] = gain - 20
expect('dev_one_negative_seed', 'dev', data, 'STOP_DEVELOPMENT', 'each_seed_positive')
data = blocks()
first = sorted({key[0] for key in data})[0]
for key, arms in data.items():
    if key[0] == first:
        arms['RESET_BOTH']['U'] = arms['SELECTED']['U'] + 30
expect('dev_timing_worst_failure', 'dev', data, 'STOP_DEVELOPMENT', 'feedback_worst')
data = blocks()
geometries = sorted({key[0] for key in data})
for key, arms in data.items():
    gain = 60 if key[0] in geometries[:7] else -5
    arms['SELECTED']['U'] = gain
    arms['RESET_BOTH']['U'] = gain - 20
expect('dev_geometry_count_failure', 'dev', data, 'STOP_DEVELOPMENT', 'alns_geometries')
data = {key: arms for key, arms in blocks().items() if key[2] != 17102}
expect('dev_missing_seed', 'dev', data, 'ValueError')
data = blocks()
del data[next(iter(data))]['RESET_BOTH']
expect('dev_missing_arm', 'dev', data, 'ValueError')
expect('confirm_positive', 'confirm', blocks('confirm'), 'CONFIRMATION_SUPPORTED')
expect('confirm_zero_timing', 'confirm', blocks('confirm', timing=0), 'STOP_CONFIRMATION', 'feedback_mean')
data = blocks('confirm')
geometries = sorted({key[0] for key in data})
for key, arms in data.items():
    gain = 100 if key[0] in geometries[:7] else -220
    arms['SELECTED']['U'] = gain
    arms['RESET_BOTH']['U'] = gain - 20
expect('confirm_interval_failure', 'confirm', data, 'STOP_CONFIRMATION', 'alns_interval')

for phase, count, geos in [('dev', 99, 11), ('confirm', 81, 9)]:
    matrix = list(csv.DictReader((ROOT / 'online' / f'matrix_{phase}.csv').open()))
    paired = blocks(phase)
    assert len(matrix) == count and len(paired) == geos * 3
    assert len({key[0] for key in paired}) == geos
    assert all(set(arms) == {'ALNS', 'RESET_BOTH', 'SELECTED'} for arms in paired.values())
    assert all(len({key[2] for key in paired if key[0] == geo}) == 3 for geo in {key[0] for key in paired})
    assert not any('n195' in row['geometry'] for row in matrix)
    stage = json.loads((ROOT / 'online/budget_request.json').read_text())['stages'][phase]
    for key in ('prep_strict', 'core_strict', 'post_closing_strict', 'independent', 'forward_attempts'):
        total = stage['load_limits'].get(key, 0) + sum(
            stage[part][row['arm']].get(key, 0)
            for row in matrix for part in ('cell_limits', 'post_limits'))
        assert total == stage['pools'][key], (phase, key)
    results.append({'case': phase + '_matrix_and_request_pools', 'status': 'PASS'})

spec = importlib.util.spec_from_file_location('review_online_dispatch', ROOT / 'online/dispatch.py')
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)
with tempfile.TemporaryDirectory(prefix='decision_review_') as temp:
    base = Path(temp)
    here = base / 'online'
    (here / 'dev').mkdir(parents=True)
    (base / 'mechanism/probe').mkdir(parents=True)
    fixtures = {
        base / 'mechanism/probe/summary.json': {'status': 'COMPLETE', 'decision': 'RUN_DEVELOPMENT', 'selected': 'ARCHIVE_ONLY'},
        here / 'selected.json': {'component': 'FULL', 'feedback': 'ARCHIVE_ONLY'},
        here / 'local_acceptance.json': {'status': 'PASS'},
        here / 'dev/summary.json': {'status': 'COMPLETE', 'decision': 'RUN_CONFIRMATION'},
        here / 'locked_modules.json': ['candidate.py'],
    }
    for path, value in fixtures.items():
        path.write_text(json.dumps(value))
    (here / 'candidate.py').write_text('version = 1\n')
    (here / 'dev/candidate.py').write_text('version = 1\n')
    controller.HERE = here
    controller.activation_checks('confirm')
    results.append({'case': 'confirm_locked_activation', 'status': 'PASS'})
    (here / 'candidate.py').write_text('version = 2\n')
    try:
        controller.activation_checks('confirm')
    except RuntimeError as exc:
        assert 'unchanged' in str(exc)
    else:
        raise AssertionError('Changed locked recipe admitted confirmation')
    results.append({'case': 'confirm_lock_mismatch_blocked', 'status': 'PASS'})
    (here / 'dev/summary.json').write_text(json.dumps({'status': 'COMPLETE', 'decision': 'STOP_DEVELOPMENT'}))
    try:
        controller.activation_checks('confirm')
    except RuntimeError as exc:
        assert 'all gates' in str(exc)
    else:
        raise AssertionError('Stopped development admitted confirmation')
    results.append({'case': 'stopped_development_blocks_confirmation', 'status': 'PASS'})

output = {'status': 'PASS', 'tests': results, 'route_evaluations': 0, 'server_connections': 0}
(ROOT / 'review_decisions_result.json').write_text(json.dumps(output, indent=2) + '\n')
print(json.dumps(output))
