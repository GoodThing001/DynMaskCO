"""One authorized continuation from the failed integration attempt."""
import copy
import datetime as dt
import json
import math
from pathlib import Path

CASES = ('r101', 'r201', 'rc101', 'rc201')
AUTHORIZATION = 'AUTHORIZED_TERMINAL_SEQUENCE_ONE_CONTINUATION'
ENGINEERING_REVIEW_UPPER_S = 3600.
PHASES = {'load': ('load_seconds', 'load_s'),
          'wait': ('resource_wait_seconds', 'wait_s'),
          'environment': ('environment_seconds', 'environment_s'),
          'training': ('training_seconds', 'training_s'),
          'post': ('post_seconds', 'post_s')}
EXPECTED_LIMITS = dict(prep_strict=200000000, core_strict=600000000,
    post_closing_strict=8000000, independent=8000000, total=816000000,
    cell_core_strict=30000000, rebuild_strict=50000, forwards=450000,
    training_runs=4, parameter_updates=4096, training_sequences=32768,
    training_actions=327680, offline_rebuilds=33802, environment_baselines=1024,
    integration_rebuilds=10, online_cells=144, end_to_end_s=43200,
    implementation_s=10800, load_s=1800, wait_s=1800, environment_s=3600,
    training_s=10800, online_s=8640, post_s=5400, GPU_s=28800,
    RSS_gib=4, output_gib=10)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def utc(value):
    result = dt.datetime.fromisoformat(value)
    if result.utcoffset() != dt.timedelta(0):
        raise ValueError('UTC timestamp required')
    return result


def validate_runtime(runtime):
    for name in ('cpu','gpu_index'):
        if type(runtime[name]) is not int or runtime[name] < 0:
            raise ValueError('nonnegative runtime index required: '+name)
    if runtime['threads'] != 1 or runtime['shared'] is not True or not runtime['gpu_uuid']:
        raise ValueError('single-thread shared runtime with GPU identity required')


def make_plan(original, delivery, workspace, active_start_utc, prelaunch_seconds,
              runtime, *, authorized=False):
    validate_runtime(runtime)
    start = utc(active_start_utc)
    plan = copy.deepcopy(original)
    end = start + dt.timedelta(seconds=43200-delivery['end_to_end_s']-ENGINEERING_REVIEW_UPPER_S)
    implementation = start + dt.timedelta(
        seconds=10800-delivery['implementation_integration_upper_s']-ENGINEERING_REVIEW_UPPER_S)
    plan.update(workspace=str(workspace),
        authorization=AUTHORIZATION if authorized else 'PREPARED_NOT_AUTHORIZED',
        budget_start_utc=active_start_utc, deadline_utc=end.isoformat(),
        worker_deadline_utc=(end-dt.timedelta(seconds=600)).isoformat(),
        implementation_deadline_utc=implementation.isoformat(),
        limits=dict(EXPECTED_LIMITS), runtime=copy.deepcopy(runtime),
        continuation=dict(completion_file='inherited/completion.json',
            delivery_file='inherited/delivery_accounting.json',
            integration_file='inherited/integration_equivalence.json',
            original_plan_file='inherited/execution.json',
            active_start_utc=active_start_utc,
            engineering_review_upper_s=ENGINEERING_REVIEW_UPPER_S,
            prelaunch_seconds=dict(prelaunch_seconds)))
    return plan


