import online_report_base as base


def decision(phase,blocks):
    arms=('ALNS','E0') if phase=='confirm' else ('ALNS',)
    metrics={arm:base.stats(base.comparisons(blocks,'EJECTION',arm)) for arm in arms}
    alns=metrics['ALNS']
    confirm=phase=='confirm'
    checks=dict(alns_mean=alns['mean']['U']>=25,
                alns_geometries=alns['improved']>=(7 if confirm else 8))
    if confirm:
        control=metrics['E0']
        checks.update(alns_interval=alns['interval'][0]>0,
                      best55_mean=control['mean']['U']>=15,
                      best55_geometries=control['improved']>=6,
                      best55_worst=control['worst']>=-25)
    accepted='CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION'
    stopped='STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT'
    return dict(decision=accepted if all(checks.values()) else stopped,
                checks=checks,comparisons=metrics,
                E0_identity='C55_LABELLED_RR_EXPANDED_SWAP2_BEST55')


base.online_decision=decision
close=base.close
