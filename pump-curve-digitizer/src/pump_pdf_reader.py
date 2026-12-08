# SMART-KS | Commented source for non-programmer review
# Diagram-based refactor: shared primitives live in src/diagrams.
# Pump interpretation and existing output contracts remain separate.

"""Read the selected pump catalogue page, without digitising its curves.

Inputs: PDF file bytes and a 1-based PDF page number.
Outputs: page preview, source text, detected labels and pump metadata.
This module does not assume a specific filename, page, drawing index or axis
calibration. Recognition of metadata currently targets the KSB Etanorm layout.
"""
import hashlib
import re
import fitz  # PyMuPDF gives access to PDF text, drawings and page rendering.
from .diagrams.pdf import page_count, checked_page, preview_png


# Inputs: PDF bytes and a one-based PDF page number. Output: dictionary of candidate source
# information, text, preview PNG, warnings and source hash; no engineering curve values yet.
def inspect_page(pdf_bytes: bytes, page_number: int) -> dict:
    """Return source-derived information for one selected page.

    The returned metadata are candidates, not verified curve associations.
    Missing labels remain empty; no pump characteristics are invented.
    """
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        # STEP 1: PDF viewers count from 1, Python counts from 0.
        page = checked_page(doc,page_number)

        # STEP 2: Read the actual printed text and render the same page.
        # The preview is only for review; no pixel recognition is performed.
        # DATA SOURCE (TEXT): get_text retrieves selectable text embedded in the chosen page. It
        # does not perform OCR or read numbers from pixels.
        text = page.get_text()
        # Render the same page as PNG for the visual check. The 1.5 scale changes image size
        # only, not numerical extraction.
        preview = preview_png(page)
        # DATA SOURCE (GEOMETRY INVENTORY): count the PDF drawing paths; individual curve
        # recognition is performed in pump_chart_detector.py.
        drawings = page.get_drawings()
        count = len(doc)

    # STEP 3: Match known patterns in the text, not hardcoded pump values.
    # For example, a heading containing 'Etanorm 040-025-160, n = 2900 rpm'
    # yields the model and speed printed on that specific page. If a heading
    # does not match, leave those fields empty instead of guessing.
    # Collapse whitespace for heading matching. The following regular expression describes the
    # supported heading format, while model and speed values are read from the PDF.
    normalized = re.sub(r"\s+", " ", text)
    headings = re.findall(r"\b(Etanorm(?:[- ]RSY| SYT| V)?)\s+(\d{3}-\d{3}-\d{3}(?:\.\d+)?)\s*,\s*n\s*=\s*(\d+)\s*rpm\b", normalized, re.I)
    # Remove repeated identical matches. Only one distinct pump heading is accepted; multiple or
    # missing headings remain unresolved.
    headings = list(dict.fromkeys(headings))
    series, model, rpm = headings[0] if len(headings) == 1 else (None, None, None)
    # Find printed figure and edition patterns and retain distinct matches. They are candidates,
    # not verified bibliographic selections.
    figures = list(dict.fromkeys(re.findall(r"\bK\d+(?:[./]\d+)+\b", text)))
    editions = list(dict.fromkeys(re.findall(r"\b\d{4}\.\d+/\d+-[A-Z]{2}\b", text)))

    # STEP 4: Read printed axis symbols and their units. NPSH may be split
    # across two PDF text lines; whitespace is therefore allowed in its name.
    # These are observed text labels, NOT calibrated axes or identified curves.
    labels = []
    # Read axis symbols and bracketed units from actual PDF text. This snapshot supports
    # NPSH/NPSHR spelling only; the later NPSH3% update is separate.
    for match in re.finditer(r"(?<!\w)(NPSH\s*R?|[QHPη])\s*\[([^\]\n]+)\]", text):
        # Remove whitespace from the symbol for comparison, while retaining the entire original
        # printed source_label (including line breaks).
        symbol = "".join(match.group(1).split())
        unit = match.group(2).strip()
        item = {"source_label": match.group(0), "symbol": symbol, "unit": unit}
        # Keep one entry for each symbol/unit pair. Multiple unit systems (metric and imperial)
        # can appear in the same chart.
        if not any(x["symbol"] == symbol and x["unit"] == unit for x in labels):
            labels.append(item)
    # Diameter labels may appear on more than one graph. List unique values;
    # do not imply that each diameter has every characteristic.
    # Extract numeric diameter labels following the diameter symbol, normalise decimal commas
    # and remove duplicates. A label alone does not prove a curve association.
    diameters = sorted({float(x) for x in re.findall(r"[øØ⌀]\s*(\d+(?:[.,]\d+)?)", text.replace(",", "."))}, reverse=True)
    symbols = {item["symbol"] for item in labels}
    # Classify a page as a supported candidate only if one heading, required Q/H/P labels and
    # diameter text exist. Geometry is checked later.
    candidate = len(headings) == 1 and {"Q", "H", "P"}.issubset(symbols) and bool(diameters)
    warnings = []
    if not candidate:
        warnings.append("No unambiguous supported Etanorm individual characteristic heading and labels detected. This may be an overview, selection map, scanned page or another format.")
    if len(headings) > 1:
        warnings.append("Multiple pump headings detected; automatic assignment is not supported yet.")
    if not text.strip():
        warnings.append("No selectable text found. OCR and image-based extraction are not implemented.")
    # STEP 5: Keep the exact source identity so later extraction results can
    # be traced to this particular file, even when two files share a name.
    # OUTPUT: source metadata dictionary, including a SHA-256 fingerprint of the uploaded file
    # and exact page number for traceability.
    return {
        "pdf_page": page_number, "page_count": count,
        "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "series": series, "model": model, "speed_rpm": int(rpm) if rpm else None,
        "figure_candidates": figures, "edition_candidates": editions,
        "diameter_labels_mm": diameters, "axis_labels": labels,
        "drawing_paths": len(drawings), "candidate_individual_chart": candidate,
        "warnings": warnings, "source_text": text, "preview_png": preview,
    }
