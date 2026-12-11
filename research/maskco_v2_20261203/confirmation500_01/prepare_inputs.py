"""Admit raw XLTW-Test mothers to the frozen 500-customer cold-chain task."""

from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V2 = HERE.parent
STUDIES = HERE.parent.parent / 'paper_preparation_20261023/bottleneck_plan'
sys.path[:0] = [str(V2/'round153'), str(V2/'round142'),
               str(ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'),
               str(STUDIES/'maskco_heatmap_calibration_20261119')]
from native_size import ProjectionTask, specialize
from prepare_holdouts import gh, xtw
from profit_core import nearest_neighbour_witness
from publication_model_v1_strict import load_config
from runner import write

N = 500
STRATA = {'XLTW1000': (1000, 2000), 'XLTW2000': (2000, 4000)}
ARCHIVE = HERE/'XLTW-Test.7z'
ORIGIN = 'https://galgos.inf.puc-rio.br/cvrplib/uploads/files/vrptw_challenge/XLTW-Test.7z'


def points(rows):
    return Counter(tuple(r[1:3]) for r in rows)


def history():
    result = {}
    originals = {}
    for path in STUDIES.rglob('XTW-n*.vrp'):
        originals.setdefault(path.name, path)
    for name, path in sorted(originals.items()):
        rows = xtw(path.read_bytes())[2][1:]
        result[name] = points(rows)
        result[name + '#first100'] = points(rows[:100])
    gh_root = STUDIES/'unified_external_20261120/new_panel/raw'
    sources = [STUDIES/'maskco_cross_dataset_20261119/sources/homberger200.zip',
               *(gh_root / f'homberger{n}.zip' for n in (400, 600, 800, 1000))]
    for source in sources:
        with ZipFile(source) as archive:
            for name in archive.namelist():
                if not re.fullmatch(r'(?:C|R|RC)[12]_[0-9]+_[0-9]+\.TXT', Path(name).name.upper()):
                    continue
                rows = gh(archive.read(name))[1][1:]
                result[name] = points(rows)
                result[name + '#first100'] = points(rows[:100])
    return result


def overlap(candidate, references):
    size = candidate.total()
    best = (0., 0, '', 0)
    for name, other in references.items():
        limit = min(size, other.total())
        count = (candidate & other).total()
        best = max(best, (count/limit, count, name, limit))
    ratio, count, case, denominator = best
    return dict(fraction=ratio, count=count, matched=case, smaller=denominator)


def make_row(filename, raw, source):
    title, capacity, rows = xtw(raw)
    if title+'.vrp' != filename or [r[0] for r in rows] != list(range(len(rows))) or len(rows) <= N:
        raise ValueError(f'Official member differs from its published name: {filename}')
    scale = 1440/rows[0][5]
    nodes = [[i, r[1]*scale, r[2]*scale, 20000*r[3]/capacity, r[4]*scale, r[5]*scale, r[6]*scale]
             for i, r in enumerate(rows[:N+1])]
    group = f'xltw_test_n{len(rows)}'
    condition = dict(profile='main_Product1', minimum_quality=.8, value_multiplier=1,
                     customer_count=N, fleet_limit=N)
    original = dict(case=f'{group}_p500', role='independent_confirmation', source='XLTW-Test',
                    member=filename, archive=ORIGIN, raw_customer_count=len(rows)-1,
                    selected_author_ids=[1, N+1], depot_author_id=1,
                    customer_author_ids=[2,N+1], original_capacity=capacity,
                    original_horizon=rows[0][5], stratum=source, condition=condition)
    return (dict(case=original['case'], N=N, source=source, mother=group, nodes=nodes,
                 config=load_config(), condition=condition, original=original), rows)


def initial(task):
    witness = specialize(nearest_neighbour_witness,
                         [('range(1, 101)', f'range(1, {N+1})')],
                         nearest_neighbour_witness.__globals__.copy())
    return tuple(r.route for r in witness(task.model, True))


def admit():
    prior = history()
    selected, decisions = [], []
    seen = prior.copy()
    names = subprocess.check_output(['tar', '-tf', str(ARCHIVE)], encoding='utf-8').splitlines()
    names = sorted((x for x in names if re.fullmatch(r'XLTW-Test-n\d+\.vrp', x)),
                   key=lambda s: int(re.search(r'\d+',s).group()))
    for group, (lo, hi) in STRATA.items():
        accepted = 0
        for name in names:
            dimension = int(re.search(r'\d+', name).group())
            if not lo <= dimension-1 < hi:
                continue
            raw = subprocess.check_output(['tar', '-xOf', str(ARCHIVE), name])
            row, nodes = make_row(name, raw, group)
            whole, projection = points(nodes[1:]), points(nodes[1:N+1])
            overlaps = dict(full=overlap(whole, seen), projected=overlap(projection, seen))
            detail = dict(case=row['case'], member=name, source=group, overlap=overlaps)
            decisions.append(detail)
            if max(v['fraction'] for v in overlaps.values()) > .10:
                detail['status'] = 'excluded_overlap'
                continue
            task = ProjectionTask(row)
            bad = [i for i in range(1, N+1) if not task.route((i,)).feasible]
            if bad:
                detail.update(status='excluded_infeasible_singleton', failed=bad)
                continue
            row['initial_routes'] = initial(task)
            row['initial_U'] = task.evaluate(row['initial_routes'], audit=True)['net_benefit_U']
            selected.append(row)
            detail.update(status='admitted', singleton_feasible=N, initial_U=row['initial_U'])
            seen[name] = whole
            seen[name + '#first500'] = projection
            accepted += 1
            print(name, group, len(row['initial_routes']), overlaps, flush=True)
            if accepted == 8:
                break
        if accepted != 8:
            raise ValueError(f'The admitted source list is incomplete in {group}')
    write(HERE/'panel.json', selected)
    write(HERE/'ADMISSION.json', dict(status='PASS', historical_geometries_checked=len(prior),
                                     chosen=[r['original'] for r in selected], decisions=decisions))


if __name__ == '__main__':
    admit()
