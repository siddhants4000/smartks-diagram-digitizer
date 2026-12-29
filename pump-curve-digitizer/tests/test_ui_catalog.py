"""Workflow-first navigation contracts, with no Streamlit installation required."""

import unittest
from ui_catalog import COMPONENTS, MANUFACTURERS, WORKFLOWS, resolve_context


class WorkflowFirstCatalogueTests(unittest.TestCase):
    def test_four_workflow_options_and_eight_original_components(self):
        self.assertEqual(set(WORKFLOWS), {
            'automatic_ksb', 'vector_xy', 'raster_continuous', 'raster_discrete',
        })
        self.assertEqual(len(COMPONENTS) - 1, 8)  # Other adds a temporary ninth option.
        self.assertIn('unspecified', MANUFACTURERS)

    def test_automatic_adapter_has_fixed_source_context(self):
        self.assertEqual(resolve_context('automatic_ksb'), {
            'component_id': 'pumps', 'component_name': 'Pumps',
            'manufacturer': 'KSB', 'workflow': 'automatic_ksb',
        })
        # Generic selections never silently change the automatic KSB adapter.
        self.assertEqual(resolve_context('automatic_ksb', 'cdus', 'rittal')['component_id'], 'pumps')

    def test_generic_manufacturer_is_context_not_backend_selection(self):
        ctx = resolve_context('raster_continuous', 'cdus', 'rittal')
        self.assertEqual(ctx['component_id'], 'cdus')
        self.assertEqual(ctx['manufacturer'], 'Rittal')
        self.assertEqual(ctx['workflow'], 'raster_continuous')
        self.assertEqual(resolve_context('vector_xy', 'pumps')['manufacturer'], 'Not specified')

    def test_other_is_session_only_and_names_are_validated(self):
        ctx = resolve_context('raster_discrete', 'other', 'other',
                              '  Liquid   Cooling Loop ', '  Manufacturer   X  ')
        self.assertEqual(ctx['component_id'], 'custom_liquid_cooling_loop')
        self.assertEqual(ctx['component_name'], 'Liquid Cooling Loop')
        self.assertEqual(ctx['manufacturer'], 'Manufacturer X')
        with self.assertRaisesRegex(ValueError, 'component name'):
            resolve_context('vector_xy', 'other', 'ksb')
        with self.assertRaisesRegex(ValueError, 'manufacturer name'):
            resolve_context('vector_xy', 'cdus', 'other')

    def test_unknown_choices_rejected(self):
        for args in [('unknown', 'pumps', 'ksb'), ('vector_xy', 'unknown', 'ksb'),
                     ('vector_xy', 'pumps', 'unknown')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                resolve_context(*args)


if __name__ == '__main__':
    unittest.main()
