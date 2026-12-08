"""Read and display connected vector paths without component-specific meanings."""
import fitz
import numpy as np


def polyline_vertices(drawing):
    """Return the first segment start plus each endpoint (N+1 vertices).

    Reject disconnected or non-line commands, rather than joining shapes or
    approximating Bezier curves without the user's knowledge.
    """
    items=drawing['items']
    if not items or any(item[0]!='l' for item in items):
        raise ValueError('Detected path is not a line-segment polyline.')
    if any(abs(a[2]-b[1])>.01 for a,b in zip(items,items[1:])):
        raise ValueError('Detected path is disconnected.')
    # KEY RAW DATA SOURCE: original PDF positions, not image pixels.
    return [items[0][1]]+[item[2] for item in items]


def curve_candidates(drawings, rect, min_segments=100, min_width_fraction=.1):
    """Yield (path index, points) for continuous increasing-x curve candidates.

    Filters are layout heuristics. Candidate paths still require identity
    review or a component-specific association rule.
    """
    bounds=fitz.Rect(rect.x0-1,rect.y0-1,rect.x1+1,rect.y1+1)
    for index,drawing in enumerate(drawings):
        r=drawing['rect']
        if len(drawing['items'])<min_segments or r.width<min_width_fraction*rect.width or not (r in bounds):
            continue
        try: points=polyline_vertices(drawing)
        except ValueError: continue
        # A unique y for each increasing x is required for interpolation.
        if any(b.x<=a.x for a,b in zip(points,points[1:])): continue
        yield index,points


def marker_indices(vertex_count, requested):
    """Choose evenly spaced original vertex indices; leave raw points intact."""
    return np.linspace(0,vertex_count-1,min(requested,vertex_count),dtype=int)


def draw_markers(page, points, count, color):
    """Draw chosen original vertices on a temporary PDF page for review."""
    for j in marker_indices(len(points),count):
        page.draw_circle(points[j],1.6,color=color,width=.65,overlay=True)
