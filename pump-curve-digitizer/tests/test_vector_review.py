"""Step 25 regression tests: no Streamlit or new dependencies required."""
import unittest
from copy import deepcopy
from pathlib import Path
import math
from src.diagrams.vector_review import review_vector_result, check_heldout
from src.diagrams.axes import fit_axis
from src.diagrams.xy import inspect_xy, extract_xy
from src.diagrams.excel import export_diagram_excel
from test_diagram_excel import vector_result, workbook_tables


class VectorReviewTests(unittest.TestCase):
    def test_conversion_labels_and_preservation(self):
        original=vector_result(); snapshot=deepcopy(original)
        path=original['metadata']['curve_paths'][0]
        reviewed=review_vector_result(original,x_unit='m³/h → m³/s',y_unit='m → m',curve_labels={path:'Reviewed impeller'})
        for kind in ('raw','sampled'):
            for a,b in zip(original[kind],reviewed[kind]):
                self.assertAlmostEqual(b['x_value'],a['x_value']/3600)
                self.assertEqual(b['x_source_value'],a['x_value'])
                self.assertEqual(b['y_value'],a['y_value'])
                self.assertEqual(b['pdf_x'],a['pdf_x']);self.assertEqual(b['pdf_y'],a['pdf_y'])
                self.assertEqual(b['curve_label'],'Reviewed impeller')
        self.assertEqual(reviewed['overlay'],original['overlay']);self.assertEqual(original,snapshot)
        tables,_=workbook_tables(export_diagram_excel(reviewed,'pumps','vector'))
        self.assertAlmostEqual(tables['Sampled Data'][5]['x_value'],5/3600)
        self.assertEqual(tables['Sampled Data'][5]['x_output_unit'],'m3/s')
        self.assertEqual(tables['Curve Summary'][0]['curve_label'],'Reviewed impeller')
        with self.assertRaises(ValueError):review_vector_result(reviewed,x_unit='m³/h → m³/s')

    def test_heldout_checks_linear_and_log(self):
        original=vector_result()
        r=review_vector_result(original,x_checks=[(55,2.5)],y_checks=[(65,75)])
        tables,_=workbook_tables(export_diagram_excel(r,'pumps','vector'))
        self.assertEqual(len(tables['Calibration Checks']),2)
        self.assertTrue(all(x['result']=='PASS' for x in tables['Calibration Checks']))
        c=fit_axis([(0,1),(20,100),(40,10000)],'x','log10')
        self.assertEqual(check_heldout(c,[(10,10)],'x')[0]['result'],'PASS')
        with self.assertRaises(ValueError):review_vector_result(original,x_checks=[(55,3)])
        with self.assertRaises(ValueError):review_vector_result(original,x_checks=[(80,5)])
        with self.assertRaises(ValueError):review_vector_result(original,x_checks=[(140,11)])

    def test_explicit_choices_and_temperature(self):
        original=vector_result(); path=original['metadata']['curve_paths'][0]
        r=review_vector_result(original)
        self.assertEqual(r['raw'][0]['x_value'],original['raw'][0]['x_value'])
        self.assertEqual(r['metadata']['vector_review']['held_out_checks'],{'x':[],'y':[]})
        # The UI requires review of units, not inference from a label. Test the
        # affine mathematics independently using the same synthetic values.
        a=review_vector_result(original,y_unit='°C absolute → K')
        d=review_vector_result(original,y_unit='°C difference → K difference')
        self.assertAlmostEqual(a['raw'][0]['y_value'],original['raw'][0]['y_value']+273.15)
        self.assertEqual(d['raw'][0]['y_value'],original['raw'][0]['y_value'])
        for kwargs in ({'x_unit':'unknown'},{'curve_labels':{path:' '}},{'curve_labels':{path+100:'wrong path'}},{'tolerance':math.nan}):
            with self.assertRaises(ValueError):review_vector_result(original,**kwargs)

    def test_real_ksb_head(self):
        file=Path(__file__).resolve().parents[1]/'input'/'KSB_Etanorm_50Hz.pdf'
        if not file.exists(): self.skipTest('KSB reference PDF not available')
        pdf=file.read_bytes(); info=inspect_xy(pdf,22); panel=info['panels'][0]
        xt=panel['x_ticks'];yt=panel['y_ticks']
        # Hold out Q=4 and H=30; remaining ticks determine both fits.
        xcheck=[t for t in xt if t[1]==4]; ycheck=[t for t in yt if t[1]==30]
        self.assertEqual(len(xcheck),1);self.assertEqual(len(ycheck),1)
        r=extract_xy(pdf,22,file.name,panel['bounds'],[402],
                     [t for t in xt if t[1]!=4],[t for t in yt if t[1]!=30],
                     'Q [m³/h]','H [m]',sample_count=40,marker_count=10)
        reviewed=review_vector_result(r,x_unit='m³/h → m³/s',y_unit='m → m',curve_labels={402:'Ø169 mm'},x_checks=xcheck,y_checks=ycheck)
        self.assertEqual(len(reviewed['raw']),677);self.assertEqual(len(reviewed['sampled']),40)
        tables,_=workbook_tables(export_diagram_excel(reviewed,'pumps','vector'))
        self.assertEqual(len(tables['Calibration Checks']),2)
        self.assertEqual(len(tables['Raw Data']),677);self.assertEqual(len(tables['Sampled Data']),40)

if __name__=='__main__':unittest.main()
