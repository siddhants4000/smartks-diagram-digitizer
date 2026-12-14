"""Command-line demonstration of reviewed raster calibration (Step 19)."""
import argparse
import json
from pathlib import Path
from src.diagrams.raster_calibration import native_chart, calibrate_raster


def main():
    """Load the selected PDF/configuration; save calibrated image and evidence."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pdf',type=Path,required=True)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    config=json.loads(args.config.read_text(encoding='utf-8-sig'))
    png,meta=native_chart(args.pdf.read_bytes(),config['pdf_page'],config['image_id'])
    config['source_filename']=args.pdf.name
    report,overlay=calibrate_raster(png,meta,config)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'prepared_chart.png').write_bytes(png)
    (args.out/'calibration_overlay.png').write_bytes(overlay)
    (args.out/'calibration_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f"Image: {meta['width_px']} x {meta['height_px']} px")
    print(f"Soft mask: {'composited' if meta['soft_mask_xref'] else 'not present'}")
    for axis,a in report['axes'].items():
        c=a['calibration']
        print(f"{axis.upper()} axis: {a['source_label']} | {c['scale']}")
        print(f"  slope: {c['slope']:.9f} | intercept: {c['intercept']:.9f}")
        for check in a['check_ticks']:
            print(f"  withheld tick {check['printed_value']:g}: {check['calibrated_value']:.6f} {a['unit']} | {check['result']}")
    print(f"Calibration checks: {report['checks_passed']}/{report['checks_total']}")
    print('Curve extraction not yet performed.')
    print('Saved:',args.out.resolve())

if __name__=='__main__': main()
