"""Shared Streamlit interface for user-reviewed vector XY diagrams.

Component selection is navigation only. The same diagram workflow is used
for all eight component categories; pump-specific automation is optional.
"""
import hashlib
import json
import streamlit as st
from src.diagrams.pdf import page_count
from src.diagrams.excel import export_diagram_excel
from src.diagrams.export import csv_bytes
from src.diagrams.xy import inspect_xy,list_paths,extract_xy,export_xy_zip
from src.diagrams.vector_review import UNIT_OPTIONS, review_vector_result


def parse_ticks(text):
    """Parse one 'PDF coordinate, printed value' pair per line.

    Use decimal points, not decimal commas, because comma separates fields.
    The backend checks scale consistency and finite numbers before extraction.
    """
    result=[]
    for line in text.splitlines():
        if not line.strip(): continue
        parts=line.split(',')
        if len(parts)!=2: raise ValueError('Enter one coordinate,value pair per line.')
        result.append(tuple(float(p.strip()) for p in parts))
    return result


def format_ticks(ticks):
    """Display suggested coordinate/value pairs in an editable text field."""
    return '\n'.join(f'{x:.6f}, {y:g}' for x,y in ticks)


def show_diagram_workspace(component_id, review_context=None):
    """Render upload, diagram choice, reviewed calibration and export controls.

    Widget keys include source identity, page and panel so old inputs cannot
    accidentally be carried over to another source. No engineering values are
    generated until the user confirms the selected axes and paths.
    """
    st.subheader('Shared XY diagram digitisation')
    st.info('Reviewed vector mode: choose a plot, axis scales, printed labels and curve paths. '
            'This is not automatic recognition of arbitrary manufacturer layouts.')
    upload=st.file_uploader('Upload a vector PDF',type=['pdf'],key=f'xy_upload_{component_id}')
    if upload is None: return
    pdf=upload.getvalue(); key=f'xy_{component_id}_{hashlib.sha256(pdf).hexdigest()}'
    try: count=page_count(pdf)
    except Exception as exc: st.error(str(exc)); return
    page=int(st.number_input('PDF page number',min_value=1,max_value=count,value=1,step=1,key=key+'_page'))
    key+=f'_{page}'
    try: info=inspect_xy(pdf,page)
    except Exception as exc: st.error(str(exc)); return
    with st.expander('Original PDF page and extracted source text',expanded=True):
        st.image(info['preview']); st.text(info['text'])
    panels=info['panels']
    choice=st.selectbox('Chart area',list(range(len(panels)))+[-1],format_func=lambda i:f'Detected grid {i+1}' if i>=0 else 'Manual chart bounds',key=key+'_panel')
    key+=f'_{choice}'
    if choice>=0:
        panel=panels[choice]; bounds=panel['bounds']
    else:
        # Allow a page without a detected grid to be used with explicit bounds.
        st.caption('Enter left, top, right, bottom in PDF points. Origin is upper left.')
        try: bounds=[float(x.strip()) for x in st.text_input('Chart bounds',', '.join(str(v) for v in info['bounds']),key=key+'_bounds').split(',')]
        except ValueError: st.error('Enter four numeric coordinates.'); return
        if len(bounds)!=4: st.error('Enter four coordinates.'); return
        panel={'x_ticks':[],'y_ticks':[]}
    st.caption(f'Chart bounds in PDF points: {bounds}')
    # Include the selected diagram geometry in the state key.
    key+='_'+hashlib.sha256(repr(bounds).encode()).hexdigest()[:12]
    scales=st.columns(2)
    xs=scales[0].selectbox('X axis scale',['linear','log10'],key=key+'_xs')
    ys=scales[1].selectbox('Y axis scale',['linear','log10'],key=key+'_ys')
    # The user selects verbatim labels from actual extracted text, not a pump schema.
    labels=list(dict.fromkeys(s.strip() for s in info['text'].splitlines() if s.strip()))
    x_label=st.selectbox('Printed X axis label',['']+labels,key=key+'_xl')
    y_label=st.selectbox('Printed Y axis label',['']+labels,key=key+'_yl')
    st.caption('Check the suggested tick pairs against the source; correct them as needed. '
               'At least two per axis are required; use three or more to test consistency.')
    xt=st.text_area('X ticks: PDF coordinate, printed value',format_ticks(panel['x_ticks']),key=key+'_xt')
    yt=st.text_area('Y ticks: PDF coordinate, printed value',format_ticks(panel['y_ticks']),key=key+'_yt')
    segments=int(st.number_input('Minimum line segments per candidate',min_value=1,max_value=1000,value=2,key=key+'_segments'))
    try: paths,overlay=list_paths(pdf,page,bounds,segments)
    except Exception as exc: st.error(str(exc)); return
    if not paths: st.warning('No supported increasing-x paths found. Try a different panel or threshold.'); return
    with st.expander('Numbered curve candidates',expanded=True):
        st.image(overlay); st.dataframe(paths,use_container_width=True)
        # The built-in Streamlit table menu downloads comma-separated, unformatted
        # source values; use this explicit export for the requested tab/two-decimal file.
        st.download_button('Download path candidates (tab-separated, 2 decimals)',
                           csv_bytes(paths), file_name=f'vector_paths_page_{page}.tsv',
                           mime='text/tab-separated-values', key=key+'_paths_tsv')
    ids=st.multiselect('Select curve path IDs using the numbered preview',[r['path_index'] for r in paths],key=key+'_ids')
    samples=int(st.number_input('Export samples per curve',min_value=2,max_value=1000,value=100,key=key+'_samples'))
    markers=int(st.number_input('Overlay markers per curve',min_value=2,max_value=200,value=20,key=key+'_markers'))
    # Optional, explicit review settings are independent of the geometry engine.
    # Nothing is inferred from a manufacturer label or a component name.
    with st.expander('Optional curve labels, units and held-out calibration checks', expanded=True):
        st.caption('Select conversions only after checking the printed units. Keep as printed if uncertain.')
        x_unit=st.selectbox('X output unit conversion',list(UNIT_OPTIONS),key=key+'_xu')
        y_unit=st.selectbox('Y output unit conversion',list(UNIT_OPTIONS),key=key+'_yu')
        labels={i: st.text_input(f'Curve label for path {i}',value=f'Path {i}',key=key+f'_label_{i}') for i in ids}
        st.caption('Optional check ticks must NOT be included in the fit ticks above. '
                   'Move a reviewed interior tick from the fit list to the check list; '
                   'retain at least two fit ticks (prefer three or more).')
        x_check=st.text_area('X held-out ticks: PDF coordinate, printed value',key=key+'_xcheck')
        y_check=st.text_area('Y held-out ticks: PDF coordinate, printed value',key=key+'_ycheck')
        tolerance=float(st.number_input('Held-out tolerance (PDF points)',min_value=0.01,max_value=5.0,value=1.0,step=0.1,key=key+'_tol'))
    # Confirmation is specific to this configuration; changing an axis, path
    # or sampling setting resets the confirmation rather than reusing it.
    # Context belongs to the confirmed request: changing manufacturer or component
    # invalidates saved results so an old export cannot be mislabelled.
    context=dict(review_context or {})
    settings=(page,tuple(bounds),tuple(ids),xt,yt,x_label,y_label,xs,ys,samples,markers,
              x_unit,y_unit,tuple(labels.items()),x_check,y_check,tolerance,
              tuple(sorted(context.items())))
    confirmation_id=hashlib.sha256(repr(settings).encode()).hexdigest()[:16]
    confirm=st.checkbox('I checked paths, curve labels, printed units, conversions, scales and all tick positions against the PDF.',key=key+'_confirm_'+confirmation_id)
    request=settings+(confirm,upload.name)
    # Tie results to all inputs: any change requires a fresh extraction.
    if st.button('Digitise reviewed curves',disabled=not confirm or not ids or not x_label or not y_label,key=key+'_run'):
        try:
            result=extract_xy(pdf,page,upload.name,bounds,ids,parse_ticks(xt),parse_ticks(yt),x_label,y_label,xs,ys,samples,markers)
            result=review_vector_result(result,x_unit=x_unit,y_unit=y_unit,curve_labels=labels,
                                        x_checks=parse_ticks(x_check),y_checks=parse_ticks(y_check),tolerance=tolerance)
            if context:
                # User-selected UI labels are kept separate from verified source facts.
                result["metadata"]["ui_selection"] = context
            st.session_state[key+'_result']=(request,result)
        except Exception as exc:
            st.session_state.pop(key+'_result',None); st.error(str(exc))
    saved=st.session_state.get(key+'_result')
    if saved is None or saved[0]!=request: return
    result=saved[1]
    st.success(f"{len(result['raw'])} raw vertices; {len(result['sampled'])} sampled values. Independent review pending.")
    review=result['metadata']['vector_review']
    checks=[dict(axis=a,**r) for a,rows in review['held_out_checks'].items() for r in rows]
    st.caption('Output units: '+review['units']['x']['output_unit']+' / '+review['units']['y']['output_unit'])
    if checks: st.dataframe(checks,use_container_width=True)
    if not all(review['held_out_checks'].values()):
        st.warning('One or both axes have no held-out check; independent validation pending.')
    st.image(result['overlay']); st.dataframe(result['summary'],use_container_width=True)
    st.dataframe(result['sampled'][:100],use_container_width=True)
    st.download_button('Download tab-separated CSVs and evidence',export_xy_zip(result),file_name=f'diagram_page_{page}.zip',mime='application/zip',key=key+'_download')

    # Export the already reviewed result; never run extraction again for Excel.
    try:
        workbook=export_diagram_excel(result, component_id, 'vector')
        st.download_button('Download consolidated Excel workbook', workbook,
                           file_name=f'diagram_page_{page}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                           key=key+'_excel')
    except Exception as exc:
        st.warning(f'Excel export unavailable: {exc}. The original CSV ZIP remains available.')
