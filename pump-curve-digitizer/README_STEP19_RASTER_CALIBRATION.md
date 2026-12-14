# Step 19 — Reviewed image-based axis calibration

Install over Step 18 in the existing project root. All files are additions; no existing source files or dependencies are replaced. From PowerShell:

```powershell
python calibrate_raster_chart.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --config examples/cdu_pressure_p8_calibration.json --out output/raster_calibration_cdu_p8
python -m unittest discover -s tests -p test_raster_calibration.py -v
```

The example targets the exact Rittal CDU In-Rack PDF revision (page 8, displayed image 3, 1084 × 731 pixels). The PDF hash, page, image ID and dimensions must match the configuration. If using a different chart, create a new reviewed JSON file rather than reusing these tick positions.

## Method

1. `native_chart()` reads the selected native RGB image from the PDF. If the PDF stores a separate grayscale transparency mask, the image is composited on white at its original dimensions. The Step 18 original native file remains untouched. No resizing is used. This pilot rejects unsupported colour/alpha formats and inline images; white is appropriate for the example chart.
2. The JSON supplies plot bounds and the manually reviewed printed label, unit, scale and pixel/value pairs. Pixel origin is top-left; x increases rightward and y downwards. There is no OCR or automatic tick recognition yet.
3. `calibrate_raster()` delegates fitting to existing `src/diagrams/axes.py::fit_axis()`. Linear mapping is value = slope × pixel + intercept; log10 mapping is value = 10**(slope × pixel + intercept). The source example uses two linear axes. Three or more fit ticks are required per axis.
4. One or more additional ticks are withheld from each fit; their predicted positions must be within the provisional 1.5-pixel review threshold. A failed check is marked REVIEW. This is not a certified uncertainty or an independent measurement of a curve.
5. Outputs: `prepared_chart.png`, `calibration_overlay.png`, `calibration_report.json`. Blue markers are fit ticks; green or red are held-out checks. The report preserves source and image hashes, bounds, labels, units, fits and residuals.

## Reference results

X: FWS flow rate (lpm), 0–250 lpm. Y: Delta P (bar), 0–3 bar. Reviewed fit uses five X and six Y ticks. Held-out checks at 100 lpm and 1.5 bar yield about 99.962571 lpm and 1.498424 bar (2/2 pass). Per-pixel resolution near 0.280 lpm and 0.00630 bar is a scale factor, not extraction accuracy.

All four new raster calibration tests passed, including the actual CDU PDF. The four existing shared diagram tests passed separately. Full application/browser testing and full regression rerun are not part of this step. The reference-PDF test skips when that exact PDF is absent. No curve data have been extracted yet. Source labels/units are retained; SI conversions (lpm to m³/h or m³/s, bar to Pa) will be applied and documented during numerical extraction. Further work: colour-based curve selection, numerical export, independent visual validation, quality experiment and UI integration.
