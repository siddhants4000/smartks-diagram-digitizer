# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Pumps workspace: upload, select, inspect and preview a manufacturer PDF.

This workspace reads source metadata and detects chart candidates.
Step 14 adds Excel export of the current numerical and verification results.
The existing page-22 pilot scripts are kept untouched.
"""
import json
import streamlit as st
from src.pump_pdf_reader import page_count, inspect_page
from src.pump_chart_detector import detect_charts
from src.pump_numerical_extractor import extract_numerical, export_zip, SCHEMA, csv_bytes
from src.pump_efficiency_verifier import verify_efficiency_labels
from src.pump_excel_exporter import export_excel
from src.pump_operating_points import build_operating_points, export_operating_zip


# Cache read-only operations so changing a widget does not repeatedly parse
# a large PDF. The original file remains local to the running application.
@st.cache_data(max_entries=4, show_spinner=False)
# Input: uploaded PDF bytes. Output: page count. Streamlit caches the read-only result for
# identical file bytes instead of reopening the PDF on every interaction.
def cached_count(pdf_bytes):
    return page_count(pdf_bytes)


@st.cache_data(max_entries=4, show_spinner=False)
# Inputs: PDF bytes and selected page number. Output: source metadata and preview from the
# reader. Cached per exact document/page.
def cached_inspection(pdf_bytes, page_number):
    return inspect_page(pdf_bytes, page_number)


@st.cache_data(max_entries=4, show_spinner=False)
# Inputs: PDF bytes, page number and overlay marker count. Output: detected curves, calibration
# and overlay. Changing marker count invalidates only this detection-preview cache.
def cached_detection(pdf_bytes, page_number, marker_count):
    """Cache detection results for the exact uploaded document and settings."""
    return detect_charts(pdf_bytes, page_number, marker_count)


# No explicit inputs: render the full Pumps workspace in Streamlit, read the user's upload and
# page selection, and delegate engineering calculations to backend modules.
def show_pump_workspace():
    """Draw the upload controls and display information read from the PDF."""
    st.subheader("1. Manufacturer document")
    st.caption("Choose a PDF and its actual PDF page number (starting at 1).")
    # Uploading a file supplies its bytes to Python. There is no fixed path
    # or hardcoded input filename in this new workspace.
    # The uploader accepts a local PDF. getvalue below retrieves its bytes; no fixed filename is
    # required in this application path.
    upload = st.file_uploader("Upload pump catalogue (PDF)", type=["pdf"], key="pump_upload")
    if upload is None:
        st.info("Upload a PDF to inspect and digitise a supported individual pump chart.")
        return
    pdf_bytes = upload.getvalue()
    try:
        # Call the backend reader to count pages; invalid documents stop the UI with an error
        # rather than producing guessed metadata.
        count = cached_count(pdf_bytes)
        if count < 1:
            raise ValueError("This PDF contains no pages.")
    except Exception as exc:
        st.error(f"Could not open PDF: {exc}")
        return

    # Include the source identity in the widget key so selecting a shorter
    # PDF cannot leave an old, out-of-range page number in the control.
    import hashlib
    # Fingerprint the uploaded bytes for widget/request identity. Different documents with the
    # same name must not share a page selection or result.
    file_id = hashlib.sha256(pdf_bytes).hexdigest()
    st.write(f"**{upload.name}** · {count} PDF pages")
    # The page control is one-based and bounded by the detected total page count. The initial
    # value of 1 is a UI default, not a hardcoded extraction page.
    page = st.number_input("PDF page number", min_value=1, max_value=count,
                           value=1, step=1, key=f"pump_page_{file_id}")
    st.caption("For our KSB pilot, select page 22. Other pages can also be inspected.")
    # The page selector, not a constant in the extraction script, decides
    # which page is passed to the reader. The cache is specific to file/page.
    try:
        with st.spinner("Reading the selected PDF page…"):
            # Read the actual selected page through the cached inspection function; the
            # displayed metadata comes from pump_pdf_reader.py.
            result = cached_inspection(pdf_bytes, int(page))
    except Exception as exc:
        st.error(f"Could not inspect this page: {exc}")
        return

    st.divider()
    st.subheader("2. Page preview and detected source information")
    preview_col, info_col = st.columns([1.15, 1], gap="large")
    with preview_col:
        st.image(result["preview_png"], caption=f"Original PDF page {page}", use_container_width=True)
    with info_col:
        st.write("**Pump metadata read from page text**")
        for label, value in (("Series", result["series"]), ("Pump size", result["model"]),
                             ("Speed (rpm)", result["speed_rpm"]),
                             ("Figure", ", ".join(result["figure_candidates"])),
                             ("Document edition", ", ".join(result["edition_candidates"]))):
            st.write(f"**{label}:** {value if value is not None and value != '' else 'Not detected'}")
        st.write("**Printed impeller diameter labels (mm):** " + (", ".join(f"{d:g}" for d in result["diameter_labels_mm"]) or "Not detected"))
        st.write(f"**PDF drawing paths:** {result['drawing_paths']}")
        if result["candidate_individual_chart"]:
            st.success("Candidate individual Etanorm chart detected. Review the labels against the preview.")
        for warning in result["warnings"]:
            st.warning(warning)
        st.write("**Axis labels and units read from source**")
        if result["axis_labels"]:
            # Keep the literal source text and parsed units separately.
            st.dataframe(result["axis_labels"], hide_index=True, use_container_width=True)
        else:
            st.caption("No supported axis labels detected.")
        with st.expander("Inspect original PDF text"):
            st.text(result["source_text"] or "No selectable text found.")
        # Exclude the binary preview from the machine-readable JSON file.
        # Exclude the binary preview from the inspection JSON, retain source text, labels and
        # fingerprint, and offer it as a browser download.
        metadata = {key: val for key, val in result.items() if key != "preview_png"}
        metadata["source_filename"] = upload.name
        st.download_button("Download page inspection (JSON)", data=json.dumps(metadata, ensure_ascii=False, indent=2),
                           file_name=f"pump_page_{page}_inspection.json", mime="application/json")

    st.divider()
    st.subheader("3. Automatic chart recognition and calibration")
    st.caption("Experimental Etanorm detector. No page-specific drawing indices or axis coordinates are supplied.")
    # Do not proceed to automatic detection when the reader does not recognise a supported
    # individual chart candidate.
    if not result["candidate_individual_chart"]:
        st.warning("This page is not a supported individual chart candidate. Detection is disabled.")
        return

    # The marker count changes the number of original vector vertices shown
    # on the preview only. It does not alter the source data or calibration.
    # This slider changes only the number of coloured preview markers per curve. 20 is the
    # configured default, not a detected count or an export resolution.
    markers = st.slider("Preview markers per curve", 5, 100, 20, 5, key="pump_marker_count")
    # Store the current file/page request when the user clicks Detect. A different file/page
    # requires its own detection request.
    if st.button("Detect charts and curves", key="pump_detect", type="primary"):
        st.session_state["pump_detection_key"] = (file_id, int(page))
    if st.session_state.get("pump_detection_key") != (file_id, int(page)):
        st.caption("Click Detect charts and curves to inspect the selected page.")
        return
    try:
        with st.spinner("Finding grid lines, printed ticks and curve candidates…"):
            # Call the geometry detector with actual uploaded bytes, selected page and current
            # marker count; all recognition happens in the backend.
            detected = cached_detection(pdf_bytes, int(page), int(markers))
    except ValueError as exc:
        st.warning(str(exc))
        return
    except Exception as exc:
        st.error(f"Chart detection failed: {exc}")
        return

    # Display candidate path indices, vertex counts, proposed labels and calibration details. An
    # ambiguous diameter is explicitly flagged for review.
    candidates = detected["curve_candidates"]
    st.write(f"**Detected grid panels:** {len(detected['panels'])} · **Curve candidates:** {len(candidates)}")
    st.caption("Red: head · Blue: NPSH · Green: power. Review the overlay and proposed diameter associations before use.")
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.image(detected["preview_png"], caption="Automatically detected grid boundaries and original vector points", use_container_width=True)
    with right:
        st.write("**Curve candidates**")
        st.dataframe(candidates, hide_index=True, use_container_width=True)
        if any(c["proposed_diameter_mm"] is None for c in candidates):
            st.warning("Some curve diameter associations are ambiguous; review is required.")
        st.write("**Axis calibration diagnostics**")
        st.dataframe([{"characteristic": p["characteristic"], "source_label": p["source_label"],
                       "printed_y_ticks": len(p["vertical_calibration"]["ticks"]),
                       "max_y_tick_residual": p["vertical_calibration"]["max_tick_residual"]}
                      for p in detected["panels"]], hide_index=True, use_container_width=True)
        with st.expander("Calibration details (PDF grid coordinates and printed tick values)"):
            st.json(detected["panels"])
        # Download the actual detection report without the PNG bytes, and offer the PNG
        # separately. These are evidence files, not the numerical tables.
        data = {k: v for k, v in detected.items() if k != "preview_png"}
        data["source_filename"] = upload.name
        st.download_button("Download chart detection (JSON)", json.dumps(data, ensure_ascii=False, indent=2),
                           file_name=f"pump_page_{page}_detection.json", mime="application/json")
        st.download_button("Download detection overlay (PNG)", detected["preview_png"],
                           file_name=f"pump_page_{page}_detection.png", mime="image/png")
    st.info("Review the curve candidates and proposed diameter associations. Qmin and complete operating limits are not yet recognised.")
    show_numerical_workspace(pdf_bytes, upload.name, int(page), file_id, detected)


@st.cache_data(max_entries=3, show_spinner=False)
# Inputs: exact PDF/page/name, requested sample counts and optional density. Output: cached
# numerical result from the backend, independent of preview-marker count.
def cached_numerical(pdf_bytes, page, filename, sample_count, efficiency_count, density):
    """Recalculate only when the file, page or extraction settings change."""
    return extract_numerical(pdf_bytes, page, filename, sample_count, efficiency_count, density)


# Inputs: current PDF, filename, page, fingerprint and detected candidates. Output: rendered
# extraction controls, numeric preview and downstream verification/export sections.
def show_numerical_workspace(pdf_bytes, filename, page, file_id, detected):
    """Display numerical settings and export independently of preview markers.

    A review checkbox is required for each uploaded file/page. It records a
    user's candidate review, not an independent accuracy certification.
    """
    st.divider()
    st.subheader("4. Numerical extraction and output resolution")
    st.caption("Raw vector points are preserved. The settings below control interpolated or calculated output rows, not the number of overlay markers above.")
    # Do not allow extraction when the detector has unresolved diameter associations; review
    # does not override backend safeguards.
    if any(c['proposed_diameter_mm'] is None for c in detected['curve_candidates']):
        st.warning("An ambiguous diameter prevents numerical extraction.")
        return
    # Ask the user to review the detected curves. This acknowledgement is not independent
    # validation or an automatic correction of a wrong curve association.
    confirmed = st.checkbox("I reviewed the detected curves and proposed diameter labels against the original chart.", key=f"review_{file_id}_{page}")
    # Control numerical point count per continuous curve. Default 100 is configurable; raw
    # source vertices are preserved separately.
    sample_count = st.number_input("Exported numerical points per continuous curve", min_value=2, max_value=1000, value=100, step=10, key="pump_sample_count")
    st.caption(f"With {len(detected['curve_candidates'])} candidates, this requests {len(detected['curve_candidates'])*sample_count:,} interpolated rows. Both endpoints of each non-negative plotted flow interval are included.")
    # Optional continuous efficiency requires a confirmed reference density and shaft-power
    # interpretation. The 1000 kg/m³ default is an assumption, not a value automatically read
    # from the current chart.
    calculate = st.checkbox("Also calculate continuous pump efficiency from head and power", value=False, key="pump_calculate_eff")
    efficiency_count, density = 100, None
    if calculate:
        efficiency_count = st.number_input("Calculated efficiency points per impeller", min_value=2, max_value=1000, value=100, step=10, key="pump_eff_count")
        density = st.number_input("Assumed reference fluid density (kg/m³)", min_value=1.0, max_value=2000.0, value=1000.0, step=10.0, key="pump_density")
        st.caption("1000 kg/m³ is a starting assumption from the original KSB pilot, not a value automatically read from this page. Confirm the source conditions before using it.")
        shaft_confirmed = st.checkbox("I confirm the reference density and interpret the printed pump power as shaft input, not electrical power.", key=f"shaft_{file_id}_{page}")
        st.info("These efficiency values are calculated, not additional manufacturer-published markings. The published labels are checked separately in section 6 after numerical extraction.")
    else:
        shaft_confirmed = True
    # Include ALL settings in the request identity, so an old result is never
    # displayed after a user changes file, page, resolution or assumptions.
    # Include PDF fingerprint, page, filename, both sample counts and density in a request
    # identity; changed settings require a new extraction rather than showing an old result.
    request = (file_id, page, filename, int(sample_count), int(efficiency_count), density)
    ready = confirmed and shaft_confirmed
    if st.button("Extract numerical data", type="primary", disabled=not ready, key="pump_extract_data"):
        st.session_state["pump_numerical_request"] = request
    if not ready or st.session_state.get("pump_numerical_request") != request:
        st.caption("Review the chart, choose the output settings and click Extract numerical data.")
        return
    try:
        with st.spinner("Converting PDF vertices and sampling each curve…"):
            # KEY BACKEND CALL: extract_numerical produces raw and interpolated head/power/NPSH
            # data and optional calculated efficiency. The UI does not calculate the engineering
            # values itself.
            data = cached_numerical(pdf_bytes, page, filename, int(sample_count), int(efficiency_count), density)
    except Exception as exc:
        st.error(f"Numerical extraction stopped: {exc}")
        return

    st.divider()
    st.subheader("5. Extracted data preview and downloads")
    # Compute display counts from actual returned tables, not from fixed pilot numbers.
    raw_count = sum(len(rows) for rows in data['raw'].values())
    sampled_count = sum(len(rows) for rows in data['sampled'].values())
    cols = st.columns(3)
    cols[0].metric("Raw vector points", f"{raw_count:,}")
    cols[1].metric("Interpolated rows", f"{sampled_count:,}")
    cols[2].metric("Calculated efficiency rows", f"{len(data['efficiency']):,}")
    st.dataframe(data['summary'], hide_index=True, use_container_width=True)
    for warning in data['metadata']['warnings']:
        st.warning(warning)
    # Show actual sampled data in engineering units. Choose a characteristic
    # and a diameter, so the preview remains readable even for 1000 samples.
    # Let the user inspect one characteristic and one diameter at a time, then select the
    # appropriate numerical value column for the preview plot.
    kinds = list(SCHEMA) + (["calculated_efficiency"] if data['efficiency'] else [])
    kind = st.selectbox("Characteristic to preview", kinds, key="pump_result_kind")
    rows = data['efficiency'] if kind == "calculated_efficiency" else data['sampled'][kind]
    diameters = sorted({r['impeller_diameter_mm'] for r in rows}, reverse=True)
    diameter = st.selectbox("Impeller diameter (mm)", diameters, key=f"preview_diameter_{file_id}_{page}_{kind}")
    selected = [r for r in rows if r['impeller_diameter_mm'] == diameter]
    y = "efficiency_pct" if kind == "calculated_efficiency" else SCHEMA[kind][2]
    import pandas as pd  # Installed as a Streamlit dependency.
    st.scatter_chart(pd.DataFrame(selected), x="flow_m3_h", y=y)
    st.dataframe(selected, hide_index=True, use_container_width=True)
    st.download_button("Download numerical data (tab-separated CSV ZIP)", export_zip(data), file_name=f"pump_page_{page}_numerical.zip", mime="application/zip")
    st.caption("The ZIP contains separate raw and sampled tables, calculated efficiency if enabled, summary and source/calibration metadata. Published efficiency checks and the formatted workbook are available below.")
    # Pass the same numerical result to published efficiency verification and
    # Qmin/operating-point generation, then supply their evidence to the Excel exporter.
    verified = show_efficiency_verification(pdf_bytes, page, file_id, request, data)
    operating = show_operating_workspace(pdf_bytes, page, request, data)
    show_excel_export(page, data, verified, detected["preview_png"], operating)


@st.cache_data(max_entries=3, show_spinner=False)
# Inputs: PDF, page, current numerical result and tolerance. Output: cached published-efficiency
# verification result from the backend.
def cached_efficiency_verification(pdf_bytes, page, data, tolerance):
    """Cache the verification for the exact numerical result and tolerance."""
    return verify_efficiency_labels(pdf_bytes, page, data, tolerance)


# Inputs: PDF/page identity and current numerical result. Output: rendered comparison settings,
# evidence downloads and the current verified result (or None).
def show_efficiency_verification(pdf_bytes, page, file_id, request, data):
    """Read printed efficiency labels, compare them and expose the evidence."""
    st.divider()
    st.subheader("6. Published efficiency verification")
    st.caption("Printed labels are not resampled. Each mark is associated with a detected head curve by its geometry, then compared at its exact flow using the raw head and power vertices.")
    # Require calculated efficiency/density first; printed comparison cannot be performed
    # without the head/power interpretation and density assumption.
    if not data['efficiency']:
        st.info("Enable continuous efficiency calculation and confirm the density and shaft-power interpretation in section 4, then extract again.")
        return
    tolerance = st.number_input("Preliminary comparison tolerance (percentage points)", min_value=0.01, max_value=5.0, value=0.30, step=0.05, key="pump_eff_tolerance")
    st.caption("This is a configurable comparison threshold, not manufacturer accuracy or a certified uncertainty.")
    # Bind verification to the exact numerical request and tolerance; changed settings
    # invalidate the previous verification request.
    identity = (request, float(tolerance))
    if st.button("Verify published efficiency labels", type="primary", key="pump_verify_eff"):
        st.session_state['pump_eff_request'] = identity
    if st.session_state.get('pump_eff_request') != identity:
        return
    try:
        with st.spinner("Matching printed labels to their head-curve ticks…"):
            # KEY BACKEND CALL: detect actual printed efficiency ticks/labels and compare them
            # with H/P-based calculations. The UI displays the backend report, not a fixed pass
            # count.
            verified = cached_efficiency_verification(pdf_bytes, page, data, float(tolerance))
    except Exception as exc:
        st.warning(f"Published efficiency verification stopped: {exc}")
        return
    report = verified['report']
    cols = st.columns(3)
    cols[0].metric("Printed labels", report['label_count'])
    cols[1].metric("Preliminary comparisons passed", f"{report['passed']}/{report['label_count']}")
    cols[2].metric("Maximum difference (pp)", f"{report['max_difference_pp']:.4f}")
    st.image(verified['preview_png'], caption="Blue: comparison passes; red: comparison fails. Inspect all marked ticks against the source.", use_container_width=True)
    st.dataframe(verified['rows'], hide_index=True, use_container_width=True)
    st.download_button("Download published efficiency checks (tab-separated CSV)", csv_bytes(verified['rows']), file_name=f"pump_page_{page}_efficiency_checks.csv", mime="text/csv")
    st.download_button("Download verification overlay (PNG)", verified['preview_png'], file_name=f"pump_page_{page}_efficiency_overlay.png", mime="image/png")
    st.download_button("Download verification report (JSON)", json.dumps(report,ensure_ascii=False,indent=2), file_name=f"pump_page_{page}_efficiency_report.json", mime="application/json")
    st.caption("All comparisons are preliminary. Neither a PASS nor a close difference establishes independent accuracy or the permitted operating range.")

    return verified


@st.cache_data(max_entries=2, show_spinner=False)
# Inputs: current numerical result and optional evidence/operating result. Output: cached
# complete XLSX bytes.
def cached_excel(data, verified, detection_png, operating):
    """Only rebuild the workbook when extraction or evidence changes."""
    return export_excel(data, verified, detection_png, operating)


# Inputs: page and all current result tables/evidence. Output: Excel download control with
# explicit notices for optional stages not yet run.
def show_excel_export(page, data, verified, detection_png, operating):
    """Export the CURRENT request, never a saved workbook from a different page."""
    st.divider()
    st.subheader("8. Consolidated Excel workbook")
    if operating is None:
        st.caption("Qmin and aligned operating points have not been generated. Run section 7 first to include those tables.")
    if verified is None:
        st.info("Published efficiency checks have not run for these settings. The workbook will mark them as not generated. Run section 6 first to include them.")
    else:
        st.caption("Includes all published efficiency comparisons, including any FAIL results.")
    try:
        # KEY EXPORT CALL: pump_excel_exporter copies the current result into a workbook; it
        # does not create new engineering values.
        workbook = cached_excel(data, verified, detection_png, operating)
    except Exception as exc:
        st.error(f"Excel generation stopped: {exc}")
        return
    st.download_button("Download consolidated Excel workbook", workbook,
                       file_name=f"pump_page_{page}_consolidated.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.caption("Raw and sampled data are separate. The workbook includes source labels, metadata, charts and available source overlays. It is not an approved operating-range model.")


@st.cache_data(max_entries=3, show_spinner=False)
# Inputs: current PDF/page, numerical result and requested aligned point count. Output: cached
# Qmin and operating-point result.
def cached_operating(pdf_bytes, page, data, count):
    """Cache only the matching source, numerical result and resolution."""
    return build_operating_points(pdf_bytes, page, data, count)


# Inputs: current source and numerical request. Output: rendered Qmin/operating controls and
# matching result (or None if not yet generated or failed).
def show_operating_workspace(pdf_bytes, page, request, data):
    """Generate additional review tables without modifying raw curve data."""
    st.divider()
    st.subheader("7. Qmin and aligned operating points")
    st.caption("Automatically locate the printed Qmin line and intersect it with each head curve. Align head and power on the same flow grid; include NPSH only where published.")
    # Choose a separate count of common-flow points per impeller. Default 100 is independent of
    # raw count, sampled curve count and overlay count.
    count = st.number_input("Common-flow points per impeller", min_value=2, max_value=1000, value=100, step=10, key="pump_operating_count")
    # Bind the aligned-table request to current numerical settings plus the requested
    # common-flow count.
    identity = (request, int(count))
    if st.button("Detect Qmin and generate operating points", type="primary", key="pump_build_operating"):
        st.session_state['pump_operating_request'] = identity
    if st.session_state.get('pump_operating_request') != identity:
        return None
    try:
        with st.spinner("Intersecting the boundary and aligning flow values…"):
            # KEY BACKEND CALL: intersect Qmin and generate aligned H/P/NPSH/efficiency values
            # using pump_operating_points.py.
            result = cached_operating(pdf_bytes, page, data, int(count))
    except Exception as exc:
        st.warning(f"Qmin / operating point generation stopped: {exc}. The earlier extraction remains available.")
        return None
    # Display actual operating-row count and Qmin classifications from the report. Above-Qmin is
    # not safe-operating-range approval.
    report=result['report']
    st.image(result['preview_png'], caption="Green line: detected Qmin boundary. Green circles: estimated intersections with head curves.", use_container_width=True)
    st.dataframe(result['limits'], hide_index=True, use_container_width=True)
    cols=st.columns(3)
    cols[0].metric("Aligned rows", report['operating_rows'])
    cols[1].metric("Above Qmin", report['above_qmin'])
    cols[2].metric("Below / near Qmin", report['below_qmin']+report['qmin_boundary_review'])
    st.warning("Above Qmin does not establish a permitted operating point. Qmax and other limits are not determined. Missing NPSH is left blank.")
    st.dataframe(result['rows'], hide_index=True, use_container_width=True)
    st.download_button("Download Qmin and operating points (ZIP)", export_operating_zip(result), file_name=f"pump_page_{page}_operating_points.zip", mime="application/zip")
    return result
