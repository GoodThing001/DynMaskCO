"""Metadata-only paired geometry aggregation and the single predeclared stage rule."""
from collections import defaultdict
import math
import statistics


def mean(values):
    return statistics.fmean(values)


def stage_report(matrix, records, *, stage, accounting_closed):
    expected = {r['id']: r for r in matrix if r['stage'] == stage}
    if not expected:
        raise ValueError('empty declared stage')
    observed = {}
    for r in records:
        if r['id'] not in expected:
            raise ValueError('unexpected or cross-stage result')
        if r['id'] in observed:
            raise ValueError('duplicate result identity')
        observed[r['id']] = r
    missing = sorted(set(expected) - set(observed))
    if missing:
        return dict(status='NOT_COMPLETE', missing=missing, decision=None)
    bad = []
    for key, r in observed.items():
        if (r['status'] != 'COMPLETE' or r['audit_complete'] is not True or
                r['credited_seconds'] != 60 or r['accepted_after_deadline'] != 0 or
                not math.isfinite(r['U'])):
            bad.append(key)
    if bad or accounting_closed is not True:
        return dict(status='NOT_COMPLETE', invalid=bad,
                    accounting_closed=accounting_closed, decision=None)
    lookup = {}
    for key, m in expected.items():
        identity = (m['case'], str(m['search_seed']), str(m['training_repeat']), m['arm'])
        if identity in lookup:
            raise ValueError('duplicate paired matrix key')
        lookup[identity] = observed[key]['U']

    def difference(reference, *, only_rep=None):
        by_case_rep = defaultdict(list)
        geometry_of = {}
        for key, m in expected.items():
            if m['arm'] != 'S_H':
                continue
            rep = str(m['training_repeat'])
            if only_rep is not None and rep != str(only_rep):
                continue
            ref_rep = '' if reference == 'ALNS' else rep
            ref = lookup[(m['case'], str(m['search_seed']), ref_rep, reference)]
            by_case_rep[m['case'], rep].append(observed[key]['U'] - ref)
            geometry_of[m['case']] = m['geometry']
        by_case = defaultdict(list)
        for (case, rep), values in by_case_rep.items():
            by_case[case].append(mean(values))
        by_geometry = defaultdict(list)
        for case, values in by_case.items():
            by_geometry[geometry_of[case]].append(mean(values))
        geometry = {g: mean(values) for g, values in sorted(by_geometry.items())}
        return dict(geometry=geometry, macro=mean(geometry.values()),
                    positive_geometries=sum(v > 1e-7 for v in geometry.values()),
                    worst_geometry=min(geometry.values()))

    comparisons = {ref: difference(ref) for ref in ('B', 'S_D', 'ALNS')}
    hb, hd, ha = (comparisons[k] for k in ('B', 'S_D', 'ALNS'))
    if stage == 'A':
        checks = dict(H_minus_B_ge_25=hb['macro'] >= 25,
                      every_train_geometry_positive=all(v > 0 for v in hb['geometry'].values()),
                      H_minus_D_positive=hd['macro'] > 0,
                      matrix_audit_accounting_complete=True)
        by_rep = {'0': hb}
    elif stage == 'B':
        if len(hb['geometry']) != 4:
            raise ValueError('historical review requires exactly four declared geometries')
        repeats = sorted({str(m['training_repeat']) for m in expected.values()
                          if m['arm'] == 'S_H'})
        if repeats != ['0', '1', '2']:
            raise ValueError('all three frozen training repeats required')
        by_rep = {rep: difference('B', only_rep=rep) for rep in repeats}
        checks = dict(H_minus_B_ge_25=hb['macro'] >= 25,
                      H_minus_ALNS_ge_25=ha['macro'] >= 25,
                      B_positive_geometries_ge_3=hb['positive_geometries'] >= 3,
                      ALNS_positive_geometries_ge_3=ha['positive_geometries'] >= 3,
                      B_worst_ge_minus25=hb['worst_geometry'] >= -25,
                      ALNS_worst_ge_minus25=ha['worst_geometry'] >= -25,
                      every_repeat_H_minus_B_positive=all(r['macro'] > 0 for r in by_rep.values()),
                      H_minus_D_positive=hd['macro'] > 0,
                      matrix_audit_accounting_complete=True)
    else:
        raise ValueError('unknown stage')
    passed = all(checks.values())
    return dict(status='COMPLETE', comparisons=comparisons, by_training_repeat=by_rep,
                checks=checks, gate_passed=passed,
                decision=('ELIGIBLE_FOR_AUTHORIZED_STAGE_B' if stage == 'A' else
                          'DEVELOPMENT_CANDIDATE_ONLY') if passed else 'STOP_ECONOMIC_SPLIT_RULE',
                geometry_weighting='search repeats, training repeats, case windows, then equal geometry')
