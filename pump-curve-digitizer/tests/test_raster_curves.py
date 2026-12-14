"""Tests for solid-colour tracing, ambiguity guards and real CDU extraction."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
import numpy as np
from src.diagrams.raster_curves import trace_colour, extract_raster_curves


class RasterCurveTests(unittest.TestCase):
    def test_known_centres(self):
        """A synthetic line has known centres and thickness at every column."""
        rgb=np.full((30,40,3),255,dtype=np.uint8)
        for x in range(5,31): rgb[10:13,x]=[229,0,63]
        pts=trace_colour(rgb,(0,0,39,29),[229,0,63],30)
        np.testing.assert_array_equal(pts[:,0],np.arange(5,31))
        np.testing.assert_array_equal(pts[:,1],11)
        np.testing.assert_array_equal(pts[:,2],3)

    def test_gap_refused(self):
        """Do not silently interpolate across missing columns of a trace."""
        rgb=np.full((30,40,3),255,dtype=np.uint8)
        rgb[10:13,5:15]=[229,0,63];rgb[10:13,16:30]=[229,0,63]
        with self.assertRaisesRegex(ValueError,'discontinuous'):
            trace_colour(rgb,(0,0,39,29),[229,0,63],30)

    def test_multiple_runs_refused(self):
        """Two same-colour curves at the same x cannot be assigned uniquely."""
        rgb=np.full((30,40,3),255,dtype=np.uint8)
        rgb[10:13,5:30]=[229,0,63];rgb[18:20,5:30]=[229,0,63]
        with self.assertRaisesRegex(ValueError,'Multiple colour runs'):
            trace_colour(rgb,(0,0,39,29),[229,0,63],30)

    def test_missing_colour_refused(self):
        """Blank plots cannot produce made-up numerical rows."""
        with self.assertRaises(ValueError):
            trace_colour(np.full((30,40,3),255,dtype=np.uint8),(0,0,39,29),[229,0,63],30)

    def test_real_cdu_resolution_and_units(self):
        """Check actual source, sample count independence and explicit SI factors."""
        p=Path('input/3343230_Technical_Data_sheet_EN.pdf')
        if not p.exists(): self.skipTest('Optional reference PDF not installed.')
        cal=json.loads(Path('examples/cdu_pressure_p8_calibration.json').read_text())
        cfg=json.loads(Path('examples/cdu_pressure_p8_curves.json').read_text())
        pdf=p.read_bytes()
        if hashlib.sha256(pdf).hexdigest()!=cal['source_sha256']: self.skipTest('Different PDF edition.')
        r=extract_raster_curves(pdf,p.name,cal,cfg,100,20)
        other=extract_raster_curves(pdf,p.name,cal,cfg,40,10)
        self.assertEqual(r['raw'],other['raw'])
        self.assertEqual([x['raw_columns'] for x in r['summary']],[510,518])
        self.assertEqual(len(r['sampled']),200);self.assertEqual(len(other['sampled']),80)
        for s in r['summary']:
            rows=[x for x in r['sampled'] if x['curve_label']==s['curve_label']]
            self.assertAlmostEqual(rows[0]['x_source_value'],s['x_source_start'])
            self.assertAlmostEqual(rows[-1]['x_source_value'],s['x_source_end'])
            self.assertTrue(all(s['x_source_start']-1e-9<=x['x_source_value']<=s['x_source_end']+1e-9 for x in rows))
            for x in rows:
                self.assertAlmostEqual(x['x_value'],x['x_source_value']/60000)
                self.assertAlmostEqual(x['y_value'],x['y_source_value']*100000)
        bad=copy.deepcopy(cfg);bad['image_id']=4
        with self.assertRaises(ValueError): extract_raster_curves(pdf,p.name,cal,bad)
        bad=copy.deepcopy(cal);bad['x']['check_ticks']=[[489,120]]
        with self.assertRaisesRegex(ValueError,'Calibration needs review'): extract_raster_curves(pdf,p.name,bad,cfg)
        bad=copy.deepcopy(cfg);bad['curves'][1]['rgb']=bad['curves'][0]['rgb']
        with self.assertRaisesRegex(ValueError,'overlap'): extract_raster_curves(pdf,p.name,cal,bad)

if __name__=='__main__': unittest.main()
