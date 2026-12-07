"""Weights-only frozen backbone, cached head fitting and archived-action admission."""
from collections import defaultdict
from contextlib import ExitStack
import csv
import json
import math
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np

CASES = ('r101', 'r201', 'rc101', 'rc201')
ARMS = ('B', 'Q', 'T', 'S')


def save(path, value):
    path = Path(path)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def logprob(logits):
    shifted = np.asarray(logits) - np.asarray(logits).max(axis=-1, keepdims=True)
    return shifted - np.log(np.exp(shifted).sum(axis=-1, keepdims=True))


def p1_admission(per_case, identity_ok):
    macro = {a: float(np.mean([per_case[c][a]['action_regret_U'] for c in CASES])) for a in ARMS}
    improved = sum(per_case[c]['T']['action_regret_U'] < per_case[c]['B']['action_regret_U'] for c in CASES)
    gates = dict(identity=bool(identity_ok), reduction_25_percent=macro['B'] > 0 and macro['T'] <= .75 * macro['B'],
        improved_cases=improved >= 3,
        no_case_increase=all(per_case[c]['T']['action_regret_U'] <= per_case[c]['B']['action_regret_U'] for c in CASES),
        beats_Q=macro['T'] < macro['Q'], beats_S=macro['T'] < macro['S'],
        no_feasible_shortlist=all(per_case[c]['T']['no_feasible_shortlist'] <= per_case[c]['B']['no_feasible_shortlist'] for c in CASES))
    return dict(gates=gates, passed=all(gates.values()), macro=macro, improved_cases=improved)


def load_frozen(plan, out):
    import jax
    from flax import nnx
    import profit_core as core
    from profit_neural import ProfitMaskCO, load_tree, parameter_digest
    from experiment_scope import checkpoint_metadata
    cp = plan['checkpoint_reference']
    path = Path(cp['remote_directory'])
    if core.digest(path / 'checkpoint.json') != cp['metadata_sha256']:
        raise ValueError('f0_r0 checkpoint metadata changed')
    record = checkpoint_metadata(path)
    if (record['steps'], record['model']['seed'], record['model']['variant']) != (1440, 2000, 'maskco_base'):
        raise ValueError('f0_r0 final identity mismatch')
    if record['files'] != cp['files'] or record['feature_schema'] != core.SCHEMA:
        raise ValueError('checkpoint schema/file identity mismatch')
    if record['model_sha256'] != core.digest(core.CONFIG) or record['research_lock_sha256'] != core.digest(core.FREEZE):
        raise ValueError('checkpoint scientific identity mismatch')
    if core.digest(path / 'weights.npz') != cp['files']['weights.npz']:
        raise ValueError('f0_r0 weights changed')
    model = ProfitMaskCO(**record['model'])
    state = load_tree(path / 'weights.npz', nnx.state(model, nnx.Param))
    nnx.update(model, state)
    jax.block_until_ready(state)
    digest = parameter_digest(model)
    save(out / 'frozen_identity.json', dict(id='f0_r0', seed=2000, steps=1440,
        files=cp['files'], weight_path=str(path / 'weights.npz'), optimizer_read=False,
        backbone_and_norm_frozen=True, parameter_digest=digest,
        trainable_head_parameters=131072))
    return model, digest


class FrozenInference:
    def __init__(self, model):
        import jax
        from flax import nnx
        from profit_neural import CompiledPredictor
        from economic_action_readout import logits_from_cache
        graph, self.state = nnx.split(model)
        self.base = CompiledPredictor(model)
        @jax.jit
        def extract(state, features, adjacency, timestep):
            m = nnx.merge(graph, state)
            h = m.backbone.encode(features, attn_options={})
            h = m.backbone.decode(h, timestep, adjacency, attn_options={}, target='embed')
            return jax.lax.stop_gradient(m.backbone.final_norm(h)), m.backbone.feature2logit(h)
        @jax.jit
        def headed(state, parameters, features, adjacency, timestep):
            m = nnx.merge(graph, state)
            h = m.backbone.encode(features, attn_options={})
            h = m.backbone.decode(h, timestep, adjacency, attn_options={}, target='embed')
            return logits_from_cache(m.backbone.final_norm(h), parameters)
        self.extract, self.headed = extract, headed

    def sync(self):
        import jax
        jax.block_until_ready(self.state)

    def forward(self, inputs, parameters=None):
        import jax.numpy as jnp
        from experiment_scope import require_operation
        require_operation('infer')
        arrays = [jnp.asarray(inputs[k]) for k in ('features', 'adjacency', 'timestep')]
        result = self.base(*arrays) if parameters is None else self.headed(self.state, parameters, *arrays)
        result.block_until_ready()
        value = np.asarray(result)[0]
        if not np.isfinite(value).all():
            raise ValueError('non-finite readout')
        return value


