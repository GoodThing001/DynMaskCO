"""Cold-start solver delivery measured by the parent against a hard deadline."""
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
from tempfile import TemporaryFile
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

import psutil

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"p0_1_objective_20261210/run02"))


def environment():
    return None


def send(event):
    frame=(json.dumps(event,allow_nan=False,separators=(",",":"))+"\n").encode()
    view=memoryview(frame)
    while view:
        view=view[os.write(stream_fd,view):]


def child():
    from methods import environment as method_environment, strict_metrics

    # The protocol stream is reserved for structured delivery records.
    global stream_fd
    stream_fd=os.dup(1)
    os.dup2(2,1)

    request=json.load(sys.stdin)
    row,cell=request["row"],request["cell"]
    start=request["started"]
    cutoff=start+float(cell["budget_s"])
    env=method_environment()
    normal,fast=env.budget.kernel(row["N"])
    audit_task=None
    best=-float("inf")
    counters=dict(fleet_evaluations=0,independent_recalculations=0,native_route_requests=0,native_calls=0,
                  independent_s=0.,fleet_evaluation_s=0.)

    def wrapped(fn,index):
        def call(*args):
            out=fn(*args)
            counters["native_calls"]+=1
            counters["native_route_requests"]+=int(args[-1][index])
            return out
        return call

    native=SimpleNamespace(repair_exact_cached=wrapped(normal.repair_exact_cached,0))
    faster=wrapped(fast,1)

    def tracked(base):
        class Tracked(base):
            def __init__(self,raw):
                opened=perf_counter()
                super().__init__(raw)
                send(dict(kind="model",from_start_s=opened-start,elapsed_s=perf_counter()-opened))

            def evaluate(self,routes,*,audit=False):
                nonlocal audit_task,best
                before=perf_counter()
                original=super().evaluate(routes,audit=audit)
                finished=perf_counter()
                counters["fleet_evaluations"]+=1
                counters["fleet_evaluation_s"]+=finished-before
                if audit:
                    counters["independent_recalculations"]+=1
                    counters["independent_s"]+=finished-before
                if len(routes)>row["K"] or original["net_benefit_U"]<=best+1e-7 or finished>=cutoff:
                    return original
                if audit_task is None:
                    audit_task=env.task_type(row)
                verified=audit_task.evaluate(routes,audit=True)
                audited=perf_counter()
                counters["independent_recalculations"]+=1
                counters["independent_s"]+=audited-finished
                if abs(original["net_benefit_U"]-verified["net_benefit_U"])>1e-6:
                    raise ValueError("Streamed fleet differs from independent cold-chain evaluation")
                best=verified["net_benefit_U"]
                send(dict(kind="incumbent",routes=routes,score=strict_metrics(row,verified),evaluated_s=finished-start,
                          verified_s=audited-start,serialization_started_s=perf_counter()-start,counters=counters))
                return original
        return Tracked

    send(dict(kind="runtime_ready",at_s=perf_counter()-start))
    left=cutoff-perf_counter()
    projected=tracked(env.task_type)
    with (patch.object(env.trial,"ProjectionTask",projected),
          patch.dict(env.trial.solve.__globals__,{"ProjectionTask":projected}),
          patch.object(env.ref.external,"Task",tracked(env.ref.external.Task)),
          patch.object(env.ref,"ProjectionTask",projected)):
        if left>.02:
            result=env.budget.evaluate(row,cell["arm"],int(cell["seed"]),left,native,faster,env.combined,env.strong)
            send(dict(kind="finished",elapsed_s=perf_counter()-start,counters=counters,
                      search=result["search"],reported_wall_s=result["wall_s"]))


def measured(row,cell,cpu):
    seconds=float(cell["budget_s"])
    with TemporaryFile() as stderr:
        started=perf_counter()
        cutoff=started+seconds
        payload=json.dumps(dict(row=row,cell=cell,started=started),ensure_ascii=True).encode()
        with subprocess.Popen([sys.executable,"-u","-B",__file__,"--child"],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=stderr) as worker:
            worker.stdin.write(payload)
            worker.stdin.close()
            proc=psutil.Process(worker.pid)
            running=True
            peak=0
            pending=b""
            events=[]
            with selectors.DefaultSelector() as selector:
                selector.register(worker.stdout,selectors.EVENT_READ)
                while running and (remaining:=cutoff-perf_counter())>0:
                    try:
                        peak=max(peak,proc.memory_info().rss)
                    except psutil.NoSuchProcess:
                        pass
                    for key,_ in selector.select(min(remaining,.05)):
                        data=os.read(key.fileobj.fileno(),65536)
                        received=perf_counter()
                        if not data:
                            running=False
                            break
                        pending+=data
                        lines=pending.split(b"\n")
                        pending=lines.pop()
                        if received<=cutoff:
                            events.extend(dict(json.loads(line),received_s=received-started) for line in lines)
            killed=worker.poll() is None and perf_counter()>=cutoff
            if killed:
                worker.kill()
            code=worker.wait()
            exit_s=perf_counter()-started
        if code!=0 and not killed:
            stderr.seek(0)
            raise RuntimeError(stderr.read().decode(errors="replace"))
    delivered=[e for e in events if e["kind"]=="incumbent"]
    replay_started=perf_counter()
    if delivered:
        from methods import strict_metrics
        from campaign import runtime

        _,_,task_type,_=runtime()
        task=task_type(row)
        for e in delivered:
            score=task.evaluate(tuple(map(tuple,e["routes"])),audit=True)
            if abs(score["net_benefit_U"]-e["score"]["net_benefit_U"])>1e-6:
                raise ValueError("Offline independent fleet replay disagrees with the streamed result")
        final=strict_metrics(row,score)
    else:
        final=None
    first=delivered[0] if delivered else {}
    last=delivered[-1] if delivered else {}
    return dict(cell_id=cell["cell_id"],case=row["case"],case_id=cell["case_id"],N=row["N"],
                mother=row["mother"],group=row["group"],seed=int(cell["seed"]),arm=cell["arm"],
                scenario=cell["scenario"],experiment=cell["experiment"],cpu=cpu,budget_s=seconds,
                status="FEASIBLE" if final else "NO_FEASIBLE_INCUMBENT",
                terminal=final,routes=last.get("routes"),first_s=first.get("received_s"),
                last_s=last.get("received_s"),first_evaluated_s=first.get("evaluated_s"),
                first_verified_s=first.get("verified_s"),search_to_last_delivery_s=(
                    last["evaluated_s"]-first["evaluated_s"] if delivered else None),
                fanout_s=(last["received_s"]-last["serialization_started_s"] if delivered else None),
                wall_s=exit_s,killed_at_deadline=killed,process_exit_code=code,peak_rss_bytes=peak,
                offline_replay_s=perf_counter()-replay_started,events=events)


def run(row,cells,cpu,_):
    for cell in cells:
        yield measured(row,cell,cpu)


def qualify(rows,cpu):
    from campaign import bind
    bind(cpu)
    output=[]
    for row in rows[:2]:
        for arm in ("MASKCO_V2","ALNS_cached"):
            cell=dict(cell_id=f"qualification/{row['case']}/{arm}",case_id=row["case"],arm=arm,seed=75161,
                      budget_s=22,scenario="BASE",experiment="qualification")
            result=measured(row,cell,cpu)
            if not result["terminal"]:
                raise ValueError("Qualification did not receive a lawful incumbent in budget")
            output.append(dict(case=row["case"],arm=arm,first_s=result["first_s"]))
    return output


if __name__=="__main__":
    child()
