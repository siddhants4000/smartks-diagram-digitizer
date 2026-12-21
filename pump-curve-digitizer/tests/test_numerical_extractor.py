"""Regression tests for the original KSB source; run from the project root."""
import csv
import hashlib
import io
from pathlib import Path
import unittest
import zipfile
import numpy as np
from src.pump_numerical_extractor import extract_numerical, export_zip, SCHEMA


class NumericalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path('input/KSB_Etanorm_50Hz.pdf')
        if not path.exists():
            raise unittest.SkipTest('Original KSB booklet required for these regression tests.')
        cls.pdf = path.read_bytes()
        if hashlib.sha256(cls.pdf).hexdigest() != '9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38':
            raise unittest.SkipTest('Reference tests require original booklet version.')
        cls.result = extract_numerical(cls.pdf, 22, path.name, 100, 100, 1000.)

    def test_counts_and_zip(self):
        r = self.result
        self.assertEqual({k:len(v) for k,v in r['raw'].items()}, {'head':3312,'power':4000,'npsh':498})
        self.assertEqual({k:len(v) for k,v in r['sampled'].items()}, {'head':500,'power':500,'npsh':200})
        self.assertEqual(len(r['efficiency']),500)
        self.assertEqual(r['metadata']['missing_npsh_diameters_mm'], [165,155,145])
        with zipfile.ZipFile(io.BytesIO(export_zip(r))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(list(csv.DictReader(io.StringIO(z.read('raw_head.csv').decode('utf-8-sig')), delimiter='\t'))),3312)

    def test_sampling_bounds_and_resolution(self):
        r = self.result
        for summary in r['summary']:
            k,d = summary['characteristic'], summary['impeller_diameter_mm']
            raw = [v for v in r['raw'][k] if v['impeller_diameter_mm']==d]
            sampled = [v for v in r['sampled'][k] if v['impeller_diameter_mm']==d]
            q=np.array([v['flow_m3_h'] for v in sampled])
            self.assertEqual(len(q),100)
            self.assertGreaterEqual(q[0],max(0.,raw[0]['flow_m3_h']))
            self.assertLessEqual(q[-1],raw[-1]['flow_m3_h'])
            self.assertTrue(np.allclose(np.diff(q),np.diff(q)[0]))
        other=extract_numerical(self.pdf,22,'KSB_Etanorm_50Hz.pdf',40,25,1000.)
        self.assertEqual(other['raw'],r['raw'])
        self.assertEqual(sum(map(len,other['sampled'].values())),480)
        self.assertEqual(len(other['efficiency']),125)

    def test_pilot_values(self):
        r=self.result
        # Numerical spot checks against the old pilot's calibrated results.
        for kind,expected,tolerance in [('head',38.790,.01),('power',1.51439,.001),('npsh',1.098,.003)]:
            raw=[v for v in r['raw'][kind] if v['impeller_diameter_mm']==169]
            value=np.interp(4.,[v['flow_m3_h'] for v in raw],[v[SCHEMA[kind][2]] for v in raw])
            self.assertAlmostEqual(value,expected,delta=tolerance)
        self.assertTrue(all(0 <= v['efficiency_pct'] <=100 for v in r['efficiency']))

    def test_other_pages_and_missing_efficiency(self):
        for page in (23,56,130):
            with self.subTest(page=page):
                r=extract_numerical(self.pdf,page,'KSB.pdf',10,10,None)
                self.assertEqual(len(r['summary']),12)
                self.assertEqual(sum(map(len,r['sampled'].values())),120)
                self.assertEqual(r['efficiency'],[])
        with self.assertRaises(ValueError):
            extract_numerical(self.pdf,5,'KSB.pdf',10)

    def test_bad_settings(self):
        with self.assertRaises(ValueError):
            extract_numerical(self.pdf,22,'KSB.pdf',1)
        with self.assertRaises(ValueError):
            extract_numerical(self.pdf,22,'KSB.pdf',10,10,-1)

if __name__=='__main__':
    unittest.main()
