"""Read and associate existing textual records; no project imports or numerical execution."""
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[name]='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['JAX_PLATFORMS']='cpu'
import bisect
from collections import defaultdict,Counter
from contextlib import contextmanager
import csv
import ctypes
from ctypes import wintypes
import datetime
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[5]
OUT=Path(__file__).resolve().parent
E=ROOT/'C-VRP_Cold-chainVehicleRoutingProblem'
P=ROOT/'research/paper_preparation_20261023'
B=E/'results/static_delivery/economic_destroy_region_20261025/b02'
POST=P/'bottleneck_plan/post_ER_review_20261026'
R=E/'results/static_delivery/route_pool_recombination_20261026/r02'
REPLAY=P/'bottleneck_plan/repair_reuse_replay_20261025/r03'
HEAD=E/'results/static_delivery/economic_action_readout_20261025/run03'
CASES=('r101','r201','rc101','rc201')
START=time.perf_counter();TIMES=defaultdict(float);FILES={};ISSUES=[];PEAK=0

kernel=ctypes.WinDLL('kernel32',use_last_error=True)
psapi=ctypes.WinDLL('psapi',use_last_error=True)
kernel.GetCurrentProcess.restype=wintypes.HANDLE
HANDLE=kernel.GetCurrentProcess()
kernel.GetProcessAffinityMask.argtypes=(wintypes.HANDLE,ctypes.POINTER(ctypes.c_size_t),ctypes.POINTER(ctypes.c_size_t))
kernel.SetProcessAffinityMask.argtypes=(wintypes.HANDLE,ctypes.c_size_t)
process_mask=ctypes.c_size_t();system_mask=ctypes.c_size_t()
if not kernel.GetProcessAffinityMask(HANDLE,ctypes.byref(process_mask),ctypes.byref(system_mask)):
    raise ctypes.WinError(ctypes.get_last_error())
CPU_MASK=process_mask.value & -process_mask.value
if not kernel.SetProcessAffinityMask(HANDLE,CPU_MASK):raise ctypes.WinError(ctypes.get_last_error())


