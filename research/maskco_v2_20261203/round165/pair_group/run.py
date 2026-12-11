"""Compare strictly priced pair affinities with equal-size spatial restart groups."""
import argparse
import gzip
import json
from pathlib import Path
from random import Random
import sys
from time import perf_counter
from unittest.mock import patch
import pandas as pd

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import solve as portable
from native_size import specialize
import trial


class Choice:
    def __init__(self,mode):
        self.mode=mode
        self.cache={}
        self.prices=self.choices=0
        self.spent=0.

    def __call__(self,task,rng,near):
        tick=perf_counter()
        a=int(rng.integers(1,len(near)))
        self.choices+=1
        if a not in self.cache:
            neighbours=[int(b) for b in near[a] if b not in (0,a)][:48]
            if self.mode=="economic18":
                affinity=[]
                one=task.route((a,)).net_benefit
                for b in neighbours:
                    viable=[v.net_benefit for v in (task.route((a,b)),task.route((b,a))) if v.feasible]
                    self.prices+=2
                    separate=one+task.route((b,)).net_benefit
                    affinity.append(max(0., max(viable)-separate) if viable else 0.)
                neighbours=[b for _,b in sorted(zip(affinity,neighbours),key=lambda entry:-entry[0])]
            self.cache[a]=[a,*neighbours[:17]]
        self.spent+=perf_counter()-tick
        return self.cache[a]


def work(confirm):
    panel=HERE.parent/"fresh/panel.json" if confirm else HERE.parents[1]/"external_scale01/panel.json"
    seeds=(74123,74124) if confirm else (74121,74122)
    return [(r,s) for s in seeds for r in json.loads(panel.read_text()) if r["N"]==500]


def run(confirm,cpu):
    out=HERE/("confirm01" if confirm else "open01")
    out.mkdir(exist_ok=True)
    op=portable.kernel(portable.prepare(500,None),True)
    old='            anchor = int(rng.integers(1, n + 1))\n            ids = [anchor, *map(int, peers[anchor, :int(rng.integers(3, 10))])]'
    new='            ids = choose(task, rng, near)'
    with portable.on_cpu(cpu):
        trial.sized_evaluator(500)
        trial.nearest_constructor(500)
        for i,(row,seed) in enumerate(work(confirm)):
            for arm in Random(74120+i).sample(["spatial18","economic18"],2):
                target=out/f"{row['case']}_{seed}_{arm}.json.gz"
                if target.exists():
                    continue
                choice=Choice(arm)
                routine=specialize(trial.improve,[(old,new)],dict(trial.improve.__globals__,choose=choice))
                with patch.object(trial,"improve",routine):
                    result=trial.solve({k:row[k] for k in trial.RAW_FIELDS},"economic",seed,60,op,None)
                result.update(arm=arm,group_calls=choice.choices,group_s=choice.spent,
                              unique_anchors=len(choice.cache),pair_route_requests=choice.prices)
                trial.write_result(target,result)
                print(target.name,round(result["terminal_U"],2),flush=True)
    summarize(confirm)


def summarize(confirm):
    out=HERE/("confirm01" if confirm else "open01")
    records=[]
    maximum=0.
    states=0
    for row,seed in work(confirm):
        task=trial.ProjectionTask(row)
        for arm in ("spatial18","economic18"):
            with gzip.open(out/f"{row['case']}_{seed}_{arm}.json.gz","rt") as stream:
                d=json.load(stream)
            prev=-float("inf")
            t=0.
            for event in d["history"]:
                v=task.evaluate(event["routes"],audit=True)["net_benefit_U"]
                error=abs(v-event["U"])
                maximum=max(error,maximum)
                if not t<=event["elapsed_s"]<=60 or error>1e-6 or v<=prev:
                    raise ValueError("Invalid strictly feasible incumbent trajectory")
                states+=1
                t,prev=event["elapsed_s"],v
            records.append(dict(source=row["source"],mother=row["mother"],seed=seed,arm=arm,core=d["core"][0],
                                U0=d["history"][0]["U"],U45=d["snapshots"]["45"],U60=d["terminal_U"],group_s=d["group_s"],
                                group_calls=d["group_calls"],anchors=d["unique_anchors"],pair_prices=d["pair_route_requests"]))
    a=pd.DataFrame(records)
    for _,group in a.groupby(["mother","seed"]):
        if group.U0.nunique()!=1 or group.core.nunique()!=1:
            raise ValueError("Mismatched initial fleet or CPU")
    a.to_csv(out/"endpoints.csv",index=False)
    p=a.groupby(["source","mother","arm"]).U60.mean().unstack()
    diff=p.economic18-p.spatial18
    diff.rename("gain_U").to_csv(out/"mothers.csv")
    means=diff.groupby("source").mean()
    wins=int((diff>.01).sum())
    gate=bool(min(means)>0 and wins>=6)
    stat=dict(strata=means.to_dict(),gain_U=means.mean(),wins=wins,ties=int((diff.abs()<=.01).sum()),gate=gate,
              endpoints=len(a),accepted_states=states,max_error_U=maximum)
    (out/"audit.json").write_text(json.dumps(stat,indent=2),encoding="utf-8")
    eco=a[a.arm=="economic18"]
    sources="、".join(f"{s} {v:+,.2f} U" for s,v in means.items())
    lines=["# 两客经济节省与纯空间重启","",
           f"固定 60 秒、每次同样选十八客，以严格两客合并净节省代替纯空间排序，500 客母例的平均终值提高量为 {means.mean():+,.2f} U，"
           f"其中{sources}，共 {wins} 胜、{stat['ties']} 平、{len(diff)-wins-stat['ties']} 负。","",
           f"每个经济臂平均计算 {eco.pair_prices.mean():,.0f} 次有向双客路线，平均选组累计耗时 {eco.group_s.mean():.2f} 秒。"
           f"全部 {len(a)} 个端点独立复算 {states:,} 个接受状态，最大净效益差 {maximum:.3g} U。"
           +("开发数据达到预登记复验条件。" if gate and not confirm else "开发数据未达到预登记复验条件。" if not confirm else ""),
           "",f"[预登记](PROTOCOL.md) · [成对端点]({out.name}/endpoints.csv) · [母例差额]({out.name}/mothers.csv)"]
    (HERE/("CONFIRMATION.md" if confirm else "RESULTS.md")).write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(stat,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--confirm",action="store_true")
    parser.add_argument("--cpu",type=int)
    args=parser.parse_args()
    run(args.confirm,args.cpu)
