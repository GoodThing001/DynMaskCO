"""Own one worker process group and persist its exit before evidence packing."""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
from pathlib import Path


def run(command, out: Path, seconds: float, env=None):
    out.mkdir(parents=True, exist_ok=True)
    exit_file = out/"worker.exit"
    pid_file = out/"worker.pid"
    if exit_file.exists() or pid_file.exists():
        raise FileExistsError("attempt05 worker already started")
    with (out/"worker.log").open("xb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                   env=env, start_new_session=True)
        try:
            pid_file.write_text(str(process.pid)+"\n", encoding="ascii")
        except Exception:
            if os.name == "posix": os.killpg(process.pid, signal.SIGTERM)
            else: process.terminate()
            process.wait()
            raise
        interrupted = False
        def stop(*_):
            nonlocal interrupted
            interrupted = True
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
        previous_term = signal.signal(signal.SIGTERM, stop)
        previous_hup = signal.signal(signal.SIGHUP, stop) if hasattr(signal,"SIGHUP") else None
        try:
            try:
                code = process.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                stop()
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    if os.name == "posix": os.killpg(process.pid, signal.SIGKILL)
                    else: process.kill()
                    process.wait()
                code = 124
            if interrupted and code == 0:
                code = 124
        finally:
            signal.signal(signal.SIGTERM, previous_term)
            if previous_hup is not None: signal.signal(signal.SIGHUP, previous_hup)
        exit_file.write_text(str(code)+"\n", encoding="ascii")
        return code


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--entry", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    args = parser.parse_args(argv)
    if not all(p.is_absolute() for p in (args.entry,args.plan,args.out)):
        raise ValueError("worker paths must be absolute")
    command = ["taskset","-c",str(args.cpu),sys.executable,"-B","-X","utf8",
               str(args.entry),"--plan",str(args.plan),"--out",str(args.out)]
    return run(command, args.out, args.seconds, os.environ.copy())


if __name__ == "__main__":
    raise SystemExit(main())
