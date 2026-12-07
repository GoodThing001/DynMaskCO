"""Artificial owned-worker exit confirmation and single recovery handoff."""
import io
from pathlib import Path
import tempfile
from unittest.mock import patch

from canonical_split_execute import recover_failure


class Connection:
    def get_transport(self): return self
    def is_active(self): return True


class SFTP:
    def __init__(self): self.exited = False
    def open(self, path):
        if not self.exited: raise FileNotFoundError(path)
        return io.BytesIO(b'124')
    def stat(self, path): return object()


class Transport:
    def __init__(self, sftp): self.sftp, self.commands = sftp, []
    def remote_exec(self, connection, command):
        self.commands.append(command)
        if 'tmux send-keys' in command: self.sftp.exited = True


def test_recovery():
    with tempfile.TemporaryDirectory(prefix='_rds02_recovery_', dir=Path(__file__).resolve().parents[5]) as td:
        attempt = Path(td); sftp = SFTP(); shared = type('Shared', (), {})()
        shared.transport = Transport(sftp)
        plan = dict(paths=dict(root='/owned/attempt02'), session='owned_attempt02',
                    delivery_deadline_utc='2099-01-01T00:00:00+00:00')
        with patch('canonical_split_execute.finish_delivery', return_value=1) as deliver:
            assert recover_failure(plan, attempt, shared, Connection(), sftp, True) == 1
            deliver.assert_called_once()
            assert deliver.call_args.args[-1] == 124
        assert len(shared.transport.commands) == 1
        assert 'tmux send-keys -t owned_attempt02 C-c' == shared.transport.commands[0]


if __name__ == '__main__':
    test_recovery()
    print('PASS_ATTEMPT02_OWNED_FAILURE_RECOVERY')
