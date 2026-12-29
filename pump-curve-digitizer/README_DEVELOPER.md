# SMART-KS Cooling Component Data Digitizer — Developer guide

**Workflow-first UI and local dropdown persistence | Architecture, maintenance and validation | 21 December 2026**

This guide describes the workflow-first UI branch built on the Step 27 export-format baseline, including the final Step 26 numerical verification results. For installation and UI walkthroughs see [README.md](README.md). The aim is to digitise manufacturer characteristic diagrams without duplicating generic mathematics for every cooling component. The code is a research prototype, not an engineering certification tool.

## 1. Repository and execution

```text
app.py                         Workflow-first dashboard, context dropdowns and routing
ui_catalog.py                  Pure workflow/component/manufacturer catalogue and guards
ui_catalog_store.py            Local JSON persistence and safe option merging
data/ui_catalog.json           Machine-local saved custom names (Git-ignored; created on first save)
pump_workspace.py              Active automatic KSB UI
diagram_workspace.py           Active reviewed vector UI
raster_workspace.py            Active reviewed raster UI
src/diagrams/                  Shared geometry, calibration, extraction and exports
src/pump_*.py                  Specialised KSB backend (except legacy workspace)
src/extract_*.py, verify_curve.py, consolidate_curves.py, inspect_pdf.py
                               Historical pilot scripts
examples/                      Source-bound reviewed JSON configurations
input/                         Local reference PDFs (ignored by Git)
output/                        Local generated evidence (ignored by Git)
tests/                         unittest regression suite
requirements*.txt              Backend and UI dependencies
```

Run from root with `python -m pip install -r requirements.txt -r requirements-ui.txt` and `python -m streamlit run app.py`. PyMuPDF reads PDF geometry/text/images; NumPy handles fitting and sampling; Streamlit handles interaction; XlsxWriter writes workbooks; pandas and matplotlib support historical scripts. No external service is required. `Launch_SMART_KS.bat` starts a loopback-bound server on Windows. Final regression used Python 3.13.5; earlier local development also used Python 3.14. Reference PDFs are local inputs ignored by `.gitignore`, so a fresh clone may require obtaining them separately through permitted project channels.

**Duplicate files:** the supplied archive contains `src/pump_workspace.py`, `src/excel.py` and `src/vector_review.py` in addition to the active root workspace and `src/diagrams/` modules. Current root UI imports the latter active paths. Do not edit the duplicate copies expecting the UI to change. They are retained in this documentation-only update; audit other callers before deleting them.

### Persistent dropdown catalogue (Step 29)

Only new **component and manufacturer names** are stored; the extraction methods remain fixed and the automatic KSB adapter still enforces Pumps/KSB. `ui_catalog_store.py` reads and writes `<project root>/data/ui_catalog.json` in UTF-8. Missing file means an empty custom catalogue; the first successful Save action creates the directory and file. The file is Git-ignored so a GitLab clone does **not** automatically inherit a person's local choices. To move settings between computers, copy this JSON file explicitly. This is local application storage, not ChatGPT memory or digital-twin data.

Schema v1 example (illustrative, not shipped as user data):

```json
{
  "schema_version": 1,
  "components": [{"id": "custom_rear_door", "name": "Rear Door"}],
  "manufacturers": [{"id": "custom_example_cooling", "name": "Example Cooling"}]
}
```

`load_custom_catalog()` validates the schema, prevents duplicate IDs/names and refuses corrupt files rather than discarding them. If loading fails, `app.py` retains built-in options so the normal extraction workflows remain usable; saves still refuse to overwrite a corrupt file. `add_catalog_entry()` normalizes names, checks built-in choices, handles slug collisions and atomically replaces the JSON file using a same-directory temporary file and `os.replace()`. `catalog_options()` merges stored names into the original dropdowns, retaining **Other** at the bottom. The save buttons use Streamlit callbacks, which run before the next widget render, so a newly saved option can safely become the selected choice. Failed writes show a warning and do not claim a save. Changing context remains part of the existing vector/raster request identity, invalidating stale exports.

**Scope and maintenance:** The local JSON file is for a single local Streamlit installation. It is not safe for multiple simultaneous writers on a shared/network folder (atomic replacement avoids partial files but not competing updates); use a database and transaction/locking policy if multi-user storage becomes necessary. Do not add manufacturer-specific extraction privileges based only on names typed into the dropdown. Preserve the stored IDs if extending the schema. Back up `data/ui_catalog.json` before manual edits or schema migrations. Tests use temporary directories and do not touch the user's live file.

## 2. Architecture and ownership

**Workflow-first UI routing:** `app.py` shows four method cards: Automatic KSB, reviewed vector XY, continuous raster and discrete raster. On selection it collects review-context labels using the pure `ui_catalog.resolve_context()` rules, then calls the existing root-level pump/vector/raster workspaces. Raster cards set the initial internal mode without removing the original radio control. User context is kept under `metadata.ui_selection` and is bound into the UI request identity, so a manufacturer/component change cannot reuse a stale result. The presets and extraction algorithms remain source-based. Custom choices are persisted to the local JSON file by `ui_catalog_store.py` and merged into dropdowns on each rerun; this does not change PDF-derived source facts.

