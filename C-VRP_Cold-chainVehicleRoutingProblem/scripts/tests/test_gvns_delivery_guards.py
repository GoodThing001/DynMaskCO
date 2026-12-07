"""Post-failure metadata-only delivery and cutoff checks, no real instance."""
import ast
from pathlib import Path
import unittest
from unittest.mock import patch
import project_paths
import gvns_framework as old
from gvns_deadline_guard import DeadlineCheckedGVNS

def exercise(cls):
    clock=[0.]
    def neighbors(routes,kind,counters):
        if kind=='two_opt_star':yield (('B',),)
    def oracle(routes):
        if routes==(('B',),):clock[0]=60.001
        return dict(net_benefit_U=0 if routes==(('A',),) else -1)
    engine=cls(oracle,lambda r:dict(net_benefit_U=0,independently_audited=True),now=lambda:clock[0],neighbors=neighbors)
    engine.initialize((('A',),))
    try:engine.vnd(engine.current)
    except old.Cutoff:pass
    return engine

class DeliveryGuards(unittest.TestCase):
    def test_registered_v1_boundary_defect_is_explicitly_preserved(self):
        engine=exercise(old.GVNS)
        self.assertEqual(len(engine.local_optima),1)
        self.assertGreater(engine.local_optima[0]['elapsed_s'],60)
        self.assertEqual(engine.best.routes,(('A',),))  # No fabricated late profit.

    def test_prospective_guard_rejects_late_last_nonimproving_oracle(self):
        engine=exercise(DeadlineCheckedGVNS)
        self.assertFalse(engine.local_optima);self.assertTrue(engine.scans[-1]['truncated'])
        self.assertFalse(engine.scans[-1]['complete']);self.assertEqual(engine.best.routes,(('A',),))

    def test_layout_failure_and_repaired_tree_without_instance_files(self):
        root=Path('D:/abstract-layout-metadata-only');ext=root/'C-VRP_Cold-chainVehicleRoutingProblem';scripts=ext/'scripts'
        present={root,ext,scripts}
        with patch.object(Path,'is_dir',lambda p:p in present):
            with patch.object(project_paths,'WORKSPACE_ROOT',root),patch.object(project_paths,'EXTENSION_ROOT',ext),patch.object(project_paths,'SCRIPTS_ROOT',scripts),patch.object(project_paths,'MASKCO_ROOT',root/'MASKCO_code'):
                with self.assertRaises(project_paths.ProjectLayoutError):project_paths.validate_layout()
                present.add(root/'MASKCO_code')
                for part in ('models','training','helpers','modules','decoding'):present.add(root/'MASKCO_code'/part)
                self.assertEqual(len(project_paths.validate_layout()),9)

    def test_packaging_repair_includes_readonly_upstream_and_prelaunch_check(self):
        path=Path(__file__).resolve().parents[2]/'tools/gvns_qualification_remote.py'
        source=path.read_text(encoding='utf-8');ast.parse(source)
        self.assertIn("files+=list((b.ROOT/'MASKCO_code').rglob('*.py'))",source)
        self.assertIn('layout_contract_validated_before_launch=True',source)
        self.assertLess(source.index('layout_contract_validated_before_launch=True'),source.index("tmux new-session -d"))

if __name__=='__main__':unittest.main()
