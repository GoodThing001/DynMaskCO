"""Self-implemented GVNS specification v1. Pure route metadata and injected oracles."""
import copy
from dataclasses import dataclass
import math
import random
import time

EPS=1e-7
KINDS=('relocate','swap','two_opt','two_opt_star')

def canonical(routes):return tuple(sorted(tuple(r) for r in routes if r))

def syntactic_moves(routes,kind):
    """All declared syntax, including no-ops/duplicates (filtered by neighborhood)."""
    routes=canonical(routes)
    positions=sorted((x,rid,pos) for rid,r in enumerate(routes) for pos,x in enumerate(r))
    if kind=='relocate':
        for x,src,pos in positions:
            base=list(routes);base[src]=base[src][:pos]+base[src][pos+1:]
            for dest,r in enumerate(base):
                for at in range(len(r)+1):
                    out=list(base);out[dest]=r[:at]+(x,)+r[at:];yield out
            yield base+[(x,)]
    elif kind=='swap':
        for a,(x,src,pos) in enumerate(positions):
            for y,dest,at in positions[a+1:]:
                out=[list(r) for r in routes];out[src][pos],out[dest][at]=y,x;yield out
    elif kind=='two_opt':
        for rid,r in enumerate(routes):
            for start in range(len(r)-1):
                for end in range(start+2,len(r)+1):
                    out=list(routes);out[rid]=r[:start]+r[start:end][::-1]+r[end:];yield out
    elif kind=='two_opt_star':
        for a,r in enumerate(routes):
            for b in range(a+1,len(routes)):
                s=routes[b]
                for i in range(len(r)+1):
                    for j in range(len(s)+1):
                        out=list(routes);out[a],out[b]=r[:i]+s[j:],s[:j]+r[i:];yield out
    else:raise ValueError('unknown neighborhood')

def neighborhood(routes,kind,counters=None):
    original=canonical(routes);seen=set();c=counters if counters is not None else {}
    for raw in syntactic_moves(original,kind):
        c['syntactic']=c.get('syntactic',0)+1;value=canonical(raw)
        if value==original:c['noops']=c.get('noops',0)+1;continue
        if value in seen:c['duplicates']=c.get('duplicates',0)+1;continue
        seen.add(value);c['unique']=c.get('unique',0)+1;yield value

def random_syntax(routes,kind,rng):
    """Uniform over the same syntactic moves, without materializing full N1/N4."""
    routes=canonical(routes)
    positions=sorted((x,rid,pos) for rid,r in enumerate(routes) for pos,x in enumerate(r))
    if kind=='relocate':
        x,src,pos=rng.choice(positions);base=list(routes);base[src]=base[src][:pos]+base[src][pos+1:]
        index=rng.randrange(sum(len(r)+1 for r in base)+1)
        for dest,r in enumerate(base):
            if index<len(r)+1:
                out=list(base);out[dest]=r[:index]+(x,)+r[index:];return canonical(out)
            index-=len(r)+1
        return canonical(base+[(x,)])
    if kind=='swap':
        if len(positions)<2:return None
        (x,a,i),(y,b,j)=rng.sample(positions,2);out=[list(r) for r in routes];out[a][i],out[b][j]=y,x;return canonical(out)
    if kind=='two_opt':
        choices=[(rid,i,j) for rid,r in enumerate(routes) for i in range(len(r)-1) for j in range(i+2,len(r)+1)]
        if not choices:return None
        rid,i,j=rng.choice(choices);out=list(routes);r=routes[rid];out[rid]=r[:i]+r[i:j][::-1]+r[j:];return canonical(out)
    if kind=='two_opt_star':
        pairs=[(a,b,(len(r)+1)*(len(routes[b])+1)) for a,r in enumerate(routes) for b in range(a+1,len(routes))]
        if not pairs:return None
        index=rng.randrange(sum(w for a,b,w in pairs))
        for a,b,w in pairs:
            if index<w:
                i,j=divmod(index,len(routes[b])+1);r,s=routes[a],routes[b];out=list(routes)
                out[a],out[b]=r[:i]+s[j:],s[:j]+r[i:];return canonical(out)
            index-=w
    raise ValueError('unknown neighborhood')

@dataclass(frozen=True)
class State:
    routes:tuple
    value:float

class Cutoff(Exception):pass

