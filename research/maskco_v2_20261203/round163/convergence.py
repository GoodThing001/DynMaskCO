"""Detect plateau windows from timed, strictly accepted fleet states."""
from bisect import bisect_right
from operator import itemgetter
from time import perf_counter


class Plateau:
    def __init__(self, started, hard_cap, threshold, *, width=15, consecutive=3, minimum=60):
        self.started = started
        self.hard_cap = hard_cap
        self.threshold = threshold
        self.width = width
        self.consecutive = consecutive
        self.minimum = minimum
        self.next_window = width
        self.streak = 0
        self.windows = []
        self.stop_s = None
        self.observed_s = None

    @staticmethod
    def utility(event):
        return event["score"]["net_benefit_U"] if "score" in event else event["U"]

    def check(self, elapsed, history, offset=0.0):
        if self.stop_s is not None:
            return True
        while self.next_window <= min(elapsed, self.hard_cap):
            t = self.next_window
            right = bisect_right(history, t - offset, key=itemgetter("elapsed_s"))
            left = bisect_right(history, t - self.width - offset, key=itemgetter("elapsed_s"))
            if left and right:
                gain = self.utility(history[right - 1]) - self.utility(history[left - 1])
                self.streak = self.streak + 1 if gain <= self.threshold else 0
                self.windows.append(dict(end_s=t, gain_U=gain, streak=self.streak))
                if t >= self.minimum and self.streak >= self.consecutive:
                    self.stop_s, self.observed_s = t, elapsed
                    return True
            self.next_window += self.width
        return False

    def observed_clock(self, base):
        observer = self

        class ObservedClock(base):
            @property
            def deadline(self):
                if observer.check(perf_counter() - observer.started, self.events, self.start - observer.started):
                    return observer.started + observer.stop_s
                return self.hard_deadline

            @deadline.setter
            def deadline(self, value):
                self.hard_deadline = value

        return ObservedClock

    def result(self):
        return dict(stop_reason="plateau" if self.stop_s is not None else "wall_limit",
                    reached_cap=self.stop_s is None, stop_window_s=self.stop_s, observed_s=self.observed_s,
                    plateau_windows=self.windows, threshold_U=self.threshold, width_s=self.width,
                    consecutive_windows=self.consecutive, minimum_s=self.minimum)
