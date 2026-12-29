"""Smoke-test the real app.py router using lightweight fake Streamlit widgets.

The extraction workspaces are stubbed so these tests focus on UI routing,
without requiring a browser or changing pump/vector/raster algorithms.
"""

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class Session(dict):
    def __getattr__(self, key):
        return self[key]

    def __setattr__(self, key, val):
        self[key] = val


class UI:
    def __init__(self, workflow='home', component='cdus', manufacturer='rittal'):
        self.session_state = Session(active_workflow=workflow)
        self.sidebar = self
        self.calls = []
        self.component = component
        self.manufacturer = manufacturer

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, name):
        # Non-interactive Streamlit display methods are no-ops.
        return lambda *args, **kwargs: None

    def columns(self, n, **kwargs):
        return [self for _ in range(n)]

    def container(self, **kwargs):
        return self

    def button(self, label, **kwargs):
        self.calls.append(('button', label))
        return False

    def selectbox(self, label, options, **kwargs):
        if label == 'Component':
            return options[0] if kwargs.get('disabled') else self.component
        if label == 'Manufacturer':
            return options[0] if kwargs.get('disabled') else self.manufacturer
        raise AssertionError(f'Unexpected selection: {label}')


def run_dashboard(ui):
    calls = []
    streamlit = types.ModuleType('streamlit')
    for key in ('session_state', 'sidebar', 'set_page_config', 'title', 'caption',
                'divider', 'button', 'info', 'write', 'subheader', 'markdown',
                'container', 'columns', 'selectbox', 'text_input', 'warning', 'error', 'success'):
        setattr(streamlit, key, getattr(ui, key))

    pump = types.ModuleType('pump_workspace')
    vector = types.ModuleType('diagram_workspace')
    raster = types.ModuleType('raster_workspace')
    pump.show_pump_workspace = lambda: calls.append(('pump',))
    vector.show_diagram_workspace = lambda cid, **kw: calls.append(('vector', cid, kw))
    raster.show_raster_workspace = lambda cid, **kw: calls.append(('raster', cid, kw))
    path = Path(__file__).resolve().parents[1] / 'app.py'
    spec = importlib.util.spec_from_file_location('workflow_first_app_test_module', path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {
        'streamlit': streamlit,
        'pump_workspace': pump,
        'diagram_workspace': vector,
        'raster_workspace': raster,
    }):
        spec.loader.exec_module(module)
    return calls, ui.calls, module


class WorkflowFirstHomeTests(unittest.TestCase):
    def test_homepage_shows_four_methods_and_no_extraction(self):
        calls, widgets, _ = run_dashboard(UI())
        self.assertEqual(calls, [])
        choices = [value for kind, value in widgets if kind == 'button' and value.startswith('Open ')]
        self.assertEqual(len(choices), 4)
        self.assertTrue(any('Automatic KSB' in x for x in choices))
        self.assertTrue(any('Raster — Discrete' in x for x in choices))

    def test_vector_router_uses_selected_component_and_manufacturer(self):
        calls, _, _ = run_dashboard(UI('vector_xy'))
        self.assertEqual(len(calls), 1)
        kind, component, extra = calls[0]
        self.assertEqual((kind, component), ('vector', 'cdus'))
        self.assertEqual(extra['review_context']['manufacturer'], 'Rittal')

    def test_discrete_and_continuous_choose_raster_initial_mode(self):
        for workflow, mode in [('raster_discrete', 'discrete'),
                               ('raster_continuous', 'continuous')]:
            with self.subTest(workflow=workflow):
                calls, _, _ = run_dashboard(UI(workflow))
                self.assertEqual(calls[0][:2], ('raster', 'cdus'))
                self.assertEqual(calls[0][2]['initial_mode'], mode)

    def test_auto_router_never_uses_generic_component(self):
        calls, _, _ = run_dashboard(UI('automatic_ksb', component='cdus'))
        self.assertEqual(calls, [('pump',)])

    def test_navigate_rejects_bad_workflow(self):
        _, _, app = run_dashboard(UI())
        with self.assertRaises(ValueError):
            app.navigate('not_supported')


if __name__ == '__main__':
    unittest.main()
