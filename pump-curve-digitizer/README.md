# SMART-KS · Cooling Component Diagram Digitizer

**Version 3 development snapshot — diagram-oriented extraction architecture**

A local Python/Streamlit research tool for digitising vector characteristic charts in manufacturer PDFs for data-centre cooling digital twins. The dashboard is organised by equipment for navigation; the extraction primitives are organised by mathematical diagram structure and axis scale, not by equipment name.

## 1. Current capabilities and scope

| Workflow | Available now | Limits |
|---|---|---|
| Shared XY diagram (all eight component pages) | PDF upload, page selection, grid/tick suggestions, reviewed path and label selection, linear/log10 axes independently, raw and sampled CSV, metadata and overlay | User must confirm bounds, ticks, labels and paths. Supports connected line-segment paths with strictly increasing x and conventional axis directions. |
| Automatic KSB Etanorm (Pumps) | Existing automatic chart detection, metric calibration, diameter association, H/P/NPSH extraction, calculated efficiency, published efficiency checks, Qmin and aligned operating points, CSV/Excel exports | Experimental layout-specific rules. Many catalogue pages fail or require review. |
| Contours, closed operating fields, arbitrary/scanned PDFs | Not implemented | Require additional geometry, image recognition or interpretation strategies. |

The eight dashboard categories are Pumps, Chillers, Cooling Towers, Dry Coolers, CDUs, Heat Exchangers, CRAH and CRAC. The shared XY mode is available under each category; these are **not eight independently validated automatic manufacturer adapters**. Only the KSB pump adapter is implemented. No operational safety approval or independent engineering validation is implied.

## 2. Installation (Windows)

1. Extract the project ZIP. Open the inner folder containing `app.py` in VS Code or a terminal.
2. Install Python 3.11–3.12 recommended (other versions may work if all dependencies support them).
3. Optional but recommended: create an isolated virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   For Command Prompt, use `.venv\Scripts\activate.bat`. If activation is restricted, use `.venv\Scripts\python.exe` instead of `python` in the commands below.
4. Install dependencies from the project root:

   ```text
   python -m pip install -r requirements.txt -r requirements-ui.txt
   ```
5. Run the application locally:

   ```text
   python -m streamlit run app.py --server.address 127.0.0.1
   ```

   Or double-click `Launch_SMART_KS.bat` using an environment with the dependencies installed. Open `http://127.0.0.1:8501` if the browser does not open automatically. Stop with Ctrl+C in the terminal. The UI is local; PDF processing runs on this machine. This is not a standalone Windows EXE.

## 3. Quick demonstration: automatic pump extraction

1. Home → Pumps → **Automatic KSB Etanorm**.
2. Upload `input/KSB_Etanorm_50Hz.pdf` and choose PDF page **22** (one-based PDF viewer numbering).
3. Inspect the printed model, speed, axes and diameter labels. Click **Detect charts and curves**. Review the coloured overlay and associations.
4. Select 100 sampled points per curve and 100 calculated efficiency points per impeller. Confirm the source/density/shaft-power assumptions if enabling efficiency (reference density 1000 kg/m³ for this example).
5. Extract numerical data, verify published efficiency labels (0.3 percentage point provisional tolerance), then detect Qmin and generate aligned operating points (100 per impeller).
6. Download CSV archives, evidence and the consolidated Excel workbook. The typical page-22 results are 12 continuous curves, 7,810 raw vertices, 1,200 sampled curve rows, 500 calculated efficiency rows, 31/31 preliminary efficiency comparisons, 500 aligned operating points and 17 workbook sheets with operating-point generation enabled.

The original eight pilot scripts remain available for the configured page-22 experiment; they are historical reference code, not the active extraction pipeline. `src/pump_workspace.py` is an older UI snapshot; the active file is **root `pump_workspace.py`**.

## 4. Shared XY diagram workflow (all components)

Select a component. For Pumps, choose **Reviewed XY diagram**. The same workflow is called from every other component page.

