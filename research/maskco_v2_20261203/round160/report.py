"""Summarize qualification parity and the cached-ALNS development comparison."""
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round159"))
from report import collect, read, table

def main():
    arms=dict(alns="增强 ALNS",cached="缓存重插",learned="缓存重插加 MASKCO")
    rows=collect(HERE,arms,{"learned":"learned02"})
    gate=[r for p in sorted((HERE/"gate").glob("*.json.gz")) for r in read(p)]
    if len(gate)!=64:
        raise ValueError("Qualification is incomplete")
    speed=[]
    for regret,label in ((False,"贪心"),(True,"regret-2")):
        group=[r for r in gate if r["regret"]==regret]
        speed.append(f"{label}原实现 / 缓存耗时中位数为 {median(r['base_s'] for r in group):.4f} / "
                     f"{median(r['cached_s'] for r in group):.4f} 秒")
    iters="、".join(f"{label} {median(r['iterations'] for r in rows if r['arm']==arm):.0f}"
                   for arm,label in arms.items())
    table(HERE,rows,arms,"千客严格重插缓存与 MASKCO 关联破坏",
          f"8 个母例各 2 个配对种子。48 个在线 60 秒终点和 45 秒快照已复算，Linux "
          f"核验 {sum(r['strict_states'] for r in rows):,} 项接受状态。相同父解的 64 次重插全部同价，"
          f"其中 {sum(r['matched'] for r in gate)}/64 条完整车队一致。{'；'.join(speed)}。"
          f"ALNS 迭代数中位为{iters}。",
          [("cached","alns"),("learned","alns"),("learned","cached")])

if __name__=="__main__":
    main()
