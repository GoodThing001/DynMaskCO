"""One external-case worker using the locked native tail and frozen baselines."""
import os

import pilot_worker as worker
import native_screen
import xtw_adapter

configure_base = native_screen.configure_runtime
polish_base = native_screen.native_polish


def native_polish(*args, **kwargs):
    quota = args[4]
    try:
        return polish_base(*args, **kwargs)
    finally:
        if quota.parent.operations['native_prefixes'] > 75_000_000:
            quota.parent.reject('external-case global native prefix protection')


def configure_runtime(plan):
    native_screen.native_polish = native_polish
    configure_base(plan)
    xtw_adapter.install(plan)


def qualify(workspace, plan):
    native_screen.qualify(workspace, plan)


if __name__ == '__main__':
    worker.POST_SECONDS = 1200
    worker.WORKER_SECONDS = min(18800, float(os.environ.get('XTW_WORKER_REMAINING_S', '18800')))
    worker.configure_runtime = configure_runtime
    worker.main()
