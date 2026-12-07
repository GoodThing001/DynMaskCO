"""Frozen ALNS60 comparison for the bounded long-route tail candidate."""
import online_report_base as base


def decision(phase,blocks):
    confirm=phase=='confirm'
    seeds={14900,14901} if confirm else {14800}
    expected=18 if confirm else 11
    if len(blocks)!=expected or any(key[2] not in seeds or set(arms)!={'EJECTION','ALNS'} for key,arms in blocks.items()):
        raise ValueError('All registered paired blocks must be complete')
    metrics=base.stats(base.comparisons(blocks,'EJECTION','ALNS'))
    metrics.update(paired_blocks=len(blocks),paired_seeds=sorted(seeds))
    checks=dict(alns_mean=metrics['mean']['U']>=25,alns_geometries=metrics['improved']>=(7 if confirm else 8))
    if confirm:checks['alns_interval']=metrics['interval'][0]>0
    decision=('CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION') if all(checks.values()) else ('STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT')
    return dict(decision=decision,checks=checks,comparisons={'ALNS':metrics},geometry_count=9 if confirm else 11,seed_count=2 if confirm else 1,independent_confirmation_ablation='NOT_RUN',mechanism_ablation_evidence='DEVELOPMENT_ONLY',excluded_sealed_geometry='XTW-n195')


base.online_decision=decision
close=base.close
