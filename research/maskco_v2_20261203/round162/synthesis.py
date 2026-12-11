"""Summarize seed replication, baseline gaps and the model-only contrasts."""
from pathlib import Path
import csv
from statistics import fmean
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def rows(round):
    with (ROOT/round/"endpoints.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def average(data,arm,column,source=None):
    key=column
    if column=="U60" and "U60" not in data[0]:
        key="U"
    return fmean(float(r[key]) for r in data if r["arm"]==arm and (source is None or r["source"]==source))

def main():
    all_rows={round:rows(round) for round in ("round158","round159","round160","round161","round162")}
    scenarios=[("原生 52 秒后接 MASKCO 邻域","round159","learned52","distance52"),
               ("缓存加 MASKCO 关联破坏","round160","learned","cached"),
               ("缓存接距离加 MASKCO","round161","augment","distance"),
               ("缓存加 MASKCO 关联破坏（新种子）","round162","learned","cached"),
               ("缓存接距离加 MASKCO（新种子）","round162","augment","distance")]
    lines=["# 千客 V2 的迭代结果","","GH 和 XLTW 各四个已有千客开发母例。主预算为同一区组内的单物理核 60 秒。"
           "纳入四轮已复算的开发对照，共 272 个完整端点。原 500 客锁版及确认数据保留原状态。",
           "","| 候选 | 45 秒相对同期增强 ALNS ΔU | 60 秒相对同期增强 ALNS ΔU | 60 秒相对同批纯经济 ΔU |",
           "|---|---:|---:|---:|"]
    for name,round,arm,ref in scenarios:
        d=all_rows[round]
        prev=average(d,arm,"U45")-average(d,"alns","U45")
        terminal=average(d,arm,"U60")-average(d,"alns","U60")
        ablation=average(d,arm,"U60")-average(d,ref,"U60")
        lines.append(f"| [{name}](../{round}/RESULTS.md) | {prev:+,.2f} | {terminal:+,.2f} | {ablation:+,.2f} |")
    lines+=["","## 两批合看时的模型增量","",
            "| 学习模块 | 四种子平均 ΔU | 胜出母例 | GH / XLTW ΔU | 95% 描述区间 |",
            "|---|---:|---:|---:|---:|"]
    for name,prior,model,ref in (("关联破坏","round160","learned","cached"),
                                 ("后段补充邻域","round161","augment","distance")):
        data=all_rows[prior]+all_rows["round162"]
        ds=[]
        for source in ("GH","XLTW"):
            cases=sorted({r["case"] for r in data if r["source"]==source})
            vals=[]
            for case in cases:
                ar=[r for r in data if r["case"]==case]
                vals.append(average(ar,model,"U60")-average(ar,ref,"U60"))
            ds.append(vals)
        rng=np.random.default_rng(73606)
        draw=np.mean([rng.choice(a,(10000,len(a)),replace=True).mean(axis=1) for a in ds],axis=0)
        lo,hi=np.percentile(draw,[2.5,97.5])
        means=list(map(fmean,ds))
        lines.append(f"| {name} | {fmean(means):+,.2f} | {sum(v>1e-6 for d in ds for v in d)}/8 | "
                     f"{means[0]:+,.2f} / {means[1]:+,.2f} | [{lo:+,.2f}, {hi:+,.2f}] |")
    lines+=["","## 原千客 V1 与 V2 的历史参照","",
            "以下差额用同一批母例和种子 73101、73102 的已归档端点求得。V1 和 V2 取 round158，"
            "新候选各自在相应的开发批次运行，差额用于说明进度。",
            "","| 候选 | 45 秒比 V1 | 45 秒比旧 V2 | 60 秒比 V1 | 60 秒比旧 V2 |",
            "|---|---:|---:|---:|---:|"]
    old=all_rows["round158"]
    for name,round,arm,_ in scenarios[:3]:
        d=all_rows[round]
        values=[average(d,arm,t)-average(old,ref,t) for t in ("U45","U60") for ref in ("v1","current")]
        lines.append("| "+name+" | "+" | ".join(f"{x:+,.2f}" for x in values)+" |")
    lines+=["","## 开发判断","",
            "两种含模型的组合均在两对种子下于全部八个母例超过同期增强 ALNS。"
            "优先保留 52 秒后段补充邻域作为千客候选。两批次同切点消融分别为正，四种子平均模型增量为 57.49 U，"
            "主要来自 GH。关联破坏保留为备选，GH 的增量更大，XLTW 则连续两批呈负。"
            "完整方法的优势包含严格重插加速与收尾搜索，独立测试前按开发证据使用。","","文献依据集中在 [千客迭代文献](../round159/LITERATURE.md)。",
            "关联破坏的开发运行中曾出现仓点混入候选的问题。结果使用过滤后的学习臂，首次运行中已正常完成的纯经济端点用于其预先安排的对照。"]
    (HERE/"SUMMARY.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print("\n".join(lines))

if __name__=="__main__":
    main()
