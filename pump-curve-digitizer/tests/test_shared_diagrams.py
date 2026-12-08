"""Synthetic, manufacturer-independent tests of the shared diagram engine."""
import io
import zipfile
import unittest
import fitz
import numpy as np
from src.diagrams.axes import fit_axis,convert,invert
from src.diagrams.sampling import sample_linear,sample_plot
from src.diagrams.xy import extract_xy,list_paths,export_xy_zip


class SharedDiagramTests(unittest.TestCase):
    def test_linear_calibration(self):
        c=fit_axis([(10,0),(60,5),(110,10)],'x')
        np.testing.assert_allclose(convert(np.array([10,60,110]),c),[0,5,10],atol=1e-10)
        np.testing.assert_allclose(invert(np.array([0,5,10]),c),[10,60,110])

    def test_log_calibration_and_plot_interpolation(self):
        x=fit_axis([(0,1),(50,10),(100,100)],'x','log10')
        y=fit_axis([(0,100),(50,10),(100,1)],'y','log10')
        q,v,_,_=sample_plot([[0,0],[100,100]],x,y,3)
        np.testing.assert_allclose(q,[1,10,100]); np.testing.assert_allclose(v,[100,10,1])
        with self.assertRaises(ValueError): fit_axis([(0,0),(50,10),(100,100)],'x','log10')
        with self.assertRaises(ValueError): fit_axis([(0,1),(50,2),(100,100)],'x','log10')

    def test_sampling_preserves_domain(self):
        x,y=sample_linear([0,2,4],[8,4,2],5,lower=1)
        self.assertEqual(len(x),5); self.assertEqual(x[0],1); self.assertEqual(x[-1],4)
        self.assertEqual(y[0],6)
        with self.assertRaises(ValueError): sample_linear([0,0,4],[1,2,3],4)

    def test_two_different_component_labels_same_engine(self):
        # Use original vector polylines in two synthetic PDFs; geometry is the same.
        for x_label,y_label in [('Flow [m3/h]','Head [m]'),('Airflow [m3/s]','Capacity [kW]')]:
            with self.subTest(y=y_label), fitz.open() as doc:
                page=doc.new_page(width=240,height=240)
                page.insert_text((20,210),x_label); page.insert_text((20,15),y_label)
                shape=page.new_shape(); shape.draw_polyline([fitz.Point(30,40),fitz.Point(80,60),fitz.Point(130,140)]); shape.finish(closePath=False); shape.commit()
                pdf=doc.tobytes(); bounds=[20,20,150,180]
                candidates,_=list_paths(pdf,1,bounds); self.assertEqual(len(candidates),1)
                ids=[candidates[0]['path_index']]
                r=extract_xy(pdf,1,'synthetic.pdf',bounds,ids,[(30,0),(80,5),(130,10)],[(40,100),(90,50),(140,0)],x_label,y_label,sample_count=11)
                self.assertEqual(len(r['raw']),3);self.assertEqual(len(r['sampled']),11)
                self.assertAlmostEqual(r['sampled'][5]['x_value'],5)
                self.assertAlmostEqual(r['sampled'][5]['y_value'],80)
                self.assertEqual(r['raw'][0]['y_source_label'],y_label)
                with zipfile.ZipFile(io.BytesIO(export_xy_zip(r))) as z: self.assertIsNone(z.testzip())
                with self.assertRaises(ValueError): extract_xy(pdf,1,'x.pdf',bounds,ids,[(30,0),(130,10)],[(40,100),(140,0)],'invented label',y_label)

if __name__=='__main__': unittest.main()
