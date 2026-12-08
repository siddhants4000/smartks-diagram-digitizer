"""Check generated workbook structure, counts and evidence identity.

Use standard-library XML readers to inspect the actual .xlsx package.
These tests do not require Microsoft Excel or a running Streamlit server.
"""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import hashlib
import unittest
import xml.etree.ElementTree as ET
from src.pump_numerical_extractor import extract_numerical
from src.pump_efficiency_verifier import verify_efficiency_labels
from src.pump_chart_detector import detect_charts
from src.pump_excel_exporter import export_excel

NS = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}

class ExcelExporterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path('input/KSB_Etanorm_50Hz.pdf')
        if not path.exists():
            raise unittest.SkipTest('Reference PDF not installed.')
        cls.pdf = path.read_bytes()
        if hashlib.sha256(cls.pdf).hexdigest() != '9e1846261271b35838b93b47a5a812008b06b1686e64522c644c3f20dda86e38':
            raise unittest.SkipTest('Original PDF edition required.')
        cls.data = extract_numerical(cls.pdf,22,'KSB_Etanorm_50Hz.pdf',100,100,1000.)
        cls.verified = verify_efficiency_labels(cls.pdf,22,cls.data)

    def workbook(self, data, verified=None, overlay=None):
        z = ZipFile(BytesIO(export_excel(data,verified,overlay)))
        self.addCleanup(z.close)
        self.assertIsNone(z.testzip())
        root = ET.fromstring(z.read('xl/workbook.xml'))
        sheets = {s.attrib['name']: int(s.attrib['sheetId']) for s in root.findall('s:sheets/s:sheet',NS)}
        return z,sheets

    def records(self,z,sheets,name):
        sheet = ET.fromstring(z.read(f'xl/worksheets/sheet{sheets[name]}.xml'))
        return len(sheet.findall('s:sheetData/s:row',NS))-1

    def test_verified_page22_workbook(self):
        overlay = detect_charts(self.pdf,22,20)['preview_png']
        z,sheets = self.workbook(self.data,self.verified,overlay)
        self.assertEqual(len(sheets),15)
        for name,count in {'Raw Head':3312,'Raw Power':4000,'Raw Npsh':498,
                           'Sampled Head':500,'Sampled Power':500,'Sampled Npsh':200,
                           'Calculated Efficiency':500,'Published Efficiency Checks':31}.items():
            self.assertEqual(self.records(z,sheets,name),count)
        self.assertEqual(len([p for p in z.namelist() if p.startswith('xl/charts/chart') and p.endswith('.xml')]),4)
        self.assertEqual(len([p for p in z.namelist() if p.startswith('xl/media/')]),2)
        # Numeric cells are retained as numbers, not formatted text.
        sheet = ET.fromstring(z.read('xl/worksheets/sheet3.xml'))
        cell = sheet.find("s:sheetData/s:row/s:c[@r='C2']/s:v",NS)
        self.assertAlmostEqual(float(cell.text),self.data['raw']['head'][0]['head_m'],places=10)

    def test_other_page_and_sampling_without_verification(self):
        d = extract_numerical(self.pdf,23,'KSB.pdf',40,40,None)
        z,sheets = self.workbook(d)
        for kind in ('head','power','npsh'):
            self.assertEqual(self.records(z,sheets,'Sampled '+kind.title()),len(d['sampled'][kind]))
        self.assertEqual(self.records(z,sheets,'Published Efficiency Checks'),0)
        self.assertEqual(self.records(z,sheets,'Calculated Efficiency'),0)
        self.assertIn(b'Not run',z.read('xl/sharedStrings.xml'))
        self.assertEqual(len([p for p in z.namelist() if p.startswith('xl/charts/chart') and p.endswith('.xml')]),3)
        with self.assertRaises(ValueError):
            export_excel(d,self.verified)

    def test_failed_checks_retained(self):
        v = verify_efficiency_labels(self.pdf,22,self.data,.001)
        self.assertLess(v['report']['passed'],31)
        z,sheets = self.workbook(self.data,v)
        self.assertEqual(self.records(z,sheets,'Published Efficiency Checks'),31)
        self.assertIn(b'>FAIL<',z.read('xl/sharedStrings.xml'))