1. Upload a PDF and choose its page. Inspect the original page image and extracted text.
2. Select a proposed grid rectangle, or supply chart bounds in PDF points (`left, top, right, bottom`). The PDF origin is the top-left, x increases rightward and y increases downward.
3. Set x and y scale independently: linear or log10. Select source axis labels from the extracted text; the tool retains these labels verbatim. This is user-confirmed association, not automatic inference of arbitrary axes.
4. Review suggested tick pairs (one `PDF coordinate, printed value` per line; decimal point). Correct them using the source. Use at least two distinct ticks on each axis; three or more are preferable for residual checking. For a logarithmic axis, values must be positive. The grid matcher currently targets conventional printed ticks below and left of a chart; unsupported styles need manual calibration.
5. Use the numbered path overlay and candidate table to choose curve IDs. Adjust the minimum line segment threshold if needed. Exclude grid lines and annotations; a path ID alone is not a verified engineering identity.
6. Set samples and overlay markers separately; confirm the selected geometry, labels and ticks, then click **Digitise reviewed curves**. Review the overlay and download the ZIP.

### Reproducible shared-mode example

Use the KSB booklet, page 22, detected grid 1 (upper head graph). Choose both scales `linear`, x label `Q [m³/h]`, y label `H [m]`, minimum segment count 100, and review the suggested ticks. Select paths 402, 408, 412, 416 and 420 (these IDs are example/reference only, not defaults in the generic engine). At 40 samples per curve, the result is 3,312 raw vertices and 200 sampled values. This example has been tested directly against the backend. Do not reuse these IDs or calibration coordinates on another page.

## 5. Why diagram type rather than equipment type?

A pump head-flow curve, heat-exchanger pressure-drop curve and cooler capacity curve may have the same geometry. The common layer converts PDF paths into numerical data independently of their meaning. Physical interpretation (e.g. pump efficiency, diameter association and Qmin) remains in component adapters. Axis scales are independent of curve structure: a multi-curve chart can be linear, semi-log or log-log.

```mermaid
flowchart TD
    UI[Eight component navigation pages] --> XY[Reviewed XY workflow]
    UI --> KSB[Automatic Etanorm adapter]
    XY --> Core[Shared diagram engine]
    KSB --> Core
    Core --> PDF[PDF and grid / ticks]
    Core --> Axis[Linear or log calibration]
    Core --> Path[Vector geometry and sampling]
    Core --> CSV[CSV and evidence]
    KSB --> Pump[Pump-specific efficiency and Qmin]
    Pump --> Excel[Pump workbook]
```

| Diagram feature | Current implementation |
|---|---|
| Axis calibration | Linear automatic adapter; reviewed linear/log10 independent x/y scales in shared mode |
| Single curve / family of curves | Connected, strictly increasing-x polyline paths; selected individually |
| Label association | KSB-specific automatic proposals; generic source-text selection by user |
| Contours / operating fields | Future work: closed or non-monotonic paths cannot be sampled as y(x) |
| Raster charts | Future work: OCR/segmentation/manual image digitisation |

For a linear axis, value = slope × PDF coordinate + intercept. For a logarithmic axis, log10(value) follows that relation, then value = 10^transformed value. The generic sampler works in plotted x coordinates to preserve straight PDF segments on logarithmic charts; log-x samples therefore have geometric spacing in engineering x. Raw vertices and interpolated points are separate. The pump adapter continues its original equally spaced physical flow sampling and non-negative-flow restriction.

## 6. Repository layout

```text
app.py                       # dashboard and workflow routing
diagram_workspace.py         # shared reviewed XY Streamlit controls
pump_workspace.py            # active automatic pump UI
audit_catalogue.py           # KSB page-by-page software audit
src/
  diagrams/                  # reusable component-independent logic
    pdf.py                   # file/page helpers and preview
    grid.py                  # grid and printed tick candidates
    axes.py                  # linear/log calibration and inverse conversion
    geometry.py              # original vector vertices and review markers
    sampling.py              # bounded numerical sampling
    xy.py                    # reviewed generic extraction orchestration
    export.py                # common CSV serialisation
  pump_pdf_reader.py         # source text/metadata patterns for Etanorm
  pump_chart_detector.py     # KSB panel order, labels and diameter association
  pump_numerical_extractor.py# pump output schema and efficiency calculation
  pump_efficiency_verifier.py# published efficiency tick matching
  pump_operating_points.py   # Qmin and aligned operating points
  pump_excel_exporter.py     # pump-specific workbook
  [eight pilot scripts]      # original page-22 method, retained for reference
  pump_workspace.py          # historical UI snapshot, not imported by app.py
tests/                       # regression and shared diagram tests
input/                       # local manufacturer documents (not for public Git)
output/                      # historical extraction results and audit evidence
README.md                    # this guide
CODE_GUIDE.md                 # data-generation locations and function index
DEVELOPMENT_LOG.md            # history and current limitations
TEST_REPORT.md                # actual checks from this revision
```

