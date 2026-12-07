"""Single continuous observation of the same dev01 job until worker exit.

This is the "持续观察控制" for the current execution: it holds one connection,
polls the same owned job at a low frequency, prints state only on change, and
exits 0 when the worker has exited (then recover-existing takes over). It is
NOT a new periodic automation for other work; it ends with this one job.
"""
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch
from campaign_plan import read


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else "dev01"
    approved = dispatch.authorization()
    directory = dispatch.HERE / phase
    if not (directory / "launch_intent.json").is_file():
        print(json.dumps({"error": "no existing submission"}))
        return 2
    started = read(directory / "phase_start.json")["monotonic_s"]
    cap = dispatch.bounds(phase)

    def remaining():
        now = time.perf_counter()
        return min(started + cap["phase"] - now,
                   approved["activation_monotonic_s"] + dispatch.TOTAL
                   - approved["preapproval_debit_s"] - now)

    tr = dispatch.bind_transport(directory, phase, remaining)
    previous = None
    disconnects = 0
    while True:
        conn = None
        try:
            conn, _ = tr.tr.connect(tr.ROOT / ".vscode/sftp.json")
            conn.get_transport().set_keepalive(30)
            while True:
                state = tr.observe(conn)
                marker = (state.get("phase"), (state.get("ledger") or {}).get("complete"),
                          state.get("exit"))
                if marker != previous:
                    print(json.dumps(state, ensure_ascii=False), flush=True)
                    previous = marker
                if state.get("exit") is not None and not state.get("tmux_alive"):
                    return 0
                if remaining() < 1800:
                    print(json.dumps({"error": "global recovery reserve reached"}), flush=True)
                    return 1
                disconnects = 0
                time.sleep(60)
        except BaseException:
            # An observation disconnect is NOT a worker failure: the tmux job
            # keeps running on the server. Reconnect and keep observing the SAME
            # job; never stop, never resubmit, never treat it as job failure.
            disconnects += 1
            if disconnects > 200:
                print(json.dumps({"error": "too many observation disconnects",
                                  "traceback": traceback.format_exc()}), flush=True)
                return 1
            print(json.dumps({"observation_disconnect": disconnects,
                              "note": "worker untouched; reconnecting"}), flush=True)
            time.sleep(30)
        finally:
            if conn is not None:
                conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