```mermaid
flowchart TD
 A[app.py: workflow-first router] --> B[diagram_workspace.py]
 A --> C[raster_workspace.py]
 A --> D[pump_workspace.py]
 B --> E[xy.py: vector geometry]
 C --> F[raster_workflow.py]
 F --> G[raster_curves.py: continuous]
 F --> H[raster_discrete.py: labelled points]
 D --> I[pump adapter: detection and engineering]
 E --> J[axes.py and sampling.py]
 G --> J
 H --> J
 I --> J
 E --> K[vector_review.py]
 K --> L[Generic Excel and CSV ZIP]
 G --> L
 H --> L
 I --> M[Specialised pump exports]
```

The UI owns inputs, review confirmations, previews and download state; backends own numerical transformations. The dashboard selects the extraction **workflow first**, then review context. Component and manufacturer selectors are context, not an algorithm selector. Source representation and axis structure determine extraction strategy. Keep engineering formulas in specialised adapters. Do not merge raster and vector recognition merely because both ultimately produce XY values.

## 3. Shared modules and data flow

| Module under `src/diagrams/` | Responsibility |
|---|---|
| `pdf.py` | Page count, checked one-based page access and preview |
| `content.py` | Vector/image inventory and large-image candidate filtering |
| `grid.py` | Propose grid panels and match printed ticks to grid coordinates |
| `geometry.py` | Extract polyline vertices, candidate filtering, marker selection |
| `axes.py` | Fit linear/log10 axes, convert and invert coordinates |
| `sampling.py` | Validate counts, bounded interpolation in physical or plotted space |
| `xy.py` | Inspect vector page, list paths, extract reviewed XY and ZIP |
| `vector_review.py` | Copy result, attach reviewed names, explicit unit conversions and held-out checks |
| `raster_calibration.py` | Native image preparation and calibration evidence |
| `raster_curves.py` | Continuous solid-colour trace and sampling |
| `raster_discrete.py` | Explicit labelled x positions, expected coverage and support flags |
| `raster_workflow.py` | Exact-source presets, blank templates, request identity, routing and ZIP |
| `raster_quality.py` | Separate controlled resolution benchmark |
| `export.py` / `excel.py` | CSV serialisation / generic workbook from existing rows |

### Vector extraction

`inspect_xy()` proposes panels and labels; `list_paths()` filters drawing candidates within bounds. `extract_xy()` uses reviewed drawing IDs and original vertices, fits each axis and generates raw and sampled rows plus overlay. `review_vector_result()` adds source/output unit fields and readable labels without changing original geometry. The automatic KSB adapter uses its own recognition logic but shares numerical utilities.

### Calibration and sampling

For coordinate p, linear value = a*p+b; logarithmic value = 10**(a*p+b). `fit_axis()` fits physical values or log10 values with NumPy, requires three ticks by default (the reviewed vector extractor explicitly permits two), rejects duplicate/non-finite coordinates, wrong direction and residual above 0.2% of fitted scale span. Three or more fit ticks are recommended, since two cannot independently establish a fit residual. `fit_linear_axis()` is the legacy automatic linear route. X slope positive, Y negative for top-left origin. PDF coordinates are points; raster coordinates are native pixels. `invert()` maps values back to coordinates for review. Held-out ticks are excluded from fit; vector default tolerance 1 PDF point (optional), raster 1.5 pixels (required for calibrated axes). These are positional consistency thresholds, not physical uncertainty bounds.

`sample_plot()` interpolates in plotted space, preserving logarithmic geometry; `sample_linear()` handles bounded physical-flow sampling. Raw rows remain separate. No extrapolation beyond observed domains. Marker count controls display only. Discrete labelled positions must not be resampled.

### Raster extraction

`native_chart()` reads the selected embedded image and composites supported soft masks on white without resizing. `calibrate_raster()` checks source identity, bounds and tick fit/checks. `trace_colour()` selects pixels by Euclidean RGB distance within the plot and estimates the centre of each occupied vertical run. Empty traces, interior gaps and multiple distinct runs are rejected. Pixel counts are support diagnostics, not uncertainty. `extract_raster_curves()` maps centres through calibration and samples the observed domain. `extract_discrete()` uses explicitly labelled x columns, fits only y, checks expected coverage and flags low colour support; no interpolation. Similar colours, crossings and compression can still cause errors.

`matching_preset()` binds examples to exact hash/page/image/dimensions. `blank_configuration()` supplies source-bound empty fields. `check_configuration()` checks all identity fields on calibration/discrete config and hash/page/image on continuous curve config. `request_fingerprint()` hashes effective settings; changing them invalidates prior confirmation/results. `run_reviewed_raster()` delegates to the engines and blocks failed calibration. `export_reviewed_raster()` serialises existing rows and evidence, not a second extraction.

## 4. Specialised pump adapter

| Module | Entry point and role |
|---|---|
| `pump_pdf_reader.py` | `inspect_page()` reads selectable text and source metadata |
| `pump_chart_detector.py` | `detect_charts()` recognises supported panel layout, ticks and proposed diameter associations |
| `pump_numerical_extractor.py` | `extract_numerical()` extracts H/P/NPSH, samples curves and optionally calculates efficiency |
| `pump_efficiency_verifier.py` | `verify_efficiency_labels()` associates printed ticks and compares published vs calculated efficiency |
| `pump_operating_points.py` | `build_operating_points()` detects Qmin boundary, intersects head curves and aligns H/P on common flow |
| `pump_excel_exporter.py` | `export_excel()` packages existing results and optional verification/operating tables |

