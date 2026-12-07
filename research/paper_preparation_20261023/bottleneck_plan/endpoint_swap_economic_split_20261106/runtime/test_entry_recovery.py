"""Artificial checks through the actual plan, load receipt and collector entries."""
import contextlib
import datetime as dt
import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from canonical_split_runtime import LIMITS, Pools, read
from canonical_split_plan import TOKEN, activate, validate
from canonical_split_execute import collector, make_job, preflight_command
from canonical_split_entry import load
from canonical_split_report import report


def check():
    package = Path(__file__).resolve().parent.parent
    project = package.parents[3]
    draft = read(package / 'plan_DISABLED.json')
    scope = read(package / 'scope_DISABLED.json')
    assert validate(draft) == 'PASS_LOCAL_ENDPOINT_SWAP_SPLIT_304_PLAN'
    assert len(draft['cells']) == 304 and len(scope['artifacts']) == 1
    assert scope['artifacts'][0]['path'].endswith('/f0_r0/checkpoint/checkpoint.json')
    with zipfile.ZipFile(package / 'payload_DISABLED.zip') as payload:
        names = payload.namelist()
        assert 'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit/swap_split_core.py' in names
        assert sum(n.endswith('.txt') and '/vrptwq_instances/' in n for n in names) == 38
    runtime = dict(cpu=0, gpu_index=0, gpu_uuid='ARTIFICIAL', threads=1, shared=True)
    start = dt.datetime.fromisoformat('2026-11-06T01:26:37.912986+00:00')
    plan, active = activate(draft, scope, authorization=TOKEN, runtime=runtime,
                            preparation_actual_s=100.0, start=start)
    job = make_job(plan)
    assert '\r' not in job and '/_ess01r/w/' in job
    assert '/_ess01r/w' in preflight_command(plan)
    assert active['status'] == 'ACTIVE_ACCESS_POLICY'

    short = project / '_ess01_fixture'
    short.mkdir(exist_ok=True)
    assert short.resolve().is_relative_to(project.resolve())
    with tempfile.TemporaryDirectory(dir=short) as temporary:
        root = Path(temporary)
        out = root / 'failed_load'
        out.mkdir()
        quota = Pools(LIMITS)
        ledger = dict(load_sessions=0, load_seconds=0.0)
        @contextlib.contextmanager
        def fail_load(*args):
            raise RuntimeError('artificial load failure')
            yield
        with patch('canonical_split_entry.protection', fail_load):
            try:
                load(dict(id='f0_r0'), quota, out, float('inf'), ledger)
            except RuntimeError as exc:
                assert str(exc) == 'artificial load failure'
            else:
                raise AssertionError('load failure not propagated')
        saved = read(out / 'loads/f0_r0.json')
        assert saved['status'] == 'FAILED' and 'artificial load failure' in saved['error']
        assert ledger['load_sessions'] == 1 and ledger['load_seconds'] >= 0

        remote = root / 'remote'
        workspace = remote / 'w'
        outputs = remote / 'outputs'
        workspace.mkdir(parents=True)
        outputs.mkdir()
        (workspace / 'source.txt').write_text('source', encoding='utf-8')
        manifest = {'source.txt': hashlib.sha256(b'source').hexdigest()}
        (workspace / 'payload_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        (outputs / 'progress.json').write_text('{"status":"FINAL"}', encoding='utf-8')
        (remote / 'run.exit').write_text('1', encoding='utf-8')
        fake = dict(paths=dict(plan['paths']))
        fake['paths'].update(root=str(remote), workspace=str(workspace), outputs=str(outputs),
                             recovery=str(remote / 'recovery01'),
                             manifest=str(workspace / 'payload_manifest.json'))
        exec(collector(fake), {})
        archive = remote / 'recovery01/evidence.zip'
        with zipfile.ZipFile(archive) as bundle:
            assert bundle.read('outputs/progress.json') == b'{"status":"FINAL"}'
            assert bundle.read('root/run.exit') == b'1'
        (outputs / 'progress.json').write_text('{"status":"CHANGED"}', encoding='utf-8')
        downloaded = root / 'downloaded.zip'
        shutil.copyfile(archive, downloaded)
        recovered = root / 'recovered'
        with zipfile.ZipFile(downloaded) as bundle:
            bundle.extractall(recovered)
        assert (recovered / 'outputs/progress.json').read_text(encoding='utf-8') == '{"status":"FINAL"}'
        result = report(plan, recovered, root / 'report', identity_passed=True, numerical_exit=1)
        assert result['status'] == 'NOT_COMPLETE'
    print('PASS actual disabled entry, f0 load failure receipt, final pack/download snapshot, incomplete recovery report')


if __name__ == '__main__':
    check()
