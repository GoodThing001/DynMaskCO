"""r2 proof serializer: compare native reward normalizer attributes by value."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from project_paths import configure_imports
configure_imports(('comparison_methods_v2','comparison_methods','static_profit'))
import train_v2
original_exact_equal=train_v2.exact_equal
def exact_equal(a,b):
    if type(a)!=type(b):return False
    if type(a).__module__=='routefinder.models.reward_normalization':
        return exact_equal(vars(a),vars(b))
    return original_exact_equal(a,b)
train_v2.exact_equal=exact_equal
if __name__=='__main__':
    args=sys.argv;folder=Path(args[args.index('--out')+1]);folder.parent.mkdir(parents=True,exist_ok=True)
    with folder.with_name(folder.name+'_resume_proof_revision.json').open('x',encoding='utf-8') as f:
        json.dump(dict(revision='r2-native-normalizer-value-comparison',source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),numeric_updates_unchanged=True),f,indent=2)
    from diagnose_repair_comparison_stage3 import main
    main()
