"""Archive-only directed route pools and a zero-offset set-partitioning model."""
from collections import Counter
import math

TOLERANCE=1e-7
CONDITION=dict(profile='main_Product1',minimum_quality=0.8,value_multiplier=1)
ECONOMIC_FIELDS=('revenue','quality_loss_value','distance','refrigeration_cost','net_benefit')


def exact_cover(routes,n_customers):
    routes=[tuple(r) for r in routes]
    if not routes or any(not r for r in routes) or len(routes)>100:
        raise ValueError('Nonempty routes and K<=100 required')
    counts=Counter(i for r in routes for i in r)
    if any(type(i) is not int for i in counts) or counts!=Counter(range(1,n_customers+1)):
        raise ValueError('Customers must be covered exactly once')
    return routes


def select_trace(cell,*,expected_id,case,seed,n_customers=100,cutoff_s=30):
    if (cell['id'],cell['case'],cell['seed'],cell['arm'],cell['regime'],cell['role'])!=(expected_id,case,seed,'U','wall60','train'):
        raise ValueError('Trace source does not match the prescribed pool')
    task=cell['task']
    if (task['case'],task['fold'],task['role'],task['condition'])!=(case,0,'train',CONDITION):
        raise ValueError('Fold, role, or business condition differs')
    states=[];columns=[];lookup={}
    previous=-math.inf
    for index,state in enumerate(cell['history']):
        elapsed=state['elapsed_s']
        if not math.isfinite(elapsed) or elapsed<previous:
            raise ValueError('History must preserve finite chronological order')
        previous=elapsed
        if elapsed>cutoff_s or state['score'].get('independently_audited') is not True:
            continue
        routes=exact_cover(state['routes'],n_customers)
        states.append(dict(history_index=index,state=state))
        for position,route in enumerate(routes):
            occurrence=dict(history_index=index,route_index=position,elapsed_s=elapsed,
                            iteration=state['iteration'],completed_at_utc=state.get('completed_at_utc'))
            if route not in lookup:
                lookup[route]=len(columns)
                columns.append(dict(column=len(columns),route=list(route),first_seen=occurrence,
                                    occurrences=[]))
            columns[lookup[route]]['occurrences'].append(occurrence)
    if not states:raise ValueError('No audited state inside the fixed cutoff')
    B30=states[-1]
    endpoint=cell['anytime']['60']
    if endpoint['status']!='VALID':raise ValueError('Archived B60 is not a valid incumbent')
    B60=endpoint['incumbent']
    if B60['elapsed_s']>60 or not B60['score']['independently_audited']:
        raise ValueError('Archived B60 is late or unaudited')
    exact_cover(B60['routes'],n_customers)
    if cell['final']!=B60['score'] or cell['routes']!=B60['routes']:
        raise ValueError('Final archive and valid B60 reference disagree')
    return dict(id=expected_id,case=case,seed=seed,n_customers=n_customers,condition=dict(CONDITION),
                cutoff_s=cutoff_s,columns=columns,states=states,B30=B30,B60=B60,
                nominal_U=B30['state']['score']['net_benefit_U']+B30['state']['score']['equivalent_loss_cost_U'])


def add_cost_evidence(index,record,*,line_number,allowed_keys,source_states):
    """Index matching audited routes only; the index cannot add pool columns."""
    key=(record['tag']['case'],tuple(record['route']))
    if key not in allowed_keys:return
    state=record['tag']['state']
    if not 0<=state<len(source_states) or source_states[state]['case']!=key[0]:
        raise ValueError('Audit state/case provenance differs')
    for name in ECONOMIC_FIELDS:
        if not math.isfinite(record[name]):raise ValueError('Nonfinite archived amount')
    cost=math.fsum((record['quality_loss_value'],record['distance'],record['refrigeration_cost']))
    if abs(record['net_benefit']-math.fsum((record['revenue'],-record['distance'],-record['refrigeration_cost'])))>TOLERANCE:
        raise ValueError('Archived money decomposition differs')
    if key in index:
        first=index[key]
        if any(first['record'][name]!=record[name] for name in ECONOMIC_FIELDS):
            raise ValueError('Conflicting archived amount for the same directed route')
        first['matching_records']+=1
        return
    index[key]=dict(record=record,loss_cost_U=cost,first_line=line_number,
                    state_sources=source_states[state]['sources'],matching_records=1)


