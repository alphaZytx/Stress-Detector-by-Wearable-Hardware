# Research paper material

This folder contains the editable research paper for the wearable stress-detection project.

## Contents

- `main.tex` - editable two-column LaTeX paper.
- `main.pdf` - rendered paper after compilation.
- `figures/` - generated sensor/model plots and copied dashboard screenshots.
- `data/` - checked-in metrics, dataset manifests, the two-person session summary, and the legacy model-comparison CSV/report.
- `scripts/build_paper_figures.py` - regenerates the plots and session summary from the project CSV/report inputs.

## Compile

From this directory:

```bash
tectonic -X compile main.tex --outdir pdf_build
cp pdf_build/main.pdf main.pdf
```

The source follows the two-column visual structure of `research paper material/full_editable_article.tex`, but the text, figures, tables, and results are written for the wearable project. Replace the author and affiliation placeholders before formal submission.

## Evidence scope

The public-dataset metrics are WESAD/HHISS evaluation results. They are not physical-wearable or clinical accuracy. The Person 1 and Person 2 CSV recordings are demonstration data for synchronization, unit, missing-sample, and visualization analysis; they are not labelled stress-training data.
