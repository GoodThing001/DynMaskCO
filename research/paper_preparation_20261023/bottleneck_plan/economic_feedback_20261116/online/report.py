"""Registered online gates for one selected feedback mechanism."""
import online_report_base as base


def decision(phase, blocks):
    confirm = phase == 'confirm'
    start = 17200 if confirm else 17100
    seeds = set(range(start, start+3))
    geometries = 9 if confirm else 11
    if (len(blocks) != geometries*3
            or any(k[2] not in seeds or set(arms) != {'ALNS','RESET_BOTH','SELECTED'}
                   for k, arms in blocks.items())):
        raise ValueError('Registered paired blocks incomplete')
    def metrics(data):
        return {name: base.stats(base.comparisons(data, left, right))
                for name,left,right in [('ALNS','SELECTED','ALNS'),
                    ('RESET_BOTH','SELECTED','RESET_BOTH'),
                    ('RESET_ALNS','RESET_BOTH','ALNS')]}
    comparisons = metrics(blocks)
    by_seed = {seed: metrics({k:v for k,v in blocks.items() if k[2] == seed}) for seed in sorted(seeds)}
    alns, reset = comparisons['ALNS'], comparisons['RESET_BOTH']
    checks = dict(alns_mean=alns['mean']['U'] >= 25,
                  alns_geometries=alns['improved'] >= (7 if confirm else 8),
                  each_seed_positive=all(m['ALNS']['mean']['U'] > 0 for m in by_seed.values()),
                  feedback_mean=reset['mean']['U'] > 0 if confirm else reset['mean']['U'] >= 10,
                  feedback_geometries=reset['improved'] >= 6,
                  feedback_worst=reset['worst'] >= -25)
    if confirm:
        checks['alns_interval'] = alns['interval'][0] > 0
    passed = all(checks.values())
    verdict = ('CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION') if passed else (
        'STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT')
    return dict(decision=verdict, checks=checks, comparisons=comparisons, by_seed=by_seed,
                geometry_count=geometries, seed_count=3, method_final=False, publication_ready=False,
                interpretation='net feedback-policy effect under paired 60-second budgets')


base.online_decision = decision
close = base.close
