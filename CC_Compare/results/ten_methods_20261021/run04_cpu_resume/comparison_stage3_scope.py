"""Task whitelist around the isolated, immutable v2 numerical implementation."""
import importlib.util
import json
from pathlib import Path
import sys

def activate(root):
    path=Path(__file__).with_name('current_experiment_scope.py')
    spec=importlib.util.spec_from_file_location('stage3_current_access',path)
    access=importlib.util.module_from_spec(spec);sys.modules[spec.name]=access;spec.loader.exec_module(access)
    fold=json.loads((root/'C-VRP_Cold-chainVehicleRoutingProblem/results/static_delivery/publication_protocol_v1_preflight_20261021/geometry_folds.json').read_text())
    if isinstance(fold,dict):fold=fold.get('folds',fold)
    f=next(x for x in fold if x['fold']==0) if isinstance(fold,list) else fold['0']
    cases=f['train']
    assert len(cases)==38 and len(set(cases))==38
    scope=access.Scope('comparison-stage3-fold0-train',frozenset((0,'train',c.lower()) for c in cases),frozenset(['train','initialize','infer']))
    context=access.restricted_scope(scope);context.__enter__()
    import profit_core
    original=profit_core.ProfitTask
    class GuardedProfitTask(original):
        def __init__(self,case,*,fold,role,**kw):
            access.require_case(case,fold,role);access.require_operation('train')
            super().__init__(case,fold=fold,role=role,**kw)
        def initial(self,*a,**kw):
            access.require_operation('initialize');return super().initial(*a,**kw)
    profit_core.ProfitTask=GuardedProfitTask
    return access,context,cases
