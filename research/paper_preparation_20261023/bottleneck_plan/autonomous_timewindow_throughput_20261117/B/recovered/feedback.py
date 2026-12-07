"""Explicit ALNS state feedback from one independently audited improvement."""
MODES = ('ARCHIVE_ONLY', 'BEST_ONLY', 'RESET_BOTH')
EPS = 1e-7


def apply_feedback(best, current, event, nominal, mode):
    """Return state references and a receipt without evaluation or RNG access."""
    if mode not in MODES:
        raise ValueError('Unknown feedback mode: '+str(mode))
    receipt = dict(mode=mode, before_best_U=nominal-best.objective(),
                   before_current_U=nominal-current.objective(), candidate_U=None,
                   injected=False, best_replaced=False, current_replaced=False)
    if event is not None:
        if not event['score']['independently_audited']:
            raise ValueError('Feedback requires an independently audited event')
        value = event['score']['net_benefit_U']
        receipt['candidate_U'] = value
        if mode != 'ARCHIVE_ONLY' and value > receipt['before_best_U']+EPS:
            state = object.__new__(type(best))
            state.routes = tuple(map(tuple, event['routes']))
            state.pending, state.fallback = (), None
            state.value = nominal-value
            best = state
            receipt.update(injected=True, best_replaced=True)
            if mode == 'RESET_BOTH':
                current = state
                receipt['current_replaced'] = True
    receipt.update(after_best_U=nominal-best.objective(),
                   after_current_U=nominal-current.objective())
    return best, current, receipt


def best_source(native, economic):
    """Use the latest event on exact-value ties in the common audited archive."""
    events = list(native)+list(economic)
    if not events:
        raise RuntimeError('No independently audited source')
    return max(events, key=lambda event: (event['score']['net_benefit_U'], event['elapsed_s']))


def output_frontier(native, economic, *, seconds=60.):
    """Merge audited event streams without changing either native stream."""
    combined = sorted(list(native)+list(economic), key=lambda event: event['elapsed_s'])
    result = []
    for event in combined:
        if not event['score']['independently_audited'] or not 0 <= event['elapsed_s'] <= seconds:
            raise ValueError('Output archive contains a late or unaudited event')
        if not result or event['score']['net_benefit_U'] > result[-1]['score']['net_benefit_U']+EPS:
            result.append(event)
    return result
