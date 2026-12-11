"""Check each full fragment graph and compare bounds with the registered 100-customer fleets."""
import gzip
import json
import numpy as np
import pandas as pd
from fragments import HERE, UNIT, fragments
from capacity import min_routes


def main():
    directory=HERE/"fragments"
    records=[]
    for panel in ("fresh","field"):
        stats=pd.read_csv(directory/f"{panel}.csv").set_index("case")
        old=pd.read_csv(HERE/f"{panel}_gaps.csv").set_index("case")
        for row in json.loads((HERE.parent/panel/"panel.json").read_text()):
            if row["N"]!=100:
                continue
            case=row["case"]
            with gzip.open(directory/f"{panel}_{case}.json.gz","rt") as f:
                cert=json.load(f)
            p,i,j,cost=fragments(row)
            a,b=np.asarray(cert["alpha"],np.int64),np.asarray(cert["beta"],np.int64)
            adjustments=np.zeros((101,101),np.int64)
            allowance=0
            demands=np.array(row["nodes"])[1:,3]
            for cut in cert["cuts"]:
                ids=np.array(cut["customers"])
                price=cut["price"]
                if not (min(ids)>=1 and max(ids)<=100 and len(set(ids))==len(ids) and price>=0):
                    raise ValueError(f"Invalid fragment capacity cut for {case}")
                allowance+=price*(len(ids)-min_routes(ids-1,demands,row["config"]["routing"]["capacity_kg"]))
                adjustments[np.ix_(ids,ids)]+=price
            if (cert["unit"]!=UNIT or cert["case"]!=case or a[0]!=0 or b[0]!=0 or
                np.any(a[i]+a[j]+b[p]-b[j]>cost+adjustments[p,i]+adjustments[i,j])):
                raise ValueError(f"Infeasible route-fragment dual for {case}")
            x=old.loc[case]
            raw=x.nominal_U-(int(a.sum())-allowance)/UNIT
            upper=min(x.benefit_upper_U,raw)
            if abs(raw-stats.loc[case,"upper_U"])>1.e-6 or upper<x.primary_U-1.e-6:
                raise ValueError(f"Inconsistent objective bound for {case}")
            records.append(dict(panel=panel,case=case,mother=row["mother"],primary_U=x.primary_U,
                old_upper_U=x.benefit_upper_U,fragment_upper_U=raw,benefit_upper_U=upper,
                tightening_U=x.benefit_upper_U-upper,old_loss_gap_pct=x.loss_gap_pct,
                loss_gap_pct=100*(upper-x.primary_U)/(x.nominal_U-x.primary_U),
                fragment_count=len(cost),wall_s=stats.loc[case,"wall_s"]))
    a=pd.DataFrame(records)
    a.to_csv(directory/"gap100.csv",index=False)
    lines=["# 百客净效益上界","",
           "把每条实际路线从仓库出发按相邻两次交付分段。每段同时计入两段行驶、服务、不可避免的等待和两位客户的最低货龄。段与段在同一客户接续。最后一段可以再服务一客或直接回仓。流量松弛允许实际配送不会使用的接续，因而给出全体合法车队的净效益上界。","",
           "| 来源 | 母例 | 原上界差距占损失成本 | 两种界取紧后 | 平均收紧 U | 上界收紧的母例 |",
           "|---|---:|---:|---:|---:|---:|"]
    for key,g in a.groupby("panel"):
        lines.append(f"| {'XLTW' if key=='fresh' else 'Routific'} | {len(g)} | {g.old_loss_gap_pct.mean():.2f}% | "
                     f"{g.loss_gap_pct.mean():.2f}% | {g.tightening_U.mean():,.2f} | {(g.tightening_U>.01).sum()}/{len(g)} |")
    lines+=["","上表用本轮 60 秒配方两种子的平均效益描述技术上最多还可能改进多少。每个实例同时保留原有指派／容量割上界和新的分段上界中较小者。","",
            "对每个被访问客户给一个覆盖价格，对每个接续点给一个流量价格，仓库价格为零。每个二客段上，两项覆盖价格加起点流量价格减终点流量价格，不得超过该段成本下界。单客加回仓段只含一项覆盖价格，直接回仓段只含起点的流量价格。在一支完整车队上求和时，接续价格全部抵消，每名客户的覆盖价格恰计一次。因此覆盖价格之和是任意合法车队损失成本的下界。总货值减此值即表中的分段净效益上界。","",
            "另对任一入选客户集内部的连接加收非负价格，从上述总覆盖价格中减去该集合允许的最大内部连接数乘以此价格。实际车队的内部连接数由容量割限制，此处理保留下界。",
            "服务后最低货龄从仓库到段起点的最短时间开始累加，同时使用时窗限制能达到的最晚离仓时间。等待、服务和回仓计入制冷。每段成本向下取整为百万分之一 U。对偶价格取整数，在每例全部保留段上逐条验证不等式，包括列生成过程中没有加入线性规划的段。八个开放母例取原始前七客，全部可行有序路线穷举后的精确分割均不超过上界。","",
            "[逐母例界与效益](gap100.csv) · [七客精确比较](tiny.csv) · [二客分段与整数证书](../fragments.py) · [独立校验入口](../fragments_report.py) · [指派与容量割](../BOUND.md)"]
    (directory/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(a.groupby("panel")[["old_loss_gap_pct","loss_gap_pct","tightening_U"]].mean())


if __name__=="__main__":
    main()
