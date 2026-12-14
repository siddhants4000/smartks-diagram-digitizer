"""Reviewed raster curve families at explicitly labelled horizontal positions.

Some charts put unequal numeric values at equally spaced category positions.
Never fit a global x scale or invent values between categories. Reuse the
native image preparation and the shared continuous y-axis calibration.
"""
import math
import json
import fitz
import numpy as np
from .axes import fit_axis, convert, invert
from .raster_calibration import native_chart


def colour_column(rgb, x, y0, y1, reference, tolerance):
    """Return (centre y, pixel count) at a reviewed x column, or None.

    Compare RGB values in floating point to avoid unsigned overflow. Reject
    separate matching runs: they could correspond to different curves.
    """
    ref = np.asarray(reference, dtype=float)
    if ref.shape != (3,) or not np.isfinite(ref).all() or np.any((ref < 0) | (ref > 255)):
        raise ValueError('Invalid reference RGB.')
    if not math.isfinite(tolerance) or not 0 < tolerance <= 100:
        raise ValueError('Invalid colour tolerance.')
    # KEY PIXEL EXTRACTION: select pixels of this colour at the exact tick.
    selected = np.flatnonzero(np.linalg.norm(rgb[y0:y1+1, x].astype(float)-ref, axis=1) <= tolerance)
    if not len(selected):
        return None
    if np.any(np.diff(selected) != 1):
        raise ValueError(f'Ambiguous colour runs at x={x}.')
    # Centre of the matching vertical run, not a new manufacturer measurement.
    return float(y0+(selected[0]+selected[-1])/2), len(selected)


