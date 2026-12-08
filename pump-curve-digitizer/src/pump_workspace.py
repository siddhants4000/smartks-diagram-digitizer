# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Pumps workspace: upload, select, inspect and preview a manufacturer PDF.

This workspace reads source metadata and detects chart candidates.
Step 12 adds numerical extraction, configurable sampling and CSV downloads.
The existing page-22 pilot scripts are kept untouched.
"""
# LEGACY SNAPSHOT NOTE: this older Step 12 workspace exists inside src. The active dashboard
# imports the root-level pump_workspace.py, which also includes later verification and Excel
# stages. Keep this copy unchanged in behaviour unless deliberately removing it later.
import json
import streamlit as st
from src.pump_pdf_reader import page_count, inspect_page
from src.pump_chart_detector import detect_charts
from src.pump_numerical_extractor import extract_numerical, export_zip, SCHEMA


# Cache read-only operations so changing a widget does not repeatedly parse
# a large PDF. The original file remains local to the running application.
@st.cache_data(max_entries=4, show_spinner=False)
# Input: uploaded PDF bytes. Output: page count cached for the same file bytes.
def cached_count(pdf_bytes):
    return page_count(pdf_bytes)


@st.cache_data(max_entries=4, show_spinner=False)
# Inputs: PDF bytes and page number. Output: cached source metadata and preview.
def cached_inspection(pdf_bytes, page_number):
    return inspect_page(pdf_bytes, page_number)


@st.cache_data(max_entries=4, show_spinner=False)
# Inputs: PDF bytes, selected page and preview marker count. Output: cached detector result;
# marker count affects display only.
def cached_detection(pdf_bytes, page_number, marker_count):
    """Cache detection results for the exact uploaded document and settings."""
    return detect_charts(pdf_bytes, page_number, marker_count)


# No explicit inputs: draw the legacy Pumps UI for upload, inspection, detection and numerical
# CSV export; later features are not implemented in this copy.
def show_pump_workspace():
    """Draw the upload controls and display information read from the PDF."""
    st.subheader("1. Manufacturer document")
    st.caption("Choose a PDF and its actual PDF page number (starting at 1).")
    # Uploading a file supplies its bytes to Python. There is no fixed path
    # or hardcoded input filename in this new workspace.
    # Accept a PDF upload, read its actual bytes and count pages through the backend. No fixed
    # filename is required.
    upload = st.file_uploader("Upload pump catalogue (PDF)", type=["pdf"], key="pump_upload")
    if upload is None:
        st.info("Upload a PDF to inspect and digitise a supported individual pump chart.")
        return
    pdf_bytes = upload.getvalue()
    try:
        count = cached_count(pdf_bytes)
        if count < 1:
            raise ValueError("This PDF contains no pages.")
    except Exception as exc:
        st.error(f"Could not open PDF: {exc}")
        return

    # Include the source identity in the widget key so selecting a shorter
    # PDF cannot leave an old, out-of-range page number in the control.
    import hashlib
    # Use the file fingerprint for the page-selection widget identity so different files are
    # kept separate.
    file_id = hashlib.sha256(pdf_bytes).hexdigest()
    st.write(f"**{upload.name}** · {count} PDF pages")
    page = st.number_input("PDF page number", min_value=1, max_value=count,
                           value=1, step=1, key=f"pump_page_{file_id}")
    st.caption("For our KSB pilot, select page 22. Other pages can also be inspected.")
    # The page selector, not a constant in the extraction script, decides
    # which page is passed to the reader. The cache is specific to file/page.
    try:
        with st.spinner("Reading the selected PDF page…"):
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
        metadata = {key: val for key, val in result.items() if key != "preview_png"}
        metadata["source_filename"] = upload.name
        st.download_button("Download page inspection (JSON)", data=json.dumps(metadata, ensure_ascii=False, indent=2),
                           file_name=f"pump_page_{page}_inspection.json", mime="application/json")

    st.divider()
    st.subheader("3. Automatic chart recognition and calibration")
    st.caption("Experimental Etanorm detector. No page-specific drawing indices or axis coordinates are supplied.")
    if not result["candidate_individual_chart"]:
        st.warning("This page is not a supported individual chart candidate. Detection is disabled.")
        return

    # The marker count changes the number of original vector vertices shown
    # on the preview only. It does not alter the source data or calibration.
    # The default marker count is a user-interface setting, not a number detected from the
    # source PDF.
    markers = st.slider("Preview markers per curve", 5, 100, 20, 5, key="pump_marker_count")
    if st.button("Detect charts and curves", key="pump_detect", type="primary"):
        st.session_state["pump_detection_key"] = (file_id, int(page))
    if st.session_state.get("pump_detection_key") != (file_id, int(page)):
        st.caption("Click Detect charts and curves to inspect the selected page.")
        return
    try:
        with st.spinner("Finding grid lines, printed ticks and curve candidates…"):
            # Call the detector on the selected page and current marker count to generate curve
            # candidates and preview.
            detected = cached_detection(pdf_bytes, int(page), int(markers))
    except ValueError as exc:
        st.warning(str(exc))
        return
    except Exception as exc:
        st.error(f"Chart detection failed: {exc}")
        return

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
        data = {k: v for k, v in detected.items() if k != "preview_png"}
        data["source_filename"] = upload.name
        st.download_button("Download chart detection (JSON)", json.dumps(data, ensure_ascii=False, indent=2),
                           file_name=f"pump_page_{page}_detection.json", mime="application/json")
        st.download_button("Download detection overlay (PNG)", detected["preview_png"],
                           file_name=f"pump_page_{page}_detection.png", mime="image/png")
    st.info("Review the curve candidates and proposed diameter associations. Qmin and complete operating limits are not yet recognised.")
    show_numerical_workspace(pdf_bytes, upload.name, int(page), file_id, detected)


@st.cache_data(max_entries=3, show_spinner=False)
# Inputs: PDF, page, filename, sample count, efficiency count and optional density. Output:
# cached numerical backend result.
def cached_numerical(pdf_bytes, page, filename, sample_count, efficiency_count, density):
    """Recalculate only when the file, page or extraction settings change."""
    return extract_numerical(pdf_bytes, page, filename, sample_count, efficiency_count, density)


# Inputs: current source, selected page and detected candidates. Output: numerical extraction
# settings, preview and CSV ZIP download.
def show_numerical_workspace(pdf_bytes, filename, page, file_id, detected):
    """Display numerical settings and export independently of preview markers.

    A review checkbox is required for each uploaded file/page. It records a
    user's candidate review, not an independent accuracy certification.
    """
    st.divider()
    st.subheader("4. Numerical extraction and output resolution")
    st.caption("Raw vector points are preserved. The settings below control interpolated or calculated output rows, not the number of overlay markers above.")
    # Reject unresolved diameter associations before allowing extraction.
    if any(c['proposed_diameter_mm'] is None for c in detected['curve_candidates']):
        st.warning("An ambiguous diameter prevents numerical extraction.")
        return
    # Ask the user to review candidate identities; this is an acknowledgement rather than
    # independent source validation.
    confirmed = st.checkbox("I reviewed the detected curves and proposed diameter labels against the original chart.", key=f"review_{file_id}_{page}")
    # Numerical sample count is configurable and independent from the overlay markers or raw
    # vertex count.
    sample_count = st.number_input("Exported numerical points per continuous curve", min_value=2, max_value=1000, value=100, step=10, key="pump_sample_count")
    st.caption(f"With {len(detected['curve_candidates'])} candidates, this requests {len(detected['curve_candidates'])*sample_count:,} interpolated rows. Both endpoints of each non-negative plotted flow interval are included.")
    # Optional efficiency is calculated from H and P, not additional manufacturer-published
    # labels. Density and shaft-input assumptions are explicit.
    calculate = st.checkbox("Also calculate continuous pump efficiency from head and power", value=False, key="pump_calculate_eff")
    efficiency_count, density = 100, None
    if calculate:
        efficiency_count = st.number_input("Calculated efficiency points per impeller", min_value=2, max_value=1000, value=100, step=10, key="pump_eff_count")
        density = st.number_input("Assumed reference fluid density (kg/m³)", min_value=1.0, max_value=2000.0, value=1000.0, step=10.0, key="pump_density")
        st.caption("1000 kg/m³ is a starting assumption from the original KSB pilot, not a value automatically read from this page. Confirm the source conditions before using it.")
        shaft_confirmed = st.checkbox("I confirm the reference density and interpret the printed pump power as shaft input, not electrical power.", key=f"shaft_{file_id}_{page}")
        st.info("These efficiency values are calculated, not additional manufacturer-published markings. Automatic extraction and comparison of printed efficiency labels is still pending.")
    else:
        shaft_confirmed = True
    # Include ALL settings in the request identity, so an old result is never
    # displayed after a user changes file, page, resolution or assumptions.
    # Include all numerical settings in the request identity so changing the source or
    # resolution cannot show a stale result.
    request = (file_id, page, filename, int(sample_count), int(efficiency_count), density)
    ready = confirmed and shaft_confirmed
    if st.button("Extract numerical data", type="primary", disabled=not ready, key="pump_extract_data"):
        st.session_state["pump_numerical_request"] = request
    if not ready or st.session_state.get("pump_numerical_request") != request:
        st.caption("Review the chart, choose the output settings and click Extract numerical data.")
        return
    try:
        with st.spinner("Converting PDF vertices and sampling each curve…"):
            # KEY BACKEND CALL: generate the raw and sampled numerical records through
            # pump_numerical_extractor.py. This workspace simply displays the returned data.
            data = cached_numerical(pdf_bytes, page, filename, int(sample_count), int(efficiency_count), density)
    except Exception as exc:
        st.error(f"Numerical extraction stopped: {exc}")
        return

    st.divider()
    st.subheader("5. Extracted data preview and downloads")
    # Count records in the actual result; do not use a fixed count from the pilot page.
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
    # Filter the result to a user-selected characteristic and diameter, then display the
    # corresponding value column in a scatter chart and table.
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
    # Export the separate numerical CSVs and metadata as a ZIP. Unlike the active root
    # workspace, this historical copy does not generate the consolidated XLSX.
    st.download_button("Download numerical data (CSV ZIP)", export_zip(data), file_name=f"pump_page_{page}_numerical.zip", mime="application/zip")
    st.caption("The ZIP contains separate raw and sampled tables, calculated efficiency if enabled, summary and source/calibration metadata. A formatted Excel workbook is not generated yet.")
