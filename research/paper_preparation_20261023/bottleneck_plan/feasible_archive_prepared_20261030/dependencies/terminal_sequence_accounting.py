"""Separate preparation/training, online, closing and independent request pools."""
import completion_lookahead_accounting as existing

LIMITS=dict(prep_strict=200000000,core_strict=600000000,post_closing_strict=8000000,
    independent=8000000,total=816000000,cell_core_strict=30000000,rebuild_strict=50000)


class Quota(existing.Quota):
    def __init__(self,ledger,*,limits=None,cells=None):
        super().__init__(ledger,limits=dict(LIMITS,**(limits or {})),cells=cells)
        self.prep=0;self.domain='online';self.rebuild_active=False;self.rebuild_requests=0;self.rebuild_id=None
        self.max_rebuild_requests=0

    def mode(self,domain):
        if self.cell_active or self.rebuild_active:raise RuntimeError('active unit during stage transition')
        self.domain=domain;self.phase='core'

    def _admit(self,pool,n):
        if n<0:raise ValueError('negative request count')
        if self.first_failure and pool in ('core_strict','prep_strict'):raise RuntimeError(self.first_failure)
        current=dict(prep_strict=self.prep,core_strict=self.core,post_closing_strict=self.post_requests,independent=self.independent)
        if current[pool]+n>self.limits[pool]:self.reject(pool+' pool exhausted')
        if sum(current.values())+n>self.limits['total']:self.reject('total request pool exhausted')
        if pool=='core_strict' and self.cell_active and self.cell_requests+n>self.limits['cell_core_strict']:
            self.reject('online cell strict cap')
        if pool=='prep_strict' and self.rebuild_active and self.rebuild_requests+n>self.limits['rebuild_strict']:
            self.reject('environment/training rebuild strict cap')

    def route(self,n=1):
        pool=('post_closing_strict' if self.phase in ('post','closing') else
              'prep_strict' if self.domain=='prep' else 'core_strict')
        self._admit(pool,n)
        if pool=='prep_strict':
            self.prep+=n
            if self.rebuild_active:
                self.rebuild_requests+=n;self.max_rebuild_requests=max(self.max_rebuild_requests,self.rebuild_requests)
        elif pool=='core_strict':
            self.core+=n
            if self.cell_active:self.cell_requests+=n;self.cells[self.cell_id]=self.cell_requests
        else:self.post_requests+=n

    def begin_rebuild(self,rid):
        if self.rebuild_active or self.cell_active or self.first_failure or self.domain!='prep' or self.phase!='core':
            raise RuntimeError('invalid offline rebuild stage')
        count=self.ledger.get('offline_rebuilds_started',0)
        if count>=33800:self.reject('33800 offline full rebuild limit')
        self.ledger['offline_rebuilds_started']=count+1
        self.rebuild_id=rid;self.rebuild_requests=0;self.rebuild_active=True

    def end_rebuild(self):
        self.ledger['offline_rebuilds_complete']=self.ledger.get('offline_rebuilds_complete',0)+1
        self.rebuild_active=False

    def check_total(self):
        self._admit('independent',0)
        for key,value in (('prep_strict',self.prep),('core_strict',self.core),
                          ('post_closing_strict',self.post_requests),('independent',self.independent)):
            if value>self.limits[key]:self.reject(key+' pool exhausted')

    def remaining(self):
        return dict(core_strict=self.limits['core_strict']-self.core,
            post_closing_strict=self.limits['post_closing_strict']-self.post_requests,
            independent=self.limits['independent']-self.independent,
            total=self.limits['total']-self.prep-self.core-self.post_requests-self.independent)

    def forward(self):
        if self.forwards>=450000:self.reject('450000 backbone forward limit')
        self.forwards+=1;self.ledger['maskco_forwards']=self.forwards

    def snapshot(self):
        return dict(super().snapshot(),prep_strict=self.prep,
            total=self.prep+self.core+self.post_requests+self.independent,domain=self.domain,
            rebuild_active=self.rebuild_active,rebuild_id=self.rebuild_id,rebuild_requests=self.rebuild_requests,
            max_rebuild_strict=self.max_rebuild_requests)
