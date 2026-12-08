# SMART-KS | Commented source for non-programmer review
# Diagram-based refactor: shared primitives live in src/diagrams.
# Pump interpretation and existing output contracts remain separate.

"""Convert automatically detected Etanorm paths to numerical datasets.

Inputs: uploaded PDF bytes, page number, source filename, sampling settings.
Outputs: raw vector rows, evenly spaced flow samples, optional calculated
pump efficiencies, coverage summary, provenance and a downloadable CSV ZIP.
This is the experimental Step 12 engine. It is not an operating-limit model.
The detector's page-specific output is reused, not hardcoded curve indices.
"""
import hashlib
import io
import json
import zipfile
from collections import defaultdict
import fitz
import numpy as np
from .pump_pdf_reader import inspect_page
from .pump_chart_detector import detect_charts
from .diagrams.axes import convert as _convert
from .diagrams.geometry import polyline_vertices
from .diagrams.sampling import validate_count as _validate_count, sample_linear
from .diagrams.export import csv_bytes
from .diagrams.pdf import checked_page

# These are documented output schema names, not claimed PDF text. Source
# labels are checked and retained separately in each row and metadata.
# STANDARD OUTPUT SCHEMA: characteristic names, metric symbols/units and machine-readable CSV
# column names are deliberately defined in code. Actual source labels are separately read from
# and checked against the PDF. The headings are not claimed to be verbatim manufacturer text.
SCHEMA = {'head': ('H', 'm', 'head_m'),
          'power': ('P', 'kW', 'pump_power_kW'),
          'npsh': ('NPSHR', 'm', 'npsh_required_m')}
G = 9.80665  # standard gravitational acceleration in m/s²


