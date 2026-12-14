"""Generic reviewed extraction of solid, distinguishable RGB curves.

Curve names, colours, thresholds and unit factors are supplied by configuration.
No OCR, smoothing, gap filling, or automatic legend recognition is performed.
"""
import math
import fitz
import numpy as np
from .axes import convert, invert
from .sampling import sample_plot, validate_count
from .raster_calibration import native_chart, calibrate_raster


def trace_colour(rgb, bounds, reference_rgb, tolerance):
    """Return one (pixel x, centre y, matching width) per occupied column.

    The reviewed plot rectangle excludes the legend and title. Each occupied
    column must have exactly one contiguous matching run; gaps are refused.
    """
    ref = np.asarray(reference_rgb, dtype=float)
    if ref.shape != (3,) or not np.isfinite(ref).all() or np.any((ref<0)|(ref>255)):
        raise ValueError('Provide three RGB values in 0–255.')
    if not math.isfinite(tolerance) or not 0<tolerance<=100:
        raise ValueError('Choose a positive RGB distance tolerance up to 100.')
    x0,y0,x1,y1 = bounds
    if rgb.ndim!=3 or rgb.shape[2]!=3 or not (0<=x0<x1<rgb.shape[1] and 0<=y0<y1<rgb.shape[0]):
        raise ValueError('Invalid RGB image or pixel region.')
    # KEY PIXEL DETECTION: compare plot pixels to the chosen reference RGB.
    # A float array avoids overflow when subtracting or squaring colours.
    region = rgb[y0:y1+1,x0:x1+1].astype(float)
    mask = np.sum((region-ref)**2,axis=2) <= tolerance**2
    occupied = np.flatnonzero(mask.any(axis=0))
    if len(occupied)<2 or np.any(np.diff(occupied)!=1):
        raise ValueError('Missing or discontinuous colour trace; no gap filling.')
    points=[]
    for x in occupied:
        ys=np.flatnonzero(mask[:,x])
        if np.any(np.diff(ys)!=1):
            raise ValueError(f'Multiple colour runs in pixel column {x+x0}; review region.')
        # KEY CENTRELINE: average first/last selected pixel centres. This is
        # a graphical estimate of the line centre, not a published data point.
        points.append((x+x0,y0+(ys[0]+ys[-1])/2,len(ys)))
    return np.asarray(points,dtype=float)


