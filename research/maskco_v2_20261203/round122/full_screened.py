"""Run three screened or triple-tail plans within the original actual 60-second search."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from pathlib import Path
from statistics import fmean
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT/r) for r in ("round102","round119","round116")]
from full_match import actual_online, core, cycles, jobs as reference_jobs, load_pinned_alns, panel_for, run_arm
from paid_screen import screened_price
from paid_seams import EPS, call_tail, graph_order, np, proposals

ARMS=("triple","four","all_seams")
SEED=72529
SLOTS=(1,3,5,7)
SCREENED=partial(graph_order,pricer=screened_price)


def schedule(smoke,cpus):
    cases=[(source,case) for source,case,_ in reference_jobs(False)]
    if smoke:
        cases=[next((s,c) for s,c in cases if s==source) for source in ("GH","XTW")]
    return [(*item,cpus[i%len(cpus)]) for i,item in enumerate(cases)]


def fitted_tail(mode,span,pair_end,telemetry):
    def tail(task,parent,method,exact,start,deadline):
        before=perf_counter()-start
        pair,hist,calls,late=call_tail(task,parent,exact,start,start+pair_end,proposals)
        pair_return=perf_counter()-start
        triple_end=deadline if mode=="triple" else deadline-span
        triple,history,cycles_calls,cycles_late=call_tail(task,pair,exact,start,triple_end,cycles)
        full_history=[*hist,*history]
        calls+=cycles_calls
        late+=cycles_late
        opened=perf_counter()
        telemetry.update(tail_begin_s=before,pair_return_s=pair_return,triple_return_s=opened-start,
                         pair_gain_U=pair["U"]-parent["U"],triple_gain_U=triple["U"]-pair["U"],
                         graph_parent_U=triple["U"],graph_gain_U=0.,after_graph_U=0.,
                         graph_s=0.,graph_candidate=None)
        if mode=="triple" or opened>=deadline:
            return triple,full_history,calls,late
        routes=tuple(map(tuple,triple["routes"]))
        giant,bound,variants=SCREENED(task,routes,mode)
        built=perf_counter()
        candidate=dict(timely=False,variants=variants,certificate_U=bound,graph_ready_s=built-start)
        telemetry["graph_s"]=built-opened
        best=triple
        if built<deadline:
            evaluated=exact(task,giant)
            done=perf_counter()
            gain=evaluated["strict_U"]-triple["U"]
            if gain+EPS<bound:
                raise ValueError("The original strict full Split price is below the screened graph's certificate")
            calls+=1
            candidate.update(timely=done<=deadline,strict_gain_U=gain,selected_s=done-start,
                             audit_error_U=evaluated["audit_error_U"])
            if done>deadline:
                late+=1
            elif gain>EPS:
                best=dict(U=evaluated["strict_U"],routes=evaluated["routes"],global_elapsed_s=done-start,origin=mode)
                full_history.append(best)
        else:
            late+=1
        telemetry["graph_candidate"]=candidate
        telemetry["graph_gain_U"]=best["U"]-triple["U"]
        last,trace,more,more_late=call_tail(task,best,exact,start,deadline,proposals)
        telemetry["after_graph_U"]=last["U"]-best["U"]
        return last,full_history+trace,calls+more,late+more_late
    return tail


def block(output,source,case,cpu,smoke,warm):
    panel=panel_for(source)
    task,initial,check=panel.task(case,500)
    warm_s=0.
    if warm:
        begin=perf_counter()
        load_pinned_alns()
        with core.operation_scope(task):
            options=core.JitOptions(task)
            options(task,((2,),),1)
            core.local_split_value(options.nodes,options.distances,options.params,np.asarray([1,2],dtype=np.int32))
            for factory in (proposals,cycles):
                next(factory(task,initial,"tail_economic"),None)
            for arm in ARMS[1:]:
                SCREENED(task,initial,arm)
        warm_s=perf_counter()-begin
    seconds,alns_end,single_end,pair_end,last=(4.,2.,2.75,3.1,.3) if smoke else (60.,45.,56.,58.,.8)
    i=[(s,c) for s,c,_ in reference_jobs(False)].index((source,case))
    order=np.random.default_rng([72531,i]).permutation(ARMS).tolist()
    path=output/f"{source}_{case}"
    path.mkdir(parents=True,exist_ok=False)
    core.write(path/"plan.json",dict(case=case,source=source,cpu=cpu,seed=SEED,order=order,
                                    first=alns_end,single=single_end,pair=pair_end,span=last,warm_s=warm_s))
    for mode in order:
        telemetry={}
        with patch.object(actual_online,"tail",fitted_tail(mode,last,pair_end,telemetry)):
            record=run_arm(panel,(case,500,cpu),"alns45_bound_tail",initial,check["net_benefit_U"],
                           seconds,alns_end,single_end)
        record.update(mode=mode,source=source,graph_telemetry=telemetry)
        print(source,case,mode,record["U"],telemetry,flush=True)
        core.write(path/f"{mode}.json",record)
    core.write(path/"complete.json",dict(status="COMPLETE",endpoints=len(ARMS)))


def summary_for(jobs,output,smoke):
    rows=[]
    for source,case,cpu in jobs:
        path=output/f"{source}_{case}"
        if core.read(path/"complete.json")!=dict(status="COMPLETE",endpoints=len(ARMS)):
            raise ValueError("A required same-kernel matched block is incomplete")
        panel=panel_for(source)
        arms={mode:core.read(path/f"{mode}.json") for mode in ARMS}
        audits=0
        for mode,row in arms.items():
            identity=(row["source"],row["case"],row["N"],row["logical_cpus"],row["seed"],row["mode"],row["seconds"])
            if identity!=(source,case,500,[cpu],SEED,mode,4. if smoke else 60.):
                raise ValueError("The full actual experiment depends on different arm identities")
            audits+=3+actual_online.audit_record(panel,row)["accepted_states"]
        higher=arms["all_seams"]
        rows.append(dict(case=case,source=source,cpu=cpu,audits=audits,
            U={mode:r["U"] for mode,r in arms.items()},
            differences={mode:higher["U"]-arms[mode]["U"] for mode in ARMS[:-1]},
            handoff_U={mode:r["handoff"]["U"] for mode,r in arms.items()},
            handoff_difference={mode:higher["handoff"]["U"]-arms[mode]["handoff"]["U"] for mode in ARMS[:-1]},
            same_single={mode:higher["single_terminal"]["routes"]==arms[mode]["single_terminal"]["routes"] for mode in ARMS[:-1]},
            graph_telemetry={mode:r["graph_telemetry"] for mode,r in arms.items()},
            last_selected_s=max(r["selected_s"] for r in arms.values()),
            last_return_s=max(r["search_finished_s"] for r in arms.values()),
            late=sum(r["late_tail_calls"] for r in arms.values())))
    result={}
    for source in ("GH","XTW"):
        group=[r for r in rows if r["source"]==source]
        contrast={}
        for mode in ARMS[:-1]:
            ds=[r["differences"][mode] for r in group]
            contrast[mode]=dict(mean_U=fmean(ds),wins=sum(x>EPS for x in ds),ties=sum(abs(x)<=EPS for x in ds),
                                losses=sum(x<-EPS for x in ds))
        common={m:sum(r["same_single"][m] for r in group) for m in ARMS[:-1]}
        gains={a:dict(graph_s=fmean(r["graph_telemetry"][a]["graph_s"] for r in group),
                      graph_gain_U=fmean(r["graph_telemetry"][a]["graph_gain_U"] for r in group),
                      after_graph_U=fmean(r["graph_telemetry"][a]["after_graph_U"] for r in group),
                      timely=sum(bool((r["graph_telemetry"][a]["graph_candidate"] or {}).get("timely",False)) for r in group))
               for a in ARMS[1:]}
        result[source]=dict(mothers=len(group),contrasts=contrast,all_beat_both=sum(
            min(r["differences"].values())>EPS for r in group),
            handoff_differences={m:fmean(r["handoff_difference"][m] for r in group) for m in ARMS[:-1]},
            same_single=common,graph=gains,U={m:fmean(r["U"][m] for r in group) for m in ARMS})
    gate=(not smoke and all(min(x["mean_U"] for x in r["contrasts"].values())>EPS and r["all_beat_both"]>=2
                            for r in result.values()))
    return dict(status="PASS",smoke=smoke,gate=gate,endpoints=len(rows)*len(ARMS),
                audits=sum(r["audits"] for r in rows),sources=result,rows=rows,
                last_selected_s=max(r["last_selected_s"] for r in rows),last_return_s=max(r["last_return_s"] for r in rows),
                late=sum(r["late"] for r in rows))


def main(args):
    cpus=tuple(args.cpus)
    if len(set(cpus))!=len(cpus) or any(c not in SLOTS for c in cpus) or (args.smoke and cpus!=(7,)):
        raise ValueError("Choose distinct registered CPUs; the functional matrix uses only CPU7")
    jobs=schedule(args.smoke,cpus)
    active=[cpu for cpu in cpus if any(job[2]==cpu for job in jobs)]
    if args.lane is not None:
        if args.lane not in active:
            raise ValueError("Unregistered experiment lane")
        core.psutil.Process().cpu_affinity([args.lane])
        core.staged.SEED=core.SEED=SEED
        for i,(source,case,cpu) in enumerate(j for j in jobs if j[2]==args.lane):
            block(args.output,source,case,cpu,args.smoke,i==0)
        return
    load=core.psutil.cpu_percent(.7,percpu=True)
    memory=core.psutil.virtual_memory().available
    if memory<1500*2**20 or any(max(load[cpu],load[cpu-1])>=75 for cpu in active):
        raise RuntimeError("A registered execution core or its sibling is busy, or memory is unavailable")
    args.output.mkdir(parents=True,exist_ok=False)
    began=perf_counter()
    core.write(args.output/"plan.json",dict(jobs=jobs,cpus=cpus,arms=ARMS,pid=os.getpid(),seed=SEED,
                                            load=load,memory=memory,smoke=args.smoke))

    def launch(cpu):
        command=[sys.executable,"-B","-X","utf8",__file__,"--output",str(args.output),
                 "--lane",str(cpu),"--cpus",*map(str,cpus)]
        if args.smoke:
            command.append("--smoke")
        with (args.output/f"cpu{cpu}.log").open("x",encoding="utf-8") as log:
            code=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT).returncode
        (args.output/f"cpu{cpu}.exit").write_text(f"{code}\n",encoding="utf-8")
        if code:
            raise RuntimeError(f"Registered lane CPU{cpu} exited {code}")

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        list(pool.map(launch,active))
    result=summary_for(jobs,args.output,args.smoke)
    core.write(args.output/"summary.json",result)
    core.write(args.output/"complete.json",dict(status="COMPLETE",endpoints=result["endpoints"],wall_s=perf_counter()-began))
    print(result["gate"],result["sources"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--cpus",nargs="+",type=int,default=SLOTS)
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--lane",type=int)
    main(p.parse_args())
