"""Prospective deadline repair; not executed in the failed gvns01 study."""
from gvns_framework import GVNS

class DeadlineCheckedGVNS(GVNS):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        original=self.neighbors
        def guarded(routes,kind,counters):
            for candidate in original(routes,kind,counters):
                yield candidate
                # Includes a final non-improving/infeasible atomic oracle call.
                # Its actual counters remain recorded, but a late final call
                # cannot certify an in-budget completed neighborhood/optimum.
                self.check()
            self.check()
        self.neighbors=guarded
