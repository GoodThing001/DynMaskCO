"""Plan a future independent-mother directional comparison with exact binomial tails."""
import csv
from pathlib import Path
from scipy.stats import binom

HERE=Path(__file__).resolve().parent


def required(p,alpha,target):
    for n in range(1,1001):
        threshold=int(binom.isf(alpha,n,.5))+1
        actual=float(binom.sf(threshold-1,n,p))
        if actual>=target:
            return n,threshold,actual
    raise ValueError("Sample size exceeds the planning range")


if __name__=="__main__":
    designs=[("single_primary",.05,.80),("six_claims_one_comparator",.05/6,.80),
             ("six_claims_all_four",.05/6,.95)]
    rows=[]
    for name,alpha,power in designs:
        for probability in (.7,.75,.8):
            n,w,actual=required(probability,alpha,power)
            rows.append(dict(design=name,true_win_probability=probability,one_sided_alpha=alpha,
                             marginal_power_target=power,independent_units=n,required_wins=w,
                             achieved_marginal_power=actual))
    with (HERE/"future_sample_size.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for r in rows:
        print(r["design"],r["true_win_probability"],r["independent_units"],r["required_wins"])
