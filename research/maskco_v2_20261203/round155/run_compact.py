"""Evaluate the four-neighbor sparse graph with the original handoff."""

import run_fast


if __name__ == '__main__':
    from compact_graph import graph_worker
    run_fast.worker_override = graph_worker
    run_fast.main()