Efficiency = rho*g*Q*H/Pshaft, using m3/s and W; percentage output multiplies by 100. Density and shaft-power interpretation must be confirmed. Published efficiency labels are independent discrete observations, not interpolated calculated labels. Default comparison tolerance 0.3 percentage points is provisional. Qmin is a geometric estimate; aligned points span overlap of head/power domains, not an approved operating envelope. Qmax is not inferred. Missing NPSH remains blank; its horizontal calibration still requires independent validation. Reference Qmin values on page 22 are approximately 1.056, 0.966, 0.879, 0.798, 0.670 m3/h for 169, 165, 155, 145, 135 mm. Unsupported/ambiguous layout should stop instead of guessing.

## 5. Parameter ownership and extension policy

| Parameter | Owner / class | Guidance |
|---|---|---|
| Component/manufacturer names | ui_catalog.py / app.py | JSON-persisted custom entries in ui_catalog_store.py; user selection recorded separately from verified PDF metadata |
| Source hash, page, image dimensions | provenance / raster_workflow | Never silently rebind presets |
| Image area threshold (5%) | content / detection | Candidate filter only |
| Bounds, labels, ticks | reviewed diagram configuration | Source-specific, coordinate system explicit |
| Scale linear/log10 | axes / shared mathematics | Independent per axis |
| Minimum segments, path IDs | geometry / vector | IDs not semantic labels |
| RGB, tolerance, expected coverage | raster engines / recognition | Source-specific; reject ambiguity |
| Continuous/discrete | raster_workflow / strategy | No arbitrary sampling for irregular x |
| Samples 2–1000 | sampling / numerical | Raw data invariant |
| Markers 2–200 | geometry / display | No effect on numerical data |
| Fit residual / held-out tolerance | axes and review / verification | Do not equate pixels, PDF points or engineering error |
| Source/output units, labels | vector_review / raster JSON | Explicit, preserve original values |
| Operating conditions | source_context | Transcribe only documented conditions |
| Density, shaft power, Qmin, NPSH | pump adapter / engineering | Keep separate from generic XY |
| DPI, dark threshold, guide | raster_quality / experiment | Not production raster defaults |
| Export schema | export, excel, pump_excel_exporter | Copy values, preserve evidence and flags |

Vector conversion registry supports identity/as-printed and explicit factors/offsets, including separate absolute Celsius and temperature-difference options. Raster uses positive multiplicative factors only. Do not merge conversion code without preserving these differences and adding tests. No new script is required merely because x changes from flow to capacity or y from pressure to temperature.

## 6. Configuration and output contracts

The JSON examples are executable reference configurations, not generic defaults. See [examples/](examples/). Continuous uses separate calibration and curve objects; discrete uses one object. `bounds_px` is left/top/right/bottom; axis tick pairs are coordinate then physical value. `source_sha256`, `pdf_page`, `image_id`, `width_px`, `height_px` identify the native image. Axis keys: `source_label`, `unit`, `scale`, `fit_ticks`, `check_ticks`; discrete x uses `label_positions`. Curves contain `label`, `rgb`, `tolerance`; discrete also requires `expected_x_values` and may carry `parameters`. Units map x/y to `source_unit`, `output_unit`, `factor`. `source_context` stores reviewed conditions. Consult actual example files for exact syntax. Raster calibration tolerance is fixed in the current backend, not a configurable JSON field.

Generic vector result has raw/sampled/summary/metadata and overlay; continuous raster has raw/sampled/summary/metadata and prepared/calibration/curve evidence; discrete has points/summary/metadata and prepared/curve evidence. `x_value`/`y_value` represent selected output units when converted; source fields preserve original calibrated values. Legacy vector as-printed results remain valid. Read unit metadata, not assumptions. Reviewed vector/raster results add `metadata.ui_selection` with the selected workflow, component and manufacturer. This is **user-entered context**, not source-derived verification; a change to the context invalidates the displayed result until re-confirmed and re-extracted. Excel copies values into numeric cells, retains review flags and metadata, embeds evidence and does not recompute. Application CSV downloads (including ZIP members named `.csv` for backwards-compatible filenames) now use `delimiter="\t"` and `format_export_number()` from `src/diagrams/export.py`. Human-readable floating values have two decimals; tiny nonzero SI values use two-decimal scientific notation. This is a presentation format and **is lossy**. Source numeric objects and extraction results remain unrounded; workbook numeric cells keep their stored precision and only display two decimals (scientific for tiny numbers). JSON metadata is not rounded. Historical standalone pilot scripts outside the shared application exporter retain their existing CSV conventions. Streamlit's built-in dataframe menu also retains its own CSV convention; the reviewed vector candidate table has an explicit TSV download. Generic Excel sheet layout is documented in the user guide. Keep specialised pump schema separate. Do not silently change field semantics; document migration and test consumers.

**Migration note:** existing code that consumes application-generated CSV ZIP members must set `delimiter="\t"` when reading. Comma-separated files created by earlier versions and the historical standalone scripts are unchanged. Keep two-decimal exports out of iterative numerical calculations; use internal floats or the Excel workbook and preserve original source metadata for reproducibility.

