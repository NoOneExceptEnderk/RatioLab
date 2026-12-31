# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Real GL catalog/export coverage, including compositor-suspended workspaces."""
import os
import unittest
from unittest.mock import patch
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,Gdk
from geometry import FAMILIES
from preview3d import Preview3D
from ratiolab_checks import self_test


class PreviewContextGuiTests(unittest.TestCase):
    def realize_preview(self, allowed_apis=None):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            self.skipTest('GTK display required')
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        area = Preview3D()
        if allowed_apis is not None:
            area.set_allowed_apis(allowed_apis)
        window.set_child(area)
        window.realize()
        area.realize()
        return area

    def test_automatic_preview_requests_the_minimum_for_its_api(self):
        area = self.realize_preview()
        self.assertIsNone(area.get_error())
        context = area.get_context()
        self.assertIsNotNone(context)
        minimum = {Gdk.GLAPI.GL: (3, 3), Gdk.GLAPI.GLES: (3, 0)}
        self.assertEqual(context.get_allowed_apis(), context.get_api())
        self.assertEqual(tuple(context.get_required_version()), minimum[context.get_api()])

    def test_no_allowed_api_preserves_the_preview_error(self):
        area = self.realize_preview(Gdk.GLAPI(0))
        self.assertIsNone(area.get_context())
        self.assertIsNotNone(area.get_error())
        self.assertIn('no API allowed', area.get_error().message)


class WorkspaceFrameGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('GTK display required')

    def test_every_family_renders_a_new_checked_frame_and_workspace_exports(self):
        with patch.object(os,'environ',dict(os.environ,RATIOLAB_UPDATE_CHECK='0')):
            result=self_test(gui=True)
        self.assertEqual(result['self_test'],'passed')
        self.assertEqual(result['preview_families'],list(FAMILIES))
        self.assertEqual(result['workspace_export'],'passed')
        self.assertTrue(result['framebuffer_has_geometry'])
        checks={row['phase'].removeprefix('family:'):row for row in result['preview_frame_checks']
                if row['phase'].startswith('family:')}
        self.assertEqual(set(checks),set(FAMILIES))
        for family,proof in checks.items():
            with self.subTest(family=family):
                self.assertIn(proof['mode'],('gtk-frame','suspended-capture'))
                self.assertGreater(proof['png_bytes'],8)
                self.assertGreater(proof['width'],0);self.assertGreater(proof['height'],0)
                self.assertGreater(proof['render_after'],proof['render_before'])


if __name__=='__main__':unittest.main()