def static_features(ins, config):
    q = config['quality']; p = q['profiles']['main_Product1']
    rate = 60 * p['k_ref_per_s'] * math.exp(-p['Ea_J_per_mol'] / q['R_J_per_mol_K'] * (1 / q['T_cabin_K'] - 1 / q['T_ref_K']))
    price = config['money']['reference_value_U_per_kg']
    cold = config['money']['refrigeration']['cost_U_per_vehicle_min']
    rows = ins['nodes']; result = np.zeros((len(rows), 16), np.float32)
    for i, row in enumerate(rows):
        result[i, :11] = [(row[1] - rows[0][1]) / 1440, (row[2] - rows[0][2]) / 1440,
            row[3] / 20000, row[4] / 1440, row[5] / 1440, row[6] / 1440,
            rate * 1440, .8, math.log1p(price * 20000 / 1440), cold, 1.]
    return result


def read_positions(plan):
    result = defaultdict(list)
    allowed = {(c['id'], c['case']) for c in plan['contexts']}
    with Path(plan['positions_path']).open(encoding='utf-8-sig', newline='') as stream:
        for raw in csv.DictReader(stream):
            if (raw['context'], raw['case']) not in allowed:
                raise ValueError('archived action outside fixed contexts')
            row = {key: int(raw[key]) for key in ('customer', 'route_id', 'position', 'a', 'b')}
            row.update(context=raw['context'], case=raw['case'], kind=raw['kind'],
                feasible=raw['feasible'] == 'True', delta_U=float(raw['delta_U']) if raw['delta_U'] else None)
            if row['feasible'] != (row['delta_U'] is not None):
                raise ValueError('archived feasibility/label missingness changed')
            result[raw['context']].append(row)
    if sum(map(len, result.values())) != 20800:
        raise ValueError('fixed archived action table incomplete')
    return result


def archived_metrics(context, records, heat, *, arm, head):
    from action_utility_calibration import metrics
    output = []
    for customer in sorted(context['removed']):
        positions = [r for r in records if r['customer'] == customer and r['kind'] == 'existing']
        single = [r for r in records if r['customer'] == customer and r['kind'] == 'singleton']
        if len(single) != 1:
            raise ValueError('one archived singleton per customer required')
        priority = [float(heat[r['a'], customer] + heat[customer, r['b']] - heat[r['a'], r['b']]) for r in positions]
        output.append(dict(context=context['id'], case=context['case'], customer=customer,
            arm=arm, head=head, **metrics(positions, single[0], priority),
            feasible_top8=sum(positions[j]['feasible'] for j in sorted(range(len(positions)),
                key=lambda j: (-priority[j], positions[j]['route_id'], positions[j]['position']))[:8]),
            top8_size=min(8, len(positions))))
    return output


def identity_check(context, records, original, identity):
    heat, other = logprob(original), logprob(identity)
    mask = ~np.eye(original.shape[0], dtype=bool)
    worst_s, worst_h = float(np.max(np.abs(original[mask] - identity[mask]))), float(np.max(np.abs(heat[mask] - other[mask])))
    inversions, boundaries = 0, []
    for customer in sorted(context['removed']):
        positions = [r for r in records if r['kind'] == 'existing' and r['customer'] == customer]
        def values(h):
            return np.asarray([float(h[r['a'], customer] + h[customer, r['b']] - h[r['a'], r['b']]) for r in positions])
        a, b = values(heat), values(other)
        inversions += int(np.sum(((a[:, None] - a[None, :]) > 2e-5) & ((b[:, None] - b[None, :]) < 0)))
        order = lambda v: [(positions[j]['route_id'], positions[j]['position']) for j in sorted(range(len(positions)), key=lambda j: (-v[j], positions[j]['route_id'], positions[j]['position']))[:8]]
        if order(a) != order(b):
            boundaries.append(dict(customer=customer, B=order(a), identity=order(b)))
    return dict(context=context['id'], max_logit_error=worst_s, max_H_error=worst_h,
        large_gap_inversions=inversions, near_tie_boundary_changes=boundaries,
        passed=worst_s <= 1e-5 and worst_h <= 1e-5 and inversions == 0)


def padded_pairs(pair, size):
    result = {}
    for name in ('winner', 'other'):
        result[name] = np.tile(np.asarray([0, 1, 2], np.int32), (size, 1))
        result[name][:len(pair[name])] = pair[name]
    result['coefficient'] = np.zeros(size, np.float32)
    result['coefficient'][:len(pair['coefficient'])] = pair['coefficient']
    return result


