"""Read-only run01 embeddings and freshly initialized six-head fitting."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np

from economic_action_runtime import CASES, save, logprob, read_positions, archived_metrics, finish_p1


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def verify_cache_source(plan):
    """Check existing extraction provenance before fitting; never recompute it."""
    reuse = plan['cache_reuse']; root = Path(reuse['path'])
    for name, expected in reuse['files'].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != expected:
            raise ValueError('run01 cache/source identity mismatch: ' + name)
    original = read(root / 'workspace/execution.json')
    if original['contexts'] != plan['contexts'] or original['checkpoint_reference'] != plan['checkpoint_reference']:
        raise ValueError('run01 context/checkpoint mapping changed')
    if original['fitting'] != plan['fitting'] or original['deterministic_rules'] != plan['deterministic_rules']:
        raise ValueError('head recipe changed')
    frozen = read(root / 'outputs/P1/frozen_identity.json')
    identity = read(root / 'outputs/P1/identity_readout_checks.json')
    extraction = read(root / 'outputs/P1/extraction.json')
    events = [json.loads(s) for s in (root / 'outputs/P1/cache_extraction.jsonl').read_text().splitlines()]
    contexts = plan['contexts']
    if (frozen['id'], frozen['seed'], frozen['steps'], frozen['files'], frozen['optimizer_read']) != (
            'f0_r0', 2000, 1440, plan['checkpoint_reference']['files'], False):
        raise ValueError('inherited f0_r0 identity changed')
    if extraction['full_forwards'] != 16 or extraction['extra_warmup'] != 0 or not identity['passed'] or identity['forwards'] != 16:
        raise ValueError('original sixteen extraction/identity checks incomplete')
    if [r['context'] for r in events] != [c['id'] for c in contexts] or [r['full_forward_number'] for r in events] != list(range(1, 17)):
        raise ValueError('extraction context order changed')
    if [r['context'] for r in identity['contexts']] != [c['id'] for c in contexts] or not all(
            r['passed'] and r['max_logit_error'] <= 1e-5 and r['max_H_error'] <= 1e-5 and r['large_gap_inversions'] == 0
            for r in identity['contexts']):
        raise ValueError('original actual identity readout evidence invalid')
    arrays = {}
    for c in contexts:
        with np.load(root / 'outputs/P1/cache' / (c['id'] + '.npz'), allow_pickle=False) as cache:
            values = {k: cache[k].copy() for k in cache.files}
        if set(values) != {'normalized_embeddings', 'B_logits', 'ce_targets', 'row_weights'}:
            raise ValueError('cache fields changed')
        expected = {'normalized_embeddings': (1, 101, 256), 'B_logits': (101, 101),
                    'ce_targets': (101, 101), 'row_weights': (101,)}
        if any(values[k].shape != shape or values[k].dtype != np.float32 or not np.isfinite(values[k]).all()
               for k, shape in expected.items()):
            raise ValueError('cache shape/dtype/finite mismatch')
        # Source-solution CE reconstruction uses the archived route list only.
        targets = np.zeros((101, 101), np.float32)
        for route in c['before_routes']:
            for a, b in zip([0] + route, route + [0]):
                targets[a, b] += 1; targets[b, a] += 1
        targets /= np.maximum(targets.sum(-1, keepdims=True), 1)
        weights = np.ones(101, np.float32); weights[0] = 0
        if not np.array_equal(targets, values['ce_targets']) or not np.array_equal(weights, values['row_weights']):
            raise ValueError('WM-source CE cache mismatch')
        arrays[c['id']] = values
    return arrays, dict(status='PASS_READONLY_CACHE_REUSE', source=str(root), contexts=16,
        checkpoint='f0_r0_seed2000_final1440', parameter_digest=frozen['parameter_digest'],
        normalization='original inherited final_norm; cached float32 z',
        actual_identity_checks_inherited=identity, inherited_extraction=extraction,
        new_backbone_forwards=0, new_route_evaluations=0, historical_end_frozen_audit=False,
        checked_files=len(reuse['files']))


def run_cached_p1(plan, holder, out, deadline, progress):
    from economic_shortlist_phaseB import protection
    import profit_core as core
    import profit_neural as neural
    begin = time.perf_counter(); p1 = out / 'P1'; p1.mkdir(); (p1 / 'heads').mkdir()
    def forbidden(*args, **kwargs):
        raise RuntimeError('cached P1 forbids backbone/instance reads, forwards and route evaluations')
    with protection(3600, deadline), ExitStack() as stack:
        for obj, name in ((core, 'load_original'), (core.PublicationModel, 'route'),
                          (core.PublicationModel, 'solution'), (core.ProfitTask, '__init__'),
                          (core, 'partial_batch'), (core, 'independent_audit'),
                          (core, 'nearest_neighbour_witness'), (neural, 'load_checkpoint'),
                          (neural, 'load_tree'), (neural.Trainer, '__init__')):
            stack.enter_context(patch.object(obj, name, side_effect=forbidden))
        import jax
        from economic_action_readout import build_pair_targets
        jax.config.update('jax_default_matmul_precision', 'highest')
        arrays, proof = verify_cache_source(plan)
        save(p1 / 'cache_reuse_verification.json', proof)
        holder.update(digest_before=proof['parameter_digest'], offline_forwards=0)
        positions = read_positions(plan); caches = {}; metric_rows = []; raw_pairs = {'T': {}, 'S': {}}
        for index, context in enumerate(plan['contexts']):
            cid = context['id']; a = arrays[cid]
            caches[cid] = dict(case=context['case'], context=context, z=a['normalized_embeddings'],
                targets=a['ce_targets'], row_weights=a['row_weights'], B_heat=logprob(a['B_logits']))
            metric_rows.extend(archived_metrics(context, positions[cid], caches[cid]['B_heat'], arm='B', head='f0_r0'))
            raw_pairs['T'][cid] = build_pair_targets(positions[cid], context_index=index)
            raw_pairs['S'][cid] = build_pair_targets(positions[cid], context_index=index,
                shuffle_group='RC' if context['case'].startswith('rc') else 'R')
        save(p1 / 'identity_readout_checks.json', proof['actual_identity_checks_inherited'])
        save(p1 / 'extraction.json', dict(full_forwards=0, inherited_full_forwards=16, extra_warmup=0,
            source=proof['source'], route_evaluations=0, seconds=0,
            cache_load_and_verify_s=time.perf_counter()-begin))
        progress('cache_reused', contexts=16, new_backbone_forwards=0)
        return finish_p1(plan, holder, p1, begin, deadline, progress, caches, positions, metric_rows, raw_pairs)


def prepare_online(plan, holder, out):
    """Load unchanged B only after P1 passes, without any embedding extraction."""
    from economic_action_runtime import load_frozen, FrozenInference, static_features
    from economic_action_readout import partial_inputs
    import profit_core as core
    start = time.perf_counter()
    model, digest = load_frozen(plan, out / 'P1')
    if digest != holder['digest_before']:
        raise ValueError('P2 original backbone differs from inherited cache source')
    config = core.load_config(); first = plan['contexts'][0]
    features = static_features(core.load_original(first['case'], config), config)
    inputs, _ = partial_inputs(features, first['before_routes'], first['removed'])
    holder['caches'][first['id']]['inputs'] = inputs
    holder.update(model=model, inference=FrozenInference(model))
    save(out / 'P1/P2_model_load.json', dict(seconds=time.perf_counter()-start,
        full_forwards=0, optimizer_read=False, frozen_digest=digest))
