"""Controlled raster resolution experiment for a reviewed dark XY curve.

Render the unmodified vector page at several resolutions. Use the same fixed
calibration, approximate visual search corridor and darkness threshold. The
reference curve is used only AFTER pixel detection, for numerical comparison.
No missing raster point is interpolated or replaced with a vector value.
"""
import hashlib
import math
from pathlib import Path
import fitz
import numpy as np
from .axes import convert, invert
from .export import csv_bytes


def trace_dark_columns(gray, x_positions, y_values, guide_values, half_width, threshold=150, grid_fraction=.65):
    """Return a centre pixel or a rejection reason for each reviewed column.

    Long dark horizontal/vertical lines are treated as grid candidates. Within
    the approximate search corridor, accept one contiguous dark run only. A
    run touching a removed horizontal row is rejected to avoid biased centres.
    This is a conservative heuristic, not a general monochrome curve tracker.
    """
    gray=np.asarray(gray)
    y_values=np.asarray(y_values,dtype=float)
    if gray.ndim!=2 or len(y_values)!=gray.shape[0] or not np.isfinite(y_values).all():
        raise ValueError('Invalid grayscale image or y coordinates.')
    if not 0<threshold<256 or not 0<grid_fraction<1 or not math.isfinite(half_width) or half_width<=0:
        raise ValueError('Invalid detection thresholds.')
    if len(x_positions)!=len(guide_values) or not np.isfinite(guide_values).all():
        raise ValueError('Invalid search guide.')
    # STEP 1: threshold dark pixels. Find long grid strokes by occupancy.
    dark=gray<threshold
    grid_rows=dark.mean(axis=1)>grid_fraction
    grid_cols=dark.mean(axis=0)>grid_fraction
    results=[]
    for x,guide in zip(x_positions,guide_values):
        if not 0<=x<gray.shape[1]:
            results.append((None,'outside_image')); continue
        if grid_cols[x]:
            results.append((None,'vertical_grid')); continue
        # STEP 2: search within the visually selected band, NOT around vector
        # reference values. Remove grid rows, then reject disconnected runs.
        ys=np.flatnonzero(dark[:,x]&~grid_rows&(abs(y_values-guide)<=half_width))
        if not len(ys): reason='missing_dark_run'
        elif np.any(np.diff(ys)!=1): reason='multiple_runs'
        elif any(grid_rows[max(0,ys[0]-1):min(len(grid_rows),ys[-1]+2)]): reason='touches_horizontal_grid'
        elif (ys[0]>0 and dark[ys[0]-1,x]) or (ys[-1]+1<len(y_values) and dark[ys[-1]+1,x]): reason='clipped_run'
        else:
            # KEY PIXEL ESTIMATE: mean of the first and last selected pixel
            # centre indices. No smoothing or filling rejected positions.
            results.append((float((ys[0]+ys[-1])/2),'accepted')); continue
        results.append((None,reason))
    return results


def error_metrics(errors):
    """Return count, MAE, RMSE and maximum absolute deviation; blank if empty."""
    e=np.asarray(errors,dtype=float)
    if not np.isfinite(e).all(): raise ValueError('Nonfinite comparison error.')
    if not len(e): return dict(count=0,mae=None,rmse=None,max_abs=None)
    return dict(count=len(e),mae=float(np.mean(abs(e))),rmse=float(np.sqrt(np.mean(e**2))),max_abs=float(max(abs(e))))


