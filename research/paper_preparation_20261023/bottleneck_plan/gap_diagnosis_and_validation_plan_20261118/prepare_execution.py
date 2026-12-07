"""Build fixed paired matrices and stage-local input packages."""
import copy
import gzip
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import random
import re
import shutil
import urllib.request

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'autonomous_timewindow_throughput_20261117'
KEYS=('prep_strict','core_strict','post_closing_strict','independent','forward_attempts')


def read(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt',encoding='utf-8') as stream:return json.load(stream)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def old_inputs():
    entries={};templates={};sources={}
    for phase in ('B','C'):
        p=read(BASE/phase/'plan.json')
        entries.update(p['derived_instances'])
        for c in p['cells']:templates[c['geometry']]=c;sources[c['case']]=BASE/phase
    return p,entries,templates,sources


def make(phase, selected='S', new_entries=None,new_templates=None):
    request=read(ROOT/'budget_request.json');budget=request['phases'][phase]
    old,entries,templates,sources=old_inputs()
    if new_entries is not None:entries,templates=new_entries,new_templates
    folder=ROOT/phase;folder.mkdir(exist_ok=True)
    for name in ('originals','snapshots','outputs','qualification'):(folder/name).mkdir(exist_ok=True)
    for file in (ROOT/'src').iterdir():
        if file.suffix in ('.py','.cpp'):shutil.copyfile(file,folder/file.name)
    remote='/home/hzeng/project/MASKCO-Main/_route_split_'+phase+'_20261118'
    cells=[];blocks=[];split_sources=[]
    geos=budget.get('geometry_ids',budget.get('D1_geometry_ids'))
    seeds=budget.get('block_seeds',budget.get('D1_block_seeds'))
    arms=['NATIVE','ARCHIVE_ONLY','INJECT_BOTH'] if phase=='D' else budget['arms'] if phase=='B' else budget['arms_if_'+selected]
    perms=list(itertools.permutations(arms));pairs=list(itertools.product(geos,seeds))
    random.Random(20261118).shuffle(pairs)
    def cell(geo,seed,arm,bid,seconds):
        source=templates['XTW-n'+str(geo)]
        row={k:copy.deepcopy(source[k]) for k in ('case','geometry','fold','role','task_identity')}
        row.update(id=bid+'_'+arm,arm=arm,block_id=bid,block_seed=seed,search_seed=seed*10,seconds=seconds)
        if phase!='D':row.update(variant=arm,policy=None if arm=='ALNS' else 'SPLIT')
        cells.append(row)
        return row
    for idx,(geo,seed) in enumerate(pairs):
        bid=f'RS_{phase}_XTW-n{geo}_{seed}'
        order=perms[idx%6]
        if phase=='D':
            prefix=cell(geo,seed,'PREFIX',bid,60);probe=cell(geo,seed,'PROBE',bid,60)
            branch=[cell(geo,seed,a,bid,60)['id'] for a in order]
            blocks.append(dict(id=bid,geometry=prefix['geometry'],seed=seed,search_seed=seed*10,
                prefix_id=prefix['id'],probe_id=probe['id'],branch_ids=branch))
        else:
            for arm in order:cell(geo,seed,arm,bid,60)
    if phase=='D':
        for idx,source in enumerate(read(ROOT/'split_source_manifest.json')):
            terminal=read(BASE/source['terminal'])
            call=next(c for c in terminal['economic_calls'] if c['call']==source['call'])
            event=next(e for e in terminal['history'] if e['routes']==call['source_routes'] and abs(e['score']['net_benefit_U']-call['source_net_benefit_U'])<1e-7)
            geo=int(source['geometry'].split('n')[1]);bid=f'RS_D2_{geo}_{source["seed"]}_{source["call"]}'
            row=cell(geo,source['seed'],'SOURCE',bid,5)
            split_sources.append(dict(id=row['id'],geometry=source['geometry'],seed=source['seed'],call=source['call'],
                routes=event['routes'],score=event['score'],order=[False,True] if idx%2==0 else [True,False]))
        write(folder/'sources.json',split_sources)
    armset={c['arm'] for c in cells}
    caps={a:dict(core_strict=8000000,post_closing_strict=100,independent=30000,forward_attempts=0) for a in armset}
    post={a:dict(post_closing_strict=30000,independent=30000,forward_attempts=0) for a in armset}
    states={a:300 for a in armset}
    if phase=='D':
        for a in armset:caps[a]['core_strict']=200000 if a=='PROBE' else 5000000
        caps['SOURCE']=dict(core_strict=1000,independent=100,post_closing_strict=0,forward_attempts=0)
        post['SOURCE']=dict(post_closing_strict=200,independent=100,forward_attempts=0);states['SOURCE']=2
    cases=sorted({c['case'] for c in cells})
    derived={case:entries[case] for case in cases}
    stages={'load':dict(prep_strict=len(cases)*100,independent=len(cases)*100,forward_attempts=0)}
    for name,limits in [('online',caps),('post',post)]:
        stages[name]={k:sum(limits[c['arm']].get(k,0) for c in cells) for k in KEYS}
    limits={k:sum(s.get(k,0) for s in stages.values()) for k in KEYS};limits['total']=sum(limits.values())
    assert limits==budget['limits'],(phase,limits,budget['limits'])
    plan=dict(frozen_root=old['frozen_root'],dependencies=old['dependencies'],phase=phase,cells=cells,blocks=blocks,
        runtime=dict(cpu=0,gpu=None,threads=1),limits=limits,stage_limits=stages,cell_limits=caps,post_limits=post,state_limits=states,
        derived_instances=derived,paths=dict(root=remote,workspace=remote),scope_file=remote+'/scope.json',checkpoints={},
        worker_entry=remote+('/diagnostic_worker.py' if phase=='D' else '/online_worker.py'),
        worker_s=budget['worker_s'],post_s=budget['post_s'],shell_s=budget['shell_s'],stage_s=budget['wall_s'],
        cell_protection_s=budget.get('cell_protection_s',180),selected_component='FULL',selected_method=selected,
        timing_contract=dict(policy_windows={'SPLIT':[[29,30],[58,59]]}),METHOD_FINAL=False)
    scope=read(BASE/'B/scope.json');scope.update(scope_id='ROUTE_SPLIT_'+phase+'_20261118',artifacts=[],
        allowed=[dict(fold=0,role='validation',case=c) for c in derived])
    if new_entries is None:
        for case,entry in derived.items():
            shutil.copyfile(sources[case]/entry['file'],folder/entry['file'])
            filename=entry['source_name']+'.vrp';shutil.copyfile(sources[case]/'originals'/filename,folder/'originals'/filename)
    write(folder/'plan.json',plan);write(folder/'scope.json',scope)
    return plan


def prepare_C(selected):
    """Admit the ten fixed sources after the method has been locked."""
    request=read(ROOT/'budget_request.json');allowed=request['phases']['C']['geometry_ids']
    folder=ROOT/'C';folder.mkdir(exist_ok=True);(folder/'originals').mkdir(exist_ok=True)
    links={int(n):url for n,url in read(ROOT/'source_links.json').items()}
    uses=[]
    for prior in ROOT.parent.rglob('plan.json'):
        if prior.is_relative_to(ROOT) or 'qualification' in prior.parts:continue
        if not ((prior.parent/'launch_intent.json').exists() or (prior.parent/'recovered/outputs/progress.json').exists()):continue
        previous=read(prior)
        if any(c.get('geometry') in {f'XTW-n{n}' for n in allowed} for c in previous.get('cells',[])):uses.append(str(prior))
    write(folder/'history_admission.json',dict(prior_execution_matches=uses))
    assert not uses,'Proposed independent source already used'
    adapter=(ROOT/'src/xtw_adapter.py').read_text().replace('not 101<dimension<201',f'dimension not in {allowed!r}')
    namespace={'__name__':'approved_mapping'};exec(compile(adapter,'approved_mapping.py','exec'),namespace)
    old,old_entries,templates,sources=old_inputs();reference=next(iter(templates.values()))
    old_nodes=[read(sources[c]/e['file'])['nodes'] for c,e in old_entries.items()]
    def original_coordinates(path):
        active=False;rows=[]
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip()=='NODE_COORD_SECTION':active=True;continue
            if active and line.strip().endswith('_SECTION'):break
            if active:
                values=line.split()
                if values and 1<=int(values[0])<=101:rows.append(tuple(map(float,values[1:])))
        return sorted(rows)
    old_originals=[original_coordinates(sources[c]/'originals'/(e['source_name']+'.vrp')) for c,e in old_entries.items()]
    entries={};new_templates={};admission=[]
    for n in allowed:
        from urllib.parse import urljoin
        url=urljoin('https://galgos.inf.puc-rio.br',links[n])
        raw=urllib.request.urlopen(url,timeout=30).read();source=folder/'originals'/f'XTW-n{n}.vrp'
        source.write_bytes(raw);mapped=namespace['mapped_source'](source)
        original=original_coordinates(source)
        assert original not in old_originals,'Repeated original geometry'
        old_originals.append(original)
        nodes=mapped['nodes'];coords=sorted(tuple(row[1:3]) for row in nodes)
        assert not any(coords==sorted(tuple(row[1:3]) for row in previous) for previous in old_nodes),'Repeated geometry'
        old_nodes.append(nodes)
        # Geometry IDs follow the existing adapter identity format.
        geometry=hashlib.sha256(json.dumps(nodes,separators=(',',':')).encode()).hexdigest()
        case=mapped['case'];name=case+'.json';write(folder/name,mapped)
        entry=dict(file=name,source_name=f'XTW-n{n}',sha256=hashlib.sha256((folder/name).read_bytes()).hexdigest(),geometry_sha256=geometry)
        entries[case]=entry
        c=copy.deepcopy(reference);c.update(case=case,geometry=f'XTW-n{n}')
        c['task_identity'].update(case=case,source_sha256=entry['sha256'],geometry_sha256=geometry)
        new_templates[c['geometry']]=c
        admission.append(dict(source=f'XTW-n{n}',url=url,selected_original_ids=mapped['selected_source_ids'],repeated_coordinates=False))
    plan=make('C',selected,entries,new_templates)
    (folder/'xtw_adapter.py').write_text(adapter,encoding='utf-8')
    write(folder/'source_admission.json',dict(status='PASS_METADATA',sources=admission,method_locked=selected,hard_feasibility='PENDING_WORKER_ADMISSION'))
    return plan


if __name__=='__main__':
    for phase in ('D','B'):make(phase)
    print('D and B packages prepared; C admission deferred until method lock')
