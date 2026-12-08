# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Digitise one continuous PDF polyline using two linear ticks per axis.

The extraction functions are independent of manufacturer. The PILOT settings
below are manually identified for one chart; they are not a universal detector.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import math
import fitz

# Chart-specific settings, checked against the original page and SI gridlines.
# PILOT CONFIGURATION: these values were manually selected from the exact KSB page 22 PDF. The
# dictionary is NOT automatically read from an arbitrary chart. Unknown source conditions are
# kept as configured, not inferred.
PILOT = {
    "manufacturer": "KSB", "product_series": "Etanorm",
    "pump_model": "040-025-160", "frequency_Hz": 50, "speed_rpm": 2900,
    "impeller_diameter_mm": 169, "impeller_form": "Form A 01 AN 1528",
    "poles": None, "fluid_temperature_degC": None,
    "reference_density_kg_m3": 1000, "max_kinematic_viscosity_mm2_s": 20,
    "fluid": "reference liquid; exact fluid and temperature not specified",
    "impeller_material_basis": "cast iron or bronze (booklet p.4)",
    "document": "1311.45/12-EN", "page": 22, "figure": "K1311.452/14/2",
    "source_url": "https://live-commerce-proxy-e2e-sales.ksb.com/rest/v2/ksb/users/anonymous/odata/disfile?application=PDF&checksum=3edebf6257b72d2c563ccbccfca688b48dc7957df1954231089ee377162b2a76&documentNumber=1311.45&documentPart=EN&documentType=YTO&documentVersion=12&extension=PDF&mimetype=application%2Fpdf&salesOrg=1000",
    "access_date": "2026-12-04", "path_index": 402,
    "expected_segments": 676,
    "source_sha256": "9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38",
    "x_ticks": [[119.77610778808594, 0], [421.27703857421875, 8]],
    "y_ticks": [[373.7143859863281, 10], [197.1412353515625, 40]],
    "x_checks": [[195.1449, 2], [270.5137, 4], [345.9082, 6]],
    "y_checks": [[314.8567, 20], [255.9990, 30]],
    "plot_bounds": [119.7761, 185.3697, 477.8165, 373.7144],
    "x_name": "Q_m3_h", "y_name": "H_m",
    "verification_status": "preliminary; operating limits and independent reading pending",
}


# Inputs: a PDF x or y coordinate and two pairs (PDF position, known engineering value). Output:
# a scalar in the tick's units. This is the reusable straight-line calibration function.
def calibrate(coordinate, ticks):
    """Map a PDF coordinate to a physical value using two known linear ticks."""
    (p1, v1), (p2, v2) = ticks
    if p1 == p2 or v1 == v2:
        raise ValueError("Calibration ticks must be distinct.")
    # KEY EQUATION: physical value = first tick value + fraction of PDF distance times physical
    # tick interval. The sign of the denominator handles the PDF vertical axis pointing
    # downwards.
    return v1 + (coordinate - p1) * (v2 - v1) / (p2 - p1)


# Input: a PyMuPDF drawing object. Output: an ordered list of PDF Point objects including the
# first start and every segment end. Reject unsupported or disconnected geometry.
def vertices(drawing):
    """Read every vertex of a connected, left-to-right PDF polyline.

    Refuse other drawing commands or disconnected paths rather than silently
    connecting separate curves. The first start point is included exactly once.
    """
    # Each drawing's items describe its geometric commands; 'l' denotes a straight line segment.
    # A curve here is encoded as many connected short segments.
    items = drawing['items']
    if not items or any(item[0] != 'l' for item in items):
        raise ValueError('Expected a polyline consisting only of line segments.')
    # Include the first start only once, then append the endpoint of each segment; n segments
    # yield n+1 vertices.
    points = [items[0][1]]
    for _, start, end in items:
        # A gap larger than the small PDF-coordinate tolerance indicates a disconnected path. Do
        # not join separate strokes into a fabricated curve.
        if abs(points[-1] - start) > 1e-4:
            raise ValueError('Disconnected drawing path.')
        points.append(end)
    # Flow must increase strictly from left to right for later one-dimensional interpolation.
    if any(b.x <= a.x for a, b in zip(points, points[1:])):
        raise ValueError('Expected strictly increasing horizontal coordinates.')
    return points


