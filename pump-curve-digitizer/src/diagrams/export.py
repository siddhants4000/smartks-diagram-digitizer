"""Shared tab-separated data export with two-decimal human-readable values.

The extraction engines retain full precision. Only the downloaded text is formatted.
For backwards compatibility, existing ZIP entry names may still end with .csv;
these files now require a TAB delimiter. New standalone table downloads use .tsv.
"""
import csv
import io
import math
from numbers import Integral, Real


def format_export_number(value):
    """Return a readable number with at most two decimal digits.

    Integers/IDs stay exact. Small nonzero magnitudes need scientific notation:
    0.00375 m³/s must not silently become 0.00 m³/s. This prints e.g.
    3.75E-03 (two mantissa decimal places). Numerical source data are unchanged.
    """
    if isinstance(value, bool) or not isinstance(value, Real):
        return value
    if isinstance(value, Integral):
        return int(value)
    if not math.isfinite(value):
        raise ValueError('Cannot export a non-finite numerical value.')
    if value == 0:
        return '0.00'
    if abs(value) < 0.01:
        return f'{value:.2E}'
    return f'{value:.2f}'


def csv_bytes(rows):
    """Return UTF-8/BOM tab-separated bytes with two-decimal numeric formatting.

    The .csv member names are preserved for compatibility with existing result
    references. Read using csv.DictReader(..., delimiter='\t'). Text values
    beginning with spreadsheet formula characters are neutralised.
    """
    if not rows:
        return b''
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter='\t')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: ("'" + v if isinstance(v, str) and
                              v.startswith(('=', '+', '-', '@', '\t', '\r', '\n'))
                              else format_export_number(v))
                         for k, v in row.items()})
    return stream.getvalue().encode('utf-8-sig')
