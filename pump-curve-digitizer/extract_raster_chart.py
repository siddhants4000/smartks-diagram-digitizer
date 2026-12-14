"""Run the Step 20 reviewed solid-colour raster curve extraction."""
import argparse
import json
from pathlib import Path
from src.diagrams.raster_curves import extract_raster_curves
from src.diagrams.export import csv_bytes


def main():
    """Load source/configuration and save numerical tables and evidence."""
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('pdf','calibration','curves','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--points',type=int,default=100)
    p.add_argument('--markers',type=int,default=20)
    a=p.parse_args()
    # Recalibrate the exact selected PDF instead of trusting a stale PNG.
    result=extract_raster_curves(a.pdf.read_bytes(),a.pdf.name,
        json.loads(a.calibration.read_text(encoding='utf-8-sig')),
        json.loads(a.curves.read_text(encoding='utf-8-sig')),a.points,a.markers)
    a.out.mkdir(parents=True,exist_ok=True)
    for k in ('raw','sampled','summary'):
        (a.out/(k+'.csv')).write_bytes(csv_bytes(result[k]))
    (a.out/'metadata.json').write_text(json.dumps(result['metadata'],indent=2,ensure_ascii=False),encoding='utf-8')
    (a.out/'curve_overlay.png').write_bytes(result['overlay'])
    for s in result['summary']:
        print(f"{s['curve_label']} | {s['raw_columns']} pixel columns | {s['sampled_points']} sampled points | X {s['x_source_start']:.3f} to {s['x_source_end']:.3f}")
    print('Raw centre estimates:',len(result['raw']))
    print('Sampled rows:',len(result['sampled']))
    print('Output units:',result['raw'][0]['x_output_unit'],result['raw'][0]['y_output_unit'])
    print('Status: preliminary; visual review and independent curve checks required.')
    print('Saved:',a.out.resolve())

if __name__=='__main__': main()
