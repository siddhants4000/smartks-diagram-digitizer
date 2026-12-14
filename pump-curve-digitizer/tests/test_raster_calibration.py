"""Check shared raster preparation, calibration, and source-identity guards."""
import copy
import json
import hashlib
from pathlib import Path
import unittest
import fitz
from src.diagrams.raster_calibration import native_chart,calibrate_raster


class RasterCalibrationTests(unittest.TestCase):
    def setUp(self):
        # Synthetic RGB chart: a known coordinate system without manufacturer data.
        pix=fitz.Pixmap(fitz.csRGB,120,100,bytes([255])*(120*100*3),False)
        with fitz.open() as doc:
            p=doc.new_page(width=120,height=100)
            p.insert_image(p.rect,pixmap=pix)
            self.pdf=doc.tobytes()
        self.png,self.meta=native_chart(self.pdf,1,1)
        self.config=dict(source_filename='synthetic.pdf',source_sha256=self.meta['source_sha256'],
            pdf_page=1,image_id=1,width_px=120,height_px=100,bounds_px=[10,10,110,90],
            x=dict(source_label='X [m]',unit='m',scale='linear',fit_ticks=[[10,0],[60,5],[110,10]],check_ticks=[[30,2]]),
            y=dict(source_label='Y [Pa]',unit='Pa',scale='linear',fit_ticks=[[90,0],[50,50],[10,100]],check_ticks=[[30,75]]))

    def test_linear_calibration(self):
        report,overlay=calibrate_raster(self.png,self.meta,self.config)
        self.assertEqual(report['checks_passed'],2)
        self.assertAlmostEqual(report['axes']['x']['calibration']['slope'],.1)
        self.assertEqual((fitz.Pixmap(overlay).width,fitz.Pixmap(overlay).height),(120,100))

    def test_identity_and_check_tick_guards(self):
        config=copy.deepcopy(self.config); config['image_id']=2
        with self.assertRaises(ValueError): calibrate_raster(self.png,self.meta,config)
        config=copy.deepcopy(self.config); config['x']['check_ticks']=[[60,5]]
        with self.assertRaises(ValueError): calibrate_raster(self.png,self.meta,config)
        with self.assertRaises(ValueError): native_chart(self.pdf,1,2)

    def test_bad_check_remains_review(self):
        config=copy.deepcopy(self.config); config['x']['check_ticks']=[[30,3]]
        report,_=calibrate_raster(self.png,self.meta,config)
        self.assertEqual(report['checks_passed'],1)
        self.assertEqual(report['axes']['x']['check_ticks'][0]['result'],'REVIEW')

    def test_real_cdu(self):
        pdf=Path('input/3343230_Technical_Data_sheet_EN.pdf')
        if not pdf.exists(): self.skipTest('Optional Rittal reference PDF not installed.')
        config=json.loads(Path('examples/cdu_pressure_p8_calibration.json').read_text())
        data=pdf.read_bytes()
        if hashlib.sha256(data).hexdigest()!=config['source_sha256']:
            self.skipTest('Different Rittal PDF revision.')
        png,meta=native_chart(data,8,3)
        self.assertEqual((meta['width_px'],meta['height_px']),(1084,731))
        self.assertTrue(meta['soft_mask_xref'])
        self.assertEqual(fitz.Pixmap(png).pixel(0,0),(255,255,255))
        report,_=calibrate_raster(png,meta,config)
        self.assertEqual(report['checks_passed'],2)
        self.assertAlmostEqual(report['axes']['x']['check_ticks'][0]['calibrated_value'],99.962571,places=5)
