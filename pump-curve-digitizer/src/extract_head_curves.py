"""Extract all five head characteristics from the first KSB pilot chart.

Uses the reusable coordinate and polyline functions from extract_curve.py.
Chart identification remains manual; no automatic page recognition is claimed.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import fitz
import numpy as np

from extract_curve import PILOT, calibrate, vertices

# Verified visually on printed page 22 of the exact PDF revision.
CURVES = [(169, 402, 676), (165, 408, 674), (155, 412, 676),
          (145, 416, 679), (135, 420, 602)]
QMIN_PATH = 426
QMIN_BUFFER = 0.05  # provisional m3/h review band, not a manufacturer tolerance


def inverse(value, ticks):
    """Convert a physical value back to PDF coordinates for an overlay."""
    return calibrate(value, [(v, p) for p, v in ticks])


def minimum_flow(q, h, boundary, diameter):
    """Estimate Qmin from the line/curve intersection, without extrapolation.

    The outer curves meet the labelled boundary at its plotted endpoints, up
    to drawing/stroke rounding. For interior curves, find the intersection
    between the boundary and the piecewise-linear head curve by bisection.
    """
    (qa, ha), (qb, hb) = sorted(boundary)
    if diameter in (135, 169):
        flow, head = (qa, ha) if diameter == 135 else (qb, hb)
    else:
        def residual(flow):
            line_head = ha + (flow-qa)*(hb-ha)/(qb-qa)
            return float(np.interp(flow, q, h)) - line_head
        lo, hi = qa, qb
        if not q[0] <= lo < hi <= q[-1] or residual(lo)*residual(hi) > 0:
            raise ValueError('Qmin intersection not bracketed.')
        for _ in range(50):
            mid = (lo+hi)/2
            if residual(lo)*residual(mid) <= 0:
                hi = mid
            else:
                lo = mid
        flow = (lo+hi)/2
        head = ha + (flow-qa)*(hb-ha)/(qb-qa)
    if not q[0] <= flow <= q[-1] or abs(float(np.interp(flow,q,h))-head) > 0.3:
        raise ValueError('Qmin boundary does not meet head curve within review tolerance.')
    return flow


def write_csv(path, rows):
    """Write named columns so CSVs can be opened directly in Excel."""
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def extract_all(pdf, out):
    """Validate source and calibration, extract every configured curve, audit."""
    cfg = PILOT
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != cfg['source_sha256']:
        raise ValueError('Source PDF hash differs from the inspected booklet.')
    out.mkdir(parents=True, exist_ok=True)
    xerr = max(abs(calibrate(p,cfg['x_ticks'])-v) for p,v in cfg['x_checks'])
    yerr = max(abs(calibrate(p,cfg['y_ticks'])-v) for p,v in cfg['y_checks'])
    if max(xerr,yerr) > .01:
        raise ValueError('Calibration grid check failed.')
    all_rows, summary = [], []
    with fitz.open(pdf) as doc:
        page = doc[cfg['page']-1]
        drawings = page.get_drawings()
        left, top, right, bottom = cfg['plot_bounds']
        line = drawings[QMIN_PATH]['items']
        if len(line)!=1 or line[0][0]!='l':
            raise ValueError('Unexpected Qmin path.')
        boundary = [(calibrate(p.x,cfg['x_ticks']),calibrate(p.y,cfg['y_ticks'])) for p in line[0][1:]]
        # Extract before adding any overlay drawings to the page.
        for diameter, index, expected in CURVES:
            drawing = drawings[index]
            if len(drawing['items']) != expected:
                raise ValueError(f'Unexpected segment count for path {index}.')
            points = vertices(drawing)
            if any(not(left-.01<=p.x<=right+.01 and top-.01<=p.y<=bottom+.01) for p in points):
                raise ValueError(f'Path {index} is outside calibrated head plot.')
            q = np.array([calibrate(p.x,cfg['x_ticks']) for p in points])
            h = np.array([calibrate(p.y,cfg['y_ticks']) for p in points])
            if not np.isfinite(q).all() or not np.isfinite(h).all() or not (np.diff(q)>0).all():
                raise ValueError('Invalid curve coordinates.')
            qmin = minimum_flow(q,h,boundary,diameter)
            half_width = drawing['width']/2
            dx = abs(calibrate(half_width,cfg['x_ticks'])-calibrate(0,cfg['x_ticks']))
            dy = abs(calibrate(half_width,cfg['y_ticks'])-calibrate(0,cfg['y_ticks']))
            meta = {k:v for k,v in cfg.items() if k in ['manufacturer','product_series','pump_model','frequency_Hz','speed_rpm','impeller_form','poles','fluid','fluid_temperature_degC','reference_density_kg_m3','max_kinematic_viscosity_mm2_s','impeller_material_basis','document','page','figure','source_url','access_date','source_sha256']}
            meta.update(impeller_diameter_mm=diameter,path_index=index,curve_id=f"KSB_Etanorm_040-025-160_2900_{diameter}_H",curve_type='head')
            counts = dict(below_qmin=0,qmin_boundary_review=0,above_qmin=0)
            for i,(p,x,y) in enumerate(zip(points,q,h),1):
                status = 'below_qmin' if x<qmin-QMIN_BUFFER else 'above_qmin' if x>qmin+QMIN_BUFFER else 'qmin_boundary_review'
                counts[status]+=1
                all_rows.append({**meta,'point_id':i,'Q_m3_h':round(float(x),6),'H_m':round(float(y),6),'pdf_x':p.x,'pdf_y':p.y,'Qmin_m3_h_est':round(qmin,6),'Qmin_classification':status,'half_stroke_Q_m3_h':round(dx,6),'half_stroke_H_m':round(dy,6),'extraction_method':'PDF vector polyline vertices; linear calibration','accuracy_status':'half-stroke resolution proxy only; overall accuracy pending','verification_status':'preliminary; independent human check and full operating limits pending'})
            summary.append({'impeller_diameter_mm':diameter,'path_index':index,'point_count':len(points),'plotted_Q_start_m3_h':round(float(q[0]),6),'plotted_Q_end_m3_h':round(float(q[-1]),6),'H_start_m':round(float(h[0]),6),'H_end_m':round(float(h[-1]),6),'Qmin_m3_h_est':round(qmin,6),**counts})
            print(f'{diameter} mm | {len(points)} points | Qmin ~ {qmin:.3f} m3/h | plotted Q end {q[-1]:.3f} m3/h')
        # Reconstruct the overlay from rounded exported physical values.
        for diameter,_,_ in CURVES:
            rows=[r for r in all_rows if r['impeller_diameter_mm']==diameter]
            for r in rows[::25]+[rows[-1]]:
                p=fitz.Point(inverse(r['Q_m3_h'],cfg['x_ticks']),inverse(r['H_m'],cfg['y_ticks']))
                page.draw_circle(p,1.4,color=(1,0,0),width=.7,overlay=True)
            flow=rows[0]['Qmin_m3_h_est']
            head=float(np.interp(flow,[r['Q_m3_h'] for r in rows],[r['H_m'] for r in rows]))
            page.draw_circle(fitz.Point(inverse(flow,cfg['x_ticks']),inverse(head,cfg['y_ticks'])),2.5,color=(0,.6,.2),width=1,overlay=True)
        page.get_pixmap(matrix=fitz.Matrix(2.5,2.5),clip=fitz.Rect(left-35,top-15,right+32,bottom+24)).save(out/'all_head_curves_overlay.png')
    write_csv(out/'all_head_curves.csv',all_rows)
    write_csv(out/'head_curve_summary.csv',summary)
    report={'pilot_configuration':cfg,'curve_registry':CURVES,'qmin_path_index':QMIN_PATH,'qmin_boundary_buffer_m3_h':QMIN_BUFFER,'pymupdf_version':fitz.VersionBind,'max_grid_error_Q_m3_h':xerr,'max_grid_error_H_m':yerr,'curve_summaries':summary,'point_count':len(all_rows),'notes':['Same linear SI calibration for five head curves on this page.','Qmin uses outer endpoints and interior line/curve intersections; not a full operating-envelope validation.','Plotted curve ends are not assumed to equal allowable maximum flow.','Half-stroke estimates are graphical resolution proxies, not validated accuracy.','Manual path registry; no automatic identification or independent verification of the additional curves.']}
    (out/'metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'Total: {len(all_rows)} vector points across {len(summary)} head curves')
    print('Status: preliminary; review overlay and independent chart readings')
    print('Saved:',out)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',type=Path,default=root/'input'/'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--out',type=Path,default=root/'output'/'page22_head_curves')
    args=parser.parse_args()
    extract_all(args.pdf,args.out)
