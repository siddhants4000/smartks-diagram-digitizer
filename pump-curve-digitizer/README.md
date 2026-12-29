# SMART-KS Cooling Component Data Digitizer

**User guide | Workflow-first UI with persistent component/manufacturer choices — 21 December 2026**

Convert manufacturer characteristic diagrams into numerical tables for cooling-system research and digital-twin development. This is a research prototype: extracted values are graphical estimates, not certified manufacturer measurements. For code and maintenance see [README_DEVELOPER.md](README_DEVELOPER.md).

## 1. Installation and launch

Install Python and open PowerShell in the project folder (the folder containing `app.py`). On Windows, run:

```powershell
python -m pip install -r requirements.txt -r requirements-ui.txt
python -m streamlit run app.py
```

Open the local address shown in the terminal, normally `http://localhost:8501`. Alternatively, double-click `Launch_SMART_KS.bat` after installing dependencies. Stop the server with Ctrl+C. No cloud service or API key is required. Use the same Python interpreter for installation and launch. The final automated regression was verified on Python 3.13.5; earlier local development also used Python 3.14. Dependency compatibility may vary by platform.

## 2. Choose the correct workflow

The homepage opens with **four extraction methods**, not eight component cards. Select a method first, then choose the **component** and **manufacturer** from the two dropdowns on the next page. The current component choices are Pumps, Chillers, Cooling Towers, Dry Coolers, CDUs, Heat Exchangers, CRAH and CRAC. Use **All extraction methods** in the sidebar or the back button to change workflow.

**Automatic KSB Etanorm** always uses **Pumps / KSB** because it is a manufacturer-specific adapter. The reviewed vector and raster methods work across components. Choose **Other** to type a new component or manufacturer, then click **Save component for future sessions** or **Save manufacturer for future sessions**. After saving, the new option is selected and remains in the dropdown when you restart the app on the same computer. The selections appear as **user-selected UI context** in vector/raster export metadata, separate from manufacturer data verified from the original PDF. They do not automatically calibrate curves or change extraction mathematics.

| Workflow | Use when | Review required |
|---|---|---|
| Automatic KSB Etanorm | Supported individual KSB pump characteristic page | Detected curves, diameters and engineering assumptions |
| Reviewed XY diagram | Curves are selectable vector drawing paths in a PDF | Chart bounds, ticks, path IDs, units |
| Reviewed raster diagram — continuous | Embedded image with distinct solid-colour curves and regular linear/log axes | Image, pixel coordinates, colours, units |
| Reviewed raster diagram — discrete | Embedded image with explicitly labelled, irregularly spaced x values | Label positions, expected points and colours |

### Save new components and manufacturers (local memory)

1. Open **Reviewed Vector XY**, **Raster — Continuous curves** or **Raster — Discrete points**.
2. In **Component** or **Manufacturer**, select **Other (enter ... name)**.
3. Type the new name, such as `Rear Door Heat Exchangers` or `Example Cooling GmbH`.
4. Click the **Save ... for future sessions** button below the field. The new name appears as the selected dropdown choice.
5. Close and restart Streamlit. Open a reviewed method again: your saved option is available in the dropdown. You do not need to type it again.

Names are stored automatically in `data/ui_catalog.json` inside **this project folder** after the first successful save. This is a local file, not ChatGPT memory, a remote database or a manufacturer verification record. It is intentionally excluded from GitLab by `.gitignore`; a new Git clone or another computer will not contain your saved choices. To transfer them, copy `data/ui_catalog.json` into the equivalent `data/` folder of the other installation. Do not remove the file if you want to keep those names. The same saved manufacturer list is available for all component types; there are no per-component manufacturer restrictions in the reviewed workflows.

Built-in names cannot be added twice, and re-saving the same custom name ignores capitalisation and avoids duplicates. **Automatic KSB Etanorm always remains Pumps / KSB**, regardless of saved custom entries. If the file becomes unreadable, the app displays an error but still allows built-in options. It will not silently overwrite the damaged file; back it up and ask a developer to repair the JSON.

The reference PDFs in the examples are local project inputs. Because `input/` is ignored by `.gitignore`, a fresh GitLab clone may not include them. Obtain the permitted original manufacturer PDFs through the project and place them in `input/` before following the reference exercises. Vector means the PDF stores drawing geometry. Raster means it stores pixels, like a screenshot. A sharp-looking chart can still be raster. A selection/overview chart is not an individual pump characteristic. If detection fails, inspect the source instead of forcing the automatic route. Scanned full pages, arbitrary overlapping/dashed traces and automatic OCR are not generally supported.

## 3. Automatic KSB pump workflow