class Continuation:
    def __init__(self, plan):
        self.plan = plan
        self.workspace = Path(plan['workspace'])
        spec = plan['continuation']
        self.old = read(self.workspace / spec['completion_file'])
        self.delivery = read(self.workspace / spec['delivery_file'])
        self.integration = read(self.workspace / spec['integration_file'])
        self.original_plan = read(self.workspace / spec['original_plan_file'])
        self.initial_ledger = copy.deepcopy(self.old['ledger'])
        self.prelaunch = dict(spec['prelaunch_seconds'])
        if self.old['status'] != 'NOT_COMPLETE' or self.old['phase'] != 'load_and_integration':
            raise ValueError('expected failed integration origin')
        if self.delivery['status'] != 'PASS_SAVED_AGGREGATE_ACCOUNTING':
            raise ValueError('saved aggregate accounting required')
        if any(self.initial_ledger[k] != 0 for k in (
            'training_runs_started', 'parameter_update_attempts',
            'parameter_updates_complete', 'training_sequences_started',
            'training_sequences_audited', 'environments_complete',
            'search_units_started', 'search_units_complete')):
            raise ValueError('this entry resumes integration only')
        for key, value in self.delivery['ledger'].items():
            if self.initial_ledger[key] != value:
                raise ValueError('historical ledgers differ: ' + key)
        for key, value in self.delivery['aggregate_pools'].items():
            if self.old['quota'][key] != value:
                raise ValueError('historical pool differs: ' + key)
        if (self.initial_ledger['offline_rebuilds_started'],
            self.initial_ledger['offline_rebuilds_complete'],
            self.initial_ledger['integration_policy_calls']) != (4, 4, 20):
            raise ValueError('expected four spent integration rebuilds')
        proofs = self.integration['contexts']
        if len(proofs) != 1 or proofs[0]['case'] != 'r101' or proofs[0]['status'] != 'PASS_ROUTES_AMOUNTS_RNG':
            raise ValueError('only the persisted r101 proof can be inherited')
        if self.old['quota'].get('first_failure') or self.old['quota']['rebuild_active']:
            raise ValueError('origin quota cannot be reopened')
        for key in ('load', 'wait', 'environment', 'training', 'post', 'GPU'):
            value = self.prelaunch[key]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError('prelaunch measured seconds required: ' + key)

    def ledger(self):
        ledger = copy.deepcopy(self.initial_ledger)
        for phase, (field, _) in PHASES.items():
            ledger[field] += self.prelaunch[phase]
        return ledger

    def restore_quota(self, quota):
        q = self.old['quota']
        quota.prep = q['prep_strict']; quota.core = q['core_strict']
        quota.post_requests = q['post_closing_strict']; quota.independent = q['independent']
        quota.forwards = q['forward_attempts']; quota.domain = q['domain']
        quota.phase = q['phase']; quota.rebuild_id = q['rebuild_id']
        quota.rebuild_requests = q['rebuild_requests']
        quota.max_rebuild_requests = q['max_rebuild_strict']
        quota.cells.update(q['logical_cells']); quota.merged.update(q['merged_children'])
        quota.operations.update(q['operations'])
        if quota.ledger['maskco_forwards'] != quota.forwards:
            raise ValueError('forward ledger differs')
        quota.check_total()

    def historical_charge(self, phase):
        special = {'post': 'post_recovery_report_upper_s', 'GPU': 'GPU_upper_s'}
        if phase in special:
            return self.delivery[special[phase]]
        return self.initial_ledger[PHASES[phase][0]]

    def remaining(self, phase, ledger):
        field, limit = PHASES[phase]
        new = ledger[field] - self.initial_ledger[field]
        if new < -1e-9:
            raise ValueError('cumulative phase time was reset: ' + phase)
        return (self.plan['limits'][limit] - self.historical_charge(phase)
                - max(0., new))

    def gpu_remaining(self):
        return self.plan['limits']['GPU_s'] - self.historical_charge('GPU') - self.prelaunch['GPU']

    def cumulative_gpu(self, current):
        return self.initial_ledger['GPU_allocated_seconds'] + self.prelaunch['GPU'] + current

    def cumulative_worker(self, current):
        return self.initial_ledger['worker_wall_seconds'] + current

    def validate(self, matrix, *, require_authorized=False, now=None):
        plan = self.plan
        validate_runtime(plan['runtime'])
        if require_authorized and plan['authorization'] != AUTHORIZATION:
            raise ValueError('explicit continuation authorization required')
        if plan['limits'] != EXPECTED_LIMITS:
            raise ValueError('only 10 integration / 33802 total rebuilds are amended')
        if plan['continuation']['engineering_review_upper_s'] != ENGINEERING_REVIEW_UPPER_S:
            raise ValueError('engineering review time must be charged')
        for key in ('checkpoint_reference', 'frozen_digest', 'integration_contexts',
                    'source_files', 'source_counts', 'architecture', 'training',
                    'gates', 'base_budget', 'additional_small_policy_training_runs',
                    'additional_validation', 'monitor'):
            if plan[key] != self.original_plan[key]:
                raise ValueError('original numerical contract differs: ' + key)
        if plan['locked_matrices'] != dict(development512=matrix(512), final1024=matrix(1024)):
            raise ValueError('locked matrices differ')
        if [x['case'] for x in plan['integration_contexts']] != list(CASES):
            raise ValueError('four original integration contexts required')
        expected = self.integration['contexts'][0]
        source = plan['integration_contexts'][0]
        if source['case'] != expected['case']:
            raise ValueError('inherited context differs')
        start = utc(plan['continuation']['active_start_utc'])
        final = utc(plan['deadline_utc'])
        implementation = utc(plan['implementation_deadline_utc'])
        worker = utc(plan['worker_deadline_utc'])
        if abs((final-start).total_seconds() -
               (43200-self.delivery['end_to_end_s']-ENGINEERING_REVIEW_UPPER_S)) > 1e-5:
            raise ValueError('end-to-end allowance was reset')
        if abs((implementation-start).total_seconds() -
               (10800-self.delivery['implementation_integration_upper_s']-ENGINEERING_REVIEW_UPPER_S)) > 1e-5:
            raise ValueError('implementation allowance was reset')
        if not start < worker < final or (final-worker).total_seconds() < 600:
            raise ValueError('worker must leave at least 600s for delivery')
        now = dt.datetime.now(dt.timezone.utc) if now is None else now
        if now < start:
            raise ValueError('active start cannot be in the future')
        if now >= min(worker, implementation):
            raise ValueError('continuation deadline expired')
        for phase in PHASES:
            if self.remaining(phase, self.initial_ledger) <= 0:
                raise ValueError('phase exhausted before start: ' + phase)
        if self.gpu_remaining() <= 0:
            raise ValueError('GPU allowance exhausted')
        for name in ('scope.json', 'sources.json', 'environment_plan.json'):
            if not (self.workspace/name).is_file():
                raise ValueError('workspace file missing: ' + name)
        return dict(status='PASS_CONTINUATION_ENTRY', histories_inherited=1,
                    remaining_integration_cases=list(CASES[1:]),
                    historical_pools=self.delivery['aggregate_pools'],
                    numerical_calls=0)

    def validate_server_paths(self):
        checkpoint = Path(self.plan['checkpoint_reference']['remote_directory'])
        for name in self.plan['checkpoint_reference']['files']:
            if not (checkpoint/name).is_file():
                raise ValueError('checkpoint path missing: ' + str(checkpoint/name))
        for source in self.plan['source_files']:
            if not Path(source['remote_path']).is_file():
                raise ValueError('archived source path missing: ' + source['remote_path'])


class IntegrationProofs:
    def __init__(self, out, inherited, save):
        self.out, self.save = Path(out), save
        self.proofs = list(copy.deepcopy(inherited))
        for proof in self.proofs:
            self.save(self.out/('integration_equivalence_'+proof['case']+'.json'), proof)

    def contains(self, case):
        return any(x['case'] == case for x in self.proofs)

    def record(self, proof):
        if self.contains(proof['case']):
            raise ValueError('integration proof already recorded')
        self.save(self.out/('integration_equivalence_'+proof['case']+'.json'), proof)
        self.proofs.append(proof)

    def finish(self, ledger):
        if [p['case'] for p in self.proofs] != list(CASES):
            raise ValueError('integration not complete')
        if ledger['offline_rebuilds_started'] != 10 or ledger['offline_rebuilds_complete'] != 10:
            raise ValueError('ten cumulative integration rebuilds required')
        self.save(self.out/'integration_equivalence.json', dict(
            status='PASS_4_CONTEXTS_10_CUMULATIVE_REBUILDS', contexts=self.proofs,
            cumulative_rebuilds=10, inherited_contexts=1, new_contexts=3))


def write_completion(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                    allow_nan=False), encoding='utf-8')
