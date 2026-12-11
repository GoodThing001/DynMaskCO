"""Compare the registered stopping policy to 180 seconds on each field and benchmark case."""
import json
from pathlib import Path
import pandas as pd

HERE=Path(__file__).resolve().parent


def main():
    methods=json.loads((HERE/"fresh/methods.json").read_text())
    rows=[]
    for label,folder in (("XLTW",HERE/"fresh/adaptive01"),("Routific",HERE/"field/fieldadaptive01")):
        a=pd.read_csv(folder/"endpoints.csv")
        e=pd.read_csv(folder/"effects.csv")
        for n,g in a.groupby("N"):
            primary=methods[str(n)]["anytime"]
            for arm in (primary,"reuse","cached_ALNS"):
                group=g[g.arm==arm].set_index(["case","kind"]).sort_index()
                ad=group.xs("adaptive",level="kind")
                fixed=group.xs("long",level="kind")
                if not ad.index.equals(fixed.index) or len(ad)!=len(set(ad.mother)):
                    raise ValueError("Unpaired time policies")
                ext=0.
                ci=[0.,0.]
                if arm!="cached_ALNS":
                    z=e[(e.N==n)&(e.metric=="end_U")&(e.left==arm+"/adaptive")&(e.right=="cached_ALNS/adaptive")].iloc[0]
                    ext,ci=z["mean"],[z.lo,z.hi]
                gain=ad.end_U-fixed.end_U
                wall=fixed.wall_s-ad.wall_s
                rows.append(dict(panel=label,N=n,arm=arm,objects=len(ad),below_180=(ad.stop_s<180).sum(),
                                 adaptive_median_stop_s=ad.stop_s.median(),adaptive_median_wall_s=ad.wall_s.median(),
                                 fixed_median_wall_s=fixed.wall_s.median(),median_seconds_saved=wall.median(),
                                 mean_utility_vs_fixed180=gain.mean(),paired_pct_time_saved=(100*wall/fixed.wall_s).median(),
                                 vs_cached_adaptive_U=ext,lo=ci[0],hi=ci[1],
                                 mean_gain_after_60s=(ad.end_U-ad.U60).mean()))
    frame=pd.DataFrame(rows)
    frame.to_csv(HERE/"adaptive_summary.csv",index=False)
    lines=["# 中大规模自适应停机","",
           "每个母例用同一种子分别从原始输入运行两次，固定 180 秒与共同停滞规则共享一颗物理核。下表的节时为逐母例返回时间之差的中位数，效益差为自适应终值减去自身固定 180 秒终值。60 秒主比较另行实跑。","",
           "| 面板 | 客数 | 配方 | 提前停止/母例数 | 返回时间中位数 s | 配对节时中位数 s | 对自身固定180秒 ΔU | 同规则对缓存 ALNS ΔU |",
           "|---|---:|---|---:|---:|---:|---:|---:|"]
    names={"reuse":"复用＋原重启","reuse_spatial18":"复用＋空间十八客","cached_ALNS":"缓存 ALNS"}
    for r in frame.itertuples(index=False):
        vs=f"{r.vs_cached_adaptive_U:+,.2f}" if r.arm!="cached_ALNS" else "—"
        lines.append(f"| {r.panel} | {r.N} | {names.get(r.arm,r.arm)} | {r.below_180}/{r.objects} | "
                     f"{r.adaptive_median_wall_s:.2f} | {r.median_seconds_saved:.2f} | {r.mean_utility_vs_fixed180:+,.2f} | {vs} |")
    lines+=["","在两次独立计时运行中，操作系统负载及截止点附近的搜索路径会使固定和自适应轨迹有所差异。每个登记窗口与停机原因均已用同次运行的接受轨迹复核。停滞表示近期收益较小，绝对解质量由独立上界报告。","",
            "收敛图取每个母例三种方法固定 180 秒车队中的最高净效益为共同参照，每个时点的差额除以客户数。各图从全部方法均已取得初解的第一个五秒刻度开始；虚线标出另一次自适应运行的 V2 停机中位数。图中参照为实际观察到的车队。","",
            "[收敛图](convergence.pdf) · [逐母例轨迹差额](convergence_by_mother.csv) · [XLTW 逐端点](fresh/adaptive01/endpoints.csv) · [运营实例逐端点](field/fieldadaptive01/endpoints.csv) · [汇总](adaptive_summary.csv)"]
    (HERE/"自适应结果.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
