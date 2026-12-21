"""Generic reviewed-diagram Excel export; no component-specific mathematics.

Input is the same in-memory result used by the CSV exporter. Engineering
values are copied, not recalculated. Vector and raster output units and original units are retained exactly as reviewed.
Legacy vector results without explicit conversion remain as printed. This module
has no Streamlit dependency and never changes the input extraction result.
"""
import io
import json
import math
from numbers import Integral, Real

import fitz
import xlsxwriter

MODES = ('vector', 'continuous', 'discrete')


def _flatten(value, path=''):
    """Keep every metadata leaf, including list positions and empty containers."""
    if isinstance(value, dict) and value:
        for key, item in value.items():
            yield from _flatten(item, f'{path}.{key}' if path else key)
    elif isinstance(value, (tuple, list)) and value:
        for i, item in enumerate(value):
            yield from _flatten(item, f'{path}[{i}]')
    else:
        yield {'field': path, 'value': value}


def _calibration(metadata, mode):
    """Separate fitted ticks from independent held-out checks, if supplied."""
    if mode == 'vector':
        held = metadata.get('vector_review', {}).get('held_out_checks', {})
        axes = [(a, metadata[a+'_calibration'], held.get(a, []), metadata.get(a+'_source_label')) for a in ('x','y')]
        coordinate = 'PDF point'
    elif mode == 'continuous':
        axes = [(a, d['calibration'], d['check_ticks'], d['source_label'])
                for a, d in metadata['calibration']['axes'].items()]
        coordinate = 'native pixel'
    else:
        axes = [('y', metadata['y_calibration'], metadata['y_checks'], metadata.get('configuration', {}).get('y', {}).get('source_label'))]
        coordinate = 'native pixel'
    fits, checks = [], []
    for axis, cal, held, label in axes:
        for tick in cal['ticks']:
            fits.append(dict(axis=axis, source_label=label, coordinate_unit=coordinate,
                             coordinate=tick[0], printed_value=tick[1], scale=cal['scale'],
                             slope=cal['slope'], intercept=cal['intercept'],
                             max_tick_residual=cal['max_tick_residual'], residual_space=cal['residual_space']))
        for check in held:
            checks.append(dict(axis=axis, coordinate_unit=coordinate, **check))
    return fits, checks


