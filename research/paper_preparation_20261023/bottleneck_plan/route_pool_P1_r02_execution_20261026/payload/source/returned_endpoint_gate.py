"""Save the native return qualification before allowing business auditing."""
import json
from pathlib import Path
from return_consistency import check_returned_incumbent


def require_consistent_return(directory, cost, vector, info_objective, info_valid,
                              runtime_adoption_verified, B_model_objective, native_log_text):
    record=check_returned_incumbent(cost,vector,info_objective,info_valid,
                                   runtime_adoption_verified,B_model_objective,native_log_text)
    path=Path(directory)/'returned_consistency.json'
    with path.open('x',encoding='utf-8') as stream:
        json.dump(record,stream,indent=2,allow_nan=False)
    if not record['qualified_for_business_audit']:
        raise RuntimeError('Native return consistency rejected: '+','.join(record['reasons']))
    return record