def attach_costs(pool,index,*,source_file):
    for column in pool['columns']:
        key=(pool['case'],tuple(column['route']))
        if key not in index:raise ValueError('Missing archived route amount: '+str(key))
        evidence=index[key]
        column['loss_cost_U']=evidence['loss_cost_U']
        column['archived_route']=evidence['record']
        column['cost_source']=dict(file=source_file,line=evidence['first_line'],
            matching_records=evidence['matching_records'],state_sources=evidence['state_sources'])
    return pool


def encode_routes(pool,routes):
    routes=exact_cover(routes,pool['n_customers'])
    lookup={tuple(c['route']):c['column'] for c in pool['columns']}
    vector=[0.]*len(pool['columns'])
    for route in routes:
        if route not in lookup:raise ValueError('Route is not in this pool')
        vector[lookup[route]]=1.
    return vector


def lp_data(pool):
    """Return plain CSC arrays without importing SciPy or a solver binding."""
    n=pool['n_customers'];starts=[0];indices=[];values=[]
    for column in pool['columns']:
        route=column['route']
        if len(set(route))!=len(route) or not route or any(not 1<=i<=n for i in route):
            raise ValueError('Invalid archived column coverage')
        indices.extend([i-1 for i in sorted(route)]+[n])
        values.extend([1.]*(len(route)+1));starts.append(len(indices))
    m=len(pool['columns'])
    return dict(num_col=m,num_row=n+1,col_cost=[c['loss_cost_U'] for c in pool['columns']],
        col_lower=[0.]*m,col_upper=[1.]*m,integrality=[1]*m,
        row_lower=[1.]*n+[0.],row_upper=[1.]*n+[100.],
        start=starts,index=indices,value=values,sense=1,offset=0.,
        B30=encode_routes(pool,pool['B30']['state']['routes']))


def archived_amounts(pool,routes):
    """Sum stored route amounts; do not evaluate route time or physical quality."""
    vector=encode_routes(pool,routes)
    selected=[c for c,x in zip(pool['columns'],vector) if x==1.]
    records=[c['archived_route'] for c in selected]
    loss=math.fsum(c['loss_cost_U'] for c in selected)
    U=math.fsum(r['net_benefit'] for r in records)
    if abs(U-(pool['nominal_U']-loss))>TOLERANCE:
        raise ValueError('Selected exact cover does not preserve archived nominal value')
    return dict(net_benefit_U=U,equivalent_loss_cost_U=loss,
        quality_loss_value_U=math.fsum(r['quality_loss_value'] for r in records),
        distance_cost_U=math.fsum(r['distance'] for r in records),
        refrigeration_cost_U=math.fsum(r['refrigeration_cost'] for r in records),
        used_vehicles=len(selected),minimum_quality=min(r['min_quality'] for r in records))


def decode_selection(pool,vector):
    if len(vector)!=len(pool['columns']) or any(not math.isfinite(float(v)) or min(abs(v),abs(v-1))>TOLERANCE for v in vector):
        raise ValueError('Incomplete or nonbinary returned vector')
    columns=[c for c,x in zip(pool['columns'],vector) if x>.5]
    routes=exact_cover([c['route'] for c in columns],pool['n_customers'])
    amounts=archived_amounts(pool,routes)
    raw_loss=math.fsum(c['loss_cost_U']*float(x) for c,x in zip(pool['columns'],vector))
    if abs(raw_loss-amounts['equivalent_loss_cost_U'])>TOLERANCE:
        raise ValueError('Returned vector and discrete selected-route amount differ')
    return dict(routes=[list(r) for r in routes],selected_columns=[c['column'] for c in columns],
                selected_sources=[c['first_seen'] for c in columns],
                archived_amounts=amounts)


