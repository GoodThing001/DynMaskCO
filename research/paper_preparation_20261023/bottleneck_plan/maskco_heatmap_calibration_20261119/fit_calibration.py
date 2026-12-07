"""Choose one global correction strength using only fold-0 training opportunities."""
import json
from pathlib import Path
from statistics import mean

HERE=Path(__file__).resolve().parent
def read(path):return json.loads(path.read_text(encoding="utf8"))
if __name__=="__main__":
    folder=HERE/"results/traincal01"
    run=read(folder/"status.json")
    plan=read(HERE/"traincal01.json")
    if run["failed"] or run["complete"]!=len(plan["blocks"]) or not run["end"]:raise ValueError("Incomplete training collection")
    rows=[read(folder/"out"/f"{i}.json") for i in range(len(plan["blocks"]))]
    if [r["case"] for r in rows]!=[b["case"] for b in plan["blocks"]]:raise ValueError("Training panel differs")
    alphas=rows[0]["alphas"]
    losses={g:[mean(r["loss"][i] for r in rows if ("RC" if r["case"].startswith("rc") else "R")==g)
               for i in range(len(alphas))] for g in ("R","RC")}
    macro=[mean(v[i] for v in losses.values()) for i in range(len(alphas))]
    optimum=min(range(len(alphas)),key=lambda i:(macro[i],alphas[i]))
    record=dict(alpha=alphas[optimum],alphas=alphas,geometry_macro_regret=macro,by_train_geometry=losses,
                labels=sum(r["customers"] for r in rows),forwards=sum(r["forward_calls"] for r in rows),cases=[r["case"] for r in rows])
    (HERE/"calibrated.json").write_text(json.dumps(record,indent=2),encoding="utf8")
    print(record["alpha"],record["labels"],macro[0],macro[optimum])
