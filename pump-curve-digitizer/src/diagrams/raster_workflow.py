"""Connect reviewed raster configurations to the existing extraction engines.

This module has no Streamlit dependency. It checks the selected source before
routing a request, then packages the original numerical results for download.
It deliberately does not invent axis positions, curve identities or units.
"""
import hashlib
import io
import json
from pathlib import Path
import zipfile

from .export import csv_bytes
from .raster_calibration import native_chart, calibrate_raster
from .raster_curves import extract_raster_curves
from .raster_discrete import extract_discrete

IDENTITY_KEYS = ('source_sha256', 'pdf_page', 'image_id', 'width_px', 'height_px')
CONTINUOUS = 'continuous'
DISCRETE = 'discrete'


def source_identity(meta):
    """Return the exact document, page, image and dimensions for a configuration."""
    return {key: meta[key] for key in IDENTITY_KEYS}


def matching_preset(meta, mode, examples_dir):
    """Load an example only when its stored source identity matches the image.

    A different PDF revision or image must be reviewed separately, even when
    it has the same filename. No example is silently rebound to another PDF.
    """
    folder = Path(examples_dir)
    if mode == CONTINUOUS:
        names = ('cdu_pressure_p8_calibration.json', 'cdu_pressure_p8_curves.json')
    elif mode == DISCRETE:
        names = ('cdu_capacity_p8_discrete.json',)
    else:
        raise ValueError('Unknown raster mode.')
    if any(not (folder / name).is_file() for name in names):
        return None
    configs = [json.loads((folder / name).read_text(encoding='utf-8')) for name in names]
    if source_identity(configs[0]) != source_identity(meta):
        return None
    if mode == CONTINUOUS:
        return {'calibration': configs[0], 'curves': configs[1]}
    return {'discrete': configs[0]}


def blank_configuration(meta, mode, filename):
    """Create a source-bound template with empty fields requiring user review.

    Whole-image bounds are a starting region, not recognised plot bounds.
    Blank axis labels, ticks, units and curves prevent accidental extraction.
    """
    identity = source_identity(meta)
    base = dict(identity, source_filename=filename,
                bounds_px=[0, 0, meta['width_px']-1, meta['height_px']-1])
    def axis_template():
        return dict(source_label='', unit='', scale='linear', fit_ticks=[], check_ticks=[])
    def unit_template():
        return dict(source_unit='', output_unit='', factor=None)
    units = {'x': unit_template(), 'y': unit_template()}
    if mode == CONTINUOUS:
        return {'calibration': dict(base, x=axis_template(), y=axis_template()),
                'curves': dict(identity, units=units, curves=[], source_context={})}
    if mode == DISCRETE:
        return {'discrete': dict(base, x=dict(source_label='', unit='', label_positions=[]),
                                y=axis_template(), units=units, curves=[], source_context={})}
    raise ValueError('Unknown raster mode.')


def check_configuration(config, meta, mode):
    """Reject edited or uploaded configurations that refer to another image."""
    if mode == CONTINUOUS:
        if source_identity(config['calibration']) != source_identity(meta):
            raise ValueError('Calibration source does not match selected image.')
        for key in ('source_sha256', 'pdf_page', 'image_id'):
            if config['curves'][key] != meta[key]:
                raise ValueError('Curve configuration source does not match selected image.')
    elif mode == DISCRETE:
        if source_identity(config['discrete']) != source_identity(meta):
            raise ValueError('Discrete configuration source does not match selected image.')
    else:
        raise ValueError('Unknown raster mode.')


def request_fingerprint(meta, mode, config, filename, points=None, markers=None):
    """Hash all effective inputs; changed settings invalidate old results."""
    request = dict(source=source_identity(meta), mode=mode, configuration=config,
                   filename=filename, points=points, markers=markers)
    return hashlib.sha256(json.dumps(request, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode('utf-8')).hexdigest()


def run_reviewed_raster(pdf, filename, meta, mode, config, points=100, markers=20):
    """Run the existing continuous or discrete backend with matching source.

    Return the backend tables unchanged plus the prepared image and, for
    continuous mode, its calibration overlay. Discrete x positions are never
    interpolated, and its backend marks every extracted position.
    """
    check_configuration(config, meta, mode)
    png, current = native_chart(pdf, meta['pdf_page'], meta['image_id'])
    if source_identity(current) != source_identity(meta):
        raise ValueError('Selected source changed; inspect the PDF again.')
    if mode == CONTINUOUS:
        cal = dict(config['calibration'], source_filename=filename)
        report, overlay = calibrate_raster(png, current, cal)
        if report['checks_passed'] != report['checks_total']:
            raise ValueError('Calibration requires review; no numerical output generated.')
        result = extract_raster_curves(pdf, filename, cal, config['curves'], points, markers)
        return dict(result, prepared_chart=png, calibration_overlay=overlay,
                    mode=mode)
    result = extract_discrete(pdf, filename, config['discrete'])
    return dict(result, prepared_chart=png, mode=mode)


def export_reviewed_raster(result):
    """Package the exact backend rows, metadata and review images into a ZIP."""
    buf = io.BytesIO()
    names = ('raw', 'sampled', 'summary') if result['mode'] == CONTINUOUS else ('points', 'summary')
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.writestr(name + '.csv', csv_bytes(result[name]))
        z.writestr('metadata.json', json.dumps(result['metadata'], ensure_ascii=False, indent=2, allow_nan=False))
        z.writestr('prepared_chart.png', result['prepared_chart'])
        z.writestr('curve_overlay.png', result['overlay'])
        if 'calibration_overlay' in result:
            z.writestr('calibration_overlay.png', result['calibration_overlay'])
    return buf.getvalue()
