# Step 23 — Shared raster extraction in Streamlit

## Installation

This update is based on `SMARTKS-DataExtractor-Diagrams.rar` with Steps 18–22 applied. Extract the ZIP into the project root (`pump-curve-digitizer`, the folder containing `app.py`). Replace `app.py`; the other Python files in this update are new. Preserve your existing `src/diagrams/`, `examples/`, `input/`, `output/`, and previous tests. No new dependencies are required. Stop the previous Streamlit process with Ctrl+C, then run:

```powershell
python -m streamlit run app.py
```

If Streamlit reports a missing dependency, install the existing requirements:

```powershell
python -m pip install -r requirements.txt -r requirements-ui.txt
```

## Demonstration 1: continuous CDU pressure drop

1. Home → CDUs → **Reviewed raster diagram**.
2. Upload the exact `input/3343230_Technical_Data_sheet_EN.pdf`. Set PDF page to 8.
3. Leave large-image area threshold at 5%. Expected: 0 vector paths, 4 displayed images, 2 large image candidates. Review the numbered image regions.
4. Select image 3 (1084 × 731 px). The soft mask is composited onto white at native resolution.
5. Choose **Continuous curves (linear or logarithmic axes)** and **Reviewed example for this exact image**. Inspect the editable calibration/curve JSON in the expander. The source identity must match the selected image. No JSON editing is necessary for the reference demo.
6. Set 100 samples per curve, 20 markers per curve. Confirm the review checkbox. Optionally click **Check calibration only**: 2/2 withheld ticks should pass.
7. Click **Extract reviewed raster curves**. Expected 2 curves, 1028 native pixel-centre estimates, 200 sampled rows. Review the overlay and download the numerical CSVs and evidence ZIP. The output units are m3/s and Pa.
8. Change samples to 40, confirm the updated settings and extract again: 80 sampled rows with 1028 raw estimates unchanged. Markers affect only display.

## Demonstration 2: discrete CDU cooling capacity

Change image selection to image 4 (945 × 661 px). Choose **Discrete labelled x positions (irregular axis)** and the matching reviewed example. Confirm reviewed settings and extract. Expected 5 curves, 23 labelled operating-point estimates, 1 low-colour-support point. Output units: m3/s and W. There is no arbitrary sample-count control: the backend reads only the printed x positions, marking all extracted points. Review the orange marker and original source. Download the separate evidence ZIP.

## Other manufacturer charts

The raster workflow is available on all eight component pages. The same engine is used regardless of navigation category. For a different PDF, page or image, a preset is not offered. Select the appropriate continuous/discrete mode and use **New reviewed configuration**. The editor creates a blank configuration bound to the actual image dimensions, hash, page and image ID. Download the native chart and use a pixel-coordinate image viewer to measure bounds and tick positions; enter the labels and printed units, reviewed tick pairs, RGB colours/tolerances, expected labelled positions for discrete curves, and unit conversion factors. The editable JSON can also accept a previously prepared configuration matching the exact source. See the Step 19–21 READMEs for schema examples. At least three fit ticks and a separate check tick per continuous axis are required; no x fit is used for discrete diagrams. Only positive multiplicative unit factors are supported. Do not simply copy the reference CDU tick coordinates onto a different diagram. Curve labels, colours and SI conversions are not automatically inferred. No automatic OCR, click-to-calibrate or image-region drawing controls are included in this revision.

## Architecture and important functions

- `app.py`: navigation and workflow routing; preserves automatic KSB and reviewed XY options. Adds reviewed raster on each component page.
- `raster_workspace.py`: Streamlit file/page/image selection, preview, editable configuration, review confirmation, display and downloads. It does not calculate engineering values.
- `src/diagrams/raster_workflow.py`: `matching_preset()` compares exact source identity; `blank_configuration()` makes an unfilled source-bound template; `check_configuration()` rejects different source identities; `request_fingerprint()` binds saved results to current inputs; `run_reviewed_raster()` delegates to existing engines; `export_reviewed_raster()` serialises their original rows and evidence.
- `src/diagrams/content.py`: original Step 18 inspection.
- `src/diagrams/raster_calibration.py`, `raster_curves.py`, `raster_discrete.py`: existing Step 19–21 computation; unchanged by this update.
- Step 22 resolution experiment remains a separate terminal research workflow, unchanged.

The continuous ZIP contains raw.csv, sampled.csv, summary.csv, metadata.json, prepared_chart.png, calibration_overlay.png and curve_overlay.png. The discrete ZIP contains points.csv, summary.csv, metadata.json, prepared_chart.png and curve_overlay.png. No Excel changes are included. Source units remain in traceability fields and output values use the reviewed conversion mapping. Changing the effective inputs hides prior results until the current request is confirmed and extracted. A failed extraction does not expose a download for that request.

## Verification

```powershell
python -m unittest discover -s tests -p "test_raster*.py" -v
python -m unittest discover -s tests -v
```

Development checks: 47/47 backend tests passed (including 21 raster tests and 3 content tests). Both original PDFs were present. Four new tests check exact-source preset handling, continuous/discrete numerical equality to direct backend calls and ZIP contents, sample count changes, request invalidation, blank configuration and calibration guards. Source compilation passed. See STEP23_TEST_RESULTS.txt for the full runner log. Streamlit was not installed in the development environment, so browser controls have not been exercised here. Perform both local demos and test changing the source, settings and sample count. The existing automatic pump workflow was backend regression-tested; its browser UI should also be smoke-tested.

## Limitations

Image size provides candidate evidence, not proof an image is a chart. Native RGB images with supported masks are targeted; rasterized full-page scans and arbitrary image formats may require a different workflow. Continuous tracing is designed for distinguishable solid colour traces, discrete tracing for reviewed labelled positions. Overlapping, dashed and monochrome curves remain limited. Manual configuration and independent numerical review are still required. Software tests and withheld calibration checks do not establish engineering accuracy. Generic Excel export and final architecture evaluation remain future steps.
