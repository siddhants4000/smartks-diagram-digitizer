# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Combine the reviewed pilot extraction CSVs into traceable long-form and aligned tables.

No PDF paths are re-identified here. Input is the previous extraction output;
all original CSVs remain unchanged. A fixed flow grid is an optional derived
view, not new manufacturer data. Default CSV mode needs only Python stdlib.
"""
from pathlib import Path
import argparse, bisect, csv, json, math, shutil
from collections import defaultdict, Counter
from decimal import Decimal

# Legacy input directory names point to the outputs of the historical page-22 scripts. This is
# separate from the dynamic application's exporter.
FOLDERS={'head':'page22_head_curves','power':'page22_power_curves',
         'efficiency':'page22_efficiency','npsh':'page22_npsh_curves','pilot':'pilot_169mm'}
# Map each known input table to its characteristic, value column and unit. These column names
# are defined by the pilot CSV schema, not automatically read from a chart.
SPECS=[('head','all_head_curves.csv','head','H_m','m'),
       ('power','all_power_curves.csv','pump_power','P_pump_kW','kW'),
       ('efficiency','efficiency_label_checks.csv','published_efficiency','eta_pct_published','%'),
       ('npsh','all_npsh_curves.csv','NPSH3','NPSHr_m','m')]
COMMON=['manufacturer','product_series','pump_model','frequency_Hz','speed_rpm','impeller_form','poles','fluid','fluid_temperature_degC','reference_density_kg_m3','max_kinematic_viscosity_mm2_s','impeller_material_basis','document','page','figure','source_url','access_date','source_sha256']

# Input: CSV file path. Output: list of dictionaries keyed by column heading; values arrive as
# strings.
def read(path):
    with path.open(newline='',encoding='utf-8-sig') as f: return list(csv.DictReader(f))

# Inputs: output path and nonempty list of dictionaries. Output: a CSV file, preserving the
# first row's column order.
def write(path, rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# Convert nonempty text to a number; preserve missing or blank values as None, not zero.
def number(v):
    return float(v) if v not in ('',None) else None

# Inputs: ordered x/y sequences and target flow. Output: linearly interpolated value or None
# outside the source range.
def interp(points,x):
    """Linear interpolation in the actual sampled domain; never extrapolate."""
    xs,ys=points
    # Reject out-of-range targets; bisect finds the two nearest bounding source points without
    # searching every row.
    if x<xs[0] or x>xs[-1]: return None
    i=bisect.bisect_left(xs,x)
    if i<len(xs) and xs[i]==x: return ys[i]
    # Compute the straight-line value between the neighbouring points; exact known flows return
    # their existing value above.
    return ys[i-1]+(ys[i]-ys[i-1])*(x-xs[i-1])/(xs[i]-xs[i-1])

# Inputs: folder holding the pilot tables, destination folder and common flow step in m³/h.
# Outputs: raw/operating/summary/verification/metadata CSVs, evidence and manifest.
def consolidate(root,out,flow_step=.25):
    """Validate source identity and produce four datasets plus a verification ledger."""
    if not math.isfinite(flow_step) or flow_step<=0: raise ValueError('Flow step must be positive')
    dirs={k:root/v for k,v in FOLDERS.items()}
    out.mkdir(parents=True,exist_ok=True)
    raw=[]; groups=defaultdict(list); common=None; seen=set(); qmins={}
    # For each characteristic, read its original rows, confirm identical source metadata and
    # preserve a unique curve/point identifier.
    for kind,filename,quantity,value_key,unit in SPECS:
        for r in read(dirs[kind]/filename):
            identity={k:r[k] for k in COMMON}
            if common is None: common=identity
            if identity!=common: raise ValueError('Incompatible chart metadata; do not merge distinct configurations.')
            # Parse Q and the engineering value from the relevant column; reject duplicates and
            # non-finite values.
            d=int(r['impeller_diameter_mm']); q=float(r['Q_m3_h']); y=float(r[value_key]); key=(r['curve_id'],r['point_id'])
            if key in seen or not math.isfinite(q) or not math.isfinite(y): raise ValueError('Duplicate point ID or nonfinite value')
            seen.add(key)
            # Check Qmin estimates from head and power agree for a given impeller. The Qmin
            # estimate is not an overall operating approval.
            if kind in ('head','power'):
                qm=float(r['Qmin_m3_h_est'])
                if d in qmins and abs(qmins[d]-qm)>1e-5: raise ValueError('Qmin disagreement')
                qmins[d]=qm
            source_id='SRC-'+common['source_sha256'][:12]+'-p'+common['page']
            # Only continuous curves enter interpolation groups; discrete printed efficiency
            # labels stay in the raw ledger.
            if kind!='efficiency': groups[d,quantity].append((q,y))
            raw.append(dict(source_id=source_id,curve_id=r['curve_id'],point_id=int(r['point_id']),impeller_diameter_mm=d,
                quantity=quantity,Q_m3_h=q,value=y,unit=unit,path_index=int(r.get('path_index') or r['efficiency_tick_path']),
                pdf_x=float(r['pdf_x']),pdf_y=float(r['pdf_y']),Qmin_m3_h_est=number(r.get('Qmin_m3_h_est')),
                Qmin_classification=r.get('Qmin_classification',''),half_stroke_Q_m3_h=number(r.get('half_stroke_Q_m3_h')),
                half_stroke_y_in_unit=number(r.get({'head':'half_stroke_H_m','power':'half_stroke_P_kW','npsh':'half_stroke_NPSH_m'}.get(kind,''))),
                extraction_method=r['extraction_method'],accuracy_status=r['accuracy_status'],verification_status=r['verification_status'],
                source_csv=f'{FOLDERS[kind]}/{filename}',source_record=int(r['point_id'])))
    # Keep the original vector points untouched. Sort only the interpolation copy.
    series={}
    # Sort unique raw points and require strictly increasing flow so interpolation is
    # unambiguous.
    for key,pts in groups.items():
        pts=sorted(set(pts)); xs,ys=zip(*pts)
        if any(a>=b for a,b in zip(xs,xs[1:])): raise ValueError(f'Ambiguous flow coordinate: {key}')
        series[key]=(xs,ys)
    rho=float(common['reference_density_kg_m3']); g=9.80665; buffer=.05
    aligned=[]; summary=[]
    for d in sorted(qmins,reverse=True):
        h=series[d,'head']; p=series[d,'pump_power']; n=series.get((d,'NPSH3'))
        # Above the provisional Qmin buffer, only the common head/power domain.
        # Choose the common H/P plotted flow interval above the provisional Qmin buffer. Unlike
        # the newer app table, this historical aligned table excludes below/near-Qmin samples.
        lo=max(h[0][0],p[0][0],qmins[d]+buffer); hi=min(h[0][-1],p[0][-1]); count=0
        # Use decimal arithmetic to choose exact multiples of the requested flow step within the
        # common interval.
        step=Decimal(str(flow_step)); start=math.ceil(Decimal(str(lo))/step); end=math.floor(Decimal(str(hi))/step)
        for i in range(start,end+1):
            q=float(i*step)
            if q<=qmins[d]+buffer: continue
            # DATA GENERATION: evaluate H, P and any separately labelled NPSH at the same flow.
            # Missing/out-of-domain NPSH remains None.
            H=interp(h,q); P=interp(p,q); N=interp(n,q) if n else None
            if H is None or P is None or P<=0: raise ValueError('Invalid aligned values')
            # Calculate hydraulic kW from rho*g*Q*H, then efficiency percent using pump power as
            # shaft input.
            hydraulic=rho*g*(q/3600)*H/1000; eta=100*hydraulic/P
            if not 0<=eta<=100: raise ValueError('Nonphysical calculated efficiency')
            aligned.append(dict(source_id=source_id,impeller_diameter_mm=d,Q_m3_h=q,H_m_interpolated=round(H,6),P_pump_kW_interpolated=round(P,6),
                P_hydraulic_kW_calculated=round(hydraulic,6),eta_pct_calculated=round(eta,6),NPSH3_m_interpolated=round(N,6) if N is not None else None,
                NPSH_status='within published domain' if N is not None else 'outside published domain' if n else 'no separately labelled curve',
                Qmin_m3_h_est=qmins[d],Qmin_status='above provisional Qmin buffer only',method='piecewise linear interpolation; eta calculated assuming shaft power',verification_status='preliminary; full operating envelope and independent review pending'))
            count+=1
        # Compute raw point counts and maximum printed efficiency label for the summary; these
        # values are derived from the records, not fixed totals.
        counts=Counter(r['quantity'] for r in raw if r['impeller_diameter_mm']==d)
        peaks=[r['value'] for r in raw if r['impeller_diameter_mm']==d and r['quantity']=='published_efficiency']
        summary.append(dict(impeller_diameter_mm=d,head_points=counts['head'],power_points=counts['pump_power'],published_efficiency_labels=counts['published_efficiency'],NPSH_points=counts['NPSH3'],Qmin_m3_h_est=qmins[d],head_plotted_Q_end_m3_h=h[0][-1],peak_published_efficiency_pct=max(peaks) if peaks else None,aligned_rows=count,NPSH_status='published' if n else 'not separately published'))
    checks=[]
    # Nested helper: normalise one prior verification check into a shared ledger row, preserving
    # value, tolerance, units and status. It does not rerun the check.
    def check(d,quantity,q,reference,actual,tol,unit,result,method):
        checks.append(dict(source_id=source_id,impeller_diameter_mm=int(d),quantity=quantity,Q_m3_h=float(q),reference_value=float(reference),extracted_or_calculated_value=float(actual),absolute_difference=round(abs(float(actual)-float(reference)),6),tolerance=tol,unit=unit,previous_result=result,reference_method=method,independent_review='pending'))
    # Read the previously generated pilot, power, efficiency and NPSH check files; carry forward
    # the original comparison results.
    for r in read(dirs['pilot']/'verification_checks.csv'):
        check(169,'head',r['Q_m3_h'],r['visual_H_m'],r['CSV_H_m'],.3,'m',r['result'],'AI-assisted approximate chart reading; 169 mm only')
    for r in read(dirs['power']/'power_visual_checks.csv'):
        check(r['impeller_diameter_mm'],'pump_power',r['Q_m3_h'],r['visual_P_kW_approx'],r['extracted_P_kW_interpolated'],float(r['tolerance_kW']),'kW',r['result'],'AI-assisted approximate chart reading')
    for r in read(dirs['efficiency']/'efficiency_label_checks.csv'):
        check(r['impeller_diameter_mm'],'efficiency',r['Q_m3_h'],r['eta_pct_published'],r['eta_pct_calculated_assuming_shaft_input'],float(r['tolerance_percentage_points']),'percentage points',r['result'],'printed efficiency label vs calculated from matched Q/H/P')
    for r in read(dirs['npsh']/'npsh_visual_checks.csv'):
        check(r['impeller_diameter_mm'],'NPSH3',r['Q_m3_h'],r['visual_NPSHr_m_approx'],r['extracted_NPSHr_m_interpolated'],float(r['tolerance_m']),'m',r['result'],'AI-assisted approximate chart reading')
    metadata=[dict(field='source_id',value=source_id)]+[dict(field=k,value=v or 'Not specified') for k,v in common.items()]
    metadata += [dict(field=k,value=v) for k,v in {'flow_grid_step_m3_h':flow_step,'Qmin_buffer_m3_h':buffer,'gravity_m_s2':g,'source_units':'Printed metric axes only; no US-unit conversion','power_basis':'Published pump power interpreted as shaft input; not electrical input','NPSH_basis':'NPSH3 (3% head drop); not available suction head','interpolation':'Within matching diameter and published domain only; no extrapolation','accuracy':'Half-stroke width is a graphical resolution proxy; total extraction uncertainty not established','review_status':'Preliminary; human review and full operating envelope pending','scope':'Page-specific manually identified chart; automatic recognition not implemented','original_inputs':'Original CSVs unchanged; copies of calibration reports and overlays in evidence subfolder'}.items()]
    # Write five distinct output CSVs. The Excel workbook was not generated by this legacy
    # consolidation script.
    for name,data in [('raw_points',raw),('aligned_operating_points',aligned),('curve_summary',summary),('verification_checks',checks),('metadata',metadata)]: write(out/(name+'.csv'),data)
    evidence=out/'evidence'; evidence.mkdir(exist_ok=True)
    # Copy prior JSON metadata and PNG evidence into the new evidence folder; raw input tables
    # remain untouched.
    for kind,folder in dirs.items():
        for file in folder.iterdir():
            if file.suffix.lower() in ('.json','.png'):
                shutil.copy2(file,evidence/(kind+'_'+file.name))
    # Summarise actual counts and previous pass totals in a reproducibility manifest. These are
    # preliminary checks, not independent validation.
    manifest={'source_id':source_id,'raw_counts':dict(Counter(r['quantity'] for r in raw)),'raw_count':len(raw),'aligned_count':len(aligned),'checks_count':len(checks),'checks_passed':sum(r['previous_result']=='PASS' for r in checks),'status':'preliminary; independent human review pending'}
    (out/'consolidation_summary.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(f"Raw entries: {len(raw)} | Aligned operating points: {len(aligned)}")
    print(f"Previous checks: {manifest['checks_passed']}/{len(checks)} passed (provisional)")
    print('No intermediate-diameter NPSH inferred. Saved:',out)
    return manifest

# Command-line entry point: input/output paths and grid spacing can be selected without editing
# this script.
if __name__=='__main__':
    base=Path(__file__).resolve().parents[1]/'output'
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-root',type=Path,default=base)
    parser.add_argument('--out',type=Path,default=base/'page22_consolidated')
    parser.add_argument('--flow-step',type=float,default=.25)
    args=parser.parse_args(); consolidate(args.input_root,args.out,args.flow_step)
