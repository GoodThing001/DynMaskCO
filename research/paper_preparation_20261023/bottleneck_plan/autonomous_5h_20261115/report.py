from collections import defaultdict
from statistics import fmean
import online_report_base as base


def decision(phase,blocks):
    metrics={a:base.stats(base.comparisons(blocks,'EJECTION',a)) for a in ('ALNS','E0')}
    alns,control=metrics['ALNS'],metrics['E0']
    confirm=phase=='confirm'
    checks=dict(alns_mean=alns['mean']['U']>=25,
        alns_geometries=alns['improved']>=(7 if confirm else 8),
        operator_mean=control['mean']['U']>=15,
        operator_geometries=control['improved']>=6,
        operator_worst=control['worst']>=-25)
    if confirm:
        checks['alns_interval']=alns['interval'][0]>0
    else:
        checks['old_case_protection']=all(control['by_geometry'][g]['U']>=-25 for g in ('R','RC'))
    name=('CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION') if all(checks.values()) else ('STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT')
    return dict(decision=name,checks=checks,comparisons=metrics)


base.online_decision=decision
close=base.close
