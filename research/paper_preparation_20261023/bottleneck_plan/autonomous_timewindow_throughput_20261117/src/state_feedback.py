"""Economic source selection and current/global improvement admission."""
EPS=1e-7
ARMS=('BEST_GLOBAL','CURRENT_GLOBAL','CURRENT_LOCAL')


def apply(best,current,event,nominal,arm):
    if arm not in ARMS:
        raise ValueError('Unregistered feedback arm')
    best_u,current_u=nominal-best.objective(),nominal-current.objective()
    receipt=dict(arm=arm,before_best_U=best_u,before_current_U=current_u,
                 candidate_U=None,injected=False,best_replaced=False,current_replaced=False,
                 local_only=False)
    if event is not None:
        if not event['score']['independently_audited']:
            raise ValueError('Independent candidate audit required')
        value=event['score']['net_benefit_U'];receipt['candidate_U']=value
        threshold=current_u if arm=='CURRENT_LOCAL' else best_u
        if value>threshold+EPS:
            state=object.__new__(type(current))
            state.routes=tuple(map(tuple,event['routes']))
            state.pending,state.fallback=(),None
            state.value=nominal-value
            current=state
            receipt.update(injected=True,current_replaced=True,local_only=value<=best_u+EPS)
            if value>best_u+EPS:
                best=state;receipt['best_replaced']=True
    receipt.update(after_best_U=nominal-best.objective(),after_current_U=nominal-current.objective())
    return best,current,receipt
