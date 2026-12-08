# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Check every page using the Step 15 engine; report failures, not validated data."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
import fitz
from src.pump_numerical_extractor import extract_numerical
from src.pump_efficiency_verifier import verify_efficiency_labels
from src.pump_operating_points import build_operating_points

# Look for printed individual pump headings, including two-part Etanorm-R sizes.
# This inventory is broader than the current extraction engine's format support.
# The heading pattern recognises a broader set of Etanorm names/sizes than the extraction
# engine. A matching heading is an audit candidate, not proof of a supported chart.
HEADING = re.compile(r'\b(Etanorm(?:[- ](?:RSY|R|SYT|V))?)\s+(\d{3}-\d{3}(?:-\d{3})?(?:\.\d+)?)\s*,\s*n\s*=\s*(\d+)\s*rpm\b', re.I)


# Inputs: PDF file path, destination folder, sample count, assumed density and preliminary
# efficiency tolerance. Outputs: one CSV record per page plus a final JSON summary.
def audit(pdf_path, output, points=40, density=1000., tolerance=.3):
    """Record one row per PDF page, preserving failures and their reasons."""
    # Read the source PDF once into bytes; the same source is passed to each backend stage for
    # every page.
    pdf = pdf_path.read_bytes()
    output.mkdir(parents=True, exist_ok=True)
    records = []
    # Remove a stale final report; a new report is written only at completion.
    (output/'catalogue_audit_summary.json').unlink(missing_ok=True)
    with fitz.open(stream=pdf, filetype='pdf') as doc:
        # Loop over every PDF page, using a one-based page number for audit records. Count
        # distinct heading matches from the actual text.
        for number, page in enumerate(doc, 1):
            text = page.get_text()
            headings = list(dict.fromkeys(HEADING.findall(re.sub(r'\s+', ' ', text))))
            # STEP 1: Inventory the page. A page without one unique heading
            # is not a passed extraction test; it may be a selection map.
            # Initialise every stage as not_run. Blank measurements remain missing if a later
            # stage fails.
            row = dict(pdf_page=number, series='', pump_model='', speed_rpm='',
                       status='unclassified', extraction='not_run', efficiency='not_run',
                       qmin='not_run', raw_points='', sampled_points='', labels='',
                       passed_labels='', max_difference_pp='', aligned_rows='',
                       extraction_reason='', efficiency_reason='', qmin_reason='')
            # If the page lacks one unique heading, record its status without assuming it is an
            # individual characteristic chart or a successful extraction.
            if len(headings) != 1:
                row['status'] = 'no_unique_heading'
                row['extraction_reason'] = f'{len(headings)} distinct matching headings; review page type'
            else:
                row['series'], row['pump_model'], row['speed_rpm'] = headings[0]
                # STEP 2: Run the existing numerical engine without changes.
                # Record errors and proceed instead of guessing missing data.
                try:
                    # Run the actual dynamic numerical extractor using the selected resolution
                    # and density, and compute counts from the resulting tables.
                    data = extract_numerical(pdf, number, pdf_path.name, points, points, density)
                    row['extraction'] = 'pass'
                    row['raw_points'] = sum(map(len, data['raw'].values()))
                    row['sampled_points'] = sum(map(len, data['sampled'].values()))
                # Preserve the exception type and message rather than hiding failures. The audit
                # then proceeds to the next page.
                except Exception as exc:
                    row['extraction'] = 'fail'
                    row['extraction_reason'] = f'{type(exc).__name__}: {exc}'
                    row['status'] = 'extraction_failed'
                else:
                    # STEP 3: Independently attempt efficiency and Qmin, so a
                    # failure in one feature does not hide the other result.
                    try:
                        # Run published-efficiency verification; a page passes this stage only
                        # if all detected printed comparisons meet the selected tolerance.
                        result = verify_efficiency_labels(pdf, number, data, tolerance)['report']
                        row.update(labels=result['label_count'], passed_labels=result['passed'], max_difference_pp=result['max_difference_pp'])
                        row['efficiency'] = 'pass' if result['passed']==result['label_count'] else 'fail'
                        if row['efficiency']=='fail':
                            row['efficiency_reason']='One or more printed comparisons exceeded tolerance.'
                    except Exception as exc:
                        row['efficiency']='fail'; row['efficiency_reason']=f'{type(exc).__name__}: {exc}'
                    try:
                        # Independently attempt Qmin and common-flow generation; failure here
                        # does not erase the numerical or efficiency result.
                        op = build_operating_points(pdf, number, data, points)
                        row['aligned_rows']=len(op['rows'])
                        row['qmin']='pass' if op['limits'] and all(r.get('qmin_estimate_m3_h') is not None for r in op['limits']) else 'fail'
                        if row['qmin']=='fail': row['qmin_reason']='Missing minimum-flow estimate.'
                    except Exception as exc:
                        row['qmin']='fail'; row['qmin_reason']=f'{type(exc).__name__}: {exc}'
                    # A preliminary pass requires both downstream checks to pass after
                    # successful extraction. It does not mean independent engineering
                    # validation.
                    row['status']='preliminary_pass' if row['efficiency']==row['qmin']=='pass' else 'needs_review'
            records.append(row)
            print(f"Page {number:3}/{len(doc)} | {row['pump_model']:15} | {row['status']}", flush=True)
            # STEP 4: Save after every page to preserve partial audit progress.
            # Rewrite the audit CSV after each completed page, preserving partial progress if
            # the process is interrupted.
            with (output/'catalogue_audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(row)); writer.writeheader(); writer.writerows(records)
    # After processing every page, aggregate statuses and stage counts from records. Include the
    # source SHA-256 and audit settings so runs can be compared fairly.
    report=dict(source_filename=pdf_path.name, source_sha256=hashlib.sha256(pdf).hexdigest(),
                total_pages=len(records), sampling_points=points, density_kg_m3=density,
                tolerance_pp=tolerance, status_counts=dict(Counter(r['status'] for r in records)),
                stage_counts={s:dict(Counter(r[s] for r in records)) for s in ('extraction','efficiency','qmin')},
                limitation='Software checks only; no independent visual validation or operating approval. No per-page Excel export tested.')
    (output/'catalogue_audit_summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2)); return records


# Command-line entry point: choose PDF, output folder, points, density and tolerance. Use a
# different output folder when keeping an earlier baseline.
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pdf',type=Path,default=Path('input/KSB_Etanorm_50Hz.pdf'))
    p.add_argument('--output',type=Path,default=Path('output/catalogue_audit'))
    p.add_argument('--points',type=int,default=40)
    p.add_argument('--density',type=float,default=1000.)
    p.add_argument('--tolerance',type=float,default=.3)
    a=p.parse_args()
    if not 2<=a.points<=1000 or not 0<a.density<float('inf') or not 0<a.tolerance<float('inf'):
        p.error('Invalid sampling, density or tolerance.')
    audit(a.pdf,a.output,a.points,a.density,a.tolerance)
