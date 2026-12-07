# Manuscript evidence map

The primary method is ORDER_SPLIT with checkpoint f0_r0 (training seed 2000, 1,440 updates). All reported supplementary performance batches are complete. Their observations remain separate; repeated search seeds do not add independent geometries.

| Manuscript evidence | Data directory under data/ | Panel and interpretation |
|---|---|---|
| Original broad comparison and delivery example | audited_endpoints.csv, figure_values.json, route_example.json | 26 originally prospective cases, three seeds, 16 methods including internal controls; 1,248 selected endpoints |
| Primary mechanism confirmation | supplementary/factorial_confirm01 | 26 cases, three seeds, four arms; 312 endpoints, 78 contemporaneous common-start blocks |
| Enhanced classical comparison | supplementary/p7_external04 | 26 cases, three seeds, four methods; 312 endpoints, training-selected enhanced ALNS |
| Economic scenarios and replanning | supplementary/p6_extended02 | Nine cases, nine scenarios, three seeds, three methods; 729 solves and 648 fixed-fleet evaluations |
| Checkpoint stability | supplementary/fullwall02r1 | Nine cases, three seeds, five arms; 135 endpoints |
| Ranking and time/work diagnostics | supplementary/rankbudget01 | Nine cases, three seeds, eight arms, two budgets; 432 endpoints |
| Exact subproblems and real-size scaling | supplementary/sized_native01r1 | 54 ten-customer endpoints and 108 scale endpoints; certificates in supplementary/p9_exact_10_compiled.jsonl |
| Fixed-state ranking diagnostics | supplementary/p8_case_metrics.csv, P8_FIXED_STATE_RESULTS.md | 26 cases, 78 fixed states, 156 common masks and 1,560 customer-level comparisons |

The historical 64-endpoint adaptation comparison, ten-seed timing experiment and objective bounds retain their existing manuscript identities. Their complete project records remain under bottleneck_plan/final_paper_experiments and unified_external_20261120; this package contains the numerical inputs used for the manuscript figures and added tables, not a redistribution of all author datasets or model weights.

Core method references are the original MaskCO paper (https://openreview.net/pdf?id=psUjNnLhl9), Vidal's Split formulation (https://arxiv.org/abs/1508.02759) and Pisinger and Ropke's ALNS paper (https://doi.org/10.1016/j.cor.2005.09.012). The neural backbone and Split principle remain attributed to these established methods.
