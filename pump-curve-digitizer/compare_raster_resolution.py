"""Run the reviewed KSB power-curve resolution benchmark from the project root."""
import argparse
import json
from pathlib import Path
from src.pump_numerical_extractor import extract_numerical
from src.diagrams.raster_quality import run_resolution_experiment


def main():
    """Read source/configuration, construct vector reference and export comparison."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pdf',type=Path,required=True);p.add_argument('--config',type=Path,default=Path('examples/ksb_power_p22_resolution.json'));p.add_argument('--out',type=Path,default=Path('output/resolution_ksb_p22'))
    args=p.parse_args();cfg=json.loads(args.config.read_text(encoding='utf-8'));pdf=args.pdf.read_bytes()
    # Existing automatic vector adapter supplies the reference and fixed axes.
    data=extract_numerical(pdf,cfg['pdf_page'],args.pdf.name,40,40,None)
    panel=next(p for p in data['metadata']['panels'] if p['characteristic']=='power')
    records=[r for r in data['raw']['power'] if r['impeller_diameter_mm']==cfg['impeller_diameter_mm']]
    ref=[(r['flow_m3_h'],r['pump_power_kW']) for r in records]
    summary,rows=run_resolution_experiment(pdf,cfg['pdf_page'],panel,ref,cfg,args.out)
    report=dict(source_filename=args.pdf.name,configuration=cfg,calibration=panel,reference_vertex_count=len(ref),x_unit='m3/h',y_unit='kW',summary=summary,
                notes=['Fixed vector-derived calibration isolates raster tracing resolution; not end-to-end screenshot calibration.', 'Search corridor is a rough visual guide, not exact reference curve values.', 'Common target IDs are evaluated at each resolution’s actual nearest pixel-centre flow.', 'Rejected points stay blank. Reference is graphical, not manufacturer measurement ground truth.', 'One reviewed solid curve only; no JPEG or scan-quality experiment.'])
    (args.out/'experiment_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    for s in summary:
        mae='N/A' if s['common_mae'] is None else f"{s['common_mae']:.6f} kW"
        print(f"{s['dpi']} DPI | {s['accepted']}/{s['requested']} accepted | common MAE {mae}")
    print(f"Common accepted target positions: {summary[0]['common_count']}")
    print('Saved:',args.out.resolve())


if __name__=='__main__':main()
