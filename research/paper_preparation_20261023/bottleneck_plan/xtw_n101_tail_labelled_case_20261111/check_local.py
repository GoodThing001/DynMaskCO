"""Artificial mapping and real external-entry acceptance without route scoring."""
from collections import Counter
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import py_compile
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())


def main():
    from xtw_adapter import mapped_source
    checks = []
    with tempfile.TemporaryDirectory(prefix='t_', dir=HERE) as temp:
        tmp = Path(temp)
        lines = ['NAME : XTW-n101', 'DIMENSION : 101', 'CAPACITY : 634', 'NODE_COORD_SECTION']
        lines += [f'{i} {i} {2*i}' for i in range(1, 102)]
        lines += ['DEMAND_SECTION'] + [f'{i} {0 if i==1 else 7}' for i in range(1, 102)]
        lines += ['SERVICE_TIME_SECTION'] + [f'{i} {0 if i==1 else 21}' for i in range(1, 102)]
        lines += ['TIME_WINDOW_SECTION'] + [f'{i} 0 3498' for i in range(1, 102)] + ['EOF']
        source = tmp / 'artificial.vrp'
        source.write_text('\n'.join(lines), encoding='utf-8')
        data = mapped_source(source)
        assert data['nodes'][100][0] == 100
        assert math.isclose(data['nodes'][2][3], 7*20000/634)
        assert data['nodes'][0][5] == 1440
        assert math.isclose(data['nodes'][2][6], 21*1440/3498)
        assert math.isclose(math.dist(data['nodes'][1][1:3], data['nodes'][2][1:3]), math.sqrt(5)*1440/3498)
        checks.append('artificial exact mapping, IDs, variable service and unrounded Euclidean distance')
        scripts = ROOT / '_ofs01/recovered/source/C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
        sys.path.insert(0, str(scripts))
        import experiment_scope as policy
        import xtw_adapter
        raw = json.dumps(data).encode()
        (tmp / 'derived_instance.json').write_bytes(raw)
        plan = dict(paths=dict(workspace=str(tmp)), derived_sha256=hashlib.sha256(raw).hexdigest(),
                    derived_geometry_sha256='artificial')
        xtw_adapter.install(plan)
        import profit_core
        scope = policy.Scope.from_dict(dict(schema='static-profit-scope-v1', status='ACTIVE_ACCESS_POLICY',
             scope_id='LOCAL_ARTIFICIAL_SCOPE', allowed=[dict(case=xtw_adapter.CASE, fold=0, role='validation')],
             operations=['initialize','search','infer','warmup'], artifacts=[]))
        with policy.restricted_scope(scope):
            task = profit_core.ProfitTask(xtw_adapter.CASE, fold=0, role='validation')
            assert task.identity()['role'] == 'validation'
            assert task.ins['nodes'] == data['nodes']
            assert task.c['routing']['capacity_kg'] == 20000
            assert task.model.minimum == .8
            rejected = 0
            for case, role in [(xtw_adapter.CASE,'train'),(xtw_adapter.CASE,'test'),('other_external','validation')]:
                try: profit_core.ProfitTask(case, fold=0, role=role)
                except (ValueError, policy.ScopeViolation): rejected += 1
            assert rejected == 3
        checks.append('actual task/scope adapter accepts only declared external validation; train/test/unknown rejected')
        spec = importlib.util.spec_from_file_location('case_worker_check', HERE / 'pilot_worker.py')
        worker = importlib.util.module_from_spec(spec); spec.loader.exec_module(worker)
        locked = json.loads((HERE / 'protocol_lock.json').read_text())
        worker.ARMS = tuple(locked['arms'])
        budget = worker.budget(locked['cells'])
        assert budget['limits'] == locked['limits']
        assert len(locked['cells']) == 50
        assert len({c['id'] for c in locked['cells']}) == 50
        order = Counter((i%5,c['arm']) for i,c in enumerate(locked['cells']))
        assert set(order.values()) == {2}
        checks.append('actual worker pool derivation and balanced unique 50-cell matrix')
        for file in HERE.glob('*.py'):
            py_compile.compile(str(file), cfile=str(tmp / (file.stem+'.pyc')), doraise=True)
        checks.append('actual local entries and deployed modules compile; bytecode confined to artificial temp directory')
    result = dict(status='LOCAL_ACCEPTANCE', checks=checks, count=len(checks),
                  route_evaluations=0, forwards=0, weights_loaded=0, remote_connections=0)
    with (HERE / 'LOCAL_ACCEPTANCE.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
