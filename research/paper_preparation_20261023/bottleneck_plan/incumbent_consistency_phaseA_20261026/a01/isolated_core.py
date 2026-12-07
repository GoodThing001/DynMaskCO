"""Load only the independently built native artifact for this attempt."""
import importlib.util
from pathlib import Path
import sys
import sysconfig

OUT = Path(__file__).resolve().parent
artifact = OUT/'isolated_binding'/('_core'+sysconfig.get_config_var('EXT_SUFFIX'))
if 'scipy.optimize._highspy._core' in sys.modules:
    raise RuntimeError('The shared native binding is already imported')
spec = importlib.util.spec_from_file_location('_core', artifact)
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
if Path(core.__file__).resolve() != artifact.resolve():
    raise RuntimeError('Native import did not use the isolated artifact')
