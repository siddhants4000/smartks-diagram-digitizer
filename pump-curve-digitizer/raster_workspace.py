"""Streamlit workspace for reviewed embedded-image diagram extraction.

The UI selects a source and collects configuration; it never computes new
engineering quantities. All calibration and tracing are delegated to the
Step 18–21 backend modules through raster_workflow.py.
"""
import hashlib
import json
from pathlib import Path

import streamlit as st
from src.diagrams.pdf import page_count
from src.diagrams.excel import export_diagram_excel
from src.diagrams.content import inspect_content
from src.diagrams.raster_calibration import native_chart, calibrate_raster
from src.diagrams.raster_workflow import (
    CONTINUOUS, DISCRETE, matching_preset, blank_configuration,
    check_configuration, request_fingerprint, run_reviewed_raster,
    export_reviewed_raster,
)

EXAMPLES = Path(__file__).resolve().parent / 'examples'


@st.cache_data(max_entries=4, show_spinner=False)
def cached_inspection(pdf, page, fraction):
    """Cache the actual page inventory and preview, not guessed chart identity."""
    report, _, preview = inspect_content(pdf, page, fraction)
    return report, preview


@st.cache_data(max_entries=4, show_spinner=False)
def cached_native_chart(pdf, page, image_id):
    """Cache native image preparation, including its source transparency mask."""
    return native_chart(pdf, page, image_id)


def json_text(value):
    """Display a configuration or metadata dictionary as readable JSON."""
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def edit_configuration(initial, mode, key):
    """Edit reviewed settings in the browser; keep exact configuration structure.

    Separate editable JSON blocks preserve the existing reviewed CLI schemas.
    Users may paste a previously reviewed configuration rather than enter every
    tick again. The source identity is validated, not automatically replaced.
    """
    st.caption('Pixel origin is the top-left of the native chart. Bounds are [left, top, right, bottom]. '
               'Tick pairs are [pixel coordinate, printed value]. Keep withheld check ticks separate from fit ticks.')
    if mode == CONTINUOUS:
        st.caption('At least 3 fit ticks and 1 held-out check per axis. Each curve needs label, RGB triplet '
                   'and tolerance; unit mappings need source_unit, output_unit and positive factor.')
        a = st.text_area('Calibration configuration (JSON)', json_text(initial['calibration']), height=320, key=key+'_cal')
        b = st.text_area('Curve and unit configuration (JSON)', json_text(initial['curves']), height=320, key=key+'_curves')
        return {'calibration': json.loads(a), 'curves': json.loads(b)}
    st.caption('Use integer pixel x positions paired with printed numerical labels; each curve must list '
               'its expected_x_values. The y axis requires at least 3 fit ticks and 1 held-out check.')
    a = st.text_area('Discrete diagram configuration (JSON)', json_text(initial['discrete']), height=420, key=key+'_discrete')
    return {'discrete': json.loads(a)}


