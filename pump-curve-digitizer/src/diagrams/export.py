"""Shared CSV writer, with spreadsheet formula-injection precautions."""
import csv
import io

# Input: list of row dictionaries with consistent keys. Output: UTF-8 CSV bytes with BOM for
# Windows Excel; an empty table returns empty bytes.
def csv_bytes(rows):
    """Write one table as a UTF-8 CSV (BOM for Windows Excel compatibility)."""
    if not rows:
        return b''
    stream = io.StringIO(newline='')
    # CSV column headings come from dictionary keys defined by the generating module. The
    # separate metadata file preserves the original PDF labels.
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    # Protect spreadsheet users from formula-like source filenames/text.
    for row in rows:
        # Prefix formula-like text with an apostrophe before CSV export to reduce spreadsheet
        # formula-injection risk. Numeric engineering values are unaffected.
        writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=', '+', '-', '@', '\t', '\r')) else v) for k,v in row.items()})
    return stream.getvalue().encode('utf-8-sig')

