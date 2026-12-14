# SMART-KS | Commented source for non-programmer review
# Diagram-based refactor: component navigation with shared XY workflow.

"""SMART-KS cooling component data digitizer — main dashboard.

This file is the entry point of the application. It allows the user to choose
one of eight cooling components and navigate to that component's page.

The Pumps workspace retains its automatic Etanorm adapter. All component
workspaces can use shared reviewed vector and raster diagram workflows.

Run from the project root with: python -m streamlit run app.py
"""

import streamlit as st
# The dashboard imports the root-level pump_workspace.py (not src/pump_workspace.py). That
# module owns the actual Pumps UI; extraction calculations live in src/pump_*.py.
from pump_workspace import show_pump_workspace
from diagram_workspace import show_diagram_workspace
from raster_workspace import show_raster_workspace

# STEP 1 — Configure the browser window before displaying any page content.
# A wide layout gives the eight equipment cards enough space on a desktop.
st.set_page_config(
    page_title="SMART-KS | Cooling Component Data Digitizer",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# STEP 2 — Define the available component categories in one place.
# Each entry has a stable ID (used internally), a display name, a short
# explanation and a development status. These are menu labels, not values
# extracted from a manufacturer's PDF. Adding a component here adds a card
# to the home page automatically; it does not implement an extraction engine.
# Component registry: each entry has a stable internal identifier and descriptive display text.
# These are application navigation categories, not manufacturer data extracted from a PDF.
COMPONENTS = {
    "pumps": {
        "name": "Pumps", "symbol": "◉",
        "description": "Head, shaft power, efficiency and NPSH characteristics.",
        "status": "Automatic Etanorm + reviewed vector/raster",
    },
    "chillers": {
        "name": "Chillers", "symbol": "❄",
        "description": "Cooling capacity, power consumption and COP.",
        "status": "Reviewed vector/raster · adapter planned",
    },
    "cooling_towers": {
        "name": "Cooling Towers", "symbol": "▥",
        "description": "Heat rejection, water flow and temperature performance.",
        "status": "Reviewed vector/raster · adapter planned",
    },
    "dry_coolers": {
        "name": "Dry Coolers", "symbol": "✳",
        "description": "Thermal performance, airflow and fan power.",
        "status": "Reviewed vector/raster · adapter planned",
    },
    "cdus": {
        "name": "CDUs", "symbol": "▤",
        "description": "Coolant distribution, flow, pressure and thermal capacity.",
        "status": "Reviewed vector/raster · adapter planned",
    },
    "heat_exchangers": {
        "name": "Heat Exchangers", "symbol": "⇄",
        "description": "Heat transfer, temperatures and pressure drop.",
        "status": "Reviewed vector/raster · adapter planned",
    },
    "crah": {
        "name": "CRAH", "symbol": "≋",
        "description": "Chilled-water air cooling performance and airflow.",
        "status": "Reviewed vector/raster · adapter planned",
    },
    "crac": {
        "name": "CRAC", "symbol": "◈",
        "description": "Refrigerant-based air cooling performance.",
        "status": "Reviewed vector/raster · adapter planned",
    },
}

# STEP 3 — Store the current page in session state.
# Streamlit reruns this Python file whenever a user clicks a button. Session
# state remembers the selected page between those reruns. A new browser
# session starts at Home. There is no PDF processing in this navigation step.
# Streamlit reruns the script after interactions. Session state remembers the currently selected
# component instead of resetting the navigation each time.
if "active_component" not in st.session_state:
    st.session_state.active_component = "home"


# Input: component identifier or 'home'. Output: no value; update the current page in session
# state. Reject unknown identifiers.
def navigate(component_id: str) -> None:
    """Change the displayed page when a navigation button is clicked.

    component_id is either 'home' or one of the stable IDs in COMPONENTS.
    Streamlit runs this callback before refreshing the page, so the next
    render displays the selected component. Reject unknown page IDs.
    """
    if component_id != "home" and component_id not in COMPONENTS:
        raise ValueError(f"Unknown component: {component_id}")
    st.session_state.active_component = component_id


# No explicit inputs; draws the persistent sidebar using the component registry and current
# session state. Buttons call navigate rather than performing extraction.
def show_sidebar() -> None:
    """Display persistent navigation on the left of every page."""
    with st.sidebar:
        st.title("SMART-KS")
        st.caption("Cooling component data digitizer")
        st.divider()
        st.button("Home", key="nav_home", on_click=navigate, args=("home",),
                  use_container_width=True,
                  type="primary" if st.session_state.active_component == "home" else "secondary")
        st.caption("COMPONENTS")
        # Generate a button for every component from the registry. Highlight only the currently
        # selected component.
        for component_id, component in COMPONENTS.items():
            st.button(component["name"], key=f"nav_{component_id}",
                      on_click=navigate, args=(component_id,), use_container_width=True,
                      type="primary" if st.session_state.active_component == component_id else "secondary")
        st.divider()
        st.caption("Version 3 · Vector and raster workflows")


# No explicit inputs; draw the home dashboard and component cards. This page does not load or
# digitise a PDF.
def show_home() -> None:
    """Display the eight component cards and explain the application's scope."""
    st.caption("SMART-KS  /  DIGITAL TWIN  /  DATA EXTRACTION")
    st.title("Cooling Component Data Digitizer")
    st.write("Digitise technical data from manufacturer documents for data centre cooling research.")
    st.divider()
    st.subheader("Select a cooling component")
    st.caption("Choose a category to open its dedicated workspace.")

    # STEP 4 — Create a two-row grid of cards from the component registry.
    # Four columns per row make a compact desktop dashboard. Each button
    # calls navigate() with its own component ID. We assign unique keys so
    # Streamlit can distinguish the sidebar and home-page buttons.
    # Display equipment cards in rows of up to four, using the same registry so adding a
    # component does not require a new card implementation.
    entries = list(COMPONENTS.items())
    for start in range(0, len(entries), 4):
        columns = st.columns(4, gap="medium")
        for column, (component_id, component) in zip(columns, entries[start:start + 4]):
            with column:
                with st.container(border=True):
                    st.markdown(f"### {component['symbol']}  {component['name']}")
                    st.write(component["description"])
                    st.caption(component["status"])
                    st.button(f"Open {component['name']}", key=f"open_{component_id}",
                              on_click=navigate, args=(component_id,),
                              type="primary" if component_id == "pumps" else "secondary",
                              use_container_width=True)

    st.info("Choose any component for reviewed vector or raster extraction. Pumps also has a tested automatic Etanorm adapter. Other automatic adapters are planned.")
    st.caption("Manufacturer data → Structured datasets → Verification → Digital Twin")


# Input: selected component identifier. Output: shared XY workspace or the automatic pump adapter.
def show_component(component_id: str) -> None:
    """Display a selected component's workspace.

    All components can use the same reviewed vector or raster engine. Pumps additionally
    offers the existing automatic Etanorm workflow.
    """
    component = COMPONENTS[component_id]
    st.button("← Back to dashboard", key="back_home", on_click=navigate, args=("home",))
    st.caption(f"SMART-KS  /  COMPONENTS  /  {component['name'].upper()}")
    st.title(component["name"])
    st.write(component["description"])
    st.divider()

    # Component selection sets context only. Route by diagram representation;
    # axis scale and curve structure are configured within the chosen workflow.
    modes = ["Reviewed XY diagram", "Reviewed raster diagram"]
    if component_id == "pumps":
        modes.insert(0, "Automatic KSB Etanorm")
    mode = st.radio("Digitisation workflow", modes, horizontal=True,
                    key=f"workflow_{component_id}")
    if mode == "Automatic KSB Etanorm":
        show_pump_workspace()
    elif mode == "Reviewed raster diagram":
        show_raster_workspace(component_id)
    else:
        show_diagram_workspace(component_id)


# STEP 5 — Display exactly one page based on the user's current selection.
# All navigation goes through the same dispatcher. Adding a functional
# component page later only requires connecting it here; the home page does
# not need to be redesigned.
show_sidebar()
# Main render dispatch: show Home or the selected component based on session state.
if st.session_state.active_component == "home":
    show_home()
else:
    show_component(st.session_state.active_component)