1. On the homepage choose **Automatic KSB Etanorm**; the component and manufacturer are fixed to Pumps / KSB. Upload the catalogue and select the one-based PDF page number (not necessarily the printed page number). Use `input/KSB_Etanorm_50Hz.pdf`, page 22, as a reference.
2. Inspect the page and click **Detect charts and curves**. Compare the overlay and proposed impeller diameters with the original. Confirm the review only if correct.
3. Set exported numerical points per continuous curve (2–1000). Preview markers control visual density, not data resolution.
4. Optionally enable calculated efficiency. Confirm the reference fluid density and that the printed power is shaft input, not electrical power. Click **Extract numerical data**.
5. Inspect head, power, NPSH and calculated efficiency as available. Download the numerical CSV ZIP.
6. Optionally **Verify published efficiency labels**; default tolerance is 0.30 percentage points. Review discrepancies and download evidence. Published efficiency labels are separate from calculated continuous efficiency.
7. Optionally **Detect Qmin and generate operating points**. Choose common-flow points per impeller; inspect the Qmin boundary and flags. These are not certified operating limits. Missing NPSH remains blank; Qmax is not inferred.
8. Download the consolidated Excel workbook. Optional tables appear when the corresponding calculation has completed for the current request.

## 4. Reviewed vector XY workflow

1. On the homepage choose **Reviewed Vector XY**, then select the component and manufacturer. Upload PDF and select page.
2. Choose a detected grid or Manual chart bounds. Bounds are left, top, right, bottom in PDF points; origin is top-left. Review the chart preview.
3. Choose each axis scale independently (`linear` or `log10`) and printed labels. Review suggested tick pairs or edit them, one `coordinate, printed value` per line. The extractor accepts two distinct ticks per axis, but use three or more whenever possible: two determine a line without independently checking its fit. X increases rightward; Y increases upward in physical values but downward in PDF coordinates. Log ticks must be positive.
4. Set minimum line segments (start with 2), inspect numbered path preview and select only the characteristic curves. Path IDs are internal PDF drawing indices, not impeller diameters. Avoid grids, axes and legend strokes.
5. Set samples per curve (2–1000) and overlay markers (2–200). In **Optional curve labels, units and held-out calibration checks**, assign readable curve names, select explicit output units or As printed, and optionally enter separate ticks not used in fitting. Default check tolerance is 1 PDF point. A failed check blocks extraction; omitted checks are disclosed.
6. Confirm the review and click **Digitise reviewed curves**. Inspect the overlay, then download the CSV ZIP and consolidated Excel workbook.

### Worked example: KSB page 22 head curve

Use the exact bundled PDF, detected grid 1, linear axes, Q [m³/h] and H [m], minimum segments 2, path 402 (verify preview), label Ø169 mm, 40 samples and 10 markers. Select m³/h → m³/s and m → m.

X fit ticks:
```text
119.776108, 0
195.144897, 2
345.908234, 6
421.277039, 8
```
Y fit ticks:
```text
197.141235, 40
314.856689, 20
373.714386, 10
```
X held-out: `270.513702, 4`; Y held-out: `255.998962, 30`. Expected 677 raw vertices, 40 samples and two passing checks. Final flow approximately 0.00244717 m³/s and head 24.7396 m. These coordinates are source-specific. Do not reuse on other charts.

## 5. Reviewed raster workflow

Choose **Raster — Continuous curves** or **Raster — Discrete points** on the homepage, select the component/manufacturer, then upload the PDF, select page and inspect the numbered image candidates. The default large-image threshold is 5% of page area; adjust only if the intended image is omitted. Select the actual chart image, not a logo. The prepared native image preserves its pixel dimensions and composites a supported transparency mask on white.

The homepage choice sets the initial structure, but you can still change **Continuous curves (linear or logarithmic axes)** or **Discrete labelled x positions (irregular axis)** inside the raster workspace if needed. For the exact reference image choose **Reviewed example for this exact image**; otherwise choose **New reviewed configuration**. JSON is structured text containing the reviewed chart settings. Do not change the source hash, page, image ID or dimensions to bypass a mismatch.

### Reference demonstrations

Use `input/3343230_Technical_Data_sheet_EN.pdf`, page 8, threshold 5%.

| Setting | Pressure drop | Cooling capacity |
|---|---|---|
| Image | 3 (1084 × 731) | 4 (945 × 661) |
| Mode | Continuous | Discrete |
| Preset | Reviewed example | Reviewed example |
| Curves | Water; Water + 25% Glycol | Five TCS flow rates |
| Samples / markers | 40 / 10 | Not applicable |
| Expected rows | 1028 raw, 80 sampled | 23 labelled points |
| Output units | m3/s, Pa | m3/s, W |
| Checks | 2 | 1 |

Confirm the settings. For continuous mode, click **Check calibration only**, then **Extract reviewed raster curves**. For discrete mode extract directly. Review the overlay and download the evidence ZIP and workbook. The discrete example has one low-support point (TCS 225 lpm at FWS 75 lpm); inspect it rather than treating it as verified. Increasing continuous samples to 100 gives 200 sampled rows, not more original information.

