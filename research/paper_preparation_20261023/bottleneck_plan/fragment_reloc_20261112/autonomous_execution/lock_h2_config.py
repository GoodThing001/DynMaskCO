"""Deterministic H2 config selection from dev01 evidence (locked rules only).

Implements the failure-signature -> config mapping in
H2参数范围与选择依据.md. It reads the recovered dev01 evidence (mechanism.csv
plus summary.json accept counts) and prints the chosen H2 config. It performs
no offline trial, no pilot search, and no multi-candidate comparison; the
selection is exactly the pre-registered rule.

Usage (after dev01 recovery):
    python -B -X utf8 lock_h2_config.py [dev01_dir]
"""
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
DEFAULT = dict(fragments_per_source=3, receivers=2, combined=5, interleave=200, pairs=9)
TIGHT = dict(fragments_per_source=2, receivers=1, combined=4, interleave=100, pairs=6)
SMALL = dict(fragments_per_source=3, receivers=2, combined=4, interleave=200, pairs=9)
TRUNC_SHARE_HIGH = 0.5
RESID_SHARE_HIGH = 0.5


def load(stage):
    mech = []
    path = stage / "mechanism.csv"
    if path.is_file():
        with path.open(encoding="utf-8") as stream:
            mech = [r for r in csv.DictReader(stream) if r.get("arm") == "TAIL_CANDIDATE"]
    summary = json.loads((stage / "summary.json").read_text(encoding="utf-8-sig")) if (stage / "summary.json").is_file() else {}
    return mech, summary


def totals(rows):
    out = {}
    for row in rows:
        for key, value in row.items():
            if key in ("geometry", "arm"):
                continue
            try:
                out[key] = out.get(key, 0) + float(value)
            except (TypeError, ValueError):
                pass
    return out


def select(mech_rows, summary):
    t = totals(mech_rows)
    attempts = sum(t.get(f"fragment_size_{s}_checked", 0) for s in (1, 2, 3))
    trunc = (t.get("cell_domain_remaining_insufficient", 0)
             + t.get("fragment_time_cut", 0) + t.get("donor_truncated", 0))
    domains = t.get("donor_complete", 0) + t.get("donor_truncated", 0) + t.get("donor_skipped", 0)
    resid = t.get("residual_infeasible", 0)
    covers = t.get("donor_feasible_cover", 0)
    accepts = summary.get("mechanism_accepts", {})
    accepted = accepts.get("retained_accepts", 0) + accepts.get("dual_accepts", 0)
    trunc_share = trunc / max(1.0, domains)
    resid_share = resid / max(1.0, attempts)
    if trunc_share > TRUNC_SHARE_HIGH:
        config, reason = TIGHT, f"trunc_share={trunc_share:.3f} > {TRUNC_SHARE_HIGH} (column enumeration did not fit)"
    elif resid_share > RESID_SHARE_HIGH:
        config, reason = SMALL, f"resid_share={resid_share:.3f} > {RESID_SHARE_HIGH} (residual infeasibility dominant)"
    elif accepted > 0:
        config, reason = DEFAULT, f"accepted={accepted} (fragment mechanism produced audited accepts)"
    elif covers > 0:
        config, reason = DEFAULT, f"feasible_covers={covers} but accepted=0 (economic tension; do not loosen)"
    else:
        config, reason = DEFAULT, "insufficient signature; reference defaults"
    return dict(config=config, reason=reason, evidence=dict(attempts=attempts, domains=domains,
                trunc_share=round(trunc_share, 3), resid_share=round(resid_share, 3),
                feasible_covers=covers, accepted=accepted))


def main():
    stage = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "dev01"
    mech, summary = load(stage)
    chosen = select(mech, summary)
    print(json.dumps(chosen, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
