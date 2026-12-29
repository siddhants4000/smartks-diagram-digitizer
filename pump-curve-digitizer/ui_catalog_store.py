"""Local, restart-persistent catalogue of user-added UI dropdown choices.

Only names and generated IDs are stored here. This is NOT a PDF source registry,
extraction configuration, or engineering data. The file is intentionally local
and Git-ignored; all eight component defaults and known manufacturers continue
to come from ui_catalog.py.

The file is small and written atomically to avoid partial JSON after a crash.
It is designed for a single local Streamlit installation, not simultaneous
multi-user writes to a network folder.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from ui_catalog import COMPONENTS, MANUFACTURERS, _custom_label, _slug

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent / "data" / "ui_catalog.json"
SCHEMA_VERSION = 1
FIELDS = ("components", "manufacturers")
MAX_FILE_SIZE = 128 * 1024


class CatalogError(ValueError):
    """An invalid name, damaged local catalogue, or unsuccessful write."""


def _defaults() -> dict:
    return {"schema_version": SCHEMA_VERSION, "components": [], "manufacturers": []}


def _builtin_labels(field: str) -> dict:
    base = COMPONENTS if field == "components" else MANUFACTURERS
    return {key: value for key, value in base.items() if key != "other"}


def _validate(data: object) -> dict:
    """Refuse malformed files rather than silently losing existing entries."""
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise CatalogError("Unsupported custom catalogue format or schema version.")
    for field in FIELDS:
        items = data.get(field)
        if not isinstance(items, list):
            raise CatalogError(f"Custom catalogue '{field}' must be a list.")
        ids, names = set(), {label.casefold() for label in _builtin_labels(field).values()}
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("name"), str):
                raise CatalogError(f"Custom catalogue '{field}' contains an invalid entry.")
            key = item["id"]
            if not re.fullmatch(r"custom_[a-z0-9_]{1,64}", key):
                raise CatalogError(f"Invalid stored identifier in '{field}'.")
            try:
                name = _custom_label(item["name"], field[:-1])
            except ValueError as exc:
                raise CatalogError(str(exc)) from exc
            if name != item["name"] or key in ids or name.casefold() in names:
                raise CatalogError(f"Duplicate or invalid stored entry in '{field}'.")
            ids.add(key)
            names.add(name.casefold())
    return data


def load_custom_catalog(path: Path | None = None) -> dict:
    """Return defaults for a missing file; reject unreadable/corrupt existing files."""
    path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    if not path.exists():
        return _defaults()
    try:
        if path.stat().st_size > MAX_FILE_SIZE:
            raise CatalogError("Custom catalogue file is unexpectedly large.")
        with path.open("r", encoding="utf-8") as handle:
            return _validate(json.load(handle))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Could not read {path}: {exc}") from exc


def catalog_options(field: str, data: dict) -> dict[str, str]:
    """Combine permanent built-ins and stored choices, leaving Other at the end."""
    if field not in FIELDS:
        raise CatalogError(f"Unknown catalogue field: {field}")
    original = COMPONENTS if field == "components" else MANUFACTURERS
    options = {key: value for key, value in original.items() if key != "other"}
    for item in data[field]:
        options[item["id"]] = item["name"]
    options["other"] = original["other"]
    return options


def add_catalog_entry(field: str, name: str, path: Path | None = None) -> str:
    """Save a custom name and return its stable selectbox ID.

    Repeating the same name (case-insensitive) returns the existing ID. A
    different name that produces the same slug receives a short hash suffix.
    Built-in choices must be selected rather than added again.
    """
    if field not in FIELDS:
        raise CatalogError(f"Unknown catalogue field: {field}")
    kind = "component" if field == "components" else "manufacturer"
    try:
        clean = _custom_label(name, kind)
        new_id = _slug(clean)
    except ValueError as exc:
        raise CatalogError(str(exc)) from exc
    builtins = _builtin_labels(field)
    if any(label.casefold() == clean.casefold() for label in builtins.values()):
        raise CatalogError(f"{clean} is already a built-in {kind}. Select it from the dropdown.")

    path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    data = load_custom_catalog(path)
    for item in data[field]:
        if item["name"].casefold() == clean.casefold():
            return item["id"]
    used_ids = {item["id"] for item in data[field]} | set(builtins) | {"other"}
    if new_id in used_ids:
        digest = hashlib.sha256(clean.casefold().encode("utf-8")).hexdigest()[:10]
        new_id = f"{new_id[:48]}_{digest}"
    data[field].append({"id": new_id, "name": clean})
    _validate(data)

    tmp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=".ui_catalog_", suffix=".tmp", delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except OSError as exc:
        raise CatalogError(f"Unable to save custom {kind} to {path}: {exc}") from exc
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    return new_id
