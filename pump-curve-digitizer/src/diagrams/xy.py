"""Reviewed XY curve workflow: works on selected vector paths, not component names.

The user confirms which panel, printed labels, tick pairs and curve paths belong
 together. Automatic Etanorm recognition remains a separate component adapter.
"""
import hashlib
import io
import json
import zipfile
import fitz
import numpy as np
from .pdf import checked_page, preview_png
from .grid import find_grid_panels, match_ticks
from .geometry import polyline_vertices, curve_candidates, draw_markers
from .axes import fit_axis, convert, invert
from .sampling import sample_plot, validate_count
from .export import csv_bytes


def inspect_xy(pdf_bytes,page_number):
    """Return source text, preview and proposed rectangular grid/tick positions.

    Tick suggestions use the shared geometric heuristic and are NOT confirmed
    calibration. A page with no recognised grid can be reviewed manually.
    """
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page=checked_page(doc,page_number)
        drawings=page.get_drawings(); words=page.get_text('words')
        panels=[]
        for rect,xs,ys in find_grid_panels(drawings):
            panels.append(dict(bounds=list(rect),x_ticks=match_ticks(words,rect,xs,'x'),
                               y_ticks=match_ticks(words,rect,ys,'y')))
        return dict(text=page.get_text(),preview=preview_png(page),bounds=list(page.rect),panels=panels)


def list_paths(pdf_bytes,page_number,bounds,min_segments=2):
    """Return a candidate inventory and numbered overlay for user selection.

    Bounds and minimum segments filter candidates only; a curve number is a
    PDF path identifier, not a manufacturer curve label.
    """
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page=checked_page(doc,page_number)
        rect=fitz.Rect(bounds)
        if rect.is_empty or rect.is_infinite or not rect in page.rect:
            raise ValueError('Choose valid chart bounds inside the PDF page.')
        paths=list(curve_candidates(page.get_drawings(),rect,min_segments,0.0))
        rows=[]
        for index,pts in paths:
            rows.append(dict(path_index=index,vertices=len(pts),start_x=pts[0].x,start_y=pts[0].y,
                             end_x=pts[-1].x,end_y=pts[-1].y))
            # Annotate endpoints for review; annotation is on a temporary copy.
            page.draw_circle(pts[-1],2,color=(.1,.3,.9),width=.9,overlay=True)
            page.insert_text(pts[-1]+fitz.Point(3,-3),str(index),fontsize=7,color=(.1,.3,.9))
        page.draw_rect(rect,color=(.1,.5,.6),width=.8)
        return rows,preview_png(page)


