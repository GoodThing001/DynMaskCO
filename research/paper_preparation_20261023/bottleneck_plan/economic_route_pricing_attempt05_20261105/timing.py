"""Stage protection used by the Linux worker and bounded local transport."""
from __future__ import annotations

import queue
import signal
import threading
import time
from contextlib import contextmanager

from control import BudgetLimitExceeded


@contextmanager
def stage_guard(seconds: float, global_deadline: float, label: str):
    """Use the project's SIGALRM/setitimer pattern for a live worker stage."""
    remaining = min(seconds, global_deadline - time.perf_counter())
    if remaining <= 0:
        raise BudgetLimitExceeded(f"{label} deadline before operation")
    if not hasattr(signal, "setitimer"):
        raise RuntimeError("live stage protection requires Linux setitimer")
    previous = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)
    entered = time.perf_counter()

    def expired(*_):
        raise BudgetLimitExceeded(f"{label} deadline during operation")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, remaining)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if previous_timer[0] > 0:
            signal.setitimer(signal.ITIMER_REAL,
                             max(1e-6, previous_timer[0] - (time.perf_counter()-entered)),
                             previous_timer[1])


def bounded_call(call, seconds: float, close=lambda: None, label="transport"):
    """Use the project's queue/thread transport deadline for blocking I/O."""
    if seconds <= 0:
        raise BudgetLimitExceeded(f"{label} deadline before operation")
    result = queue.Queue(maxsize=1)

    def invoke():
        try:
            result.put((True, call()))
        except BaseException as exc:
            result.put((False, exc))

    threading.Thread(target=invoke, daemon=True).start()
    try:
        ok, value = result.get(timeout=seconds)
    except queue.Empty:
        close()
        raise BudgetLimitExceeded(f"{label} deadline during operation")
    if not ok:
        raise value
    return value


def protected_call(call, seconds: float, global_deadline: float, label: str):
    remaining = min(seconds, global_deadline - time.perf_counter())
    if remaining <= 0:
        raise BudgetLimitExceeded(f"{label} deadline before operation")
    if hasattr(signal, "setitimer"):
        with stage_guard(remaining, global_deadline, label):
            return call()
    return bounded_call(call, remaining, label=label)
