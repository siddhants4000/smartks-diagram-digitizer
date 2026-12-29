"""Pure navigation and review-context rules for the workflow-first Streamlit UI.

This module deliberately does not import Streamlit, PyMuPDF or extraction code.
Keeping UI choices separate from algorithms lets tests check that component and
manufacturer selections never accidentally enable an unsupported adapter.
"""

import re

# Stable identifiers are used as widget keys and export context. Display names
# are labels, not manufacturer observations taken from a PDF.
COMPONENTS = {
    "pumps": "Pumps",
    "chillers": "Chillers",
    "cooling_towers": "Cooling Towers",
    "dry_coolers": "Dry Coolers",
    "cdus": "CDUs",
    "heat_exchangers": "Heat Exchangers",
    "crah": "CRAH",
    "crac": "CRAC",
    "other": "Other (enter component name)",
}

MANUFACTURERS = {
    "unspecified": "Not specified",
    "ksb": "KSB",
    "rittal": "Rittal",
    "stulz": "STULZ",
    "jaeggi": "JAEGGI",
    "other": "Other (enter manufacturer name)",
}

# Raster continuous and discrete share the existing raster workspace/backends.
WORKFLOWS = {
    "automatic_ksb": {
        "name": "Automatic KSB Etanorm",
        "symbol": "⚙️",
        "description": "Supported individual KSB pump diagrams; automatic chart recognition and engineering tables.",
        "help": "For supported KSB Etanorm vector PDF layouts only.",
    },
    "vector_xy": {
        "name": "Reviewed Vector XY",
        "symbol": "📈",
        "description": "PDFs containing selectable vector drawing paths and characteristic curves.",
        "help": "Review chart bounds, scales, ticks, curve paths and output units.",
    },
    "raster_continuous": {
        "name": "Raster — Continuous curves",
        "symbol": "〰️",
        "description": "Screenshots or embedded images with continuous coloured curves.",
        "help": "Review native image pixels, calibration ticks and curve colours.",
    },
    "raster_discrete": {
        "name": "Raster — Discrete points",
        "symbol": "▥",
        "description": "Screenshots with explicitly labelled, irregularly spaced positions.",
        "help": "Review labelled x positions and expected per-curve points.",
    },
}


def _custom_label(text: str, kind: str) -> str:
    """Return a safe human-readable name; never silently accept an empty one."""
    name = " ".join(str(text).split())
    if not name:
        raise ValueError(f"Enter a {kind} name to use Other.")
    if len(name) > 80:
        raise ValueError(f"{kind.capitalize()} name must be at most 80 characters.")
    return name


def _slug(text: str) -> str:
    """Give custom component entries a stable, safe internal identifier."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if not slug:
        raise ValueError("Custom component name must include a letter or digit.")
    return "custom_" + slug[:48]


def resolve_context(
    workflow_id: str,
    component_id: str = "pumps",
    manufacturer_id: str = "unspecified",
    custom_component: str = "",
    custom_manufacturer: str = "",
    components: dict[str, str] | None = None,
    manufacturers: dict[str, str] | None = None,
) -> dict:
    """Validate chosen UI labels and return context; do not alter any extraction.

    Automatic KSB is restricted to Pumps/KSB regardless of the previous
    generic-workflow selections. New stored options may be supplied by the UI.
    """
    if workflow_id not in WORKFLOWS:
        raise ValueError(f"Unknown extraction workflow: {workflow_id}")
    if workflow_id == "automatic_ksb":
        return {
            "component_id": "pumps",
            "component_name": "Pumps",
            "manufacturer": "KSB",
            "workflow": workflow_id,
        }
    components = COMPONENTS if components is None else components
    manufacturers = MANUFACTURERS if manufacturers is None else manufacturers
    if component_id not in components:
        raise ValueError(f"Unknown component: {component_id}")
    if manufacturer_id not in manufacturers:
        raise ValueError(f"Unknown manufacturer: {manufacturer_id}")
    if component_id == "other":
        component_name = _custom_label(custom_component, "component")
        effective_component_id = _slug(component_name)
    else:
        component_name = components[component_id]
        effective_component_id = component_id
    manufacturer = (
        _custom_label(custom_manufacturer, "manufacturer")
        if manufacturer_id == "other" else manufacturers[manufacturer_id]
    )
    return {
        "component_id": effective_component_id,
        "component_name": component_name,
        "manufacturer": manufacturer,
        "workflow": workflow_id,
    }
