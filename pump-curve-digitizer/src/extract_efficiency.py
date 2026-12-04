"""Read discrete efficiency ticks on the pilot chart and cross-check Q-H-P data.

The tick-to-diameter mapping is manually configured for the exact PDF edition.
Text values and tick positions are read from the actual PDF. No continuous
manufacturer efficiency curve is inferred from the printed labels.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import fitz
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from extract_curve import PILOT, calibrate
from extract_head_curves import write_csv, CURVES

# Tick path indices and printed labels identified on p.22, in PDF drawing order.
# Repeated values on opposite sides of the efficiency peak are separate points.
MARKS = {
    169: (428, ['36.0','35','35','30','30','25','20','15']),
    165: (436, ['33.9','30','30','25','20','15']),
    155: (442, ['32.0','30','30','25','20','15']),
    145: (448, ['30.4','30','30','25','20','15']),
    135: (454, ['27.6','25','25','20','15']),
}
TOL_PP = 0.3  # preliminary cross-check tolerance, not OEM rating tolerance


def load_curves(path, quantity, cfg):
    """Load prior CSVs, refusing a different source/configuration or invalid Q."""
    result = {}
    with path.open(newline='', encoding='utf-8-sig') as handle:
        for row in csv.DictReader(handle):
            for field in ('manufacturer','product_series','pump_model','document','page',
                          'speed_rpm','frequency_Hz','source_sha256','impeller_form',
                          'reference_density_kg_m3','impeller_material_basis'):
                if row[field] != str(cfg[field]):
                    raise ValueError(f'{path}: mismatch in {field}')
            d = int(row['impeller_diameter_mm'])
            result.setdefault(d, []).append((float(row['Q_m3_h']),float(row[quantity])))
    if set(result) != set(MARKS):
        raise ValueError('Unexpected diameter groups.')
    for d, rows in result.items():
        a = np.array(rows)
        if not np.isfinite(a).all() or not np.all(np.diff(a[:,0]) > 0) or not np.all(a[:,1] > 0):
            raise ValueError(f'Invalid curve values for diameter {d}.')
        result[d] = a
    return result


def interp(curve, q):
    """Interpolate only inside the observed plotted domain; never extrapolate."""
    if not curve[0,0] <= q <= curve[-1,0]:
        raise ValueError(f'Flow {q} is outside the plotted curve.')
    return float(np.interp(q,curve[:,0],curve[:,1]))


def hydraulic_efficiency(q, h, p, density):
    """Return hydraulic kW and efficiency in percent, assuming pump shaft kW."""
    hydraulic = density * 9.80665 * (q/3600) * h / 1000
    return hydraulic, 100 * hydraulic / p


def read_tick(page_drawings, spans, index, expected):
    """Locate the middle of the short tick, and verify its adjacent text.

    For this chart the label begins at the tick's right edge, just above it.
    The manually assigned label is checked against PDF text, not assumed.
    """
    path = page_drawings[index]
    if len(path['items']) != 1 or path['items'][0][0] != 'l':
        raise ValueError(f'Path {index} is not a single tick segment.')
    _, a, b = path['items'][0]
    mid = (a+b)/2
    rect = path['rect']
    if not 3 < abs(a-b) < 6:
        raise ValueError(f'Unexpected tick length {index}')
    matches = [s for s in spans if s['text'].strip() == expected
               and abs(s['bbox'][0]-rect.x1) < .2
               and abs(s['bbox'][3]-rect.y0) < 1]
    if len(matches) != 1:
        raise ValueError(f'Cannot confirm printed label {expected} at tick {index}')
    return mid, matches[0]['text'].strip()


def run(pdf, head_csv, power_csv, out):
    """Extract labelled efficiency points and create independent Q-H-P checks."""
    cfg = PILOT
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != cfg['source_sha256']:
        raise ValueError('Wrong PDF version; inspect and recalibrate first.')
    head = load_curves(head_csv, 'H_m', cfg)
    power = load_curves(power_csv, 'P_pump_kW', cfg)
    out.mkdir(parents=True, exist_ok=True)
    rows, summary = [], []
    density = cfg['reference_density_kg_m3']
    keys = ['manufacturer','product_series','pump_model','frequency_Hz','speed_rpm',
            'impeller_form','poles','fluid','fluid_temperature_degC','reference_density_kg_m3',
            'max_kinematic_viscosity_mm2_s','impeller_material_basis','document','page','figure',
            'source_url','access_date','source_sha256']
    meta = {k:cfg[k] for k in keys}
    with fitz.open(pdf) as doc:
        page = doc[cfg['page']-1]
        drawings = page.get_drawings()
        spans = [s for b in page.get_text('dict')['blocks'] for l in b.get('lines',[])
                 for s in l['spans']]
        for diameter,(start,labels) in MARKS.items():
            subset=[]
            for index,label in enumerate(labels,start):
                mid, printed = read_tick(drawings, spans, index, label)
                q = calibrate(mid.x,cfg['x_ticks'])
                h_tick = calibrate(mid.y,cfg['y_ticks'])
                h = interp(head[diameter],q)
                p = interp(power[diameter],q)
                if abs(h-h_tick) > .3:
                    raise ValueError(f'Tick {index} is not on configured head curve.')
                hyd, eta = hydraulic_efficiency(q,h,p,density)
                if not 0 <= eta <= 100:
                    raise ValueError('Non-physical calculated efficiency')
                published=float(printed)
                difference=eta-published
                row={**meta,'impeller_diameter_mm':diameter,
                     'curve_id':f'KSB_Etanorm_040-025-160_2900_{diameter}_eta_label',
                     'point_id':len(subset)+1,'efficiency_tick_path':index,
                     'head_path_index':dict((d,i) for d,i,_ in CURVES)[diameter],
                     'pdf_x':mid.x,'pdf_y':mid.y,'Q_m3_h':round(q,6),
                     'H_tick_m':round(h_tick,6),'H_m_interpolated':round(h,6),
                     'head_tick_difference_m':round(abs(h_tick-h),6),
                     'P_pump_kW_interpolated':round(p,6),'P_hydraulic_kW_calculated':round(hyd,6),
                     'eta_pct_published':published,'eta_pct_calculated_assuming_shaft_input':round(eta,6),
                     'difference_percentage_points':round(difference,6),
                     'abs_difference_percentage_points':round(abs(difference),6),
                     'tolerance_percentage_points':TOL_PP,
                     'result':'PASS' if abs(difference)<=TOL_PP else 'REVIEW',
                     'extraction_method':'PDF text label and midpoint of manually matched vector tick; H/P linear interpolation',
                     'accuracy_status':'tick/curve registration and internal consistency only; independent human review pending',
                     'power_basis':'pump power interpreted as shaft input; no motor/drive losses',
                     'verification_status':'preliminary internal consistency check, not independent OEM measurement'}
                rows.append(row); subset.append(row)
                # Blue rings mark actual efficiency ticks for visual attribution.
                page.draw_circle(mid, 2.5, color=(0,0.4,0.9), width=.8, overlay=True)
            maximum=max(subset,key=lambda r:r['eta_pct_published'])
            summary.append({**meta,'impeller_diameter_mm':diameter,'published_label_count':len(subset),
                'max_published_eta_pct':maximum['eta_pct_published'],
                'Q_at_max_published_label_m3_h':maximum['Q_m3_h'],
                'calculated_eta_at_max_label_pct':maximum['eta_pct_calculated_assuming_shaft_input'],
                'max_abs_difference_percentage_points':max(r['abs_difference_percentage_points'] for r in subset),
                'passed':sum(r['result']=='PASS' for r in subset)})
            s=summary[-1]
            print(f'{diameter} mm | {len(subset)} labels | peak label {s["max_published_eta_pct"]:.1f}% | calculated {s["calculated_eta_at_max_label_pct"]:.3f}% | {s["passed"]}/{len(subset)} PASS')
        l,t,r,b=cfg['plot_bounds']
        page.get_pixmap(matrix=fitz.Matrix(2.5,2.5),clip=fitz.Rect(l-35,t-15,r+32,b+24)).save(out/'efficiency_ticks_overlay.png')
    write_csv(out/'efficiency_label_checks.csv',rows)
    write_csv(out/'efficiency_summary.csv',summary)
    # Plot continuous calculated efficiency using only the common Q range.
    # Dots are discrete printed labels, not an interpolated manufacturer curve.
    fig,ax=plt.subplots(figsize=(9,5.6))
    for d in MARKS:
        a,b=head[d],power[d]
        q=np.linspace(max(a[0,0],b[0,0]),min(a[-1,0],b[-1,0]),400)
        _,eta=hydraulic_efficiency(q,np.interp(q,a[:,0],a[:,1]),np.interp(q,b[:,0],b[:,1]),density)
        line,=ax.plot(q,eta,label=f'{d} mm')
        subset=[r for r in rows if r['impeller_diameter_mm']==d]
        ax.scatter([r['Q_m3_h'] for r in subset],[r['eta_pct_published'] for r in subset],facecolors='none',edgecolors=line.get_color(),s=38,zorder=4)
    ax.set(xlabel='Volume flow Q [m³/h]',ylabel='Pump efficiency [%]',title='Etanorm 040-025-160 | 2900 rpm | page 22')
    ax.grid(alpha=.2);ax.legend(title='Impeller diameter');fig.text(.5,.015,'Lines: calculated from H and P (shaft assumption); rings: published labels. Includes plotted low-flow region.',ha='center',fontsize=8)
    fig.tight_layout(rect=(0,.05,1,1));fig.savefig(out/'efficiency_comparison.png',dpi=160);plt.close(fig)
    maxdiff=max(r['abs_difference_percentage_points'] for r in rows)
    passed=sum(r['result']=='PASS' for r in rows)
    report={'source':cfg,'pymupdf_version':fitz.VersionBind,'label_registry':MARKS,
            'label_count':len(rows),'passed':passed,'max_abs_difference_percentage_points':maxdiff,
            'tolerance_percentage_points':TOL_PP,'head_csv_sha256':hashlib.sha256(head_csv.read_bytes()).hexdigest(),
            'power_csv_sha256':hashlib.sha256(power_csv.read_bytes()).hexdigest(),
            'notes':['Printed efficiency labels are discrete source points; continuous lines are calculated only.',
                     'Agreement checks internal consistency and shaft-power interpretation, not independent test data or total reading accuracy.',
                     'Tolerance selected for this pilot; not a KSB acceptance tolerance.',
                     'Tick positions and label associations are manually configured. Independent human review pending.',
                     'No cast-steel corrections applied. Raw head and power CSVs unchanged.']}
    (out/'verification_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'Total: {len(rows)} published efficiency labels; {passed}/{len(rows)} comparisons passed')
    print(f'Maximum difference: {maxdiff:.4f} percentage points (tolerance {TOL_PP} pp)')
    print('Status: preliminary internal consistency; independent review pending')
    print('Saved:',out)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',type=Path,default=root/'input'/'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--head',type=Path,default=root/'output'/'page22_head_curves'/'all_head_curves.csv')
    parser.add_argument('--power',type=Path,default=root/'output'/'page22_power_curves'/'all_power_curves.csv')
    parser.add_argument('--out',type=Path,default=root/'output'/'page22_efficiency')
    args=parser.parse_args();run(args.pdf,args.head,args.power,args.out)
