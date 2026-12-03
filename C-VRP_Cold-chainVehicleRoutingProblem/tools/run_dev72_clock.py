"""Online acceptance clock for the fixed six-method development batch."""
import datetime as dt
import time


def clock_type(base):
    class OnlineClock(base):
        def __init__(self,task,*,start,utc,seconds=60,now=time.perf_counter):
            super().__init__(task,seconds,now=now)
            self.start=start;self.deadline=start+seconds;self.utc=utc
            self.model_best=None;self.candidate_source='MODEL_CONSTRUCTION'
            self.last_candidate=None

        def offer(self,routes,iteration):
            score=self.task.evaluate(routes,audit=True)
            elapsed=self.elapsed()
            self.last_candidate=dict(score=score,completed_s=elapsed,within_budget=elapsed<=self.seconds,
                source='COMMON_ONLINE_INITIALIZER' if iteration==0 else self.candidate_source)
            if iteration==0:self.initial_score=score
            if elapsed>self.seconds:
                self.rejected_late+=1
                return False
            event=dict(elapsed_s=elapsed,completed_at_utc=(self.utc+dt.timedelta(seconds=elapsed)).isoformat(),
                iteration=iteration,routes=[list(r) for r in routes],score=score,
                source='COMMON_ONLINE_INITIALIZER' if iteration==0 else self.candidate_source)
            if iteration>0 and (self.model_best is None or score['net_benefit_U']>self.model_best['score']['net_benefit_U']):
                self.model_best=event.copy()
            if self.events and score['net_benefit_U']<=self.events[-1]['score']['net_benefit_U']+1e-7:return False
            self.events.append(event)
            return True
    return OnlineClock


def semantic_check(base):
    class Task:
        def evaluate(self,routes,*,audit):return dict(net_benefit_U=float(routes[0][0]))
    now=[0.]
    c=clock_type(base)(Task(),start=0,utc=dt.datetime(2026,10,23,tzinfo=dt.timezone.utc),now=lambda:now[0])
    now[0]=.5;assert c.offer([[10]],0)
    now[0]=1.;assert not c.offer([[9]],1) and c.model_best['score']['net_benefit_U']==9
    now[0]=10.;assert c.offer([[11]],2)
    now[0]=60.001;assert not c.offer([[12]],3)
    assert c.model_best['score']['net_benefit_U']==11 and len(c.events)==2 and c.rejected_late==1
    return dict(lower_model_result_separate=True,late_candidate_excluded=True,acceptance_after_strict_score=True)
