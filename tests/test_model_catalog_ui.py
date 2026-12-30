# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Browsing is isolated; accepting a variant is one undoable document edit."""
from copy import deepcopy
from pathlib import Path
import os, shutil, subprocess, unittest
import test_workspace_theme_preferences as fixtures
from test_workspace_theme_preferences import pump, wait_until
from geometry import FAMILIES, VARIANTS
from model_catalog_ui import Catalog


class ModelCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.WorkspaceThemePreferencesTests.setUpClass()

    setUp = fixtures.WorkspaceThemePreferencesTests.setUp
    close_apps = fixtures.WorkspaceThemePreferencesTests.close_apps
    launch = fixtures.WorkspaceThemePreferencesTests.launch

    def test_sidebar_thumbnail_tracks_the_display_finish_without_changing_the_project(self):
        from gi.repository import Gtk
        a = self.launch()
        token = a.document.token
        def image():
            snapshot = Gtk.Snapshot()
            a.catalog_picture.get_paintable().snapshot(snapshot, 480, 320)
            texture = a.win.get_renderer().render_texture(snapshot.to_node(), None)
            return texture.save_to_png_bytes().get_data()
        matte = image()
        a.theme_switch.set_active(True)
        self.assertNotEqual(image(), matte)
        a.theme_switch.set_active(False)
        self.assertEqual(image(), matte)
        a.settings_button.emit('clicked')
        editor = a.settings.theme_editor
        editor.choose_preset('slate')
        slate = image()
        editor.set_color('colors', 'accent', '#3584e4')
        self.assertNotEqual(image(), slate)
        editor.choose_preset('ratiolab')
        self.assertEqual(image(), matte)
        self.assertEqual(a.document.token, token)

    def test_switch_preserves_relative_camera_even_during_an_orbit(self):
        from model_catalog_ui import apply_selection
        a = self.launch()
        c = a.canvas
        self.assertTrue(wait_until(lambda: c.scene and not a.pending and not a._geometry_waiting))
        c.yaw, c.tilt, c.roll, c.zoom = .42, -.71, .15, 1.2
        pan = (.18, -.07, .03)
        c.pan_offset = tuple(v*c.camera_radius for v in pan)
        c.orient((0, 0, 1))
        self.assertIsNotNone(c.camera_transition)
        for family in ('spur', 'rack', 'parallel'):
            apply_selection(a, family, None)
            self.assertTrue(wait_until(lambda: c.design and c.design.family == family and not a._geometry_waiting))
            self.assertIsNone(c.camera_transition)
            self.assertEqual(c.camera_tick, 0)
            for value, expected in zip(c.camera_state()[:4], (.42, -.71, .15, 1.2)):
                self.assertAlmostEqual(value, expected)
            for value, expected in zip(c.pan_offset, pan):
                self.assertAlmostEqual(value/c.camera_radius, expected)

    def test_workspace_plane_touches_visible_mesh_instead_of_explosion_envelope(self):
        a = self.launch()
        c = a.canvas
        self.assertTrue(wait_until(lambda: c.scene and not a.pending and not a._geometry_waiting))
        parts = c.scene.parts
        def bottom(part):
            start, count = part.side
            return min(c.scene.vertices[6*start+2:6*(start+count):6]) + part.explosion[2]*c.explosion_scale
        def plane_z():
            points = []
            def project(p):
                points.append(p)
                return p[:2]
            a.workspace_plane._grid(320, 240, c.scene, c.palette['grid'], project, None)
            return points[0][2]
        for amount in (0., .45, 1., 0.):
            c.set_options(c.show_support, c.show_housing, amount, False)
            c.isolated_indices = None
            self.assertAlmostEqual(plane_z(), min(map(bottom, parts)), places=4)
            highest = max(parts, key=bottom)
            c.isolated_indices = (highest.source_index,)
            self.assertAlmostEqual(plane_z(), bottom(highest), places=4)

    def test_browse_cancel_and_apply_preserve_document_and_history(self):
        a=self.launch()
        self.assertTrue(wait_until(lambda:a.design and not a.pending and not a._geometry_waiting))
        before=deepcopy(a.project_snapshot());token=a.document.token
        picker=Catalog(a);a.model_catalog=picker;picker.window.present();pump(.2)
        self.assertEqual(set(picker.cards),set(FAMILIES))
        for family in FAMILIES:
            picker.choose(family);pump(.01)
            self.assertEqual(a.project_snapshot(),before)
        a.language.change('it');picker.search.set_text('cicloidale');picker.filter()
        self.assertTrue(picker.cards['cycloidal'].get_parent().get_visible())
        self.assertFalse(picker.cards['parallel'].get_parent().get_visible())
        picker.window.close();pump(.1)
        self.assertEqual(a.project_snapshot(),before);self.assertEqual(a.document.token,token)
        picker=Catalog(a);a.model_catalog=picker
        picker.choose('parallel');picker.selectors[0].set_selected(1);picker.commit();pump(.2)
        self.assertEqual(a.family,'parallel')
        self.assertEqual(a.read_values()['variant'],'helical')
        self.assertNotEqual(a.document.token,token)
        a.undo_project();pump(.2)
        self.assertEqual(a.project_snapshot(),before)

    def test_all_variant_choices_have_real_assets_and_complete_models(self):
        a=self.launch();picker=Catalog(a);a.model_catalog=picker
        count = 0
        for family in FAMILIES:
            picker.choose(family)
            expected = ('spur', 'helical', 'double') if family in ('planetary', 'parallel') else tuple(VARIANTS.get(family, (None,)))
            if family in VARIANTS:
                self.assertEqual(picker.selectors[0].get_model().get_n_items(), len(expected), family)
            for index, variant in enumerate(expected):
                if variant is not None:
                    picker.selectors[0].set_selected(index)
                self.assertEqual(picker.variant, variant, family)
                if family in ('planetary', 'parallel'):
                    self.assertEqual(len(picker.selectors), 2 if variant=='double' else 1)
                    self.assertEqual(picker.draft()['parameters']['variant'], variant)
                    if variant == 'double':
                        self.assertEqual(picker.selectors[1].get_selected(), 1)
                count += 1
            self.assertTrue((Path(__file__).resolve().parents[1]/'src/ratiolab_resources/model-catalog'/f'{family}.png').is_file())
        self.assertEqual(count, 36)
        picker.window.close()

    def test_double_helix_picker_and_header_agree_with_generated_groove(self):
        from geometry import DOUBLE_STYLES
        app = self.launch()
        for family in ('parallel', 'planetary'):
            for style in ('separated', 'joined'):
                with self.subTest(family=family, style=style):
                    app.catalog_button.emit('clicked')
                    picker = app.model_catalog
                    picker.choose(family, 'double')
                    if style == 'joined':
                        picker.selectors[1].set_selected(0)
                    self.assertEqual(picker.selectors[1].get_selected_item().get_string(), DOUBLE_STYLES[style])
                    picker.commit()
                    self.assertTrue(wait_until(lambda: app.design and app.design.family == family
                                               and app.design.values.get('double_style') == style
                                               and not app.pending and not app._geometry_waiting))
                    self.assertEqual(app.design.values['gap'] > 0, style == 'separated')
                    self.assertIn(DOUBLE_STYLES[style], app.catalog_summary.get_text())

    def test_live_language_changes_translate_placeholders_without_editing_input(self):
        from gi.repository import Gtk
        from ui_language import catalog, translate
        a = self.launch()
        before = deepcopy(a.project_snapshot())
        picker = Catalog(a); a.model_catalog = picker
        picker.window.present(); pump(.2)
        entry = Gtk.Entry(placeholder_text='Project name')
        entry.set_text('Tools')
        picker.detail.append(entry)
        picker.search.set_text('bevel-20-40.config.json')
        for code in (*catalog()['languages'], 'en'):
            a.language.change(code); pump(.02)
            with self.subTest(language=code):
                self.assertEqual(picker.search.get_placeholder_text(), translate('Search models…', code))
                self.assertEqual(entry.get_placeholder_text(), translate('Project name', code))
                self.assertEqual(entry.get_text(), 'Tools')
                self.assertEqual(picker.search.get_text(), 'bevel-20-40.config.json')
                self.assertEqual(a.project_snapshot(), before)
        picker.window.close()

    def test_separated_face_variant_initializes_a_real_groove(self):
        a=self.launch();picker=Catalog(a);a.model_catalog=picker
        picker.choose('face','double_helical');picker.extra['double_style']='separated'
        picker.commit();pump(.2)
        self.assertEqual(a.family,'face')
        self.assertEqual(a.read_values()['double_style'],'separated')
        self.assertGreater(a.read_values()['gap'],0)
        self.assertTrue(wait_until(lambda:a.design and a.design.family=='face' and not a._geometry_waiting))


