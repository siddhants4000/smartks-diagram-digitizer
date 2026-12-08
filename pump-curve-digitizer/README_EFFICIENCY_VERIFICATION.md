# Step 13 — Published efficiency verification

Install this patch over Step 12 in the existing project root. It replaces `pump_workspace.py` and `src/pump_numerical_extractor.py`, adds `src/pump_efficiency_verifier.py` and its tests. All original pilot scripts stay unchanged. No additional dependencies.

1. Restart `python -m streamlit run app.py`.
2. Select Pumps, upload the original KSB catalogue and select a supported individual chart.
3. Detect charts and review the proposed associations. Enable calculated efficiency, confirm reference density and shaft-power interpretation and extract numerical data.
4. Scroll to section 6, select a preliminary comparison tolerance (default 0.3 percentage points) and click Verify published efficiency labels.
5. Download the verification CSV, PNG and JSON separately from the numerical ZIP.

## Where the data are generated

`src/pump_efficiency_verifier.py`: numbered STEP 1–6 comments describe grouping raw curves, inventorying source labels, locating actual vector ticks and matching printed text, assigning each tick by geometric proximity to a head curve, calculating efficiency at that flow and checking completeness. The label inventory uses the tested Etanorm text order between Qmin and the efficiency symbol. Tick geometry thresholds are layout assumptions, not fixed page-specific coordinates. Unsupported or ambiguous matches stop rather than guess. The tolerance does not influence association or label detection.

The continuous efficiency CSV still has user-selected resolution. The manufacturer-published labels remain discrete, independent of the requested sample count. Increasing sample count does not increase published information. In the numerical metadata, the internal detector's two-marker setting is now omitted to avoid confusing it with the separate UI preview count.

## Tests and limitations

`python -m unittest discover -s tests -v` from the project root. Reference tests require `input/KSB_Etanorm_50Hz.pdf` with the original hash. At density 1000 kg/m³ and tolerance 0.3 pp, expected page counts are 31, 23, 27 and 27 on pages 22, 23, 56 and 130 respectively. These are preliminary consistency tests. Other layouts may not work. Qmin and complete operating limits, NPSH flow-axis independent validation, full booklet testing and automatic Excel export remain pending. Streamlit browser testing on Windows remains to be done.
