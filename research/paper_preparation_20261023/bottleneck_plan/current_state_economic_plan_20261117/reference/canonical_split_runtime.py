"""Execution accounting and bounded records for the economic Split campaign."""
from collections import Counter
from contextlib import contextmanager
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import signal
import threading
import time

POOLS = ('prep_strict', 'core_strict', 'post_closing_strict', 'independent')
KEYS = POOLS + ('forward_attempts',)
from ofs_budget import GLOBAL as LIMITS, CELL, POST, STAGES, STATE_LIMIT

def read(path):
    path = Path(path)
    if path.suffix == '.gz':
        with gzip.open(path, 'rt', encoding='utf-8') as f: return json.load(f)
    return json.loads(path.read_text(encoding='utf-8-sig'))

def write(path, value, *, new=False):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    if new:
        if path.suffix == '.gz':
            with gzip.open(path, 'xt', encoding='utf-8') as f: f.write(text)
        else:
            with path.open('x', encoding='utf-8', newline='\n') as f: f.write(text)
    else:
        pending = path.with_suffix(path.suffix + '.pending')
        if path.suffix == '.gz':
            with gzip.open(pending, 'wt', encoding='utf-8') as f: f.write(text)
        else: pending.write_text(text, encoding='utf-8', newline='\n')
        os.replace(pending, path)

def append(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')

def delta(before, after): return {k: after[k] - before[k] for k in KEYS}

class Pools:
    def __init__(self, limits, stage_limits=None):
        self.limits = dict(limits)
        if set(self.limits)!=set(LIMITS) or any(type(v) is not int or v<0 for v in self.limits.values()):raise ValueError('explicit integer request budget required')
        if sum(self.limits[k] for k in POOLS)!=self.limits['total']:raise ValueError('route budget pools do not close')
        self.values = {k: 0 for k in KEYS}
        self.operations = Counter(); self.cells = {}; self.merged = set()
        self.phase = 'core'; self.domain = 'prep'; self.first_failure = None
        self.ticket = None; self.ticket_before = None; self.ticket_limits = {}
        self.rebuild_before = None; self.cell_id = None
        self.stage_limits = stage_limits or STAGES
        self.stage_values = {s:{k:0 for k in KEYS} for s in STAGES}

    def reject(self, reason):
        if self.first_failure is None: self.first_failure = reason
        raise RuntimeError(reason)

    def begin(self, name, *, domain, limits):
        if self.ticket is not None or self.first_failure: raise RuntimeError('active or failed accounting ticket')
        self.ticket = name; self.domain = domain; self.phase = 'core'
        self.ticket_before = dict(self.values); self.ticket_limits = dict(limits)
        self.cell_id = name if domain == 'online' else None

    def end(self):
        self.ticket = None; self.ticket_before = None; self.ticket_limits = {}
        self.cell_id = None; self.phase = 'between'

    def charge(self, key, n):
        if type(n) is not int or n < 0: raise ValueError('integer nonnegative requests required')
        if self.first_failure and key in ('prep_strict', 'core_strict', 'forward_attempts'):
            raise RuntimeError(self.first_failure)
        if self.values[key] + n > self.limits[key]: self.reject(key + ' global protection')
        if key in POOLS and sum(self.values[k] for k in POOLS) + n > self.limits['total']:
            self.reject('all request protection')
        if self.ticket is not None and key in self.ticket_limits:
            if self.values[key] - self.ticket_before[key] + n > self.ticket_limits[key]:
                self.reject(key + ' ticket protection: ' + self.ticket)
        stage = 'load' if self.domain == 'prep' else self.domain
        if self.stage_values[stage][key]+n > self.stage_limits[stage].get(key,0):
            self.reject(key+' stage protection: '+stage)
        if key == 'prep_strict' and self.rebuild_before is not None:
            if self.values[key] - self.rebuild_before + n > 50000: self.reject('repair 50000 strict protection')
        self.values[key] += n
        self.stage_values[stage][key] += n
        if key == 'core_strict' and self.cell_id is not None:
            self.cells[self.cell_id] = self.cells.get(self.cell_id, 0) + n
            if self.cells[self.cell_id] > self.ticket_limits['core_strict']: self.reject('logical cell protection')

    def route(self, n=1):
        key = ('post_closing_strict' if self.phase in ('post', 'closing') else
               'prep_strict' if self.domain == 'prep' else 'core_strict')
        self.charge(key, n)

    def independent_route(self, n=1): self.charge('independent', n)
    def forward(self): self.require_core(); self.charge('forward_attempts', 1)
    def require_core(self):
        if self.phase != 'core' or self.first_failure: raise RuntimeError('core work forbidden at current stage')
    def begin_rebuild(self):
        if self.rebuild_before is not None: raise RuntimeError('nested repair')
        self.rebuild_before = self.values['prep_strict']
    def end_rebuild(self): self.rebuild_before = None
    def snapshot(self):
        return dict(self.values, total=sum(self.values[k] for k in POOLS),
                    operations=dict(self.operations), logical_cells=dict(self.cells),
                    merged_children=sorted(self.merged), phase=self.phase, domain=self.domain,
                    ticket=self.ticket, first_failure=self.first_failure,
                    stages={s:dict(v) for s,v in self.stage_values.items()})
        
    def remaining(self):
        return dict({k: self.limits[k] - self.values[k] for k in KEYS},
                    total=self.limits['total'] - sum(self.values[k] for k in POOLS))
    def merge(self, token, usage):
        if token in self.merged: raise ValueError('duplicate child merge')
        if usage['total'] != sum(usage[k] for k in POOLS): raise ValueError('invalid child total')
        for k in KEYS:
            if type(usage[k]) is not int or usage[k] < 0: raise ValueError('invalid child fee')
        # Costs already incurred are imported before validation, never refunded.
        for k in KEYS: self.values[k] += usage[k]
        for stage in STAGES:
            for k in KEYS:self.stage_values[stage][k] += usage['stages'][stage][k]
        self.operations.update(usage['operations']); self.cells.update(usage['logical_cells']); self.merged.add(token)
        for k in KEYS:
            if self.values[k] > self.limits[k]: self.reject('child exceeds remaining ' + k)
        if sum(self.values[k] for k in POOLS) > self.limits['total']: self.reject('child exceeds total')
        for stage in STAGES:
            if any(self.stage_values[stage][k]>self.stage_limits[stage].get(k,0) for k in KEYS):self.reject('child exceeds stage '+stage)

    def remaining_stages(self):
        return {s:{k:self.stage_limits[s].get(k,0)-self.stage_values[s][k] for k in KEYS} for s in STAGES}

def cell_limits(arm):
    return dict(CELL[arm])

def required_states(result):
    states = {}
    entries = list(result['history'])
    for endpoint in result['anytime'].values():
        if endpoint['incumbent'] is not None: entries.append(endpoint['incumbent'])
    entries.append(dict(routes=result['routes'], score=result['final']))
    for entry in entries:
        key = tuple(tuple(r) for r in entry['routes'])
        if key in states and states[key]['score'] != entry['score']:
            raise ValueError('same routes have inconsistent amounts')
        states[key] = entry
    limit=STATE_LIMIT[result.get('research_arm','ALNS')]
    if len(states) > limit: raise RuntimeError('required post states protection')
    return list(states.values())

def size_tree(path): return sum(p.stat().st_size for p in Path(path).rglob('*') if p.is_file())

def recorder_type():
    from split_records import CellRecorder
    class Recorder(CellRecorder):
        def check(self):
            cap = (2 if self.identity['arm'] == 'ALNS' else 64) * 2**20
            if size_tree(self.directory) > cap: raise RuntimeError('cell output capacity protection')
        def progress(self, history, **kwargs):
            if len({tuple(tuple(r) for r in h['routes']) for h in history}) > STATE_LIMIT[self.identity['arm']]:
                raise RuntimeError('incumbent states protection')
            super().progress(history, **kwargs); self.check()
        def event(self, event): super().event(event); self.check()
        def finish(self, result): required_states(result); super().finish(result); self.check()
    return Recorder

@contextmanager
def protection(seconds, deadline):
    duration = min(seconds, deadline - time.perf_counter())
    if duration <= 0: raise TimeoutError('stage deadline exhausted')
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)
    started = time.perf_counter()
    def alarm(*_): raise TimeoutError('stage/outer protection reached')
    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, min(duration, previous_timer[0]) if previous_timer[0] else duration)
    try: yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0); signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer[0]: signal.setitimer(signal.ITIMER_REAL, max(.0001, previous_timer[0] - (time.perf_counter() - started)), previous_timer[1])

