"""Test both controls for a learned first start on the 30 new 100-customer projections."""
import json
from pathlib import Path
import sys
import pandas as pd
from scipy.stats import binomtest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"fresh"))
import report


def main():
    name="heat100_01"
    report.main(name)
    folder=HERE/name
    audit=json.loads((folder/"audit.json").read_text())
    a=pd.read_csv(folder/"endpoints.csv")
    effects=pd.read_csv(folder/"effects.csv")
    if len(a)!=180 or a.mother.nunique()!=30 or len(set(a.seed))!=2:
        raise ValueError("Incomplete confirmatory heatmap design")
    mothers=a.groupby(["source","mother","arm"]).U60.mean().unstack()
    per_seed=a.pivot(index=["source","mother","seed"],columns="arm",values="U60")
    strata=sorted(a.source.unique())
    values=[]
    labels={"reuse":"无热图","permuted_heat":"打乱热图"}
    passed=True
    lines=["# 百客首次构造的真实、打乱与无热图确认","",
           "每个母例使用两颗新种子，三臂共用 30 秒经济构造与搜索、30 秒独立最近邻开局的时间安排。仅第一次构造的短名单来源变化。入组的三十个原始母例与触发本次确认的八个母例完全不同。","",
           "| 真实热图减对照 | 初解 ΔU | 45 秒 ΔU | 60 秒 ΔU [95% 描述区间] | 母例胜/平/负 | 单侧符号检验 p |",
           "|---|---:|---:|---:|---:|---:|"]
    for ref in labels:
        x=effects[(effects.left=="heatmap_start/fixed")&(effects.right==ref+"/fixed")].set_index("metric")
        mean=x.loc["U60"]
        delta=mothers.heatmap_start-mothers[ref]
        non_ties=int((delta.abs()>.01).sum())
        wins=int((delta>.01).sum())
        p=binomtest(wins,non_ties,.5,alternative="greater").pvalue if non_ties else 1.
        seeds=(per_seed.heatmap_start-per_seed[ref]).unstack("seed")
        values.append(dict(reference=ref,initial_U=x.loc["start_U","mean"],U45=x.loc["U45","mean"],
                           U60=mean["mean"],lo=mean.lo,hi=mean.hi,wins=wins,ties=30-non_ties,losses=non_ties-wins,
                           one_sided_p=p,opposite_seed_directions=int((((seeds.iloc[:,0]>.01)&(seeds.iloc[:,1]<-.01))|
                                                                      ((seeds.iloc[:,0]<-.01)&(seeds.iloc[:,1]>.01))).sum()),
                           **{s:mean[s] for s in strata}))
        passed=passed and p<=.05 and mean.lo>0 and min(mean[s] for s in strata)>0
        lines.append(f"| {labels[ref]} | {x.loc['start_U','mean']:+,.2f} | {x.loc['U45','mean']:+,.2f} | "
                     f"{mean['mean']:+,.2f} [{mean.lo:+,.2f}, {mean.hi:+,.2f}] | {wins}/{30-non_ties}/{non_ties-wins} | {p:.4g} |")
    b=pd.DataFrame(values)
    b.to_csv(folder/"learning_tests.csv",index=False)
    mothers.to_csv(folder/"by_mother.csv")
    joint=float(b.one_sided_p.max())
    decision=dict(learning_gate=bool(passed),joint_p=joint,independent_mothers=len(mothers),endpoints=len(a))
    (folder/"decision.json").write_text(json.dumps(decision,indent=2),encoding="utf-8")
    lines+=["",f"两种对照联合检验 p={joint:.4g}。"+("真实热图达到预登记的百客学习贡献条件。" if passed else "真实热图未达到预登记的百客学习贡献条件。"),"",
            "| 真实热图减对照 | 原母例 3000–4999 | 5000–6999 | 7000–10001 | 两种子方向相反的母例数 |",
            "|---|---:|---:|---:|---:|"]
    for r in values:
        lines.append(f"| {labels[r['reference']]} | "+" | ".join(f"{r[s]:+,.2f}" for s in strata)+
                     f" | {r['opposite_seed_directions']}/30 |")
    lines+=["",f"独立评价器复算 {audit['counts']['accepted']:,} 个全局接受车队、"
            f"{audit['counts'].get('restart',0):,} 个第二段接受车队，最大净效益差 {audit['max_error_U']:.3g} U。"
            "结果使用同一 XLTW 家族，适用范围是百客首次构造。","",
            "[预登记](PROTOCOL.md) · [逐母例终值](heat100_01/by_mother.csv) · [完整学习对照](heat100_01/learning_tests.csv) · [原始车队](heat100_01/)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(b.to_string(index=False))
    print(decision)


if __name__=="__main__":
    main()
