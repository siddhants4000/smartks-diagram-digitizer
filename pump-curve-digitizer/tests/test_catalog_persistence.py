"""Restart-persistence tests use temporary JSON files, never the user's catalogue."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ui_catalog import resolve_context
from ui_catalog_store import (
    CatalogError, add_catalog_entry, catalog_options, load_custom_catalog,
)


class PersistentCatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "data" / "ui_catalog.json"

    def test_missing_file_returns_original_options_without_creating_file(self):
        loaded = load_custom_catalog(self.path)
        self.assertEqual(loaded, {"schema_version": 1, "components": [], "manufacturers": []})
        self.assertEqual(list(catalog_options('components', loaded))[-1], 'other')
        self.assertFalse(self.path.exists())

    def test_save_reload_and_resolve_both_new_dropdown_values(self):
        component_id = add_catalog_entry('components', '  Liquid   Cooling Loop ', self.path)
        manufacturer_id = add_catalog_entry('manufacturers', ' Example  Manufacturer ', self.path)
        self.assertEqual(component_id, 'custom_liquid_cooling_loop')
        self.assertTrue(self.path.is_file())
        # Loading again simulates closing and reopening the application.
        loaded_again = load_custom_catalog(self.path)
        components = catalog_options('components', loaded_again)
        manufacturers = catalog_options('manufacturers', loaded_again)
        self.assertEqual(components[component_id], 'Liquid Cooling Loop')
        self.assertEqual(manufacturers[manufacturer_id], 'Example Manufacturer')
        ctx = resolve_context('raster_discrete', component_id, manufacturer_id,
                              components=components, manufacturers=manufacturers)
        self.assertEqual(ctx['component_id'], component_id)
        self.assertEqual(ctx['manufacturer'], 'Example Manufacturer')
        self.assertEqual(ctx['workflow'], 'raster_discrete')

    def test_repeated_case_insensitive_name_is_idempotent(self):
        first = add_catalog_entry('components', 'Heat Reuse Unit', self.path)
        second = add_catalog_entry('components', 'heat reuse unit', self.path)
        self.assertEqual(first, second)
        self.assertEqual(len(load_custom_catalog(self.path)['components']), 1)

    def test_reject_builtin_blank_and_unsupported_field(self):
        for field, name in [('components', 'CDUs'), ('manufacturers', 'KSB'),
                            ('components', '  ')]:
            with self.subTest(field=field, name=name), self.assertRaises(CatalogError):
                add_catalog_entry(field, name, self.path)
        with self.assertRaises(CatalogError):
            add_catalog_entry('unknown', 'Name', self.path)
        self.assertFalse(self.path.exists())

    def test_slug_collision_keeps_both_choices_and_unique_ids(self):
        first = add_catalog_entry('components', 'C++', self.path)
        second = add_catalog_entry('components', 'C#', self.path)
        self.assertNotEqual(first, second)
        self.assertEqual(len(load_custom_catalog(self.path)['components']), 2)
        self.assertEqual(add_catalog_entry('components', 'C#', self.path), second)

    def test_corrupt_file_is_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        damaged = '{"schema_version": 1, "components": [broken]}'
        self.path.write_text(damaged, encoding='utf-8')
        with self.assertRaises(CatalogError):
            load_custom_catalog(self.path)
        with self.assertRaises(CatalogError):
            add_catalog_entry('manufacturers', 'New Company', self.path)
        self.assertEqual(self.path.read_text(encoding='utf-8'), damaged)

    def test_duplicate_ids_and_names_refused_in_existing_file(self):
        self.path.parent.mkdir(parents=True)
        data = {"schema_version": 1,
                "components": [{"id": "custom_a", "name": "A"},
                               {"id": "custom_a", "name": "B"}],
                "manufacturers": []}
        self.path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(CatalogError):
            load_custom_catalog(self.path)

    def test_automatic_adapter_stays_fixed_with_saved_options(self):
        add_catalog_entry('components', 'Rack Cooling', self.path)
        loaded = load_custom_catalog(self.path)
        result = resolve_context('automatic_ksb', 'custom_rack_cooling', 'other',
                                 components=catalog_options('components', loaded),
                                 manufacturers=catalog_options('manufacturers', loaded))
        self.assertEqual(result['component_name'], 'Pumps')
        self.assertEqual(result['manufacturer'], 'KSB')

    def test_corrupt_storage_does_not_block_existing_extraction_routes(self):
        from test_workflow_home import UI, run_dashboard
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{invalid', encoding='utf-8')
        with patch('ui_catalog_store.DEFAULT_CATALOG_PATH', self.path):
            calls, _, _ = run_dashboard(UI('vector_xy', 'cdus', 'rittal'))
        self.assertEqual(calls[0][:2], ('vector', 'cdus'))
        self.assertEqual(self.path.read_text(encoding='utf-8'), '{invalid')

    def test_dashboard_uses_saved_dropdown_entries_on_new_run(self):
        from test_workflow_home import UI, run_dashboard
        component_id = add_catalog_entry('components', 'Cold Plate Loop', self.path)
        manufacturer_id = add_catalog_entry('manufacturers', 'ACME Cooling', self.path)
        with patch('ui_catalog_store.DEFAULT_CATALOG_PATH', self.path):
            calls, _, _ = run_dashboard(UI('raster_continuous', component_id, manufacturer_id))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:2], ('raster', component_id))
        context = calls[0][2]['review_context']
        self.assertEqual(context['manufacturer'], 'ACME Cooling')
        self.assertEqual(context['component_name'], 'Cold Plate Loop')

    def test_app_callback_selects_saved_entry_for_next_streamlit_rerun(self):
        from test_workflow_home import UI, run_dashboard
        ui = UI('vector_xy', component='other', manufacturer='rittal')
        ui.session_state['custom_component_name'] = 'Rear Door Heat Exchangers'
        with patch('ui_catalog_store.DEFAULT_CATALOG_PATH', self.path):
            _, _, app = run_dashboard(ui)
            app.save_custom_choice('components')
            self.assertEqual(ui.session_state['selected_component'], 'custom_rear_door_heat_exchangers')
            self.assertEqual(ui.session_state['catalog_feedback'][0], 'success')
            self.assertEqual(load_custom_catalog(self.path)['components'][0]['name'], 'Rear Door Heat Exchangers')


if __name__ == '__main__':
    unittest.main()
