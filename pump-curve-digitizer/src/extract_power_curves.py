# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Extract the five power curves on page 22 of the KSB pilot booklet.

Reuse the generic linear calibration and connected-polyline parser. The page,
path registry and tick coordinates are manually selected; this is not an
automatic chart detector. Match the previous head curves only at common flows.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import fitz
import numpy as np

from extract_curve import PILOT, calibrate, vertices
from extract_head_curves import CURVES, QMIN_BUFFER, minimum_flow, inverse, write_csv

# Diameter labels and paths checked on the rendered original power chart.
# PILOT REGISTRY: manually selected tuples contain impeller diameter (mm), PDF path index and
# expected number of segments. Do not reuse these on uninspected pages.
POWER_CURVES = [(169, 406, 799), (165, 410, 799), (155, 414, 799),
                (145, 418, 799), (135, 424, 799)]
# The bottom panel shares the SI flow grid. Its power axis does NOT start at zero.
# MANUAL CALIBRATION: each pair maps a vertical PDF coordinate to the printed pump power in kW.
# The additional ticks check this conversion.
POWER_TICKS = [[682.9943237304688, 0.5], [541.9161376953125, 2.0]]
POWER_CHECKS = [[701.7979125976562, 0.3], [635.9596557617188, 1.0],
                [588.9507446289062, 1.5], [523.112548828125, 2.2]]
POWER_BOUNDS = [119.7761, 523.1125, 477.8165, 701.7979]
# AI-assisted approximate visual readings from the rendered page, not OEM tables.
# Independent human reading is still required. This tolerance is a review choice.
VISUAL_Q4 = {169: 1.51, 165: 1.32, 155: 1.13, 145: 0.93, 135: 0.73}
VISUAL_TOL_KW = 0.04


