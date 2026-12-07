"""GVNS v2 with exact, scan-scoped N1 route-score reuse."""
from copy import deepcopy
from functools import lru_cache
import time

from gvns_framework import canonical,neighborhood
from gvns_framework_v2 import GVNS as ReferenceGVNS
from gvns_replay_reuse import SourceReuse,_Score


class ScanReuse(SourceReuse):
    """One audited N1 source; proofs and cached scores expire on close."""
    def __init__(self,task,source,*,now=time.perf_counter,check=lambda:None):
        self._task=task;self._source=canonical(source);self._issued=set()
        self._unchanged={};self._changed=None;self._model=None;self.closed=False
        self.route_requests=self.reused_routes=self.fallbacks=0
        self.preparation=dict(source_audit_s=0.,model_copy_s=0.,cache_build_s=0.)
        try:
            check();t=now();task.evaluate(self.source,audit=True)
            self.preparation['source_audit_s']=now()-t;check()
            t=now();self._model=deepcopy(task.model)
            self.preparation['model_copy_s']=now()-t;check()
            t=now();self._unchanged={r:_Score.snapshot(self._model.route(r)) for r in self.source}
            assert all(s.feasible for s in self._unchanged.values())
            self._nominal=task.model.price*sum(row[3] for row in task.ins['nodes'])
            self._changed=lru_cache(maxsize=30000)(lambda r:_Score.snapshot(self._model.route(r)))
            self.preparation['cache_build_s']=now()-t;check()
        except BaseException:
            self.close();raise

    def evaluate(self,candidate):
        if self.closed:raise ValueError('N1 source context has expired')
        return super().evaluate(candidate)

    def close(self):
        if self.closed:return
        self.closed=True;self._issued.clear();self._unchanged.clear()
        if self._changed is not None:self._changed.cache_clear()
        self._changed=None;self._model=None;self._task=None


class GVNS(ReferenceGVNS):
    """Search rules and cutoff decisions inherited unchanged from GVNS v2."""
    def __init__(self,task,*,context_factory=ScanReuse,**kwargs):
        self.task=task;self.context_factory=context_factory
        self._context=None;self._pending=None
        self.reuse=dict(sources_prepared=0,sources_released=0,max_live_sources=0,max_outstanding_proofs=0,
            preparation_s=0.,source_audit_s=0.,model_copy_s=0.,cache_build_s=0.,generation_s=0.,release_s=0.,
            reuse_evaluation_s=0.,full_evaluation_s=0.,reuse_candidates=0,full_candidates=0,
            changed_route_requests=0,changed_cache_misses=0,changed_cache_hits=0,unchanged_route_reuses=0)
        self.reuse_scans=[]
        super().__init__(self._oracle,lambda r:task.evaluate(r,audit=True),neighbors=self._neighbors,**kwargs)

    def _oracle(self,routes):
        proof=self._pending
        if self._context is not None and proof is not None and routes is proof.routes:
            self._pending=None;t=self.now();self.reuse['reuse_candidates']+=1
            try:return self._context.evaluate(proof)
            finally:
                self.reuse['reuse_evaluation_s']+=self.now()-t
                self._context._issued.discard(proof)
        t=self.now();self.reuse['full_candidates']+=1
        try:return self.task.evaluate(routes)
        finally:self.reuse['full_evaluation_s']+=self.now()-t

    def _release(self):
        context=self._context;self._context=None;self._pending=None
        if context is None or context.closed:return
        t=self.now();info=context._changed.cache_info()
        self.reuse['changed_route_requests']+=context.route_requests
        self.reuse['changed_cache_misses']+=info.misses;self.reuse['changed_cache_hits']+=info.hits
        self.reuse['unchanged_route_reuses']+=context.reused_routes
        self.reuse_scans.append(dict(source_routes=context.source,route_requests=context.route_requests,
            cache=info._asdict(),unchanged_route_reuses=context.reused_routes,preparation=dict(context.preparation)))
        context.close();self.reuse['sources_released']+=1
        self.reuse['release_s']+=self.now()-t

    def _neighbors(self,routes,kind,counters):
        if kind!='relocate':
            yield from neighborhood(routes,kind,counters);return
        self._release();self.check();t=self.now()
        try:
            context=self.context_factory(self.task,routes,now=self.now,check=self.check)
        finally:self.reuse['preparation_s']+=self.now()-t
        self._context=context;self.reuse['sources_prepared']+=1;self.reuse['max_live_sources']=1
        for name,value in context.preparation.items():self.reuse[name]+=value
        iterator=context.neighbors(counters)
        try:
            self.check()
            while True:
                t=self.now()
                try:proof=next(iterator)
                except StopIteration:
                    self.reuse['generation_s']+=self.now()-t;break
                self.reuse['generation_s']+=self.now()-t
                self.reuse['max_outstanding_proofs']=max(self.reuse['max_outstanding_proofs'],len(context._issued))
                self.check();self._pending=proof
                try:yield proof.routes
                finally:self._pending=None;context._issued.discard(proof)
        finally:
            iterator.close();self._release()

    def vnd(self,source):
        try:return super().vnd(source)
        finally:self._release()

    def run(self,initializer):
        try:return super().run(initializer)
        finally:self._release()
