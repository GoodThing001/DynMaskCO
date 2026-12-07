"""Independent GPU-mask revision; original r1 and all CPU sources stay intact."""
import os
from pathlib import Path
import sys
os.environ.update(CUBLAS_WORKSPACE_CONFIG=':4096:8',PYTHONDONTWRITEBYTECODE='1',JAX_PLATFORMS='cpu')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
import environment_v2
from rollout_gpu import rollout
environment_v2.rollout=rollout
import train_v2
original_source=train_v2.source_identity
def source_identity():
    source=original_source()
    source.update({p.relative_to(ROOT).as_posix():train_v2.sha(p) for p in Path(__file__).parent.glob('*.py')})
    return source
train_v2.source_identity=source_identity
from train_gpu import main
if __name__=='__main__':main()
