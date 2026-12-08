"""Regression test for the original Etanorm booklet (not included in update).

Run from the project root: python -m unittest discover -s tests -p test_chart_detector.py
The reference drawing indices are used only as test expectations, never as
inputs to the detector. Other editions should be tested separately.
"""
import hashlib
from pathlib import Path
import unittest
from collections import Counter
from src.pump_chart_detector import detect_charts


class ChartDetectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path('input/KSB_Etanorm_50Hz.pdf')
        if not path.is_file():
            raise unittest.SkipTest('Place the original booklet in input/ first.')
        cls.pdf = path.read_bytes()
        if hashlib.sha256(cls.pdf).hexdigest() != '9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38':
            raise unittest.SkipTest('Regression expectations refer to the original booklet only.')

    def test_reference_page(self):
        result = detect_charts(self.pdf, 22, 25)
        expected = {402:169,408:165,412:155,416:145,420:135,
                    404:169,422:135,406:169,410:165,414:155,418:145,424:135}
        actual = {r['drawing_index']:r['proposed_diameter_mm'] for r in result['curve_candidates']}
        self.assertEqual(expected, actual)
        self.assertEqual(sum(r['vertices'] for r in result['curve_candidates']), 7810)
        self.assertTrue(all(r['displayed_markers'] == 25 for r in result['curve_candidates']))

    def test_other_pages(self):
        for page in (23,56,130):
            with self.subTest(page=page):
                result = detect_charts(self.pdf, page, 10)
                self.assertEqual(Counter(r['characteristic'] for r in result['curve_candidates']),
                                 {'head':5,'power':5,'npsh':2})
                self.assertTrue(all(r['proposed_diameter_mm'] is not None for r in result['curve_candidates']))

    def test_overview_rejected(self):
        with self.assertRaises(ValueError):
            detect_charts(self.pdf, 5)

    def test_marker_count_does_not_change_candidates(self):
        small = detect_charts(self.pdf, 22, 5)['curve_candidates']
        large = detect_charts(self.pdf, 22, 100)['curve_candidates']
        for a,b in zip(small,large):
            self.assertEqual(a['displayed_markers'],5)
            self.assertEqual(b['displayed_markers'],100)
            self.assertEqual({k:v for k,v in a.items() if k!='displayed_markers'},
                             {k:v for k,v in b.items() if k!='displayed_markers'})


if __name__ == '__main__':
    unittest.main()
