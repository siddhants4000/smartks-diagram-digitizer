# Step 18 — PDF content inspection and native raster image extraction

Date: 10 December 2026. Add the three new Python files to the latest project; no existing Python file or dependency needs replacing. The application interface is unchanged. This diagnostic is component-independent and reuses `src/diagrams/pdf.py`.

## Run from the folder containing app.py

Copy the Rittal CDU In-Row PDF (`3343200_Technical_Data_sheet_EN.pdf`) into the local `input/` directory. Keep manufacturer documents local, subject to project permissions. Run:

```text
python inspect_diagram_content.py --pdf input/KSB_Etanorm_50Hz.pdf --page 22 --out output/content_ksb_p22
python inspect_diagram_content.py --pdf input/3343200_Technical_Data_sheet_EN.pdf --page 10 --out output/content_cdu_p10
python -m unittest discover -s tests -v
```

Use a fresh output directory for each run. `--min-area 0.05` (default) selects image placements covering at least 5% of the visible page area. It is a review heuristic, not a threshold for chart identity or image quality. All displayed image placements are still listed. Lower it to inspect small figures. Native image bytes are retrieved where the xref is available; inline/unresolved images and transparency masks are explicitly limited.

## Output

- `content_report.json`: source SHA-256, one-based page, vector drawing count, all displayed image occurrences, bounding boxes in PDF points, native pixel dimensions, effective DPI along the image axes, image candidate selection and image hashes.
- `page_review.png`: original page preview with candidate rectangles and IDs.
- `image_XX.ext`: candidate images extracted at native resolution; no rescaling. IDs refer to the displayed-image inventory, not curve IDs.

## Verified examples

| PDF/page | Vector paths | Displayed images | Large image candidates |
|---|---:|---:|---:|
| KSB Etanorm 50 Hz, p.22 | 464 | 27 | 0 |
| Rittal CDU In-Row 3343.200, p.10 | 1 | 4 | 2 |

The KSB displayed-image count includes small inline image fragments. The two large CDU images are 1340 × 752 and 1340 × 751 pixels. The page preview confirms the upper and lower performance charts correspond to 4 K and 6 K ATD. This is not automatic chart classification: images can be logos or photos, and paths can be borders. The selected image content must be reviewed.

## Testing and next step

All 26 tests passed (23 existing, 3 new). See `STEP18_TEST_RESULTS.txt`. The inspection module is a backend/CLI milestone only. No numerical raster curves have been extracted in this step. Next: manually confirm pixel-axis ticks and selected curve region on the native upper CDU image, reuse `fit_axis` and `convert` from `src/diagrams/axes.py`, then implement colour-based extraction and visual review.