# Inputs: exact pilot PDF path and output directory. Outputs: raw power CSV, curve summary,
# visual checks, head/power diagnostic, overlay PNG and metadata. Reuses the head calibration
# and Qmin functions.
def extract_all(pdf, out):
    """Extract power vertices, compare with head at common Q, and save audit files."""
    cfg = PILOT
    # Verify the file's SHA-256 fingerprint before using the fixed path registry; a different
    # PDF is refused.
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != cfg['source_sha256']:
        raise ValueError('Source PDF differs from inspected edition; recalibrate.')
    out.mkdir(parents=True, exist_ok=True)
    # Use extra grid ticks to check horizontal flow and vertical power calibration before
    # converting any curves.
    xerr = max(abs(calibrate(p, cfg['x_ticks'])-v) for p,v in cfg['x_checks'])
    yerr = max(abs(calibrate(p, POWER_TICKS)-v) for p,v in POWER_CHECKS)
    if xerr > .01 or yerr > .005:
        raise ValueError('Grid calibration check failed.')
    rows, summaries, checks, joined = [], [], [], []
    # Do not assume that electrical input equals pump shaft input. The PDF labels
    # P as pump power, and p.4 discusses pump power and mechanical losses. Shaft
    # input is the working interpretation for the diagnostic efficiency only.
    basis = 'published pump power; interpreted as shaft input, not motor electrical input'
    # Open the PDF, select the configured one-based page, and retrieve the internal drawing
    # objects. No raster image tracing occurs.
    with fitz.open(pdf) as doc:
        page = doc[cfg['page']-1]
        drawings = page.get_drawings()
        # Reuse the head-path registry and Qmin calculation from Step 5 directly.
        # This avoids depending on a stale or manually modified CSV.
        from extract_head_curves import QMIN_PATH
        # Convert the printed Qmin line endpoints to flow and head; create a lookup so the power
        # curve can be matched to the head curve of the same impeller.
        boundary = [(calibrate(p.x,cfg['x_ticks']),calibrate(p.y,cfg['y_ticks']))
                    for p in drawings[QMIN_PATH]['items'][0][1:]]
        head_registry = {diam:(idx,expected) for diam,idx,expected in CURVES}
        # DATA SOURCE: for each configured impeller, select the appropriate drawing by index and
        # check its expected segment count.
        for diameter, index, expected in POWER_CURVES:
            path = drawings[index]
            if len(path['items']) != expected:
                raise ValueError(f'Unexpected segment count on power path {index}.')
            # Extract the first segment's start and all subsequent end points, preserving the
            # original vector geometry.
            points = vertices(path)
            l,t,r,b = POWER_BOUNDS
            if any(not(l-.01<=p.x<=r+.01 and t-.01<=p.y<=b+.01) for p in points):
                raise ValueError(f'Power path {index} extends outside calibrated plot.')
            # KEY DATA GENERATION (FLOW): convert every horizontal PDF coordinate to the
            # engineering flow rate Q in m³/h using the existing head-panel flow calibration.
            q = np.array([calibrate(p.x,cfg['x_ticks']) for p in points])
            # KEY DATA GENERATION (POWER): convert every vertical PDF coordinate to pump power
            # in kW using POWER_TICKS. These two arrays together describe the Q-P curve; power
            # is not calculated from head here.
            power = np.array([calibrate(p.y,POWER_TICKS) for p in points])
            # Refuse non-finite or non-positive pump power, then retrieve the corresponding head
            # path for this same diameter.
            if not np.isfinite(q).all() or not np.isfinite(power).all() or not (power>0).all():
                raise ValueError('Invalid power values.')
            hi, he = head_registry[diameter]
            if len(drawings[hi]['items']) != he:
                raise ValueError(f'Unexpected head path {hi}.')
            hp = vertices(drawings[hi])
            # Calibrate the matching head curve separately and compute its Qmin estimate. It
            # will classify the power data at the same flow.
            hq = np.array([calibrate(p.x,cfg['x_ticks']) for p in hp])
            hh = np.array([calibrate(p.y,cfg['y_ticks']) for p in hp])
            qmin = minimum_flow(hq,hh,boundary,diameter)
            # Convert half of the drawn stroke width to Q and P units. This is a graphical
            # resolution proxy only, not an established uncertainty.
            half = path['width']/2
            dx = abs(calibrate(half,cfg['x_ticks'])-calibrate(0,cfg['x_ticks']))
            dy = abs(calibrate(half,POWER_TICKS)-calibrate(0,POWER_TICKS))
            keys = ['manufacturer','product_series','pump_model','frequency_Hz','speed_rpm',
                    'impeller_form','poles','fluid','fluid_temperature_degC','reference_density_kg_m3',
                    'max_kinematic_viscosity_mm2_s','impeller_material_basis','document','page','figure',
                    'source_url','access_date','source_sha256']
            meta = {k:cfg[k] for k in keys}
            meta.update(impeller_diameter_mm=diameter,path_index=index,
                        curve_id=f"KSB_Etanorm_040-025-160_2900_{diameter}_P",curve_type='power',
                        power_basis=basis)
            efficiencies = []
            # CSV ROW GENERATION: combine each original coordinate, calibrated Q and P, source
            # metadata and minimum-flow classification. Every original power vertex becomes one
            # raw row.
            for i,(p,x,y) in enumerate(zip(points,q,power),1):
                status = 'below_qmin' if x<qmin-QMIN_BUFFER else 'above_qmin' if x>qmin+QMIN_BUFFER else 'qmin_boundary_review'
                row = {**meta,'point_id':i,'Q_m3_h':round(float(x),6),'P_pump_kW':round(float(y),6),
                       'pdf_x':p.x,'pdf_y':p.y,'Qmin_m3_h_est':round(qmin,6),'Qmin_classification':status,
                       'half_stroke_Q_m3_h':round(dx,6),'half_stroke_P_kW':round(dy,6),
                       'extraction_method':'PDF vector vertices; linear SI axes',
                       'accuracy_status':'half-stroke resolution proxy; independent reading pending',
                       'verification_status':'preliminary; independent human review pending'}
                # Append the completed row to the list that will be written to
                # all_power_curves.csv.
                rows.append(row)
                # Join only within the shared plotted domain. Never extrapolate.
                if hq[0] <= x <= hq[-1]:
                    # Interpolate H only inside the head curve's plotted flow range. Q is
                    # already the flow of a power vertex; no extrapolation is allowed.
                    h = float(np.interp(x,hq,hh))
                    # HYDRAULIC POWER: rho*g*(Q/3600)*H gives watts; divide by 1000 for kW.
                    # Density is the pilot reference in kg/m³, g is m/s² and H is metres.
                    hydraulic = cfg['reference_density_kg_m3']*9.80665*(x/3600)*h/1000
                    # EFFICIENCY DIAGNOSTIC: divide hydraulic kW by extracted pump kW and
                    # multiply by 100. This assumes pump power is shaft input, not electrical
                    # input.
                    eta = 100*hydraulic/y
                    if status=='above_qmin': efficiencies.append(eta)
                    # Store matching H/P values and calculated efficiency separately from the
                    # raw power rows; these are diagnostics, not printed efficiency labels.
                    joined.append({**meta,'head_path_index':hi,'point_id':i,'Q_m3_h':round(float(x),6),
                        'H_m_interpolated':round(h,6),'P_pump_kW':round(float(y),6),
                        'P_hydraulic_kW_calculated':round(float(hydraulic),6),
                        'eta_pct_calculated_assuming_shaft_input':round(float(eta),6),
                        'Qmin_classification':status,'Qmin_m3_h_est':round(qmin,6),
                        'method':'head interpolated linearly at power vertices; efficiency calculated, not extracted',
                        'verification_status':'diagnostic only; not compared to independent efficiency labels yet'})
            # Compare one approximate visual reading per diameter, at Q=4.
            if not q[0]<=4<=q[-1]: raise ValueError('Visual check outside plotted domain.')
            # Interpolate power at the manually chosen Q=4 m³/h and compare with the approximate
            # source reading in kW.
            p4 = float(np.interp(4,q,power)); err = abs(p4-VISUAL_Q4[diameter])
            checks.append({'impeller_diameter_mm':diameter,'Q_m3_h':4,'visual_P_kW_approx':VISUAL_Q4[diameter],
                'extracted_P_kW_interpolated':round(p4,6),'absolute_difference_kW':round(err,6),
                'tolerance_kW':VISUAL_TOL_KW,'result':'PASS' if err<=VISUAL_TOL_KW else 'REVIEW',
                'reference':'page 22; approximate AI-assisted chart reading; independent review pending'})
            # Build a per-impeller summary using actual extracted counts, endpoints and
            # diagnostic maximum above Qmin.
            summaries.append({'impeller_diameter_mm':diameter,'path_index':index,'point_count':len(points),
                'plotted_Q_start_m3_h':round(float(q[0]),6),'plotted_Q_end_m3_h':round(float(q[-1]),6),
                'P_start_kW':round(float(power[0]),6),'P_end_kW':round(float(power[-1]),6),
                'Qmin_m3_h_est':round(qmin,6),
                'max_calculated_eta_pct_above_qmin':round(float(max(efficiencies)),4),
                'visual_check':checks[-1]['result']})
            print(f'{diameter} mm | {len(points)} points | pump power {power[0]:.3f} to {power[-1]:.3f} kW | Q=4 check: {checks[-1]["result"]}')
        # Reconstruct sample marks from the numerical export, not original vertices.
        for diameter,_,_ in POWER_CURVES:
            selected = [r for r in rows if r['impeller_diameter_mm']==diameter]
            # The fixed stride of 25 displays only some raw points in the legacy overlay; the
            # last point is included. The application uses a separate configurable marker count.
            for r in selected[::25]+[selected[-1]]:
                p = fitz.Point(inverse(r['Q_m3_h'],cfg['x_ticks']),inverse(r['P_pump_kW'],POWER_TICKS))
                page.draw_circle(p,1.4,color=(1,0,0),width=.7,overlay=True)
        l,t,r,b=POWER_BOUNDS
        # Render only the graph region to PNG; source PDF file is not saved or changed.
        page.get_pixmap(matrix=fitz.Matrix(2.5,2.5),clip=fitz.Rect(l-38,t-12,r+38,b+24)).save(out/'all_power_curves_overlay.png')
    # EXPORT: raw power rows, summary, visual checks and matched head/power rows go to four
    # separate CSV files.
    write_csv(out/'all_power_curves.csv',rows)
    write_csv(out/'power_curve_summary.csv',summaries)
    write_csv(out/'power_visual_checks.csv',checks)
    write_csv(out/'head_power_diagnostic.csv',joined)
    # Save the extraction assumptions, calibration details and checks in a JSON report for
    # source traceability.
    report = {'source':cfg,'power_paths':POWER_CURVES,'power_axis_ticks':POWER_TICKS,
              'power_axis_checks':POWER_CHECKS,'power_bounds':POWER_BOUNDS,'pymupdf_version':fitz.VersionBind,
              'max_grid_error_Q_m3_h':xerr,'max_grid_error_P_kW':yerr,'power_point_count':len(rows),
              'matched_diagnostic_count':len(joined),'summaries':summaries,'visual_checks':checks,
              'power_basis':basis,'cast_steel_correction_factor_P':1.031,'cast_steel_correction_factor_eta':0.970,
              'correction_applied':False,'notes':[
                  'Printed SI axes used; US scales omitted. Published curves use cast iron or bronze impellers; steel correction factors shown on p.22 are recorded but not applied.',
                  'Pump input power treated as shaft power for diagnostic efficiency only; not motor electrical power. Confirm this interpretation before use.',
                  'Hydraulic power = rho*g*Q*H, with Q converted to m3/s and power to kW. Efficiency is calculated, not separately digitised.',
                  'Head is linearly interpolated within its plotted range at each power vertex. Qmin flag is not complete operating-envelope verification.',
                  'Visual comparison tolerance is provisional. Half-stroke estimates do not establish total accuracy. Independent human review pending.',
                  'Manual chart registry; no automatic curve identification.']}
    (out/'metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'Total: {len(rows)} vector points across {len(summaries)} power curves')
    print(f'Grid check: max errors {xerr:.6f} m3/h, {yerr:.6f} kW')
    print(f'Visual comparisons: {sum(c["result"]=="PASS" for c in checks)}/{len(checks)} passed (provisional)')
    print(f'Head-power matched diagnostic rows: {len(joined)}')
    print('Status: preliminary; independent chart review and efficiency-label checks pending')
    print('Saved:',out)


# Command-line entry point: the source and output paths are configurable, but the power-path
# registry and page remain fixed to the original pilot.
if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',type=Path,default=root/'input'/'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--out',type=Path,default=root/'output'/'page22_power_curves')
    args=parser.parse_args()
    extract_all(args.pdf,args.out)
