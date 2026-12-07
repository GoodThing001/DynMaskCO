"""Verify and publish the one recovered continuation archive and final report."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import time
import zipfile

from canonical_split_report import report
from canonical_split_runtime import read, write
from resume_contract import require


def finalize(attempt, *, clock=time.perf_counter):
    if (attempt/'delivery_close.json').exists():
        return read(attempt/'delivery_close.json')
    plan = read(attempt/'execution.json')
    info = read(attempt/'collection_receipt.json')
    timing = read(attempt/'recovery_clock.json')
    archive = attempt/'evidence.zip'
    recovered = Path(plan['paths']['local_recovered'])
    require(info['job']==plan['session'], 'archive belongs to another job')
    require(hashlib.sha256(archive.read_bytes()).hexdigest()==info['archive_sha256'],
            'downloaded archive differs')
    recovered.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='rbs02_',dir=recovered.parent) as temp:
        tmp = Path(temp)
        if not recovered.exists():
            staged = tmp/'recovered'
            with zipfile.ZipFile(archive) as z:
                z.extractall(staged)
            manifest = read(staged/'output_manifest.json')
            require(len(manifest)==info['files'] and all(
                hashlib.sha256((staged/n).read_bytes()).hexdigest()==h for n,h in manifest.items()),
                'downloaded member differs')
            staged.replace(recovered)
        require(read(recovered/'root'/'exit_receipt.json')['worker_exit']==info['worker_exit'],
                'archived exit receipt disagreement')
        dest = attempt/'report'
        if dest.exists():
            result = read(dest/'summary.json')
        else:
            result = report(plan,recovered,tmp/'report',identity_passed=info['identity_passed'],
                            numerical_exit=info['worker_exit'])
        extra = clock()-timing['local_snapshot_monotonic']
        activity = timing['activity_at_snapshot_s']+extra
        recovery = timing['recovery_upper_at_snapshot_s']+extra
        cumulative = timing['prior_wall_s']+activity
        require(extra>=0 and cumulative<=36000 and recovery<=timing['recovery_limit_s'],
                'final cumulative wall/recovery protection')
        if not dest.exists():
            (tmp/'report').replace(dest)
        write(attempt/'download_verification.json',
              dict(status='PASS',files=info['files'],source_identity_passed=info['identity_passed']))
        closed = dict(job=plan['session'],status=result['status'],decision=result['decision'],
            worker_exit=info['worker_exit'],valid_cells=result['valid_cells'],accounting=result['accounting']['status'],
            recovery='PASS' if info['identity_passed'] else 'NOT_COMPLETE',
            prior_wall_s=timing['prior_wall_s'],continuation_actual_s=activity,
            recovery_upper_s=recovery,cumulative_activity_s=cumulative,
            remaining_s=36000-cumulative,global_limit_s=36000,monitor='PAUSED',
            historical_attempt_status='NOT_COMPLETE',original_local_exit='UNKNOWN',original_remote_exit=125,
            clock_basis='continuous same-host submission through final report; remote overlap charged once',
            failure=result['failure'])
        write(attempt/'delivery_close.json',closed,new=True)
        return closed


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--attempt',type=Path,required=True)
    args = parser.parse_args(argv)
    return int(finalize(args.attempt)['status']!='COMPLETE')


if __name__=='__main__':
    raise SystemExit(main())

