"""Bind this process to the qualified isolated native artifact."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
identity=json.loads((root/'inputs/stage_A_identity.json').read_text(encoding='utf-8'))
artifact=Path(identity['artifact'])
if 'scipy.optimize._highspy._core' in sys.modules:
    raise RuntimeError('Shared native core imported before isolated mapping')
if hashlib.sha256(artifact.read_bytes()).hexdigest()!=identity['sha256']:
    raise ValueError('Qualified isolated binding artifact changed')
spec=importlib.util.spec_from_file_location('_core',artifact)
core=importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)
if Path(core.__file__).resolve()!=artifact.resolve():
    raise RuntimeError('Unexpected native import origin')
sys.modules['scipy.optimize._highspy._core']=core
