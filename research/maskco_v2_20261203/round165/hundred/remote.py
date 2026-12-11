"""Submit or retrieve the registered hundred-customer start comparison."""
from functools import partial
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / "route_online"))
import launch as transport

runner = transport.remote_run
runner.HERE = HERE
runner.ROOT = transport.host.ROOT.parent / "round165_hundred"
runner.submit = partial(transport.launch,directory=HERE,session="hundred",
                        required=transport.host.ROOT.parent / "round165_kernel/scales01/strict100.so")
if __name__=="__main__":
    runner.main()
