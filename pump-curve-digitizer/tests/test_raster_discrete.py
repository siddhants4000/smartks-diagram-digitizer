"""Check categorical x handling, colour ambiguity and actual CDU results."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
import numpy as np
from src.diagrams.axes import fit_axis
from src.diagrams.raster_discrete import colour_column, extract_discrete


class DiscreteRasterTests(unittest.TestCase):
    def test_colour_column(self):
        """A solid run gives its centre, an absent colour gives None."""
        rgb=np.full((20,20,3),255,np.uint8)
        rgb[5:8,10]=[100,20,60]
        self.assertEqual(colour_column(rgb,10,0,19,[100,20,60],12),(6.,3))
        self.assertIsNone(colour_column(rgb,11,0,19,[100,20,60],12))

    def test_ambiguous_column(self):
        """Do not average two separate same-colour lines."""
        rgb=np.full((20,20,3),255,np.uint8)
        rgb[5:8,10]=rgb[12:15,10]=[100,20,60]
        with self.assertRaisesRegex(ValueError,'Ambiguous'):
            colour_column(rgb,10,0,19,[100,20,60],12)

    def test_irregular_ticks_fail_linear_fit(self):
        """The CDU horizontal positions cannot use a global linear scale."""
        with self.assertRaises(ValueError):
            fit_axis([[91,0],[197,75],[304,125],[410,175],[517,225],[623,250],[730,275]],'x')

    def test_real_cdu_and_guards(self):
        """All five series use labelled x values only, with SI conversions."""
        p=Path('input/3343230_Technical_Data_sheet_EN.pdf')
        cfg=json.loads(Path('examples/cdu_capacity_p8_discrete.json').read_text())
        if not p.exists(): self.skipTest('Reference PDF not installed.')
        pdf=p.read_bytes()
        if hashlib.sha256(pdf).hexdigest()!=cfg['source_sha256']: self.skipTest('Different edition.')
        result=extract_discrete(pdf,p.name,cfg)
        self.assertEqual([r['labelled_points'] for r in result['summary']],[3,5,5,5,5])
        self.assertEqual(len(result['points']),23)
        self.assertEqual(sum(r['matching_pixels']<2 for r in result['points']),1)
        self.assertEqual(result['metadata']['y_checks'][0]['result'],'PASS')
        for row in result['points']:
            self.assertAlmostEqual(row['x_value'],row['x_source_value']/60000)
            self.assertAlmostEqual(row['y_value'],row['y_source_value']*1000)
            self.assertIn(row['x_source_value'],[75,125,175,225,250])
        for update in ('identity','coverage','calibration','overlap'):
            bad=copy.deepcopy(cfg)
            if update=='identity': bad['image_id']=3
            elif update=='coverage': bad['curves'][0]['expected_x_values'].append(225)
            elif update=='calibration': bad['y']['check_ticks']=[[296,120]]
            else: bad['curves'][1]['rgb']=bad['curves'][0]['rgb']
            with self.subTest(update=update), self.assertRaises(ValueError):
                extract_discrete(pdf,p.name,bad)

if __name__=='__main__': unittest.main()
