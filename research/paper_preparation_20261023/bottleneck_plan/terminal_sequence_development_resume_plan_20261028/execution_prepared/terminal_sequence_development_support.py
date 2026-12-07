"""Restore the single authorized development512 continuation."""
import copy
import datetime as dt
import json
from pathlib import Path
import numpy as np

HEADS=('F9100','F9101','S9100','S9101')
CASES=('r101','r201','rc101','rc201')
RETRY='512_r101_4902_S9100'
HISTORICAL=dict(prep_strict=16408237,core_strict=30662124,post_closing_strict=594,
    independent=739845,total=47810800,forward_attempts=24812)
HISTORY_TIME=dict(end_to_end_s=8123.012856,implementation_s=7712.962104,post_s=4523.012856,
    load_s=27.901843081228435,wait_s=.3291518669575453,environment_s=47.1240530658979,
    training_s=536.3538649769034,GPU_s=1448.6881924630143)
NUMERICAL_KEYS=('checkpoint_reference','frozen_digest','integration_contexts','source_files','source_counts',
    'architecture','training','gates','base_budget','additional_small_policy_training_runs','additional_validation','monitor','locked_matrices')

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def valid(record):return not record.get('failure') and bool(record.get('selected_incumbent_in_budget')) and record['timing']['budget_s']==60
def jsonlines(path):
    with Path(path).open(encoding='utf-8') as stream:return [json.loads(line) for line in stream]

def restore_head(path,policy):
    p,state,meta=policy.load_checkpoint(path)
    if state['step']!=512 or meta['updates']!=512:raise ValueError('512 optimizer step required')
    if meta['head'] not in HEADS or meta['dtype']!='float64':raise ValueError('head identity differs')
    shapes=dict(w1=(24,32),b1=(32,),w2=(32,),b2=(1,))
    for key,shape in shapes.items():
        for array in (p[key],state['m'][key],state['v'][key]):
            if array.shape!=shape or array.dtype!=np.float64 or not np.isfinite(array).all():raise ValueError('head array differs')
    env=np.random.Generator(np.random.PCG64());action=np.random.Generator(np.random.PCG64())
    env.bit_generator.state=meta['env_rng'];action.bit_generator.state=meta['action_rng']
    return dict(p=p,optimizer=state,env_rng=env,action_rng=action)

def load_environments(root,workspace):
    root=Path(root);workspace=Path(workspace)
    envs=jsonlines(root/'environments.jsonl');planned=read(workspace/'environment_plan.json');sources=read(workspace/'sources.json')
    if type(planned) is not list or type(sources) is not dict or len(planned)!=1024 or len(envs)!=1024:raise ValueError('fixed environment inventory differs')
    for index,(env,plan) in enumerate(zip(envs,planned)):
        if env['id']!=index or any(env[k]!=v for k,v in plan.items()):raise ValueError('environment plan identity differs')
        source=sources[env['source_id']]
        if env['source_routes']!=source['routes'] or env['task']!=source['task'] or not env['baseline_score']['independently_audited']:
            raise ValueError('environment source/baseline differs')
    with np.load(root/'environment_heatmaps.npz',allow_pickle=False) as saved:heats=saved['H'].copy()
    if heats.shape!=(1024,101,101) or not np.isfinite(heats).all():raise ValueError('1024 cached heatmaps required')
    return envs,heats

def observe(query,error_file):
    try:return query()
    except Exception as exc:
        write(error_file,dict(status='OBSERVATION_FAILED',error=type(exc).__name__+': '+str(exc),worker_action='none'))
        return None

def incremental_cell_cost(record,prior_core=0):
    counts=record['counts'];core=record['quota']['cell_core_strict']-prior_core
    strict=counts.get('route_requests',0)+counts.get('direct_model_requests',0)
    if core<0 or strict<core:raise ValueError('retry incremental core differs from current events')
    return dict(prep_strict=0,core_strict=core,post_closing_strict=strict-core,
        independent=counts.get('online_independent_routes',0),forward_attempts=counts.get('forward_attempts',0))

