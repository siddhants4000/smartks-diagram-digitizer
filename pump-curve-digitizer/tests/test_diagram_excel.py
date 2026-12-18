"""Tests for the generic workbook, using stdlib XML rather than new dependencies."""
import copy
import io
import math
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import fitz
from src.diagrams.axes import fit_axis
from src.diagrams.xy import extract_xy, list_paths
from src.diagrams.excel import export_diagram_excel

NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}


def workbook_tables(data):
    """Read the generated XLSX cell types and values for assertions."""
    with ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        strings=[''.join(t.text or '' for t in si.findall('.//s:t',NS))
                 for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',NS)]
        names=[s.attrib['name'] for s in ET.fromstring(z.read('xl/workbook.xml')).findall('.//s:sheet',NS)]
        sheets={}
        for i,name in enumerate(names,1):
            rows=[]
            for row in ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml')).findall('.//s:sheetData/s:row',NS):
                items={}
                for c in row.findall('s:c',NS):
                    assert c.find('s:f',NS) is None, 'Unexpected formula'
                    v=c.find('s:v',NS)
                    if v is None: continue
                    col=''.join(x for x in c.attrib['r'] if x.isalpha())
                    items[col]=strings[int(v.text)] if c.attrib.get('t')=='s' else float(v.text)
                rows.append(items)
            if rows:
                headings=rows[0]
                sheets[name]=[{headings[k]:v for k,v in r.items() if k in headings} for r in rows[1:]]
            else: sheets[name]=[]
        images=[z.read(n) for n in z.namelist() if n.startswith('xl/media/')]
    return sheets,images


def vector_result():
    """Run the actual shared vector backend on a tiny synthetic chart."""
    with fitz.open() as doc:
        page=doc.new_page(width=240,height=240)
        page.insert_text((20,210),'Flow [m3/h]'); page.insert_text((20,15),'Head [m]')
        shape=page.new_shape();shape.draw_polyline([fitz.Point(30,40),fitz.Point(80,60),fitz.Point(130,140)])
        shape.finish(closePath=False);shape.commit();pdf=doc.tobytes()
    bounds=[20,20,150,180];paths,_=list_paths(pdf,1,bounds)
    return extract_xy(pdf,1,'=literal filename.pdf',bounds,[paths[0]['path_index']],
                      [(30,0),(80,5),(130,10)],[(40,100),(90,50),(140,0)],'Flow [m3/h]','Head [m]',sample_count=11)


def raster_fixture(mode):
    """Representative result schema; no manufacturer PDF required for unit tests."""
    overlay=vector_result()['overlay']
    base=dict(source_filename='@literal.pdf',source_sha256='a'*64,pdf_page=8,image_id=3,
              curve_label='Water',point_id=1,x_source_label='Flow',y_source_label='Pressure',
              x_source_unit='lpm',y_source_unit='bar',x_output_unit='m3/s',y_output_unit='Pa',
              x_source_value=100.,y_source_value=1.5,x_value=100/60000,y_value=150000.,data_origin='pixel estimate')
    x=fit_axis([(10,0),(20,100),(30,200)],'x');y=fit_axis([(10,3),(20,2),(30,1)],'y')
    check={'pixel':25,'printed_value':1.5,'calibrated_value':1.5,'pixel_error':0.,'result':'PASS'}
    context={'manufacturer':'Example','approach_temperature_difference_K':6}
    if mode=='continuous':
        axes={'x':dict(calibration=x,check_ticks=[dict(check,printed_value=150,calibrated_value=150)],source_label='Flow'),
              'y':dict(calibration=y,check_ticks=[check],source_label='Pressure')}
        return dict(mode=mode,raw=[base],sampled=[dict(base,data_origin='interpolated')],summary=[dict(curve_label='Water',raw_columns=1,sampled_points=1)],
                    metadata={'calibration':{'axes':axes},'curve_config':{'source_context':context},'status':'preliminary'},
                    overlay=overlay,prepared_chart=overlay,calibration_overlay=overlay)
    return dict(mode=mode,points=[dict(base,review_status='low_colour_support_review'),dict(base,point_id=2,x_source_value=175,x_value=175/60000,review_status='preliminary_review')],
                summary=[dict(curve_label='Water',labelled_points=2,low_colour_support=1)],metadata={'configuration':{'source_context':context},'y_calibration':y,'y_checks':[check],
                'x_method':'reviewed labelled positions only; no interpolation','status':'preliminary'},overlay=overlay,prepared_chart=overlay)


class DiagramExcelTests(unittest.TestCase):
    def test_vector_values_and_units(self):
        r=vector_result(); tables,images=workbook_tables(export_diagram_excel(r,'pumps','vector'))
        self.assertEqual(len(tables['Raw Data']),3); self.assertEqual(len(tables['Sampled Data']),11)
        self.assertAlmostEqual(tables['Sampled Data'][5]['x_value'],5)
        self.assertEqual(tables['Sampled Data'][0]['source_filename'],'=literal filename.pdf')
        self.assertEqual(tables['Calibration Checks'],[])
        self.assertIn('no SI conversion',dict((row['Item'],row.get('Value')) for row in tables['Overview'])['Units policy'])
        self.assertIn(r['overlay'],images)

    def test_continuous_and_metadata(self):
        r=raster_fixture('continuous'); snapshot=copy.deepcopy(r)
        tables,images=workbook_tables(export_diagram_excel(r,'cdus','continuous'))
        row=tables['Sampled Data'][0];self.assertAlmostEqual(row['x_value'],100/60000);self.assertEqual(row['y_value'],150000)
        self.assertEqual(row['source_filename'],'@literal.pdf'); self.assertEqual(len(tables['Calibration Checks']),2)
        self.assertEqual(len(tables['Calibration Ticks']),6);self.assertEqual(r,snapshot)
        self.assertEqual(dict((row['field'],row['value']) for row in tables['Source Context'])['approach_temperature_difference_K'],6)
        self.assertIn(r['overlay'],images)

    def test_discrete_flags_and_no_interpolation(self):
        r=raster_fixture('discrete');tables,_=workbook_tables(export_diagram_excel(r,'cdus','discrete'))
        self.assertNotIn('Sampled Data',tables);self.assertNotIn('Raw Data',tables)
        self.assertEqual([x['x_source_value'] for x in tables['Labelled Points']],[100,175])
        self.assertEqual(len(tables['Review Flags']),1);self.assertEqual(tables['Review Flags'][0]['review_status'],'low_colour_support_review')
        self.assertEqual(len(tables['Calibration Checks']),1)

    def test_guards_and_component_independence(self):
        r=raster_fixture('continuous')
        for component in ('pumps','chillers','cooling_towers','dry_coolers','cdus','heat_exchangers','crah','crac'):
            tables,_=workbook_tables(export_diagram_excel(r,component,'continuous'))
            self.assertEqual(tables['Overview'][0]['Value'],component)
            self.assertEqual(tables['Sampled Data'][0]['y_value'],150000)
        with self.assertRaises(ValueError):export_diagram_excel(r,'cdus','discrete')
        r['sampled'][0]['x_value']=math.nan
        with self.assertRaises(ValueError):export_diagram_excel(r,'cdus','continuous')

if __name__=='__main__': unittest.main()