def prepare_native_start(core,pool,*,native_limit_s,native_log_file):
    """Future P1 only: build once, submit full B30, and read it back; never solve."""
    arrays=lp_data(pool)
    high=core._Highs()
    if (high.version(),high.githash())!=('1.8.0','222cce7'):
        raise ValueError('Qualified native base identity differs')
    options=dict(output_flag=True,threads=1,presolve='on',mip_rel_gap=0.,
                 time_limit=native_limit_s,log_file=str(native_log_file))
    for name,value in options.items():
        if high.setOptionValue(name,value)!=core.HighsStatus.kOk:
            raise ValueError('Native option rejected: '+name)
    lp=core.HighsLp();lp.num_col_=arrays['num_col'];lp.num_row_=arrays['num_row']
    lp.a_matrix_.num_col_=arrays['num_col'];lp.a_matrix_.num_row_=arrays['num_row']
    lp.a_matrix_.format_=core.MatrixFormat.kColwise
    for name in ('col_cost','col_lower','col_upper','row_lower','row_upper'):
        setattr(lp,name+'_',arrays[name])
    lp.a_matrix_.start_=arrays['start'];lp.a_matrix_.index_=arrays['index'];lp.a_matrix_.value_=arrays['value']
    lp.integrality_=[core.HighsVarType.kInteger]*arrays['num_col']
    passed=high.passModel(lp)
    if passed!=core.HighsStatus.kOk:raise ValueError('Native route-pool model load not kOk')
    native=high.getLp()
    for name in ('col_cost','col_lower','col_upper','row_lower','row_upper'):
        if list(getattr(native,name+'_'))!=arrays[name]:raise ValueError('Native model field changed: '+name)
    if (native.num_col_,native.num_row_,int(native.sense_),native.offset_)!=(arrays['num_col'],arrays['num_row'],1,0.):
        raise ValueError('Native dimensions/sense/offset differ')
    if [int(v) for v in native.integrality_]!=arrays['integrality']:
        raise ValueError('Native binary variable types changed')
    if list(native.a_matrix_.start_)!=arrays['start'] or list(native.a_matrix_.index_)!=arrays['index'] or list(native.a_matrix_.value_)!=arrays['value']:
        raise ValueError('Native exact-cover matrix changed')
    supplied=core.HighsSolution();supplied.col_value=arrays['B30']
    if high.setSolution(supplied)!=core.HighsStatus.kOk:raise ValueError('Complete B30 submission failed')
    solution=high.getSolution()
    if not solution.value_valid or list(solution.col_value)!=arrays['B30']:
        raise ValueError('Complete B30 readback differs')
    expected_rows=[1.]*pool['n_customers']+[sum(arrays['B30'])]
    if list(solution.row_value)!=expected_rows:
        raise ValueError('B30 native row activities differ from exact coverage')
    if high.getModelStatus()!=core.HighsModelStatus.kNotset or high.getInfo().valid:
        raise ValueError('Unexpected optimization state during submission')
    model_cost=math.fsum(c*x for c,x in zip(arrays['col_cost'],arrays['B30']))
    if abs(pool['nominal_U']-model_cost-pool['B30']['state']['score']['net_benefit_U'])>TOLERANCE:
        raise ValueError('B30 native objective conversion differs from the archived incumbent')
    return high,dict(status='B30_SUBMITTED_READ_BACK_NO_OPTIMIZATION',B30_objective=model_cost,
        core_file=core.__file__,options=options,counts=dict(passModel=1,setSolution=1,getSolution=1,run=0,solve=0,presolve=0),
        runtime_adoption_verified=False,initial_incumbent_verified=False,valid_upper_U=None)