def report_head_update(progress, ident, step, head_elapsed_s):
    progress('head_update', head=ident, step=step, head_elapsed_s=head_elapsed_s)


def fit_one(arm, group, caches, raw_pairs, out, deadline, progress):
    import jax
    import jax.numpy as jnp
    import optax
    from economic_action_readout import identity_parameters, context_schedule, head_loss, CASE_GROUP
    from economic_shortlist_phaseB import protection
    ident = f'{arm}_fit_{group}_step600'
    destination = out / 'heads' / ident; destination.mkdir()
    keys = [k for k, c in caches.items() if CASE_GROUP[c['case']] == group]
    schedule = context_schedule(keys, group)
    pair_name = 'S' if arm == 'S' else 'T'
    size = max(1, max(len(raw_pairs[pair_name][k]['coefficient']) for k in keys))
    batches = {k: tuple(jax.tree_util.tree_map(jnp.asarray, x) for x in
        (caches[k]['z'], caches[k]['targets'], caches[k]['row_weights'], padded_pairs(raw_pairs[pair_name][k], size))) for k in keys}
    # A head's batch shapes are fixed; only array values vary with the declared order.
    tx = optax.chain(optax.clip_by_global_norm(1.), optax.adam(1e-3))
    @jax.jit
    def update(parameters, optimizer, z, targets, weights, pairs):
        value, gradient = jax.value_and_grad(lambda p: head_loss(p, z, targets, weights, pairs, arm=arm)[0])(parameters)
        updates, optimizer = tx.update(gradient, optimizer, parameters)
        parameters = optax.apply_updates(parameters, updates)
        finite = jnp.all(jnp.stack([jnp.all(jnp.isfinite(a)) for a in jax.tree_util.tree_leaves(parameters)]))
        return parameters, optimizer, value, optax.global_norm(gradient), finite
    start = time.perf_counter()
    with protection(300, deadline):
        parameters = identity_parameters(); optimizer = tx.init(parameters)
        with (destination / 'training.jsonl').open('x', encoding='utf-8') as stream:
            for step, context_id in enumerate(schedule, 1):
                parameters, optimizer, value, norm, finite = update(parameters, optimizer, *batches[context_id])
                value, norm, finite = float(value), float(norm), bool(finite)
                if not math.isfinite(value) or not math.isfinite(norm) or not finite:
                    raise ValueError('non-finite head update')
                stream.write(json.dumps(dict(step=step, context=context_id, loss=value,
                    gradient_norm=norm, elapsed_s=time.perf_counter() - start)) + '\n'); stream.flush()
                if step == 1 or step % 120 == 0:
                    report_head_update(progress, ident, step, time.perf_counter() - start)
        np.savez(destination / 'parameters.npz', query_kernel=np.asarray(parameters['query']['kernel']), key_kernel=np.asarray(parameters['key']['kernel']))
        metadata = dict(id=ident, arm=arm, label_train_group=group,
            label_eval_group='RC' if group == 'R' else 'R', steps=600,
            training_contexts=keys, order=list(schedule), seconds=time.perf_counter() - start,
            parameters=131072, optimizer='new head-only Adam lr1e-3 clip1 no weight decay',
            backbone_updates=0, initialization='independent identity matrices', final_only=True)
        save(destination / 'metadata.json', metadata)
    progress('head_saved', head=ident, updates=600)
    return parameters, metadata


