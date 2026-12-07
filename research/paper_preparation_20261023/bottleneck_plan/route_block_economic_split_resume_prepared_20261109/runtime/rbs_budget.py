"""Fixed request protections for whole-route relocation and economic Split."""
ARMS = ('RBS_C', 'RBS_D_BLOCK', 'RBS_G_BLOCK', 'ALNS')
FULL_SPLITS = 16 * 8
PAIR_SPLITS = 16 * 6 * 8
SEGMENTS = 100 * 101 // 2
EXTRA = {ARMS[0]: 0, ARMS[1]: FULL_SPLITS * (SEGMENTS + 200),
         ARMS[2]: FULL_SPLITS * (SEGMENTS + 200) + PAIR_SPLITS * SEGMENTS + 8 * 100,
         ARMS[3]: 0}
OFFERS = {arm: FULL_SPLITS if arm in ARMS[1:3] else 0 for arm in ARMS}
STATE_LIMIT = {arm: 200 + OFFERS[arm] for arm in ARMS}
CELL = {arm: dict(core_strict=15000000 + EXTRA[arm], post_closing_strict=100,
                 independent=8000 + 100 * OFFERS[arm],
                 forward_attempts=0 if arm == 'ALNS' else 15000) for arm in ARMS}
POST = {arm: dict(post_closing_strict=100 * STATE_LIMIT[arm],
                 independent=100 * STATE_LIMIT[arm], forward_attempts=0) for arm in ARMS}
GLOBAL = dict(prep_strict=1000000, core_strict=76 * sum(x['core_strict'] for x in CELL.values()),
              post_closing_strict=304 * 100 + 76 * sum(x['post_closing_strict'] for x in POST.values()),
              independent=100000 + 76 * sum(x['independent'] for x in CELL.values())
                          + 76 * sum(x['independent'] for x in POST.values()),
              forward_attempts=100 + 228 * 15000)
GLOBAL['total'] = sum(GLOBAL[k] for k in ('prep_strict', 'core_strict', 'post_closing_strict', 'independent'))
STAGES = dict(load=dict(prep_strict=1000000, independent=100000, forward_attempts=100),
              online={k: 76 * sum(x[k] for x in CELL.values()) for k in
                      ('core_strict', 'post_closing_strict', 'independent', 'forward_attempts')},
              post={k: 76 * sum(x[k] for x in POST.values()) for k in
                    ('post_closing_strict', 'independent', 'forward_attempts')})
