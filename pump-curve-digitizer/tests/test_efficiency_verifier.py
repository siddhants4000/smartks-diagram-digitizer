"""Regression checks for the original KSB catalogue and verification safeguards."""
import hashlib
from pathlib import Path
import unittest
from src.pump_numerical_extractor import extract_numerical
from src.pump_efficiency_verifier import verify_efficiency_labels

class EfficiencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=Path('input/KSB_Etanorm_50Hz.pdf')
        if not path.exists():
            raise unittest.SkipTest('Reference PDF not installed.')
        cls.pdf=path.read_bytes()
        if hashlib.sha256(cls.pdf).hexdigest()!='9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38':
            raise unittest.SkipTest('Original PDF edition required.')

    def test_four_reference_pages(self):
        for page,count in [(22,31),(23,23),(56,27),(130,27)]:
            with self.subTest(page=page):
                data=extract_numerical(self.pdf,page,'KSB.pdf',100,100,1000.)
                v=verify_efficiency_labels(self.pdf,page,data)
                self.assertEqual(v['report']['label_count'],count)
                self.assertEqual(v['report']['passed'],count)
                self.assertTrue(v['preview_png'].startswith(b'\x89PNG'))
                if page==22:
                    self.assertEqual({d:sum(r['impeller_diameter_mm']==d for r in v['rows']) for d in [169,165,155,145,135]}, {169:8,165:6,155:6,145:6,135:5})

    def test_sampling_independence(self):
        a=extract_numerical(self.pdf,22,'KSB.pdf',100,100,1000.)
        b=extract_numerical(self.pdf,22,'KSB.pdf',40,40,1000.)
        self.assertEqual(verify_efficiency_labels(self.pdf,22,a)['rows'],verify_efficiency_labels(self.pdf,22,b)['rows'])

    def test_wrong_page_and_density(self):
        a=extract_numerical(self.pdf,22,'KSB.pdf',10,10,None)
        with self.assertRaises(ValueError): verify_efficiency_labels(self.pdf,22,a)
        a=extract_numerical(self.pdf,22,'KSB.pdf',10,10,1000.)
        with self.assertRaises(ValueError): verify_efficiency_labels(self.pdf,23,a)
        with self.assertRaises(ValueError): verify_efficiency_labels(self.pdf,22,a,0)
        # A deliberately smaller tolerance must produce failures, not filter them.
        v=verify_efficiency_labels(self.pdf,22,a,.001)
        self.assertEqual(v['report']['label_count'],31)
        self.assertLess(v['report']['passed'],31)
