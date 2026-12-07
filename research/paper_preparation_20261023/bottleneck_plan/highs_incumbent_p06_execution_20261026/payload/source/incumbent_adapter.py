"""Full archived B submission using SciPy 1.15.3's existing HiGHS binding."""
import json
from pathlib import Path
import re
import time


def prepare_start(archive_dir, normalization, submission, native_log_file=None):
    """Load once, submit once, and return the same native object and evidence.

    The returned object has not performed optimization. Its stored solution is
    the supplied B. A future caller must keep this object and must not reload or
    clear its model before an explicitly authorized optimization call.
    """
    import numpy as np
    import scipy
    from scipy.sparse import csc_array, load_npz
    from scipy.optimize._highspy import _core as core

    started = time.perf_counter()
    directory = Path(archive_dir)
    ident = directory.name
    if ident != normalization['id'] or ident != submission['id']:
        raise ValueError('Archive/evidence context mapping differs')
    if scipy.__version__ != '1.15.3':
        raise ValueError('This adapter requires the fixed SciPy 1.15.3 environment')
    high = core._Highs()
    if (high.version(), high.githash()) != ('1.8.0', '222cce7'):
        raise ValueError('Native HiGHS build differs')
    counts = dict(passModel=0, setSolution=0, getSolution=0,
                  run=0, solve=0, presolve=0, clear=0)
    options = dict(output_flag=True, threads=1, presolve='on',
                   time_limit=119.0, mip_rel_gap=0.0)
    if native_log_file is not None:
        options['log_file'] = str(native_log_file)
    statuses = {}
    for name, value in options.items():
        status = high.setOptionValue(name, value)
        statuses[name] = str(status)
        if status != core.HighsStatus.kOk:
            raise ValueError('Native option was not accepted: ' + name)

    with np.load(directory / 'model_arrays.npz', allow_pickle=False) as saved:
        arrays = {name: saved[name] for name in
                  ('c', 'lower', 'upper', 'row_lower', 'row_upper', 'integrality')}
    with np.load(directory / 'baseline_embedding.npz', allow_pickle=False) as saved:
        x = saved['x']
    matrix = load_npz(directory / 'matrix.npz').tocsc()
    metadata = json.loads((directory / 'model_metadata.json').read_text())
    baseline = json.loads((directory / 'baseline_embedding.json').read_text())
    rows, columns = matrix.shape
    if (rows, columns) != (metadata['rows'], metadata['columns']):
        raise ValueError('Archived dimensions/column mapping differ')
    if len(metadata['variables']) != columns or x.shape != (columns,) or not np.all(np.isfinite(x)):
        raise ValueError('B must be a complete finite column vector')
    lp = core.HighsLp()
    lp.num_col_ = columns
    lp.num_row_ = rows
    lp.a_matrix_.num_col_ = columns
    lp.a_matrix_.num_row_ = rows
    lp.a_matrix_.format_ = core.MatrixFormat.kColwise
    lp.col_cost_ = arrays['c']
    lp.col_lower_ = arrays['lower']
    lp.col_upper_ = arrays['upper']
    lp.row_lower_ = arrays['row_lower']
    lp.row_upper_ = arrays['row_upper']
    lp.a_matrix_.start_ = matrix.indptr
    lp.a_matrix_.index_ = matrix.indices
    lp.a_matrix_.value_ = matrix.data
    lp.integrality_ = [core.HighsVarType(int(v)) for v in arrays['integrality']]

    passed = high.passModel(lp)
    counts['passModel'] += 1
    if passed not in (core.HighsStatus.kOk, core.HighsStatus.kWarning):
        raise ValueError('Native model load failed: ' + str(passed))
    if str(passed) != normalization['pass_model_status']:
        raise ValueError('Model load status differs from the archived normalization evidence')
    native = high.getLp()
    if (native.num_row_, native.num_col_) != matrix.shape:
        raise ValueError('Native model dimensions differ')
    for name, field in (('c', 'col_cost_'), ('lower', 'col_lower_'), ('upper', 'col_upper_'),
                        ('row_lower', 'row_lower_'), ('row_upper', 'row_upper_')):
        if not np.array_equal(np.asarray(getattr(native, field)), arrays[name]):
            raise ValueError('Native costs/bounds changed: ' + name)
    if not np.array_equal(np.asarray([int(v) for v in native.integrality_]), arrays['integrality']):
        raise ValueError('Native integrality/column order differs')
    if int(native.sense_) != 1 or native.offset_ != 0:
        raise ValueError('Native objective sense/offset differs')
    threshold_status, threshold = high.getOptionValue('small_matrix_value')
    if threshold_status != core.HighsStatus.kOk or threshold != normalization['small_matrix_threshold']:
        raise ValueError('Small coefficient normalization threshold differs')
    expected = matrix.copy()
    ignored = np.abs(expected.data) <= threshold
    ignored_count = int(np.count_nonzero(ignored))
    max_ignored = float(np.max(np.abs(expected.data[ignored]), initial=0.))
    expected.data[ignored] = 0.
    expected.eliminate_zeros()
    retained = csc_array((np.asarray(native.a_matrix_.value_),
                          np.asarray(native.a_matrix_.index_),
                          np.asarray(native.a_matrix_.start_)), shape=matrix.shape)
    difference = retained - expected
    matrix_error = float(np.max(np.abs(difference.data), initial=0.))
    if (ignored_count != normalization['ignored_coefficients'] or
        max_ignored != normalization['maximum_ignored_absolute_value'] or
        matrix.nnz != normalization['archived_nnz'] or
        retained.nnz != normalization['native_nnz'] or
        expected.nnz != normalization['expected_normalized_nnz'] or matrix_error != 0):
        raise ValueError('Native normalization is not the previously explained p05 transformation')

    supplied = core.HighsSolution()
    supplied.col_value = x
    submitted = high.setSolution(supplied)
    counts['setSolution'] += 1
    if submitted != core.HighsStatus.kOk:
        raise ValueError('Complete B was not accepted: ' + str(submitted))
    solution = high.getSolution()
    counts['getSolution'] += 1
    y = np.asarray(solution.col_value)
    rv = np.asarray(solution.row_value)
    if not solution.value_valid or y.shape != x.shape or not np.array_equal(x, y):
        raise ValueError('Complete B did not round-trip unchanged')
    if rv.shape != (rows,) or not np.all(np.isfinite(rv)):
        raise ValueError('Native row activities are incomplete or nonfinite')
    row_error = float(max(0., np.max(arrays['row_lower'] - rv, initial=0.),
                          np.max(rv - arrays['row_upper'], initial=0.)))
    bound_error = float(max(0., np.max(arrays['lower'] - y, initial=0.),
                            np.max(y - arrays['upper'], initial=0.)))
    integers = arrays['integrality'].astype(bool)
    integer_error = float(np.max(np.abs(y[integers] - np.rint(y[integers])), initial=0.))
    row_activity_error = float(np.max(np.abs(retained @ y - rv), initial=0.))
    objective = float(np.asarray(native.col_cost_) @ y)
    model_U = float(metadata['nominal']) - objective
    objective_error = abs(model_U - baseline['baseline_U'])
    if max(row_error, bound_error, integer_error, row_activity_error, objective_error) > 1e-7:
        raise ValueError('B native feasibility/objective verification failed')
    model_status = high.getModelStatus()
    info_valid = bool(high.getInfo().valid)
    if model_status != core.HighsModelStatus.kNotset or info_valid:
        raise ValueError('Unexpected optimization state during submission-only preparation')
    record = dict(
        status='B_SUBMITTED_READ_BACK_NATIVE_CHECKED_NO_OPTIMIZATION', id=ident,
        scipy=scipy.__version__, highs_version=high.version(), highs_githash=high.githash(),
        core_file=core.__file__, columns=columns, rows=rows,
        call_order=['options', 'passModel', 'getLp_normalization_check', 'setSolution', 'getSolution'],
        counts=counts, options=options, option_status=statuses,
        pass_model_status=str(passed), set_solution_status=str(submitted),
        normalization=dict(small_matrix_threshold=threshold, ignored_coefficients=ignored_count,
                           maximum_ignored_absolute_value=max_ignored, archived_nnz=matrix.nnz,
                           native_nnz=retained.nnz, max_normalized_matrix_error=matrix_error,
                           costs_bounds_integrality_unchanged=True),
        complete_B_submitted=True, complete_B_read_back=True,
        value_valid=bool(solution.value_valid), dual_valid=bool(solution.dual_valid),
        max_column_roundtrip_error=0., maximum_native_row_violation=row_error,
        maximum_bound_violation=bound_error, maximum_integrality_violation=integer_error,
        maximum_row_activity_error=row_activity_error,
        B_minimization_objective=objective, nominal_value_U=float(metadata['nominal']),
        native_retained_model_U=model_U, archived_B_U=baseline['baseline_U'],
        objective_bridge_error_U=objective_error, native_feasibility_objective_verified=True,
        model_status=str(model_status), info_valid_before_run=info_valid,
        initial_incumbent_verified=False, runtime_adoption_verified=False,
        initial_primal_bound=None, solver_reported_bound=None, valid_upper_U=None,
        audited_business_endpoint=None, business_delta_U=None,
        column_mapping=str(directory / 'model_metadata.json') + ':variables',
        elapsed_s=time.perf_counter() - started)
    return high, record


def inspect_adoption_log(native_log_text, B_minimization_objective):
    """Extract future native start messages; this does not certify a run."""
    pattern = r'MIP start solution is feasible, objective value is\s+([-+0-9.eE]+)'
    matches = []
    for match in re.finditer(pattern, native_log_text):
        token = match.group(1)
        objective = float(token)
        difference = abs(objective - B_minimization_objective)
        matches.append(dict(raw_message=match.group(0), objective_token=token,
                            reported_objective=objective, expected_B_objective=B_minimization_objective,
                            absolute_difference=difference,
                            objective_matches_1e_7=difference <= 1e-7))
    return dict(native_start_messages=matches, adoption_message_present=bool(matches),
                initial_incumbent_verified=False, runtime_adoption_verified=False,
                requires_actual_run_status_and_objective_evidence=True,
                valid_upper_U=None)
