# SMART-KS | Commented source for non-programmer review
# Original executable code retained. Added comments explain data origin,
# inputs, outputs, engineering calculations and review assumptions.

"""Inspect a PDF page for vector drawing paths and image resources."""
from pathlib import Path
import argparse
import fitz


# Purpose: list PDF drawing objects for a selected page, not determine their physical meaning.
# Inputs: file path and one-based page. Output: printed inventory; no data file is written.
def inspect_pdf(pdf_path: Path, page_number: int = 22) -> None:
    """Print the drawing inventory for a one-based PDF page number."""
    # Open the document in a context manager so its resources are released automatically, even
    # if the page number is invalid.
    with fitz.open(pdf_path) as document:
        if not 1 <= page_number <= len(document):
            raise ValueError('Page number is outside the document.')
        # A PDF viewer starts page numbering at 1, while Python indexing starts at 0.
        page = document[page_number - 1]
        # DATA SOURCE: get_drawings reads vector drawing instructions (lines, curves, shapes).
        # These are PDF positions, not pump values.
        drawings = page.get_drawings()
        # Count embedded image resources separately. Their presence does not mean that the graph
        # itself is rasterised.
        images = page.get_images(full=True)
        print('Total pages:', len(document))
        print('Selected page:', page_number)
        print('Drawing paths:', len(drawings))
        print('Image resources:', len(images))
        # Long paths are candidates, not automatically identified curves.
        # Enumerate gives the index of each path in the drawing list; this is how the pilot path
        # registry was investigated. The 100-segment threshold is a heuristic, not a curve
        # classifier.
        for index, drawing in enumerate(drawings):
            if len(drawing['items']) > 100:
                print('Path:', index, '| Segments:', len(drawing['items']))


# Command-line entry point: this section runs only when the file is executed directly, not when
# another module imports it. Defaults are for the original pilot; --pdf and --page can be
# supplied.
if __name__ == '__main__':
    project_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', type=Path, default=project_dir / 'input' / 'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--page', type=int, default=22)
    args = parser.parse_args()
    inspect_pdf(args.pdf, args.page)
