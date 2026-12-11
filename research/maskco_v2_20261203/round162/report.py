"""Audit the fresh-seed replication and compare both uses of the frozen network."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"round159"))
from report import collect, table

def main():
    arms=dict(alns="增强 ALNS",cached="全程缓存重插",learned="缓存加 MASKCO 关联破坏",
              distance="缓存接距离邻域",augment="缓存接距离加 MASKCO")
    rows=collect(HERE,arms,{"learned":"learned02"},(73601,73602))
    for r in rows:
        if r["arm"] in ("alns","cached","learned"):
            r["accepted"]=0
    table(HERE,rows,arms,"千客候选的新种子复验",
          f"相同八个开发母例上使用新种子 73601、73602，五臂共 80 个 60 秒终点。Linux 复算 "
          f"{sum(r['strict_states'] for r in rows):,} 项状态，本地复算每个终点及 45 秒快照。",
          [(m,"alns") for m in arms if m!="alns"]+[("learned","cached"),("augment","distance"),("augment","learned")])

if __name__=="__main__":
    main()
