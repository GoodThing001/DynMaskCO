"""Process CPU time and durable fixed-iteration phase progress."""
import json
import time
from pathlib import Path


class RuntimeProgress:
    def __init__(self, folder, *, wall=time.perf_counter, cpu=time.process_time, interval=5.):
        self.folder = Path(folder)
        self.wall, self.cpu, self.interval = wall, cpu, interval
        self.started_wall, self.started_cpu = wall(), cpu()
        self.next_write = self.started_wall
        self.active = None
        self.phases = []

    def snapshot(self):
        now, cpu = self.wall(), self.cpu()
        active = None
        if self.active is not None:
            active = dict(self.active)
            elapsed = now - active['started_wall']
            used = cpu - active['started_cpu']
            active.update(wall_s=elapsed, process_cpu_s=used,
                          cpu_wall_ratio=used / elapsed if elapsed > 0 else None,
                          non_cpu_wall_s=max(0., elapsed - used))
        return dict(worker_wall_s=now - self.started_wall,
                    worker_process_cpu_s=cpu - self.started_cpu,
                    active=active, phases=self.phases)

    def emit(self, event):
        record = dict(event=event, **self.snapshot())
        with (self.folder / 'runtime_events.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        pending = self.folder / 'runtime_progress.tmp'
        pending.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        pending.replace(self.folder / 'runtime_progress.json')
        self.next_write = self.wall() + self.interval

    def begin(self, ticket, phase, expected, *, offset=0, deadline=None):
        if self.active is not None:
            raise RuntimeError('Previous phase has not ended')
        self.active = dict(ticket=ticket, phase=phase, status='RUNNING', expected_iterations=expected,
                           completed_iterations=0, attempted_iteration=None,
                           last_completed_iteration=offset, offset=offset, operation='setup',
                           started_wall=self.wall(),
                           started_cpu=self.cpu(), deadline_wall=deadline)
        self.emit('PHASE_START')

    def mark(self, operation):
        self.active['operation'] = operation

    def iteration_start(self, iteration):
        self.active['attempted_iteration'] = iteration
        self.mark('select')
        self.heartbeat()

    def iteration_complete(self, iteration):
        self.active['completed_iterations'] += 1
        self.active['last_completed_iteration'] = iteration
        self.mark('iteration_complete')
        self.heartbeat()

    def heartbeat(self, now=None):
        if (self.wall() if now is None else now) >= self.next_write:
            self.emit('PROGRESS')

    def finish(self, status, error=None):
        if self.active is None:
            return
        record = self.snapshot()['active']
        record.update(status=status, error=error)
        self.phases.append(record)
        self.active = None
        self.emit('PHASE_' + status)
