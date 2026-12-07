"""Integer request ceilings derived from the fixed finite domain."""
ARMS=('OFS_C','OFS_P_FIXED_CUTS','OFS_E_ENUM','OFS_J_BOUND','ALNS')
EXTRA={ARMS[0]:0,ARMS[1]:84600,ARMS[2]:492960,ARMS[3]:492960,ARMS[4]:0}
OFFERS={ARMS[0]:0,ARMS[1]:400,ARMS[2]:2352,ARMS[3]:2352,ARMS[4]:0}
STATE_LIMIT={arm:200+OFFERS[arm] for arm in ARMS}
CELL={arm:dict(core_strict=15000000+EXTRA[arm],post_closing_strict=100,
    independent=8000+100*OFFERS[arm],forward_attempts=0 if arm=='ALNS' else 15000) for arm in ARMS}
POST={arm:dict(post_closing_strict=100*STATE_LIMIT[arm],independent=100*STATE_LIMIT[arm],forward_attempts=0) for arm in ARMS}
GLOBAL=dict(prep_strict=1000000,core_strict=76*sum(v['core_strict'] for v in CELL.values()),
    post_closing_strict=380*100+76*sum(v['post_closing_strict'] for v in POST.values()),
    independent=100000+76*sum(v['independent'] for v in CELL.values())+76*sum(v['independent'] for v in POST.values()),
    forward_attempts=100+304*15000)
GLOBAL['total']=sum(GLOBAL[k] for k in ('prep_strict','core_strict','post_closing_strict','independent'))
STAGES=dict(load=dict(prep_strict=1000000,independent=100000,forward_attempts=100),
    online={k:76*sum(v[k] for v in CELL.values()) for k in ('core_strict','post_closing_strict','independent','forward_attempts')},
    post={k:76*sum(v[k] for v in POST.values()) for k in ('post_closing_strict','independent','forward_attempts')})
