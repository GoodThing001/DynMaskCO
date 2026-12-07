"""Read the eight locked records and check sequence membership; no scoring."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / 'research/paper_preparation_20261023/bottleneck_plan/post_ER_review_20261026/archived_contexts8_DRAFT.json'


def directed_set(routes):
    return sorted(tuple(route) for route in routes)


def main():
    original = json.loads(SOURCE.read_text(encoding='utf-8'))
    assert original['count'] == len(original['contexts']) == 8
    evidence = []
    for context in original['contexts']:
        name, line = context['archived_candidate'].rsplit(':', 1)
        line = int(line)
        baseline = None
        with (ROOT / name).open(encoding='utf-8') as stream:
            for number, text in enumerate(stream, 1):
                record = json.loads(text)
                if number == line:
                    baseline = record
                    break
        cell_path = (ROOT / name).parent.parent / 'cells' / (Path(name).stem + '.json')
        cell = json.loads(cell_path.read_text(encoding='utf-8'))
        source = next(item for item in cell['history'] if item['iteration'] == context['source_incumbent_iteration'])
        attempt = next(item for item in cell['attempts'] if item['iteration'] == context['reconstruction_iteration'])
        assert attempt['within_budget'] is True and attempt['started_s'] >= 30
        assert attempt['removed'] == context['removed']
        assert baseline is not None, context['id']
        assert baseline['kind'] == 'candidate'
        assert baseline['reconstruction'] == context['reconstruction_iteration']
        assert source['score']['independently_audited'] is True
        assert directed_set(source['routes']) == directed_set(context['before_routes'])
        assert source['score']['net_benefit_U'] == context['baseline_complete_U']
        assert baseline['score']['net_benefit_U'] == context['baseline_complete_U']
        removed = set(context['removed'])
        assert len(removed) == len(context['removed']) == 10
        assert context['role'] == 'fold0/train'
        before = context['before_routes']
        assert sorted(i for route in before for i in route) == list(range(1, 101))
        assert sorted(i for route in baseline['routes'] for i in route) == list(range(1, 101))
        skeletons = [(j, tuple(i for i in route if i not in removed)) for j, route in enumerate(before)]
        skeletons = [(j, route) for j, route in skeletons if route]
        expected = sorted(route for _, route in skeletons)
        projections = [tuple(i for i in route if i not in removed) for route in baseline['routes']]
        assert sorted(route for route in projections if route) == expected
        assert directed_set(baseline['routes']) == directed_set(before)
        assert len(baseline['routes']) <= 100
        evidence.append(dict(
            id=context['id'], case=context['case'], archive_seed=context['seed'], fold=0, role='train',
            removed=context['removed'], original_route_count=len(before),
            nonempty_skeleton_count=len(skeletons), dropped_empty_skeletons=len(before)-len(skeletons),
            maximum_new_routes=min(10, 100-len(skeletons)),
            skeletons=[dict(source_route_index=j, retained_order=list(route)) for j, route in skeletons],
            baseline_complete_U=context['baseline_complete_U'],
            baseline_source=context['archived_candidate'],
            audited_source=f"{cell_path.relative_to(ROOT).as_posix()}#history/iteration={context['source_incumbent_iteration']}",
            source_incumbent_iteration=context['source_incumbent_iteration'],
            baseline_reconstruction=context['reconstruction_iteration'],
            coverage_and_directed_projection='PASS_ARCHIVE_ONLY',
            baseline_equals_audited_source_directed_routes=True,
            baseline_record_independently_audited_flag=baseline['score']['independently_audited'],
            audit_basis='identical directed routes to the archived audited incumbent; no new route audit',
        ))
    report = dict(status='PASS_ARCHIVE_MEMBERSHIP_8', source=str(SOURCE.relative_to(ROOT)),
                  contexts=evidence, calls=dict(instance_loads=0, weight_loads=0, forwards=0,
                  route_evaluations=0, solver_calls=0, training_updates=0, searches=0),
                  statement='Sequence/archival identity only. No new feasibility or money recomputation.')
    with (OUT / '归档归属审查.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    fields = ['id','case','archive_seed','original_route_count','nonempty_skeleton_count',
              'dropped_empty_skeletons','maximum_new_routes','baseline_complete_U',
              'baseline_source','audited_source','coverage_and_directed_projection']
    with (OUT / '锁定八上下文.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(evidence)
    print(json.dumps({'status': report['status'], 'contexts': len(evidence), 'calls': report['calls']}))


if __name__ == '__main__':
    main()