class Development:
    def __init__(self,plan):
        self.plan=plan;self.workspace=Path(plan['workspace']);self.spec=plan['development_resume']
        self.origin=self.workspace/'inherited/attempt02_outputs'
        self.old=read(self.origin/'completion.json');self.oldplan=read(self.workspace/'inherited/attempt02_execution.json')
        self.delivery=read(self.workspace/'inherited/attempt02_delivery_accounting.json')
        self.initial=copy.deepcopy(self.old['ledger'])

    def validate(self,matrix,policy,*,now=None,server=False):
        p=self.plan;q=self.old['quota'];l=self.initial
        if p['authorization']!='AUTHORIZED_TERMINAL_SEQUENCE_DEVELOPMENT_CONTINUATION':raise ValueError('explicit development authorization required')
        if (self.old['status'],self.old['phase'])!=('NOT_COMPLETE','development512'):raise ValueError('development512 origin required')
        if q['first_failure'] or q['rebuild_active']:raise ValueError('origin protection cannot be reopened')
        if any(q[k]!=v for k,v in HISTORICAL.items()):raise ValueError('historical pool differs')
        for key,value in dict(training_runs_started=4,parameter_updates_complete=2048,parameter_update_attempts=2048,
            training_sequences_started=16384,training_sequences_audited=16384,training_policy_calls=163840,
            integration_policy_calls=50,environments_complete=1024,offline_rebuilds_complete=17418,
            offline_rebuilds_started=17418,search_units_started=14,search_units_complete=13).items():
            if l[key]!=value:raise ValueError('origin counter differs: '+key)
        if q['logical_cells'][RETRY]!=1329103:raise ValueError('historical retry core differs')
        for key in NUMERICAL_KEYS:
            if p[key]!=self.oldplan[key]:raise ValueError('numerical contract differs: '+key)
        expected=dict(self.oldplan['limits'],search_starts=145,online_s=8700)
        if p['limits']!=expected:raise ValueError('only search starts and online protection amended')
        if p['locked_matrices']!=dict(development512=matrix(512),final1024=matrix(1024)):raise ValueError('matrix differs')
        if self.spec['historical_time']!=HISTORY_TIME:raise ValueError('historical time was reset')
        start=dt.datetime.fromisoformat(self.spec['active_start_utc']);end=dt.datetime.fromisoformat(p['deadline_utc'])
        if (end-start).total_seconds()!=14400 or dt.datetime.fromisoformat(p['worker_deadline_utc'])!=end-dt.timedelta(seconds=600):raise ValueError('new deadlines differ')
        if (now or dt.datetime.now(dt.timezone.utc))>=dt.datetime.fromisoformat(p['implementation_deadline_utc']):raise TimeoutError('implementation limit')
        if dt.datetime.fromisoformat(p['implementation_deadline_utc'])!=start+dt.timedelta(seconds=10800-HISTORY_TIME['implementation_s']):raise ValueError('implementation deadline differs')
        runtime=p['runtime']
        if type(runtime['cpu']) is not int or type(runtime['gpu_index']) is not int or runtime['threads']!=1 or runtime['shared'] is not True:raise ValueError('runtime differs')
        proof=read(self.origin/'integration_equivalence.json')
        if proof['status']!='PASS_4_CONTEXTS_10_CUMULATIVE_REBUILDS' or proof['cumulative_rebuilds']!=10:raise ValueError('integration proof missing')
        envs,heats=load_environments(self.origin,self.workspace)
        for name in HEADS:
            head=restore_head(self.origin/'checkpoints/512'/(name+'.npz'),policy)
            if read_checkpoint_name(self.origin/'checkpoints/512'/(name+'.npz'),policy)!=name:raise ValueError('head file identity differs')
        cells=matrix(512);success=[]
        for index,cell in enumerate(cells):
            path=self.origin/'development512/cells'/(cell['id']+'.json')
            if index<13:
                record=read(path)
                if record['id']!=cell['id'] or not valid(record):raise ValueError('inherited successful cell differs')
                success.append(cell['id'])
            elif cell['id']==RETRY:
                record=read(path)
                if not record['failure'] or abs(record['timing']['search_finished_s']-47.641672489000484)>1e-9:raise ValueError('failed attempt identity differs')
            elif path.exists():raise ValueError('unexpected origin cell')
        if self.spec['inherited_valid_ids']!=success:raise ValueError('13 successes differ')
        if server:
            from experiment_scope import Scope
            scope=Scope.from_dict(read(self.workspace/'scope.json'))
            if scope.allowed!=frozenset((0,'train',c) for c in CASES):raise ValueError('scope differs')
            cp=Path(p['checkpoint_reference']['remote_directory'])
            for name in ('checkpoint.json','weights.npz','optimizer.npz'):
                if not (cp/name).is_file():raise FileNotFoundError(cp/name)
            for source in p['source_files']:
                if not Path(source['remote_path']).is_file():raise FileNotFoundError(source['remote_path'])
        return dict(status='PASS_DEVELOPMENT_ENTRY',inherited_valid_cells=13,remaining_development=59,
            remaining_final=72,inherited_environments=len(envs),head_steps={n:512 for n in HEADS},
            next_update=513,new_integration=0,new_environment_generation=0,numerical_calls=0)

    def restore(self,quota):
        q=self.old['quota']
        for attribute,key in (('prep','prep_strict'),('core','core_strict'),('post_requests','post_closing_strict'),
            ('independent','independent'),('forwards','forward_attempts'),('max_rebuild_requests','max_rebuild_strict')):
            setattr(quota,attribute,q[key])
        quota.cells.update(q['logical_cells']);quota.merged.update(q['merged_children']);quota.operations.update(q['operations'])
        quota.mode('online');quota.check_total()

    def remaining(self,phase,ledger):
        fields=dict(load='load_seconds',wait='resource_wait_seconds',training='training_seconds',post='post_seconds')
        return self.plan['limits'][phase+'_s']-HISTORY_TIME[phase+'_s']-(ledger[fields[phase]]-self.initial[fields[phase]])

def read_checkpoint_name(path,policy):return policy.load_checkpoint(path)[2]['head']
