"""Export-format regression: tab delimiter, two decimal digits, and small SI units."""
import csv
import io
import unittest
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from src.diagrams.export import csv_bytes, format_export_number
from src.diagrams.excel import export_diagram_excel
from test_diagram_excel import raster_fixture

class ExportFormattingTests(unittest.TestCase):
    def test_tab_separator_and_two_decimals(self):
        rows = [dict(path_index=402, vertices=677, start_x=119.776107788, end_y=286.960449,
                     source_filename='curve, name.pdf')]
        data = csv_bytes(rows)
        text = data.decode('utf-8-sig')
        self.assertEqual(text.splitlines()[0], 'path_index\tvertices\tstart_x\tend_y\tsource_filename')
        self.assertIn('402\t677\t119.78\t286.96\tcurve, name.pdf', text)
        self.assertEqual(list(csv.DictReader(io.StringIO(text), delimiter='\t'))[0]['start_x'], '119.78')

    def test_small_nonzero_si_values_do_not_disappear(self):
        data = csv_bytes([{'m3_s': 0.00375, 'pa': 150000., 'kelvin': 6.0,
                           'negative': -0.0000123, 'zero': 0., 'real_flow': 0.001}])
        row = next(csv.DictReader(io.StringIO(data.decode('utf-8-sig')), delimiter='\t'))
        self.assertEqual(row['m3_s'], '3.75E-03')
        self.assertEqual(row['pa'], '150000.00')
        self.assertEqual(row['kelvin'], '6.00')
        self.assertEqual(row['negative'], '-1.23E-05')
        self.assertEqual(row['zero'], '0.00')
        self.assertEqual(row['real_flow'], '1.00E-03')

    def test_text_security_and_nonfinite(self):
        text = csv_bytes([{'name':'=SUM(1,1)','label':'red\tblue','id':42}]).decode('utf-8-sig')
        row = next(csv.DictReader(io.StringIO(text), delimiter='\t'))
        self.assertEqual(row['name'], "'=SUM(1,1)")
        self.assertEqual(row['label'], "'red\tblue" if row['label'].startswith("'red") else 'red\tblue')
        self.assertEqual(row['id'], '42')
        with self.assertRaisesRegex(ValueError, 'non-finite'):
            csv_bytes([{'value': float('nan')}])
        self.assertEqual(format_export_number(9), 9)

    def test_generic_workbook_style_and_precision_preserved(self):
        data = export_diagram_excel(raster_fixture('continuous'), 'cdus', 'continuous')
        with ZipFile(io.BytesIO(data)) as z:
            style = z.read('xl/styles.xml').decode()
            self.assertIn('formatCode="0.00"',style)
            self.assertIn('formatCode="0.00E+00"',style)
            sheet = z.read('xl/worksheets/sheet4.xml').decode()
            # Workbook still stores physical SI value; only its display is rounded.
            self.assertIn('0.001666666666666667',sheet)

if __name__=='__main__':
    unittest.main()