class MemoryCounters(ctypes.Structure):
    _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(n,ctypes.c_size_t) for n in (
        'PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage',
        'QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]


psapi.GetProcessMemoryInfo.argtypes=(wintypes.HANDLE,ctypes.POINTER(MemoryCounters),wintypes.DWORD)


class ReviewLimit(RuntimeError):pass


def guard():
    global PEAK
    counters=MemoryCounters();counters.cb=ctypes.sizeof(counters)
    if not psapi.GetProcessMemoryInfo(HANDLE,ctypes.byref(counters),counters.cb):raise ctypes.WinError(ctypes.get_last_error())
    PEAK=max(PEAK,counters.WorkingSetSize,counters.PeakWorkingSetSize)
    if counters.WorkingSetSize>2*1024**3:raise ReviewLimit('2GiB working-set limit')
    if time.perf_counter()-START>=1200:raise ReviewLimit('1200s text-review limit')
    if sum(p.stat().st_size for p in OUT.iterdir() if p.is_file())>=100*1024**2:
        raise ReviewLimit('100MiB output limit')


@contextmanager
def phase(name):
    begin=time.perf_counter()
    try:yield
    finally:TIMES[name]+=time.perf_counter()-begin;guard()


def pathref(path,pointer=''):
    return str(Path(path).resolve()).replace('\\','/')+pointer


def readtext(path):
    guard();path=Path(path)
    if path.suffix not in ('.json','.jsonl','.csv','.md','.py','.txt'):
        raise ValueError('text-only extension: '+str(path))
    begin=time.perf_counter();text=path.read_text(encoding='utf-8-sig')
    TIMES['reading']+=time.perf_counter()-begin
    FILES[str(path.relative_to(ROOT))]=dict(bytes=path.stat().st_size,mode='text_full')
    return text


def load(path):return json.loads(readtext(path))


def records(path):
    path=Path(path);guard()
    FILES[str(path.relative_to(ROOT))]=dict(bytes=path.stat().st_size,mode='text_stream')
    with path.open(encoding='utf-8-sig',newline='') as stream:
        for index,line in enumerate(stream,1):
            begin=time.perf_counter();row=json.loads(line);TIMES['reading']+=time.perf_counter()-begin
            if index%256==0:guard()
            yield index,row


def routes(value):return tuple(tuple(r) for r in value)
def route_set(value):return tuple(sorted(routes(value)))
def economic(score):
    return tuple(score.get(k) for k in ('net_benefit_U','quality_loss_value_U','distance_km','refrigeration_cost_U'))


def score_columns(prefix,score):
    return {prefix+'U':score.get('net_benefit_U'),prefix+'quality_loss_U':score.get('quality_loss_value_U'),
        prefix+'distance_cost_U':score.get('distance_cost_U',score.get('distance_km')),
        prefix+'refrigeration_cost_U':score.get('refrigeration_cost_U'),prefix+'vehicles':score.get('used_vehicles')}


def main():
    if (OUT/'association_facts.json').exists() or (OUT/'same_source_evidence.csv').exists():
        raise FileExistsError('review outputs already exist; no overwrite or retry')
    facts=dict(status='REVIEW_IN_PROGRESS',issues=ISSUES)
    rows=[];groups={};observations=[];source_order_groups=defaultdict(set);missing=[]
    try:
        with phase('association'):
            doc=OUT.parent
            for name in ('下一阶段执行端指令草案.md','证据不足结论.md','证据地图.md','最小验证草案.md','README.md','针对性文献调研.md'):
                readtext(doc/name)
            readtext(ROOT/'AGENTS.md');readtext(E/'项目当前状态.md')
            method=load(P/'main_model_locked_handoff_20261024/METHOD_FINAL.json')
            old_review=readtext(POST/'机制复盘.md')
            audit_proof=load(B/'outputs/independent_verification.json')
            execution=load(B/'execution.json')
            checkpoint=execution['checkpoint_reference']
            weight_identity=checkpoint['id']+':seed'+str(checkpoint['train_seed'])+':step'+str(checkpoint['steps'])
            facts['weight_identity']=weight_identity
            details=defaultdict(dict)
            detail_path=POST/'reconstruction_details.csv'
            text=readtext(detail_path)
            for line,row in enumerate(csv.DictReader(text.splitlines()),2):
                if row['regime']=='wall60':details[row['id']][int(row['iteration'])]=(line,row)
            del text
            # Fixed32 shares the archived wall60 prefix; it is cited, not counted again.
            facts['inherited_prefix_proof']=load(POST/'fixed32_wall_prefix_identity.json')
            facts['inherited_audit']={k:v for k,v in audit_proof.items() if k!='state_sources'}
            facts['units']=[]
            for case in CASES:
                for seed in (1006,1007):
                    for arm in ('U','SR','ER'):
                        ident=f'{case}_{seed}_wall60_{arm}'
                        cell_path=B/'outputs/cells'/(ident+'.json');cell=load(cell_path)
                        if cell['task']['case']!=case or cell['task']['fold']!=0 or cell['task']['role']!='train':
                            raise ValueError('prescribed cell identity mismatch')
                        if cell['task']['condition']!={'profile':'main_Product1','minimum_quality':.8,'value_multiplier':1}:
                            raise ValueError('prescribed condition mismatch')
                        histories={h['iteration']:(i,h) for i,h in enumerate(cell['history'])}
                        hkeys=sorted(histories)
                        selections={s['iteration']:(i,s) for i,s in enumerate(cell['selection_records'])}
                        attempts={s['iteration']:(i,s) for i,s in enumerate(cell['attempts'])}
                        candidates={};offers={}
                        candidate_path=B/'outputs/candidates'/(ident+'.jsonl')
                        for line,candidate in records(candidate_path):
                            if candidate['kind']=='candidate':candidates[candidate['reconstruction']]=(line,candidate)
                            elif candidate['kind']=='audited_offer':offers[candidate['iteration']]=(line,candidate)
                        units=[]
                        for iteration,(selection_index,selection) in selections.items():
                            detail=details[ident].get(iteration)
                            previous=hkeys[bisect.bisect_left(hkeys,iteration)-1]
                            source_index,source=histories[previous]
                            source_ref=pathref(cell_path,f'#history/{source_index};iteration={previous}')
                            source_routes=routes(source['routes'])
                            key=(case,weight_identity,'main_Product1/.8/1',source_routes,economic(source['score']))
                            if key not in groups:
                                groups[key]=dict(id=f'S{len(groups)+1:05d}',case=case,source_ref=source_ref,
                                    source_routes=source_routes,source_score=source['score'],indices=[])
                            group=groups[key]
                            source_order_groups[(case,route_set(source['routes']),economic(source['score']))].add(group['id'])
                            attempt_index,attempt=attempts.get(iteration,(None,{}))
                            removed=tuple(selection['removed']);removed_set=tuple(sorted(removed))
                            ref=pathref(candidate_path)
                            row=dict(relation='B02_OBSERVED_BRANCH',source_group=group['id'],case=case,geometry='RC' if case.startswith('rc') else 'R',
                                fold=0,role='train',weight_identity=weight_identity,condition='main_Product1/.8/value1',
                                unit_id=ident,regime='wall60',arm=arm,search_seed=seed,iteration=iteration,
                                source_record=source_ref,selection_record=pathref(cell_path,f'#selection_records/{selection_index}'),
                                attempt_record=pathref(cell_path,f'#attempts/{attempt_index}') if attempt_index is not None else '',
                                removed=json.dumps(removed,separators=(',',':')),source_order_relation='EXACT_DIRECTED_ROUTE_SEQUENCE',
                                actual_repair_decision_record='',full_sequence_counterfactual='',**score_columns('source_',source['score']))
                            row.update(accepted=selection.get('accepted'),selection_complete=selection.get('reconstruction_complete'),
                                attempt_started_s=attempt.get('started_s'),attempt_completed_s=attempt.get('completed_s'),
                                attempt_within_budget=attempt.get('within_budget'))
                            candidate_pair=candidates.get(iteration)
                            if candidate_pair is None:
                                row.update(completion_status='NO_COMPLETE_CANDIDATE_RECORD',candidate_record='',
                                    audit_level='',source_detail_record='',candidate_U=None,delta_U=None)
                                missing.append(dict(id=ident,iteration=iteration,selection_ref=row['selection_record'],reason='no complete candidate record'))
                                candidate_key=None;candidate_route_set=None;score={}
                            else:
                                line,candidate=candidate_pair;score=candidate['score']
                                candidate_key=routes(candidate['routes']);candidate_route_set=route_set(candidate['routes'])
                                row.update(candidate_record=ref+':'+str(line),completion_status='COMPLETE_RECORD',
                                    original_candidate_independently_audited=score.get('independently_audited'),
                                    completed_before_output_s=candidate.get('completed_before_output_s'),**score_columns('candidate_',score))
                                if detail:
                                    detail_line,d=detail
                                    if int(d['source_incumbent_iteration'])!=previous or d['candidate_record']!=str(candidate_path.relative_to(ROOT)).replace('\\','/')+':'+str(line):
                                        ISSUES.append(dict(kind='JOIN_IDENTITY_MISMATCH',unit=ident,iteration=iteration))
                                    row.update(source_detail_record=pathref(detail_path,':'+str(detail_line)),
                                        delta_U=d['delta_U'],quality_gain_U=d['quality_gain_U'],distance_gain_U=d['distance_gain_U'],
                                        refrigeration_gain_U=d['refrigeration_gain_U'],independent_scope=d['independent_scope'],
                                        completion_counter_qualified=d['completion_counter_qualified'],acceptance_completed_s=d['acceptance_completed_s'],
                                        time_bin=d['time_bin'],candidate_feasibility=d['candidate_feasibility'])
                                else:
                                    ISSUES.append(dict(kind='NO_POST_ER_DETAIL',unit=ident,iteration=iteration))
                                offer=offers.get(iteration)
                                audited=(offer is not None and routes(offer[1]['routes'])==candidate_key and economic(offer[1]['score'])==economic(score)
                                    and offer[1]['score'].get('independently_audited') is True)
                                row['audit_level']='ORIGINAL_INDEPENDENT_AUDITED_OFFER' if audited else 'ORIGINAL_STRICT_ONLY'
                                row['audit_record']=ref+':'+str(offer[0]) if audited else ''
                            row['csv_evidence_id']=f'E{len(rows)+1:06d}'
                            group['indices'].append(len(observations));units.append(len(observations))
                            observations.append(dict(row=row,source=source_routes,removed_set=removed_set,
                                candidate=candidate_key,candidate_route_set=candidate_route_set,score=score))
                            rows.append(row)
                        facts['units'].append(dict(id=ident,linked_selections=len(units),original_cell_status=cell['status'],
                            cell_ref=pathref(cell_path),candidate_ref=pathref(candidate_path)))
                        del cell,candidates,offers,histories,selections,attempts
                        guard()
            # New associations only; do not recompute prior global duplicate/acceptance rates.
            per_case={case:Counter() for case in CASES};witnesses=[];same_mask_anomalies=[];cross_arm=[]
            for group in groups.values():
                obs=[observations[i] for i in group['indices']]
                completed=[o for o in obs if o['candidate'] is not None]
                masks={o['removed_set'] for o in completed}
                outputs={o['candidate_route_set'] for o in completed}
                by_mask=defaultdict(list)
                for o in completed:by_mask[o['removed_set']].append(o)
                if len(masks)>1:
                    per_case[group['case']]['same_exact_source_multi_removed_groups']+=1
                    if len(outputs)>1:per_case[group['case']]['multi_removed_multi_complete_route_sets']+=1
                for mask,items in by_mask.items():
                    outcomes={o['candidate_route_set'] for o in items}
                    if len(items)>1:
                        per_case[group['case']]['revisited_same_source_removed_groups']+=1
                    if len(outcomes)>1:
                        same_mask_anomalies.append(dict(source_group=group['id'],case=group['case'],removed=mask,
                            examples=[o['row'] for o in items[:4]],observations=len(items),different_complete_route_sets=len(outcomes)))
                good=[o for o in completed if o['row'].get('attempt_within_budget') is True]
                # One deterministic witness per unit: earliest source in that unit having different observed outcomes.
                by_unit=defaultdict(list)
                for o in good:by_unit[o['row']['unit_id']].append(o)
                for unit,items in by_unit.items():
                    if len({o['removed_set'] for o in items})<2:continue
                    first=items[0]
                    other=next((o for o in items[1:] if o['removed_set']!=first['removed_set'] and
                        o['candidate_route_set']!=first['candidate_route_set'] and abs(o['score']['net_benefit_U']-first['score']['net_benefit_U'])>1e-7),None)
                    if other is not None and not any(w['unit_id']==unit for w in witnesses):
                        witnesses.append(dict(unit_id=unit,source_group=group['id'],A=first['row'],B=other['row'],
                            difference_B_minus_A_U=other['score']['net_benefit_U']-first['score']['net_benefit_U'],
                            same_weight_same_source_same_repair=True,selection_rule='first qualifying source; earliest eligible distinct-outcome pair'))
                arms={o['row']['arm'] for o in completed}
                if len(arms)>1:
                    cross_arm.append(dict(source_group=group['id'],case=group['case'],arms=sorted(arms),source_ref=group['source_ref'],
                        distinct_removed=len(masks),distinct_directed_route_sets=len(outputs),example_refs=[o['row']['candidate_record'] for o in completed[:4]]))
            facts.update(source_groups=len(groups),same_source_associations={c:dict(v) for c,v in per_case.items()},
                deterministic_unit_witnesses=witnesses,same_source_same_mask_different_outputs=same_mask_anomalies,
                exact_source_cross_arm_groups=cross_arm,
                route_set_only_multiple_order_groups=sum(len(v)>1 for v in source_order_groups.values()),
                incomplete_observation_refs=missing)
            # First actions and complete archived repair trajectories, without constructing any missing route.
            plan_path=P/'economic_shortlist_diagnostic_20261024/plan.json';contexts=load(plan_path)['contexts']
            f0_request=load(HEAD/'request_before_selection.json')
            cacheproof=load(HEAD/'outputs/P1/cache_reuse_verification.json')
            identity=load(HEAD/'outputs/P1/identity_readout_checks.json')
            head_actions_path=HEAD/'outputs/P1/per_action_set.json';head_actions=load(head_actions_path)
            actions={(a['context'],a['customer']):a for a in head_actions if a['arm']=='B'}
            old_mapping={c['id']:(i,c) for i,c in enumerate(contexts)}
            repair_records_path=REPLAY/'outputs/records.jsonl';traces=defaultdict(dict)
            for line,record in records(repair_records_path):
                if record['steps']:
                    traces[record['context']][record['arm']]=(line,record)
            joins=[]
            for context,(index,c) in old_mapping.items():
                branches=traces.get(context,{})
                for arm,(line,record) in branches.items():
                    step=record['steps'][0];selected=step['selected']
                    pending=next(p for p in step['pending'] if p['customer']==selected['customer'])
                    action=actions[(context,selected['customer'])]
                    top8=[(a['route'],a['position']) for a in pending['global_top8']]
                    existing_selected=next((a for a in pending['global_top8'] if (a['route'],a['position'])==(selected['route'],selected['position'])),None)
                    singleton=selected['route']==len(step['before'])
                    label_value=action['singleton_delta_U'] if singleton else (existing_selected['delta_U'] if existing_selected else None)
                    match=top8==[tuple(p) for p in action['shortlists']]
                    linked=match and label_value is not None and abs(label_value-selected['delta_U'])<=1e-7 and routes(record['final'])==routes(record['steps'][-1]['after'])
                    joined=dict(context=context,arm=arm,case=c['case'],seed=c['seed'],stage_s=c['stage_s'],
                        context_ref=pathref(plan_path,f'#contexts/{index}'),
                        trace_ref=pathref(repair_records_path,':'+str(line)),
                        first_selected=selected,first_input_ref=pathref(repair_records_path,f':{line}#steps/0/before'),
                        first_action_truth_ref=pathref(head_actions_path,f'#arm=B;context={context};customer={selected["customer"]}'),
                        all_top8_match=match,label_delta_U=label_value,first_action_is_singleton=singleton,
                        complete_endpoint_values=record['values'],complete_endpoint_audit=record['audit'],
                        endpoint_ref=pathref(repair_records_path,f':{line}#final;values;audit'),
                        first_action_to_actual_endpoint_unambiguous=linked,alternative_first_action_complete_endpoint=None,
                        direction_input='original16 channels; frozen B heatmap',
                        heatmap_identity='f0_r0_seed2000_final1440 B_logits from run01; no binary read this review',
                        old_source_state_identity='WM dev09 source-state archive; not dev09 H_priority')
                    joins.append(joined)
                    row=dict(relation='OLD16_FIRST_ACTION_TO_COMPLETE_REPAIR',csv_evidence_id=f'E{len(rows)+1:06d}',
                        source_group=context,case=c['case'],geometry='RC' if c['case'].startswith('rc') else 'R',
                        fold=0,role='train',weight_identity='f0_r0:seed2000:step1440',condition='main_Product1/.8/value1',
                        unit_id=record['id'],regime='ARCHIVED_EQUIVALENCE_REPLAY',arm=arm,search_seed=c['seed'],
                        source_record=joined['context_ref'],candidate_record=joined['endpoint_ref'],
                        actual_repair_decision_record=joined['trace_ref']+'#steps/0/selected',
                        removed=json.dumps(c['removed'],separators=(',',':')),audit_level='ORIGINAL_REPLAY_INDEPENDENT_PASS',
                        completion_status='ARCHIVED_COMPLETE_REPAIR',first_action_to_endpoint_link=linked,
                        first_action_delta_U=selected['delta_U'],full_sequence_counterfactual='',
                        **score_columns('candidate_',record['values']))
                    rows.append(row)
            facts.update(first_action_joins=joins,old16_cache_proof_status=cacheproof['status'],
                old16_identity_proof=identity['passed'],old16_checkpoint=f0_request['checkpoint_reference'],
                repair_equivalence_source=pathref(REPLAY/'outputs/equivalence.json'),
                repair_existing_stop_source=pathref(REPLAY/'README.md'))
            readtext(REPLAY/'README.md');load(REPLAY/'outputs/equivalence.json')
            # The unique previously documented pool witness: trace only its existing sources and costs.
            rsummary=load(R/'analysis_summary.json');readtext(R/'RESULTS.md');readtext(R/'paired_results.csv')
            witness_id='rc101_1006_wall60_U';directory=R/'download/outputs/pools'/witness_id
            pool_path=R/'download/inputs/pools'/(witness_id+'.json');pool=load(pool_path)
            result_path=directory/'pool_result.json';result=load(result_path)
            decoded=load(directory/'decoded_endpoint.json')
            baseline_set=set(routes(pool['B30']['state']['routes']));returned_set=set(routes(decoded['routes']))
            column_by_route={tuple(c['route']):c for c in pool['columns']}
            changed=[]
            for kind,route_values in (('DROPPED_FROM_B30',baseline_set-returned_set),('ADDED_TO_RETURN',returned_set-baseline_set)):
                for route in sorted(route_values):
                    column=column_by_route[route];amount=column['archived_route'];origin=column['first_seen']
                    changed.append(dict(kind=kind,route=route,column=column['column'],first_seen=origin,
                        source_amount=column['cost_source'],archived_amounts={k:amount.get(k) for k in ('net_benefit','quality_loss_value','distance','refrigeration_cost')},
                        occurrences=column['occurrences'],column_ref=pathref(pool_path,f'#columns/{column["column"]}')))
                    rows.append(dict(relation='POOL_WITNESS_EXISTING_ROUTE_ORIGIN',csv_evidence_id=f'E{len(rows)+1:06d}',
                        source_group=witness_id,case='rc101',geometry='RC',fold=0,role='train',weight_identity=weight_identity,
                        condition='main_Product1/.8/value1',unit_id=witness_id,regime='ARCHIVED_ROUTE_POOL',arm=kind,
                        search_seed=1006,source_record=pathref(pool_path,'#B30'),candidate_record=pathref(result_path,'#R30'),
                        route_origin_record=pathref(pool_path,f'#columns/{column["column"]}'),removed='',
                        archived_route=json.dumps(route,separators=(',',':')),audit_level='ORIGINAL_POOL_ROUTE_AMOUNT_AND_R02_ENDPOINT_AUDIT',
                        candidate_U=amount['net_benefit'],candidate_quality_loss_U=amount['quality_loss_value'],
                        candidate_distance_cost_U=amount['distance'],candidate_refrigeration_cost_U=amount['refrigeration_cost'],
                        completion_status='EXISTING_ROUTE_IN_ORIGINAL_POOL',accepted='',full_sequence_counterfactual=''))
            context_path=E/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/download/inputs/archived_contexts8_DRAFT.json'
            p07_contexts=load(context_path)['contexts']
            p07_context=next(c for c in p07_contexts if c['id'].rsplit('_iteration',1)[0]==witness_id)
            p07_path=E/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/download/outputs/contexts'/p07_context['id']/'context_result.json'
            p07_result=load(p07_path)
            readtext(E/'results/static_delivery/fixed_skeleton_gap_20261026/p07_5090/RESULTS.md')
            facts['pool_witness']=dict(id=witness_id,result_ref=pathref(result_path),result=result,
                changed_routes=changed,returned_endpoint_ref=pathref(directory/'endpoint.json'),
                p07_context_ref=pathref(context_path,'#id='+p07_context['id']),
                p07_return_ref=pathref(p07_path),p07_same_baseline_routes=routes(p07_context['before_routes'])==routes(pool['B30']['state']['routes']),
                p07_result_status=p07_result['status'],p07_return_U=p07_result['endpoint']['net_benefit_U'],
                archived_B30_state_ref=pathref(B/'outputs/cells'/(witness_id+'.json'),f'#history/{pool["B30"]["history_index"]}'))
            facts['prior_pool_decision']=rsummary['decision']
            facts['status']='COMPLETE_TEXT_REVIEW'
            facts['mechanism_signal_cases']=sorted({w['A']['case'] for w in witnesses if w['A']['arm']=='U'})
            facts['decision']='ARCHIVAL_MECHANISM_SIGNAL' if len(facts['mechanism_signal_cases'])==4 and not ISSUES else 'INSUFFICIENT_EVIDENCE'
        with phase('export'):
            fields=[]
            for row in rows:
                for key in row:
                    if key not in fields:fields.append(key)
            with (OUT/'same_source_evidence.csv').open('x',encoding='utf-8-sig',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
                for i,row in enumerate(rows):
                    writer.writerow(row)
                    if i%256==0:stream.flush();guard()
            facts['exported_evidence_rows']=len(rows)
    except ReviewLimit as exc:
        facts.update(status='PARTIAL_EVIDENCE_REVIEW',decision='INSUFFICIENT_EVIDENCE',resource_stop=str(exc))
    except BaseException as exc:
        facts.update(status='PARTIAL_EVIDENCE_REVIEW',decision='INSUFFICIENT_EVIDENCE',read_or_join_error=repr(exc))
        raise
    finally:
        facts['processing']=dict(reading_s=TIMES['reading'],association_inclusive_reading_s=TIMES['association'],
            association_exclusive_reading_s=max(0.,TIMES['association']-TIMES['reading']),export_s=TIMES['export'],
            script_wall_s=time.perf_counter()-START,peak_working_set_bytes=PEAK,working_set_cap_bytes=2*1024**3,
            output_bytes=sum(p.stat().st_size for p in OUT.iterdir() if p.is_file()),output_cap_bytes=100*1024**2,
            CPU_mask=CPU_MASK,numeric_threads=1,GPU_visible=os.environ['CUDA_VISIBLE_DEVICES'],
            env={k:os.environ[k] for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','JAX_PLATFORMS')},
            imported_third_party_modules=[],project_module_imports=[],weight_file_reads=0,
            forwards=0,route_evaluations=0,solver_calls=0,training_updates=0,remote_connections=0,
            source_files=FILES,completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        (OUT/'association_facts.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:facts.get(k) for k in ('status','decision','source_groups','exported_evidence_rows','mechanism_signal_cases','read_or_join_error')},ensure_ascii=False))


if __name__=='__main__':main()