def run_p1(plan, model_holder, out, deadline, progress):
    if 'cache_reuse' in plan:
        from economic_action_cached_p1 import run_cached_p1
        return run_cached_p1(plan, model_holder, out, deadline, progress)
    from economic_shortlist_phaseB import protection
    from experiment_scope import require_case, require_operation
    begin = time.perf_counter(); p1 = out / 'P1'; p1.mkdir(); (p1 / 'heads').mkdir(); (p1 / 'cache').mkdir()
    import profit_core as core
    import profit_neural as neural
    def forbidden(*args, **kwargs):
        raise RuntimeError('P1 forbids route evaluation, initializers and old optimizer restoration')
    with protection(3600, deadline), ExitStack() as stack:
        for obj, name in ((core.PublicationModel, 'route'), (core.PublicationModel, 'solution'),
                          (core.ProfitTask, '__init__'), (core, 'partial_batch'),
                          (core, 'independent_audit'), (core, 'nearest_neighbour_witness'),
                          (neural, 'load_checkpoint'), (neural.Trainer, '__init__')):
            stack.enter_context(patch.object(obj, name, side_effect=forbidden))
        load_start = time.perf_counter()
        with protection(900, min(deadline, begin + 3600)):
            import jax
            import jax.numpy as jnp
            from economic_action_readout import partial_inputs, wm_ce_targets, identity_parameters, logits_from_cache, build_pair_targets
            jax.config.update('jax_default_matmul_precision', 'highest')
            config = core.load_config(); positions = read_positions(plan)
            bases = {}
            for case in CASES:
                require_case(case, 0, 'train')
                bases[case] = static_features(core.load_original(case, config), config)
            model, digest_before = load_frozen(plan, p1)
            inference = FrozenInference(model)
            model_holder.update(model=model, inference=inference, digest_before=digest_before)
            caches, identity_proofs, metric_rows, raw_pairs = {}, [], [], {'T': {}, 'S': {}}
            with (p1 / 'cache_extraction.jsonl').open('x', encoding='utf-8') as log:
                for index, context in enumerate(plan['contexts']):
                    require_operation('infer')
                    inputs, _ = partial_inputs(bases[context['case']], context['before_routes'], context['removed'])
                    start = time.perf_counter()
                    arrays = [jnp.asarray(inputs[k]) for k in ('features', 'adjacency', 'timestep')]
                    model_holder['offline_forwards'] = model_holder.get('offline_forwards', 0) + 1
                    z, original = inference.extract(inference.state, *arrays)
                    jax.block_until_ready((z, original))
                    identity = np.asarray(logits_from_cache(z, identity_parameters()))[0]
                    original = np.asarray(original)[0]
                    proof = identity_check(context, positions[context['id']], original, identity)
                    identity_proofs.append(proof)
                    targets, weights = wm_ce_targets(context['before_routes'])
                    caches[context['id']] = dict(case=context['case'], z=z,
                        targets=targets, row_weights=weights, context=context, inputs=inputs, B_heat=logprob(original))
                    np.savez(p1 / 'cache' / (context['id'] + '.npz'), normalized_embeddings=np.asarray(z), B_logits=original,
                        ce_targets=targets, row_weights=weights)
                    metric_rows.extend(archived_metrics(context, positions[context['id']], logprob(original), arm='B', head='f0_r0'))
                    raw_pairs['T'][context['id']] = build_pair_targets(positions[context['id']], context_index=index)
                    group = 'RC' if context['case'].startswith('rc') else 'R'
                    raw_pairs['S'][context['id']] = build_pair_targets(positions[context['id']], context_index=index, shuffle_group=group)
                    event = dict(context=context['id'], full_forward_number=index + 1,
                        seconds_including_sync=time.perf_counter() - start, first_includes_JIT=index == 0)
                    log.write(json.dumps(event) + '\n'); log.flush(); progress('cache_extracted', **event)
            save(p1 / 'identity_readout_checks.json', dict(contexts=identity_proofs,
                passed=all(r['passed'] for r in identity_proofs), forwards=model_holder['offline_forwards']))
            if not all(r['passed'] for r in identity_proofs):
                raise ValueError('actual identity readout gate failed')
            save(p1 / 'extraction.json', dict(seconds=time.perf_counter()-load_start, full_forwards=16, extra_warmup=0,
                optimizer_reads=0, route_evaluations=0, backend=jax.default_backend()))
        return finish_p1(plan, model_holder, p1, begin, deadline, progress, caches, positions, metric_rows, raw_pairs)


