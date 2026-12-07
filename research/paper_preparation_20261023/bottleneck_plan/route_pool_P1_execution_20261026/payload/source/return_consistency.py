"""Check an already returned minimization vector without replacing or scoring it."""
import math
import re

TOLERANCE = 1e-7


def check_returned_incumbent(cost, vector, info_objective, info_valid,
                             runtime_adoption_verified, B_model_objective,
                             native_log_text):
    """Return audit admission evidence for the fixed zero-offset loss model.

    The caller keeps the raw vector independently. Rejection stops subsequent
    contexts; it never manufactures an endpoint from the starting solution.
    """
    evidence = dict(status='NATIVE_RETURN_UNVERIFIED', qualified_for_business_audit=False,
                    replacement_performed=False, tolerance=TOLERANCE, reasons=[],
                    returned_model_objective=None, native_info_objective=info_objective,
                    confirmed_B_model_objective=B_model_objective, final_primal_bound=None)
    if not info_valid or not runtime_adoption_verified:
        evidence['reasons'].append('MISSING_VALID_INFO_OR_START_ADOPTION')
        return evidence
    if vector is None or len(vector) != len(cost) or len(vector) == 0:
        evidence['reasons'].append('MISSING_OR_INCOMPLETE_RETURNED_VECTOR')
        return evidence
    if (not all(math.isfinite(float(v)) for v in vector) or
        not all(math.isfinite(float(c)) for c in cost) or
        info_objective is None or not math.isfinite(info_objective) or
        B_model_objective is None or not math.isfinite(B_model_objective)):
        evidence['reasons'].append('NONFINITE_OBJECTIVE_OR_VECTOR')
        return evidence
    objective = math.fsum(float(c) * float(v) for c, v in zip(cost, vector))
    evidence['returned_model_objective'] = objective
    reports = native_log_text.rsplit('Solving report', 1)
    values = re.findall(r'^\s*Primal bound\s+([-+0-9.eE]+)\s*$', reports[-1], re.M) if len(reports) == 2 else []
    if not values or not math.isfinite(float(values[-1])):
        evidence['reasons'].append('MISSING_FINITE_FINAL_PRIMAL_BOUND')
        return evidence
    primal_bound = float(values[-1])
    evidence['final_primal_bound'] = primal_bound
    evidence['vector_minus_info_objective'] = objective - info_objective
    evidence['vector_minus_final_primal_bound'] = objective - primal_bound
    evidence['vector_minus_confirmed_B'] = objective - B_model_objective
    if abs(objective - info_objective) > TOLERANCE:
        evidence['reasons'].append('VECTOR_INFO_OBJECTIVE_MISMATCH')
    if abs(objective - primal_bound) > TOLERANCE:
        evidence['reasons'].append('FINAL_PRIMAL_BOUND_VECTOR_MISMATCH')
    if objective > B_model_objective + TOLERANCE:
        evidence['reasons'].append('RETURN_WORSE_THAN_CONFIRMED_START')
    if evidence['reasons']:
        evidence['status'] = 'NATIVE_RETURNED_INCUMBENT_INCONSISTENT'
    else:
        evidence['status'] = 'RETURNED_INCUMBENT_CONSISTENT'
        evidence['qualified_for_business_audit'] = True
    return evidence
