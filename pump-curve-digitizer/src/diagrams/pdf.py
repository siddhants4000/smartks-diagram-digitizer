"""PDF page selection and preview, independent of equipment type."""
import fitz

# Input: uploaded PDF as bytes. Output: total PDF pages as an integer, used to set the maximum
# page number in the UI. Password-protected documents are rejected.
def page_count(pdf_bytes: bytes) -> int:
    """Count pages in the uploaded PDF; reject password-protected documents."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("Password-protected PDFs are not supported.")
        return len(doc)



def checked_page(doc,page_number):
    """Return a page by its one-based number, rejecting invalid requests."""
    if doc.needs_pass: raise ValueError('Password-protected PDFs are not supported.')
    if not isinstance(page_number,int) or not 1<=page_number<=len(doc):
        raise ValueError(f'Choose a PDF page from 1 to {len(doc)}.')
    return doc[page_number-1]


def preview_png(page):
    """Render a page for visual review only, not numerical extraction."""
    return page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False).tobytes('png')
