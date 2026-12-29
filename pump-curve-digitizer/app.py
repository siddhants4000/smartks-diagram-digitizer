"""SMART-KS cooling component digitizer — workflow-first Streamlit dashboard.

The first screen chooses the extraction method rather than equipment category.
The next screen collects component/manufacturer review context and calls the
same existing, tested extraction workspaces as the previous application.

No extraction mathematics lives here. Custom component/manufacturer names are
saved in a local, Git-ignored JSON catalogue for reuse after app restarts.

Launch from the project root: python -m streamlit run app.py
"""

import streamlit as st

# These are the existing, working extraction interfaces. Their numerical
# backends have not been changed by the workflow-first redesign.
from pump_workspace import show_pump_workspace
from diagram_workspace import show_diagram_workspace
from raster_workspace import show_raster_workspace
from ui_catalog import COMPONENTS, MANUFACTURERS, WORKFLOWS, resolve_context
from ui_catalog_store import (
    CatalogError, add_catalog_entry, catalog_options, load_custom_catalog,
)

st.set_page_config(
    page_title="SMART-KS | Cooling Component Data Digitizer",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# A user-selected workflow survives Streamlit reruns within the same browser
# session. It does not survive closing and reopening the application.
if "active_workflow" not in st.session_state:
    st.session_state.active_workflow = "home"


def navigate(workflow_id: str) -> None:
    """Move between the method chooser and the selected extraction workspace."""
    if workflow_id != "home" and workflow_id not in WORKFLOWS:
        raise ValueError(f"Unknown workflow: {workflow_id}")
    st.session_state.active_workflow = workflow_id


def show_sidebar() -> None:
    """Show extraction-method navigation rather than component navigation."""
    with st.sidebar:
        st.title("SMART-KS")
        st.caption("Cooling component data digitizer")
        st.divider()
        st.button(
            "All extraction methods", key="nav_home",
            on_click=navigate, args=("home",), use_container_width=True,
            type="primary" if st.session_state.active_workflow == "home" else "secondary",
        )
        st.caption("EXTRACTION METHODS")
        for workflow_id, workflow in WORKFLOWS.items():
            st.button(
                workflow["name"], key=f"nav_{workflow_id}",
                on_click=navigate, args=(workflow_id,), use_container_width=True,
                type="primary" if st.session_state.active_workflow == workflow_id else "secondary",
            )
        st.divider()
        st.caption("Workflow-first UI · research prototype")


def show_home() -> None:
    """Make the extraction representation the first decision on the homepage."""
    st.caption("SMART-KS  /  DIGITAL TWIN  /  DATA EXTRACTION")
    st.title("Cooling Component Data Digitizer")
    st.write("Digitise technical data from manufacturer documents for data centre cooling research.")
    st.divider()
    st.subheader("Choose an extraction method")
    st.caption("First select the type of diagram. Choose the component and manufacturer on the next screen.")

    items = list(WORKFLOWS.items())
    for first in range(0, len(items), 2):
        columns = st.columns(2, gap="medium")
        for column, (workflow_id, workflow) in zip(columns, items[first:first + 2]):
            with column:
                with st.container(border=True):
                    st.markdown(f"### {workflow['symbol']}  {workflow['name']}")
                    st.write(workflow["description"])
                    st.caption(workflow["help"])
                    st.button(
                        f"Open {workflow['name']}", key=f"open_{workflow_id}",
                        on_click=navigate, args=(workflow_id,),
                        type="primary" if workflow_id == "vector_xy" else "secondary",
                        use_container_width=True,
                    )
    st.info(
        "Vector means selectable PDF drawing geometry; raster means an embedded image "
        "or screenshot. Automatic KSB extraction supports only its reviewed pump layouts."
    )
    st.caption("Manufacturer data → Reviewed extraction → Verification → Digital twin")


def save_custom_choice(field: str) -> None:
    """Streamlit button callback: persist a name BEFORE selectboxes render.

    Streamlit does not allow modifying a widget's session-state key after the
    widget has been instantiated within a run. Button callbacks run first on
    the next rerun, so selecting the newly stored option here is safe.
    """
    if field not in ("components", "manufacturers"):
        raise ValueError(f"Unknown catalogue field: {field}")
    is_component = field == "components"
    name_key = "custom_component_name" if is_component else "custom_manufacturer_name"
    select_key = "selected_component" if is_component else "selected_manufacturer"
    try:
        saved_id = add_catalog_entry(field, st.session_state.get(name_key, ""))
    except CatalogError as exc:
        st.session_state["catalog_feedback"] = ("error", str(exc))
    else:
        st.session_state[select_key] = saved_id
        st.session_state[name_key] = ""
        st.session_state["catalog_feedback"] = (
            "success", "Saved to this computer. The new choice is now selected."
        )


def show_review_context(workflow_id: str) -> dict | None:
    """Collect diagram context using built-in and restart-persistent choices.

    Automatic KSB is fixed to Pumps/KSB. Generic workflows accept saved
    custom labels as review context, not as manufacturer-approved source facts.
    """
    st.subheader("Diagram context")
    if workflow_id == "automatic_ksb":
        cols = st.columns(2, gap="medium")
        with cols[0]:
            st.selectbox("Component", ["pumps"], format_func=COMPONENTS.get,
                         key="auto_component", disabled=True)
        with cols[1]:
            st.selectbox("Manufacturer", ["ksb"], format_func=MANUFACTURERS.get,
                         key="auto_manufacturer", disabled=True)
        st.caption("The automatic adapter is designed for supported KSB Etanorm pump charts only.")
        return resolve_context(workflow_id)

    try:
        stored = load_custom_catalog()
    except CatalogError as exc:
        st.error(f"Saved names unavailable: {exc}")
        st.caption("Built-in choices still work. Back up and repair data/ui_catalog.json; saving cannot overwrite a damaged file.")
        stored = {"schema_version": 1, "components": [], "manufacturers": []}
    components = catalog_options("components", stored)
    manufacturers = catalog_options("manufacturers", stored)

    feedback = st.session_state.pop("catalog_feedback", None)
    if feedback is not None:
        message_type, message = feedback
        if message_type == "success":
            st.success(message)
        else:
            st.warning(message)

    cols = st.columns(2, gap="medium")
    with cols[0]:
        component_id = st.selectbox(
            "Component", list(components), format_func=components.get,
            key="selected_component",
        )
        if component_id == "other":
            st.text_input("New component name", key="custom_component_name")
            st.button("Save component for future sessions", key="save_custom_component",
                      on_click=save_custom_choice, args=("components",))
    with cols[1]:
        manufacturer_id = st.selectbox(
            "Manufacturer", list(manufacturers), format_func=manufacturers.get,
            key="selected_manufacturer",
        )
        if manufacturer_id == "other":
            st.text_input("New manufacturer name", key="custom_manufacturer_name")
            st.button("Save manufacturer for future sessions", key="save_custom_manufacturer",
                      on_click=save_custom_choice, args=("manufacturers",))
    try:
        context = resolve_context(
            workflow_id, component_id, manufacturer_id,
            st.session_state.get("custom_component_name", "") if component_id == "other" else "",
            st.session_state.get("custom_manufacturer_name", "") if manufacturer_id == "other" else "",
            components=components, manufacturers=manufacturers,
        )
    except ValueError as exc:
        st.warning(str(exc))
        return None
    st.caption(
        "Component/manufacturer are user-selected context, not verified PDF facts. "
        "Use Other → Save to keep a new name after restarting the app. "
        "Saved names live locally in data/ui_catalog.json (not in GitLab)."
    )
    return context


def show_workflow(workflow_id: str) -> None:
    """Route to existing backends, passing only non-numerical review context."""
    workflow = WORKFLOWS[workflow_id]
    st.button("← All extraction methods", key="back_home", on_click=navigate, args=("home",))
    st.caption(f"SMART-KS  /  EXTRACTION METHODS  /  {workflow['name'].upper()}")
    st.title(workflow["name"])
    st.write(workflow["description"])
    st.divider()
    context = show_review_context(workflow_id)
    if context is None:
        return
    st.divider()
    component_id = context["component_id"]
    if workflow_id == "automatic_ksb":
        show_pump_workspace()
    elif workflow_id == "vector_xy":
        show_diagram_workspace(component_id, review_context=context)
    elif workflow_id == "raster_continuous":
        show_raster_workspace(component_id, initial_mode="continuous", review_context=context)
    elif workflow_id == "raster_discrete":
        show_raster_workspace(component_id, initial_mode="discrete", review_context=context)


# Streamlit executes this script top to bottom on every interaction. Render
# exactly one page; do not run the extraction backend until its own review is
# confirmed using the existing workflow controls.
show_sidebar()
if st.session_state.active_workflow == "home":
    show_home()
else:
    show_workflow(st.session_state.active_workflow)
