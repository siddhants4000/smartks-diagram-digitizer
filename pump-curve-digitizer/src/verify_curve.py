# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Verify the pilot head CSV against chart readings and flag Qmin.

The chart readings, Qmin path and tolerance are specific to the pilot.
No raw data are modified. The verification overlay is reconstructed from CSV
engineering values, not from the original extracted PDF vertices.
"""
from pathlib import Path
import csv
import json
import hashlib
import math
import argparse
import fitz
import numpy as np

# Approximate AI-assisted visual readings from unmarked page 22.
# Replace with independently read values if the human reviewer disagrees.
# PILOT REFERENCE: four approximate AI-assisted chart readings; not an independent human
# validation set. Values and comparison tolerance are manually chosen.
CHECKS = [(2, 39.8), (4, 38.8), (6, 36.5), (8, 30.3)]
HEAD_TOLERANCE_M = 0.3  # Proposed visual comparison tolerance, not OEM tolerance.
QMIN_PATH = 426       # Identified Qmin line on this exact PDF page.
QMIN_BUFFER = 0.05    # Conservative provisional classification band, m3/h.


# Input: coordinate and two known reference pairs. Output: linearly mapped scalar, used for both
# axis conversion and inverse conversion.
def map_coordinate(value, ticks):
    """Map linearly between two known reference points."""
    (a, b), (c, d) = ticks
    if a == c:
        raise ValueError('Calibration requires distinct coordinates.')
    # Use the ratio of distances between the reference positions to convert the coordinate to
    # the corresponding physical value.
    return b + (value - a) * (d - b) / (c - a)


# Input: engineering value and the original (PDF position, physical value) tick pairs. Output:
# PDF coordinate. Reverse each pair to reuse the forward mapping.
def inverse(value, ticks):
    """Convert an engineering value back into a PDF coordinate."""
    return map_coordinate(value, [[v, p] for p, v in ticks])


# Inputs: original PDF and folder holding the first extraction. Outputs: verification CSV,
# reviewed raw CSV, overlay and JSON report. This is specific to the historical 169 mm pilot.
def verify(pdf, folder):
    """Read exported CSV, check numerical and visual agreement, write audit files."""
    # Read saved calibration, then verify the file hash and pump configuration before comparing
    # numerical values.
    cfg = json.loads((folder / 'metadata.json').read_text(encoding='utf-8'))
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != cfg['source_sha256']:
        raise ValueError('PDF hash mismatch.')
    if (cfg['pump_model'], cfg['speed_rpm'], cfg['impeller_diameter_mm'], cfg['page']) != ('040-025-160', 2900, 169, 22):
        raise ValueError('This verification configuration is only for the pilot curve.')
    with (folder / 'head_curve.csv').open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    # Convert CSV strings to numeric arrays; confirm count, finiteness, strictly increasing flow
    # and source identity for every row.
    q = np.array([float(r['Q_m3_h']) for r in rows]); h = np.array([float(r['H_m']) for r in rows])
    if len(rows) != cfg['vertices'] or not np.isfinite(q).all() or not np.isfinite(h).all() or not (np.diff(q) > 0).all():
        raise ValueError('Missing, nonfinite or unordered points.')
    for r in rows:
        if any(str(r[k]) != str(cfg[k]) for k in ('pump_model','speed_rpm','impeller_diameter_mm','page','source_sha256')):
            raise ValueError('Inconsistent CSV identifiers.')
    checks = []
    # For each visual reference, check the requested flow is inside the extracted domain; do not
    # rely on NumPy's endpoint clamping for extrapolation.
    for flow, visual in CHECKS:
        if not q[0] <= flow <= q[-1]:
            raise ValueError('Check outside extracted domain.')
        # Linear interpolation between adjacent exported vertices, no extrapolation.
        # KEY CHECK: interpolate H from the raw exported curve at the reference flow, then
        # calculate absolute difference in metres for the provisional PASS/REVIEW decision.
        calculated = float(np.interp(flow, q, h))
        diff = abs(calculated - visual)
        checks.append({'Q_m3_h': flow, 'visual_H_m': visual, 'CSV_H_m': round(calculated, 4), 'absolute_difference_m': round(diff, 4), 'result': 'PASS' if diff <= HEAD_TOLERANCE_M else 'FAIL'})
    with (folder / 'verification_checks.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(checks[0])); writer.writeheader(); writer.writerows(checks)
    with fitz.open(pdf) as doc:
        page = doc[cfg['page'] - 1]
        # Use the manually identified Qmin line for this page, not a global operating limit. The
        # upper endpoint corresponds to the largest impeller in this pilot.
        line = page.get_drawings()[QMIN_PATH]['items']
        if len(line) != 1 or line[0][0] != 'l':
            raise ValueError('Qmin line does not match expected geometry.')
        # Upper end of Qmin line meets the largest impeller characteristic.
        endpoint = min(line[0][1:], key=lambda p: p.y)
        # Convert the Qmin endpoint back into physical flow and head and compare it with the
        # extracted head curve.
        qmin = map_coordinate(endpoint.x, cfg['x_ticks'])
        qmin_h = map_coordinate(endpoint.y, cfg['y_ticks'])
        if abs(float(np.interp(qmin, q, h)) - qmin_h) > HEAD_TOLERANCE_M:
            raise ValueError('Qmin endpoint is inconsistent with the head curve.')
        # Reconstruct plotted coordinates from the numerical CSV columns.
        # RECONSTRUCTED OVERLAY: convert saved engineering values back to PDF positions. This
        # tests the exported coordinates rather than just drawing raw vertices again.
        for x, y in list(zip(q, h))[::25] + [(q[-1], h[-1])]:
            p = fitz.Point(inverse(x, cfg['x_ticks']), inverse(y, cfg['y_ticks']))
            page.draw_circle(p, 1.7, color=(1, 0, 0), width=.8, overlay=True)
        page.draw_circle(endpoint, 3, color=(0, .6, .2), width=1.1, overlay=True)
        l, t, r, b = cfg['plot_bounds']
        page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), clip=fitz.Rect(l-35,t-15,r+32,b+24)).save(folder/'verification_overlay.png')
    # Preserve every raw data row. Classify only relative to the provisional Qmin buffer; being
    # above it is not full operating approval.
    counts = {'below_qmin': 0, 'qmin_boundary_review': 0, 'above_qmin': 0}
    for row, flow in zip(rows, q):
        status = 'below_qmin' if flow < qmin-QMIN_BUFFER else 'above_qmin' if flow > qmin+QMIN_BUFFER else 'qmin_boundary_review'
        counts[status] += 1
        row['Qmin_m3_h_est'] = round(qmin, 4)
        row['Qmin_classification'] = status
        # Above Qmin does not establish all other operating limits.
        row['verification_status'] = 'AI-assisted visual checks; independent human and power/efficiency checks pending'
    with (folder/'head_curve_reviewed.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    # Aggregate the visual residuals and record the preliminary status and remaining independent
    # checks.
    maxerr = max(r['absolute_difference_m'] for r in checks)
    report = {'source_document': cfg['document'], 'source_sha256': cfg['source_sha256'], 'page': cfg['page'], 'pump_model': cfg['pump_model'], 'speed_rpm': cfg['speed_rpm'], 'impeller_diameter_mm': cfg['impeller_diameter_mm'], 'date': '2026-12-04', 'point_count': len(rows), 'Qmin_est_m3_h': qmin, 'Qmin_path_index': QMIN_PATH, 'provisional_boundary_buffer_m3_h': QMIN_BUFFER, 'classification_counts': counts, 'visual_reference_method': 'Approximate AI-assisted reading of original unmarked chart at four labelled Q ticks; not independent human review', 'visual_check_tolerance_m': HEAD_TOLERANCE_M, 'max_visual_difference_m': maxerr, 'checks': checks, 'status': 'All preliminary visual comparisons passed' if all(r['result']=='PASS' for r in checks) else 'Review failed comparison(s)', 'remaining_checks': 'Human review of reconstructed overlay and chart readings; overall uncertainty assessment; matched power and efficiency consistency; full operating envelope.'}
    (folder/'verification_report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'Checked {len(rows)} points. Qmin estimate: {qmin:.3f} m3/h')
    for row in checks:
        print(f"Q={row['Q_m3_h']} | visual H={row['visual_H_m']:.1f} | CSV H={row['CSV_H_m']:.3f} | {row['result']}")
    print(f'Maximum visual difference: {maxerr:.4f} m (tolerance {HEAD_TOLERANCE_M} m)')
    print('Qmin classifications:', counts)
    print(report['status']); print('Independent human review and power/efficiency checks pending.')
    print('Saved verification files:', folder)


# Command-line entry point uses the pilot PDF and previously generated output folder by default.
if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', type=Path, default=root/'input'/'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--folder', type=Path, default=root/'output'/'pilot_169mm')
    args = parser.parse_args()
    verify(args.pdf, args.folder)
