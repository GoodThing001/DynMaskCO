"""Engineering-only fixed-source N1 oracle. Not integrated into any search.

Coverage proof: a fully audited source has customers 1..100 exactly once.
The pinned syntactic_moves(..., 'relocate') removes that occurrence and inserts
it exactly once (possibly in a singleton). Canonical only removes empty routes
and sorts routes. Hence every issued neighbor retains exact coverage/K<=100.
Raw/foreign/reconstructed objects do NOT carry this proof and use full evaluate.
All changed routes use the unchanged strict physical route evaluator. Aggregation
retains canonical route order and math.fsum, without subtract/add delta rounding.
"""
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
import math
import time

from gvns_framework import canonical, syntactic_moves, EPS, Cutoff


@dataclass(frozen=True,eq=False)
class _Issued:
    routes:tuple


@dataclass(frozen=True)
class _Score:
    feasible:bool
    net_benefit:float
    quality_loss_value:float
    distance:float
    refrigeration_cost:float
    min_quality:float

    @classmethod
    def snapshot(cls,r):
        return cls(*(getattr(r,n) for n in cls.__dataclass_fields__))


class SourceReuse:
    """One task/source/independent cache lifetime. No working/best state updates.

    Constructor and proof generation are real paid setup costs. Supported callers
    must keep the original task/model frozen, as required by research protocol.
    Immutable score snapshots prevent RouteResult/stops alias propagation.
    """
    def __init__(self,task,source):
        self._task=task
        self._source=canonical(source)
        task.evaluate(self.source,audit=True)  # No proof before full strict audit.
        self._model=deepcopy(task.model)
        self._unchanged={r:_Score.snapshot(self._model.route(r)) for r in self.source}
        assert all(s.feasible for s in self._unchanged.values())
        self._nominal=task.model.price*sum(row[3] for row in task.ins['nodes'])
        self._issued=set()
        self.route_requests=0;self.reused_routes=0;self.fallbacks=0
        self._changed=lru_cache(maxsize=30000)(lambda r:_Score.snapshot(self._model.route(r)))

    @property
    def source(self):return self._source

    def _request(self,route):
        self.route_requests+=1
        return self._changed(route)

    def neighbors(self,counters=None):
        """Same archived generator/canonical/dedup/order; no score feedback."""
        seen=set();c=counters if counters is not None else {}
        for raw in syntactic_moves(self.source,'relocate'):
            c['syntactic']=c.get('syntactic',0)+1;routes=canonical(raw)
            if routes==self.source:c['noops']=c.get('noops',0)+1;continue
            if routes in seen:c['duplicates']=c.get('duplicates',0)+1;continue
            seen.add(routes);c['unique']=c.get('unique',0)+1
            proof=_Issued(routes);self._issued.add(proof);yield proof

    def evaluate(self,candidate):
        if type(candidate) is not _Issued or candidate not in self._issued:
            self.fallbacks+=1
            routes=candidate.routes if isinstance(candidate,_Issued) else candidate
            return self._task.evaluate(routes)
        routes=candidate.routes
        before=self.route_requests
        scores=[self._unchanged.get(r) or self._request(r) for r in routes]
        self.reused_routes+=len(routes)-(self.route_requests-before)
        if not all(s.feasible for s in scores):raise ValueError('candidate violates frozen hard constraints')
        benefit=math.fsum(s.net_benefit for s in scores)
        return dict(net_benefit_U=benefit,equivalent_loss_cost_U=self._nominal-benefit,
            quality_loss_value_U=math.fsum(s.quality_loss_value for s in scores),
            distance_km=math.fsum(s.distance for s in scores),
            refrigeration_cost_U=math.fsum(s.refrigeration_cost for s in scores),
            used_vehicles=len(routes),minimum_quality=min(s.min_quality for s in scores),independently_audited=False)

    def timed_audit(self,candidate,*,deadline,now=time.perf_counter):
        """No state commits; callers receive only budget-complete audited scores.

        This is a replay boundary check, not a replacement GVNS acceptance rule.
        Actual GVNSv2 source and cutoff handling remain unchanged.
        """
        if now()>deadline:raise Cutoff()
        try:score=self.evaluate(candidate)
        except ValueError:
            if now()>deadline:raise Cutoff()
            raise
        if now()>deadline:raise Cutoff()
        routes=candidate.routes if isinstance(candidate,_Issued) else candidate
        audit=self._task.evaluate(routes,audit=True)
        finished=now()
        if finished>deadline:raise Cutoff()
        if audit.get('independently_audited') is not True or abs(audit['net_benefit_U']-score['net_benefit_U'])>EPS:
            raise RuntimeError('independent audit mismatch')
        return audit,finished
