# Figure and table reproduction

This package contains the numerical records and scripts for the static cold-chain manuscript. Each additional batch retains its own cases, seeds, controls and bootstrap convention; see EVIDENCE_MAP.md. No solver training or performance run is required to regenerate the manuscript tables and figures.

## Running the scripts

Extract the package so that `reproducibility/` and `overleaf/` are sibling directories. NumPy, Matplotlib and Pillow support the drawing scripts. From the extracted package root, run:

```sh
python -B reproducibility/verify_data.py
python -B reproducibility/build_supplementary.py
python -B reproducibility/plot_factorial.py
python -B reproducibility/draw_publication_figures.py --instance /path/to/BE_MO_1_F.txt
```

Obtain the original Belgian Monday data file from the [author repository](https://github.com/siemterbraake/vrppdl-algorithms-instances/blob/7bbbd3e975eb77915aa255217af771e0fdb08e65/instances/large/BE_MO_1_F.txt). The route script projects those locations locally and overlays the two retained fleet sequences. Original order coordinates and checkpoint weights are not distributed in this package. The ready-to-use vector route figure is included with the manuscript.

`verify_data.py` recomputes the original broad-comparison ranks, paired effects and intervals from 1,248 retained endpoint rows. `build_supplementary.py` builds seven LaTeX tables, the scenario effect figure and the graphical abstract directly from archived CSV files. `plot_factorial.py` draws the primary mechanism and learning intervals. `draw_publication_figures.py` draws the method schematic, original broad-comparison effects, ranks, retail contrasts and route example.

All numerical plots use recorded results. Letters in the mechanism schematic illustrate customer identities and route membership. Full figures are vector PDFs in `overleaf/figures/`; the separate graphical abstract is `overleaf/submission/graphical_abstract.pdf`. The selected manuscript format is Elsevier elsarticle with author-year citations. Overleaf uses `main.tex` as its entry point. A local TeX installation can compile with pdfLaTeX, BibTeX and repeated pdfLaTeX passes until cross-references settle.

## Data interpretation

Net benefit is measured in the benchmark unit U. Each supplementary source-equal contrast averages paired seeds within a case, cases within a source, and the three sources equally. Factorial C and D have additional 97.5% bootstrap intervals for the two primary comparisons. Other intervals are descriptive. The supplementary confirmations reuse the fixed observed panel and do not constitute a new blind test.

Exact certificates refer only to the six ten-customer subproblems. Scale rows are nested projections of three XTW parents, and do not supply independent geometries for each size. Negative outcomes and common-start returns remain in the tables. For full model definitions, timing and scope, consult the manuscript methods and limitations.