## 7. Output and traceability

Shared XY ZIP: `raw.csv`, `sampled.csv`, `summary.csv`, `metadata.json`, `overlay.png`. The raw and sampled rows include PDF hash, source filename/page, drawing index, x/y source label, scale, coordinates, values and data origin. Generic column names `x_value`, `y_value` are intentionally stable. The source text/labels provide the actual quantity and printed unit; the generic engine does **not** normalise arbitrary units or automatically infer curve-family parameters. Treat curve IDs as geometric identifiers until annotated/verified by a reviewer.

The automatic pump workflow retains its existing CSV and formatted Excel schemas, including source labels, standardised metric columns, verification, metadata, charts, Qmin and aligned operating points. Calculated efficiency is not new published efficiency data. Missing intermediate-diameter NPSH curves remain missing. NPSH uses a shared flow calibration in the baseline adapter. Qmin is a geometric estimate; being above it is not proof of safe operation, and Qmax is not established.

## 8. Testing and audit

Run from project root:

```text
python -m unittest discover -s tests -v
```

The KSB-specific tests need the exact original booklet in `input/KSB_Etanorm_50Hz.pdf`; tests skip if it is absent or a different hash. The shared synthetic tests run without this PDF. See `TEST_REPORT.md` for actual checks and their scope. Streamlit itself was not available in the revision environment, so the browser must be smoke-tested locally.

The original baseline catalogue audit is preserved in `output/catalogue_audit/`. It reported 9 preliminary passes, 22 needing review, 154 extraction failures and 23 without a unique heading across 208 pages. These are baseline results, **not a new full-catalogue audit**. Run a new audit without overwriting them:

```text
python audit_catalogue.py --output output/catalogue_audit_v3
```

The uploaded baseline predates the separate NPSH3% recognition patch. This architecture revision does not silently merge it or claim to fix those catalogue failures. Adapt and regression-test that change against the shared engine next, followed by sparse-axis, label-association and layout improvements.

## 9. Source handling and GitHub

Reference: KSB *Characteristic curves*, 50 Hz, document 1311.45/12-EN, 208 PDF pages. Original SHA-256: `9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38`. Original source [KSB document endpoint](https://live-commerce-proxy-e2e-sales.ksb.com/rest/v2/ksb/users/anonymous/odata/disfile?application=PDF&checksum=3edebf6257b72d2c563ccbccfca688b48dc7957df1954231089ee377162b2a76&documentNumber=1311.45&documentPart=EN&documentType=YTO&documentVersion=12&extension=PDF&mimetype=application%2Fpdf&salesOrg=1000).

Keep manufacturer PDFs and derived source images/data local unless redistribution has been authorised. `.gitignore` excludes input/output files for new commits. Already tracked files are not removed by `.gitignore`; review `git status` and repository history before publishing. The source-only update archive does not include PDFs or generated results. No third-party source license is granted by this repository. Use the project/institute's agreed access and licensing rules.

## 10. Next steps

1. Smoke-test both Streamlit workflows locally, including page/scale/sample changes and downloads.
2. Resolve known KSB catalogue failures in the new shared architecture; compare to the preserved audit baseline.
3. Validate the generic XY engine on actual non-pump manufacturer charts and independently check source readings.
4. Extend source axis label associations and curve-family metadata, contour/operating-field geometry, and other component-specific interpretation as needed.
5. Consider a desktop/EXE distribution only after stability and verification.

See `CODE_GUIDE.md` for the functions and exact statements responsible for extraction, calculations and exports. Earlier `README_*.md` files are historical step-specific guides; this README supersedes their installation/status descriptions.
