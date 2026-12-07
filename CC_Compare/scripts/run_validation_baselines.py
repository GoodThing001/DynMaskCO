"""Delegate the fixed development-validation panel to the extension implementation."""
from pathlib import Path
import runpy
import sys

scripts = next(p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts' for p in Path(__file__).resolve().parents
               if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').is_file())
sys.path.insert(0, str(scripts))
from project_paths import EXTENSION_ROOT
sys.path.insert(0, str(EXTENSION_ROOT/'scripts/static_profit'))
runpy.run_path(str(EXTENSION_ROOT/'scripts/static_profit/run_validation_benchmarks.py'), run_name='__main__')
