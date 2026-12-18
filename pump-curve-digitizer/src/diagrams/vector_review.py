"""Optional reviewed metadata, units and held-out checks for vector XY results.

Keep coordinate extraction separate from engineering interpretation. All
choices are explicit; no unit or curve name is inferred from PDF text.
The existing extractor remains unchanged and callers can keep its old schema.
"""
from copy import deepcopy
import math
from .axes import convert, invert

# An explicit, small registry of source-to-SI conversions. Temperature
# differences are distinct from absolute temperatures (offset applies only
# to the latter). These choices do not identify which unit the PDF uses.
UNIT_OPTIONS = {
    'As printed (no conversion)': None,
    'm³/h → m³/s': ('m3/h', 'm3/s', 1/3600, 0),
    'lpm → m³/s': ('lpm', 'm3/s', 1/60000, 0),
    'm³/s → m³/s': ('m3/s', 'm3/s', 1, 0),
    'm → m': ('m', 'm', 1, 0),
    'bar → Pa': ('bar', 'Pa', 100000, 0),
    'kPa → Pa': ('kPa', 'Pa', 1000, 0),
    'Pa → Pa': ('Pa', 'Pa', 1, 0),
    'kW → W': ('kW', 'W', 1000, 0),
    'W → W': ('W', 'W', 1, 0),
    'kg/s → kg/s': ('kg/s', 'kg/s', 1, 0),
    '°C absolute → K': ('degC', 'K', 1, 273.15),
    '°C difference → K difference': ('delta_degC', 'delta_K', 1, 0),
    'K → K': ('K', 'K', 1, 0),
    '% → fraction': ('%', '1', .01, 0),
}
AS_PRINTED = next(iter(UNIT_OPTIONS))


def check_heldout(calibration, ticks, axis, tolerance=1.0):
    """Check ticks excluded from the fitted calibration in PDF-point space.

    One PDF point is 1/72 inch in the PDF coordinate system. The default
    tolerance is a review setting, not a statistical confidence interval.
    Reject repeated positions/values, nonfinite values and extrapolation.
    """
    if axis not in ('x', 'y') or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError('Choose a positive finite PDF-point check tolerance.')
    fit = calibration['ticks']
    seen_pos = [float(p) for p, _ in fit]
    seen_val = [float(v) for _, v in fit]
    lo, hi = min(seen_pos), max(seen_pos)
    checks = []
    for coordinate, printed in ticks:
        p, v = float(coordinate), float(printed)
        if not math.isfinite(p) or not math.isfinite(v):
            raise ValueError('Held-out tick values must be finite.')
        if not lo <= p <= hi:
            raise ValueError('Held-out tick must lie inside fitted tick span.')
        if any(abs(p-q) <= 1e-6 for q in seen_pos) or any(math.isclose(v,w,rel_tol=1e-10,abs_tol=1e-12) for w in seen_val):
            raise ValueError('Held-out ticks must be distinct from fitted and other check ticks.')
        expected = float(invert(v, calibration))
        calculated = float(convert(p, calibration))
        error = abs(expected-p)
        if not all(math.isfinite(n) for n in (expected, calculated, error)):
            raise ValueError('Non-finite held-out check.')
        checks.append(dict(pdf_coordinate=p, printed_value=v, calibrated_value=calculated,
                           pdf_point_error=error, tolerance_pdf_points=float(tolerance),
                           result='PASS' if error <= tolerance else 'FAIL'))
        seen_pos.append(p); seen_val.append(v)
    return checks


def review_vector_result(result, *, x_unit=AS_PRINTED, y_unit=AS_PRINTED,
                         curve_labels=None, x_checks=(), y_checks=(), tolerance=1.0):
    """Return a copy of vector results enriched with explicitly reviewed settings.

    x_value/y_value hold the selected output units, as for raster results.
    x_source_value/y_source_value always retain the original calibrated values.
    No resampling or overlay changes are performed. A failed held-out check
    raises before a downloadable result is produced; omitted checks remain
    explicitly unavailable rather than being counted as successful.
    """
    choices = {'x': x_unit, 'y': y_unit}
    if any(v not in UNIT_OPTIONS for v in choices.values()):
        raise ValueError('Select a supported unit conversion or keep as printed.')
    # Preserve every legacy coordinate and raw estimate in a new result.
    out = deepcopy(result)
    meta = out['metadata']
    if 'vector_review' in meta:
        raise ValueError('Apply reviewed conversions only to the original vector result.')
    paths = set(meta['curve_paths'])
    labels = dict(curve_labels or {})
    if not set(labels) <= paths or any(not isinstance(v,str) or not v.strip() for v in labels.values()):
        raise ValueError('Supply nonempty curve labels for selected path IDs only.')
    labels = {i: labels.get(i, f'Path {i}').strip() for i in paths}
    if len(set(labels.values())) != len(labels):
        raise ValueError('Choose distinct curve labels.')
    checks = {a: check_heldout(meta[a+'_calibration'], t, a, tolerance)
              for a,t in (('x', x_checks), ('y', y_checks))}
    if any(r['result']=='FAIL' for rows in checks.values() for r in rows):
        failed = [(a,r['printed_value'],r['pdf_point_error']) for a,rows in checks.items() for r in rows if r['result']=='FAIL']
        raise ValueError('Held-out calibration check failed; review fit/check ticks: ' + str(failed))
    units = {}
    for axis, choice in choices.items():
        # Unit metadata is explicit even when no conversion is selected.
        mapping = UNIT_OPTIONS[choice]
        if mapping is None:
            units[axis] = dict(choice=choice, source_unit='As printed (see label)',
                               output_unit='As printed (see label)', factor=1., offset=0., converted=False)
        else:
            source, output, factor, offset = mapping
            units[axis] = dict(choice=choice, source_unit=source, output_unit=output,
                               factor=factor, offset=offset, converted=True)
    for key in ('raw','sampled'):
        for row in out[key]:
            row['curve_label'] = labels[row['drawing_index']]
            for axis,u in units.items():
                field = axis+'_value'
                value = float(row[field]); output = value*u['factor']+u['offset']
                if not math.isfinite(output): raise ValueError('Non-finite converted value.')
                row[axis+'_source_value'] = value
                row[axis+'_source_unit'] = u['source_unit']
                row[axis+'_output_unit'] = u['output_unit']
                row[field] = output
    for row in out['summary']:
        row['curve_label'] = labels[row['drawing_index']]
    meta['vector_review'] = dict(units=units, curve_labels={str(i): labels[i] for i in sorted(labels)},
                                 held_out_checks=checks, tolerance_pdf_points=float(tolerance))
    # Replace the old units warning with an accurate statement. No claim of
    # engineering accuracy is made even if every held-out tick passes.
    meta['warnings'] = [w for w in meta.get('warnings',[]) if not w.endswith('Units remain as printed.')]
    meta['warnings'].append('Overlay checks geometry, not correctness of selected labels/tick values. Unit choices and curve labels are user-reviewed.')
    if not all(checks.values()):
        meta['warnings'].append('Separate held-out calibration checks were omitted for one or both axes.')
    meta['warnings'].append('Independent engineering validation remains pending.')
    return out
