# SMART-KS Cooling Component Data Digitizer — dashboard

This is an additive update to the existing pump-curve-digitizer project.
Copy `app.py`, `requirements-ui.txt` and this guide into the project root,
next to the existing README.md and requirements.txt. Do not replace src/,
input/, output/ or the existing pilot files.

From the project root in your existing Python environment:

```cmd
python -m pip install -r requirements-ui.txt
python -m streamlit run app.py
```

Open the local URL printed by Streamlit (normally http://localhost:8501).
Click any of the eight components, then return using the sidebar or Back
button. Stop the server with Ctrl+C in the terminal.

## Current scope

- Home dashboard, eight component cards and persistent sidebar navigation.
- Component workspaces show an honest development status.
- The Pumps page is a placeholder for the next development stage; the
  existing manually configured KSB Etanorm pilot scripts remain separate.
- No PDF upload, extraction, dynamic calibration or export is implemented
  in this dashboard increment. Component menu headings are a fixed UI
  registry; manufacturer labels will be read by the future extraction engine.
- No PDF files or manufacturer data are included in this update.

## Smoke test on your computer

1. Launch the app; check all eight cards appear.
2. Open Pumps; check that its status and planned controls appear.
3. Return to Home using Back, then choose Chillers.
4. Confirm the planned module notice appears, and use sidebar Home.
5. Confirm the existing pilot can still run independently from src/.

## Next development step

Implement the Pumps workspace with PDF upload, page selection and a page
preview, then connect a validated dynamic extraction engine. Preserve the
raw vectors, resampled points and calculated efficiency as distinct data.