class GVNS:
    """Current, shaken, descent and global best are distinct immutable snapshots."""
    def __init__(self,oracle,audit,*,seed=1000,seconds=60,now=time.perf_counter,start=None,
                 neighbors=neighborhood,draw=random_syntax):
        self.oracle,self.audit,self.now=oracle,audit,now
        self.start=now() if start is None else start;self.deadline=self.start+seconds
        self.neighbors,self.draw=neighbors,draw;self.rng=random.Random(seed)
        self.current=self.shaken=self.descent=self.best=None
        self.history=[];self.scans=[];self.transitions=[];self.local_optima=[]
        self.stats=dict(candidate_requests=0,feasible_evaluations=0,infeasible_evaluations=0,audits=0,
            late_audits=0,shake_attempts=0,shake_failures=0,shake_steps=0,rvns_proposals=0,
            rvns_complete=0,rvns_accepts=0,outer_proposals=0,outer_accepts=0,vnd_accepts=0)
        self.initialization_s=None;self.failure=None;self.terminated=None

    def elapsed(self):return self.now()-self.start
    def check(self):
        if self.now()>=self.deadline:raise Cutoff()

    def evaluate(self,routes):
        self.check();self.stats['candidate_requests']+=1
        try:score=self.oracle(routes)
        except ValueError as exc:
            from experiment_scope import ScopeViolation
            if isinstance(exc,ScopeViolation):raise
            self.stats['infeasible_evaluations']+=1;return None
        if not math.isfinite(score['net_benefit_U']):raise ValueError('nonfinite exact objective')
        self.stats['feasible_evaluations']+=1;return State(canonical(routes),score['net_benefit_U'])

    def validated(self,state,reason):
        self.check();self.stats['audits']+=1;score=self.audit(state.routes);finished=self.elapsed()
        if not isinstance(score,dict) or score.get('independently_audited') is not True:raise RuntimeError('incomplete independent audit')
        if not math.isfinite(score['net_benefit_U']) or abs(score['net_benefit_U']-state.value)>EPS:raise RuntimeError('oracle/audit mismatch')
        if finished>self.deadline-self.start:self.stats['late_audits']+=1;raise Cutoff()
        self.transitions.append(dict(reason=reason,routes=state.routes,score=copy.deepcopy(score),elapsed_s=finished))
        if self.best is None or state.value>self.best.value+EPS:
            self.best=State(state.routes,state.value)
            self.history.append(dict(reason=reason,routes=state.routes,score=copy.deepcopy(score),elapsed_s=finished))
        return State(state.routes,state.value)

    def initialize(self,routes):
        self.current=self.validated(self.evaluate(canonical(routes)),'initial')
        self.initialization_s=self.elapsed()

    def shake(self,source,k):
        work=State(source.routes,source.value);self.shaken=None
        for step in range(k):
            found=False
            for attempt in range(64):
                self.check();self.stats['shake_attempts']+=1
                candidate=self.draw(work.routes,KINDS[self.rng.randrange(4)],self.rng)
                if candidate is None or canonical(candidate)==work.routes:continue
                value=self.evaluate(candidate)
                if value is None:continue
                work=self.validated(value,'shake_step');self.stats['shake_steps']+=1;found=True;break
            if not found:self.stats['shake_failures']+=1;return None
        self.shaken=State(work.routes,work.value);return self.shaken

    def vnd(self,source):
        work=State(source.routes,source.value);self.descent=work;l=0;completed_at_state=[]
        while l<4:
            scan=dict(source_routes=work.routes,source_U=work.value,neighborhood=KINDS[l],started_s=self.elapsed(),
                complete=False,truncated=False,accepted=False,syntactic=0,unique=0,noops=0,duplicates=0,evaluated=0,feasible=0)
            self.scans.append(scan);candidate_best=None
            try:
                self.check()
                for routes in self.neighbors(work.routes,KINDS[l],scan):
                    self.check();value=self.evaluate(routes);scan['evaluated']+=1
                    if value is None:continue
                    scan['feasible']+=1
                    if candidate_best is None or value.value>candidate_best.value or (value.value==candidate_best.value and value.routes<candidate_best.routes):candidate_best=value
                    if value.value>self.best.value+EPS:self.validated(value,'scan_global_best')
                scan['complete']=True
                if candidate_best is not None and candidate_best.value>work.value+EPS:
                    work=self.validated(candidate_best,'vnd_accept');self.stats['vnd_accepts']+=1
                    self.descent=State(work.routes,work.value);scan['accepted']=True;l=0;completed_at_state=[]
                else:completed_at_state.append(KINDS[l]);l+=1
            except Cutoff:
                scan['truncated']=not scan['complete'];scan['audit_cutoff']=scan['complete'];raise
            finally:
                scan['finished_s']=self.elapsed();scan['best_neighbor_routes']=candidate_best.routes if candidate_best else None
                scan['best_neighbor_U']=candidate_best.value if candidate_best else None
        assert completed_at_state==list(KINDS)
        self.local_optima.append(dict(routes=work.routes,value=work.value,elapsed_s=self.elapsed(),complete_neighborhoods=completed_at_state))
        return work

    def run(self,initializer):
        try:
            self.initialize(initializer());k=1
            for _ in range(16):
                self.check();self.stats['rvns_proposals']+=1;proposal=self.shake(self.current,k)
                if proposal is not None:
                    self.stats['rvns_complete']+=1
                    if proposal.value>self.current.value+EPS:
                        self.current=self.validated(proposal,'rvns_accept');self.stats['rvns_accepts']+=1;k=1;continue
                k=k%4+1
            k=1
            for _ in range(100000):
                self.check();self.stats['outer_proposals']+=1;proposal=self.shake(self.current,k)
                if proposal is not None:
                    candidate=self.vnd(proposal)
                    if candidate.value>self.current.value+EPS:
                        self.current=self.validated(candidate,'outer_accept');self.stats['outer_accepts']+=1;k=1;continue
                k=k%4+1
            self.terminated='OUTER_SAFETY_LIMIT'
        except Cutoff:self.terminated='BUDGET_EXHAUSTED'
        except Exception as exc:self.failure=type(exc).__name__+': '+str(exc);self.terminated='FAILED'
        return self.best
