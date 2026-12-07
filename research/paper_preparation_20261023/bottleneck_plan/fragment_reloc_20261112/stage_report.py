"""Locked branch and business-gate decisions for FRAGMENT_RELOC_20261112.

This module only encodes the prespecified thresholds and branch rule. The
recovery-side aggregation (reading terminal.json.gz, building per-geometry
differences, running the descriptive bootstrap) is implemented during
activation preparation after approval. ``decide`` is exercised by the no-data
acceptance tests.
"""
from statistics import fmean
import math

ALNS = "ALNS"
C60 = "C60"
LABELLED = "LABELLED"
DONOR = "DONOR"
COVER = "COVER"
EPS = 1e-7


def decide(phase, external, old, accept_geometries, h2_trigger):
    """Apply the locked thresholds and branch rule.

    ``external`` maps each comparator arm (ALNS/C60/LABELLED/DONOR) to a list of
    per-XTW-geometry rows holding the FRAGMENT_COVER-minus-comparator mean ``U``
    and the roundtrip-depot-km delta ``depot``. ``old`` holds R/RC protection
    rows keyed by family. ``accept_geometries`` is the set of geometries with at
    least one audited fragment accept. ``h2_trigger`` is True when the fragment
    arms produced feasible covers with zero improving accepts and the residual
    infeasibility / no-feasible-cover share was substantial.
    """
    n = len(external[ALNS])
    expected = 10 if phase == "confirm" else 11
    if n != expected:
        raise ValueError("Geometry set differs from preregistered decision")
    k70 = math.ceil(0.7 * n)
    positive = {a: sum(r["U"] > EPS for r in rows) for a, rows in external.items()}
    mean_u = {a: fmean(r["U"] for r in rows) for a, rows in external.items()}
    checks = {
        "alns": mean_u[ALNS] >= 25 and positive[ALNS] >= k70,
        "c60": mean_u[C60] >= 25 and positive[C60] >= k70
               and min(r["U"] for r in external[C60]) >= -25,
        "labelled": mean_u[LABELLED] >= 10
                    and positive[LABELLED] >= (7 if phase == "confirm" else 6),
        "donor": mean_u[DONOR] >= 5 and positive[DONOR] >= 6,
        "transport": fmean(r["depot"] for r in external[LABELLED]) < 0
                     and len(accept_geometries) >= 3,
    }
    if phase != "confirm":
        checks["old_geometries"] = all(old[g][LABELLED]["U"] >= -25
                                       and old[g][C60]["U"] >= 0 for g in ("R", "RC"))
    if all(checks.values()):
        return ("CONFIRMATION_SUPPORTED" if phase == "confirm" else "LOCK_FOR_CONFIRMATION"), checks
    if phase == "dev01" and not checks["alns"] and h2_trigger and all(
            passed for gate, passed in checks.items() if gate != "alns"):
        return "RUN_DEV02", checks
    return "STOP_FIXED_RECIPE", checks