def display_result(result, key, page, image_id, component_id):
    """Show exact backend output and offer a downloadable evidence archive."""
    continuous = result['mode'] == CONTINUOUS
    st.subheader('4. Extracted data and verification')
    if continuous:
        cols = st.columns(3)
        cols[0].metric('Curves', len(result['summary']))
        cols[1].metric('Raw pixel-centre estimates', len(result['raw']))
        cols[2].metric('Sampled rows', len(result['sampled']))
        report = result['metadata']['calibration']
        st.caption(f"Calibration checks: {report['checks_passed']}/{report['checks_total']} passed.")
        with st.expander('Calibration overlay and withheld ticks'):
            st.image(result['calibration_overlay'])
            for axis in ('x','y'):
                st.write(f'{axis.upper()} axis: {report["axes"][axis]["source_label"]}')
                st.dataframe(report['axes'][axis]['check_ticks'], use_container_width=True)
        rows = result['sampled']
    else:
        cols = st.columns(3)
        cols[0].metric('Curves', len(result['summary']))
        cols[1].metric('Labelled operating points', len(result['points']))
        low = sum(r['low_colour_support'] for r in result['summary'])
        cols[2].metric('Low-support points', low)
        if low:
            st.warning('Orange overlay marks identify low colour support; review these points independently.')
        st.caption('No interpolation between labelled x positions. All extracted positions are marked.')
        st.dataframe(result['metadata']['y_checks'], use_container_width=True)
        rows = result['points']
    st.image(result['overlay'], caption='Source image with estimated curve positions. Review against the original.')
    st.dataframe(result['summary'], use_container_width=True)
    st.caption(f"Output units: {rows[0]['x_output_unit']} / {rows[0]['y_output_unit']}. Original values and units remain in the CSV.")
    st.dataframe(rows[:200], use_container_width=True)
    if len(rows)>200:
        st.caption('Showing the first 200 rows. The ZIP contains every row.')
    st.warning('Preliminary graphical estimates; independent numerical verification is still required. '
               'Calibration checks and software tests are not overall accuracy certification.')
    with st.expander('Metadata and assumptions'):
        st.json(result['metadata'])
    st.download_button('Download tab-separated CSVs and verification evidence (ZIP)',
                       export_reviewed_raster(result),
                       file_name=f'raster_page_{page}_image_{image_id}_{result["mode"]}.zip',
                       mime='application/zip', key=key+'_download')
    # The workbook is built from the same saved result as the CSV archive.
    try:
        workbook = export_diagram_excel(result, component_id, result['mode'])
        st.download_button('Download consolidated Excel workbook', workbook,
                           file_name=f'raster_page_{page}_image_{image_id}_{result["mode"]}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                           key=key+'_excel')
    except Exception as exc:
        st.warning(f'Excel export unavailable: {exc}. The original CSV ZIP remains available.')



def show_raster_workspace(component_id, initial_mode=None, review_context=None):
    """Render the complete reviewed raster workflow for any component category."""
    st.subheader('Reviewed raster diagram digitisation')
    st.info('For screenshot-based embedded charts. Choose the image and review its axis ticks, '
            'curve colours, labels and units. This is not automatic OCR or universal chart recognition.')
    upload = st.file_uploader('Upload manufacturer PDF', type=['pdf'], key=f'raster_upload_{component_id}')
    if upload is None:
        return
    pdf = upload.getvalue()
    key = f'raster_{component_id}_{hashlib.sha256(pdf).hexdigest()}'
    try:
        total = page_count(pdf)
    except Exception as exc:
        st.error(f'PDF could not be opened: {exc}')
        return
    st.subheader('1. Inspect page content')
    page = int(st.number_input('PDF page number', min_value=1, max_value=total, value=1, step=1, key=key+'_page'))
    key += f'_p{page}'
    fraction = st.slider('Large-image candidate threshold (% of page area)', 1, 50, 5, key=key+'_fraction') / 100
    try:
        report, preview = cached_inspection(pdf, page, fraction)
    except Exception as exc:
        st.error(f'Page inspection failed: {exc}')
        return
    cols = st.columns(3)
    cols[0].metric('Vector drawing paths', report['vector_paths'])
    cols[1].metric('Displayed images', report['displayed_images'])
    cols[2].metric('Large image candidates', report['large_image_candidates'])
    st.write(report['page_evidence'])
    st.caption(report['limitation'])
    st.image(preview, caption='Numbered candidate image regions (size heuristic, not automatic chart identification).')
    with st.expander('Image inventory and inspection report'):
        st.dataframe(report['images'], use_container_width=True)
        st.download_button('Download content report', json_text(report), file_name=f'content_page_{page}.json', mime='application/json', key=key+'_inspection')
    candidates = [r for r in report['images'] if r['candidate']]
    if not candidates:
        st.info('No large embedded image candidates. Lower the threshold if the chart is small, or use the reviewed vector workflow for vector charts.')
        return
    st.subheader('2. Select the embedded chart')
    records = {r['image_id']:r for r in candidates}
    image_id = st.selectbox('Image ID', list(records), format_func=lambda i:f"Image {i} — {records[i]['width_px']} × {records[i]['height_px']} px", key=key+'_image')
    key += f'_i{image_id}'
    try:
        png, meta = cached_native_chart(pdf, page, image_id)
    except Exception as exc:
        st.error(f'Native image preparation not supported: {exc}')
        return
    st.image(png, caption=f"Native chart: {meta['width_px']} × {meta['height_px']} pixels; {meta['image_preparation']}")
    st.download_button('Download native prepared chart (PNG)', png, file_name=f'chart_page_{page}_image_{image_id}.png', mime='image/png', key=key+'_native')
    st.subheader('3. Review diagram settings')
    # Suggest the verified configuration when its exact identity matches.
    presets = {mode: matching_preset(meta, mode, EXAMPLES) for mode in (CONTINUOUS, DISCRETE)}
    modes = [CONTINUOUS, DISCRETE]
    # Home-page Continuous/Discrete cards preselect the requested structure.
    # Keep the original radio so a user can correct an initial choice. Separate
    # widget keys prevent one card from inheriting the other card's selection.
    preferred = initial_mode if initial_mode in modes else next((m for m in modes if presets[m] is not None), CONTINUOUS)
    mode = st.radio('Horizontal axis / curve structure', modes, index=modes.index(preferred),
                    format_func=lambda m: 'Continuous curves (linear or logarithmic axes)' if m==CONTINUOUS else 'Discrete labelled x positions (irregular axis)',
                    key=key+'_mode_'+(initial_mode if initial_mode in modes else 'auto'))
    key += '_'+mode
    preset = presets[mode]
    choices = ['Reviewed example for this exact image', 'New reviewed configuration'] if preset else ['New reviewed configuration']
    origin = st.radio('Configuration source', choices, key=key+'_origin')
    use_preset = origin == choices[0] and preset is not None
    initial = preset if use_preset else blank_configuration(meta, mode, upload.name)
    key += '_example' if use_preset else '_custom'
    if use_preset:
        st.success('Matching reviewed example available. Inspect the original chart and settings before extraction.')
    else:
        st.warning('No preset used. Supply your own reviewed plot bounds, ticks, curve colours, labels and unit mappings. '
                   'Measure pixel coordinates in the downloaded native chart; the app does not infer them.')
    try:
        with st.expander('Edit / inspect reviewed diagram configuration', expanded=not use_preset):
            config = edit_configuration(initial, mode, key)
        check_configuration(config, meta, mode)
    except (ValueError, TypeError, KeyError) as exc:
        st.error(f'Configuration needs review: {exc}')
        return
    points = markers = None
    if mode == CONTINUOUS:
        cols=st.columns(2)
        points=int(cols[0].number_input('Numerical samples per curve', min_value=2,max_value=1000,value=100,step=1,key=key+'_points'))
        markers=int(cols[1].number_input('Overlay markers per curve', min_value=2,max_value=200,value=20,step=1,key=key+'_markers'))
        st.caption('Samples and display markers are independent of native pixel-centre count.')
    else:
        st.caption('Discrete mode exports only explicitly labelled x-axis positions; sample and marker settings do not apply.')
    try:
        request = request_fingerprint(meta, mode, config, upload.name, points, markers)
        # Include user-selected context in identity to invalidate stale results.
        context = dict(review_context or {})
        request += "_" + hashlib.sha256(
            json.dumps(context, sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
    except (ValueError, TypeError) as exc:
        st.error(f'Invalid configuration: {exc}')
        return
    # Confirmation and saved results are bound to the effective input hash.
    # Changes to source, mode, configuration, samples or markers hide stale data.
    confirmed=st.checkbox('I reviewed the selected image, bounds, ticks, curve identities, colour thresholds and units.', key=key+'_confirm_'+request)
    if mode == CONTINUOUS and st.button('Check calibration only', disabled=not confirmed, key=key+'_check'):
        try:
            cal, overlay = calibrate_raster(png, meta, dict(config['calibration'], source_filename=upload.name))
            st.session_state[key+'_cal_result'] = (request, cal, overlay)
        except Exception as exc:
            st.session_state.pop(key+'_cal_result',None)
            st.error(f'Calibration stopped: {exc}')
    checked = st.session_state.get(key+'_cal_result')
    if confirmed and checked and checked[0]==request:
        cal=checked[1]
        st.write(f"Withheld calibration checks: {cal['checks_passed']}/{cal['checks_total']} passed.")
        st.image(checked[2])
    if st.button('Extract reviewed raster curves', type='primary', disabled=not confirmed, key=key+'_run'):
        # Clear prior output before attempting the current request, including failures.
        st.session_state.pop(key+'_result', None)
        try:
            with st.spinner('Applying reviewed calibration and extracting curve pixels…'):
                result = run_reviewed_raster(pdf, upload.name, meta, mode, config, points, markers)
            if context:
                # Do not overwrite manufacturer/source context extracted from the PDF.
                result["metadata"]["ui_selection"] = context
            st.session_state[key+'_result']=(request,result)
        except Exception as exc:
            st.error(f'Extraction stopped: {exc}')
            st.caption('Review the configuration or source image. No numerical export is produced for this failed request.')
    saved=st.session_state.get(key+'_result')
    if confirmed and saved and saved[0]==request:
        display_result(saved[1], key, page, image_id, component_id)
