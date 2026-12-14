# Step 22 — Controlled vector-to-raster resolution comparison

## Install and run

Copy the patch files into the existing Step 21 project root. No new dependencies.

```powershell
python compare_raster_resolution.py --pdf input/KSB_Etanorm_50Hz.pdf --config examples/ksb_power_p22_resolution.json --out output/resolution_ksb_p22
python -m unittest discover -s tests -p "test_raster*.py" -v
```

## Experiment design

Reference: KSB Etanorm 040-025-160, PDF page 22, 2900 rpm, 169 mm impeller, power versus flow (kW and m³/h). Use 131 requested flows uniformly spaced from 1.25 to 7.75 m³/h. This is a reviewed interior interval, not the full plotted or permitted operating range. The script renders the unchanged original power panel at 300, 150 and 75 DPI, including the other curves and grid.

The same vector-derived axis calibration is held fixed at all resolutions. This controls calibration error and isolates pixel tracing and rendering effects, rather than testing complete independent image-based calibration. An approximate visually chosen search corridor (1.10 + 0.102 Q ± 0.055 kW) identifies the top curve's neighbourhood. This is a manually configured guide, not a numerical fit to its vector vertices. No vector reference values are supplied to the pixel-centre detection function. The grayscale threshold (<150) and long-line occupancy threshold (>65%) are fixed across resolutions. Grid columns, missing or multiple dark runs, runs touching removed horizontal grid rows and clipped runs are rejected. No missing data are filled.

The closest containing raster column to each requested flow is used. Its pixel-centre flow is retained, and the vector reference is interpolated at that actual flow, within its original domain. Thus all resolutions use the same requested positions but the actual comparison flows can differ by subpixel quantisation. Compute MAE, RMSE and maximum absolute deviation for all accepted points and separately for the intersection of accepted target IDs at every resolution. Report coverage as accepted/requested. Lower error among accepted points does not imply higher coverage or overall reliability.

## Output files

- `chart_75dpi.png`, `chart_150dpi.png`, `chart_300dpi.png`: original rendered chart crops.
- `overlay_*dpi.png`: green markers at accepted centres only.
- `comparison_points.csv`: all 393 attempts, requested and actual flow, centre coordinates, raster and vector values, signed error and rejection reason. Missing estimates stay blank.
- `resolution_summary.csv`: coverage and error metrics in kW, including common accepted positions.
- `experiment_report.json`: source identity, configuration, calibration, dimensions, reference count and limitations.

## Reference result (development environment)

| DPI | Accepted / 131 | Common-target MAE (kW) | Common-target RMSE (kW) |
|---|---:|---:|---:|
| 300 | 84 | 0.000511 | 0.000617 |
| 150 | 82 | 0.001268 | 0.001509 |
| 75 | 93 | 0.002385 | 0.002744 |

75 target IDs were accepted across all three resolutions. Rendering library versions may change individual pixel outcomes. These results are graphical comparisons against vector-derived coordinates, not errors against physical measurements. This is one solid monochrome curve in a reviewed region; the CDU results are a separate real-world raster demonstration without vector ground truth. Compression, blur, scanning, OCR, arbitrary curve overlap, and independent calibration are not tested. This patch does not modify existing extraction or UI modules. Full application regression and independent human verification remain pending.
