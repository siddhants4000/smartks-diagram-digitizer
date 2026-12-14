"""CLI for Step 18: inspect PDF representation and export native image candidates.
Run from the project root, using --pdf, --page and --out.
"""
import argparse
import json
from pathlib import Path
from src.diagrams.content import inspect_content


def main():
    """Read a user-selected PDF page and write inventory, overlay and images."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',required=True,type=Path)
    parser.add_argument('--page',required=True,type=int)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--min-area',type=float,default=.05,help='Minimum image/page area fraction (default 0.05)')
    args=parser.parse_args()
    report,images,preview=inspect_content(args.pdf.read_bytes(),args.page,args.min_area)
    report['source_filename']=args.pdf.name
    # Refuse to mix results with older runs in the same output directory.
    if args.out.exists() and any(args.out.iterdir()):
        parser.error('Output directory is not empty; choose a new --out folder.')
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'content_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (args.out/'page_review.png').write_bytes(preview)
    for name,data in images.items(): (args.out/name).write_bytes(data)
    print(f'PDF page: {args.page} / {report["page_count"]}')
    print(f'Vector drawing paths: {report["vector_paths"]}')
    print(f'Displayed images: {report["displayed_images"]}')
    print(f'Large image candidates: {report["large_image_candidates"]}')
    for r in report['images']:
        if r['candidate']:
            print(f'Image {r["image_id"]}: {r["width_px"]} x {r["height_px"]} px | {r["native_file"] or r["extraction_note"]}')
    print('Page evidence:',report['page_evidence'])
    print('Review required: image candidates are not automatically identified as charts.')
    print('Saved:',args.out.resolve())

if __name__=='__main__': main()
