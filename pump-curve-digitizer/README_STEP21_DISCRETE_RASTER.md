# Step 21 — Reviewed raster curve families at labelled flow positions

Install over Step 20. All files in this patch are new; no dependencies or existing modules are changed.

## Run from project root

```powershell
python extract_discrete_raster_chart.py --pdf input/3343230_Technical_Data_sheet_EN.pdf --config examples/cdu_capacity_p8_discrete.json --out output/raster_capacity_cdu_p8
python -m unittest discover -s tests -p "test_raster*.py" -v
```

The example uses the exact Rittal 3343.230 datasheet, page 8 image 4, 945 × 661 native pixels. The page text gives FWS inlet temperature 27°C, FWS water and TCS PG25. The chart title gives 6 K ATD. Five legend labels specify TCS flow rates. Source identity, all conditions, and explicit SI conversion factors are retained.

## Why a different diagram workflow?

The printed x labels 0, 75, 125, 175, 225, 250 and 275 lpm are nearly equally spaced visually but not numerically. A global linear fit is rejected by the existing shared calibration. The chart may be using category positions. Until the manufacturer confirms the intended interpolation, extract only at explicitly labelled positions. Do not request 100 arbitrary samples per curve or infer a continuous physical x mapping here. The discrete workflow is generic; the example JSON is source-specific and manually reviewed. It reuses native image/mask preparation and the shared y-axis calibration.

## Method and evidence

1. `native_chart()` retrieves the original image and composites its mask; check the PDF hash, page, image ID and dimensions.
2. `extract_discrete()` reads the explicitly reviewed x labels and integer pixel columns. It fits the y scale with `fit_axis()` and checks a withheld tick at 100 kW. The check predicts about 100.03184 kW.
3. `colour_column()` selects RGB pixels within the plot at each labelled column; the tolerance is 12 RGB-distance units for each of the five curves. The two reds and two greys are kept separate. Reject multiple matching runs, overlapping colour ranges and unexpected or missing curve coverage. No interpolation or extrapolation is performed.
4. `convert()` maps the matching run's vertical midpoint to capacity. The x value is the printed label. Flow is converted from lpm to m³/s (divide by 60,000), capacity from kW to W (multiply by 1,000). Printed values, pixel centres and matching counts are preserved for traceability. TCS flow and other source conditions accompany each row as JSON fields.
5. Export `points.csv`, `summary.csv`, `metadata.json` and `curve_overlay.png`. All 23 estimated points are marked; green denotes ordinary preliminary estimates, orange denotes low colour support (one matching pixel). The light-grey TCS 225 lpm series at FWS 75 lpm needs extra review. This flag is not a quantified uncertainty. The TCS 75 lpm curve ends at FWS 175 lpm; no points are generated at 225 or 250 lpm for it.

## Verification and limits

The four new tests and nine previous raster tests passed on the reference PDF. Expected counts by TCS label: 3, 5, 5, 5, 5. The method does not automatically recognise labels, detect categorical axes, resolve arbitrary overlaps, or trace dashed curves. Correct tick/colour/coverage associations depend on human review of the exact source. Values are graphical estimates, not original manufacturer measurements. Independent numerical validation is still pending. This patch does not alter Streamlit or rerun the full pump regression suite. The next stage is a controlled resolution comparison using the same vector chart as a reference.
