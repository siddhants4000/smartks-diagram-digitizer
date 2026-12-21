# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Build an Excel review workbook from the current extraction results.

This module does NOT read curves from the PDF or create new numerical values.
It packages the numerical engine's raw, interpolated and calculated tables,
plus the optional published-label checks, into one downloadable .xlsx file.
Original PDF axis labels remain separate from standardized column names.
"""
import io
import json
import math
import xlsxwriter
from .pump_numerical_extractor import SCHEMA


# Inputs: numerical result, optional published-efficiency verification, optional detection PNG,
# optional Qmin/operating result. Output: complete .xlsx file as bytes. This module formats
# existing data; it does not digitise curves.
def export_excel(data, verified=None, detection_png=None, operating=None):
    """Return workbook bytes for the current PDF/page and sampling settings.

    verified is None until the optional published-label checks have run.
    detection_png is the current detection overlay, not an external file path.
    The workbook is built in memory; the original PDF and CSVs are untouched.
    """
    # STEP 1: Check that the verification evidence belongs to this extraction.
    # Read current source identity. Check that optional verification records match the current
    # PDF, page, density, label count and pass count before they can appear in the workbook.
    meta = data['metadata']
    report = verified['report'] if verified is not None else None
    if report is not None:
        if (report['source_sha256'] != meta['source_sha256'] or
                report['pdf_page'] != meta['pdf_page'] or
                report['density_kg_m3'] != meta['assumed_density_kg_m3'] or
                len(verified['rows']) != report['label_count'] or
                sum(r['result'] == 'PASS' for r in verified['rows']) != report['passed'] or
                any(r['source_filename'] != meta['source_filename'] or
                    r['source_sha256'] != meta['source_sha256'] or
                    r['pdf_page'] != meta['pdf_page'] for r in verified['rows'])):
            raise ValueError('Verification evidence does not match the current extraction.')

    # Optional aligned data must belong to the same source and assumptions.
    # Check optional operating-point metadata matches the same PDF, page, filename and density
    # assumption. Do not combine evidence from different requests.
    if operating is not None:
        op_report = operating['report']
        if any(op_report[k] != meta[k] for k in ('source_sha256','pdf_page','source_filename','assumed_density_kg_m3')):
            raise ValueError('Operating-point evidence does not match current extraction.')
    # STEP 2: Create an in-memory workbook. Disable formula and hyperlink
    # interpretation for source text (e.g. a user-supplied PDF filename).
    # Build the workbook in memory for the browser download. Disable automatic formula/URL
    # interpretation of source text. Closing the workbook finalises the XLSX archive.
    out = io.BytesIO()
    with xlsxwriter.Workbook(out, {'in_memory': True, 'strings_to_formulas': False,
                                   'strings_to_urls': False}) as book:
        book.set_properties({'title': 'SMART-KS pump characteristic data',
                             'comments': 'Preliminary extraction; independent review pending.'})
        header = book.add_format({'bold': True, 'bg_color': '#16445C', 'font_color': 'white',
                                  'text_wrap': True, 'valign': 'vcenter'})
        title = book.add_format({'bold': True, 'font_size': 18, 'font_color': '#16445C'})
        # The number format controls displayed decimals only, not underlying stored numerical
        # precision.
        num = book.add_format({'num_format': '0.00'})
        tiny_num = book.add_format({'num_format': '0.00E+00'})
        def visible_format(value):
            # Excel keeps the exact stored number; only its appearance changes.
            return tiny_num if value != 0 and abs(value) < 0.01 else num
        wrapped = book.add_format({'text_wrap': True, 'valign': 'top'})
        note = book.add_format({'font_color': '#79501A', 'text_wrap': True, 'valign': 'top'})
        overview = book.add_worksheet('Overview')
        overview.hide_gridlines(2)
        overview.set_column('A:A', 39)
        overview.set_column('B:B', 91)
        overview.set_row(0, 31)
        overview.merge_range('A1:B1', 'SMART-KS | Pump characteristic data', title)
        overview.write_row(2, 0, ['Information', 'Value'], header)
        # Counts come from the actual tables, never from fixed pilot numbers.
        # OVERVIEW DATA: all counts are calculated from the actual result tables, not hardcoded
        # pilot counts. Optional checks are marked Not run when unavailable.
        entries = [('Source filename', meta['source_filename']), ('PDF page', meta['pdf_page']),
                   ('Pump series', meta['series']), ('Pump model', meta['pump_model']),
                   ('Speed (rpm)', meta['speed_rpm']), ('Figure', meta['figure']),
                   ('Document edition', meta['edition']),
                   ('Raw vector points', sum(map(len, data['raw'].values()))),
                   ('Resampled numerical points', sum(map(len, data['sampled'].values()))),
                   ('Calculated efficiency points', len(data['efficiency'])),
                   ('Published efficiency labels', report['label_count'] if report else 'Not run'),
                   ('Preliminary checks passed', report['passed'] if report else 'Not run'),
                   ('Maximum difference (pp)', report['max_difference_pp'] if report else None),
                   ('Comparison tolerance (pp)', report['tolerance_pp'] if report else None),
                   ('Reference density (kg/m³)', meta['assumed_density_kg_m3']),
                   ('Samples per continuous curve', meta['sample_count_per_curve']),
                   ('Status', 'Preliminary; independent review pending'),
                   ('NPSH missing diameters (mm)', ', '.join(map(str, meta['missing_npsh_diameters_mm'])) or 'None detected')]
        if operating is not None:
            entries.extend([('Aligned operating points', op_report['operating_rows']),
                            ('Qmin estimates', len(operating['limits'])),
                            ('Above Qmin (not operating approval)', op_report['above_qmin']),
                            ('Below Qmin', op_report['below_qmin']),
                            ('Near Qmin — review', op_report['qmin_boundary_review'])])
        for row, (key, value) in enumerate(entries, 3):
            overview.write(row, 0, key)
            overview.write(row, 1, value, visible_format(value) if isinstance(value, float) else wrapped)
        start = 4 + len(entries)
        overview.merge_range(start, 0, start, 1, 'Limitations and interpretation', header)
        # Preserve numerical extraction warnings and include operating-point warnings when
        # available. Remove warnings made obsolete by the added evidence in this workbook.
        warnings = list(meta['warnings'])
        # The ZIP warning applies to CSV, not to this workbook with checks.
        if report:
            warnings = [w for w in warnings if 'this numerical ZIP' not in w]
        if operating is not None:
            warnings = [w for w in warnings if 'Qmin and maximum operating limits' not in w]
            warnings.extend(op_report['warnings'])
        for i, warning in enumerate(warnings, start+1):
            overview.merge_range(i, 0, i, 1, warning, note)
            overview.set_row(i, 32)
        overview.freeze_panes(3, 0)

        # STEP 3: Copy existing rows into readable, filterable Excel tables.
        # Column order is for review only; no source fields are dropped.
        # Values remain numeric where appropriate, with full stored precision.
        # Nested helper inputs: sheet name, list of row dictionaries and preferred column order.
        # Outputs: worksheet and its column keys (or None if no data). It writes existing data
        # without recalculating physical values.
        def table(name, rows, priority=()):
            ws = book.add_worksheet(name)
            ws.hide_gridlines(2)
            # If the requested stage was not run, create a clearly labelled empty sheet instead
            # of inventing a value.
            if not rows:
                ws.write(0, 0, 'Not generated for these extraction settings.')
                ws.set_column(0, 0, 65)
                return None
            # Use the first row's dictionary keys as standardised headings; priority changes
            # order only. Original source label text remains in its own column/sheet.
            keys = list(rows[0])
            keys = [k for k in priority if k in keys] + [k for k in keys if k not in priority]
            ws.set_row(0, 35)
            ws.write_row(0, 0, keys, header)
            for col, key in enumerate(keys):
                width = 19 if key in priority else min(36, max(15, len(key)+2))
                if key in ('source_sha256', 'data_origin', 'verification_status'):
                    width = 38
                ws.set_column(col, col, width)
            # Write values cell by cell; finite floats remain numeric and blank values remain
            # blank. Preserve multiline source labels with wrapped formatting.
            for i, row in enumerate(rows, 1):
                for j, key in enumerate(keys):
                    val = row.get(key)
                    if isinstance(val, float):
                        if not math.isfinite(val):
                            raise ValueError(f'Nonfinite value in {name}.{key}')
                        ws.write_number(i, j, val, visible_format(val))
                    else:
                        ws.write(i, j, val)
                if any(isinstance(v, str) and '\n' in v for v in row.values()):
                    # Preserve exact multiline PDF labels but keep both lines visible.
                    ws.set_row(i, 30)
                    for j, key in enumerate(keys):
                        if isinstance(row.get(key), str) and '\n' in row[key]:
                            ws.write_string(i, j, row[key], wrapped)
            # Add filters and freeze headings for easy manual review; these are presentation
            # controls only.
            ws.autofilter(0, 0, len(rows), len(keys)-1)
            ws.freeze_panes(1, 0)
            return ws, keys

        # EXPORT MAPPING: copy the numerical summary and each raw and sampled characteristic to
        # separate worksheets. The exporter reads the rows produced by
        # pump_numerical_extractor.py.
        table('Curve Summary', data['summary'])
        chart_sources = []
        for kind, spec in SCHEMA.items():
            priority = ('impeller_diameter_mm', 'flow_m3_h', spec[2], 'point_id', 'value_source_label')
            table(f'Raw {kind.title()}', data['raw'][kind], priority)
            name = f'Sampled {kind.title()}'
            info = table(name, data['sampled'][kind], priority)
            if info:
                chart_sources.append((name, data['sampled'][kind], info[1], spec[2], spec[1], kind.title()))
        # Write calculated efficiency separately from the printed-efficiency verification rows;
        # no extra published values are fabricated.
        info = table('Calculated Efficiency', data['efficiency'],
                     ('impeller_diameter_mm', 'flow_m3_h', 'efficiency_pct', 'head_m', 'pump_power_kW'))
        if info:
            chart_sources.append(('Calculated Efficiency', data['efficiency'], info[1], 'efficiency_pct', '%', 'Calculated efficiency'))
        table('Published Efficiency Checks', verified['rows'] if verified else [],
              ('impeller_diameter_mm', 'flow_m3_h', 'published_efficiency_pct', 'calculated_efficiency_pct',
               'absolute_difference_pp', 'tolerance_pp', 'result'))
        # Additional operating-point tables are optional; original raw tables stay intact.
        # Include Qmin and aligned operating rows only if the optional operating stage has
        # completed.
        if operating is not None:
            table('Qmin Estimates', operating['limits'], ('impeller_diameter_mm','qmin_estimate_m3_h','head_at_qmin_m','review_band_m3_h'))
            table('Operating Points', operating['rows'], ('impeller_diameter_mm','flow_m3_h','head_m','pump_power_kW','npsh_required_m','calculated_efficiency_pct','qmin_estimate_m3_h','qmin_status','npsh_status'))
        # STEP 4: Preserve original axis labels, including secondary units,
        # and the explicitly standardized engineering column names.
        # Write verbatim source axis labels and the documented mapping to machine-readable
        # columns as separate sheets.
        table('Source Labels', meta['original_axis_labels'])
        table('Column Mapping', [dict(characteristic=k, **v) for k,v in meta['standardized_columns'].items()])
        # Keep complete metadata, including calibration and candidate details.
        # Split large JSON/text fields rather than truncate Excel's cell limit.
        rows = []
        export_meta = dict(meta)
        if operating is not None:
            export_meta["operating_report"] = op_report
        # Serialise each metadata entry to text; split large entries into 10,000-character parts
        # so source text and calibration details are not truncated.
        for key, value in export_meta.items():
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
            for i in range(0, max(1, len(text)), 10000):
                rows.append({'field': key, 'part': i//10000+1, 'value': text[i:i+10000]})
        if report:
            rows.extend({'field': 'efficiency_report.'+k, 'part': 1, 'value': v} for k,v in report.items())
        ws, _ = table('Metadata', rows)
        ws.set_column('C:C', 95)
        for i, r in enumerate(rows, 1):
            ws.write(i, 2, r['value'], wrapped)
            ws.set_row(i, min(150, max(22, 15*(str(r['value']).count('\n')+1))))
        # STEP 5: Plot the sampled curves in Excel using existing x/y columns.
        # No numerical extrapolation or recalculation occurs here.
        charts = book.add_worksheet('Charts')
        charts.hide_gridlines(2)
        charts.write('A1', 'Sampled characteristics | plotted domains only', title)
        # EXCEL CHART GENERATION: group the existing sampled rows by contiguous impeller
        # diameter. Each series references the sheet's flow column and characteristic value
        # column; no new numbers are calculated.
        for i, (name, rows, keys, value_key, unit, label) in enumerate(chart_sources):
            chart = book.add_chart({'type': 'scatter', 'subtype': 'straight'})
            start = 0
            while start < len(rows):
                d = rows[start]['impeller_diameter_mm']
                end = start+1
                while end < len(rows) and rows[end]['impeller_diameter_mm'] == d:
                    end += 1
                # XlsxWriter chart references use zero-based sheet coordinates; data start one
                # row below the heading. Connect the points for each diameter only.
                chart.add_series({'name': f'{d:g} mm',
                                  'categories': [name, start+1, keys.index('flow_m3_h'), end, keys.index('flow_m3_h')],
                                  'values': [name, start+1, keys.index(value_key), end, keys.index(value_key)]})
                start = end
            chart.set_title({'name': label})
            chart.set_x_axis({'name': 'Flow [m³/h]'})
            chart.set_y_axis({'name': f'{label} [{unit}]'})
            chart.set_legend({'position': 'bottom'})
            chart.set_size({'width': 560, 'height': 325})
            charts.insert_chart(3+(i//2)*18, (i%2)*9, chart)
        # STEP 6: Embed the exact overlays from the current UI request.
        evidence = book.add_worksheet('Visual Evidence')
        evidence.hide_gridlines(2)
        evidence.write('A1', 'Source overlays | preliminary review', title)
        # VISUAL EVIDENCE: embed the optional in-memory detection, printed-efficiency and Qmin
        # overlays belonging to the current request; display Not generated if absent.
        overlays = [(0, 'Curve detection overlay', detection_png),
                    (10, 'Published efficiency verification', verified['preview_png'] if verified else None)]
        if operating is not None:
            overlays.append((20, 'Qmin boundary estimate', operating['preview_png']))
        for col, label, png in overlays:
            evidence.write(2, col, label, header)
            if png:
                # PNG dimensions are read from the actual image header.
                # Read PNG width from its header and scale it for display. This affects
                # appearance only, not the engineering data.
                width = int.from_bytes(png[16:20], 'big')
                scale = 480 / width
                evidence.insert_image(4, col, 'overlay.png', {'image_data': io.BytesIO(png), 'x_scale': scale, 'y_scale': scale})
            else:
                evidence.write(4, col, 'Not generated.')
    # Return the complete finalised workbook bytes to the caller; Streamlit supplies the actual
    # download filename.
    return out.getvalue()