## 7. Command-line tools and reproducibility

Run from project root with the exact reference PDFs. These commands do not require Streamlit.

```powershell
python inspect_diagram_content.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --page 8 --out output/content_cdu_p8
python calibrate_raster_chart.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --config examples/cdu_pressure_p8_calibration.json --out output/raster_calibration_cdu_p8
python extract_raster_chart.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --calibration examples/cdu_pressure_p8_calibration.json --curves examples/cdu_pressure_p8_curves.json --out output/raster_curves_cdu_p8 --points 100 --markers 20
python extract_discrete_raster_chart.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --config examples/cdu_capacity_p8_discrete.json --out output/raster_capacity_cdu_p8
python compare_raster_resolution.py --pdf input/KSB_Etanorm_50Hz.pdf --config examples/ksb_power_p22_resolution.json --out output/resolution_ksb_p22
python audit_catalogue.py --pdf input/KSB_Etanorm_50Hz.pdf --output output/catalogue_audit
```

Reference SHA-256 (verified against supplied archive):

- `3343230_Technical_Data_sheet_EN.pdf`: `ab86ef8b4269d62ea23cf506e4eeb652be59a408cd952e32e20218666f475b3b`
- `KSB_Etanorm_50Hz.pdf`: `9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38`

## 8. Validation evidence and limitations

**Step 29 local dropdown persistence verification (21 December 2026):** **80/80 automated tests passed** in **32.182 seconds** in the development container. The additional 11 tests verify save/reload across fresh sessions, reuse of stored component/manufacturer dropdown choices, duplicate protection, stable IDs including slug collisions, damaged-file protection with working built-in fallbacks, and fixed KSB routing. The prior 69-test baseline and all existing extraction/format tests passed. Interactive browser save/restart behaviour should still be checked in the local Streamlit app before merging. Extraction algorithms remain unchanged.

**Workflow-first UI verification (21 December 2026):** **69/69 automated tests passed** in 30.513 seconds in the development container. Ten new tests cover catalogue validation, workflow-first homepage routing, method-specific raster defaults and restricted KSB routing. All earlier extraction/export tests passed with the bundled reference PDFs. The new browser UI was **not visually tested in Streamlit** here; run the local Streamlit smoke test before merging this branch. No numerical extraction code was intentionally modified.

**Step 27 export-format regression (18 December 2026):** **59/59 automated tests passed** after the tab-separated/two-decimal export changes, including four new formatting tests and all 55 pre-existing tests. See `STEP27_TEST_RESULTS.txt` in the delivered update package (the test log is not necessarily tracked in GitLab). This verifies the Python backends on the included reference PDFs, not browser toolbar behaviour; Streamlit's own dataframe CSV menu is outside the application's formatting control.




**Final Step 26 verification (18 December 2026):** All **55/55 automated tests passed** in **37.333 seconds** on Python **3.13.5**, with no reported errors, failures or skips, against `SMARTKS_Step26_Documented_Project.zip`. This supersedes the earlier 51-test baseline. All main source modules also compiled successfully. The test run verified the source snapshot; the GitLab remote and browser-based Streamlit UI were **not** independently exercised by this run. Local UI smoke testing is still recommended before handover.

Independent graphical cross-checks also passed: **14/14** CDU page 8 pressure-drop points, **23/23** CDU page 8 labelled cooling-capacity points, **14/14** CDU page 9 temperature-difference points, and **6/6** approximate KSB head-curve visual readings (57 checks total). The KSB reviewed vector example also passed **2/2** held-out calibration ticks. These compare extracted results with **graphically read source diagrams**, not independently measured physical performance; they are not certification or universal manufacturer coverage. One CDU capacity point (TCS 225 lpm, FWS 75 lpm, approximately 43.02 kW) still has a `low_colour_support_review` flag and requires human review before engineering use.

The detailed `FINAL_VALIDATION_REPORT.md`, `regression_tests.log`, numerical spot-check CSVs and overlays were delivered separately in `SMARTKS_Final_Validation_Evidence.zip`. They are **not automatically present in this source repository**. The original reference PDFs match the hashes below in the validated source snapshot, but may be absent from a fresh GitLab clone because `input/` is ignored. Historical `TEST_REPORT.md`, `STEP*_TEST_RESULTS.txt`, `test_results.txt` and `DEVELOPMENT_LOG.md` remain dated development evidence, not superseding the final verification. If exact source PDFs are missing, review test skip counts rather than treating a passing suite as source-PDF validation.

```powershell
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p "test_vector_review.py" -v
python -m unittest discover -s tests -p "test_raster*.py" -v
```

| Reference case | Expected evidence |
|---|---|
| KSB page 22 | Automatic individual chart; reviewed path 402, 677 raw vertices / 40 samples |
| CDU page 8 image 3 | 510 water + 518 glycol raw estimates; 200 samples at 100/curve; 2 checks |
| CDU page 8 image 4 | 5 curves, 23 labelled points, 1 low-support flag |
| Step 25 negative check | Change held-out Q=4 to 4.1 at same coordinate; reject extraction |
| CDU page 9 image 3 | 2 ATD/server ΔT curves; 876 raw and 80 sampled points; 2 calibration checks and 14 independent graphical points pass; source-bound JSON is in the separate validation evidence package |

