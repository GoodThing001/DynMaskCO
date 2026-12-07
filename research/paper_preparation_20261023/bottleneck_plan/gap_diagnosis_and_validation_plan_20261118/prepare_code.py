"""Prepare the approved experiment in its own source directory."""
from pathlib import Path
import ast

ROOT=Path(__file__).resolve().parent


def change(name, replacements):
    path=ROOT/'src'/name
    value=path.read_text(encoding='utf-8')
    for old,new in replacements:
        if old not in value:
            raise ValueError((name,old[:100]))
        value=value.replace(old,new)
    ast.parse(value)
    path.write_text(value,encoding='utf-8')


def main():
    change('online_worker.py',[
        ("if cell['arm']=='PREFILTER':", "if cell['arm'] in ('PREFILTER','SPLIT_PREFILTER'):"),
        ("pipeline=timing_pipeline.run, create_state=timing_pipeline.create_state,", "pipeline=(__import__('route_split').run if cell['arm']=='SPLIT_PREFILTER' else timing_pipeline.run), create_state=timing_pipeline.create_state,"),
        ("('ALNS','REFERENCE','PREFILTER')", "('ALNS','REFERENCE','PREFILTER','SPLIT_PREFILTER')")])
    change('diagnostic_worker.py',[
        ('deadline=start+3600', "deadline=start+plan['worker_s']"),
        ("cap=5 if cell['arm']=='PROBE' else 40", "cap=5 if cell['arm']=='PROBE' else 35"),
        ("if cell['arm']=='PROBE':\n                            runtime.begin", "if cell['arm']=='PROBE':\n                            p=prefix['prefix_boundary_s']\n                            runtime.begin"),
        ("result=economic_run(task,prefix['routes'],prefix['score']['net_benefit_U'],\n                                'FULL',bridge,cached,start=origin,window_start=origin,deadline=origin+1,state=create_state())",
         "import timing_pipeline, filtered_long_tail_exchange\n                            with timing_pipeline.bind_attribute(timing_pipeline,'long_tail_exchange',filtered_long_tail_exchange):\n                                result=economic_run(task,prefix['routes'],prefix['score']['net_benefit_U'],\n                                    'FULL',bridge,cached,start=origin-p,window_start=origin+29-p,deadline=origin+max(0.,30-p),state=create_state()) if p<30 else dict(history=[],records=[],late=False)\n                            generation_s=time.perf_counter()-origin if p<30 else 0."),
        ("economic_candidate=candidate,pipeline=result,source_state=actual,", "economic_candidate=candidate,generation_s=generation_s,prefix_boundary_s=p,pipeline=result,source_state=actual,"),
        ("arm=cell['arm'];end=origin+31", "arm=cell['arm'];packet=candidate;candidate=packet['event'];p=packet['p'];charge=0. if arm=='NATIVE' else packet['c'];origin=origin-p-charge;end=origin+60"),
        ("if arm in ('WAIT_CLEAR','INJECT_CLEAR'):", "if arm in ('ARCHIVE_ONLY','INJECT_BOTH'):"),
        ("if arm.startswith('INJECT'):", "if arm=='INJECT_BOTH':"),
        ("if arm!='CONTINUE':\n                                runtime.mark('intervention_wait')\n                                time.sleep(max(0,origin+1-time.perf_counter()))", "runtime.mark('continuation')"),
        ("terminal=make_terminal(task,cell,tracker.events,origin,source_state=actual,", "native_final=max(e['score']['net_benefit_U'] for e in tracker.events)\n                            output_events=list(tracker.events)\n                            if arm=='ARCHIVE_ONLY' and candidate is not None:output_events.append(candidate)\n                            terminal=make_terminal(task,cell,output_events,origin,native_final_U=native_final,source_state=actual,"),
        ("continuation_started_s=continuation_started,scientific_window_s=31,", "continuation_started_s=continuation_started,scientific_window_s=60,prefix_boundary_s=p,charged_generation_s=charge,"),
        ("protection(3600,deadline)", "protection(plan['worker_s'],deadline)"),
        ("+270>deadline-300", "+180>deadline-plan['post_s']"),
        ("block_deadline=block_start+270", "block_deadline=block_start+180"),
        ("protection(45,block_start+45)", "protection(35,block_start+35)"),
        ("block_start+45", "block_start+35"),
        ("block_start+44", "block_start+34"),
        ("prefix=max(tracker.events,key=lambda e:e['score']['net_benefit_U'])", "prefix=dict(max(tracker.events,key=lambda e:e['score']['net_benefit_U']),prefix_boundary_s=time.perf_counter()-block_start)"),
        ("candidate=probe['economic_candidate'];ledger['probes']+=1", "candidate=dict(event=probe['economic_candidate'],p=probe['prefix_boundary_s'],c=probe['generation_s']);ledger['probes']+=1"),
        ("            phase='post'\n            with protection(240,deadline-60):", "            from split_diagnostic import run_sources\n            run_sources(root,out,plan,quota,ticket,deadline,ledger,runtime)\n            phase='post'\n            with protection(plan['post_s'],deadline-10):")])


if __name__=='__main__':main()
