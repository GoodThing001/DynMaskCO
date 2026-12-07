"""Prepared request accounting for the inactive B/Q/T/S study."""
from action_calibration_quota_v2 import Quota as ExistingQuota


class PreparedReadoutQuota(ExistingQuota):
    ONLINE = 150000000
    TOTAL = 152000000
    WARMUP = 7
    SEARCH_FORWARDS = 99993

    def __init__(self):
        super().__init__()
        self.warmups = 0
        self.search_forwards = 0

    def forward(self):
        if self.phase == 'setup':
            if self.first_failure or self.warmups >= self.WARMUP:
                self.reject('at most seven declared setup warmups')
            self.warmups += 1
        else:
            self.require_core()
            if self.search_forwards >= self.SEARCH_FORWARDS:
                self.reject('99993 search forwards exhausted')
            self.search_forwards += 1
        self.forwards += 1

    def snapshot(self):
        return dict(super().snapshot(), warmup_forwards=self.warmups,
                    search_forwards=self.search_forwards)
