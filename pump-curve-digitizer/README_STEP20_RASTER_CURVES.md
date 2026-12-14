# Step 20 — Reviewed solid-colour raster extraction

Install this additive update over Steps 18 and 19. No existing source files are replaced and no new dependencies are required (PyMuPDF and NumPy already provide the necessary operations). Run from the project root in PowerShell:

```powershell
python extract_raster_chart.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --calibration examples/cdu_pressure_p8_calibration.json --curves examples/cdu_pressure_p8_curves.json --out output/raster_curves_cdu_p8 --points 100 --markers 20
```

## Input and method

The reviewed example is Rittal Coolant Distribution Unit In-Rack, article 3343.230, specification VS 7.0 May 2026, PDF page 8 image 3 (1084 x 731). The source itself is preliminary and subject to changes. Both fluid labels are taken from the chart legend. The calibration JSON from Step 19 defines source identity, plot bounds, tick positions and labels. The new curve JSON defines the reviewed RGB centres, RGB distance tolerance (65), curve names and multiplicative unit conversions. These are settings for the example, not automatically inferred labels or universal thresholds. `extract_raster_curves()` reproduces the native RGB image from the original PDF and checks the calibration before tracing.

- `trace_colour()`: computes the squared Euclidean RGB distance from the reference colour in the plot rectangle, then selects pixels within the configured threshold. For each occupied horizontal pixel column, it returns the midpoint of the first and last selected vertical pixel centres and the matching pixel count. Refuses empty traces, missing interior columns and multiple distinct vertical runs at a given x. It does not prove continuity in two dimensions or detect all possible same-colour ambiguities. Legend and headings are excluded by the reviewed bounds.
- `extract_raster_curves()`: applies the existing `axes.convert()` and `sampling.sample_plot()` routines, preserving raw estimates separately from interpolated values. `--points` sets the number of output samples per curve (2–1000); `--markers` controls the number of displayed raw markers per curve (2–200). Neither changes the raw colour trace. Linear x sampling is uniform in physical x; logarithmic x sampling is uniform in plotted coordinates. No extrapolation, smoothing or missing-column interpolation is allowed.
- Unit mappings: 1 lpm = 1/60000 m3/s; 1 bar = 100000 Pa. `x_value` and `y_value` are the SI output fields for this example. Original source values and units are kept in separate traceability fields. Unit factors and labels are reviewer-provided, not automatically determined or independently verified by the generic algorithm. Offset unit conversions are not supported.

## Outputs

`raw.csv`: one pixel-column centre estimate per occupied column. `sampled.csv`: requested interpolated values in the observed domain. `summary.csv`: counts and endpoints in printed units. `metadata.json`: PDF fingerprint, source image ID, calibration and checks, exact curve and unit configuration, manually reviewed source context and limitations. `curve_overlay.png`: selected raw estimates projected onto the prepared original image in green. Column widths are vertical matching-pixel counts, not uncertainty estimates or physical perpendicular line widths. The endpoints reflect the selected coloured stroke including caps, not exact original manufacturer sample endpoints.

## Verification

```powershell
python -m unittest discover -s tests -p 'test_raster*.py' -v
```

Nine raster tests passed in development, including four previous calibration tests and five new curve tests. With the exact reviewed PDF, 510 water and 518 water + 25% glycol pixel columns were extracted. At 100 output points per curve the sampled table contains 200 rows; at 40 it contains 80, with identical raw estimates. Real-document tests require the exact source in input/; they skip if missing or a different revision. The full catalogue and full application regression suite were not rerun in Step 20.

Visual review of the generated overlay is encouraging, but independent reference readings and quantitative curve uncertainty are outstanding. The one-pixel coordinate scales are approximately 0.28 lpm and 0.0063 bar, not a complete error estimate. The extraction currently targets solid, distinguishable colour curves; dashed/dotted traces, overlapping curves, monochrome charts, compression artifacts and automatic OCR/legend association need additional work. No new Streamlit controls have been added in this step.
