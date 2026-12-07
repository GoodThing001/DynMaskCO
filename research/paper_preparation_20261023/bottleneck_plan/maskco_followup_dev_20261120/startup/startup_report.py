"""Separate first-prediction speed from first-request fleet quality."""
import csv
import json
from pathlib import Path
from statistics import mean,median
import sys

from service_trial import ARMS, CASES

HERE=Path(__file__).resolve().parent
PLAN=HERE.parents[1]
sys.path.insert(0,str(PLAN/"recent5_20261120"))
from recent_independent import independent_audit, original_model, read, replay


def report():
    result=read(HERE/"results/startup02/summary.json")
    r=result["records"]
    title={"original":"原加载","reuse":"复用编译缓存"}
    lines=["# 冻结 MASKCO 首次请求的编译复用","",
           "| 首次进程入口到两个热图 | 测量一（秒） | 测量二 | 测量三 | 中位墙钟秒 | 中位 CPU 秒 |",
           "|---|---:|---:|---:|---:|---:|"]
    for tag,label in title.items():
        rows=[r[f"{tag}{i}"] for i in (1,2,3)]
        t=[v["wall_s"] for v in rows]
        lines.append(f"| {label} | {t[0]:.2f} | {t[1]:.2f} | {t[2]:.2f} | {median(t):.2f} | {median(x['cpu_s'] for x in rows):.2f} |")
    lines+=["",f"预先构建缓存用时 {r['build']['wall_s']:.2f} 秒，写入 {result['compiled_files']} 个编译文件，共 {result['cache_bytes']/1024:.1f} KiB。复用后首次进程耗时中位数下降 {100*result['median_reductions']['wall_s']:.2f}%，CPU 下降 {100*result['median_reductions']['cpu_s']:.2f}%。训练例 r101 两个固定掩码在全部进程中的非对角边分最大绝对差 {result['maximum_error']:.3g}，每行前八名一致。","",
            "原科研服务器已在冻结训练例上完成预编译。在该服务器的相同 CPU 环境下，启动原求解入口前执行这四行即可复用缓存。",
            "","\u0060\u0060\u0060bash","export JAX_ENABLE_COMPILATION_CACHE=true",
            "export JAX_COMPILATION_CACHE_DIR=/home/hzeng/project/MASKCO-Main/_maskco_unified_external_20261120/startup02/compiled",
            "export JAX_PERSISTENT_CACHE_MIN_COMPILE_TIME_SECS=0","export JAX_PERSISTENT_CACHE_MIN_ENTRY_SIZE_BYTES=0","\u0060\u0060\u0060","",
            "独立进程仍要读取模型权重。复现用参数见[计时代码](startup_measure.py)和[计时及数值记录](results/startup02/summary.json)。"]
    folder=HERE/"results/service01"
    if (folder/"exit_code").exists() and (folder/"exit_code").read_text().strip()=="0":
        study=PLAN/"maskco_perishable_external_20261119"
        registry=read(study/"heldout_sources.json")
        long=[]
        for c in CASES:
            data=study/registry["derived_instances"][c]["file"]
            model,initial,initial_u=original_model(data,c)
            for seed in (65211,65212):
                cpus=set()
                for arm in ARMS:
                    row=read(folder/f"{c}_{seed}_{arm}.json")
                    method={"CACHED":"ORDER_SPLIT","ORIGINAL":"ORDER_SPLIT","LEAN_DISTANCE":"ORDER_SPLIT_D","ALNS":"ALNS"}[arm]
                    row["budget_s"]=60
                    replay(row,(c,seed),method,model,initial,initial_u)
                    if row["service"]!=arm:raise ValueError("Wrong loading profile")
                    cpus.update(row["cpu"])
                    point=row["first_request"]
                    u=None
                    if point is not None:
                        u=independent_audit(model,model.solution(point["routes"]),True)
                        if (abs(u-point["U"])>1e-6 or not 0<=point["wall_s"]<=60 or u>row["U"]+1e-6):
                            raise ValueError("Endpoint exceeds the first request cutoff")
                    long.append(dict(case=c,seed=seed,service=arm,entry_to_search_s=row["startup_sec"],
                                     U_after_60s_from_entry=u,U_after_60s_from_ready=row["U"]))
                if len(cpus)!=1:raise ValueError("Unpaired cores")
        with (folder/"paired_service.csv").open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(long[0]));w.writeheader();w.writerows(long)
        lines+=["","## 开发例的首次请求","",
                "三种既有来源各一例、每例两个种子，每块用同一物理核。对照均重新启动独立求解进程。","",
                "| 实现 | 首个 60 秒已交付可行车队 | 启动至在线搜索中位秒 | 缓存 MASKCO 减对照的 6 块平均 U |",
                "|---|---:|---:|---:|"]
        cached={(x["case"],x["seed"]):x["U_after_60s_from_entry"] for x in long if x["service"]=="CACHED"}
        for a in ARMS:
            rows=[x for x in long if x["service"]==a]
            values=[x for x in rows if x["U_after_60s_from_entry"] is not None]
            da=[cached[x["case"],x["seed"]]-x["U_after_60s_from_entry"] for x in values if cached[x["case"],x["seed"]] is not None]
            label={"CACHED":"缓存 MASKCO","ORIGINAL":"原加载 MASKCO","LEAN_DISTANCE":"免权重加载的同规则距离","ALNS":"ALNS"}[a]
            shown=f"{mean(da):+,.2f}" if len(da)==6 else "未完整配对"
            lines.append(f"| {label} | {len(values)}/6 | {median(x['entry_to_search_s'] for x in rows):.2f} | {shown} |")
        lines+=["","统一 60 秒搜索过程中记录每个获准解的实际接受时间，截取首个 60 秒已可交付的车队。原加载用时过长时仍保留该块，并记为未及时交付。",
                "","[首次请求逐例数据](results/service01/paired_service.csv) · [配对方案](首次请求复核.md)"]
    (HERE/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


if __name__=="__main__":report()
