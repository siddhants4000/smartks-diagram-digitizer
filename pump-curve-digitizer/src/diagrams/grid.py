"""Recognise conventional rectangular vector grids and their printed tick labels."""
import re
from collections import defaultdict
import fitz

# Input: all PyMuPDF drawing objects from one page. Output: list of (plot rectangle, vertical
# grid x positions, horizontal grid y positions), sorted top to bottom.
def find_grid_panels(drawings):
    """Repeated long vertical grid lines share their top and bottom positions.

    Group these lines by their extent, then use their leftmost and rightmost
    positions to determine the plot rectangle. Short ticks are ignored.
    """
    # Group nearly vertical single-segment strokes by their top/bottom PDF positions; rounding
    # to 0.1 PDF point allows small drawing-coordinate differences.
    groups = defaultdict(list)
    for drawing in drawings:
        r = drawing['rect']
        # A single stroke thinner than 0.1 PDF point and taller than 40 points is treated as a
        # possible vertical grid line. These are layout heuristics, not manufacturer
        # specifications.
        if len(drawing['items']) == 1 and r.width < .1 and r.height > 40:
            groups[(round(r.y0, 1), round(r.y1, 1))].append(r)
    panels = []
    for group in groups.values():
        # Require enough distinct vertical grid lines and plot width; use the outermost x
        # positions to form the candidate rectangle.
        xs = sorted(set(r.x0 for r in group))
        if len(xs) < 8 or xs[-1] - xs[0] < 150:
            continue
        rect = fitz.Rect(xs[0], group[0].y0, xs[-1], group[0].y1)
        # Collect horizontal strokes spanning the same left/right edges, within the candidate
        # vertical extent. Require at least five horizontal grid positions.
        ys = sorted(set(d['rect'].y0 for d in drawings
                        if len(d['items']) == 1 and d['rect'].height < .1
                        and abs(d['rect'].x0 - rect.x0) < 1
                        and abs(d['rect'].x1 - rect.x1) < 1
                        and rect.y0 - .1 <= d['rect'].y0 <= rect.y1 + .1))
        if len(ys) >= 5:
            panels.append((rect, xs, ys))
    return sorted(panels, key=lambda p: p[0].y0)


# Inputs: positioned PDF words, candidate plot rectangle, grid-line coordinates, and axis
# selector ('x' or 'y'). Output: unique pairs of (PDF grid coordinate, printed number).
def match_ticks(words, rect, grid, axis):
    """Match printed numeric text to the closest actual grid line.

    Text boxes are slightly offset from the precise line they label. Snapping
    to the vector grid avoids using the text-box centre as the calibration.
    Only numbers immediately left of, or below, the plot are considered.
    """
    pairs = []
    for x0, y0, x1, y1, text, *_ in words:
        # Only standalone signed integer/decimal text is a candidate tick value; decimal commas
        # are accepted later.
        if not re.fullmatch(r'-?\d+(?:[.,]\d+)?', text):
            continue
        # For the horizontal axis, restrict numbers to the strip below the graph. For the
        # vertical axis, restrict numbers to the strip on the left. This avoids most secondary
        # unit labels.
        if axis == 'x':
            if not (rect.y1 <= y0 <= rect.y1 + 10 and rect.x0-4 <= (x0+x1)/2 <= rect.x1+4):
                continue
            pos = (x0+x1)/2
        else:
            if not (0 <= rect.x0-x1 <= 18 and rect.y0-4 <= (y0+y1)/2 <= rect.y1+4):
                continue
            pos = (y0+y1)/2
        # KEY ASSOCIATION: snap the centre of the printed number's text box to the nearest
        # actual vector grid line if within 2.5 PDF points. The fitted coordinate is the grid
        # line, not the text centre.
        nearest = min(grid, key=lambda v: abs(v-pos))
        if abs(nearest-pos) <= 2.5:
            pairs.append((float(nearest), float(text.replace(',', '.'))))
    return sorted(set(pairs))