def export_diagram_excel(result, component, mode):
    """Return a single XLSX, with source provenance, data, metadata and evidence.

    The caller chooses the extraction route, not the component name. Missing
    evidence and invalid numbers are errors rather than silently lost data.
    No formulas or hyperlinks are inferred from untrusted source text.
    """
    if mode not in MODES or result.get('mode', mode) != mode:
        raise ValueError('Unknown or mismatched reviewed extraction mode.')
    data_keys = ('points',) if mode == 'discrete' else ('raw','sampled')
    primary = result[data_keys[-1]]
    if not primary or not result['summary']:
        raise ValueError('No reviewed numerical results to export.')
    meta = result['metadata']
    first = primary[0]
    # Legacy vector results remain as printed; enriched vector results use
    # the same explicit source/output convention as raster results.
    if mode == 'vector':
        reviewed = meta.get('vector_review', {}).get('units', {})
        selected = [a.upper() for a,u in reviewed.items() if u.get('converted')]
        units = ('Reviewed conversion on '+', '.join(selected)+'; unselected axes as printed' if selected
                 else 'As printed; no SI conversion inferred')
    else:
        units = 'Reviewed conversion factors; source and output columns retained'
    context = (meta.get('curve_config', {}).get('source_context', {}) if mode == 'continuous' else
               meta.get('configuration', {}).get('source_context', {}) if mode == 'discrete' else {})
    # Preserve exact metadata regardless of the source-context nesting used by a backend.
    if mode == 'discrete' and not context:
        for value in meta.values():
            if isinstance(value, dict) and 'source_context' in value:
                context = value['source_context']; break
    fits, checks = _calibration(meta, mode)
    flags = [row for row in primary if row.get('review_status') not in (None, '', 'preliminary_review')]
    buffer = io.BytesIO()
    # XlsxWriter is already a dependency of the existing pump application.
    with xlsxwriter.Workbook(buffer, {'in_memory': True, 'strings_to_formulas': False,
                                      'strings_to_urls': False}) as book:
        book.set_properties({'title':'SMART-KS reviewed diagram data', 'comments':'Preliminary graphical estimates; independent validation pending.'})
        header = book.add_format({'bold':True,'bg_color':'#174B63','font_color':'#FFFFFF','text_wrap':True,'valign':'vcenter'})
        text = book.add_format({'valign':'top','text_wrap':True})
        # Display two decimals while retaining the stored engineering value.
        # Values below 0.01 (e.g. flow in m3/s) use two-decimal scientific
        # notation to avoid an apparently zero result.
        numeric = book.add_format({'num_format':'0.00','valign':'top'})
        tiny_numeric = book.add_format({'num_format':'0.00E+00','valign':'top'})
        integer = book.add_format({'num_format':'0','valign':'top'})
        warning = book.add_format({'bg_color':'#FFF0D2','font_color':'#854B08','text_wrap':True,'valign':'top'})
        def cell(ws, r, c, value, fmt=None):
            """Write text literally and preserve numeric types; refuse truncation."""
            if value is None:
                ws.write_blank(r,c,None,fmt or text); return
            if isinstance(value,bool): ws.write_boolean(r,c,value,fmt); return
            if isinstance(value,Real):
                if not math.isfinite(value): raise ValueError('Non-finite workbook value.')
                display = (integer if isinstance(value, Integral) else
                           tiny_numeric if value != 0 and abs(value) < 0.01 else numeric)
                ws.write_number(r,c,value,fmt or display); return
            if not isinstance(value,str): value=json.dumps(value,ensure_ascii=False,allow_nan=False)
            if len(value)>32767: raise ValueError('Metadata exceeds Excel cell length; use the existing ZIP export.')
            ws.write_string(r,c,value,fmt or text)
        def table(name, rows, empty_note='No entries available in this extraction.', priority=()):
            """Consistent headers and filters; retain union of all row fields."""
            ws=book.add_worksheet(name); ws.freeze_panes(1,0); ws.hide_gridlines(2)
            if not rows:
                ws.set_column(0,0,90); cell(ws,0,0,empty_note,warning); ws.set_row(0,30); return ws
            keys=list(dict.fromkeys(k for row in rows for k in row))
            keys=[k for k in priority if k in keys]+[k for k in keys if k not in priority]
            if len(rows)>1048575 or len(keys)>16384: raise ValueError('Table exceeds Excel limits.')
            ws.set_row(0,32)
            for c,k in enumerate(keys):
                cell(ws,0,c,k,header)
                strings=[len(str(row[k])) for row in rows[:200] if isinstance(row.get(k),str)]
                width=min(48,max(16,len(k)+2,min(48,max(strings,default=0)+2)))
                ws.set_column(c,c,width)
            for r,row in enumerate(rows,1):
                height=18
                for c,k in enumerate(keys):
                    v=row.get(k); flagged=k in ('review_status','result') and (v not in (None,'','PASS','preliminary_review'))
                    cell(ws,r,c,v,warning if flagged else None)
                    if isinstance(v,str) and len(v)>45: height=max(height,min(120,15*(1+len(v)//42)))
                ws.set_row(r,height)
            ws.autofilter(0,0,len(rows),len(keys)-1)
            return ws
        overview=[('Component category',component),('Extraction mode',mode),('Status',meta.get('status','Independent validation pending')),
                  ('Source filename',first['source_filename']),('Source SHA-256',first['source_sha256']),('PDF page',first['pdf_page']),
                  ('Image ID',first.get('image_id')),('X axis',first.get('x_source_label')),('Y axis',first.get('y_source_label')),
                  ('Units policy',units),('X output unit',first.get('x_output_unit','As printed')),('Y output unit',first.get('y_output_unit','As printed')),
                  ('Curves',len(result['summary'])),('Raw rows',len(result['raw']) if 'raw' in data_keys else None),
                  ('Exported rows',len(primary)),('Held-out checks passed',sum(r.get('result')=='PASS' for r in checks)),
                  ('Held-out checks available',len(checks)),('Flagged data rows',len(flags)),
                  ('Important limitation','All values are preliminary graphical estimates, not independently verified manufacturer measurements.'),
                  ('Sampling',meta.get('sampling',meta.get('x_method', 'Continuous raster; see metadata for sampling count.'))),
                  ('Evidence','Embedded original prepared chart (raster) and extraction overlays; see Evidence sheet.'),
                  ('Precision','Excel stores numbers to approximately 15 significant digits; retain CSV/JSON ZIP for original serialization.')]
        ws=table('Overview',[{'Item':k,'Value':v} for k,v in overview]); ws.set_column(0,0,31);ws.set_column(1,1,84)
        table('Curve Summary',result['summary'])
        for key in data_keys:
            table({'raw':'Raw Data','sampled':'Sampled Data','points':'Labelled Points'}[key],result[key],
                  priority=('curve_label','drawing_index','point_id','x_value','x_output_unit','y_value','y_output_unit',
                            'x_source_value','x_source_unit','y_source_value','y_source_unit','review_status','data_origin'))
        table('Calibration Ticks',fits)
        table('Calibration Checks',checks,'No separate held-out checks provided by this route; independent validation pending.')
        table('Review Flags',flags,'No explicit row-level flags provided. This does NOT certify extraction accuracy.')
        table('Source Context',list(_flatten(context)) if context else [],'No additional operating conditions supplied. See source labels and metadata.')
        metadata_sheet=table('Metadata',list(_flatten(meta)))
        metadata_sheet.set_column(0,0,62); metadata_sheet.set_column(1,1,80)
        # Embed the actual original PNG bytes; do not redraw or resample curves.
        # Use distinct image positions sized from the source aspect ratio.
        evidence=book.add_worksheet('Evidence');evidence.hide_gridlines(2);evidence.set_column('A:P',12)
        row=0
        images=[('Prepared source chart','prepared_chart'),('Calibration overlay','calibration_overlay'),('Curve verification overlay','overlay')]
        for title,key in images:
            if key not in result:
                if key=='overlay' or (key=='prepared_chart' and mode!='vector') or (key=='calibration_overlay' and mode=='continuous'):
                    raise ValueError(f'Missing required evidence: {key}.')
                continue
            png=result[key]; pix=fitz.Pixmap(png)
            scale=min(1,900/pix.width,900/pix.height)
            # XlsxWriter uses the image DPI in placement, normalise scale to 96 DPI.
            sx=scale*(pix.xres or 96)/96; sy=scale*(pix.yres or 96)/96
            evidence.merge_range(row,0,row,10,title,header)
            evidence.insert_image(row+1,0,key+'.png',{'image_data':io.BytesIO(png),'x_scale':sx,'y_scale':sy,'object_position':1,'description':title})
            row+=math.ceil(pix.height*scale/20)+5
        evidence.merge_range(row,0,row+1,10,'Overlays show graphical alignment only; independent numerical verification remains pending.',warning)
    return buffer.getvalue()