def extract_discrete(pdf_bytes, filename, config):
    """Read one source image using reviewed tick positions and curve coverage.

    Return numerical rows, per-curve summary, metadata and a native-size
    overlay. Missing expected data or unexpected curve coverage stops export.
    No interpolation along the x axis or outside visible curve endpoints.
    """
    png, meta = native_chart(pdf_bytes, config['pdf_page'], config['image_id'])
    for key in ('source_sha256','pdf_page','image_id','width_px','height_px'):
        if meta[key] != config[key]:
            raise ValueError(f'Source identity mismatch: {key}')
    rect = fitz.Rect(config['bounds_px'])
    if rect.is_empty or rect.is_infinite or not rect in fitz.Rect(0,0,meta['width_px']-1,meta['height_px']-1):
        raise ValueError('Invalid plot bounds.')
    # STEP 1: x positions are explicit reviewed labels, not a fitted scale.
    ticks = config['x']['label_positions']
    positions = [p for p,v in ticks]; values = [v for p,v in ticks]
    if len(ticks)<3 or any(type(p) is not int or not rect.x0<=p<=rect.x1 for p in positions) or not np.isfinite(values).all() or not np.all(np.diff(positions)>0) or not np.all(np.diff(values)>0):
        raise ValueError('Provide ordered distinct labelled x positions.')
    # STEP 2: fit the continuous y axis; withheld ticks independently check
    # the calibration, but do not establish curve measurement accuracy.
    y = config['y']; pairs=y['fit_ticks']; checks=y['check_ticks']
    if not checks or set(p for p,v in pairs)&set(p for p,v in checks):
        raise ValueError('Provide distinct withheld y ticks.')
    if any(not math.isfinite(p) or not math.isfinite(v) or not rect.y0<=p<=rect.y1 for p,v in pairs+checks):
        raise ValueError('Invalid y tick.')
    yc=fit_axis(pairs,'y',y['scale'],min_ticks=3)
    verification=[]
    for p,v in checks:
        estimate=float(convert(p,yc)); error=abs(float(invert(v,yc))-p)
        verification.append(dict(pixel=p,printed_value=v,calibrated_value=estimate,pixel_error=error,result='PASS' if error<=1.5 else 'REVIEW'))
    if any(r['result']!='PASS' for r in verification):
        raise ValueError('Y calibration needs review.')
    units=config['units']
    for axis in ('x','y'):
        u=units[axis]
        if not config[axis]['source_label'].strip() or u['source_unit']!=config[axis]['unit'] or not u['output_unit'].strip() or not math.isfinite(u['factor']) or u['factor']<=0:
            raise ValueError('Invalid reviewed label/unit conversion.')
    specs=config['curves']
    if not specs or len({s['label'] for s in specs})!=len(specs) or any(not s['label'].strip() for s in specs):
        raise ValueError('Provide unique reviewed curve labels.')
    for i,s in enumerate(specs):
        for t in specs[:i]:
            if np.linalg.norm(np.asarray(s['rgb'],float)-np.asarray(t['rgb'],float))<=s['tolerance']+t['tolerance']:
                raise ValueError('Overlapping RGB thresholds.')
    pix=fitz.Pixmap(png); rgb=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3)
    rows=[]; summary=[]
    # STEP 3: inspect every labelled column, including those outside each
    # reviewed curve's span. No arbitrary flow grid and no gap filling.
    for spec in specs:
        expected=spec['expected_x_values']
        if not expected or len(set(expected))!=len(expected) or not set(expected)<=set(values):
            raise ValueError('Invalid reviewed curve coverage.')
        selected=[]
        for px,flow in ticks:
            hit=colour_column(rgb,px,math.ceil(rect.y0),math.floor(rect.y1),spec['rgb'],spec['tolerance'])
            if (hit is not None)!=(flow in expected):
                raise ValueError(f"Unexpected colour coverage for {spec['label']} at {flow}; review the source.")
            if hit is None:
                continue
            py,count=hit
            # KEY NUMERICAL DATA: x is the printed category value; y comes
            # from the centre pixel and shared axis conversion. Keep both
            # printed and SI values. A one-pixel match deserves extra review.
            capacity=float(convert(py,yc))
            selected.append(dict(source_filename=filename,source_sha256=meta['source_sha256'],pdf_page=meta['pdf_page'],image_id=meta['image_id'],image_xref=meta['xref'],
                curve_label=spec['label'],curve_parameters_json=json.dumps(spec.get('parameters',{}),ensure_ascii=False),
                source_context_json=json.dumps(config.get('source_context',{}),ensure_ascii=False),
                point_id=len(selected)+1,pixel_x=px,pixel_y=py,matching_pixels=count,
                x_source_label=config['x']['source_label'],y_source_label=y['source_label'],
                x_source_unit=units['x']['source_unit'],y_source_unit=units['y']['source_unit'],
                x_source_value=flow,y_source_value=capacity,x_output_unit=units['x']['output_unit'],y_output_unit=units['y']['output_unit'],
                x_value=flow*units['x']['factor'],y_value=capacity*units['y']['factor'],
                review_status='low_colour_support_review' if count<2 else 'preliminary_review',
                data_origin='estimated at printed x-axis label; no x interpolation'))
        rows.extend(selected)
        summary.append(dict(curve_label=spec['label'],labelled_points=len(selected),low_colour_support=sum(r['matching_pixels']<2 for r in selected)))
    # STEP 4: draw every extracted position on the original native image.
    # Orange marks identify low colour support, not an engineering error bound.
    with fitz.open() as doc:
        page=doc.new_page(width=pix.width,height=pix.height);page.insert_image(page.rect,stream=png)
        for row in rows:
            page.draw_circle((row['pixel_x'],row['pixel_y']),2.7,color=(.95,.5,.05) if row['matching_pixels']<2 else (.05,.65,.15),width=.85)
        overlay=page.get_pixmap(alpha=False).tobytes('png')
    report=dict(source=meta,source_filename=filename,configuration=config,y_calibration=yc,y_checks=verification,
                x_method='reviewed labelled positions only; no interpolation',row_count=len(rows),
                status='preliminary; independent review pending',
                limitations=['Unequal numerical spacing between plotted horizontal labels. No continuous x-axis mapping assumed.',
                             'Tick and legend associations are manually configured for this image.',
                             'Single-column centre estimates may be affected by stroke overlap and antialiasing. Low support is flagged.',
                             'Calibration residual is not curve extraction uncertainty. No intermediate operating points inferred.'])
    return dict(points=rows,summary=summary,metadata=report,overlay=overlay)
