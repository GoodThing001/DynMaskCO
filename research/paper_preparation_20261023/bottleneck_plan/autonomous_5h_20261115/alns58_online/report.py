import online_report_base as base


def decision(phase,blocks):
    arms=('ALNS','E0') if phase=='confirm' else ('ALNS',)
    if phase=='confirm':
        expected={14700:{'EJECTION','ALNS','E0'},14701:{'EJECTION','ALNS'}}
        if len(blocks)!=20 or any(set(values)!=expected.get(key[2],set()) for key,values in blocks.items()):
            raise ValueError('The complete registered 20 main pairs and 10 ablation pairs are required')
    else:
        if len(blocks)!=11 or any(key[2]!=14600 or set(values)!={'EJECTION','ALNS'} for key,values in blocks.items()):
            raise ValueError('The complete registered 11 development pairs are required')
    metrics={}
    for arm in arms:
        paired={key:values for key,values in blocks.items() if 'EJECTION' in values and arm in values}
        metrics[arm]=base.stats(base.comparisons(paired,'EJECTION',arm))
        metrics[arm]['paired_blocks']=len(paired)
        metrics[arm]['paired_seeds']=sorted({key[2] for key in paired})
    alns=metrics['ALNS']
    confirm=phase=='confirm'
    checks=dict(alns_mean=alns['mean']['U']>=25,
                alns_geometries=alns['improved']>=(7 if confirm else 8))
    if confirm:
        control=metrics['E0']
        checks.update(alns_interval=alns['interval'][0]>0,
                      ablation_mean=control['mean']['U']>=15,
                      ablation_geometries=control['improved']>=6,
                      ablation_worst=control['worst']>=-25)
    accepted='CONFIRMATION_SUPPORTED' if confirm else 'RUN_CONFIRMATION'
    stopped='STOP_CONFIRMATION' if confirm else 'STOP_DEVELOPMENT'
    return dict(decision=accepted if all(checks.values()) else stopped,
                checks=checks,comparisons=metrics,
                E0_identity='ALNS58_RR_SWAP2',ablation_pairing='same geometry/case and seed14700 only' if confirm else None,development_seed_count=1,confirmation_main_seed_count=2 if confirm else None,ablation_seed_count=1 if confirm else None)


base.online_decision=decision
close=base.close
