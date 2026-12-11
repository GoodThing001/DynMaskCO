"""Use the existing isolated CPU transport for the eighteen-customer diagnostic."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "diagnostic"))
import remote_run

remote_run.HERE = HERE
remote_run.ROOT = remote_run.host.ROOT.parent / "round165_route_groups"
if __name__ == "__main__":
    remote_run.main()
