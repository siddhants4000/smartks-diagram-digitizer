# Development log

## 2026-12-04 — PDF inspection

- Input: KSB Characteristic Curves Booklet, 50 Hz, 1311.45/12-EN.
- Pilot: Etanorm 040-025-160, 2900 rpm, 169 mm impeller, page 22.
- Processing: inspected page 22 with PyMuPDF 1.26.7.
- Result: 208 pages in the document; 464 drawing paths and 1 image resource on page 22. Long vector paths are available for inspection.
- Decision: investigate direct vector extraction before raster-image methods.
- Open issues: curve identification, axis calibration, operating limits, accuracy and independent verification.
- Next step: implement and verify coordinate conversion and extraction for one head curve.
