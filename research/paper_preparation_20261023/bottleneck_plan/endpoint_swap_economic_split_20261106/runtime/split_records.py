"""Typed local cell records: exclusive creation, progress replacement, read-only recovery."""
import json
import gzip
import os
from pathlib import Path


def read_json(path):
    path = Path(path)
    if path.suffix == '.gz':
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            return json.load(f)
    return json.loads(path.read_text(encoding='utf-8'))


class CellRecorder:
    def __init__(self, directory, identity):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=False)
        self.identity = identity
        self._write('identity.json', identity, exclusive=True)

    def _write(self, name, value, *, exclusive=False):
        text = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
        path = self.directory / name
        def stream(target, mode):
            if name.endswith('.gz'):
                return gzip.open(target, mode + 't', encoding='utf-8', newline='\n')
            return target.open(mode, encoding='utf-8', newline='\n')
        if exclusive:
            with stream(path, 'x') as f:
                f.write(text)
        else:
            temporary = path.with_suffix('.pending')
            with stream(temporary, 'w') as f:
                f.write(text)
            os.replace(temporary, path)

    def event(self, event):
        with gzip.open(self.directory / 'events.jsonl.gz', 'at', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + '\n')

    def progress(self, history, *, status, split_count, consumption):
        self._write('progress.json', dict(identity=self.identity, status=status,
                    history=history, incumbent=history[-1] if history else None,
                    split_count=split_count, consumption=consumption))

    def finish(self, result):
        self._write('terminal.json.gz', result, exclusive=True)

    def fail(self, error, history, *, split_count, consumption):
        state = dict(status='FAILED', error=error, identity=self.identity, history=history,
                     incumbent=history[-1] if history else None, split_count=split_count,
                     consumption=consumption)
        self._write('failure.json.gz', state)
        self.progress(history, status='FAILED', split_count=split_count,
                      consumption=consumption)

    @staticmethod
    def recover(directory):
        """Recover saved evidence only; never resume a 60-second numerical trajectory."""
        directory = Path(directory)
        identity = read_json(directory / 'identity.json')
        result = dict(identity=identity, progress=read_json(directory / 'progress.json'))
        for name in ('terminal', 'failure'):
            path = directory / (name + '.json.gz')
            result[name] = read_json(path) if path.exists() else None
        if result['progress']['identity'] != identity:
            raise ValueError('record identity mismatch')
        return result
