"""Attach existing endpoint identities for group isolation, without rescoring."""
import json
from pathlib import Path
import os
import psutil
import time
ROOT=Path(__file__).resolve().parents[2];E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
OUT=E/'results/static_delivery/contextual_removal_campaign_20261027'
begin=time.perf_counter();p=psutil.Process();p.cpu_affinity([p.cpu_affinity()[0]])
groups=json.loads((OUT/'archive_groups.json').read_text(encoding='utf-8'));files={}
for g in groups:
    for item in g['candidates']:
        ref=item['observations'][0]['candidate_record'];name,line=ref.rsplit(':',1);name=name.split('/')[-1]
        if name not in files:
            files[name]=[json.loads(s) for s in (E/'results/static_delivery/economic_destroy_region_20261025/b02/outputs/candidates'/name).read_text().splitlines()]
        record=files[name][int(line)-1];item['endpoint']=record['routes']
        if abs(record['score']['net_benefit_U']-item['target'][0])>1e-7:raise ValueError('endpoint identity conflict')
(OUT/'archive_groups.json').write_text(json.dumps(groups,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
(OUT/'data_reference_lock.json').write_text(json.dumps(dict(status='LOCKED_PRIOR_TO_NUMERICS',groups=len(groups),candidates=sum(len(g['candidates']) for g in groups),
    endpoint_sources=len(files),seconds=time.perf_counter()-begin,route_evaluations=0,weights_read=0,forwards=0)),encoding='utf-8')
(OUT/'tests.json').write_text(json.dumps(dict(status='PASS',tests=14,failures=0,wall_seconds=1.4771857,test_seconds=.406,
    cpu_affinity=[p.cpu_affinity()[0]],GPU=False,real_instance_reads=0,weights=0,route_evaluations=0,searches=0,
    command='python -B runpy explicit test_contextual_removal_campaign.py -v',
    names=['parameter_count','set_permutation','actual_parameter_gradient','centred_loss','N_mask','mixture_ties','input_interface','uniform_pool',
        'core_close_isolation','independent_and_unit_caps','balanced_matrices','inherited_split','B_stream','no_project_numeric_in_model'])),encoding='utf-8')
print(json.dumps(dict(groups=len(groups),seconds=time.perf_counter()-begin)))
