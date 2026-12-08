# Step 14 — Automatic consolidated Excel export

## Install and run

Copy this update into the existing project root, preserving the pilot scripts.
Stop Streamlit (Ctrl+C), then run:

```sh
python -m pip install -r requirements-ui.txt
python -m streamlit run app.py
```

Upload the PDF in Pumps, select a page, detect curves, review associations,
choose sampling settings, and extract. To include published efficiency checks,
enable calculated efficiency, confirm the density and shaft-power assumption,
and run section 6. Section 7 downloads `pump_page_<page>_consolidated.xlsx`.
If section 6 has not been run, the workbook explicitly marks the checks as
not generated. Changed input/settings invalidate the previous UI request.

## Where each part of the workbook comes from

`src/pump_excel_exporter.py` is an export-only module. It does not identify
curves or generate new engineering values. Its numbered comments explain:

1. Confirm evidence is from the same PDF, page and density.
2. Create an in-memory workbook using XlsxWriter. The Overview counts the
   actual rows in the numerical result and reports the verification status.
3. Copy existing rows into filterable worksheets. Raw points, interpolated
   points, calculated efficiency and published comparisons stay separate.
4. Preserve original source labels, standardized column mapping and complete
   metadata (large metadata fields are split into numbered parts).
5. Build Excel scatter charts from the sampled tables; no new interpolation.
6. Embed the source overlays from the current request.

`pump_workspace.py` connects the download button to the exporter. The numerical
values still originate in `pump_numerical_extractor.py`; the manufacturer
comparison values originate in `pump_efficiency_verifier.py`. Source text is
written as literal text, not executable Excel formulas or automatic hyperlinks.

## Test

```sh
python -m unittest discover -s tests -v
```

The workbook has 15 worksheets, including Overview, Curve Summary, six raw and
sampled tables, Calculated Efficiency, Published Efficiency Checks, Source
Labels, Column Mapping, Metadata, Charts, and Visual Evidence. Optional tables
are explicitly marked when not generated. The original CSV ZIP remains available.

## Limitations

This is an export of the experimental Etanorm detector, not independent accuracy
certification. Qmin, full operating limits, independent NPSH flow-axis validation,
frequency/material/fluid conditions from booklet notes, and full catalogue testing
remain pending. Charts show plotted domains, not approved operating ranges.
Excel exports separate per-curve tables; they do not yet create a common-flow
wide operating-point table. Standardized column names are documented mappings,
not literal manufacturer headings. Windows/Streamlit and Excel display should
be checked locally. No original source document is included in this update.
