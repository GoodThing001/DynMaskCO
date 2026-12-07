"""Full-matrix entry using the identical online and audit worker from the pilot."""
import pilot_worker
from pilot_worker import configure_runtime, qualify

pilot_worker.WORKER_SECONDS = 29_000
pilot_worker.POST_SECONDS = 1_800

if __name__ == '__main__':
    pilot_worker.main()
