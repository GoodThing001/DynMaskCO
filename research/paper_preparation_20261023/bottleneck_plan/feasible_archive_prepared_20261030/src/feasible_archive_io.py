"""Explicit execution paths, append records and separate request pools."""
from pathlib import Path, PurePosixPath, PureWindowsPath
import json
import subprocess


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value, *, new=False):
    path = Path(path)
    with path.open('x' if new else 'w', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def append(path, value):
    with Path(path).open('a', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')
        stream.flush()


def binding(plan):
    paths = {k: (PureWindowsPath(v) if PureWindowsPath(v).drive else PurePosixPath(v))
             for k in ('root', 'workspace', 'outputs', 'manifest', 'recovery') if (v := plan['paths'][k])}
    if not all(p.is_absolute() for p in paths.values()):
        raise ValueError('absolute transport paths required')
    if paths['manifest'].parent != paths['workspace'] or paths['outputs'].parent != paths['root']:
        raise ValueError('workspace/manifest/outputs binding differs')
    if paths['recovery'] in (paths['workspace'], paths['outputs']):
        raise ValueError('independent recovery location required')
    return {k: str(v) for k, v in paths.items()}


def checked(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


class CellJournal:
    def __init__(self, out):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=False)
        for name in ('cells', 'candidates', 'diagnostics'):
            (self.out / name).mkdir()
        write(self.out / 'state.json', dict(status='STARTED', completed=[], starts=0), new=True)

    def begin(self, cell):
        state = read(self.out / 'state.json')
        if cell['id'] in state['completed'] or (self.out / 'cells' / (cell['id'] + '.json')).exists():
            raise ValueError('completed cell cannot be restarted')
        if state.get('active') or state.get('failure') or state['starts'] >= 60:
            raise ValueError('active, failed or exhausted campaign')
        state.update(active=cell['id'], starts=state['starts'] + 1)
        write(self.out / 'state.json', state)
        append(self.out / 'progress.jsonl', dict(event='begin', cell=cell))

    def complete(self, cell, result):
        write(self.out / 'cells' / (cell['id'] + '.json'), result, new=True)
        state = read(self.out / 'state.json')
        if state.get('active') != cell['id']:
            raise ValueError('completion identity differs')
        state['completed'].append(cell['id']); state['active'] = None
        write(self.out / 'state.json', state)
        append(self.out / 'progress.jsonl', dict(event='complete', id=cell['id']))

    def fail(self, error):
        state = read(self.out / 'state.json')
        state.update(status='NOT_COMPLETE', failure=str(error))
        write(self.out / 'state.json', state)
        append(self.out / 'progress.jsonl', dict(event='failure', error=str(error)))