# Inputs: PDF path, output directory, and the manually inspected configuration. Outputs:
# head_curve.csv, overlay.png and metadata.json. Does not support other charts without
# reconfiguration.
def extract(pdf, out, cfg):
    """Read one configured curve, export raw vertices and render an overlay."""
    # Hash the actual PDF bytes and compare with the inspected edition. Drawing indices may
    # change when the PDF changes, even if its filename is identical.
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if digest != cfg['source_sha256']:
        raise ValueError('Different PDF file; confirm the chart and calibration before reuse.')
    out.mkdir(parents=True, exist_ok=True)
    with fitz.open(pdf) as doc:
        # Read the configured page and select its manually identified head drawing. Index is
        # zero-based; page number is one-based.
        page = doc[cfg['page'] - 1]
        drawing = page.get_drawings()[cfg['path_index']]
        if len(drawing['items']) != cfg['expected_segments']:
            raise ValueError('Drawing path changed; inspect before extracting.')
        # DATA SOURCE: retrieve actual line vertices before converting them into engineering
        # units.
        pts = vertices(drawing)
        # Compare every vertex to the manually calibrated plot bounds to reject an unrelated
        # drawing path.
        left, top, right, bottom = cfg['plot_bounds']
        if any(not (left-.01 <= p.x <= right+.01 and top-.01 <= p.y <= bottom+.01) for p in pts):
            raise ValueError('Curve extends outside the calibrated plot.')
        # Additional printed grid ticks are reference checks independent of the two ticks used
        # in the linear mapping. The maximum residual is not total digitisation uncertainty.
        xerr = max(abs(calibrate(p,cfg['x_ticks'])-v) for p,v in cfg['x_checks'])
        yerr = max(abs(calibrate(p,cfg['y_ticks'])-v) for p,v in cfg['y_checks'])
        if xerr > .01 or yerr > .01:
            raise ValueError('Independent gridline calibration check failed.')
        # Half the plotted line width expressed in axis units: resolution proxy,
        # NOT a validated uncertainty or the manufacturer rating tolerance.
        half_width = drawing['width']/2
        dx = abs(calibrate(half_width,cfg['x_ticks'])-calibrate(0,cfg['x_ticks']))
        dy = abs(calibrate(half_width,cfg['y_ticks'])-calibrate(0,cfg['y_ticks']))
        rows = []
        keys = ['manufacturer','product_series','pump_model','frequency_Hz','speed_rpm',
                'impeller_diameter_mm','impeller_form','poles','fluid','fluid_temperature_degC',
                'reference_density_kg_m3','max_kinematic_viscosity_mm2_s','impeller_material_basis',
                'document','page','figure','source_url','access_date','path_index','source_sha256',
                'verification_status']
        meta = {k: cfg[k] for k in keys}
        # DATA GENERATION: for every raw vertex, convert x to Q (m³/h) and y to H (m), round
        # exported values to six decimals and preserve original PDF coordinates and source
        # identity.
        for i,p in enumerate(pts,1):
            rows.append({**meta, 'point_id': i, cfg['x_name']: round(calibrate(p.x,cfg['x_ticks']),6),
                         cfg['y_name']: round(calibrate(p.y,cfg['y_ticks']),6),
                         'pdf_x': p.x, 'pdf_y': p.y,
                         'extraction_method': 'PDF vector polyline vertices; linear calibration',
                         'operating_limit_status': 'Qmin not applied; not approved operating data'})
        # The dictionary keys define the CSV columns. The numerical rows are written without
        # deleting low-flow points.
        with (out/'head_curve.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        # Overlay sampled markers on the original page for human curve-ID review.
        # Do not save any modification to the source PDF.
        # The overlay uses every 25th raw vertex and the final vertex for visual clarity. Marker
        # count is fixed in this historical script and does not determine CSV size.
        for p in pts[::25] + [pts[-1]]:
            page.draw_circle(p, 1.7, color=(1,0,0), width=.8, overlay=True)
        page.get_pixmap(matrix=fitz.Matrix(2.5,2.5),clip=fitz.Rect(left-35,top-15,right+32,bottom+24)).save(out/'overlay.png')
        # Record calibration, version, counts and graphical line-width proxy so the extraction
        # is reproducible.
        report = {**cfg,'pymupdf_version':fitz.VersionBind,'vertices':len(pts),
                  'max_grid_check_error_x_m3_h':xerr,'max_grid_check_error_y_m':yerr,
                  'half_stroke_width_x_m3_h':dx,'half_stroke_width_y_m':dy,
                  'accuracy_note':'Half-stroke is a graphical resolution proxy only; independent curve reading pending.',
                  'operating_limits':'Raw plotted geometry includes low-flow points below Qmin. Do not use as valid operating envelope.'}
        (out/'metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f"Extracted {len(rows)} vector points")
    print(f"Flow range: {rows[0][cfg['x_name']]:.3f} to {rows[-1][cfg['x_name']]:.3f} m3/h")
    print(f"Head: {rows[0][cfg['y_name']]:.3f} to {rows[-1][cfg['y_name']]:.3f} m (endpoints)")
    print(f"Grid check: max errors {xerr:.6f} m3/h, {yerr:.6f} m")
    print('Status: preliminary; Qmin and independent visual verification pending')
    print('Saved:',out)


# Command-line entry point: --pdf and --out change file locations, but the configuration and
# selected page are still fixed to the pilot.
if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',type=Path,default=root/'input'/'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--out',type=Path,default=root/'output'/'pilot_169mm')
    args=parser.parse_args()
    extract(args.pdf,args.out,PILOT)