class BrowserCatalogTests(unittest.TestCase):
    def test_all_catalog_silhouettes_are_centred_and_unclipped(self):
        import cairo
        root=Path(__file__).resolve().parents[1]/'src/ratiolab_resources/model-catalog'
        for name in (f'{family}{suffix}.png' for family in FAMILIES for suffix in ('','-matte')):
            with self.subTest(image=name):
                surface=cairo.ImageSurface.create_from_png(str(root/name))
                self.assertEqual((surface.get_width(),surface.get_height()),(480,320))
                surface.flush();raw=bytes(surface.get_data());stride=surface.get_stride();background=raw[:3]
                if name.endswith('-matte.png'):
                    self.assertEqual(raw[:4], bytes(4), 'The viewport must show through the thumbnail')
                xmin,ymin,xmax,ymax=480,320,-1,-1
                for y in range(320):
                    for x in range(480):
                        offset=y*stride+4*x
                        if max(abs(raw[offset+c]-background[c]) for c in range(3))>10:
                            xmin=min(xmin,x);xmax=max(xmax,x);ymin=min(ymin,y);ymax=max(ymax,y)
                self.assertGreater(xmax,xmin);self.assertGreater(ymax,ymin)
                self.assertLessEqual(abs((xmin+xmax)/2-239.5),1)
                self.assertLessEqual(abs((ymin+ymax)/2-159.5),1)
                self.assertGreaterEqual(min(xmin,ymin,479-xmax,319-ymax),24)

    def test_variants_precision_and_single_history_transaction(self):
        node=os.environ.get('RATIOLAB_TEST_NODE') or shutil.which('node')
        if not node:self.skipTest('Node.js required')
        result=subprocess.run([node,'--experimental-vm-modules',str(Path(__file__).with_name('webapp_model_catalog.mjs'))],capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
