# Verification report — Version 3 diagram refactor

## Environment

Python 3.13.5, PyMuPDF 1.26.7, NumPy 2.3.5, XlsxWriter 3.2.9. Original uploaded reference PDF matches the SHA-256 documented in README. Streamlit not installed in the revision environment; local browser smoke testing remains outstanding.

## Automated checks

Command: `python -m unittest discover -s tests -v`

**23/23 tests passed**: 19 existing KSB regression tests and 4 new component-independent tests. See `test_results.txt` for the actual runner log. The new tests cover linear fitting/inversion, logarithmic calibration and plotted-coordinate sampling, invalid log ticks and inconsistent calibration, bounded interpolation and use of the same vector extractor with two synthetic sets of axis labels.

The existing tests cover original reference drawing associations, different reference pages/speeds, raw and sample counts, efficiency verification, Excel export and Qmin/operating-point generation. All passed after moving common algorithms out of pump-specific modules. Python source compilation was also checked.

## Additional real-document comparison

On KSB page 22, the shared reviewed XY engine used the upper panel, suggested tick positions and five manually confirmed paths (402, 408, 412, 416, 420), linear axes, source labels `Q [m³/h]` and `H [m]` and 40 samples per curve. Results:

- 3,312 raw source vertices and 200 sampled rows.
- Maximum absolute difference against the automatic pump engine's raw head coordinates: 0.0 m³/h in flow and 0.0 m in head (same calibration and path order).
- This is a software equivalence check, not an independent measurement accuracy claim.

## Manual browser smoke test checklist

- [ ] Install both requirements files and launch the local dashboard.
- [ ] Navigate to Pumps → Automatic KSB Etanorm; reproduce page 22 counts, efficiency checks, Qmin and Excel export.
- [ ] Switch to Reviewed XY diagram; choose the upper plot, printed labels, linear scales, reviewed ticks, 5 paths, 40 samples. Confirm 3,312/200 counts and download the ZIP.
- [ ] Change numerical point count, marker count and page; confirm stale results are not shown.
- [ ] Open another component category and verify the same reviewed XY controls are available.
- [ ] Test on an independently reviewed non-pump manufacturer chart, then confirm exported units and numeric values.

## Not established by these checks

No new full-catalogue audit; no automatic non-pump recognition; no independent engineer-verified error bounds; no support for contours, closed/non-monotonic curve paths, scanned charts or automatic generic unit conversion. Generic XY export is CSV/JSON/PNG, not the pump-specific Excel workbook. Separate Step 17 NPSH-label change remains unmerged because it is not present in the uploaded baseline. The baseline audit reports the known extraction failures. No operational safety approval is implied.