### Controlled resolution experiment

KSB page 22, 169 mm shaft-power curve, 131 requested flows from 1.25 to 7.75 m3/h. Render at 300/150/75 DPI with the same vector-derived calibration and reviewed approximate search corridor. Dark threshold 150 and grid occupancy 0.65 remain fixed. Compare at actual pixel-centre flow to interpolated vector reference; reject missing/ambiguous/clipped runs. Report coverage and errors on common accepted targets, not only successful points at each DPI.

| DPI | Accepted / 131 | Common-target MAE (kW) | Common-target RMSE (kW) |
|---:|---:|---:|---:|
| 300 | 84 | 0.000511 | 0.000617 |
| 150 | 82 | 0.001268 | 0.001509 |
| 75 | 93 | 0.002385 | 0.002744 |

75 target IDs were common. Higher resolution reduced common-target MAE by about 78.6% from 75 to 300 DPI, but coverage was not monotonic. This isolates pixel tracing/rendering on one reviewed curve; it is not an independent end-to-end screenshot calibration or physical accuracy test. Outputs include chart/overlay PNGs, comparison_points.csv, resolution_summary.csv and experiment_report.json. Rendering versions can affect results.

### Catalogue and engineering validation

The catalogue audit records one row per page, including failures and reasons. It is not a universal recognition claim. Inspect `output/catalogue_audit/` when available. Independently read source points across curves, compare units and conditions, record absolute/relative deviations and reviewer decisions. Calibration residuals, marker alignment, passing tests and low-support flags do not quantify complete engineering uncertainty. Do not claim certified accuracy.

## 9. Maintenance and adding support

1. Identify whether a new diagram is vector or raster and continuous or discrete. Try existing reviewed route before adding code.
2. Add a source-bound JSON example if existing algorithms suffice. Keep manufacturer-specific recognition or formulas in a separate adapter only when justified.
3. Add synthetic tests for mathematics and failure guards, then exact-source regression tests where permitted. Check raw data invariance under sample/marker changes, bounds, units, metadata and evidence.
4. Keep UI confirmation tied to effective inputs. Do not expose stale downloads after changes or failures. Test browser workflow and workbook readability locally.
5. Update these two guides and development/test evidence. Review `git diff` and `git status` before committing. `.gitignore` excludes local input/output data, virtual environment and bytecode. Do not force-add manufacturer PDFs or generated evidence without permission.

Future work: optional multi-user catalogue storage and editing/deleting saved entries, OCR/legend recognition, click-based calibration, overlapping/dashed/monochrome traces, full-page scanned charts, broader manufacturer validation, consistent shared unit registry, independent NPSH calibration and digital-twin ingestion contract. Prioritise measured evidence over broad automatic-recognition claims.

## 10. Source function index

The following index is generated from the actual Python source in the supplied snapshot. Links target function definitions rather than historical step descriptions. Private helpers are included for maintenance. Duplicate inactive copies are excluded from the index; historical pilot scripts are included.

### `app.py`

