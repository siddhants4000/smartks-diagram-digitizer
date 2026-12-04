"""Inspect a PDF page for vector drawing paths and image resources."""
from pathlib import Path
import argparse
import fitz


def inspect_pdf(pdf_path: Path, page_number: int = 22) -> None:
    """Print the drawing inventory for a one-based PDF page number."""
    with fitz.open(pdf_path) as document:
        if not 1 <= page_number <= len(document):
            raise ValueError('Page number is outside the document.')
        page = document[page_number - 1]
        drawings = page.get_drawings()
        images = page.get_images(full=True)
        print('Total pages:', len(document))
        print('Selected page:', page_number)
        print('Drawing paths:', len(drawings))
        print('Image resources:', len(images))
        # Long paths are candidates, not automatically identified curves.
        for index, drawing in enumerate(drawings):
            if len(drawing['items']) > 100:
                print('Path:', index, '| Segments:', len(drawing['items']))


if __name__ == '__main__':
    project_dir = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', type=Path, default=project_dir / 'input' / 'KSB_Etanorm_50Hz.pdf')
    parser.add_argument('--page', type=int, default=22)
    args = parser.parse_args()
    inspect_pdf(args.pdf, args.page)
