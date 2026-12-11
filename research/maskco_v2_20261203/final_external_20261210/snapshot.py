"""Collect comparison endpoints and their timing markers from the completed receipts."""
import gzip
import json
from pathlib import Path
import sys


def main(folder):
    entries, failed = [], []
    marker = (5, 15, 30, 45, 60)
    for batch in ("run01", "legacy60"):
        p = folder/batch
        for path in sorted(p.glob("*.json.gz")):
            try:
                with gzip.open(path,"rt",encoding="utf-8") as f:
                    r = json.load(f)
            except (EOFError,gzip.BadGzipFile,json.JSONDecodeError):
                # A live worker writes its receipt before this snapshot can observe the close.
                failed.append(path.name)
                continue
            h=r["history"]
            keep=set()
            if h:
                keep={0,len(h)-1}
                for t in marker:
                    j=next((j for j in range(len(h)-1,-1,-1) if h[j]["elapsed_s"]<=t),None)
                    if j is not None:
                        keep.add(j)
            total=r.get("terminal_score")
            if r["budget_s"] != 60 or (h and abs(h[-1]["U"]-total["net_benefit_U"])>1e-6):
                raise ValueError(f"Inconsistent audited 60-second endpoint: {path.name}")
            compact={k:r.get(k) for k in ("case","group","family","N","arm","seed","cpu","status","terminal_U",
                                            "terminal_score","route_metrics","wall_s","setup_s","budget_s","audit")}
            compact["history"]=[{k:h[j][k] for k in ("U","elapsed_s")} for j in sorted(keep)]
            compact["receipt"]=f"{batch}/{path.name}"
            entries.append(compact)
    failed_cells = sorted(f.stem for f in (folder/"legacy60").glob("*.exit"))
    run_exit = folder/"run01.exit"
    state=dict(primary_exit=run_exit.read_text().strip() if run_exit.exists() else None,
               legacy_finished=(folder/"legacy60/finished").is_file(), failed=failed_cells,
               unreadable=failed, completed=len(entries))
    if failed and state["primary_exit"] is not None and state["legacy_finished"]:
        raise ValueError(f"Receipts unreadable after batch exit: {failed}")
    with gzip.open(folder/"endpoints_compact.json.gz","wt",encoding="utf-8") as f:
        json.dump(dict(state=state,endpoints=entries),f,allow_nan=False)
    print(json.dumps(state),flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]))
