"""Prepare the isolated continuation entry without opening numerical data."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = ROOT/'C-VRP_Cold-chainVehicleRoutingProblem/scripts/static_profit'
DEST = HERE/'prepared'


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError('source binding differs: ' + before[:80])
    return text.replace(before, after)


def main():
    worker = (SOURCE/'terminal_sequence_worker.py').read_text(encoding='utf-8')
    worker = replace(worker, 'from terminal_sequence_accounting import Quota',
        'from terminal_sequence_resume_accounting import Quota\nfrom terminal_sequence_resume_support import Continuation, IntegrationProofs, write_completion')
    worker = replace(worker, 'def integrate(plan,predictor,quota,out,ledger,deadline,context):',
        'def integrate(plan,predictor,quota,out,ledger,deadline,context,inherited):')
    worker = replace(worker, "quota.mode('prep');proof=[];p=policy.initialize(9100)",
        "quota.mode('prep');records=IntegrationProofs(out,inherited,save);proof=records.proofs;p=policy.initialize(9100)")
    worker = replace(worker, "    for row in plan['integration_contexts']:\n        task=ProfitTask", 
        "    for row in plan['integration_contexts']:\n        if records.contains(row['case']):continue\n        task=ProfitTask")
    worker = replace(worker, '        proof.append(dict(case=row[\'case\']',
        '        records.record(dict(case=row[\'case\']')
    worker = replace(worker,
        "        save(out/'integration_equivalence.json',dict(status='IN_PROGRESS',contexts=proof))\n    save(out/'integration_equivalence.json',dict(status='PASS_4_CONTEXTS_8_REBUILDS',contexts=proof))",
        '    records.finish(ledger)')
    worker = replace(worker,
        'def panel(stage,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,context):',
        'def panel(stage,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,context,budget):')
    worker = replace(worker, "with protection(5400-ledger['post_seconds'],deadline)",
        "with protection(budget.remaining('post',ledger),deadline)")
    worker = replace(worker,
        "        loaded[name]=p",
        "        if any(not np.array_equal(state[part][k],heads[name]['optimizer'][part][k]) for part in ('m','v') for k in policy.KEYS):raise ValueError('exported optimizer differs')\n        if meta!=dict(head_metadata(name,heads[name]),updates=stage):raise ValueError('exported metadata or RNG differs')\n        loaded[name]=p")
    start = worker.index('    ledger=dict(', worker.index('def run(plan,out):'))
    end = worker.index("    heads={};context={};stage='admission'", start)
    worker = worker[:start] + (
        "    budget=Continuation(plan);ledger=budget.ledger()\n"
        "    quota=Quota(ledger);budget.restore_quota(quota)\n"
        "    progress=progress_recorder(out,begin);guard=CapacityGuard(out,deadline);telemetry=None;gpu_start=None\n"
        "    write_completion(out/'continuation_origin.json',dict(historical_status=budget.old['status'],historical_error=budget.old['error'],historical_ledger=budget.initial_ledger,historical_quota=budget.old['quota'],historical_budget=budget.delivery))\n"
    ) + worker[end:]
    worker = replace(worker, '            waiting=time.perf_counter()',
        "            waiting=time.perf_counter();wait_allowance=budget.remaining('wait',ledger)")
    worker = replace(worker, "if time.perf_counter()-waiting>=1800:",
        "if time.perf_counter()-waiting>=wait_allowance:")
    worker = replace(worker, "time.sleep(min(60,1800-(time.perf_counter()-waiting)))",
        "time.sleep(min(60,wait_allowance-(time.perf_counter()-waiting)))")
    worker = replace(worker, "ledger['resource_wait_seconds']=time.perf_counter()-waiting",
        "ledger['resource_wait_seconds']+=time.perf_counter()-waiting")
    wait_start = worker.index('            while True:', worker.index('wait_allowance='))
    wait_end = worker.index('            telemetry=Telemetry(', wait_start)
    wait_text = worker[wait_start:wait_end]
    loop, charge = wait_text.rsplit("            ledger['resource_wait_seconds']", 1)
    worker = worker[:wait_start] + '            try:\n' + ''.join(
        '    '+line if line.strip() else line for line in loop.splitlines(keepends=True)
    ) + "            finally:\n                ledger['resource_wait_seconds']" + charge + worker[wait_end:]
    worker = replace(worker, 'with protection(28800,deadline):',
        'with protection(budget.gpu_remaining(),deadline):')
    worker = replace(worker, 'with protection(1800,deadline):',
        "with protection(budget.remaining('load',ledger),deadline):")
    worker = replace(worker, 'integrate(plan,predictor,quota,out,ledger,deadline,context)',
        "integrate(plan,predictor,quota,out,ledger,deadline,context,budget.integration['contexts'])")
    worker = replace(worker,
        "                    stage='environment_preparation';start=time.perf_counter()",
        "                    stage='environment_preparation';start=time.perf_counter();environment_allowance=budget.remaining('environment',ledger)")
    worker = replace(worker,
        "with protection(3600,deadline):envs,heats,tasks=prepare_environments(plan,predictor,quota,out,ledger,min(start+3600,deadline),context)",
        "with protection(environment_allowance,deadline):envs,heats,tasks=prepare_environments(plan,predictor,quota,out,ledger,min(start+environment_allowance,deadline),context)")
    worker = replace(worker, "remaining=10800-ledger['training_seconds']",
        "remaining=budget.remaining('training',ledger)")
    worker = replace(worker,
        'report=panel(target,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,context)',
        'report=panel(target,predictor,heads,quota,out,ledger,deadline,progress,telemetry,plan,context,budget)')
    worker = worker.replace('worker_wall_seconds=time.perf_counter()-begin',
        'worker_wall_seconds=budget.cumulative_worker(time.perf_counter()-begin)')
    worker = worker.replace('GPU_allocated_seconds=time.perf_counter()-gpu_start',
        'GPU_allocated_seconds=budget.cumulative_gpu(time.perf_counter()-gpu_start)')
    worker = replace(worker,
        'GPU_allocated_seconds=None if gpu_start is None else time.perf_counter()-gpu_start',
        "GPU_allocated_seconds=budget.cumulative_gpu(0. if gpu_start is None else time.perf_counter()-gpu_start)")
    worker = worker.replace("save(out/'completion.json',", "write_completion(out/'completion.json',")
    worker = replace(worker,
        "    args=parser.parse_args()",
        "    parser.add_argument('--check-only',action='store_true')\n    args=parser.parse_args()")
    worker = replace(worker,
        "    plan=read(args.plan);bind_cpu(plan['runtime']['cpu']);args.out.mkdir(parents=True,exist_ok=False);run(plan,args.out)",
        "    plan=read(args.plan);continuation=Continuation(plan)\n    check=continuation.validate(matrix,require_authorized=not args.check_only);continuation.validate_server_paths()\n    if args.check_only:\n        print(json.dumps(check));return\n    bind_cpu(plan['runtime']['cpu']);args.out.mkdir(parents=True,exist_ok=False);run(plan,args.out)")
    accounting = (SOURCE/'terminal_sequence_accounting.py').read_text(encoding='utf-8')
    accounting = accounting.replace('33800', '33802')
    DEST.mkdir(exist_ok=True)
    (DEST/'terminal_sequence_resume_worker.py').write_bytes(worker.encode('utf-8'))
    (DEST/'terminal_sequence_resume_accounting.py').write_bytes(accounting.encode('utf-8'))


if __name__ == '__main__':
    main()
