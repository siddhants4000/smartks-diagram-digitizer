"""Tests of page content evidence, using generated PDFs (no manufacturer file)."""
import unittest
import fitz
from src.diagrams.content import inspect_content


class ContentTests(unittest.TestCase):
    def make_pdf(self, image=False, vector=False):
        """Generate a known page with a large image and/or a vector line."""
        with fitz.open() as doc:
            p=doc.new_page(width=200,height=200)
            if vector: p.draw_line((10,10),(180,180))
            if image:
                pix=fitz.Pixmap(fitz.csRGB,fitz.IRect(0,0,400,200),False)
                pix.clear_with(180)
                p.insert_image(fitz.Rect(10,50,190,140),pixmap=pix)
            return doc.tobytes()

    def test_vector_only(self):
        r,images,_=inspect_content(self.make_pdf(vector=True),1)
        self.assertEqual(r['vector_paths'],1); self.assertEqual(r['large_image_candidates'],0)
        self.assertFalse(images)

    def test_native_image_and_mixed_content(self):
        r,images,preview=inspect_content(self.make_pdf(image=True,vector=True),1)
        self.assertEqual(r['vector_paths'],1); self.assertEqual(r['large_image_candidates'],1)
        self.assertEqual(len(images),1); self.assertTrue(preview.startswith(b'\x89PNG'))
        row=r['images'][0]; self.assertEqual((row['width_px'],row['height_px']),(400,200))
        self.assertAlmostEqual(row['effective_dpi_x'],160)
        with fitz.open(stream=images[row['native_file']],filetype=row['native_file'].split('.')[-1]) as doc:
            self.assertEqual(len(doc),1)

    def test_threshold_and_invalid_page(self):
        data=self.make_pdf(image=True)
        r,images,_=inspect_content(data,1,.9)
        self.assertEqual(r['large_image_candidates'],0); self.assertFalse(images)
        with self.assertRaises(ValueError): inspect_content(data,2)
        with self.assertRaises(ValueError): inspect_content(data,1,0)

if __name__=='__main__': unittest.main()