def extract_raster_curves(pdf_bytes, filename, calibration_config, curve_config, sample_count=100, marker_count=20):
    """Return native column estimates, sampled rows, summaries and overlay.

    Recreate calibration from the exact PDF; unit conversions are explicitly
    reviewed positive multiplicative factors, not inferred from arbitrary text.
    """
    validate_count(sample_count)
    if not isinstance(marker_count,int) or not 2<=marker_count<=200:
        raise ValueError('Choose 2–200 preview markers.')
    for k in ('source_sha256','pdf_page','image_id'):
        if curve_config[k]!=calibration_config[k]:
            raise ValueError(f'Curve configuration does not match calibration: {k}')
    # STEP 1: reproduce the original native image and checked calibration.
    png,meta=native_chart(pdf_bytes,calibration_config['pdf_page'],calibration_config['image_id'])
    report,_=calibrate_raster(png,meta,dict(calibration_config,source_filename=filename))
    if report['checks_passed']!=report['checks_total']:
        raise ValueError('Calibration needs review; extraction refused.')
    axes=report['axes']; xc=axes['x']['calibration']; yc=axes['y']['calibration']
    units=curve_config['units']
    for axis in ('x','y'):
        u=units[axis]
        if u['source_unit']!=axes[axis]['unit'] or not u['output_unit'].strip() or not math.isfinite(u['factor']) or u['factor']<=0:
            raise ValueError('Invalid reviewed unit mapping.')
    xf=units['x']['factor']; yf=units['y']['factor']
    # STEP 2: restrict colour detection to the reviewed plot, excluding legend.
    plot=report['bounds_px']; bounds=curve_config.get('region_px',plot)
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds) or not fitz.Rect(bounds) in fitz.Rect(plot):
        raise ValueError('Curve region must be inside calibrated plot.')
    bounds=(math.ceil(bounds[0]),math.ceil(bounds[1]),math.floor(bounds[2]),math.floor(bounds[3]))
    pix=fitz.Pixmap(png); rgb=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3)
    specs=curve_config['curves']
    if not specs or any(not s['label'].strip() for s in specs) or len({s['label'] for s in specs})!=len(specs):
        raise ValueError('Provide distinct reviewed curve labels.')
    # Reject overlapping RGB selection spheres before extracting either curve.
    for i,s in enumerate(specs):
        for t in specs[:i]:
            if np.linalg.norm(np.asarray(s['rgb'],float)-np.asarray(t['rgb'],float))<=s['tolerance']+t['tolerance']:
                raise ValueError('Colour selection ranges overlap.')
    raw=[]; sampled=[]; summary=[]; traces=[]
    for spec in specs:
        pts=trace_colour(rgb,bounds,spec['rgb'],spec['tolerance'])
        # STEP 3: apply the shared axis conversion to centreline positions.
        x=convert(pts[:,0],xc); y=convert(pts[:,1],yc)
        # STEP 4: sample in plotted coordinates, never beyond observed ends.
        sx,sy,px,py=sample_plot(pts[:,:2],xc,yc,sample_count)
        if not all(np.isfinite(v).all() for v in (x,y,sx,sy)):
            raise ValueError('Non-finite calibrated values.')
        base=dict(source_filename=filename,source_sha256=meta['source_sha256'],pdf_page=meta['pdf_page'],
                  image_id=meta['image_id'],image_xref=meta['xref'],curve_label=spec['label'],
                  x_source_label=axes['x']['source_label'],y_source_label=axes['y']['source_label'],
                  x_source_unit=axes['x']['unit'],y_source_unit=axes['y']['unit'],
                  x_output_unit=units['x']['output_unit'],y_output_unit=units['y']['output_unit'])
        for rows,xx,yy,ix,iy,widths,origin in (
            (raw,x,y,pts[:,0],pts[:,1],pts[:,2],'pixel column centre estimate'),
            (sampled,sx,sy,px,py,[None]*len(sx),'interpolated pixel centreline')):
            for i,(a,b,c,d,w) in enumerate(zip(xx,yy,ix,iy,widths),1):
                # KEY UNIT CONVERSION: retain printed values for traceability,
                # multiply by reviewed SI factors for engineering output.
                rows.append(dict(base,point_id=i,pixel_x=float(c),pixel_y=float(d),
                                 matching_pixels_in_column=None if w is None else int(w),
                                 x_source_value=float(a),y_source_value=float(b),
                                 x_value=float(a*xf),y_value=float(b*yf),data_origin=origin))
        summary.append(dict(curve_label=spec['label'],raw_columns=len(x),sampled_points=len(sx),
                            x_source_start=float(x[0]),x_source_end=float(x[-1]),
                            y_source_start=float(y[0]),y_source_end=float(y[-1]),
                            max_matching_pixels_in_column=int(max(pts[:,2]))))
        traces.append((x,y))
    # STEP 5: reproject selected raw values to native pixels for visual review.
    with fitz.open() as doc:
        page=doc.new_page(width=meta['width_px'],height=meta['height_px']);page.insert_image(page.rect,stream=png)
        for x,y in traces:
            indices=np.linspace(0,len(x)-1,min(marker_count,len(x)),dtype=int)
            for px,py in zip(invert(x[indices],xc),invert(y[indices],yc)):
                page.draw_circle((float(px),float(py)),4,color=(.03,.55,.12),width=1.2)
        overlay=page.get_pixmap(alpha=False).tobytes('png')
    metadata=dict(calibration=report,curve_config=curve_config,sampling_count=sample_count,marker_count=marker_count,
                  status='preliminary reviewed colour extraction; independent curve validation pending',
                  notes=['RGB thresholds and curve labels are manually reviewed.',
                         'Raw rows are pixel-column centre estimates, not vector vertices or published measurements.',
                         'Matching column width is a diagnostic, not a quantified uncertainty.',
                         'No gap filling or extrapolation; same-colour overlaps may be ambiguous even with one run.',
                         'Unit factors are supplied by reviewed configuration.'])
    return dict(raw=raw,sampled=sampled,summary=summary,metadata=metadata,overlay=overlay)