| Function | Purpose |
|---|---|
| [`navigate()`](app.py#L38) | Select the active extraction method (or homepage), rejecting unknown IDs. |
| [`show_sidebar()`](app.py#L45) | Show the four extraction methods in sidebar navigation. |
| [`show_home()`](app.py#L67) | Display the four extraction methods directly on the homepage. |
| [`save_custom_choice()`](app.py#L98) | Button callback that saves a new name before the next Streamlit rerun. |
| [`show_review_context()`](app.py#L122) | Collect component/manufacturer selections; enforce fixed KSB context. |
| [`show_workflow()`](app.py#L194) | Connect the chosen method to an unchanged extraction workspace. |

### `ui_catalog.py`

| Function | Purpose |
|---|---|
| [`_custom_label()`](ui_catalog.py#L62) | Validate a reviewed custom label. |
| [`_slug()`](ui_catalog.py#L72) | Normalize a custom component name into a safe internal ID. |
| [`resolve_context()`](ui_catalog.py#L80) | Return validated UI context; lock Automatic KSB to Pumps/KSB. |

### `ui_catalog_store.py`

| Function | Purpose |
|---|---|
| [`load_custom_catalog()`](ui_catalog_store.py#L67) | Read and validate local saved names; accept a missing file. |
| [`catalog_options()`](ui_catalog_store.py#L81) | Merge built-in and user-added dropdown names. |
| [`add_catalog_entry()`](ui_catalog_store.py#L93) | Validate and atomically persist a new choice; return its stable ID. |

### `audit_catalogue.py`

| Function | Purpose |
|---|---|
| [`audit()`](audit_catalogue.py#L27) | Record one row per PDF page, preserving failures and their reasons. |

### `calibrate_raster_chart.py`

| Function | Purpose |
|---|---|
| [`main()`](calibrate_raster_chart.py#L8) | Load the selected PDF/configuration; save calibrated image and evidence. |

### `compare_raster_resolution.py`

| Function | Purpose |
|---|---|
| [`main()`](compare_raster_resolution.py#L9) | Read source/configuration, construct vector reference and export comparison. |

### `diagram_workspace.py`

| Function | Purpose |
|---|---|
| [`parse_ticks()`](diagram_workspace.py#L16) | Parse one 'PDF coordinate, printed value' pair per line. |
| [`format_ticks()`](diagram_workspace.py#L31) | Display suggested coordinate/value pairs in an editable text field. |
| [`show_diagram_workspace()`](diagram_workspace.py#L36) | Render upload, diagram choice, reviewed calibration and export controls. |

### `extract_discrete_raster_chart.py`

| Function | Purpose |
|---|---|
| [`main()`](extract_discrete_raster_chart.py#L9) | Read source/config, extract labelled points and write evidence files. |

### `extract_raster_chart.py`

| Function | Purpose |
|---|---|
| [`main()`](extract_raster_chart.py#L9) | Load source/configuration and save numerical tables and evidence. |

### `inspect_diagram_content.py`

| Function | Purpose |
|---|---|
| [`main()`](inspect_diagram_content.py#L10) | Read a user-selected PDF page and write inventory, overlay and images. |

### `pump_workspace.py`

| Function | Purpose |
|---|---|
| [`cached_count()`](pump_workspace.py#L26) | Internal helper; see implementation and callers. |
| [`cached_inspection()`](pump_workspace.py#L33) | Internal helper; see implementation and callers. |
| [`cached_detection()`](pump_workspace.py#L40) | Cache detection results for the exact uploaded document and settings. |
| [`show_pump_workspace()`](pump_workspace.py#L47) | Draw the upload controls and display information read from the PDF. |
| [`cached_numerical()`](pump_workspace.py#L195) | Recalculate only when the file, page or extraction settings change. |
| [`show_numerical_workspace()`](pump_workspace.py#L202) | Display numerical settings and export independently of preview markers. |
| [`cached_efficiency_verification()`](pump_workspace.py#L295) | Cache the verification for the exact numerical result and tolerance. |
| [`show_efficiency_verification()`](pump_workspace.py#L302) | Read printed efficiency labels, compare them and expose the evidence. |
| [`cached_excel()`](pump_workspace.py#L348) | Only rebuild the workbook when extraction or evidence changes. |
| [`show_excel_export()`](pump_workspace.py#L355) | Export the CURRENT request, never a saved workbook from a different page. |
| [`cached_operating()`](pump_workspace.py#L381) | Cache only the matching source, numerical result and resolution. |
| [`show_operating_workspace()`](pump_workspace.py#L388) | Generate additional review tables without modifying raw curve data. |

### `raster_workspace.py`

| Function | Purpose |
|---|---|
| [`cached_inspection()`](raster_workspace.py#L26) | Cache the actual page inventory and preview, not guessed chart identity. |
| [`cached_native_chart()`](raster_workspace.py#L33) | Cache native image preparation, including its source transparency mask. |
| [`json_text()`](raster_workspace.py#L38) | Display a configuration or metadata dictionary as readable JSON. |
| [`edit_configuration()`](raster_workspace.py#L43) | Edit reviewed settings in the browser; keep exact configuration structure. |
| [`display_result()`](raster_workspace.py#L64) | Show exact backend output and offer a downloadable evidence archive. |
| [`show_raster_workspace()`](raster_workspace.py#L118) | Render the complete reviewed raster workflow for any component category. |

### `src/consolidate_curves.py`

| Function | Purpose |
|---|---|
| [`read()`](src/consolidate_curves.py#L30) | Internal helper; see implementation and callers. |
| [`write()`](src/consolidate_curves.py#L35) | Internal helper; see implementation and callers. |
| [`number()`](src/consolidate_curves.py#L40) | Internal helper; see implementation and callers. |
| [`interp()`](src/consolidate_curves.py#L45) | Linear interpolation in the actual sampled domain; never extrapolate. |
| [`consolidate()`](src/consolidate_curves.py#L59) | Validate source identity and produce four datasets plus a verification ledger. |

### `src/diagrams/axes.py`

| Function | Purpose |
|---|---|
| [`fit_linear_axis()`](src/diagrams/axes.py#L6) | Fit a linear coordinate-to-value mapping and check all observed ticks. |
| [`fit_axis()`](src/diagrams/axes.py#L32) | Fit (PDF coordinate, physical value) pairs for one chosen axis scale. |
| [`convert()`](src/diagrams/axes.py#L57) | Return engineering values for scalar/array PDF coordinates. |
| [`invert()`](src/diagrams/axes.py#L71) | Return PDF coordinates from engineering values for visual checks. |

### `src/diagrams/content.py`

| Function | Purpose |
|---|---|
| [`inspect_content()`](src/diagrams/content.py#L13) | Return page evidence, original candidate image bytes and a review PNG. |

### `src/diagrams/excel.py`

| Function | Purpose |
|---|---|
| [`_flatten()`](src/diagrams/excel.py#L19) | Keep every metadata leaf, including list positions and empty containers. |
| [`_calibration()`](src/diagrams/excel.py#L31) | Separate fitted ticks from independent held-out checks, if supplied. |
| [`export_diagram_excel()`](src/diagrams/excel.py#L56) | Return a single XLSX, with source provenance, data, metadata and evidence. |

### `src/diagrams/export.py`

| Function | Purpose |
|---|---|
| [`format_export_number()`](src/diagrams/export.py#L13) | Display ordinary floats to two decimals and small nonzero values in scientific notation. |
| [`csv_bytes()`](src/diagrams/export.py#L33) | Write UTF-8 tab-separated rows with BOM and two-decimal numeric values. |

### `src/diagrams/geometry.py`

| Function | Purpose |
|---|---|
| [`polyline_vertices()`](src/diagrams/geometry.py#L6) | Return the first segment start plus each endpoint (N+1 vertices). |
| [`curve_candidates()`](src/diagrams/geometry.py#L21) | Yield (path index, points) for continuous increasing-x curve candidates. |
| [`marker_indices()`](src/diagrams/geometry.py#L39) | Choose evenly spaced original vertex indices; leave raw points intact. |
| [`draw_markers()`](src/diagrams/geometry.py#L44) | Draw chosen original vertices on a temporary PDF page for review. |

### `src/diagrams/grid.py`

| Function | Purpose |
|---|---|
| [`find_grid_panels()`](src/diagrams/grid.py#L8) | Repeated long vertical grid lines share their top and bottom positions. |
| [`match_ticks()`](src/diagrams/grid.py#L46) | Match printed numeric text to the closest actual grid line. |

### `src/diagrams/pdf.py`

| Function | Purpose |
|---|---|
| [`page_count()`](src/diagrams/pdf.py#L6) | Count pages in the uploaded PDF; reject password-protected documents. |
| [`checked_page()`](src/diagrams/pdf.py#L15) | Return a page by its one-based number, rejecting invalid requests. |
| [`preview_png()`](src/diagrams/pdf.py#L23) | Render a page for visual review only, not numerical extraction. |

### `src/diagrams/raster_calibration.py`

| Function | Purpose |
|---|---|
| [`native_chart()`](src/diagrams/raster_calibration.py#L15) | Retrieve one displayed image by its one-based Step 18 image ID. |
| [`calibrate_raster()`](src/diagrams/raster_calibration.py#L60) | Fit reviewed pixel/value pairs and check additional withheld ticks. |

### `src/diagrams/raster_curves.py`

| Function | Purpose |
|---|---|
| [`trace_colour()`](src/diagrams/raster_curves.py#L14) | Return one (pixel x, centre y, matching width) per occupied column. |
| [`extract_raster_curves()`](src/diagrams/raster_curves.py#L46) | Return native column estimates, sampled rows, summaries and overlay. |

### `src/diagrams/raster_discrete.py`

| Function | Purpose |
|---|---|
| [`colour_column()`](src/diagrams/raster_discrete.py#L15) | Return (centre y, pixel count) at a reviewed x column, or None. |
| [`extract_discrete()`](src/diagrams/raster_discrete.py#L36) | Read one source image using reviewed tick positions and curve coverage. |

### `src/diagrams/raster_quality.py`

| Function | Purpose |
|---|---|
| [`trace_dark_columns()`](src/diagrams/raster_quality.py#L17) | Return a centre pixel or a rejection reason for each reviewed column. |
| [`error_metrics()`](src/diagrams/raster_quality.py#L58) | Return count, MAE, RMSE and maximum absolute deviation; blank if empty. |
| [`run_resolution_experiment()`](src/diagrams/raster_quality.py#L66) | Compare one reviewed vector curve with its rasterised representations. |

### `src/diagrams/raster_workflow.py`

| Function | Purpose |
|---|---|
| [`source_identity()`](src/diagrams/raster_workflow.py#L23) | Return the exact document, page, image and dimensions for a configuration. |
| [`matching_preset()`](src/diagrams/raster_workflow.py#L28) | Load an example only when its stored source identity matches the image. |
| [`blank_configuration()`](src/diagrams/raster_workflow.py#L51) | Create a source-bound template with empty fields requiring user review. |
| [`check_configuration()`](src/diagrams/raster_workflow.py#L74) | Reject edited or uploaded configurations that refer to another image. |
| [`request_fingerprint()`](src/diagrams/raster_workflow.py#L89) | Hash all effective inputs; changed settings invalidate old results. |
| [`run_reviewed_raster()`](src/diagrams/raster_workflow.py#L97) | Run the existing continuous or discrete backend with matching source. |
| [`export_reviewed_raster()`](src/diagrams/raster_workflow.py#L120) | Package the exact backend rows, metadata and review images into a ZIP. |

### `src/diagrams/sampling.py`

| Function | Purpose |
|---|---|
| [`validate_count()`](src/diagrams/sampling.py#L6) | At least two samples are needed to include both endpoints. |
| [`sample_linear()`](src/diagrams/sampling.py#L13) | Return exactly count equally spaced x values and interpolated y values. |
| [`sample_plot()`](src/diagrams/sampling.py#L30) | Sample uniformly in plotted x, then convert both axes to physical values. |

### `src/diagrams/vector_review.py`

| Function | Purpose |
|---|---|
| [`check_heldout()`](src/diagrams/vector_review.py#L34) | Check ticks excluded from the fitted calibration in PDF-point space. |
| [`review_vector_result()`](src/diagrams/vector_review.py#L68) | Return a copy of vector results enriched with explicitly reviewed settings. |

### `src/diagrams/xy.py`

| Function | Purpose |
|---|---|
| [`inspect_xy()`](src/diagrams/xy.py#L20) | Return source text, preview and proposed rectangular grid/tick positions. |
| [`list_paths()`](src/diagrams/xy.py#L36) | Return a candidate inventory and numbered overlay for user selection. |
| [`extract_xy()`](src/diagrams/xy.py#L59) | Digitise user-reviewed XY paths and return raw, sampled and evidence data. |
| [`export_xy_zip()`](src/diagrams/xy.py#L123) | Package the reviewed diagram data, source assumptions and overlay. |

### `src/extract_curve.py`

| Function | Purpose |
|---|---|
| [`calibrate()`](src/extract_curve.py#L47) | Map a PDF coordinate to a physical value using two known linear ticks. |
| [`vertices()`](src/extract_curve.py#L60) | Read every vertex of a connected, left-to-right PDF polyline. |
| [`extract()`](src/extract_curve.py#L89) | Read one configured curve, export raw vertices and render an overlay. |

### `src/extract_efficiency.py`

| Function | Purpose |
|---|---|
| [`load_curves()`](src/extract_efficiency.py#L42) | Load prior CSVs, refusing a different source/configuration or invalid Q. |
| [`interp()`](src/extract_efficiency.py#L70) | Interpolate only inside the observed plotted domain; never extrapolate. |
| [`hydraulic_efficiency()`](src/extract_efficiency.py#L79) | Return hydraulic kW and efficiency in percent, assuming pump shaft kW. |
| [`read_tick()`](src/extract_efficiency.py#L90) | Locate the middle of the short tick, and verify its adjacent text. |
| [`run()`](src/extract_efficiency.py#L120) | Extract labelled efficiency points and create independent Q-H-P checks. |

### `src/extract_head_curves.py`

| Function | Purpose |
|---|---|
| [`inverse()`](src/extract_head_curves.py#L32) | Convert a physical value back to PDF coordinates for an overlay. |
| [`minimum_flow()`](src/extract_head_curves.py#L39) | Estimate Qmin from the line/curve intersection, without extrapolation. |
| [`write_csv()`](src/extract_head_curves.py#L81) | Write named columns so CSVs can be opened directly in Excel. |
| [`extract_all()`](src/extract_head_curves.py#L91) | Validate source and calibration, extract every configured curve, audit. |

### `src/extract_npsh_curves.py`

| Function | Purpose |
|---|---|
| [`extract_npsh()`](src/extract_npsh_curves.py#L39) | Check source identity, extract two polylines and export SI data + audit. |

### `src/extract_power_curves.py`

| Function | Purpose |
|---|---|
| [`extract_all()`](src/extract_power_curves.py#L44) | Extract power vertices, compare with head at common Q, and save audit files. |

### `src/inspect_pdf.py`

| Function | Purpose |
|---|---|
| [`inspect_pdf()`](src/inspect_pdf.py#L13) | Print the drawing inventory for a one-based PDF page number. |

### `src/pump_chart_detector.py`

| Function | Purpose |
|---|---|
| [`detect_charts()`](src/pump_chart_detector.py#L24) | Return candidates and an annotated page; do not export engineering data yet. |

### `src/pump_efficiency_verifier.py`

| Function | Purpose |
|---|---|
| [`verify_efficiency_labels()`](src/pump_efficiency_verifier.py#L23) | Return printed label checks and an annotated PNG for the same extraction. |

### `src/pump_excel_exporter.py`

| Function | Purpose |
|---|---|
| [`export_excel()`](src/pump_excel_exporter.py#L22) | Return workbook bytes for the current PDF/page and sampling settings. |

### `src/pump_numerical_extractor.py`

| Function | Purpose |
|---|---|
| [`extract_numerical()`](src/pump_numerical_extractor.py#L42) | Digitise detected continuous curves; optionally calculate efficiency. |
| [`export_zip()`](src/pump_numerical_extractor.py#L239) | Package separate raw and resampled CSVs, plus metadata and summary. |

### `src/pump_operating_points.py`

| Function | Purpose |
|---|---|
| [`_curve()`](src/pump_operating_points.py#L25) | Read original calibrated values (not the lower-resolution sampled table). |
| [`_find_boundary()`](src/pump_operating_points.py#L41) | Locate a single slanted/vertical line beside the printed Qmin label. |
| [`_intersect()`](src/pump_operating_points.py#L89) | Intersect a head polyline with the Qmin line in PDF coordinates. |
| [`build_operating_points()`](src/pump_operating_points.py#L124) | Use a common flow grid within the overlap of head and power curves. |
| [`export_operating_zip()`](src/pump_operating_points.py#L250) | Export the additional tables and evidence; leave the raw CSV ZIP untouched. |

### `src/pump_pdf_reader.py`

| Function | Purpose |
|---|---|
| [`inspect_page()`](src/pump_pdf_reader.py#L20) | Return source-derived information for one selected page. |

### `src/verify_curve.py`

| Function | Purpose |
|---|---|
| [`map_coordinate()`](src/verify_curve.py#L32) | Map linearly between two known reference points. |
| [`inverse()`](src/verify_curve.py#L44) | Convert an engineering value back into a PDF coordinate. |
| [`verify()`](src/verify_curve.py#L51) | Read exported CSV, check numerical and visual agreement, write audit files. |
