"""Warm the frozen split callable on strictly feasible, short pieces of the actual instance."""
import json
from time import perf_counter
from unittest.mock import patch


def warm(references, v2_arms, row, index):
    prepare = v2_arms.prepare
    def segmented(task, fleet):
        pieces = []
        for route in fleet:
            for start in range(0,len(route),8):
                chunk = tuple(route[start:start+8])
                if task.route(chunk).feasible:
                    pieces.append(chunk)
                else:
                    pieces.extend((x,) for x in chunk)
        task.evaluate(pieces,audit=True)
        timing = dict(case=row["case"],block=index,original_routes=len(fleet),original_longest=max(map(len,fleet)),
                      probe_routes=len(pieces),probe_longest=max(map(len,pieces)),policy="feasible_segments8")
        print("shared_prepare_begin",json.dumps(timing),flush=True)
        tick = perf_counter()
        # The frozen preparation returns only the compiled exact Split function.
        function = prepare(task,tuple(pieces))
        timing["split_prepare_s"] = perf_counter()-tick
        print("shared_prepare_end",json.dumps(timing),flush=True)
        return function
    with patch.object(v2_arms,"prepare",segmented):
        return references.warm(row)
