"""Explicit v2 cutoff correction; route moves/parameters/acceptance unchanged."""
from gvns_framework import State,KINDS,EPS,Cutoff
from gvns_deadline_guard import DeadlineCheckedGVNS

class GVNS(DeadlineCheckedGVNS):
    def check(self):
        # Same inclusive completion contract as audited incumbents: t <= budget.
        if self.now()>self.deadline:raise Cutoff()

    def vnd(self,source):
        work=State(source.routes,source.value);self.descent=work;l=0;completed_at_state=[];proof_times=[]
        while l<4:
            scan=dict(source_routes=work.routes,source_U=work.value,neighborhood=KINDS[l],started_s=self.elapsed(),
                complete=False,truncated=False,accepted=False,syntactic=0,unique=0,noops=0,duplicates=0,evaluated=0,feasible=0,
                late_evaluations=0,scan_completed_s=None,accepted_completed_s=None)
            self.scans.append(scan);candidate_best=None
            try:
                self.check()
                for routes in self.neighbors(work.routes,KINDS[l],scan):
                    self.check();before=self.stats['candidate_requests']
                    try:value=self.evaluate(routes)
                    finally:scan['evaluated']+=self.stats['candidate_requests']-before
                    if value is not None:scan['feasible']+=1
                    if self.now()>self.deadline:
                        scan['late_evaluations']+=1;raise Cutoff()
                    if value is None:continue
                    if candidate_best is None or value.value>candidate_best.value or (value.value==candidate_best.value and value.routes<candidate_best.routes):candidate_best=value
                    if value.value>self.best.value+EPS:self.validated(value,'scan_global_best')
                completed_s=self.elapsed()
                if completed_s>self.deadline-self.start:raise Cutoff()
                scan['complete']=True;scan['scan_completed_s']=completed_s
                if candidate_best is not None and candidate_best.value>work.value+EPS:
                    work=self.validated(candidate_best,'vnd_accept');self.stats['vnd_accepts']+=1
                    self.descent=State(work.routes,work.value);scan['accepted']=True
                    scan['accepted_completed_s']=self.transitions[-1]['elapsed_s'];l=0;completed_at_state=[];proof_times=[]
                else:
                    completed_at_state.append(KINDS[l]);proof_times.append(completed_s);l+=1
            except Cutoff:
                scan['truncated']=not scan['complete'];scan['audit_cutoff']=scan['complete'];raise
            finally:
                scan['finished_s']=self.elapsed();scan['best_neighbor_routes']=candidate_best.routes if candidate_best else None
                scan['best_neighbor_U']=candidate_best.value if candidate_best else None
        assert completed_at_state==list(KINDS)
        declared=self.elapsed()
        if declared>self.deadline-self.start:
            self.scans[-1]['local_optimum_declaration_cutoff']=True;raise Cutoff()
        self.local_optima.append(dict(routes=work.routes,value=work.value,elapsed_s=declared,
            complete_neighborhoods=completed_at_state,scan_completion_times=proof_times))
        return work