def extract_xy(pdf_bytes,page_number,filename,bounds,path_indices,x_ticks,y_ticks,
               x_label,y_label,x_scale='linear',y_scale='linear',sample_count=100,marker_count=20):
    """Digitise user-reviewed XY paths and return raw, sampled and evidence data.

    Source labels are selected by the caller and checked against PDF text;
    no engineering formula or component-specific assumptions are applied.
    Both axes must use conventional increasing directions. Output samples
    are uniformly spaced in plotted x, including both source endpoints.
    """
    validate_count(sample_count)
    if not 2<=marker_count<=200: raise ValueError('Choose 2–200 markers.')
    if not path_indices or len(set(path_indices))!=len(path_indices):
        raise ValueError('Select distinct curve path IDs.')
    # Calibration is explicitly user-reviewed, with a two-tick minimum.
    xc=fit_axis(x_ticks,'x',x_scale,min_ticks=2); yc=fit_axis(y_ticks,'y',y_scale,min_ticks=2)
    raw=[]; sampled=[]; summaries=[]
    digest=hashlib.sha256(pdf_bytes).hexdigest()
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page=checked_page(doc,page_number); text=page.get_text()
        normal=lambda x:' '.join(x.split())
        if not x_label.strip() or not y_label.strip() or any(normal(label) not in normal(text) for label in (x_label,y_label)):
            raise ValueError('Choose non-empty source labels present in selectable PDF text.')
        rect=fitz.Rect(bounds)
        if rect.is_empty or rect.is_infinite or not rect in page.rect: raise ValueError('Invalid panel bounds.')
        if any(not rect.x0-1<=p<=rect.x1+1 for p,_ in x_ticks) or any(not rect.y0-1<=p<=rect.y1+1 for p,_ in y_ticks):
            raise ValueError('Tick coordinate lies outside selected panel.')
        drawings=page.get_drawings()
        for index in path_indices:
            if not isinstance(index,int) or not 0<=index<len(drawings): raise ValueError('Invalid path ID.')
            if not drawings[index]['rect'] in fitz.Rect(rect.x0-1,rect.y0-1,rect.x1+1,rect.y1+1):
                raise ValueError('Selected curve is outside the reviewed panel.')
            pts=polyline_vertices(drawings[index]); xy=np.array([tuple(p) for p in pts],dtype=float)
            if not np.all(np.diff(xy[:,0])>0): raise ValueError('Only strictly increasing-x paths are supported.')
            # KEY DATA GENERATION: transform each original vector vertex.
            x,y=convert(xy[:,0],xc),convert(xy[:,1],yc)
            sx,sy,px,py=sample_plot(xy,xc,yc,sample_count)
            if not all(np.isfinite(a).all() for a in (x,y,sx,sy)):
                raise ValueError('Non-finite values after calibration.')
            base=dict(source_filename=filename,source_sha256=digest,pdf_page=page_number,
                      drawing_index=index,x_source_label=x_label,y_source_label=y_label,
                      x_scale=x_scale,y_scale=y_scale)
            # Raw and sampled data remain distinct, with coordinates and provenance.
            for rows,xx,yy,xxp,yyp,origin in ((raw,x,y,xy[:,0],xy[:,1],'PDF vector vertex'),
                    (sampled,sx,sy,px,py,'interpolated in plotted coordinate space')):
                for i,(a,b,c,d) in enumerate(zip(xx,yy,xxp,yyp),1):
                    rows.append(dict(base,point_id=i,x_value=float(a),y_value=float(b),
                                     pdf_x=float(c),pdf_y=float(d),data_origin=origin))
            summaries.append(dict(drawing_index=index,raw_points=len(x),sampled_points=len(sx)))
            # Reconstruct from extracted engineering values for the overlay.
            back=[fitz.Point(a,b) for a,b in zip(invert(x,xc),invert(y,yc))]
            draw_markers(page,back,marker_count,(.85,.15,.12))
        page.draw_rect(rect,color=(.1,.5,.6),width=.8)
        overlay=preview_png(page)
    metadata=dict(source_filename=filename,source_sha256=digest,pdf_page=page_number,
                  diagram_structure='single-valued XY curve(s)',bounds_pdf=list(rect),x_source_label=x_label,y_source_label=y_label,
                  x_calibration=xc,y_calibration=yc,sampling='uniform in plotted x; no curve extrapolation',
                  sample_count=sample_count,marker_count=marker_count,curve_paths=list(path_indices),
                  status='user-selected calibration and curves; independent validation pending',
                  warnings=['Source labels are user-selected from extracted text, not automatic axis associations.',
                            'Two ticks cannot independently confirm the selected scale; review extra ticks.',
                            'Overlay checks geometry, not correctness of selected labels/tick values. Units remain as printed.'])
    return dict(raw=raw,sampled=sampled,summary=summaries,metadata=metadata,overlay=overlay)


def export_xy_zip(result):
    """Package the reviewed diagram data, source assumptions and overlay."""
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name in ('raw','sampled','summary'):
            z.writestr(name+'.csv',csv_bytes(result[name]))
        z.writestr('metadata.json',json.dumps(result['metadata'],ensure_ascii=False,indent=2))
        z.writestr('overlay.png',result['overlay'])
    return buffer.getvalue()
