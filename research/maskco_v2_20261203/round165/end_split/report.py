"""Evaluate the terminal economic split on operating and benchmark instances."""
import gzip
import json
from pathlib import Path
import numpy as np
import pandas as pd
from finish import solve

HERE=Path(__file__).resolve().parent


def main():
    folder=HERE.parent
    panel={row["case"]:row for filename in (folder/"field/panel.json",folder/"fresh/panel.json",folder/"heat100/panel.json")
           for row in json.loads(filename.read_text()) if row["N"]==100}
    rows=[]
    for mode in ("gate","live","held_replay"):
        with gzip.open(HERE/f"{mode}_fleets.json.gz","rt") as f:
            cases=json.load(f)
        if len(cases)!={"gate":4,"live":12,"held_replay":60}[mode]:
            raise ValueError(f"Incomplete experimental setup: {mode}")
        for x in cases:
            task=solve.trial.ProjectionTask(panel[x["case"]])
            score=task.evaluate(tuple(tuple(r) for r in x["routes"]),audit=True)
            if abs(score["net_benefit_U"]-x["U"])>1.e-6:
                raise ValueError("Stored terminal partition failed independent strict replay")
            if mode=="live":
                with gzip.open(HERE/"live"/f"{x['case']}_{x['seed']}.json.gz","rt") as f:
                    a=json.load(f)
                if a["history"][-1]["elapsed_s"]>60 or a["terminal_U"]!=x["U"] or a["core"]!=[6]:
                    raise ValueError("Timing or affinity differs from the paired 60-second trial")
                h=a["history"]
                x["within_run_split_U"]=h[-1]["U"]-h[-2]["U"] if h[-1]["origin"]=="order_split" else 0.
            rows.append({k:v for k,v in x.items() if k!="routes"}|dict(design=mode,source=task.row["source"]))
    a=pd.DataFrame(rows)
    a.to_csv(HERE/"paired.csv",index=False)
    lines=["# 百客末段经济分车","",
           "以第 59 秒已得的最高净效益车队为输入，固定全部客户的访问次序，用严格动态规划重新选择分车点。"
           "每次完整运行仍从经济和最近邻两个独立构造出发，前后两段的搜索和终点分割共同计入 60 秒。","",
           "| 设计 | 来源 | 母例 | 相对原 60 秒 V2 ΔU | 母例胜/平/负 | 相对 OR-Tools ΔU |",
           "|---|---|---:|---:|---:|---:|"]
    results=[]
    for (design,source),g in a.groupby(["design","panel"],sort=False):
        mother=g.groupby("mother").delta.mean()
        wins,ties,losses=int((mother>.01).sum()),int((mother.abs()<=.01).sum()),int((mother<-.01).sum())
        external=g.vs_or_U.mean()
        results.append(dict(design=design,panel=source,mothers=len(mother),mean_U=mother.mean(),wins=wins,ties=ties,
                            losses=losses,vs_OR_U=external))
        label={"gate":"同父解开发回放","live":"完整独立实跑","held_replay":"两种子同父解回放"}[design]
        ref=f"{external:+,.2f}" if np.isfinite(external) else "—"
        lines.append(f"| {label} | {'Routific' if source=='field' else 'XLTW'} | {len(mother)} | {mother.mean():+,.2f} | "
                     f"{wins}/{ties}/{losses} | {ref} |")
    pd.DataFrame(results).to_csv(HERE/"effects.csv",index=False)
    live=a[a.design=="live"]
    operating=live[live.panel=="field"]
    held=a[a.design=="held_replay"]
    lines+=["",f"开发的四个运营母例来自同一提供商。实跑中另八个 XLTW 母例未用于提出本次修改。"
            f"在同一次实跑的 59 秒车队上，单独重新分车带来的平均净增益为 Routific {operating.within_run_split_U.mean():+,.2f} U、"
            f"XLTW {live[live.panel=='fresh'].within_run_split_U.mean():+,.2f} U。"
            f"四个运营终点中 {int(operating.within_source_K.sum())}/4 符合来源公布的车数。","",
            f"三十个额外 XLTW 母例重用已登记无热图臂的前 59 秒轨迹，在本机分别计时分割与复算。"
            f"六十次分割的中位时长为 {held.paid_s.median()*1000:.2f} 毫秒。"
            "完整实跑与这种使用既有父解的回放独立列示。该增量来自固定客户顺序的经济分车，不涉及学习权重改动。","",
            "[预登记](PROTOCOL.md) · [求解器与回放](finish.py) · [逐车队结果](paired.csv) · [完整运行轨迹](live/)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(pd.DataFrame(results).to_string(index=False))


if __name__=="__main__":
    main()
