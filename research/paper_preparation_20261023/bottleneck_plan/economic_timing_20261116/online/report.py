"""Apply registered timing-policy gates to complete paired results."""
from collections import defaultdict
from statistics import fmean
import online_report_base as base


def decision(phase,blocks):
    confirm=phase=='confirm'
    seeds=set(range(16100,16103) if confirm else range(16000,16003))
    geometries=9 if confirm else 11
    if len(blocks)!=geometries*3 or any(k[2] not in seeds or set(arms)!={'ALNS','LATE','INTERLEAVED'} for k,arms in blocks.items()):
        raise ValueError('Registered paired blocks incomplete')
    metrics={name:base.stats(base.comparisons(blocks,left,right)) for name,left,right in (
        ('ALNS','INTERLEAVED','ALNS'),('LATE','INTERLEAVED','LATE'),('LATE_ALNS','LATE','ALNS'))}
    seed_metrics={}
    for seed in sorted(seeds):
        subset={k:v for k,v in blocks.items() if k[2]==seed}
        seed_metrics[seed]={name:base.stats(base.comparisons(subset,left,right)) for name,left,right in (
            ('ALNS','INTERLEAVED','ALNS'),('LATE','INTERLEAVED','LATE'),('LATE_ALNS','LATE','ALNS'))}
    alns,late=metrics['ALNS'],metrics['LATE']
    checks=dict(alns_mean=alns['mean']['U']>=25,
                alns_geometries=alns['improved']>=(7 if confirm else 8),
                each_seed_positive=all(v['ALNS']['mean']['U']>0 for v in seed_metrics.values()),
                timing_mean=late['mean']['U']>0 if confirm else late['mean']['U']>=10,
                timing_geometries=late['improved']>=6,
                timing_worst=late['worst']>=-25)
    if confirm:
        checks['alns_interval']=alns['interval'][0]>0
    passed=all(checks.values())
    return dict(decision=('CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION') if passed else
                         ('STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT'),
                checks=checks,comparisons=metrics,by_seed=seed_metrics,
                geometry_count=geometries,seed_count=3,
                interpretation='net timing-policy effect with unchanged nominal windows and shared operator recipe',
                method_final=False,publication_ready=False)


base.online_decision=decision
close=base.close
