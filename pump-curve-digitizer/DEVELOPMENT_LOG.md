# Development log

## 2026-12-04 — PDF inspection

- Input: KSB Characteristic Curves Booklet, 50 Hz, 1311.45/12-EN.
- Pilot: Etanorm 040-025-160, 2900 rpm, 169 mm impeller, page 22.
- Processing: inspected page 22 with PyMuPDF 1.26.7.
- Result: 208 pages in the document; 464 drawing paths and 1 image resource on page 22. Long vector paths are available for inspection.
- Decision: investigate direct vector extraction before raster-image methods.
- Open issues: curve identification, axis calibration, operating limits, accuracy and independent verification.
- Next step: implement and verify coordinate conversion and extraction for one head curve.

## 2026-12-08 — Shared diagram engine / documentation refactor

- Baseline: user-supplied Step 15/16 archive, with original pilot, automatic pump workspace and full-catalogue audit. Separate Step 17 NPSH-label patch not merged.
- Applied the previously reviewed explanatory comments to all 18 existing Python source/application files after checking AST equivalence with the upload. Retained the eight historical pilot scripts and the inactive `src/pump_workspace.py`.
- Moved PDF utilities, grid/tick recognition, linear calibration, connected vector path extraction, preview markers, sampling and CSV serialisation to `src/diagrams/`. Active pump modules now call these shared functions; their engineering interpretation and output schemas remain pump-specific.
- Added a reviewed XY workflow with independent linear/log10 axes, candidate path selection, source label confirmation, configurable raw/sampled export and overlay. Accessible from every component category, without requiring pump fields.
- Kept automatic Etanorm detection and the original pump Excel workflow. No automatic adapters for other components, contours, closed boundaries or raster diagrams yet.
- Updated README, code guide, test report and source-handling rules. Previous step READMEs are historical.
- Remaining issues: independent visual verification, local browser smoke test, full-catalogue robustness, alternate NPSH label integration, non-pump catalogue validation and standalone EXE packaging.
