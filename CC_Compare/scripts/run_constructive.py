"""Delegate to extension adapters; never contain a second implementation."""
from pathlib import Path
import runpy
import sys
root=next(p for p in Path(__file__).resolve().parents if (p/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/project_paths.py').exists())
entry=root/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/comparison_methods/run_construct.py'
sys.argv=[str(entry),*sys.argv[1:]]
runpy.run_path(str(entry),run_name='__main__')
