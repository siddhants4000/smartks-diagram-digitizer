# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Find printed efficiency markings and verify against extracted head/power.

This module handles the tested KSB Etanorm layout, not arbitrary charts.
No page numbers, drawing indices, label values or diameters are preconfigured.
It refuses incomplete or ambiguous matches. A PASS is a preliminary internal
consistency check, not an independent measurement or an operating approval.
"""
from collections import Counter
import hashlib
import re
import fitz
import numpy as np
from .pump_numerical_extractor import G


# Inputs: same uploaded PDF, one-based page, numerical extraction result and comparison
# tolerance in percentage points. Output: actual printed efficiency comparisons, JSON-ready
# summary and annotated PNG.
def verify_efficiency_labels(pdf_bytes, page_number, result, tolerance_pp=0.3):
    """Return printed label checks and an annotated PNG for the same extraction.

    Inputs: original PDF bytes, 1-based page number, Step 12 numerical result,
    and proposed comparison tolerance in percentage points. Density is taken
    from the confirmed numerical extraction settings, never assumed here.
    """
    # Read the density confirmed for numerical extraction; require a positive finite value and
    # confirm PDF/page identity so comparisons cannot use a different source.
    meta = result['metadata']
    density = meta['assumed_density_kg_m3']
    if density is None or density <= 0 or not np.isfinite(density):
        raise ValueError('Enable calculated efficiency and confirm density first.')
    if not np.isfinite(tolerance_pp) or tolerance_pp <= 0:
        raise ValueError('Tolerance must be positive and finite.')
    if meta['source_sha256'] != hashlib.sha256(pdf_bytes).hexdigest() or meta['pdf_page'] != page_number:
        raise ValueError('Numerical result does not match this PDF and page.')
    # Find the detected head panel and actual printed efficiency symbol/unit. This snapshot
    # requires the expected η [%] source text.
    panel = next(p for p in meta['panels'] if p['characteristic'] == 'head')
    bounds = fitz.Rect(panel['bounds_pdf'])
    source_label = next((a['source_label'] for a in meta['original_axis_labels'] if a['symbol']=='η' and a['unit']=='%'), None)
    if source_label is None:
        raise ValueError('Printed efficiency symbol and percent unit not found.')

    # STEP 1: Group the raw head and power curves by their already-reviewed
    # impeller diameter. Keep the original coordinates for geometric matching.
    curves = {}
    # Group original head and power records by impeller diameter. Keep Q, engineering value, PDF
    # x and PDF y together for both numerical interpolation and geometric matching.
    for kind, value_key in [('head','head_m'), ('power','pump_power_kW')]:
        rows = result['raw'][kind]
        for diameter in sorted({r['impeller_diameter_mm'] for r in rows}):
            group = [r for r in rows if r['impeller_diameter_mm']==diameter]
            # Validate finite arrays and strictly increasing flow before using them. Raw
            # vertices are used, not the user-selected sampled resolution.
            a = np.array([[r['flow_m3_h'],r[value_key],r['pdf_x'],r['pdf_y']] for r in group])
            if not np.isfinite(a).all() or not np.all(np.diff(a[:,0])>0):
                raise ValueError('Invalid raw curve.')
            curves[kind,diameter] = a
    rows = []
    seen_spans = set()
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page = doc[page_number-1]
        text = page.get_text()
        # STEP 2: In this layout the printed efficiency values occur between
        # Qmin and the efficiency axis/unit label in the text stream. Use this
        # independent inventory to detect missing or duplicated label matches.
        # DATA SOURCE (INVENTORY): extract the text block between Qmin and η [%] as an
        # independent list of all expected printed numeric labels for this layout. This layout
        # rule may reject other valid charts.
        block = re.search(r'Qmin\s*\n(.*?)\nη\s*\[%\]',text,re.S)
        if not block:
            raise ValueError('Unsupported efficiency text layout; manual review required.')
        # Retain repeated labels, because two different efficiency ticks can legitimately
        # display the same number.
        expected = [s.strip() for s in block[1].splitlines() if s.strip()]
        numeric = r'\d+(?:[.,]\d+)?'
        if not expected or not all(re.fullmatch(numeric,s) for s in expected):
            raise ValueError('Cannot establish complete printed efficiency label inventory.')
        # DATA SOURCE (POSITION): retrieve text spans with bounding boxes. These allow each
        # printed number to be associated with its short vector tick.
        spans = [s for b in page.get_text('dict')['blocks'] if 'lines' in b
                 for line in b['lines'] for s in line['spans']]

        # STEP 3: A short line crossing a head curve is a possible efficiency
        # tick. A numeric text span must sit next to its upper-right endpoint.
        # These layout tolerances are in PDF points, not engineering units.
        # Inspect every drawing path. A single line of length 3–6 PDF points whose midpoint is
        # in the head panel is a potential efficiency tick.
        for index, path in enumerate(page.get_drawings()):
            items = path['items']
            if len(items)!=1 or items[0][0]!='l':
                continue
            _, a, b = items[0]
            mid = (a+b)/2
            if not bounds.contains(mid) or not 3 < abs(a-b) < 6:
                continue
            r = path['rect']
            # Find numeric text immediately beside the candidate tick using source-specific
            # geometric tolerances. Reject ambiguous matches and labels already used.
            matches = [(i,s) for i,s in enumerate(spans)
                       if re.fullmatch(numeric,s['text'].strip())
                       and abs(s['bbox'][0]-r.x1)<.2
                       and abs(s['bbox'][3]-r.y0)<1]
            if not matches:
                continue
            if len(matches)!=1 or matches[0][0] in seen_spans:
                raise ValueError('Ambiguous efficiency label/tick match.')
            sid, span = matches[0]
            printed = span['text'].strip()
            # Read the actual published percentage from the matched text. This is source data,
            # not a calculated efficiency or a hardcoded label list.
            eta = float(printed.replace(',','.'))
            if not 0<=eta<=100:
                raise ValueError('Nonphysical printed efficiency candidate.')

            # STEP 4: Assign the tick to the closest detected head curve at
            # the tick's x position. Require a small residual and separation
            # from the next closest curve; do not use efficiency agreement
            # itself to choose an association (that would bias verification).
            # GEOMETRIC ASSOCIATION: at the tick's PDF x coordinate, interpolate each candidate
            # head path's PDF y and compute its distance to the tick midpoint. Choose by
            # geometry, not by agreement with calculated efficiency.
            distances = sorted((abs(float(np.interp(mid.x,xy[:,2],xy[:,3]))-mid.y),d)
                for (kind,d),xy in curves.items() if kind=='head' and xy[0,2]<=mid.x<=xy[-1,2])
            # Require the nearest curve to be close enough and sufficiently distinct from the
            # next curve; stop if an impeller association is ambiguous.
            if not distances or distances[0][0]>.5 or (len(distances)>1 and distances[1][0]-distances[0][0]<2):
                raise ValueError(f'Ambiguous head curve at efficiency tick {index}.')
            distance, diameter = distances[0]
            calibration = panel['flow_calibration']
            # KEY FLOW CALCULATION: map the tick midpoint's PDF x coordinate through the
            # detected flow calibration. This is where the manufacturer's discrete efficiency
            # label applies.
            q = float(calibration['slope']*mid.x+calibration['intercept'])
            h,p = curves['head',diameter],curves['power',diameter]
            # Require this flow to lie inside both raw head and power domains for the same
            # impeller; no extrapolation.
            if not max(0,h[0,0],p[0,0])<=q<=min(h[-1,0],p[-1,0]):
                raise ValueError('Efficiency tick lies outside shared head/power flow range.')

            # STEP 5: Evaluate head and shaft power at exactly the printed
            # tick flow. Convert flow to m³/s and power to W for rho*g*Q*H/P.
            # Interpolate raw H (m) and P (kW) at exactly the printed tick flow.
            head = float(np.interp(q,h[:,0],h[:,1]))
            power = float(np.interp(q,p[:,0],p[:,1]))
            if power<=0 or head<0:
                raise ValueError('Invalid head or power for efficiency calculation.')
            # KEY EFFICIENCY CALCULATION: convert Q to m³/s and P to watts, then calculate
            # 100*rho*g*Q*H/P under the confirmed shaft-input interpretation.
            calculated = float(100*density*G*(q/3600)*head/(power*1000))
            # Compare the calculated percentage to the printed percentage using absolute
            # percentage-point difference, not relative percent error.
            difference = abs(calculated-eta)
            # DATA ROW: preserve printed text, geometric association residual, PDF coordinates,
            # H/P inputs, published and calculated percentages, tolerance and PASS/FAIL status.
            rows.append(dict(source_filename=meta['source_filename'],source_sha256=meta['source_sha256'],
                pdf_page=page_number,pump_model=meta['pump_model'],speed_rpm=meta['speed_rpm'],
                impeller_diameter_mm=diameter,source_label=source_label,printed_text=printed,
                tick_drawing_index=index,pdf_x=float(mid.x),pdf_y=float(mid.y),
                label_x0=span['bbox'][0],label_y0=span['bbox'][1],
                association_residual_pdf_pt=float(distance),flow_m3_h=q,head_m=head,pump_power_kW=power,
                density_kg_m3=density,published_efficiency_pct=eta,calculated_efficiency_pct=calculated,
                absolute_difference_pp=difference,tolerance_pp=tolerance_pp,
                result='PASS' if difference<=tolerance_pp else 'FAIL',
                data_origin='printed PDF label and geometric tick; calculated from raw head/power',
                verification_status='preliminary internal consistency; independent review pending'))
            seen_spans.add(sid)
        # STEP 6: Check completeness BEFORE exporting. Every printed label
        # must be accounted for, including repeated values on different ticks.
        # COMPLETENESS CHECK: compare multisets of matched and expected label text, counting
        # repeated values. Missing or duplicate labels cannot silently pass.
        if Counter(r['printed_text'] for r in rows)!=Counter(expected):
            raise ValueError(f'Incomplete efficiency detection: matched {len(rows)} of {len(expected)} printed labels.')
        # Require at least one printed efficiency marking for each detected head diameter.
        if {r['impeller_diameter_mm'] for r in rows}!={d for kind,d in curves if kind=='head'}:
            raise ValueError('Efficiency marks do not cover all detected head curves.')
        # Annotate a fresh PDF view in memory. Source file is never modified.
        # Draw the actual tick positions in blue for PASS or red for FAIL, then render an
        # annotated preview. This does not create additional published labels or alter the
        # source PDF on disk.
        for row in rows:
            page.draw_circle(fitz.Point(row['pdf_x'],row['pdf_y']),2.5,
                color=(0.05,0.35,0.95) if row['result']=='PASS' else (0.9,0.15,0.1),width=.65)
        preview = page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False).tobytes('png')
    # Sort by decreasing impeller diameter then increasing flow and summarise actual count,
    # passes and maximum difference. Results are internal consistency checks only.
    rows.sort(key=lambda r:(-r['impeller_diameter_mm'],r['flow_m3_h']))
    report = dict(label_count=len(rows),passed=sum(r['result']=='PASS' for r in rows),
        max_difference_pp=max(r['absolute_difference_pp'] for r in rows),tolerance_pp=tolerance_pp,
        density_kg_m3=density,source_sha256=meta['source_sha256'],pdf_page=page_number,
        status='preliminary internal consistency; independent review pending',
        method='geometry-based tick and printed-label association; no hardcoded path indices')
    return {'rows':rows,'report':report,'preview_png':preview}