### Configure a new chart

Download the prepared image and use a pixel-coordinate viewer at native resolution. Do not measure coordinates from a resized browser screenshot. Origin is top-left. Enter `bounds_px` as `[left, top, right, bottom]` around the plotting area, excluding the legend. Each tick pair is `[pixel coordinate, printed value]`. Use three or more fit ticks and at least one separate check tick per calibrated axis. Continuous axes accept `linear` or `log10`. For irregular x labels, use discrete mode and list `label_positions` rather than forcing a linear fit. For each curve choose its label, RGB colour (three integers 0–255), colour-distance tolerance and, in discrete mode, `expected_x_values`. Enter the source/output units and positive multiplication factor. Record only operating conditions actually stated in the PDF in `source_context`.

Use the blank template generated by the app; the complete working examples are in `examples/`:

- [Continuous calibration](examples/cdu_pressure_p8_calibration.json)
- [Continuous curves and units](examples/cdu_pressure_p8_curves.json)
- [Discrete configuration](examples/cdu_capacity_p8_discrete.json)

For example, flow in lpm → m3/s uses factor 1/60000; bar → Pa uses 100000; kW → W uses 1000; temperature difference K → K uses 1. Raster supports multiplication only, not absolute Celsius-to-Kelvin offsets. Vector mode has separate absolute and difference temperature options. Never assume units from a curve colour. RGB tolerance is a recognition setting, not an accuracy tolerance. If traces overlap or have missing columns, revise the configuration only with source evidence; do not invent points.

## 6. Read and verify the downloads

| Worksheet | Meaning |
|---|---|
| Overview / Curve Summary | Source, mode, counts and per-curve diagnostics |
| Raw Data | Original vector vertices or pixel-centre estimates |
| Sampled Data | Interpolated points inside the observed domain |
| Labelled Points | Discrete mode only; no intermediate x values invented |
| Calibration Ticks / Checks | Fit inputs and separate verification where available |
| Review Flags | Warnings requiring attention; empty does not mean certified |
| Source Context / Metadata | Units, source identity, configuration and assumptions |
| Evidence | Original chart/overlays as available |

The automatic pump workbook has its own specialised tables. Generic workbooks contain static values, not recalculated engineering formulas. **New application CSV downloads use TAB-separated columns, not commas**, even where historical ZIP filenames still end in `.csv`. For Python, read with `csv.DictReader(file, delimiter="\t")`; the file is UTF-8 with a BOM for Excel. **Numbers are shown with two decimal places.** Values smaller than 0.01 are written in scientific notation with two mantissa decimals (for example, `0.00375` becomes `3.75E-03`) so SI flow values do not become zero. Integers, text, IDs and JSON metadata are not rounded. These text exports are rounded presentation copies, **not full-precision numerical archives**. Excel also displays two decimals (scientific notation for tiny nonzero values) while storing the underlying numeric values at its usual precision. Read `x_source_value`/`y_source_value` for original calibrated values where present and `x_value`/`y_value` with the corresponding output unit columns. Do not assume SI or printed units without checking metadata. For engineering calculations, prefer the underlying Excel numeric values and re-verify against the source diagram.

Before using data in a digital twin: compare overlay against the original, inspect calibration and review flags, independently read representative points including endpoints and interior positions, record discrepancies and operating conditions, and confirm units. Passing software tests or held-out ticks does not establish engineering accuracy. Keep the original PDF and evidence alongside the exported data subject to source permissions.

The **vector path-candidate table** has an explicit **Download path candidates (tab-separated, 2 decimals)** button. Use it instead of Streamlit's built-in dataframe CSV menu, which may still export comma-separated raw values.

## 7. Troubleshooting

| Problem | Action |
|---|---|
| Module not found | Run from project root; install both requirements files. Check `src/diagrams/vector_review.py` exists. Do not put it in `src/` instead. |
| No charts/paths detected | Check page and representation; try reviewed raster for embedded images or manual vector bounds. |
| Source mismatch | Use exact PDF/image or create a new reviewed configuration. |
| Calibration fails | Recheck axis scale, coordinates, units and held-out values. Do not loosen tolerance merely to pass. |
| Missing or ambiguous colour trace | Inspect RGB, plot bounds, gaps and overlap; unsupported traces may require manual review. |
| Old result disappears | Changed inputs require new confirmation and extraction. |
| Excel export fails | Keep the CSV ZIP; inspect terminal error and XlsxWriter installation. |

## 8. Current scope

Automatic recognition is limited to supported KSB Etanorm layouts. Generic reviewed workflows are available for all eight predefined categories and saved custom names but require source-specific configuration; not all manufacturers have been validated. There is no automatic OCR, general legend recognition, click-to-calibrate interface or direct digital-twin ingestion. Resolution, compression, line thickness and ambiguity affect raster estimates. See the developer guide for validation evidence and planned extensions.