class Guard:
    def __init__(self, root, out, deadline, cpu):
        self.root, self.out, self.deadline, self.cpu = Path(root), Path(out), deadline, cpu
        self.stop = threading.Event(); self.failure = None
        self.thread = threading.Thread(target=self.watch, daemon=True)
    def watch(self):
        import psutil
        process = psutil.Process(); tick = 0
        try:
            while not self.stop.is_set():
                owned = [process] + process.children(recursive=True); rss = 0; pids = []
                for p in owned:
                    try:
                        rss += p.memory_info().rss; pids.append(p.pid)
                        if p.cpu_affinity() != [self.cpu]: raise RuntimeError('owned CPU affinity differs')
                    except psutil.NoSuchProcess: pass
                if rss > 4 * 2**30: raise MemoryError('owned tree RSS 4GiB protection')
                if time.perf_counter() >= self.deadline: raise TimeoutError('worker deadline protection')
                if tick % 6 == 0 and size_tree(self.root) > 10 * 2**30: raise RuntimeError('total output 10GiB protection')
                append(self.out / 'resource.jsonl', dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(), rss_bytes=rss, pids=pids))
                if (self.out / 'resource.jsonl').stat().st_size > 256 * 2**20: raise RuntimeError('resource log capacity')
                tick += 1; self.stop.wait(5)
        except BaseException as exc:
            self.failure = type(exc).__name__ + ': ' + str(exc)
            append(self.out / 'resource_failure.jsonl', dict(error=self.failure))
            os.kill(os.getpid(), signal.SIGUSR1)
    def close(self): self.stop.set(); self.thread.join(timeout=6)
