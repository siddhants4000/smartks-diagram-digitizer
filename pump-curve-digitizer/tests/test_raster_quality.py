"""Tests for the resolution experiment, with and without the real source PDF."""
import csv
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
import numpy as np
from src.diagrams.raster_quality import trace_dark_columns,error_metrics,run_resolution_experiment
from src.pump_numerical_extractor import extract_numerical


class RasterQualityTests(unittest.TestCase):
    def test_known_centres_and_missing(self):
        gray=np.full((20,20),255,np.uint8)
        gray[7:10,4]=0;gray[11:13,5]=0
        r=trace_dark_columns(gray,[4,5,6],np.arange(20),[8,12,12],4)
        self.assertEqual(r,[(8.,'accepted'),(11.5,'accepted'),(None,'missing_dark_run')])

    def test_ambiguous_and_grid(self):
        gray=np.full((20,20),255,np.uint8)
        gray[:,3]=0;gray[7:9,4]=0;gray[11:13,4]=0
        r=trace_dark_columns(gray,[3,4],np.arange(20),[10,10],5)
        self.assertEqual(r,[(None,'vertical_grid'),(None,'multiple_runs')])

    def test_error_metrics(self):
        m=error_metrics([-2,0,2]);self.assertAlmostEqual(m['mae'],4/3)
        self.assertAlmostEqual(m['rmse'],np.sqrt(8/3));self.assertEqual(m['max_abs'],2)
        self.assertIsNone(error_metrics([])['mae'])

    def test_real_resolution_experiment(self):
        path=Path('input/KSB_Etanorm_50Hz.pdf')
        cfg=json.loads(Path('examples/ksb_power_p22_resolution.json').read_text())
        if not path.exists():self.skipTest('Reference PDF not installed.')
        b=path.read_bytes()
        if hashlib.sha256(b).hexdigest()!=cfg['source_sha256']:self.skipTest('Reference edition differs.')
        d=extract_numerical(b,22,path.name,40,40,None)
        panel=next(p for p in d['metadata']['panels'] if p['characteristic']=='power')
        ref=[(r['flow_m3_h'],r['pump_power_kW']) for r in d['raw']['power'] if r['impeller_diameter_mm']==169]
        with tempfile.TemporaryDirectory() as tmp:
            s,rows=run_resolution_experiment(b,22,panel,ref,cfg,tmp)
            self.assertEqual(len(rows),393)
            self.assertEqual({m['requested'] for m in s},{131})
            self.assertGreater(s[0]['common_count'],0)
            self.assertEqual(len({m['common_count'] for m in s}),1)
            for r in rows:
                if r['status']!='accepted':self.assertIsNone(r['raster_y']);self.assertIsNone(r['signed_error'])
                else:self.assertAlmostEqual(r['raster_y']-r['reference_y'],r['signed_error'])
            self.assertTrue((Path(tmp)/'comparison_points.csv').exists())
            self.assertLess(s[0]['common_mae'],s[-1]['common_mae'])
            with self.assertRaises(ValueError):run_resolution_experiment(b,23,panel,ref,cfg,tmp)
