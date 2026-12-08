# Step 11 — Dynamic chart detection

Install this patch over the Step 10 project. Keep `app.py`, `src/pump_pdf_reader.py`, the Windows launcher and the original pilot scripts. Replace `pump_workspace.py` and `requirements-ui.txt`, and add `src/pump_chart_detector.py` and the test file.

```bat
python -m pip install -r requirements-ui.txt
python -m streamlit run app.py
```

Open Pumps, upload the booklet, choose a page, and click Detect charts and curves. Adjust the preview marker slider; this affects the overlay only, not the numerical data. Download the detection JSON and PNG for review.

## Code guide

- `_grid_panels`: find repeated vertical grid lines and corroborating horizontal grid lines. Their extents determine the plot rectangles.
- `_ticks`: locate printed tick numbers and snap their positions to actual grid lines.
- `_fit`: fit a linear coordinate conversion, check direction and residuals; reject inconsistent labels.
- `detect_charts`: read the selected page, confirm the expected metric labels for each panel, calibrate both printed m³/h axes and compare them, identify continuous monotonic long vector paths, propose diameters using nearby endpoint labels, create an annotated page.
- `pump_workspace.py`: supplies uploaded bytes and page number to the detector and shows the diagnostics. The marker slider controls how many original vertices are drawn.

## Supported scope and limitations

Experimental KSB Etanorm three-panel vector layout; not a universal PDF detector. Rules assume three stacked grids, metric labels at expected sides, linear scales, and long monotonic connected paths (at least 100 segments). Other formats, short/split paths or unusual labels can be missed. NPSH uses the common flow scale inferred from shared plot bounds and independently calibrated head/power axes; its l/s labels are not independently calibrated in this version. Diameter associations are nearest-label candidates, not validated assignments. Grid residuals are not measurement accuracy. Overlay is drawn at original PDF vertices, not a reconstruction from exported engineering data. No final numerical data export, Qmin calculation, efficiency extraction/resampling or operating-limit validation yet. Numerical point-count controls will be separate from preview markers.

Backend tested on original booklet pages 22, 23, 56 and 130: three grids and 12 candidates per page. Page 22 candidates and diameters match the pilot; page 5 rejected. Other pages still require independent visual checks. Streamlit runtime not tested in the development container.

Run regression tests from project root:

```bat
python -m unittest discover -s tests -p test_chart_detector.py
```