# Inputs: PDF bytes, one-based page, source filename, requested sampled count, requested
# calculated-efficiency count and optional confirmed density. Output: raw/sampled/efficiency
# tables, summary and metadata; no disk file is written here.
def extract_numerical(pdf_bytes, page_number, filename, sample_count=100,
                      efficiency_count=100, density=None):
    """Digitise detected continuous curves; optionally calculate efficiency.

    density=None disables calculated efficiency. Otherwise the caller supplies
    the assumed reference density in kg/m³ and accepts shaft-power interpretation.
    Returns ordinary Python dictionaries/lists suitable for CSV and UI previews.
    """
    # Check both requested resolutions and require positive finite density when efficiency
    # calculation is enabled.
    _validate_count(sample_count)
    _validate_count(efficiency_count)
    if density is not None and (not np.isfinite(density) or density <= 0):
        raise ValueError('Reference fluid density must be positive and finite.')

    # STEP 1: Read labels and detect paths from this exact document/page.
    # No data are taken from the old page-22 scripts or their output files.
    # Obtain source metadata and rerun the chart detector on the actual selected page. Only two
    # preview markers are needed in this internal call; they do not control raw extraction.
    meta = inspect_page(pdf_bytes, page_number)
    detected = detect_charts(pdf_bytes, page_number, 2)
    # Hash the uploaded document and verify the detection describes the same PDF/page. Protects
    # against mixing results from different sources.
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    if detected['sha256'] != digest or detected['pdf_page'] != page_number:
        raise ValueError('Detection does not match the uploaded file/page.')
    # Create convenient lookups for the detected panel calibrations and original source labels.
    # Require the metric flow and vertical labels to match the supported schema.
    panels = {p['characteristic']: p for p in detected['panels']}
    labels = {(l['symbol'], l['unit']): l['source_label'] for l in meta['axis_labels']}
    flow_label = labels.get(('Q', 'm³/h'))
    if not flow_label:
        raise ValueError('Metric flow label not detected.')
    for kind, (symbol, unit, _) in SCHEMA.items():
        if kind not in panels or panels[kind]['source_label'] != labels.get((symbol, unit)):
            raise ValueError(f'Unconfirmed printed axis label for {kind}.')

    # STEP 2: Check associations before generating rows. An ambiguous or
    # duplicate diameter must not silently be used in an engineering dataset.
    # Check diameter associations and coverage before extracting any numerical rows. A missing,
    # duplicate or ambiguous association stops extraction rather than inventing a curve.
    coverage = defaultdict(set)
    for candidate in detected['curve_candidates']:
        kind, diameter = candidate['characteristic'], candidate['proposed_diameter_mm']
        if kind not in SCHEMA or diameter is None or diameter not in meta['diameter_labels_mm']:
            raise ValueError('Unknown or ambiguous curve association; review detection.')
        if diameter in coverage[kind]:
            raise ValueError(f'Duplicate {kind} curve for diameter {diameter}.')
        coverage[kind].add(diameter)
    # Head and power must cover the same printed diameters; NPSH may cover only a subset, but at
    # least one identified curve is required by this snapshot.
    if not coverage['head'] or coverage['head'] != coverage['power'] or not coverage['npsh'] or not coverage['npsh'] <= coverage['head'] or coverage['head'] != set(meta['diameter_labels_mm']):
        raise ValueError('Curve coverage does not match the printed diameter labels; manual review needed.')

    # The common metadata repeated in rows makes each CSV traceable on its own.
    # Common metadata is added to each record, so each exported row can be traced to the
    # selected source and review status.
    common = dict(source_filename=filename, source_sha256=digest, pdf_page=page_number,
                  series=meta['series'], pump_model=meta['model'], speed_rpm=meta['speed_rpm'],
                  figure='; '.join(meta['figure_candidates']), edition='; '.join(meta['edition_candidates']),
                  flow_source_label=flow_label, verification_status='preliminary; independent review pending')
    raw = {kind: [] for kind in SCHEMA}
    sampled = {kind: [] for kind in SCHEMA}
    curves = {}
    summary = []
    with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
        # DATA SOURCE: open the selected original PDF page and retrieve its actual vector
        # drawing instructions. Use the automatically detected index, not a manually supplied
        # path number.
        drawings = checked_page(doc,page_number).get_drawings()
        # Process every detected characteristic candidate. The panel determines the correct
        # calibration and SCHEMA selects the standardised engineering value column.
        for candidate in detected['curve_candidates']:
            kind = candidate['characteristic']
            diameter = candidate['proposed_diameter_mm']
            index = candidate['drawing_index']
            panel = panels[kind]
            value_field = SCHEMA[kind][2]
            base = dict(common, characteristic=kind, impeller_diameter_mm=diameter,
                        drawing_index=index, value_source_label=panel['source_label'])

            # STEP 3: Extract the actual x/y positions of the detected drawing.
            # A continuous line path has one more vertex than line segments.
            # Read the actual path's line commands; require connectivity and confirm the vertex
            # count is unchanged from detection.
            # Shared geometry reads and validates original PDF coordinates.
            points = np.array([tuple(p) for p in polyline_vertices(drawings[index])],dtype=float)
            if len(points) != candidate['vertices']:
                raise ValueError('Detected path vertex count changed.')

            # STEP 4: These two lines generate the engineering data: Q comes
            # from the horizontal PDF coordinate; H/P/NPSH from the vertical.
            # KEY DATA GENERATION (Q): convert all horizontal coordinates to volume flow in m³/h
            # using the detected flow-axis fit.
            q = _convert(points[:, 0], panel['flow_calibration'])
            # KEY DATA GENERATION (H/P/NPSH): convert all vertical coordinates using this
            # panel's detected metric calibration. The resulting values are metres for head/NPSH
            # or kW for power, not values estimated from the preview image.
            value = _convert(points[:, 1], panel['vertical_calibration'])
            # Require finite values and strictly increasing Q before interpolation; reject an
            # empty non-negative plotted flow interval.
            if not np.all(np.isfinite(q)) or not np.all(np.isfinite(value)) or not np.all(np.diff(q) > 0):
                raise ValueError('Non-finite values or non-increasing flow coordinates.')
            if q[-1] <= max(0., q[0]):
                raise ValueError('No non-negative flow interval to sample.')
            curves[(kind, diameter)] = (q, value, index)

            # STEP 5: Preserve ALL original vertices, including any tiny
            # negative flow caused by axis-fit residual. Never round or clip raw.
            # RAW CSV ROWS: each original vector vertex produces one row, including PDF x/y,
            # calibrated flow/value, impeller, source label, drawing index and data origin. Raw
            # count is not user-defined.
            for i, (xy, flow, v) in enumerate(zip(points, q, value), 1):
                raw[kind].append(dict(base, point_id=i, flow_m3_h=float(flow),
                    **{value_field:float(v)}, pdf_x=float(xy[0]), pdf_y=float(xy[1]),
                    data_origin='PDF vector vertex; linear axis calibration'))

            # STEP 6: Create exactly N equally spaced flows within the original
            # domain. Interpolate between neighbouring vertices; no extrapolation.
            # Restrict exported samples to non-negative flow, not a Qmin limit.
            # KEY SAMPLING: linspace generates exactly sample_count equally spaced Q values
            # across the non-negative plotted interval, including endpoints. It never extends
            # the curve beyond its domain.
            grid, values = sample_linear(q,value,sample_count,lower=0.)
            # SAMPLED CSV ROWS: write the interpolated values separately from raw points,
            # labelling their origin. The summary reports both raw and sampled counts
            # dynamically.
            for i, (flow, v) in enumerate(zip(grid, values), 1):
                sampled[kind].append(dict(base, point_id=i, flow_m3_h=float(flow),
                    **{value_field:float(v)}, data_origin='linear interpolation of calibrated PDF vertices'))
            summary.append(dict(characteristic=kind, impeller_diameter_mm=diameter,
                drawing_index=index, raw_points=len(q), sampled_points=len(grid),
                raw_flow_start_m3_h=float(q[0]), sampled_flow_start_m3_h=float(grid[0]),
                flow_end_m3_h=float(q[-1]), source_label=panel['source_label']))

    # STEP 7: Optional continuous efficiency is a calculated quantity, NOT
    # additional printed manufacturer labels. Use only the overlap of H/P.
    # Optional calculated efficiency: no density means no efficiency output. This is not
    # extraction of additional printed manufacturer labels.
    efficiency = []
    if density is not None:
        for diameter in sorted(coverage['head'], reverse=True):
            # Use the calibrated head and power curves belonging to the same diameter. Determine
            # their overlapping non-negative flow interval so neither quantity is extrapolated.
            hq, hv, hi = curves[('head', diameter)]
            pq, pv, pi = curves[('power', diameter)]
            lo, upper = max(0., hq[0], pq[0]), min(hq[-1], pq[-1])
            if upper <= lo:
                raise ValueError('Head and power have no overlapping flow domain.')
            # Generate the requested efficiency grid, then evaluate H and P at the same flow
            # values. Both interpolations use original calibrated data rather than resampled
            # tables.
            q = np.linspace(lo, upper, efficiency_count)
            h, p = np.interp(q, hq, hv), np.interp(q, pq, pv)
            if np.any(p <= 0) or np.any(h < 0):
                raise ValueError('Non-positive power or negative head prevents efficiency calculation.')
            # Convert m³/h to m³/s and kW to W before using rho*g*Q*H/P.
            # KEY EFFICIENCY EQUATION: eta[%] = 100 × rho × g × (Q/3600) × H / (P×1000). Q is
            # converted to m³/s and shaft kW to watts. Density is supplied by the user.
            eta = 100 * density * G * (q/3600) * h / (p*1000)
            # Stop if the calculation yields non-finite or greater-than-100% efficiency. This
            # check is a plausibility guard, not independent verification.
            if not np.all(np.isfinite(eta)) or np.any(eta > 100):
                raise ValueError('Non-physical calculated efficiency; check density and calibration.')
            # CALCULATED CSV ROWS: preserve H/P inputs, density and both original drawing
            # indices alongside the calculated percentage.
            for i, (flow, head, power, eff) in enumerate(zip(q, h, p, eta), 1):
                efficiency.append(dict(common, characteristic='calculated_efficiency',
                    impeller_diameter_mm=diameter, point_id=i, flow_m3_h=float(flow),
                    head_m=float(head), pump_power_kW=float(power), efficiency_pct=float(eff),
                    density_kg_m3=float(density), head_drawing_index=hi, power_drawing_index=pi,
                    data_origin='calculated from interpolated head and power; not a published label'))
    # Identify head/power diameters with no detected NPSH characteristic. Keep missing coverage
    # explicit and retain warnings about unverified source conditions.
    missing = sorted(coverage['head']-coverage['npsh'], reverse=True)
    warnings = ['Experimental detector; curve identity and numerical accuracy require independent review.',
                'Qmin and maximum operating limits are not established in this version. Samples cover plotted non-negative flow, not an approved operating range.',
                'NPSH uses the shared head/power flow calibration; separate NPSH l/s axis validation is pending.',
                'Published efficiency checks are a separate optional verification step; this numerical ZIP does not include them.',
                'Frequency, fluid temperature and material basis are not automatically extracted from booklet notes in this version.']
    if density is not None:
        warnings.append('Efficiency uses user-supplied reference density and assumes P [kW] is pump shaft input, not motor electrical power.')
    if missing:
        warnings.append('No detected NPSH curve for diameters: '+', '.join(f'{d:g} mm' for d in missing)+'. No values inferred.')
    # OUTPUT METADATA: preserve actual printed labels and text, fitted axes, candidate indices,
    # standard column mapping, user-selected resolutions and assumptions.
    metadata = dict(common, page_count=meta['page_count'], original_axis_labels=meta['axis_labels'],
        source_text=meta['source_text'], panels=detected['panels'], curve_candidates=[{k:v for k,v in c.items() if k!='displayed_markers'} for c in detected['curve_candidates']],
        standardized_columns={kind: {'source_label':panels[kind]['source_label'],'column':spec[2],'unit':spec[1]} for kind,spec in SCHEMA.items()},
        sample_count_per_curve=sample_count, calculated_efficiency_count_per_impeller=efficiency_count if density is not None else 0,
        assumed_density_kg_m3=density, gravity_m_s2=G, missing_npsh_diameters_mm=missing,
        sampling_method='equally spaced flow, piecewise linear interpolation, no extrapolation', warnings=warnings)
    return dict(raw=raw, sampled=sampled, efficiency=efficiency, summary=summary, metadata=metadata)


# Input: numerical extraction result. Output: in-memory ZIP bytes for download, containing raw
# and sampled CSVs, optional calculated efficiency, summary, metadata and warnings.
def export_zip(result):
    """Package separate raw and resampled CSVs, plus metadata and summary."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        # Write one raw and one sampled table for each supported characteristic; do not combine
        # raw and derived rows into a single ambiguous dataset.
        for kind in SCHEMA:
            z.writestr(f'raw_{kind}.csv', csv_bytes(result['raw'][kind]))
            z.writestr(f'sampled_{kind}.csv', csv_bytes(result['sampled'][kind]))
        if result['efficiency']:
            z.writestr('calculated_efficiency.csv', csv_bytes(result['efficiency']))
        z.writestr('curve_summary.csv', csv_bytes(result['summary']))
        z.writestr('metadata.json', json.dumps(result['metadata'], ensure_ascii=False, indent=2))
        z.writestr('READ_ME.txt', '\n'.join(result['metadata']['warnings']))
    return stream.getvalue()
