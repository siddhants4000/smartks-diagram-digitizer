# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Digitise the two explicitly labelled NPSH curves on the KSB pilot page.

Reuse the linear calibration, polyline validation and CSV writer from earlier
steps. The manually checked registry applies only to this exact PDF revision.
Do not fabricate NPSH curves for unlabelled intermediate impeller diameters.
"""
import argparse
import hashlib
import json
from pathlib import Path

import fitz
import numpy as np
from extract_curve import PILOT, calibrate, vertices
from extract_head_curves import inverse, write_csv

# Page 22 middle panel: use the published metric axes, not the imperial scale.
# PILOT REGISTRY: only the largest and smallest impeller NPSH curves are separately labelled on
# this exact page. Each tuple is diameter, path index and segment count.
CURVES = [(169, 404, 365), (135, 422, 131)]
# Manual metric NPSH calibration: PDF vertical coordinate to NPSH in metres. The horizontal
# scale is shared with the head graph.
NPSH_TICKS = [[510.2333984375, 0], [407.2001953125, 18]]
NPSH_CHECKS = [[452.9984436035156, 10]]
BOUNDS = (119.7761, 407.2002, 477.8165, 510.2334)
# Approximate AI-assisted readings from the original rendered panel. They are
# provisional chart checks, not measurements or independent human readings.
VISUAL = {169: [(4, 1.1), (7, 1.7), (8, 4.9), (8.5, 10.3)],
          135: [(4, 1.1), (5, 1.2)]}
TOL_M = 0.3


# Inputs: exact pilot PDF path and output directory. Outputs: raw NPSH CSV, summary, visual
# checks, coverage table, overlay and metadata. No missing diameter is fabricated.
def extract_npsh(pdf, out):
    """Check source identity, extract two polylines and export SI data + audit."""
    cfg = PILOT
    # Check exact PDF identity before accessing fixed paths and coordinates.
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != cfg['source_sha256']:
        raise ValueError('Unexpected PDF revision; inspect and recalibrate first.')
    # Test the flow and NPSH mappings against additional printed grid ticks; these residuals do
    # not quantify total extraction accuracy.
    xerr = max(abs(calibrate(p, cfg['x_ticks'])-v) for p,v in cfg['x_checks'])
    yerr = max(abs(calibrate(p, NPSH_TICKS)-v) for p,v in NPSH_CHECKS)
    if max(xerr,yerr) > .01:
        raise ValueError('Axis grid check failed.')
    out.mkdir(parents=True, exist_ok=True)
    rows, summaries, checks = [], [], []
    keys = ['manufacturer','product_series','pump_model','frequency_Hz','speed_rpm',
            'impeller_form','poles','fluid','fluid_temperature_degC','reference_density_kg_m3',
            'max_kinematic_viscosity_mm2_s','impeller_material_basis','document','page','figure',
            'source_url','access_date','source_sha256']
    with fitz.open(pdf) as doc:
        page = doc[cfg['page']-1]
        drawings = page.get_drawings()
        l,t,r,b = BOUNDS
        # For each of the two registered curves, obtain its drawing and validate the expected
        # line segment count and panel bounds.
        for diameter,idx,nsegments in CURVES:
            path = drawings[idx]
            if len(path['items']) != nsegments:
                raise ValueError(f'Unexpected path segment count: {idx}')
            # Read the connected original vector vertices; no image pixel detection is used.
            pts = vertices(path)
            if any(not(l-.01<=p.x<=r+.01 and t-.01<=p.y<=b+.01) for p in pts):
                raise ValueError(f'Path {idx} outside NPSH panel.')
            # KEY DATA GENERATION: convert x coordinates into Q in m³/h; convert y coordinates
            # into required NPSH in metres. Preserve the non-zero starting flow if present.
            q = np.array([calibrate(p.x,cfg['x_ticks']) for p in pts])
            n = np.array([calibrate(p.y,NPSH_TICKS) for p in pts])
            if not np.isfinite(q).all() or not np.isfinite(n).all() or not (n>=0).all():
                raise ValueError('Invalid NPSH coordinates.')
            # Attach the printed impeller diameter, source identity and NPSH3 criterion from the
            # pilot configuration. This is not NPSH available from a piping system.
            meta = {k:cfg[k] for k in keys}
            meta.update(impeller_diameter_mm=diameter,path_index=idx,
                        curve_id=f'KSB_Etanorm_040-025-160_2900_{diameter}_NPSH',
                        curve_type='NPSH_required',criterion='NPSH3 (3% head drop; booklet p.4)')
            half = path['width']/2
            dx = abs(calibrate(half,cfg['x_ticks'])-calibrate(0,cfg['x_ticks']))
            dy = abs(calibrate(half,NPSH_TICKS)-calibrate(0,NPSH_TICKS))
            # Create a raw numerical record per vector vertex with original PDF coordinates,
            # source information and provisional accuracy status.
            for i,(p,x,y) in enumerate(zip(pts,q,n),1):
                rows.append({**meta,'point_id':i,'Q_m3_h':round(float(x),6),
                    'NPSHr_m':round(float(y),6),'pdf_x':p.x,'pdf_y':p.y,
                    'half_stroke_Q_m3_h':round(dx,6),'half_stroke_NPSH_m':round(dy,6),
                    'extraction_method':'PDF vector vertices; linear metric axes',
                    'accuracy_status':'half-stroke resolution proxy; total accuracy not established',
                    'verification_status':'preliminary; independent human review pending'})
            # For each approximate chart reading, require the flow to lie in the source curve's
            # domain, then interpolate and compare in metres.
            for flow,visual in VISUAL[diameter]:
                if not q[0]<=flow<=q[-1]:
                    raise ValueError('Visual check outside curve domain; no extrapolation.')
                val = float(np.interp(flow,q,n))
                err = abs(val-visual)
                checks.append({'impeller_diameter_mm':diameter,'Q_m3_h':flow,
                    'visual_NPSHr_m_approx':visual,'extracted_NPSHr_m_interpolated':round(val,6),
                    'absolute_difference_m':round(err,6),'tolerance_m':TOL_M,
                    'result':'PASS' if err<=TOL_M else 'REVIEW',
                    'reference':'page 22; approximate AI-assisted visual reading; independent review pending'})
            summaries.append({**meta,'point_count':len(pts),'Q_start_m3_h':round(float(q[0]),6),
                'Q_end_m3_h':round(float(q[-1]),6),'NPSHr_start_m':round(float(n[0]),6),
                'NPSHr_end_m':round(float(n[-1]),6),'NPSHr_min_m':round(float(min(n)),6),
                'visual_checks_passed':sum(c['result']=='PASS' for c in checks if c['impeller_diameter_mm']==diameter),
                'visual_checks_total':len(VISUAL[diameter])})
            print(f'{diameter} mm | {len(pts)} points | Q {q[0]:.3f} to {q[-1]:.3f} m3/h | NPSHr endpoints {n[0]:.3f} to {n[-1]:.3f} m')
        # Reproject exported numerical values to verify coordinate conversion.
        # The two curves overlap over part of their range; use different colors.
        for diameter, color in [(169,(1,0,0)), (135,(0,0.55,0.8))]:
            selected=[row for row in rows if row['impeller_diameter_mm']==diameter]
            # The historical NPSH overlay uses every 12th exported point plus the final point;
            # red/blue distinguish the two impellers. Inverse calibration places markers back on
            # the original PDF. This fixed display stride does not change the raw CSV.
            for row in selected[::12]+[selected[-1]]:
                point=fitz.Point(inverse(row['Q_m3_h'],cfg['x_ticks']),inverse(row['NPSHr_m'],NPSH_TICKS))
                page.draw_circle(point,1.5 if diameter==169 else 2.1,color=color,width=.7,overlay=True)
        page.get_pixmap(matrix=fitz.Matrix(3,3),clip=fitz.Rect(65,375,540,523)).save(out/'npsh_curves_overlay.png')
    # EXPORT: save raw NPSH records, summaries, visual checks and explicit missing-diameter
    # coverage.
    write_csv(out/'all_npsh_curves.csv',rows)
    write_csv(out/'npsh_curve_summary.csv',summaries)
    write_csv(out/'npsh_visual_checks.csv',checks)
    coverage=[{'impeller_diameter_mm':d,'NPSH_status':'published curve extracted' if d in (169,135) else 'no separately labelled NPSH curve on page 22; not inferred'} for d in (169,165,155,145,135)]
    write_csv(out/'npsh_coverage.csv',coverage)
    # Count passed checks and preserve coverage and uncertainty notes. A PASS does not establish
    # a safe suction margin.
    passed=sum(c['result']=='PASS' for c in checks)
    report={'source':cfg,'pymupdf_version':fitz.VersionBind,'npsh_paths':CURVES,'npsh_axis_ticks':NPSH_TICKS,
        'npsh_axis_checks':NPSH_CHECKS,'npsh_bounds':BOUNDS,'max_grid_error_Q_m3_h':xerr,
        'max_grid_error_NPSH_m':yerr,'point_count':len(rows),'visual_checks':checks,'coverage':coverage,
        'notes':['Two explicitly labelled curves only. No intermediate-diameter interpolation or extrapolation.',
        'NPSHr published on chart; NPSH3 criterion from booklet p.4. Not NPSHa or a safe suction margin.',
        'Preserve the plotted flow domain; NPSH is not supplied at zero flow. Head-curve Qmin and other operating limits are separate.',
        'Half-stroke widths are graphical resolution proxies, not total uncertainty. Visual tolerance provisional; independent human review pending.',
        'Manual page/path configuration; generic automatic recognition not implemented.']}
    (out/'metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'Total: {len(rows)} vector points across {len(summaries)} NPSH curves')
    print(f'Grid check: max errors {xerr:.6f} m3/h, {yerr:.6f} m')
    print(f'Visual comparisons: {passed}/{len(checks)} passed (provisional)')
    print('165, 155, 145 mm: no separately labelled NPSH curve; no values inferred')
    print('Status: preliminary; independent chart review pending')
    print('Saved:',out)


# Command-line entry point for the historical page-22 NPSH extraction.
if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',type=Path,default=root/'input'/'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--out',type=Path,default=root/'output'/'page22_npsh_curves')
    args=parser.parse_args()
    extract_npsh(args.pdf,args.out)
