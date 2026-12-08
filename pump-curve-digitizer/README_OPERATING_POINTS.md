# Step 15 — Qmin and aligned operating points

Install this update over Step 14 in the project root. No new dependency is required. Restart `python -m streamlit run app.py`.

1. Upload the KSB catalogue, select an individual chart, detect curves and review associations.
2. Extract numerical data; enable calculated efficiency only after confirming density and shaft power assumptions.
3. Optionally verify the printed efficiency markings in section 6.
4. In section 7 choose the common-flow points per impeller and click **Detect Qmin and generate operating points**. Review the green overlay, estimates and table. Download the additional CSV ZIP.
5. In section 8 download the consolidated Excel. When section 7 has completed for the current request, the workbook includes Qmin Estimates, Operating Points and a third source overlay if efficiency verification also ran. Otherwise the original Step 14 tables remain available.

## Code guide
- `src/pump_operating_points.py`: `_find_boundary()` locates a single line beside the printed Qmin label; `_intersect()` computes its intersection with each head polyline; `build_operating_points()` applies the detected calibration and generates the common flow grid. See the numbered stages and comments. `export_operating_zip()` creates the two CSVs and evidence.
- `pump_workspace.py`: section 7 controls point count, displays the estimates and exports the ZIP. Requests are keyed by the uploaded file, page and settings.
- `src/pump_excel_exporter.py`: copies these optional tables and image into the workbook; does not recompute engineering values.

## Interpretation
The Qmin label and boundary are detected from the current PDF; no page-specific indices are fixed. A 0.1 PDF-point endpoint allowance accommodates small rounding differences between separately drawn lines. The one-PDF-point review band is a chosen heuristic, not measurement uncertainty. Aligned points are distributed within the overlap of plotted head/power flow domains, not an approved operating range. Qmin is estimated separately for each diameter; rows below or near it are flagged rather than discarded. Qmax and other operating limits are not inferred. Missing NPSH remains blank, including flow outside a published NPSH curve. NPSH uses the previous shared horizontal calibration, pending independent validation. Efficiency is calculated using the explicitly confirmed density and shaft-power interpretation. The raw and sampled tables are unchanged. The aligned grid is independently configurable and is per impeller, not necessarily identical between diameters.

## Reference regression
Page 22, 100 aligned points per impeller: 500 rows; Qmin approximately 1.056, 0.966, 0.879, 0.798, 0.670 m3/h for diameters 169, 165, 155, 145, 135 mm. 61 below, 4 near and 435 above Qmin. Pages 23, 56 and 130 also tested. Unsupported or ambiguous Qmin boundaries stop this stage without losing earlier results. This is an Etanorm-format prototype, not universal recognition or an engineering certification.

Run `python -m unittest discover -s tests -v` from the project root with the reference PDF in `input/KSB_Etanorm_50Hz.pdf`. All 19 tests passed on the reference PDF during development. The live Streamlit UI remains to be tested on the user's machine.
