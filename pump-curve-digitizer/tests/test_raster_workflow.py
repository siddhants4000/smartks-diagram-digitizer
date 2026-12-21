"""Integration tests for the same routing and export functions called by Streamlit."""
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from src.diagrams.raster_calibration import native_chart
from src.diagrams.raster_curves import extract_raster_curves
from src.diagrams.raster_discrete import extract_discrete
from src.diagrams.raster_workflow import (
    CONTINUOUS, DISCRETE, matching_preset, blank_configuration,
    check_configuration, request_fingerprint, run_reviewed_raster,
    export_reviewed_raster,
)


class RasterWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path('input/3343230_Technical_Data_sheet_EN.pdf')
        if not path.exists():
            raise unittest.SkipTest('Optional reference PDF not installed.')
        cls.pdf = path.read_bytes()
        cls.filename = path.name
        if hashlib.sha256(cls.pdf).hexdigest() != 'ab86ef8b4269d62ea23cf506e4eeb652be59a408cd952e32e20218666f475b3b':
            raise unittest.SkipTest('Different reference edition.')
        cls.pressure = native_chart(cls.pdf, 8, 3)[1]
        cls.capacity = native_chart(cls.pdf, 8, 4)[1]

    def test_presets_and_source_guards(self):
        """Exact source/image only; mismatched configuration cannot be reused."""
        cfg = matching_preset(self.pressure, CONTINUOUS, 'examples')
        self.assertIsNotNone(cfg)
        self.assertIsNone(matching_preset(self.pressure, DISCRETE, 'examples'))
        self.assertIsNone(matching_preset(self.capacity, CONTINUOUS, 'examples'))
        self.assertIsNotNone(matching_preset(self.capacity, DISCRETE, 'examples'))
        bad = dict(self.pressure, source_sha256='wrong')
        self.assertIsNone(matching_preset(bad, CONTINUOUS, 'examples'))
        with self.assertRaises(ValueError):
            check_configuration(cfg, self.capacity, CONTINUOUS)
        with self.assertRaises(ValueError):
            run_reviewed_raster(self.pdf, self.filename, bad, CONTINUOUS, cfg)

    def test_continuous_route_and_zip(self):
        """UI-facing route gives identical numerical rows to the CLI backend."""
        cfg = matching_preset(self.pressure, CONTINUOUS, 'examples')
        result = run_reviewed_raster(self.pdf, self.filename, self.pressure, CONTINUOUS, cfg, 100, 20)
        direct = extract_raster_curves(self.pdf,self.filename,cfg['calibration'],cfg['curves'],100,20)
        self.assertEqual(result['raw'], direct['raw'])
        self.assertEqual(result['sampled'], direct['sampled'])
        self.assertEqual(len(result['raw']),1028)
        self.assertEqual(len(result['sampled']),200)
        other = run_reviewed_raster(self.pdf, self.filename, self.pressure, CONTINUOUS, cfg, 40, 10)
        self.assertEqual(result['raw'], other['raw'])
        self.assertEqual(len(other['sampled']),80)
        with ZipFile(io.BytesIO(export_reviewed_raster(result))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),{'raw.csv','sampled.csv','summary.csv','metadata.json','prepared_chart.png','curve_overlay.png','calibration_overlay.png'})
            rows=list(csv.DictReader(io.StringIO(z.read('sampled.csv').decode('utf-8-sig')), delimiter='\t'))
            self.assertEqual(len(rows),200)
            self.assertEqual(json.loads(z.read('metadata.json'))['calibration']['checks_passed'],2)

    def test_discrete_route_and_zip(self):
        """Discrete extraction does not create intermediate x values."""
        cfg = matching_preset(self.capacity, DISCRETE, 'examples')
        result = run_reviewed_raster(self.pdf,self.filename,self.capacity,DISCRETE,cfg,None,None)
        direct = extract_discrete(self.pdf,self.filename,cfg['discrete'])
        self.assertEqual(result['points'],direct['points'])
        self.assertEqual(len(result['points']),23)
        self.assertEqual(sum(x['matching_pixels']<2 for x in result['points']),1)
        with ZipFile(io.BytesIO(export_reviewed_raster(result))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),{'points.csv','summary.csv','metadata.json','prepared_chart.png','curve_overlay.png'})
            self.assertEqual(len(list(csv.DictReader(io.StringIO(z.read('points.csv').decode('utf-8-sig')), delimiter='\t'))),23)

    def test_request_invalidation_and_blank_configuration(self):
        """Changes in effective input produce a new confirmation/result identity."""
        cfg=matching_preset(self.pressure,CONTINUOUS,'examples')
        first=request_fingerprint(self.pressure,CONTINUOUS,cfg,self.filename,100,20)
        self.assertNotEqual(first,request_fingerprint(self.pressure,CONTINUOUS,cfg,self.filename,40,20))
        self.assertNotEqual(first,request_fingerprint(self.pressure,CONTINUOUS,cfg,self.filename,100,10))
        self.assertNotEqual(first,request_fingerprint(self.pressure,CONTINUOUS,cfg,'renamed.pdf',100,20))
        changed=copy.deepcopy(cfg); changed['curves']['curves'][0]['tolerance']=50
        self.assertNotEqual(first,request_fingerprint(self.pressure,CONTINUOUS,changed,self.filename,100,20))
        blank=blank_configuration(self.pressure,CONTINUOUS,self.filename)
        with self.assertRaises(ValueError):
            run_reviewed_raster(self.pdf,self.filename,self.pressure,CONTINUOUS,blank)
        bad=copy.deepcopy(cfg);bad['calibration']['x']['check_ticks']=[[489,120]]
        with self.assertRaisesRegex(ValueError,'Calibration requires review'):
            run_reviewed_raster(self.pdf,self.filename,self.pressure,CONTINUOUS,bad)


if __name__ == '__main__':
    unittest.main()
