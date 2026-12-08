# Step 12 — Numerical extraction and configurable resolution

Install this incremental patch over the Step 11 application. Replace `pump_workspace.py`, add `src/pump_numerical_extractor.py` and `tests/test_numerical_extractor.py`. No changes to app.py, dependencies, existing detector, or eight original pilot scripts are necessary.

Run from the project root:

```bat
python -m streamlit run app.py
```

1. Select Pumps, upload your KSB PDF and select page 22 (or another supported individual chart).
2. Click Detect charts and curves. Verify each candidate diameter association against the original chart. The existing preview marker control changes the displayed overlay only.
3. Scroll to Numerical extraction and output resolution. Confirm your review and choose the number of numerical points per continuous curve (2–1000, default 100).
4. Optionally enable calculated pump efficiency, select its own point count and confirm the reference density and shaft-power assumption. The default 1000 kg/m³ comes from the original pilot; the user must verify that it applies to their PDF.
5. Click Extract numerical data. Review the tables, warnings and scatter plots; download the CSV ZIP. Changing numerical settings requires clicking Extract again.

## Where each number comes from

`src/pump_numerical_extractor.py`, function `extract_numerical`, contains numbered comments explaining each stage:

| Stage | Data generation |
|---|---|
| 1 | `inspect_page()` and `detect_charts()` read actual labels, tick calibrations and drawing paths from the selected PDF. |
| 2 | Check that proposed diameter associations and expected metric axes agree with detected labels. Reject ambiguities rather than guessing. |
| 3 | `points = np.array(...)` retrieves the polyline's PDF x/y vertices. |
| 4 | `q = _convert(...)` converts x to flow, `value = _convert(...)` converts y to head, power or NPSH using detected calibration. |
| 5 | Store every original calibrated vertex together with PDF coordinates, source hash, drawing index, pump metadata and source axis labels. |
| 6 | `np.linspace()` generates exactly the requested number of equally spaced flow values in the non-negative plotted range; `np.interp()` calculates corresponding values from adjacent original vertices. |
| 7 | If enabled, use interpolated H and P over their common domain and `100 * density * G * (q/3600) * h / (p*1000)` to calculate efficiency. These values are not additional published labels. |
| Export | `csv_bytes()` and `export_zip()` create the downloadable numerical tables and metadata. |

Source labels and units are verified against the extracted PDF text, while machine-readable column names are a documented schema mapping (`SCHEMA`). `raw_points` and `sampled_points` are computed counts, not printed PDF labels. The application does not read an old output CSV to generate new data.

## Files inside the downloaded data ZIP

- `raw_head.csv`, `raw_power.csv`, `raw_npsh.csv`: original vector vertices in engineering units and PDF coordinates.
- `sampled_head.csv`, `sampled_power.csv`, `sampled_npsh.csv`: requested number of equally spaced flow samples per detected curve. Endpoints included; no extrapolation. This is not a common flow grid across different curves.
- `calculated_efficiency.csv`: optional calculated efficiencies with density, interpolated head/power and both source drawing IDs.
- `curve_summary.csv`: source labels, curve identity, original and sampled point counts, ranges.
- `metadata.json`: exact source identity, printed labels, source text, tick fits, detection candidates, schema mapping and assumptions.
- `READ_ME.txt`: interpretation and limitations.

## Regression results

Tested on the original 208-page KSB booklet. Page 22: 3312 head, 4000 power and 498 NPSH raw points. With 100 samples per curve and 100 calculated efficiency samples per impeller at assumed density 1000 kg/m³, 1200 interpolated rows and 500 efficiency rows. With 40 and 25 points respectively, 480 and 125 rows; all raw rows are identical. Against the original manually configured pilot, matching every drawing index and vertex number, maximum differences were below 0.000137 m³/h, 0.000002 m head, 0.000047 kW power, and 0.000356 m NPSH. Differences arise from the automatic multi-tick fit and pilot rounding; this is a regression comparison, not an accuracy estimate. Pages 23, 56 and 130 also exported successfully (10 points per curve, calculated efficiency disabled); page 5 rejected. Five new numerical tests and four existing detector tests passed. Run:

```bat
python -m unittest discover -s tests -v
```

## Limitations

The detector is still experimental and supports only the tested Etanorm layout. Curve associations require review. Qmin and maximum operating limits have not been integrated, so the sampled domain is the plotted non-negative range rather than an approved operating range. NPSH uses the shared head/power flow calibration, and independent validation of its own l/s axis is pending. No NPSH is inferred for unlabelled diameters. Dynamic recognition and verification of published efficiency labels is still pending. Reference density and shaft input are explicit calculation assumptions. Frequency, fluid temperature and material conditions are not yet extracted from booklet notes. The ZIP contains CSV files, not an automatically formatted Excel workbook. Independent human validation and wider PDF layout coverage remain necessary. The backend and syntax were tested; Streamlit itself is not installed in the development container and the new UI needs a local browser test.
