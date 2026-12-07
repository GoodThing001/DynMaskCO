"""Artificial inherited-search ownership and one post-audit call."""
from pathlib import Path
import tempfile

from canonical_split_entry import inherit_c
from canonical_split_runtime import write,read


def test_inherit(project):
    with tempfile.TemporaryDirectory(prefix='_rds02_inherit_',dir=project) as td:
        root=Path(td);source=root/'inherited/attempt01/C';source.mkdir(parents=True)
        out=root/'outputs';(out/'cells').mkdir(parents=True)
        cell=dict(id='RDS_f0_r101_8300_C',case='r101',search_seed=8300)
        write(source/'identity.json',dict(cell,checkpoint_id='f0_r0'),new=True)
        write(source/'terminal.json.gz',dict(failure=None,selected_incumbent_in_budget=True,
            timing=dict(budget_s=60,search_finished_s=60.00383238680661),history=[]),new=True)
        class Backend:
            calls=0
            def audit(self,cell,result,quota,out):
                self.calls+=1
                assert result['timing']['search_finished_s']==60.00383238680661
                return dict(id=cell['id'],status='COMPLETE')
        backend=Backend()
        plan=dict(cells=[cell],paths=dict(workspace=str(root)),history=dict(old_C_cost=dict(core_strict=3)))
        result=inherit_c(plan,out,backend,None)
        assert result['status']=='COMPLETE' and backend.calls==1
        assert read(out/'inherited_C.json')['original_search_finished_s']==60.00383238680661
        try:inherit_c(plan,out,backend,None)
        except FileExistsError:pass
        else:raise AssertionError('inherited C may not be copied and audited twice')
        assert backend.calls==1


if __name__=='__main__':
    test_inherit(Path(__file__).resolve().parents[5])
    print('PASS_ATTEMPT02_INHERITED_C_ONCE')
