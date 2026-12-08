# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Estimate the printed Qmin boundary and align pump characteristics.

Inputs: exact uploaded PDF, selected page and current numerical extraction.
Outputs: per-impeller Qmin estimates, common-flow operating-point rows and
an annotated PDF preview. These are plotted characteristics, NOT approved
operating limits. No Qmax, missing NPSH or motor power is inferred.
"""
import hashlib
import math
import io
import json
import zipfile
import fitz
import numpy as np
from .pump_numerical_extractor import G, csv_bytes


# Inputs: numerical extraction result, characteristic kind, impeller diameter and value column.
# Outputs: increasing flow array, engineering-value array and original source rows; None means
# no curve was found.
def _curve(data, kind, diameter, field):
    """Read original calibrated values (not the lower-resolution sampled table)."""
    # Use only the original calibrated rows for that diameter. Missing NPSH is represented as
    # None, never a fabricated zero.
    rows = [r for r in data['raw'][kind] if r['impeller_diameter_mm'] == diameter]
    if not rows:
        return None
    q = np.array([r['flow_m3_h'] for r in rows], dtype=float)
    v = np.array([r[field] for r in rows], dtype=float)
    if not np.all(np.isfinite(q)) or not np.all(np.isfinite(v)) or not np.all(np.diff(q)>0):
        raise ValueError('Invalid raw curve; cannot align operating points.')
    return q, v, rows


# Inputs: PyMuPDF page and detected head-panel rectangle. Output: unique Qmin drawing index,
# upper/lower endpoints and stroke width; errors if no unique boundary is supported.
def _find_boundary(page, bounds):
    """Locate a single slanted/vertical line beside the printed Qmin label.

    Grid lines, short ticks and curve paths are excluded using geometry.
    The thresholds describe the supported KSB layout, not fixed coordinates.
    If two candidates qualify, stop rather than pick an arbitrary line.
    """
    # Read the actual Qmin word and its bounding box inside the head graph, not a fixed
    # coordinate from the pilot.
    labels = [fitz.Rect(w[:4]) for w in page.get_text('words')
              if w[4].lower() == 'qmin' and fitz.Rect(w[:4]) in bounds]
    if len(labels)!=1:
        raise ValueError('Expected one printed Qmin label inside the head graph.')
    label = labels[0]
    candidates = []
    # Inspect vector drawing objects. Only a single straight line within the detected head-panel
    # bounds can be a candidate here.
    for i, drawing in enumerate(page.get_drawings()):
        items = drawing['items']
        r = drawing['rect']
        if len(items)!=1 or items[0][0]!='l' or not r in fitz.Rect(bounds.x0-1,bounds.y0-1,bounds.x1+1,bounds.y1+1):
            continue
        # Qmin is a narrow, tall line on the left side of the head panel.
        # The candidate must be tall, narrow and near the left side of the graph; these
        # thresholds are heuristics for the supported layout.
        if r.height < .20*bounds.height or r.width > .25*bounds.width or r.x1 > bounds.x0+.45*bounds.width:
            continue
        # Sort endpoints by PDF y (upper to lower). Require the expected direction of the
        # printed boundary and its label near the top endpoint.
        a,b = sorted(items[0][1:],key=lambda p:p.y)
        if a.x < b.x-.1:
            continue
        # The printed label sits beside the upper endpoint of the boundary.
        if not (-4 <= label.x0-a.x <= 15 and abs(label.y1-a.y)<=5):
            continue
        # Reject full-height grid lines and require exactly one candidate rather than selecting
        # a line arbitrarily.
        # Exclude a full-height vertical grid line, even if a label is nearby.
        if r.height >= .98*bounds.height:
            continue
        candidates.append((i,a,b,float(drawing.get('width') or 0)))
    if len(candidates)!=1:
        raise ValueError(f'Expected one Qmin boundary candidate; found {len(candidates)}.')
    return candidates[0]


# Inputs: raw head rows with PDF x/y positions and two Qmin line endpoints. Output: unique
# intersection (PDF x, PDF y), before axis calibration.
def _intersect(rows,a,b):
    """Intersect a head polyline with the Qmin line in PDF coordinates.

    Each segment is linear. The sign of x - boundary_x(y) changes at an
    intersection. A tiny endpoint allowance (0.1 PDF point) handles rounding
    of the separately drawn lines, not extrapolation of pump characteristics.
    """
    # Convert raw head points to an array. The next equation evaluates how far each head vertex
    # lies horizontally from the boundary at the same PDF y coordinate.
    xy = np.array([(r['pdf_x'],r['pdf_y']) for r in rows], dtype=float)
    # KEY INTERSECTION EQUATION: boundary x(y) = a.x + (y-a.y)*(b.x-a.x)/(b.y-a.y). The signed
    # difference changes sign when a head segment crosses the line.
    diff = xy[:,0] - (a.x+(xy[:,1]-a.y)*(b.x-a.x)/(b.y-a.y))
    hits=[]
    # Search adjacent head vertices for a crossing; solve the crossing fraction t within that
    # straight-line segment.
    for i in range(len(diff)-1):
        if diff[i]==diff[i+1] or diff[i]*diff[i+1]>0:
            continue
        t = float(-diff[i]/(diff[i+1]-diff[i]))
        # Interpolate both x and y at the crossing and retain it only within the drawn
        # boundary's extent (tiny rounding allowance). Suppress duplicate hits at shared
        # vertices.
        x,y = xy[i]+t*(xy[i+1]-xy[i])
        if a.y-.1 <= y <= b.y+.1 and not any(math.hypot(x-u,y-v)<1e-6 for u,v in hits):
            hits.append((float(x),float(y)))
    # Exactly one intersection is required. A missing or multiple crossing means manual review
    # is needed.
    if len(hits)!=1:
        raise ValueError(f'Expected one intersection with head curve; found {len(hits)}.')
    return hits[0]


# Inputs: exact PDF bytes, selected page, current numerical result and requested common-flow
# count. Outputs: Qmin estimates, aligned operating-point rows, JSON report and overlay PNG.
def build_operating_points(pdf_bytes, page_number, data, points_per_impeller=100):
    """Use a common flow grid within the overlap of head and power curves.

    STEP 1: Validate the current extraction's identity.
    STEP 2: Find Qmin using PDF geometry and intersect each original head path.
    STEP 3: Sample aligned H/P at the same flow; use NPSH only where published.
    STEP 4: Classify points relative to Qmin, not the full operating envelope.
    STEP 5: Return the tables, traceability, and visual evidence.
    """
    # Validate sample count and match PDF fingerprint/page against the numerical result before
    # using coordinates.
    if not isinstance(points_per_impeller,int) or not 2<=points_per_impeller<=1000:
        raise ValueError('Choose 2–1000 common-flow points per impeller.')
    meta=data['metadata']
    if hashlib.sha256(pdf_bytes).hexdigest()!=meta['source_sha256'] or page_number!=meta['pdf_page']:
        raise ValueError('PDF/page does not match current numerical extraction.')
    # Reuse automatically detected head/flow calibration and actual source metadata. Do not
    # calculate with a different page's axis scale.
    panel=next(p for p in meta['panels'] if p['characteristic']=='head')
    flow=panel['flow_calibration']; head=panel['vertical_calibration']
    common={k:meta[k] for k in ('source_filename','source_sha256','pdf_page','series','pump_model','speed_rpm','figure','edition')}
    density=meta['assumed_density_kg_m3']
    diameters=sorted({r['impeller_diameter_mm'] for r in data['raw']['head']},reverse=True)
    limits=[]; aligned=[]
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page=doc[page_number-1]
        # Find the Qmin line using current page geometry; the next lines set a one-PDF-point
        # review band converted to m³/h, not a verified uncertainty.
        index,a,b,width=_find_boundary(page,fitz.Rect(panel['bounds_pdf']))
        # Use one PDF point horizontally as a review band around the boundary.
        # This is a configurable-policy proxy, NOT a measured uncertainty.
        band=abs(flow['slope'])
        # For each head diameter, retrieve its matching head/power raw curves and intersect the
        # head geometry with the Qmin line.
        for diameter in diameters:
            hq,hv,hrows=_curve(data,'head',diameter,'head_m')
            pq,pv,prows=_curve(data,'power',diameter,'pump_power_kW')
            x,y=_intersect(hrows,a,b)
            # These two equations generate Qmin and head at the intersection.
            # KEY QMIN DATA: convert the geometric intersection's x to Qmin in m³/h and y to
            # head in metres. The limit is a graphical estimate, not a universal operating
            # envelope.
            qmin=float(flow['slope']*x+flow['intercept'])
            hmin=float(head['slope']*y+head['intercept'])
            if not max(0.,hq[0])<=qmin<=hq[-1]:
                raise ValueError('Qmin intersection outside the plotted head curve.')
            # Create one limit record per diameter with original coordinates, detected indices
            # and review-band metadata.
            limits.append(dict(common,impeller_diameter_mm=diameter,qmin_estimate_m3_h=qmin,
                head_at_qmin_m=hmin,review_band_m3_h=band,pdf_x=x,pdf_y=y,
                qmin_drawing_index=index,head_drawing_index=hrows[0]['drawing_index'],
                source_label='Qmin',status='estimated from printed geometry; independent review pending'))
            # A circle marks the intersection; the line is added after detection.
            page.draw_circle(fitz.Point(x,y),2.5,color=(.1,.65,.15),width=1,overlay=True)
            # Find overlap of the plotted non-negative head and power flow ranges; unlike the
            # old consolidation script, preserve low-flow points for classification.
            lo=max(0.,hq[0],pq[0]); hi=min(hq[-1],pq[-1])
            if hi<=lo:
                raise ValueError('No common head/power flow interval.')
            # Same Q for both characteristics; interpolate ONLY within overlap.
            # KEY OPERATING GRID: generate the requested number of equally spaced Q values and
            # interpolate H and P on this same flow grid, without extrapolation.
            qgrid=np.linspace(lo,hi,points_per_impeller)
            hvals=np.interp(qgrid,hq,hv); pvals=np.interp(qgrid,pq,pv)
            # Try to retrieve an NPSH curve for this exact impeller. At each flow, fill NPSH
            # only inside its actual published range; otherwise keep None with an explanation.
            ncurve=_curve(data,'npsh',diameter,'npsh_required_m')
            for j,(q,h,p) in enumerate(zip(qgrid,hvals,pvals),1):
                q,h,p=map(float,(q,h,p))
                n=None
                nstatus='no separately labelled curve for diameter'
                if ncurve is not None:
                    nq,nv,_=ncurve
                    if nq[0]<=q<=nq[-1]:
                        n=float(np.interp(q,nq,nv)); nstatus='interpolated within published plotted domain'
                    else:
                        nstatus='outside published NPSH flow domain'
                # Calculate efficiency only if density was supplied, using the interpolated H/P
                # and standard gravity. Nonphysical results stop the calculation.
                eta=None
                if density is not None:
                    if p<=0 or h<0:
                        raise ValueError('Invalid power or head for efficiency calculation.')
                    # KEY EFFICIENCY: rho*g*(Q/3600)*H gives watts; divide by P*1000 watts and
                    # multiply by 100 for percent. This is a calculated value.
                    eta=100*density*G*(q/3600)*h/(p*1000)
                    if not 0<=eta<=100 or not math.isfinite(eta):
                        raise ValueError('Nonphysical efficiency; review source conditions.')
                # CLASSIFICATION: near Qmin if within the review band; otherwise below or above
                # the estimated minimum flow. This does not establish Qmax or safe operation.
                status='qmin_boundary_review' if abs(q-qmin)<=band else ('below_qmin' if q<qmin else 'above_qmin')
                # ALIGNED DATA ROW: store Q, H, P, available NPSH, calculated efficiency, Qmin
                # estimate, statuses and original curve indices at the same flow.
                aligned.append(dict(common,impeller_diameter_mm=diameter,point_id=j,
                    flow_m3_h=q,head_m=h,pump_power_kW=p,npsh_required_m=n,
                    calculated_efficiency_pct=eta,density_kg_m3=density,
                    qmin_estimate_m3_h=qmin,review_band_m3_h=band,qmin_status=status,
                    npsh_status=nstatus,head_drawing_index=hrows[0]['drawing_index'],
                    power_drawing_index=prows[0]['drawing_index'],
                    npsh_drawing_index=ncurve[2][0]['drawing_index'] if ncurve else None,
                    data_origin='H/P/NPSH interpolated within raw plotted domains; efficiency calculated',
                    verification_status='preliminary; not an approved operating range'))
        # Render the detected boundary line and marked intersections in green on the original
        # page in memory. No changes to the source PDF file are saved.
        page.draw_line(a,b,color=(.1,.65,.15),width=1.25,overlay=True)
        png=page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False).tobytes('png')
    # REPORT: count actual aligned rows, each Qmin category and missing NPSH records; preserve
    # assumptions, boundary geometry and limitations.
    report=dict(common,points_per_impeller=points_per_impeller,impeller_count=len(diameters),
        operating_rows=len(aligned),qmin_drawing_index=index,qmin_line_pdf=[list(a),list(b)],
        qmin_stroke_width_pdf_pt=width,review_band_pdf_pt=1.,review_band_m3_h=band,
        below_qmin=sum(r['qmin_status']=='below_qmin' for r in aligned),
        qmin_boundary_review=sum(r['qmin_status']=='qmin_boundary_review' for r in aligned),
        above_qmin=sum(r['qmin_status']=='above_qmin' for r in aligned),
        missing_npsh_rows=sum(r['npsh_required_m'] is None for r in aligned),
        assumed_density_kg_m3=density,
        warnings=['Qmin is a geometric estimate from the printed line; independent review pending.',
                  'One PDF point in flow units is a review band, not a validated error bound.',
                  'Above Qmin does not establish an approved operating range. Qmax and other limits are not determined.',
                  'NPSH uses the existing shared flow calibration. No missing or out-of-domain NPSH is inferred.',
                  'Calculated efficiency is not a manufacturer-published efficiency label.'])
    return dict(limits=limits,rows=aligned,report=report,preview_png=png)


# Input: operating-point result. Output: in-memory ZIP with Qmin estimates, operating points,
# report and PNG overlay. No engineering recalculation occurs.
def export_operating_zip(result):
    """Export the additional tables and evidence; leave the raw CSV ZIP untouched."""
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('qmin_estimates.csv',csv_bytes(result['limits']))
        z.writestr('operating_points.csv',csv_bytes(result['rows']))
        z.writestr('operating_report.json',json.dumps(result['report'],ensure_ascii=False,indent=2))
        z.writestr('qmin_overlay.png',result['preview_png'])
    return out.getvalue()
