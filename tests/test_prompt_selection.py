"""Image prompts without a target prompt for a selection without an API call."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from qgis.core import QgsGeometry, QgsRectangle
from linkgeo_designer import image_mode

class MissingTargetTests(unittest.TestCase):
    def panel(self):
        return SimpleNamespace(
            agent_plan='Trial', preview=None, question=None, stages=None, reply=None,
            keyfield=SimpleNamespace(text=lambda:'license'), edit_design_id=None,
            saved_areas=[], bound=None, free_mode=True, image_area_ids=[],
            selection_window=Mock(), say=Mock(), canvas=SimpleNamespace(layers=lambda:[]),
            image_action=SimpleNamespace(currentText=lambda:'Auto'), crs=None,
            input=Mock()
        )

    def assert_open(self,p,msg):
        with patch.object(image_mode.cloud,'call') as call:
            image_mode.submit(p,msg)
            call.assert_not_called()
        p.selection_window.show.assert_called_once()
        p.selection_window.raise_.assert_called_once()
        p.selection_window.activateWindow.assert_called_once()
        p.input.clear.assert_not_called()
        self.assertIn('Your prompt is kept',p.say.call_args.args[0])

    def test_no_area_or_design(self):
        self.assert_open(self.panel(),'Create a park')

    def test_saved_but_not_targeted(self):
        p=self.panel()
        p.saved_areas=[('Park',None,None)]
        self.assert_open(p,'Create a park')

    def test_no_areas_with_numbered_prompt(self):
        self.assert_open(self.panel(),'Create a park in Area 1')

    def test_active_area_continues(self):
        p=self.panel();p.bound=QgsGeometry.fromRect(QgsRectangle(0,0,20,20));p.free_mode=False
        with self.assertRaisesRegex(ValueError,'visible raster'):
            image_mode.submit(p,'Create a park')
        p.selection_window.show.assert_not_called()

    def test_named_saved_area_continues(self):
        p=self.panel();g=QgsGeometry.fromRect(QgsRectangle(0,0,20,20))
        p.saved_areas=[('Park',g,None)]
        p.named_area_geometries=lambda:(None,[('Park',g)])
        with self.assertRaisesRegex(ValueError,'visible raster'):
            image_mode.submit(p,'Create a park in Area 1')
        p.selection_window.show.assert_not_called()

    def test_existing_edit_continues(self):
        p=self.panel();p.edit_design_id='design'
        with patch.object(image_mode,'edit_existing',return_value='editing') as edit:
            self.assertEqual(image_mode.submit(p,'Add a path'),'editing')
            edit.assert_called_once_with(p,'Add a path')
        p.selection_window.show.assert_not_called()

    def test_license_guard_stays(self):
        p=self.panel();p.agent_plan=None
        with self.assertRaisesRegex(ValueError,'license'):
            image_mode.submit(p,'Create a park')
        p.selection_window.show.assert_not_called()
