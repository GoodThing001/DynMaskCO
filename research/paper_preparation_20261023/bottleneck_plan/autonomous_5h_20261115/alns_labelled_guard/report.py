"""Descriptive protection on two previously seen R/RC geometries."""
from statistics import fmean
import online_report_base as base


def decision(phase,blocks):
    comparisons={}
    checks={}
    for arm in ('ALNS','E0'):
        grouped=base.comparisons(blocks,'EJECTION',arm)
        family={}
        for name in ('R','RC'):
            rows={g:v for g,v in grouped.items() if g==name}
            values=[v['U'] for v in rows.values()]
            family[name]=dict(mean_U=fmean(values),worst_geometry_U=min(values),geometries=len(values),improved_geometries=sum(v>1e-7 for v in values),by_geometry=rows)
            checks[f'{arm}_{name}_mean']=fmean(values)>=-10
            checks[f'{arm}_{name}_worst']=min(values)>=-25
        comparisons[arm]=family
    passed=all(checks.values())
    return dict(decision='GUARD_REFERENCE_PASS' if passed else 'GUARD_REFERENCE_FAIL',checks=checks,comparisons=comparisons,protection_reference_pass=passed,E0_identity='ALNS55_RR_SWAP2',geometry_count=2,case_count=4,seed_count=1,scientific_role='DESCRIPTIVE_SEEN_R_RC_PROTECTION',XTW_confirmation_identity_unchanged=True,method_final=False)


base.online_decision=decision
close=base.close
