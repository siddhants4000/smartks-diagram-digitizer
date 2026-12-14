"""Inventory vector paths and displayed raster images on a selected PDF page.

This is evidence for diagram selection, not automatic chart classification.
Logos and photos are images too, and a raster chart may share a page with
vector text, borders or other drawings. Review the selected image/region.
"""
import hashlib
import math
import fitz
from .pdf import checked_page, preview_png


def inspect_content(pdf_bytes, page_number, min_page_fraction=0.05):
    """Return page evidence, original candidate image bytes and a review PNG.

    Inputs: PDF bytes, one-based page, minimum visible image area fraction.
    Output: metadata dictionary, images dictionary and annotated PNG bytes.
    Image positions are PDF points; native image dimensions are pixels.
    """
    if not math.isfinite(min_page_fraction) or not 0 < min_page_fraction <= 1:
        raise ValueError('Image area fraction must be in (0, 1].')
    images = {}; records = []
    with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
        page = checked_page(doc, page_number)
        # Read drawing instructions before adding any review annotations.
        drawings = page.get_drawings()
        displayed = page.get_image_info(xrefs=True)
        # PyMuPDF returns unrotated coordinates; derotate the visible page bounds.
        bounds = page.rect * page.derotation_matrix
        for i, info in enumerate(displayed, 1):
            rect = fitz.Rect(info['bbox'])
            fraction = (rect & bounds).get_area() / bounds.get_area()
            # This is a tunable size heuristic, not proof that an image is a chart.
            candidate = fraction >= min_page_fraction
            xref = int(info['xref']); width = int(info['width']); height = int(info['height'])
            a,b,c,d,_,_ = info['transform']
            # The affine basis gives the displayed width/height along image axes.
            # 72 PDF points = one inch. Native pixels / displayed inches = DPI.
            w_pt, h_pt = math.hypot(a,b), math.hypot(c,d)
            record = dict(image_id=i, xref=xref, width_px=width, height_px=height,
                          bbox_pdf=list(rect), transform_pdf=list(info['transform']),
                          page_area_fraction=round(fraction,6),
                          effective_dpi_x=round(72*width/w_pt,2) if w_pt else None,
                          effective_dpi_y=round(72*height/h_pt,2) if h_pt else None,
                          candidate=candidate, native_file=None, image_sha256=None,
                          extraction_note='Not selected by area heuristic')
            if candidate:
                # Native extraction avoids resizing or rendering a low-quality screenshot.
                # Inline images may have xref=0; do not silently substitute rendered pixels.
                if xref:
                    obj = doc.extract_image(xref)
                    if obj and obj.get('image'):
                        data = obj['image']; name = f'image_{i:02d}.{obj["ext"]}'
                        images[name] = data
                        record.update(native_file=name,image_sha256=hashlib.sha256(data).hexdigest(),
                                      extraction_note='Native image extracted; transparency mask not composited' if obj.get('smask') else 'Native image extracted')
                    else: record['extraction_note'] = 'Native image retrieval failed'
                else: record['extraction_note'] = 'Inline or unresolved image; native export not implemented'
            records.append(record)
        # Separate page-level evidence from chart-level interpretation.
        candidates = [r for r in records if r['candidate']]
        if candidates and drawings: evidence = 'vector paths and large raster candidates'
        elif candidates: evidence = 'large raster candidates; no vector paths'
        elif drawings: evidence = 'vector paths; no large raster candidates'
        else: evidence = 'no vector paths or large raster candidates detected'
        for r in candidates:
            rect = fitz.Rect(r['bbox_pdf']) & bounds
            page.draw_rect(rect,color=(.85,.15,.1),width=1.2,overlay=True)
            page.insert_text(fitz.Point(rect.x0+3,rect.y0+10),f'Image {r["image_id"]}',fontsize=8,color=(.85,.15,.1))
        meta = dict(pdf_page=page_number,page_count=len(doc),source_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
                    vector_paths=len(drawings),displayed_images=len(records),large_image_candidates=len(candidates),
                    min_page_fraction=min_page_fraction,page_evidence=evidence,images=records,
                    limitation='Page evidence only; image size does not establish chart identity. Small charts, inline images, clipped/rotated images or mixed chart regions require review. No curves digitised.')
        return meta, images, preview_png(page)