def run_resolution_experiment(pdf_bytes, page_number, panel, reference_rows, config, out):
    """Compare one reviewed vector curve with its rasterised representations.

    panel supplies the fixed source calibration and crop. reference_rows must
    contain the ordered x/y values of the same vector curve. The experiment
    accepts only linear axes and distinct test positions in the reference
    domain. Errors are evaluated at actual selected pixel-centre x values.
    """
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if hashlib.sha256(pdf_bytes).hexdigest()!=config['source_sha256'] or page_number!=config['pdf_page']:
        raise ValueError('Experiment configuration is for a different source/page.')
    xc=panel['flow_calibration'];yc=panel['vertical_calibration']
    if any(c.get('scale','linear')!='linear' for c in (xc,yc)): raise ValueError('This benchmark requires linear axes.')
    ref=np.asarray(reference_rows,dtype=float)
    if ref.ndim!=2 or ref.shape[1]!=2 or not np.isfinite(ref).all() or not np.all(np.diff(ref[:,0])>0):
        raise ValueError('Reference must have finite strictly increasing x values.')
    targets=np.linspace(config['x_start'],config['x_end'],config['target_count'])
    if len(targets)<2 or not ref[0,0]<=targets[0]<targets[-1]<=ref[-1,0]: raise ValueError('Targets outside reference domain.')
    guide=np.asarray(config['guide_points'],dtype=float)
    if guide.ndim!=2 or guide.shape[1]!=2 or not np.isfinite(guide).all() or not np.all(np.diff(guide[:,0])>0): raise ValueError('Invalid reviewed guide.')
    if not guide[0,0]<=targets[0] or not guide[-1,0]>=targets[-1]: raise ValueError('Guide must cover target interval.')
    dpis=config['dpi_values']
    if not dpis or len(set(dpis))!=len(dpis) or any(not isinstance(d,int) or not 30<=d<=600 for d in dpis): raise ValueError('Choose distinct integer DPI values 30–600.')
    rows=[]; dimensions={}
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page=doc[page_number-1]
        for dpi in dpis:
            # STEP 3: render the actual chart including original grid and other
            # curves. Do not recolour, redraw or isolate the vector path.
            pix=page.get_pixmap(dpi=dpi,clip=fitz.Rect(panel['bounds_pdf']),colorspace=fitz.csGRAY,alpha=False)
            png=pix.tobytes('png'); (out/f'chart_{dpi}dpi.png').write_bytes(png)
            gray=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
            dimensions[dpi]=(pix.width,pix.height)
            scale=dpi/72.
            # KEY CALIBRATION: pixel centres -> original PDF coordinates ->
            # engineering values. Account for the rendered crop origin.
            columns=np.floor(invert(targets,xc)*scale).astype(int)-pix.x
            actual_x=convert((columns+pix.x+.5)/scale,xc)
            y_values=convert((np.arange(pix.height)+pix.y+.5)/scale,yc)
            predicted=np.interp(actual_x,guide[:,0],guide[:,1])
            detected=trace_dark_columns(gray,columns,y_values,predicted,config['guide_half_width'],config['dark_threshold'],config['grid_fraction'])
            # STEP 4: only now use the vector reference, at the actual pixel
            # centre x. Never extrapolate or fill a rejected raster reading.
            with fitz.open() as overlay_doc:
                op=overlay_doc.new_page(width=pix.width,height=pix.height);op.insert_image(op.rect,stream=png)
                for i,(target,x,ax,(cy,status)) in enumerate(zip(targets,columns,actual_x,detected),1):
                    val=rv=err=None
                    if status=='accepted' and not ref[0,0]<=ax<=ref[-1,0]: status='outside_reference';cy=None
                    if status=='accepted':
                        val=float(convert((cy+pix.y+.5)/scale,yc));rv=float(np.interp(ax,ref[:,0],ref[:,1]));err=val-rv
                        op.draw_circle((float(x)+.5,cy+.5),max(1.3,dpi/150),color=(.05,.65,.12),width=.7)
                    rows.append(dict(dpi=dpi,target_id=i,target_x=float(target),actual_x=float(ax),pixel_x=int(x),pixel_y=cy,
                                     raster_y=val,reference_y=rv,signed_error=err,status=status))
                (out/f'overlay_{dpi}dpi.png').write_bytes(op.get_pixmap(alpha=False).tobytes('png'))
    # STEP 5: coverage uses ALL requested positions. Fair cross-resolution
    # error comparison uses only target IDs accepted at every resolution.
    common=set.intersection(*[{r['target_id'] for r in rows if r['dpi']==d and r['status']=='accepted'} for d in dpis])
    summary=[]
    for dpi in dpis:
        accepted=[r for r in rows if r['dpi']==dpi and r['status']=='accepted']
        all_m=error_metrics([r['signed_error'] for r in accepted]);shared=error_metrics([r['signed_error'] for r in accepted if r['target_id'] in common])
        summary.append(dict(dpi=dpi,width_px=dimensions[dpi][0],height_px=dimensions[dpi][1],requested=len(targets),accepted=len(accepted),coverage_pct=100*len(accepted)/len(targets),
                            **{'all_'+k:v for k,v in all_m.items()},**{'common_'+k:v for k,v in shared.items()}))
    for r in rows:r['common_accepted_target']=r['target_id'] in common
    (out/'comparison_points.csv').write_bytes(csv_bytes(rows));(out/'resolution_summary.csv').write_bytes(csv_bytes(summary))
    return summary,rows
