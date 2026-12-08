# SMART-KS | Commented source for non-programmer review
# Diagram-based refactor: shared primitives live in src/diagrams.
# Pump interpretation and existing output contracts remain separate.

"""Recognise grid panels, calibrate axes and locate curve candidates.

This is a deliberately conservative detector for the tested KSB Etanorm layout.
No PDF filename, page number, curve index, pump size or tick coordinate is fixed.
Detection rules are layout assumptions, not universal PDF recognition.
All coordinates are PDF points; the PDF origin is at the top left.
"""
import re
import fitz
from .pump_pdf_reader import inspect_page
from .diagrams.grid import find_grid_panels as _grid_panels, match_ticks as _ticks
from .diagrams.axes import fit_linear_axis as _fit
from .diagrams.geometry import curve_candidates, draw_markers
from .diagrams.pdf import checked_page, preview_png


# Inputs: uploaded PDF bytes, one-based selected page, and requested overlay markers per curve.
# Outputs: recognised panel calibrations, candidate paths/diameters, source identity and PNG
# preview.
def detect_charts(pdf_bytes, page_number, marker_count=20):
    """Return candidates and an annotated page; do not export engineering data yet.

    STEP 1: Verify the text inspection identifies one supported pump chart.
    STEP 2: Find three stacked grid rectangles and their metric source labels.
    STEP 3: Calibrate each vertical axis and the shared horizontal flow axis.
    STEP 4: Find long, continuous left-to-right line paths within each grid.
    STEP 5: Render an overlay for human review of all detected candidates.
    """
    if not isinstance(marker_count, int) or not 2 <= marker_count <= 200:
        raise ValueError('Choose 2 to 200 preview markers per curve.')
    # Inspect the actual selected page, then stop if it is not a supported individual chart
    # candidate.
    metadata = inspect_page(pdf_bytes,page_number)
    if not metadata['candidate_individual_chart']:
        raise ValueError('Not a supported individual Etanorm chart candidate.')
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        page=checked_page(doc,page_number)
        # DATA SOURCE: get_drawings returns vector objects; get_text('words') returns positioned
        # text boxes. Both are needed for geometric recognition.
        drawings=page.get_drawings()
        words=page.get_text('words')
        grids=_grid_panels(drawings)
        # This detector expects three stacked grids with common left/right boundaries. Any
        # different layout fails explicitly rather than being assigned guessed axes.
        if len(grids)!=3:
            raise ValueError(f'Expected three distinct stacked grids; detected {len(grids)}.')
        if any(abs(g[0].x0-grids[0][0].x0)>1 or abs(g[0].x1-grids[0][0].x1)>1 for g in grids):
            raise ValueError('Grids do not share horizontal bounds.')
        # The Etanorm layout places H, NPSHR and P in stacked panels. Verify
        # each expected printed symbol and metric unit is actually nearby.
        # SUPPORTED SCHEMA: panel order and metric symbols/units are expected layout rules. The
        # actual label text and numerical tick values must be present in the source. This
        # snapshot predates the alternate NPSH3% label fix.
        specs=[('head','H','m'),('npsh','NPSHR','m'),('power','P','kW')]
        for (rect,_,_),(_,symbol,unit) in zip(grids,specs):
            # Read the text strip beside each detected plot, and verify that the printed symbol
            # and unit correspond to the expected panel.
            local=page.get_text(clip=fitz.Rect(max(0,rect.x0-85),rect.y0,rect.x0,rect.y1))
            if not re.search(r'(?<!\w)'+(r'NPSH\s*R' if symbol=='NPSHR' else symbol)+r'\s*\['+re.escape(unit)+r'\]',local):
                raise ValueError(f'Expected source label {symbol} [{unit}] not found beside its grid.')
        # Require Q [m³/h] from the page's actual labels; do not substitute a different flow
        # unit silently.
        flow_label=next((l for l in metadata['axis_labels'] if l['symbol']=='Q' and l['unit']=='m³/h'),None)
        if not flow_label:
            raise ValueError('Missing metric flow label Q [m³/h].')
        flow_fits=[]
        # Fit the two horizontal metric flow axes separately using their printed ticks, rather
        # than assuming the same scale without a check.
        for i in (0,2):
            rect,xs,_=grids[i]
            local=page.get_text(clip=fitz.Rect(rect.x0-5,rect.y1,rect.x1+5,rect.y1+12))
            if not re.search(r'Q\s*\[m³/h\]',local):
                raise ValueError('Cannot confirm metric flow label below grid.')
            flow_fits.append(_fit(_ticks(words,rect,xs,'x'),'x'))
        # Independently read the two printed flow axes and compare them.
        flow=flow_fits[0]
        # Compare both fitted flow axes at their two endpoints. If they disagree beyond 0.2% of
        # the span, reject the chart. NPSH still uses the shared flow calibration in this
        # version.
        if any(abs((flow['slope']-flow_fits[1]['slope'])*x+flow['intercept']-flow_fits[1]['intercept']) > .002*abs(flow['slope'])*(grids[0][0].width) for x in [grids[0][0].x0,grids[0][0].x1]):
            raise ValueError('Head and power flow calibrations disagree.')
        panels=[]; candidates=[]
        colors=[(.85,.15,.12),(.12,.35,.95),(.08,.65,.25)]
        for (rect,xs,ys),(kind,symbol,unit),color in zip(grids,specs,colors):
            # Fit this panel's vertical metric scale from the tick/grid associations and save
            # its actual printed label with the calibration.
            vertical=_fit(_ticks(words,rect,ys,'y'),'y')
            panels.append({'characteristic':kind,'source_label':next(l['source_label'] for l in metadata['axis_labels'] if l['symbol']==symbol and l['unit']==unit),'bounds_pdf':list(rect),'flow_calibration':flow,'vertical_calibration':vertical})
            # The curves in this booklet are made from many connected line
            # segments. Exclude grid lines, short labels, disconnected shapes
            # and paths that do not run monotonically from left to right.
            # CURVE CANDIDATE SEARCH: examine every drawing in the page. A long, wide polyline
            # contained within the panel is a candidate; no fixed drawing index is supplied.
            # Shared diagram geometry; pump-specific label association remains below.
            for i,points in curve_candidates(drawings,rect):
                # Read possible impeller diameter labels from positioned text near the panel.
                # Compare their centres to this path's endpoint in PDF coordinates.
                end=points[-1]
                labels=[]
                for w in words:
                    m=re.fullmatch(r'[øØ⌀](\d+(?:[.,]\d+)?)',w[4])
                    if m and rect.y0-10<=w[1]<=rect.y1+10:
                        distance=abs(end-fitz.Point((w[0]+w[2])/2,(w[1]+w[3])/2))
                        labels.append((distance,float(m.group(1).replace(',','.'))))
                labels.sort()
                # A nearby endpoint label is only a proposed association.
                # ASSOCIATION RULE: choose the nearest label only if it is within 23 PDF points
                # and sufficiently separated from the next candidate (over 3 points). Otherwise
                # retain None so numerical extraction refuses the ambiguous curve.
                diameter=labels[0][1] if labels and labels[0][0]<23 and (len(labels)==1 or labels[1][0]-labels[0][0]>3) else None
                # OUTPUT RECORD: capture the actual detected path index, original vertex count,
                # proposed diameter and calibrated endpoint flows. Marker count is not raw point
                # count.
                candidates.append({'characteristic':kind,'drawing_index':i,'vertices':len(points),'displayed_markers':min(marker_count,len(points)),'proposed_diameter_mm':diameter,'flow_start_m3_h':flow['slope']*points[0].x+flow['intercept'],'flow_end_m3_h':flow['slope']*end.x+flow['intercept']})
                # Display evenly distributed original vertices by index. This
                # controls the overlay only; it does not change the raw data.
                # OVERLAY ONLY: choose evenly distributed indices among existing vertices,
                # capped at the number of original vertices. Draw red head, blue NPSH or green
                # power markers, without modifying the extraction resolution.
                draw_markers(page,points,marker_count,color)
            page.draw_rect(rect,color=color,width=.8,overlay=True)
        preview=preview_png(page)
    return {'pdf_page':page_number,'sha256':metadata['sha256'],'panels':panels,'curve_candidates':candidates,'status':'candidate detection; manual review required; no final numerical export','preview_png':preview}
