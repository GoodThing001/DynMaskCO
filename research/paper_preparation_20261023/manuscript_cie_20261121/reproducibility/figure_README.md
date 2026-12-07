# MaskCO for static cold-chain routing — figure data and code

This prepublication supplement reproduces the five figures and graphical abstract of the manuscript draft. It contains study-generated solver metrics from the locked 60-second, model-ready comparison and the selected fleets for one paired endpoint. The archived PDFs are the versions supplied with the draft.

## Reproduction

Extract the entire ZIP into a new directory. Python 3.12, NumPy 1.26.4 and Matplotlib 3.10.3 were used for the reference build. The DejaVu Sans font is included with Matplotlib.

```sh
python -m pip install numpy==1.26.4 matplotlib==3.10.3
python verify_data.py
python draw_figures.py
python draw_graphical_abstract.py --output reproduced/graphical_abstract.pdf
```

The verification script rebuilds the source ranks, plotted unit means, city contrasts and bootstrap intervals directly from the endpoint rows. The drawing commands write four manuscript figures and the separate graphical abstract to `reproduced/`. Their reference PDFs appear in `reference/`. PDF creation dates can differ between builds.

To reproduce the fifth manuscript figure, obtain the authors' [original Belgian Monday instance](https://github.com/siemterbraake/vrppdl-algorithms-instances/blob/7bbbd3e975eb77915aa255217af771e0fdb08e65/instances/large/BE_MO_1_F.txt) and save the original text as `BE_MO_1_F.txt`. Run the command below. The script reads the visible stop positions from that file on your computer and overlays our archived fleet assignments. The result uses a common azimuthal equidistant projection centered on the depot.

```sh
python draw_route_example.py --instance BE_MO_1_F.txt
```

Bazelmans, ter Braake, Schrotenboer, van Lieshout and van Woensel provide the anonymized VRPPDL instances for their study in their [author repository](https://github.com/siemterbraake/vrppdl-algorithms-instances). The authors describe anonymization and benchmark construction in their [original article](https://doi.org/10.1016/j.ejor.2025.07.070). The repository publishes no separate data redistribution license that we could identify. Original orders and stop coordinates are therefore obtained at source. The supplement supplies our two fleet sequences and the resulting modeled metrics in `data/route_example.json`.

## Data

- `data/audited_endpoints.csv` contains 1,248 observed solver endpoints from 26 prospective, 100-customer cases, each with three paired seeds and 16 methods. The panel comprises ten VRPPDL delivery days, eight XTW geometries and eight RWVRP cities. These are the three primary sources depicted in the figures. The entire prospective batch from which the first two sources were taken and the separate retail batch both passed independent endpoint feasibility and objective checks.
- `data/figure_values.json` preserves the numerical records used for the figures. It contains source-level source-best and matched-distance contrasts, individual evaluation units, ranks, cross-source estimates and city comparisons. `by_geometry` uses neutral unit codes within source, including days and cities. The codes preserve the within-source sampling order.
- `source`, `unit`, `case` and `unit_name` identify the source and published benchmark case or city. `seed` is the paired search seed. The common values are 65001, 65002 and 65003. `method` is the frozen implementation identifier. `ORDER_SPLIT` denotes the full method; `ORDER_SPLIT_D` retains the repair and split rules with distance guidance; `DIST` and `DIST_SLOT` are additional distance controls.
- `net_benefit_U` and `initial_net_benefit_U` give the final and common starting net benefit in model units. `selected_s` is the recorded selection time of the final incumbent. `cpu_s` and `wall_s` are recorded online times in seconds. `vehicles`, `distance_km`, `quality_loss_U`, `refrigeration_U` and `minimum_quality` describe the selected fleet. Minimum quality is dimensionless.

## Interpretation

Each endpoint uses the same source case, seed and search budget as its comparator. Paired differences are full method minus comparator. Positive values favor the full method. Three seeds are averaged within day, geometry or city. Ranks include the full method and 12 external implementations, with tied methods assigned the last occupied rank. The cross-source advantage weights the three source means equally. The bootstrap uses 20,000 draws of whole evaluation units with replacement, fixed seeds and percentile endpoints at 2.5% and 97.5%. These intervals describe variability within the tested sources.

| Figure | Content |
| --- | --- |
| `mechanism.pdf` | An original schematic of masked order generation and feasible economic route splitting. The letters are illustrative, with shapes identifying initial route membership. |
| `paired_effects.pdf` | Means, interval estimates and individual units against each source's strongest external and the matched-distance ablation. |
| `benchmark_ranks.pdf` | Thirteen source ranks and twelve equal-source contrasts against external methods. |
| `retail_heterogeneity.pdf` | Eight city-specific contrasts against ALNS and matched distance. |
| `route_example.pdf` | Two archived fleet solutions for the same Belgian day and seed. The starred customer has the largest projected load, with the lowest customer ID breaking ties. Gray denotes shared route sequences, dark ink the common route serving this order, and panel colors denote sequences unique to that solver. The lower panels enlarge the dashed area in the upper panels. |
| `graphical_abstract.pdf` | Separate graphical abstract. The source effects and stability gate are derived from the prospective endpoint data. |

The routing sources are evaluated through a common cold-chain economic projection. Their benchmark origins and the scope of those assumptions are described in the manuscript. These files are associated with an unpublished draft.
