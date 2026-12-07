"""Restricted set partitioning and deadline-aware acceptance interfaces."""
from __future__ import annotations

from dataclasses import dataclass
from math import fsum, isfinite
from time import perf_counter

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csc_matrix

from pricing import RouteColumn, exact_cover, require_column


class AuditMismatch(RuntimeError):
    pass


class AuditDeadlineExceeded(TimeoutError):
    pass


class MasterSolveFailure(RuntimeError):
    pass


@dataclass(frozen=True)
class SolveResult:
    status: str
    routes: tuple[tuple[int, ...], ...]
    cost_U: float | None
    selected_new: int


class RouteMaster:
    def __init__(self, customers: tuple[int, ...], original: list[RouteColumn]):
        self.customers = tuple(sorted(customers))
        if not exact_cover((c.route for c in original), self.customers):
            raise ValueError("original solution must exactly cover all customers")
        for c in original:
            require_column(c, self.customers)
        self.original = tuple(original)
        self.columns = list(original)
        self.keys = {c.route for c in original}
        self.last_lp = None

    def add(self, column: RouteColumn) -> bool:
        require_column(column, self.customers)
        if column.route in self.keys:
            return False
        self.columns.append(column)
        self.keys.add(column.route)
        return True

    def _matrix(self):
        index = {v: k for k, v in enumerate(self.customers)}
        rows = [index[i] for c in self.columns for i in c.route]
        cols = [j for j, c in enumerate(self.columns) for _ in c.route]
        return csc_matrix((np.ones(len(rows)), (rows, cols)),
                          shape=(len(self.customers), len(self.columns)))

    def lp_dual(self, seconds: float) -> tuple[str, dict[int, float] | None]:
        if seconds <= 0:
            return "TIME_LIMIT", None
        A = self._matrix()
        result = linprog([c.cost_U for c in self.columns], A_eq=A,
                         b_eq=np.ones(len(self.customers)), bounds=(0, None),
                         method="highs", options={"time_limit": seconds})
        if result.status != 0:
            self.last_lp = {"status": int(result.status), "message": str(result.message)}
            return ("TIME_LIMIT" if result.status == 1 else "LP_FAILED"), None
        # HiGHS equality marginals have the minimization dual sign required by c-A'pi.
        dual = dict(zip(self.customers, map(float, result.eqlin.marginals)))
        self.last_lp = {"status": "OPTIMAL", "objective_U": float(result.fun), "dual_U": dual}
        return "OPTIMAL", dual

    def integer(self, seconds: float) -> SolveResult:
        if seconds <= 0:
            return self.fallback("TIME_LIMIT")
        A = self._matrix()
        result = milp([c.cost_U for c in self.columns],
                      integrality=np.ones(len(self.columns)),
                      bounds=Bounds(0, 1),
                      constraints=LinearConstraint(A, 1, 1),
                      options={"time_limit": seconds, "mip_rel_gap": 0.0})
        if result.x is None:
            if result.status == 1:
                return self.fallback("TIME_LIMIT")
            raise MasterSolveFailure(f"integer master failed with status {result.status}")
        x = np.asarray(result.x)
        if not np.all(np.isfinite(x)) or not np.all(np.abs(x - np.round(x)) <= 1e-7):
            if result.status == 1:
                return self.fallback("NO_INTEGER")
            raise MasterSolveFailure("integer master returned a noninteger solution")
        selected = [c for c, v in zip(self.columns, x) if v > .5]
        if not exact_cover((c.route for c in selected), self.customers):
            raise MasterSolveFailure("integer master returned invalid coverage")
        return SolveResult("INTEGER_CANDIDATE", tuple(c.route for c in selected),
                           fsum(c.cost_U for c in selected),
                           sum(c.route not in {b.route for b in self.original} for c in selected))

    def fallback(self, reason: str) -> SolveResult:
        return SolveResult("FALLBACK_" + reason,
                           tuple(c.route for c in self.original),
                           fsum(c.cost_U for c in self.original), 0)


def accept_before_deadline(master: RouteMaster, candidate: SolveResult,
                           strict_solution, independent_audit, deadline: float) -> SolveResult:
    """Both callbacks must recompute the complete frozen solution and return cost U."""
    if candidate.status != "INTEGER_CANDIDATE" or perf_counter() >= deadline:
        return master.fallback("NO_TIMELY_INTEGER")
    if candidate.cost_U is None or candidate.cost_U >= master.fallback("BASE").cost_U - 1e-7:
        return master.fallback("NO_IMPROVEMENT")
    if not exact_cover(candidate.routes, master.customers):
        raise AuditMismatch("integer candidate does not exactly cover customers")
    strict_cost = strict_solution(candidate.routes)
    if perf_counter() >= deadline:
        raise AuditDeadlineExceeded("strict evaluation exceeded acceptance deadline")
    independent_cost = independent_audit(candidate.routes)
    if perf_counter() >= deadline:
        raise AuditDeadlineExceeded("independent audit exceeded acceptance deadline")
    if (not isfinite(strict_cost) or not isfinite(independent_cost)
            or abs(strict_cost - candidate.cost_U) > 1e-6
            or abs(independent_cost - strict_cost) > 1e-6):
        raise AuditMismatch("strict and independent cost disagree with integer column cost")
    return SolveResult("ACCEPTED", candidate.routes, strict_cost, candidate.selected_new)
