# SMART-KS — Pump PDF inspection update

Copy these files into the existing project root, retaining their folder structure.
Replace `app.py` and `requirements-ui.txt`; add `pump_workspace.py` and
`src/pump_pdf_reader.py`. Keep all existing extraction scripts and outputs.

Run `python -m pip install -r requirements-ui.txt` and then double-click
`Launch_SMART_KS.bat` (or use `python -m streamlit run app.py`). Open Pumps,
upload the original KSB booklet and select page 22. Try pages 23 and 56 to
see the different model and speed values read from the chosen page.

## Code guide
- `app.py` — existing navigation, now routes Pumps to the workspace.
- `pump_workspace.py` — upload, 1-based page input, preview, detected source
  information and JSON download. Calls the reader with the actual selected file/page.
- `src/pump_pdf_reader.py` — opens PDF bytes, renders the selected page, reads
  selectable text and matches Etanorm heading, edition, figure, diameter and axis
  label patterns. Retains original source text and SHA-256 file identity.

## Scope and limitations
The page number and upload are dynamic. The detected values are text-derived
candidates, not verified curve assignments. Metadata recognition targets Etanorm
layout; no OCR, generic manufacturer recognition, axis calibration, curve
extraction, sampling or numerical CSV/Excel export is implemented here yet.
The JSON is inspection evidence, not a numerical characteristic dataset.
