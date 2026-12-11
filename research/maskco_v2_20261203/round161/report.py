"""Report the cached search portfolio and its strictly paired mechanism comparisons."""
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round159"))
from report import collect, table

def main():
    arms=dict(alns="增强 ALNS",cached="全程缓存重插",distance="缓存接距离邻域",augment="缓存接距离加 MASKCO")
    local=collect(HERE,arms)
    for r in local:
        if r["arm"] in ("alns","cached"):
            r["accepted"]=0
    learned=[r for r in local if r["arm"]=="augment"]
    table(HERE,local,arms,"千客缓存搜索的后段分配",
          f"8 个开发母例、2 个种子、64 个固定 60 秒终点。Linux 复算 {sum(r['strict_states'] for r in local):,} 项"
          f"接受状态。本机复算每个终点和 45 秒快照。增补臂实际使用的局部图中位数 "
          f"{median(r['forwards'] for r in learned):g}，至少获得一条额外模型候选边的客户数中位数 "
          f"{median(r['learned_coverage'] for r in learned):g}。",
          [(m,"alns") for m in arms if m!="alns"]+[(m,"cached") for m in ("distance","augment")]+[("augment","distance")])

if __name__=="__main__":
    main()
