# Project Report

This folder contains the project report prepared for:

- **Name:** Alok Chandra
- **Department:** ECE
- **Programme:** B.Tech+M.Tech (Dual Degree)
- **Semester:** 9th Semester
- **Institute:** National Institute of Technology-Patna
- **Supervisor:** Dr. Anupam Kumar

## Files

- `report_project.pdf` - compiled six-page report
- `main.tex` - editable LaTeX source
- `figures/` - charts and live-dashboard screenshots
- `data/` - selected project reports and summary data used in the report
- `scripts/` - figure-generation script

## Rebuild

From this directory:

```bash
tectonic -X compile main.tex --outdir pdf_build
cp pdf_build/main.pdf report_project.pdf
```
