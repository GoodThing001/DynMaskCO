"""CaDA v2a: correct the disclosed Adam pilot to author AdamW, from scratch."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports,WORKSPACE_ROOT as ROOT
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
import train_v2 as trainer

if '--method' not in sys.argv or sys.argv[sys.argv.index('--method')+1]!='CaDA':raise ValueError('CaDA-specific version')
trainer.RECIPES['CaDA']=dict(optimizer='AdamW',lr=3e-4,weight_decay=1e-6,
    source='100/trainer.py actual AdamW; 100/run.py lr=3e-4; fresh v2a, never warm-start the Adam pilot')
original=trainer.source_identity
def source_identity():
    d=original();d[Path(__file__).resolve().relative_to(ROOT).as_posix()]=trainer.sha(__file__);return d
trainer.source_identity=source_identity
if __name__=='__main__':trainer.main()