def finish_p1(plan, model_holder, p1, begin, deadline, progress, caches, positions, metric_rows, raw_pairs):
    import jax
    from economic_shortlist_phaseB import protection
    from economic_action_readout import logits_from_cache
    from experiment_scope import require_operation
    for case in CASES:
        if not any(raw_pairs['T'][k]['active_groups'] for k, c in caches.items() if c['case'] == case):
            raise ValueError('training instance has no legal action pairs')
    save(p1 / 'supervision.json', {kind: {cid: dict(active_groups=p['active_groups'],
        pair_count=len(p['coefficient']), excluded_existing_rows=p['excluded_existing_rows'],
        assigned_labels=p['assigned_labels']) for cid, p in values.items()} for kind, values in raw_pairs.items()})
    heads, metadata = {}, []
    training_start = time.perf_counter()
    with protection(1800, min(deadline, begin + 3600)):
        jax.config.update('jax_default_matmul_precision', 'default')
        for group in ('R', 'RC'):
            for arm in ('Q', 'T', 'S'):
                require_operation('train')
                parameters, record = fit_one(arm, group, caches, raw_pairs, p1, min(deadline, begin + 3600, training_start + 1800), progress)
                heads[arm, group] = parameters; metadata.append(record)
    jax.config.update('jax_default_matmul_precision', 'highest')
    head_eval = jax.jit(logits_from_cache)
    evaluated_heats = {}
    for (arm, group), parameters in heads.items():
        for context_id, cache in caches.items():
            logits = head_eval(cache['z'], parameters); logits.block_until_ready()
            heat = logprob(np.asarray(logits)[0]); evaluated_heats[arm, group, context_id] = heat
            rows = archived_metrics(cache['context'], positions[context_id], heat, arm=arm, head=f'{arm}_fit_{group}_step600')
            for row in rows:
                row['head_train_group'] = group
                row['label_role'] = 'fit' if ('RC' if row['case'].startswith('rc') else 'R') == group else 'heldout'
            metric_rows.extend(rows)
    directions = []
    for cid, cache in caches.items():
        context = cache['context']; removed = set(context['removed'])
        partial = [r for old in context['before_routes'] if (r := [i for i in old if i not in removed])]
        target_group = 'R' if context['case'].startswith('rc') else 'RC'
        for customer in sorted(removed):
            for rid, route in enumerate(partial):
                if len(route) != 1:
                    continue
                rows = sorted([r for r in positions[cid] if r['kind']=='existing' and r['customer']==customer and r['route_id']==rid], key=lambda r:r['position'])
                if len(rows) != 2 or not all(r['feasible'] for r in rows) or abs(rows[1]['delta_U']-rows[0]['delta_U']) <= 1e-7:
                    continue
                record = dict(context=cid, case=context['case'], customer=customer, route_id=rid,
                    true_right_minus_left_U=rows[1]['delta_U']-rows[0]['delta_U'])
                for arm in ARMS:
                    heat = cache['B_heat'] if arm == 'B' else evaluated_heats[arm, target_group, cid]
                    priority = [float(heat[r['a'],customer]+heat[customer,r['b']]-heat[r['a'],r['b']]) for r in rows]
                    record[arm+'_score_right_minus_left'] = priority[1]-priority[0]
                directions.append(record)
    save(p1 / 'direction_diagnostic.json', dict(records=directions, count=len(directions), used_as_gate=False,
        extra_head_forwards=0, extra_backbone_forwards=0))
    from profit_neural import parameter_digest
    digest_before = model_holder['digest_before']
    digest_after = parameter_digest(model_holder['model']) if 'model' in model_holder else None
    if digest_after is not None and digest_after != digest_before:
        raise ValueError('frozen backbone/final_norm changed')
    per_case = {}
    for case in CASES:
        per_case[case] = {}
        for arm in ARMS:
            rows = [r for r in metric_rows if r['case'] == case and r['arm'] == arm and (arm == 'B' or r['label_role'] == 'heldout')]
            if len(rows) != 40:
                raise ValueError('complete heldout action panel required')
            per_case[case][arm] = dict(action_regret_U=float(np.mean([r['action_regret_U'] for r in rows])),
                no_feasible_shortlist=sum(r['no_feasible_shortlist'] for r in rows),
                best_coverage=sum(r['best_covered'] is True for r in rows),
                feasible_top8=sum(r['feasible_top8'] for r in rows), top8_slots=sum(r['top8_size'] for r in rows),
                existing_regret_U=float(np.mean([r['existing_regret_U'] for r in rows if r['existing_regret_U'] is not None])) if any(r['existing_regret_U'] is not None for r in rows) else None)
    admission = p1_admission(per_case, True)
    save(p1 / 'per_action_set.json', metric_rows)
    save(p1 / 'per_case.json', per_case)
    save(p1 / 'head_catalog.json', metadata)
    save(p1 / 'admission.json', admission)
    save(p1 / 'completion.json', dict(status='COMPLETE_P1', passed=admission['passed'], heads=6,
        updates=3600, full_forwards=model_holder.get('offline_forwards', 0), inherited_full_forwards=16 if 'cache_reuse' in plan else 0, head_final_evaluations=96, B_component_evaluations=16,
        seconds=time.perf_counter()-begin, route_evaluations=0, new_labels=0,
        frozen_digest_before=digest_before, frozen_digest_after=digest_after,
        frozen_parameter_training='no backbone or final_norm instantiated during cached P1' if 'cache_reuse' in plan else 'loaded frozen model',
        historical_run01_end_digest_audit=False if 'cache_reuse' in plan else None))
    model_holder.update(heads=heads, caches=caches)
    return admission
