"""Reconcile the preregistered cells and produce instance-matched paper tables."""
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
from random import Random
from statistics import fmean, median, stdev
import sys

HERE=Path(__file__).resolve().parent
PROTOCOL=HERE.parent
ROOT=PROTOCOL.parent
V2="MASKCO_V2"
CACHED="ALNS_cached"
PLUS="ALNS_plus"
FIELDS=("net_benefit_U","quality_loss_value_U","refrigeration_cost_U","transport_cost_U",
        "distance_km","equivalent_loss_cost_U","used_vehicles","minimum_quality")


def read(path):
    return list(csv.DictReader(path.open(encoding="utf-8-sig",newline="")))


def json_gz(path):
    with gzip.open(path,"rt",encoding="utf-8") as stream:
        return json.load(stream)


def dump(name,rows):
    if not rows:
        return
    where=PROTOCOL/"summary"
    where.mkdir(exist_ok=True)
    keys=list(dict.fromkeys(key for row in rows for key in row))
    with (where/f"{name}.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,keys)
        writer.writeheader()
        writer.writerows(rows)


def grouped(rows,key):
    out=defaultdict(list)
    for row in rows:
        out[key(row)].append(row)
    return out


def mean(values):
    values=[x for x in values if x is not None]
    return fmean(values) if values else None


def mid(values):
    values=[x for x in values if x is not None]
    return median(values) if values else None


def stats(values,strata=None):
    if not values:
        return dict(pairs=0,W=0,T=0,L=0,mean_delta_U=None,median_delta_U=None,sd_delta_U=None,
                    min_delta_U=None,max_delta_U=None,CI95_low_U=None,CI95_high_U=None)
    r=Random(75201)
    layers=grouped(zip(strata if strata else [0]*len(values),values),lambda pair:pair[0])
    layer_values=[[v for _,v in xs] for xs in layers.values()]
    boots=sorted(fmean(v for xs in layer_values for v in r.choices(xs,k=len(xs))) for _ in range(10000)) if len(values)>2 else []
    return dict(pairs=len(values),W=sum(x>.01 for x in values),T=sum(abs(x)<=.01 for x in values),
                L=sum(x<-.01 for x in values),mean_delta_U=fmean(values),median_delta_U=median(values),
                sd_delta_U=stdev(values) if len(values)>1 else None,min_delta_U=min(values),max_delta_U=max(values),
                CI95_low_U=boots[249] if boots else None,CI95_high_U=boots[9749] if boots else None)


def score(row):
    return (row.get("terminal") or {}).get("net_benefit_U")


def costs(rows):
    measures={f:[] for f in FIELDS}
    for sub in grouped(rows,lambda r:r["case"]).values():
        for f in measures:
            measures[f].append(mean((r.get("terminal") or {}).get(f) for r in sub))
    return {f:mean(xs) for f,xs in measures.items()}


def checks():
    registered=read(PROTOCOL/"运行登记.csv")
    entries={}
    if len(registered)!=2947:
        raise ValueError("Unexpected registration size")
    retained={}
    for index in HERE.glob("*_retained.json"):
        payload=json.loads(index.read_text(encoding="utf-8"))
        retained[index.name.split("_retained")[0]+f"_run{payload['attempt']:02}"]=set(payload["indices"])
    for p in [PROTOCOL/"p0_1_objective/run02",*sorted(HERE.glob("*_run[0-9][0-9]"))]:
        for path in sorted((p/"cells").glob("*.json.gz")):
            if p.name in retained and int(path.name.split(".")[0]) not in retained[p.name]:
                continue
            r=json_gz(path)
            key=r["cell_id"]
            if key in entries:
                raise ValueError(f"Repeated endpoint {key}")
            entries[key]=dict(r,receipt=path.relative_to(PROTOCOL).as_posix())
    old=json_gz(ROOT/"budget_validation_20261210/production60_receipts.json.gz")["endpoints"]
    state=[]
    expected={r["cell_id"] for r in registered}
    if len(expected)!=len(registered) or entries.keys()-expected:
        raise ValueError("Receipts disagree with registration")
    for cell in registered:
        key,role=cell["cell_id"],cell["role"]
        r=entries.get(key)
        if role=="SHARED":
            original=entries[cell["reference"]]
            r=dict(original,arm=cell["arm"],case_id=cell["case_id"],experiment=cell["experiment"],
                   scenario=cell["scenario"],cell_id=key,shared_full_endpoint=cell["reference"])
        if role=="HISTORICAL":
            index=int(cell["reference"].split("[")[-1][:-1])
            original=old[index]
            r=dict(original,terminal=original["terminal_score"],routes=original["terminal_routes"],
                   case_id=cell["case_id"],experiment=cell["experiment"],scenario=cell["scenario"],cell_id=key,
                   receipt=cell["reference"])
        state.append(dict(cell,verified_status=r["status"] if r else "PENDING",
                          physical_cpu=r["cpu"] if r else None,receipt=r["receipt"] if r else None))
        if not r:
            continue
        run_seed=int(cell["seed"]) if cell["seed"] else None
        if (r["case"],r["seed"],r["arm"],int(r.get("cap_s",r.get("budget_s"))))!=(
                cell["case_id"],run_seed,cell["arm"],int(cell["budget_s"])):
            raise ValueError(key)
        if r.get("terminal") and (not r["terminal"]["independently_audited"] or not r.get("routes")):
            raise ValueError(f"Missing strict verification for {key}")
        entries[key]=dict(r,experiment=cell["experiment"],role=role)
    dump("运行收据索引",state)
    return grouped(entries.values(),lambda r:r["experiment"]),state


def factor(rows):
    labels={r["case_id"]:r["source"] for r in read(PROTOCOL/"实例清单.csv")}
    detail=[]
    for (case,seed),bag in grouped(rows,lambda r:(r["case"],r["seed"])).items():
        cells={r["arm"]:r for r in bag}
        if set(cells)!={"R0S0","R0S1","R1S0","R1S1"}:
            continue
        x00,x01,x10,x11=(score(cells[key]) for key in ("R0S0","R0S1","R1S0","R1S1"))
        common={(r["cpu"],r["initial_U"],r["charged_construction_s"]) for r in bag}
        if len(common)!=1 or any(r.get("shared_full_endpoint")!=cells["R1S1"]["shared_full_endpoint"] for r in bag):
            raise ValueError(f"Factor common parent or execution core differs: {case}/{seed}")
        losses={k:r["terminal"]["equivalent_loss_cost_U"] for k,r in cells.items()}
        detail.append(dict(case=case,N=bag[0]["N"],seed=seed,R0S0=x00,R0S1=x01,R1S0=x10,R1S1=x11,
                           R=((x10-x00)+(x11-x01))/2,S=((x01-x00)+(x11-x10))/2,RS=x11-x10-x01+x00,
                           full_vs_original=x11-x00,full_vs_original_loss_improvement_pct=100*(x11-x00)/losses["R0S0"]))
    dump("P0-3_逐实例配对",detail)
    operators=[]
    for r in rows:
        gain=defaultdict(float)
        best_count=Counter()
        for previous,current in zip(r["history"],r["history"][1:]):
            origin=current["origin"]
            gain[origin]+=current["full_U"]-previous["full_U"]
            best_count[origin]+=1
        operators.append(dict(case=r["case"],N=r["N"],seed=r["seed"],arm=r["arm"],U=score(r),
                              granular_gain_U=gain["granular"],restart_gain_U=gain["regret_restart"],
                              granular_best_updates=best_count["granular"],
                              restart_best_updates=best_count["regret_restart"],**r["search"]))
    dump("P0-3_算子计数",operators)
    table=[]
    for n,sub in sorted(grouped(detail,lambda r:r["N"]).items()):
        units=grouped(sub,lambda r:r["case"])
        for term in ("R","S","RS","full_vs_original"):
            pct=[fmean(r["full_vs_original_loss_improvement_pct"] for r in unit) for unit in units.values()]
            table.append(dict(N=n,effect=term,**stats([fmean(r[term] for r in unit) for unit in units.values()],
                                                     [labels[k] for k in units]),
                              loss_improvement_pct=mean(pct) if term=="full_vs_original" else None))
    dump("P0-3_factorial",table)


def paired(rows,a,b):
    out=[]
    for (case,seed),bag in grouped(rows,lambda r:(r["case"],r["seed"])).items():
        s={r["arm"]:r for r in bag}
        x,y=s.get(a),s.get(b)
        if x and y and score(x) is not None and score(y) is not None:
            d=score(x)-score(y)
            loss=y["terminal"]["equivalent_loss_cost_U"]
            out.append(dict(case=case,seed=seed,a=a,b=b,delta_U=d,
                            loss_improvement_pct=100*d/loss if loss else None))
    return out


def case_stats(pairs):
    labels={r["case_id"]:r["source"] for r in read(PROTOCOL/"实例清单.csv")}
    units=grouped(pairs,lambda r:r["case"])
    return dict(stats([fmean(r["delta_U"] for r in bag) for bag in units.values()],
                      [labels.get(k,"same_source") for k in units]),
                loss_improvement_pct=mean(mean(r["loss_improvement_pct"] for r in bag) for bag in units.values()))


def sensitivity(rows):
    sys.path.insert(0,str(PROTOCOL/"p0_2_sensitivity"))
    from qualify_inputs import scenario_row,scenario_score,runtime

    _,_,task_type,_=runtime()
    source={r["case"]:r for r in json.loads((ROOT/"all_panels_20261210/panel.json").read_text(encoding="utf-8"))}
    detail=[]
    for case,items in grouped(rows,lambda r:r["case"]).items():
        base={(r["arm"],r["seed"]):r for r in items if r["scenario"]=="BASE"}
        for scenario,sub in grouped(items,lambda r:r["scenario"]).items():
            task=task_type(scenario_row(source[case],scenario))
            frozen=task_type(source[case])
            for r in sub:
                parent=base.get((r["arm"],r["seed"]))
                if not parent or not r.get("routes") or not parent.get("routes"):
                    continue
                routes=tuple(map(tuple,r["routes"]))
                x0=tuple(map(tuple,parent["routes"]))
                seen=scenario_score(task,routes,scenario)
                if abs(seen["net_benefit_U"]-score(r))>1e-6:
                    raise ValueError(f"Scenario replay mismatch {r['cell_id']}")
                reasons=sorted({str(t.reason) for route in x0 if not (t:=task.route(route)).feasible})
                original_reasons=sorted({str(t.reason) for route in routes if not (t:=frozen.route(route)).feasible})
                reverse=None if reasons else scenario_score(task,x0,scenario)
                forward=r.get("baseline_revalue")
                detail.append(dict(cell_id=r["cell_id"],case=case,N=r["N"],seed=r["seed"],arm=r["arm"],scenario=scenario,
                    U_scenario=score(r),U_baseline=score(parent),
                    U_scenario_base_route=reverse["net_benefit_U"] if reverse else None,
                    U_baseline_scenario_route=forward["net_benefit_U"] if forward else None,
                    replan_U=score(r)-reverse["net_benefit_U"] if reverse else None,
                    baseline_difference_U=forward["net_benefit_U"]-score(parent) if forward else None,
                    reverse_invalid=" / ".join(reasons),forward_invalid=" / ".join(original_reasons)))
    dump("P0-2_双向复算",detail)
    inverse=grouped(detail,lambda r:(r["N"],r["scenario"],r["arm"]))
    table=[]
    for (n,scenario),bag in sorted(grouped(rows,lambda r:(r["N"],r["scenario"])).items()):
        for arm,sub in sorted(grouped(bag,lambda r:r["arm"]).items()):
            change=inverse[n,scenario,arm]
            case_change=grouped(change,lambda r:r["case"])
            table.append(dict(N=n,scenario=scenario,arm=arm,feasible=sum(score(x) is not None for x in sub),
                              registered=len(sub),**costs(sub),
                              replan_U=mean(mean(x["replan_U"] for x in bag) for bag in case_change.values()),
                              baseline_difference_U=mean(mean(x["baseline_difference_U"] for x in bag) for bag in case_change.values()),
                              reverse_comparable=sum(x["replan_U"] is not None for x in change),
                              forward_comparable=sum(x["baseline_difference_U"] is not None for x in change),
                              **(case_stats(paired(bag,V2,CACHED)) if arm==V2 else {})))
    dump("P0-2_scenarios",table)


def seeds(rows):
    core=[r for r in rows if r["scenario"]=="CORE"]
    loss=[r for r in rows if r["scenario"]!="CORE"]
    membership={r["case_id"]:(r["source"],r["mother"]) for r in read(PROTOCOL/"实例清单.csv") if r["panel"]=="L11"}
    table=[]
    detail=[]
    for label,bag in [("CORE_HISTORICAL", [r for r in core if r["role"]=="HISTORICAL"]),
                      ("CORE_NEW",[r for r in core if r["role"]=="NEW"]),
                      ("CORE_ALL",core),("PRIOR_LOSS",loss)]:
        for n,sub in grouped(bag,lambda r:r["N"] if label!="PRIOR_LOSS" else "all").items():
            counts=Counter((r["arm"],score(r) is not None) for r in sub)
            for control in (CACHED,PLUS):
                delta=paired(sub,V2,control)
                summary=case_stats(delta)
                if label=="PRIOR_LOSS":
                    clusters=grouped(grouped(delta,lambda r:r["case"]).values(),lambda bag:membership[bag[0]["case"]])
                    clustered=stats([fmean(fmean(r["delta_U"] for r in bag) for bag in unit)
                                     for unit in clusters.values()],[source for source,_ in clusters])
                    summary.update({f"cluster_{k}":v for k,v in clustered.items()})
                table.append(dict(panel=label,N=n,comparator=control,**summary,
                    V2_feasible=counts[V2,True],V2_total=counts[V2,True]+counts[V2,False],
                    comparator_feasible=counts[control,True],comparator_total=counts[control,True]+counts[control,False],
                    run_pairs=len(delta),run_losses=sum(r["delta_U"]<-.01 for r in delta),
                    negative_delta_U=mean(r["delta_U"] for r in delta if r["delta_U"]<-.01)))
                detail.extend(dict(r,panel=label,N=n) for r in delta)
    dump("P0-4_seeds",table)
    dump("P0-4_逐种子配对",detail)
    diagnostic=[]
    for control in (CACHED,PLUS):
        for case,sub in grouped(loss,lambda r:r["case"]).items():
            pair=paired(sub,V2,control)
            values=[r["delta_U"] for r in pair]
            diagnostic.append(dict(case=case,group=sub[0]["group"],N=sub[0]["N"],comparator=control,pairs=len(values),
                V2_feasible=sum(r["arm"]==V2 and score(r) is not None for r in sub),
                comparator_feasible=sum(r["arm"]==control and score(r) is not None for r in sub),
                wins=sum(x>.01 for x in values),ties=sum(abs(x)<=.01 for x in values),losses=sum(x<-.01 for x in values),
                mean_delta_U=mean(values),mean_loss_U=mean(x for x in values if x<-.01),worst_delta_U=min(values,default=None)))
    dump("P0-4_已知负例诊断",diagnostic)


def exact(rows):
    output=[]
    for case,bag in grouped(rows,lambda r:r["case"]).items():
        proof=next((r for r in bag if r["arm"]=="PROOF"),None)
        if not proof:
            continue
        upper=proof.get("upper_U")
        lower=max((score(r) for r in bag if score(r) is not None),default=None)
        if upper is not None and lower is not None and lower>upper+1e-6:
            raise ValueError(f"Certified bound is below feasible value: {case}")
        for r in bag:
            utility=score(r)
            gap=max(0.,upper-utility) if upper is not None and utility is not None else None
            loss=r["nominal_U"]-upper if upper is not None else None
            output.append(dict(case=case,N=r["N"],arm=r["arm"],seed=r["seed"],U=utility,
                status=r["status"],proof_status=proof["status"],upper_U=upper,lower_U=lower,
                gap_upper_U=gap,optimal_hit=(gap<=.01 if gap is not None else False) if proof["status"]=="PROVED_OPTIMAL" else None,
                relative_loss_gap_pct=100*gap/loss if gap is not None and loss>0 and proof["status"]=="PROVED_OPTIMAL" else None,
                empirical_gap_U=lower-utility if lower is not None and utility is not None else None,
                wall_s=r.get("wall_s"),first_s=r.get("first_s"),K=r["K"]))
    dump("P1-1_certificates",output)
    summary=[]
    for n,sub in sorted(grouped(output,lambda r:r["N"]).items()):
        states=Counter(r["proof_status"] for r in sub if r["arm"]=="PROOF")
        for arm,bag in sorted(grouped([r for r in sub if r["arm"]!="PROOF"],lambda r:r["arm"]).items()):
            optimum=[r for r in bag if r["proof_status"]=="PROVED_OPTIMAL"]
            gaps=[r["gap_upper_U"] for r in optimum if r["gap_upper_U"] is not None]
            timeout=[r["gap_upper_U"] for r in bag if r["proof_status"]=="TIME_LIMIT_BOUNDED" and r["gap_upper_U"] is not None]
            summary.append(dict(N=n,arm=arm,proved_optimal=states["PROVED_OPTIMAL"],
                proved_infeasible=states["PROVED_INFEASIBLE"],time_limit_bounded=states["TIME_LIMIT_BOUNDED"],
                runs=len(bag),feasible=sum(r["U"] is not None for r in bag),
                optimal_hits=sum(r["optimal_hit"] is True for r in optimum),proven_runs=len(optimum),
                mean_gap_U=mean(gaps),worst_gap_U=max(gaps,default=None),
                relative_loss_gap_pct=mean(r["relative_loss_gap_pct"] for r in optimum),
                timeout_mean_upper_gap_U=mean(timeout),timeout_worst_upper_gap_U=max(timeout,default=None)))
    dump("P1-1_分规模证书",summary)


def pressure(rows):
    output=[]
    for (n,s),bag in sorted(grouped(rows,lambda r:(r["N"],r["scenario"])).items()):
        for arm,sub in sorted(grouped(bag,lambda r:r["arm"]).items()):
            exact_fail=sum(r["status"]=="PROVED_INFEASIBLE" for r in sub)
            output.append(dict(N=n,scenario=s,arm=arm,total=len(sub),proved_infeasible=exact_fail,
                admissible=len(sub)-exact_fail,feasible=sum(score(r) is not None for r in sub),
                first_median_s=mid(r.get("first_s") for r in sub),**costs(sub),
                **(case_stats(paired(bag,V2,CACHED)) if arm==V2 else {})))
    dump("P1-2_pressure",output)
    dump("P1-2_准入逐例",[{k:r.get(k) for k in ("case","N","scenario","seed","arm","status","admission")} for r in rows])


def deadline(rows):
    output=[]
    for r in rows:
        if r.get("last_s") and r["last_s"]>r["budget_s"]:
            raise ValueError(f"Late delivery used in {r['cell_id']}")
    for (n,g,b),sub in sorted(grouped(rows,lambda r:(r["N"],r["group"],r["budget_s"])).items()):
        for arm,bag in sorted(grouped(sub,lambda r:r["arm"]).items()):
            output.append(dict(N=n,source=g,budget_s=b,arm=arm,registered=len(bag),feasible=sum(score(r) is not None for r in bag),
                killed=sum(r["killed_at_deadline"] for r in bag),first_received_median_s=mid(r.get("first_s") for r in bag),
                peak_RSS_median_MiB=mid(r["peak_rss_bytes"]/2**20 for r in bag),**costs(bag),
                **(case_stats(paired(sub,V2,CACHED)) if arm==V2 else {})))
    dump("P1-3_deadline",output)
    delivery=[]
    for r in rows:
        events=r["events"]
        phase=next((e for e in events if e["kind"]=="model"),None)
        runtime=next((e for e in events if e["kind"]=="runtime_ready"),None)
        last=next((e for e in reversed(events) if "counters" in e),{})
        constructed=r.get("first_evaluated_s")
        verify=r.get("first_verified_s")
        delivery.append(dict(case=r["case"],N=r["N"],source=r["group"],arm=r["arm"],budget_s=r["budget_s"],U=score(r),
            first_received_s=r.get("first_s"),last_received_s=r.get("last_s"),
            startup_and_instance_read_s=runtime["at_s"] if runtime else None,
            first_model_s=phase["elapsed_s"] if phase else None,
            first_construction_and_pricing_s=constructed-phase["from_start_s"]-phase["elapsed_s"] if phase and constructed else None,
            first_evaluated_s=constructed,first_verified_s=verify,first_independent_s=verify-constructed if verify else None,
            search_to_last_delivery_s=r.get("search_to_last_delivery_s"),last_transmission_s=r.get("fanout_s"),
            exit_s=r["wall_s"],killed=r["killed_at_deadline"],offline_replay_s=r["offline_replay_s"],
            peak_RSS_MiB=r["peak_rss_bytes"]/2**20,counters_at_s=last.get("received_s"),
            counters_source=last.get("kind"),**last.get("counters",{})))
    dump("P1-3_逐次交付",delivery)


def main():
    data,state=checks()
    for name,fn in (("P0-2",sensitivity),("P0-3",factor),("P0-4",seeds),("P1-1",exact),("P1-2",pressure),("P1-3",deadline)):
        if data[name]:
            fn(data[name])
    outcomes=Counter((r["experiment"],r["verified_status"]) for r in state)
    dump("执行状态",[dict(experiment=k[0],status=k[1],count=v) for k,v in sorted(outcomes.items())])
    dump("P0-1_objectives",read(PROTOCOL/"p0_1_objective/run02_summary/分规模四臂.csv"))
    print(dict(outcomes))


if __name__=="__main__":
    main()
