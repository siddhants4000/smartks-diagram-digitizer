# SMART-KS · Code guide

Version 3 development snapshot. The exact line numbers below refer to the delivered files. The comments explain inputs, outputs, important statements, units, assumptions and data origins.

## 1. How the application is organised

The root `app.py` routes to `diagram_workspace.py` for reviewed XY diagrams and to root `pump_workspace.py` for the automatic KSB workflow. Both use the shared `src/diagrams/` package. Component adapters add engineering meaning, not duplicate generic geometry or calibration. The old `src/pump_workspace.py` is not active. The eight original pilot scripts remain as documented historical references.

## 2. Exact data generation statements

| Operation | Source file and line | Meaning |
|---|---|---|
| Original PDF page & source text | [`src/pump_pdf_reader.py:34`](src/pump_pdf_reader.py#L34) | Read actual selectable source text, not an image. |
| Grid detection | [`src/diagrams/grid.py:16`](src/diagrams/grid.py#L16) | Group vector grid strokes to propose panel bounds. |
| Tick association | [`src/diagrams/grid.py:73`](src/diagrams/grid.py#L73) | Match printed numeric tick text to actual vector-grid positions. |
| Linear automatic calibration | [`src/diagrams/axes.py:19`](src/diagrams/axes.py#L19) | Fit slope and intercept from printed values; reject inconsistent ticks. |
| Reviewed linear/log calibration | [`src/diagrams/axes.py:49`](src/diagrams/axes.py#L49) | Fit physical values or their base-10 logarithm; reject invalid data. |
| Coordinate conversion | [`src/diagrams/axes.py:64`](src/diagrams/axes.py#L64) | Convert PDF point into engineering quantity; exponentiate for log axes. |
| Read vector vertices | [`src/diagrams/geometry.py:18`](src/diagrams/geometry.py#L18) | Get the first start and every segment endpoint directly from the drawing. |
| Overlay marker selection | [`src/diagrams/geometry.py:41`](src/diagrams/geometry.py#L41) | Choose original vertex indices; does not modify raw data. |
| Numerical sampling | [`src/diagrams/sampling.py:26`](src/diagrams/sampling.py#L26) | Create configurable x positions within original curve domain. |
| Interpolation | [`src/diagrams/sampling.py:27`](src/diagrams/sampling.py#L27) | Calculate values between neighbouring vertices, not beyond them. |
| Generic XY data generation | [`src/diagrams/xy.py:93`](src/diagrams/xy.py#L93) | Convert the selected original paths using independently selected axis scales. |
| Generic XY samples | [`src/diagrams/xy.py:94`](src/diagrams/xy.py#L94) | Sample in plotted coordinate space, preserving log-scale geometry. |
| Pump panel identification | [`src/pump_chart_detector.py:58`](src/pump_chart_detector.py#L58) | Check expected KSB panel order and source metric labels. |
| Pump diameter association | [`src/pump_chart_detector.py:114`](src/pump_chart_detector.py#L114) | Propose diameter based on distance to printed endpoint labels. |
| Pump flow values | [`src/pump_numerical_extractor.py:136`](src/pump_numerical_extractor.py#L136) | Use detected horizontal calibration. |
| Pump head, power and NPSH | [`src/pump_numerical_extractor.py:140`](src/pump_numerical_extractor.py#L140) | Use detected vertical calibration; not an inferred physical equation. |
| Pump sampled output | [`src/pump_numerical_extractor.py:165`](src/pump_numerical_extractor.py#L165) | Use shared bounded physical-flow sampler. |
| Calculated pump efficiency | [`src/pump_numerical_extractor.py:201`](src/pump_numerical_extractor.py#L201) | Calculate from interpolated head and shaft power; convert m³/h to m³/s and kW to W. |
| Published efficiency verification | [`src/pump_efficiency_verifier.py:148`](src/pump_efficiency_verifier.py#L148) | Evaluate head/power at printed tick flow and compare calculated and published efficiency. |
| Qmin / aligned points | [`src/pump_operating_points.py:186`](src/pump_operating_points.py#L186) | Sample over common H/P domain, interpolate quantities and classify relative to minimum flow. |
| Pump Excel workbook | [`src/pump_excel_exporter.py:22`](src/pump_excel_exporter.py#L22) | Package existing numerical results, metadata, charts and evidence. |
| CSV serialization | [`src/diagrams/export.py:14`](src/diagrams/export.py#L14) | Write stable dictionary field names and values; protect formula-like strings. |

## 3. Data names versus source labels

The generic CSV fields `x_value`, `y_value`, `drawing_index` and `point_id` are stable software-defined schema fields. The actual x/y axis labels are selected from the PDF text and stored in `x_source_label`, `y_source_label`. The automatic KSB adapter reads and checks printed labels and maps them to standardised pump names such as `flow_m3_h`, `head_m`, `pump_power_kW`. `head_points` or similar count fields are not printed diagram headings. They are calculated summary counts.

## 4. Function index

The complete function inventory below covers the application entry points, shared diagram modules, pump adapter and original pilot files. Each link points to the actual function definition. Nested helper functions are included.

### `app.py`

| Function | Lines | Purpose |
|---|---:|---|
| `navigate(component_id: str)` | [92–101](app.py#L92-L101) | Change the displayed page when a navigation button is clicked. |
| `show_sidebar()` | [106–123](app.py#L106-L123) | Display persistent navigation on the left of every page. |
| `show_home()` | [128–158](app.py#L128-L158) | Display the eight component cards and explain the application's scope. |
| `show_component(component_id: str)` | [162–183](app.py#L162-L183) | Display a selected component's workspace. |

### `audit_catalogue.py`

| Function | Lines | Purpose |
|---|---:|---|
| `audit(pdf_path, output, points=40, density=1000.0, tolerance=0.3)` | [27–114](audit_catalogue.py#L27-L114) | Record one row per PDF page, preserving failures and their reasons. |

### `diagram_workspace.py`

| Function | Lines | Purpose |
|---|---:|---|
| `parse_ticks(text)` | [13–25](diagram_workspace.py#L13-L25) | Parse one 'PDF coordinate, printed value' pair per line. |
| `format_ticks(ticks)` | [28–30](diagram_workspace.py#L28-L30) | Display suggested coordinate/value pairs in an editable text field. |
| `show_diagram_workspace(component_id)` | [33–108](diagram_workspace.py#L33-L108) | Render upload, diagram choice, reviewed calibration and export controls. |

### `pump_workspace.py`

| Function | Lines | Purpose |
|---|---:|---|
| `cached_count(pdf_bytes)` | [26–27](pump_workspace.py#L26-L27) | See explanatory comments in source and calling function. |
| `cached_inspection(pdf_bytes, page_number)` | [33–34](pump_workspace.py#L33-L34) | See explanatory comments in source and calling function. |
| `cached_detection(pdf_bytes, page_number, marker_count)` | [40–42](pump_workspace.py#L40-L42) | Cache detection results for the exact uploaded document and settings. |
| `show_pump_workspace()` | [47–189](pump_workspace.py#L47-L189) | Draw the upload controls and display information read from the PDF. |
| `cached_numerical(pdf_bytes, page, filename, sample_count, efficiency_count, density)` | [195–197](pump_workspace.py#L195-L197) | Recalculate only when the file, page or extraction settings change. |
| `show_numerical_workspace(pdf_bytes, filename, page, file_id, detected)` | [202–289](pump_workspace.py#L202-L289) | Display numerical settings and export independently of preview markers. |
| `cached_efficiency_verification(pdf_bytes, page, data, tolerance)` | [295–297](pump_workspace.py#L295-L297) | Cache the verification for the exact numerical result and tolerance. |
| `show_efficiency_verification(pdf_bytes, page, file_id, request, data)` | [302–342](pump_workspace.py#L302-L342) | Read printed efficiency labels, compare them and expose the evidence. |
| `cached_excel(data, verified, detection_png, operating)` | [348–350](pump_workspace.py#L348-L350) | Only rebuild the workbook when extraction or evidence changes. |
| `show_excel_export(page, data, verified, detection_png, operating)` | [355–375](pump_workspace.py#L355-L375) | Export the CURRENT request, never a saved workbook from a different page. |
| `cached_operating(pdf_bytes, page, data, count)` | [381–383](pump_workspace.py#L381-L383) | Cache only the matching source, numerical result and resolution. |
| `show_operating_workspace(pdf_bytes, page, request, data)` | [388–423](pump_workspace.py#L388-L423) | Generate additional review tables without modifying raw curve data. |

### `src/consolidate_curves.py`

| Function | Lines | Purpose |
|---|---:|---|
| `read(path)` | [30–31](src/consolidate_curves.py#L30-L31) | See explanatory comments in source and calling function. |
| `write(path, rows)` | [35–37](src/consolidate_curves.py#L35-L37) | See explanatory comments in source and calling function. |
| `number(v)` | [40–41](src/consolidate_curves.py#L40-L41) | See explanatory comments in source and calling function. |
| `interp(points, x)` | [45–55](src/consolidate_curves.py#L45-L55) | Linear interpolation in the actual sampled domain; never extrapolate. |
| `consolidate(root, out, flow_step=0.25)` | [59–168](src/consolidate_curves.py#L59-L168) | Validate source identity and produce four datasets plus a verification ledger. |
| `check(d, quantity, q, reference, actual, tol, unit, result, method)` | [137–138](src/consolidate_curves.py#L137-L138) | See explanatory comments in source and calling function. |

### `src/diagrams/axes.py`

| Function | Lines | Purpose |
|---|---:|---|
| `fit_linear_axis(ticks, axis)` | [6–28](src/diagrams/axes.py#L6-L28) | Fit a linear coordinate-to-value mapping and check all observed ticks. |
| `fit_axis(ticks, axis, scale='linear', min_ticks=3)` | [32–54](src/diagrams/axes.py#L32-L54) | Fit (PDF coordinate, physical value) pairs for one chosen axis scale. |
| `convert(coordinates, calibration)` | [57–68](src/diagrams/axes.py#L57-L68) | Return engineering values for scalar/array PDF coordinates. |
| `invert(values, calibration)` | [71–79](src/diagrams/axes.py#L71-L79) | Return PDF coordinates from engineering values for visual checks. |

### `src/diagrams/export.py`

| Function | Lines | Purpose |
|---|---:|---|
| `csv_bytes(rows)` | [7–21](src/diagrams/export.py#L7-L21) | Write one table as a UTF-8 CSV (BOM for Windows Excel compatibility). |

### `src/diagrams/geometry.py`

| Function | Lines | Purpose |
|---|---:|---|
| `polyline_vertices(drawing)` | [6–18](src/diagrams/geometry.py#L6-L18) | Return the first segment start plus each endpoint (N+1 vertices). |
| `curve_candidates(drawings, rect, min_segments=100, min_width_fraction=0.1)` | [21–36](src/diagrams/geometry.py#L21-L36) | Yield (path index, points) for continuous increasing-x curve candidates. |
| `marker_indices(vertex_count, requested)` | [39–41](src/diagrams/geometry.py#L39-L41) | Choose evenly spaced original vertex indices; leave raw points intact. |
| `draw_markers(page, points, count, color)` | [44–47](src/diagrams/geometry.py#L44-L47) | Draw chosen original vertices on a temporary PDF page for review. |

### `src/diagrams/grid.py`

| Function | Lines | Purpose |
|---|---:|---|
| `find_grid_panels(drawings)` | [8–41](src/diagrams/grid.py#L8-L41) | Repeated long vertical grid lines share their top and bottom positions. |
| `match_ticks(words, rect, grid, axis)` | [46–76](src/diagrams/grid.py#L46-L76) | Match printed numeric text to the closest actual grid line. |

### `src/diagrams/pdf.py`

| Function | Lines | Purpose |
|---|---:|---|
| `page_count(pdf_bytes: bytes)` | [6–11](src/diagrams/pdf.py#L6-L11) | Count pages in the uploaded PDF; reject password-protected documents. |
| `checked_page(doc, page_number)` | [15–20](src/diagrams/pdf.py#L15-L20) | Return a page by its one-based number, rejecting invalid requests. |
| `preview_png(page)` | [23–25](src/diagrams/pdf.py#L23-L25) | Render a page for visual review only, not numerical extraction. |

### `src/diagrams/sampling.py`

| Function | Lines | Purpose |
|---|---:|---|
| `validate_count(count)` | [6–9](src/diagrams/sampling.py#L6-L9) | At least two samples are needed to include both endpoints. |
| `sample_linear(x, y, count, lower=None)` | [13–27](src/diagrams/sampling.py#L13-L27) | Return exactly count equally spaced x values and interpolated y values. |
| `sample_plot(points, x_cal, y_cal, count)` | [30–40](src/diagrams/sampling.py#L30-L40) | Sample uniformly in plotted x, then convert both axes to physical values. |

### `src/diagrams/xy.py`

| Function | Lines | Purpose |
|---|---:|---|
| `inspect_xy(pdf_bytes, page_number)` | [20–33](src/diagrams/xy.py#L20-L33) | Return source text, preview and proposed rectangular grid/tick positions. |
| `list_paths(pdf_bytes, page_number, bounds, min_segments=2)` | [36–56](src/diagrams/xy.py#L36-L56) | Return a candidate inventory and numbered overlay for user selection. |
| `extract_xy(pdf_bytes, page_number, filename, bounds, path_indices, x_ticks, y_ticks, x_label, y_label, x_scale='linear', y_scale='linear', sample_count=100, marker_count=20)` | [59–120](src/diagrams/xy.py#L59-L120) | Digitise user-reviewed XY paths and return raw, sampled and evidence data. |
| `export_xy_zip(result)` | [123–131](src/diagrams/xy.py#L123-L131) | Package the reviewed diagram data, source assumptions and overlay. |

### `src/extract_curve.py`

| Function | Lines | Purpose |
|---|---:|---|
| `calibrate(coordinate, ticks)` | [47–55](src/extract_curve.py#L47-L55) | Map a PDF coordinate to a physical value using two known linear ticks. |
| `vertices(drawing)` | [60–83](src/extract_curve.py#L60-L83) | Read every vertex of a connected, left-to-right PDF polyline. |
| `extract(pdf, out, cfg)` | [89–163](src/extract_curve.py#L89-L163) | Read one configured curve, export raw vertices and render an overlay. |

### `src/extract_efficiency.py`

| Function | Lines | Purpose |
|---|---:|---|
| `load_curves(path, quantity, cfg)` | [42–65](src/extract_efficiency.py#L42-L65) | Load prior CSVs, refusing a different source/configuration or invalid Q. |
| `interp(curve, q)` | [70–74](src/extract_efficiency.py#L70-L74) | Interpolate only inside the observed plotted domain; never extrapolate. |
| `hydraulic_efficiency(q, h, p, density)` | [79–85](src/extract_efficiency.py#L79-L85) | Return hydraulic kW and efficiency in percent, assuming pump shaft kW. |
| `read_tick(page_drawings, spans, index, expected)` | [90–115](src/extract_efficiency.py#L90-L115) | Locate the middle of the short tick, and verify its adjacent text. |
| `run(pdf, head_csv, power_csv, out)` | [120–240](src/extract_efficiency.py#L120-L240) | Extract labelled efficiency points and create independent Q-H-P checks. |

### `src/extract_head_curves.py`

| Function | Lines | Purpose |
|---|---:|---|
| `inverse(value, ticks)` | [32–34](src/extract_head_curves.py#L32-L34) | Convert a physical value back to PDF coordinates for an overlay. |
| `minimum_flow(q, h, boundary, diameter)` | [39–76](src/extract_head_curves.py#L39-L76) | Estimate Qmin from the line/curve intersection, without extrapolation. |
| `residual(flow)` | [54–56](src/extract_head_curves.py#L54-L56) | See explanatory comments in source and calling function. |
| `write_csv(path, rows)` | [81–86](src/extract_head_curves.py#L81-L86) | Write named columns so CSVs can be opened directly in Excel. |
| `extract_all(pdf, out)` | [91–172](src/extract_head_curves.py#L91-L172) | Validate source and calibration, extract every configured curve, audit. |

### `src/extract_npsh_curves.py`

| Function | Lines | Purpose |
|---|---:|---|
| `extract_npsh(pdf, out)` | [39–148](src/extract_npsh_curves.py#L39-L148) | Check source identity, extract two polylines and export SI data + audit. |

### `src/extract_power_curves.py`

| Function | Lines | Purpose |
|---|---:|---|
| `extract_all(pdf, out)` | [44–214](src/extract_power_curves.py#L44-L214) | Extract power vertices, compare with head at common Q, and save audit files. |

### `src/inspect_pdf.py`

| Function | Lines | Purpose |
|---|---:|---|
| `inspect_pdf(pdf_path: Path, page_number: int=22)` | [13–38](src/inspect_pdf.py#L13-L38) | Print the drawing inventory for a one-based PDF page number. |

### `src/pump_chart_detector.py`

| Function | Lines | Purpose |
|---|---:|---|
| `detect_charts(pdf_bytes, page_number, marker_count=20)` | [24–127](src/pump_chart_detector.py#L24-L127) | Return candidates and an annotated page; do not export engineering data yet. |

### `src/pump_efficiency_verifier.py`

| Function | Lines | Purpose |
|---|---:|---|
| `verify_efficiency_labels(pdf_bytes, page_number, result, tolerance_pp=0.3)` | [23–197](src/pump_efficiency_verifier.py#L23-L197) | Return printed label checks and an annotated PNG for the same extraction. |

### `src/pump_excel_exporter.py`

| Function | Lines | Purpose |
|---|---:|---|
| `export_excel(data, verified=None, detection_png=None, operating=None)` | [22–271](src/pump_excel_exporter.py#L22-L271) | Return workbook bytes for the current PDF/page and sampling settings. |
| `table(name, rows, priority=())` | [125–166](src/pump_excel_exporter.py#L125-L166) | See explanatory comments in source and calling function. |

### `src/pump_numerical_extractor.py`

| Function | Lines | Purpose |
|---|---:|---|
| `extract_numerical(pdf_bytes, page_number, filename, sample_count=100, efficiency_count=100, density=None)` | [42–234](src/pump_numerical_extractor.py#L42-L234) | Digitise detected continuous curves; optionally calculate efficiency. |
| `export_zip(result)` | [239–253](src/pump_numerical_extractor.py#L239-L253) | Package separate raw and resampled CSVs, plus metadata and summary. |

### `src/pump_operating_points.py`

| Function | Lines | Purpose |
|---|---:|---|
| `_curve(data, kind, diameter, field)` | [25–36](src/pump_operating_points.py#L25-L36) | Read original calibrated values (not the lower-resolution sampled table). |
| `_find_boundary(page, bounds)` | [41–84](src/pump_operating_points.py#L41-L84) | Locate a single slanted/vertical line beside the printed Qmin label. |
| `_intersect(rows, a, b)` | [89–119](src/pump_operating_points.py#L89-L119) | Intersect a head polyline with the Qmin line in PDF coordinates. |
| `build_operating_points(pdf_bytes, page_number, data, points_per_impeller=100)` | [124–245](src/pump_operating_points.py#L124-L245) | Use a common flow grid within the overlap of head and power curves. |
| `export_operating_zip(result)` | [250–258](src/pump_operating_points.py#L250-L258) | Export the additional tables and evidence; leave the raw CSV ZIP untouched. |

### `src/pump_pdf_reader.py`

| Function | Lines | Purpose |
|---|---:|---|
| `inspect_page(pdf_bytes: bytes, page_number: int)` | [20–104](src/pump_pdf_reader.py#L20-L104) | Return source-derived information for one selected page. |

### `src/pump_workspace.py`

| Function | Lines | Purpose |
|---|---:|---|
| `cached_count(pdf_bytes)` | [25–26](src/pump_workspace.py#L25-L26) | See explanatory comments in source and calling function. |
| `cached_inspection(pdf_bytes, page_number)` | [31–32](src/pump_workspace.py#L31-L32) | See explanatory comments in source and calling function. |
| `cached_detection(pdf_bytes, page_number, marker_count)` | [38–40](src/pump_workspace.py#L38-L40) | Cache detection results for the exact uploaded document and settings. |
| `show_pump_workspace()` | [45–171](src/pump_workspace.py#L45-L171) | Draw the upload controls and display information read from the PDF. |
| `cached_numerical(pdf_bytes, page, filename, sample_count, efficiency_count, density)` | [177–179](src/pump_workspace.py#L177-L179) | Recalculate only when the file, page or extraction settings change. |
| `show_numerical_workspace(pdf_bytes, filename, page, file_id, detected)` | [184–265](src/pump_workspace.py#L184-L265) | Display numerical settings and export independently of preview markers. |

### `src/verify_curve.py`

| Function | Lines | Purpose |
|---|---:|---|
| `map_coordinate(value, ticks)` | [32–39](src/verify_curve.py#L32-L39) | Map linearly between two known reference points. |
| `inverse(value, ticks)` | [44–46](src/verify_curve.py#L44-L46) | Convert an engineering value back into a PDF coordinate. |
| `verify(pdf, folder)` | [51–131](src/verify_curve.py#L51-L131) | Read exported CSV, check numerical and visual agreement, write audit files. |

