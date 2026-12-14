"""Extract a reviewed raster curve family at printed x-axis label positions."""
import argparse
import json
from pathlib import Path
from src.diagrams.raster_discrete import extract_discrete
from src.diagrams.export import csv_bytes


def main():
    """Read source/config, extract labelled points and write evidence files."""
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('pdf','config','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    result=extract_discrete(args.pdf.read_bytes(),args.pdf.name,json.loads(args.config.read_text(encoding='utf-8-sig')))
    args.out.mkdir(parents=True,exist_ok=True)
    for name in ('points','summary'):
        (args.out/(name+'.csv')).write_bytes(csv_bytes(result[name]))
    (args.out/'metadata.json').write_text(json.dumps(result['metadata'],indent=2,ensure_ascii=False),encoding='utf-8')
    (args.out/'curve_overlay.png').write_bytes(result['overlay'])
    for row in result['summary']:
        print(f"{row['curve_label']} | {row['labelled_points']} labelled points | {row['low_colour_support']} low-support points")
    print('Total labelled points:',len(result['points']))
    print('Output units:',result['points'][0]['x_output_unit'],result['points'][0]['y_output_unit'])
    print('No interpolation between printed x-axis labels.')
    print('Status: preliminary; independent curve review required.')
    print('Saved:',args.out.resolve())


if __name__=='__main__':
    main()
