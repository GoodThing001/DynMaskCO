"""Collect completed campaign receipts without evaluating routes."""
import datetime as dt
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STAGES = [
    ("screen01/probe", "replay"),
    ("dev", "online"),
    ("schedule_screen/probe", "replay"),
    ("ranking_screen/probe", "replay"),
    ("warm_screen/probe", "replay"),
    ("iter_swap_screen/probe", "replay"),
    ("alns_tail_screen/probe", "replay"),
    ("alns_labelled_screen/probe", "replay"),
    ("alns_labelled_online/dev", "online"),
    ("alns_labelled_online/confirm", "confirmation"),
    ("alns58_screen/probe", "replay"),
    ("alns58_online/dev", "online"),
    ("alns58_online/confirm", "confirmation"),
    ("alns_paironly_screen/probe", "ablation_replay"),
    ("alns58_paironly_screen/probe", "ablation_replay"),
    ("long_tail_screen/probe", "replay"),
    ("long_tail_online/dev", "online"),
    ("long_tail_online/confirm", "confirmation"),
    ("long_paironly_screen/probe", "ablation_replay"),
    ("alns_labelled_guard/guard", "regression_guard"),
]


def collect():
    auth = json.loads((ROOT / "authorization.json").read_text(encoding="utf8"))
    rows, requests, counts = [], Counter(), Counter()
    for relative, kind in STAGES:
        folder = ROOT / relative
        path = folder / "summary.json"
        row = {"stage": relative, "kind": kind}
        if not path.exists():
            row["status"] = "NOT_COMPLETE" if (folder / "launch_intent.json").exists() else "NOT_RUN"
            rows.append(row)
            continue
        result = json.loads(path.read_text(encoding="utf8"))
        for key in ("status", "decision", "selected", "valid", "expected", "accounting", "checks"):
            if key in result:
                row[key] = result[key]
        row["comparisons"] = result.get("comparisons", {})
        row["request_totals"] = result.get("request_totals", {})
        requests.update(row["request_totals"])
        ledger = result.get("ledger", {})
        counts["load_sessions"] += ledger.get("load_sessions", 0)
        counts["search_starts"] += ledger.get("search_starts", 0)
        counts["complete"] += ledger.get("complete", 0)
        counts[kind] += result.get("valid", 0)
        delivery = folder / "delivery_close.json"
        if delivery.exists():
            row["delivery"] = json.loads(delivery.read_text(encoding="utf8"))
        rows.append(row)
    now = dt.datetime.now(dt.timezone.utc)
    return {
        "snapshot_utc": now.isoformat(),
        "started_utc": auth["started_utc"],
        "deadline_utc": auth["deadline_utc"],
        "wall_elapsed_s": (now - dt.datetime.fromisoformat(auth["started_utc"])).total_seconds(),
        "counts": dict(counts),
        "request_totals": dict(requests),
        "training_runs": 0,
        "stages": rows,
    }


if __name__ == "__main__":
    snapshot = collect()
    (ROOT / "campaign_snapshot.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: v for k, v in snapshot.items() if k != "stages"}, ensure_ascii=False))
