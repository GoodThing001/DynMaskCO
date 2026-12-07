"""Read-only delivery review; no training, validation or old-result writes."""
import collections
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from project_paths import WORKSPACE_ROOT as ROOT, configure_imports
configure_imports(('static_profit',))
from profit_core import ProfitTask, verify_research_freeze, fold_definition
from experiment_scope import Scope, restricted_scope

BASE = ROOT / 'CC_Compare/results/ten_methods_20261021'
OUT = BASE / 'review02'
METHODS = ['AttentionModel', 'POMO', 'CaDA', 'DeepACO', 'RouteFinder', 'CaR']

def read(p):
    return json.loads(p.read_text(encoding='utf-8'))

def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()

def main():
    OUT.mkdir(exist_ok=True)
    assert not (OUT/'delivery_review.json').exists(), 'Never overwrite a completed review'
    result = dict(freeze=verify_research_freeze(), manifests=[], cpu=[], gpu=[],
                  new_validation=0, formal_test_enabled=False,
                  review_scope='SHA verification, complete log consistency and stratified strict replay; archived full replay not repeated',
                  strict_solutions_replayed_this_review=0, failures=[])
    for folder, name in [('run02', 'verified_download_manifest.json'),
                         ('run03_gpu_parallel', 'gpu_verified_download_manifest.json')]:
        directory = BASE / folder
        manifest = read(directory / name)['files']
        bad = [n for n, digest in manifest.items()
               if not (directory / 'remote' / n).is_file() or sha(directory / 'remote' / n) != digest]
        result['manifests'].append(dict(path=str(directory / name), files=len(manifest), mismatches=bad))
        result['failures'] += bad
    parent = read(BASE / 'run01/DELIVERY_SHA256.json')['files']
    bad = [n for n, digest in parent.items() if not (ROOT / n).is_file() or sha(ROOT / n) != digest]
    result['parent_run01'] = dict(files=len(parent), mismatches=bad)
    result['failures'] += bad
    # Train only. A small cache bounds memory while retaining independent audit.
    cache = {}
    def replay(row, limit=None):
        identity = row['case']; assert identity['role'] == 'train' and identity['fold'] == 0
        condition = identity['condition']; key = (identity['case'], json.dumps(condition, sort_keys=True))
        if key not in cache:
            if len(cache) >= 6:
                cache.clear()
            cache[key] = ProfitTask(identity['case'], fold=0, role='train', **condition)
        task = cache[key]
        assert task.ins['sha256'] == identity['source_sha256']
        assert task.ins['geometry_sha256'] == identity['geometry_sha256']
        pairs = list(zip(row['routes'], row['scores']))
        assert len(row['routes']) == len(row['scores'])
        for routes, stored in pairs[:limit]:
            actual = task.evaluate(routes, audit=True)
            for k in ['net_benefit_U', 'equivalent_loss_cost_U', 'quality_loss_value_U',
                      'distance_km', 'refrigeration_cost_U', 'minimum_quality', 'used_vehicles']:
                assert math.isclose(actual[k], stored[k], rel_tol=0, abs_tol=1e-7), k
            result['strict_solutions_replayed_this_review'] += 1
    for method in METHODS:
        directory = BASE / 'run02/remote/outputs' / method
        accepted = directory / ('acceptance_adamw_v2a' if method == 'CaDA' else 'acceptance')
        gate = read(accepted / 'train_acceptance_review.json')
        rows = []
        for phase in [accepted, directory / 'train50']:
            p = phase / 'training.jsonl'
            if p.exists():
                with p.open(encoding='utf-8') as f:
                    rows.extend(json.loads(line) for line in f)
        assert [r['update'] for r in rows] == list(range(1, len(rows) + 1))
        identity = read(accepted / 'identity.json')
        order = read(accepted / 'order.json'); panel = identity['training_panel']
        groups = collections.defaultdict(list)
        selected = {}
        for i, row in enumerate(rows):
            item = panel[order[i]]
            assert row['case']['role'] == 'train' and row['case']['fold'] == 0
            assert row['case']['case'] == item['case'] and row['case']['condition'] == item['condition']
            groups[row['epoch']].append(row)
            key = json.dumps(row['case']['condition'], sort_keys=True)
            selected.setdefault(('first', key), row)
            selected[('last', key)] = row
        for row in selected.values():
            replay(row)
        epochs = []
        for epoch, rs in sorted(groups.items()):
            if len(rs) != 228:
                continue
            pairs = {(r['case']['case'], json.dumps(r['case']['condition'], sort_keys=True)) for r in rs}
            assert len(pairs) == 228
            epochs.append(dict(epoch=epoch, mean_sampled_net_benefit_U=statistics.fmean(
                s['net_benefit_U'] for r in rs for s in r['scores']),
                mean_vehicles=statistics.fmean(s['used_vehicles'] for r in rs for s in r['scores'])))
        mismatches = [n for n, digest in identity['source'].items() if sha(ROOT / n) != digest]
        final = rows[-1]
        result['cpu'].append(dict(method=method, updates=final['update'], epochs=final['update']/228,
            accepted=gate['passed'], next_update_exact=read(accepted/'next_update_resume.json')['passed'],
            source_differences_from_live_workspace=mismatches,
            continuation_requires_pinned_snapshot=bool(mismatches),
            complete_epoch_train_means=epochs,
            checkpoint_manifest=read(BASE/'run02/CHECKPOINT_MANIFEST_V2.json')[method]))
        print('Reviewed CPU', method, flush=True)
    gpu = read(BASE / 'run03_gpu_parallel/gpu_training_summary.json')
    for branch in gpu['branches']:
        folder = 'outputs_r2' if branch['revision'] == 'r2' else 'outputs'
        directory = BASE / 'run03_gpu_parallel/remote' / folder / branch['method']
        identity = read(directory/'identity.json'); order = read(directory/'order.json')
        count = 0; selected = {}
        with (directory/'training.jsonl').open(encoding='utf-8') as f:
            for line in f:
                row = json.loads(line); count += 1
                assert row['update'] == count
                item = identity['training_panel'][order[count-1]]
                assert row['case']['case'] == item['case'] and row['case']['condition'] == item['condition']
                assert len(row['routes']) == identity['starts']
                key = json.dumps(row['case']['condition'], sort_keys=True)
                selected.setdefault(('first', key), row); selected[('last', key)] = row
        assert count == branch['updates']
        for row in selected.values():
            # First and last trajectory of the first/last task in every condition.
            for index in [0, len(row['routes'])-1]:
                replay(dict(row, routes=[row['routes'][index]], scores=[row['scores'][index]]))
        result['gpu'].append({k:branch[k] for k in ['method','revision','starts','updates','epochs',
                                                  'acceptance_passed','next_update_exact','status']})
    final = read(BASE/'run02/final_delivery_review.json')
    assert final['cpu_routes_replayed'] == 103997 and final['gpu_routes_replayed'] == gpu['strict_routes_replayed'] == 68848
    assert final['new_validation'] == 0 and not final['formal_test_enabled']
    assert read(BASE/'run02/validation_eligibility.json')['methods'] == []
    result['archived_replay_count'] = final['cpu_routes_replayed'] + final['gpu_routes_replayed']
    workbook = next((BASE/'run02/workbook/outputs/01a15de6').glob('*.xlsx'))
    assert sha(workbook) == final['workbook_sha256']
    with zipfile.ZipFile(workbook) as z:
        assert z.testzip() is None
    result['workbook'] = dict(path=str(workbook), sha256=sha(workbook), zip_integrity=True,
                              content_or_native_Excel_recalculation_repeated=False)
    result['conclusion'] = 'DELIVERY_CONSISTENT_TRAINING_INCOMPLETE_NO_NEW_VALIDATION'
    with (OUT/'delivery_review.json').open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
    assert not result['failures'], result['failures']
    print(json.dumps({k:result[k] for k in ['conclusion','strict_solutions_replayed_this_review',
                                         'archived_replay_count','new_validation','freeze']}))

if __name__ == '__main__':
    with restricted_scope(Scope('comparison-run02-train-only-review',
            frozenset((0, 'train', case) for case in fold_definition(0)['train']))):
        main()
