"""Regression tests for boundary recognition and no-extrapolation alignment."""
import unittest
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import numpy as np
from src.pump_numerical_extractor import extract_numerical
from src.pump_operating_points import build_operating_points
from src.pump_excel_exporter import export_excel

class OperatingPointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=Path('input/KSB_Etanorm_50Hz.pdf')
        if not path.exists():
            raise unittest.SkipTest('Reference PDF not installed.')
        cls.pdf=path.read_bytes()
        cls.data=extract_numerical(cls.pdf,22,'KSB_Etanorm_50Hz.pdf',100,100,1000.)
        cls.result=build_operating_points(cls.pdf,22,cls.data,100)

    def test_qmin_matches_pilot(self):
        for row,expected in zip(self.result['limits'],[1.056,.966,.879,.798,.670]):
            self.assertAlmostEqual(row['qmin_estimate_m3_h'],expected,places=3)
        self.assertEqual(len(self.result['rows']),500)
        self.assertEqual(self.result['report']['above_qmin']+self.result['report']['below_qmin']+self.result['report']['qmin_boundary_review'],500)

    def test_interpolation_and_missing_npsh(self):
        for row in self.result['rows']:
            d=row['impeller_diameter_mm']; q=row['flow_m3_h']
            for kind,field in [('head','head_m'),('power','pump_power_kW'),('npsh','npsh_required_m')]:
                source=[r for r in self.data['raw'][kind] if r['impeller_diameter_mm']==d]
                if not source or not source[0]['flow_m3_h']<=q<=source[-1]['flow_m3_h']:
                    self.assertIsNone(row[field]); continue
                self.assertAlmostEqual(row[field],np.interp(q,[r['flow_m3_h'] for r in source],[r[field] for r in source]),places=10)
        self.assertEqual(len(build_operating_points(self.pdf,22,self.data,40)['rows']),200)
        with self.assertRaises(ValueError):
            build_operating_points(self.pdf,23,self.data)

    def test_other_pages(self):
        for page in [23,56,130]:
            with self.subTest(page=page):
                data=extract_numerical(self.pdf,page,'KSB.pdf',40,40,None)
                result=build_operating_points(self.pdf,page,data,40)
                self.assertEqual(len(result['limits']),5)
                self.assertEqual(len(result['rows']),200)
                self.assertTrue(all(r['calculated_efficiency_pct'] is None for r in result['rows']))

    def test_excel_includes_optional_tables(self):
        with ZipFile(BytesIO(export_excel(self.data,operating=self.result))) as z:
            self.assertIsNone(z.testzip())
            ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            sheets={s.get('name'):s.get('sheetId') for s in ET.fromstring(z.read('xl/workbook.xml')).findall('s:sheets/s:sheet',ns)}
            self.assertEqual(len(sheets),17)
            for name,n in [('Qmin Estimates',5),('Operating Points',500)]:
                xml=ET.fromstring(z.read(f'xl/worksheets/sheet{sheets[name]}.xml'))
                self.assertEqual(len(xml.findall('s:sheetData/s:row',ns))-1,n)
