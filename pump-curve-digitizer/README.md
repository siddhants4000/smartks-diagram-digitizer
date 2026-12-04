# Pump Curve Digitizer

SMART-KS — initial PDF inspection stage.

## Setup
Extract the ZIP and open the `pump-curve-digitizer` folder in VS Code. In its terminal, run:

```sh
python -m pip install -r requirements.txt
python src/inspect_pdf.py
```

The script defaults to page 22 of the included KSB 50 Hz booklet. To inspect another page, run `python src/inspect_pdf.py --page 56`.

## Structure
- `input/`: original manufacturer PDF (1311.45/12-EN), renamed without changing its contents.
- `src/`: Python code for inspecting PDF vector drawings.
- `output/`: reserved for future extracted CSV files and verification plots.
- `tests/`: reserved for future automated tests.
- `DEVELOPMENT_LOG.md`: dated decisions, results and open issues.

## Scope
Start with Etanorm 040-025-160, 2900 rpm, 169 mm impeller, page 22. The current script only inspects the PDF; it does not yet digitise or validate curves. Long drawing paths are candidates requiring identification.

## Source handling
The manufacturer booklet contains redistribution restrictions. Keep the input PDF local; it is excluded from Git by `.gitignore`. Obtain appropriate permission before sharing the original PDF or derived material publicly.
