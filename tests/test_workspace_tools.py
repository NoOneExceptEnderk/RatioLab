# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Real GTK integration for the dock, explicit export scope and compact layout."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import time
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,Gdk,Gio,GLib
import app as module
from geometry import generate
from test_interference_gui import pump,wait_until


class ToolWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not Gtk.init_check() or Gdk.Display.get_default() is None:
            raise unittest.SkipTest('GTK display required')
        cls.temp=TemporaryDirectory(prefix='ratiolab-tool-workspace-')
        root=Path(cls.temp.name)
        cls.env=patch.dict(os.environ,dict(XDG_CONFIG_HOME=str(root/'config'),XDG_DATA_HOME=str(root/'data'),APPDATA=str(root/'roaming'),LOCALAPPDATA=str(root/'local')))
        cls.env.start()
        cls.app=module.ReducerApp();cls.app.set_application_id(f'local.ratiolab.tools.p{os.getpid()}')
        cls.app.set_flags(Gio.ApplicationFlags.NON_UNIQUE);cls.app.register(None);cls.app.activate()
        # Finish the initial allocation before remapping at the compact size.
        from ratiolab_checks import _wait_for_frame
        _wait_for_frame(cls.app.canvas, GLib.MainContext.default())

    @classmethod
    def tearDownClass(cls):
        cls.app.text_size.set_selected(0)
        for win in cls.app.get_windows():win.destroy()
        pump();cls.env.stop();cls.temp.cleanup()

    def setUp(self):
        a=self.app
        for c in (a.components,a.combination_search,a.interference):
            if c.window:c.window.close()
        a.text_size.set_selected(0);a.pick_mode.set_selected(1)
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='parallel',parameters=generate('parallel').values))
        monitor=Gdk.Display.get_default().get_monitor_at_surface(a.win.get_surface())
        # X11 exposes the desktop work area; other backends expose its monitor.
        area=monitor.get_workarea() if hasattr(monitor,'get_workarea') else monitor.get_geometry()
        # Keep the compact test inside the available desktop. The window
        # manager can allocate less client space to accommodate decorations.
        self.window_limit=(min(1280,area.width),min(800,area.height))
        a.win.unfullscreen();a.win.unmaximize();pump(.1)
        a.win.set_visible(False);a.win.set_default_size(*self.window_limit);a.win.present();pump(.15)
        # Some window managers automatically maximize large newly mapped windows.
        a.win.unmaximize()
        self.wait_for(lambda: a.win.get_mapped() and not a.win.is_maximized()
                      and 0 < a.win.get_width() <= self.window_limit[0]
                      and 0 < a.win.get_height() <= self.window_limit[1], seconds=10)
        self.next_frame()

    def layout_budget(self):
        a=self.app
        return f'actual window {a.win.get_width()}x{a.win.get_height()}, desktop-constrained request {self.window_limit[0]}x{self.window_limit[1]}'

    def wait_for(self,predicate,seconds=3):
        deadline=time.monotonic()+seconds;context=GLib.MainContext.default()
        while time.monotonic()<deadline:
            if predicate():return
            if context.pending():context.iteration(False)
            else:time.sleep(.002)
        self.fail('Tool layout did not settle: '+self.layout_budget())

    def assert_reachable(self,widget):
        self.assertTrue(widget.get_mapped())
        ok,bounds=widget.compute_bounds(self.app.win)
        self.assertTrue(ok);self.assertGreaterEqual(bounds.get_x(),0);self.assertGreaterEqual(bounds.get_y(),0)
        self.assertLessEqual(bounds.get_x()+bounds.get_width(),self.app.win.get_width())
        self.assertLessEqual(bounds.get_y()+bounds.get_height(),self.app.win.get_height())

    def next_frame(self):
        painted=[];clock=self.app.win.get_frame_clock()
        handler=clock.connect('after-paint',lambda *_:painted.append(True))
        try:
            self.app.win.queue_draw();self.wait_for(lambda:bool(painted))
        finally:clock.disconnect(handler)

    def test_closed_dock_gives_space_back_to_model(self):
        a=self.app
        self.assertFalse(a.tools.box.get_visible())
        # The approved second toolbar and visible transport/rate rows share
        # the native window height with the model; retain a usable 3D area.
        self.assertGreaterEqual(a.canvas.get_height(),max(250,a.win.get_height()-420),self.layout_budget())
        width=a.canvas.get_width();a.components.open();pump(.05)
        self.assertEqual(a.canvas.get_width(),width);self.assertEqual(a.tools.active,'components')
        a.tools.close_current();pump(.05)
        self.assertIsNone(a.components.window);self.assertFalse(a.tools.box.get_visible())
        self.assertEqual(a.canvas.get_width(),width)

    def test_contextual_metrology_and_tool_drafts_survive_close(self):
        a=self.app;token=a.document.token
        a.components.open();a.components.select((1,))
        a.components.metrology_button.emit('clicked')
        gauge=a.gear_measurement
        self.assertEqual(gauge.selected_index(),1)
        from gui_workflow import numeric_value
        exact=numeric_value(gauge.diameter)
        gauge.window.close();gauge.open()
        self.assertEqual(numeric_value(gauge.diameter),exact)
        gauge.diameter.set_text('2.7512345');gauge.window.close();gauge.open()
        self.assertEqual(gauge.selected_index(),1)
        self.assertEqual(gauge.diameter.get_text(),'2.7512345')
        search=a.combination_search;search.open()
        search.fields['target'].set_text('7.125')
        search.ranking.set_selected(1)
        search.window.close();search.open()
        self.assertEqual(search.fields['target'].get_text(),'7.125')
        self.assertEqual(search.ranking.get_selected(),1)
        backlash=a.backlash;backlash.open();backlash.target.set_text('.23456789')
        backlash.window.close();backlash.open()
        self.assertEqual(backlash.target.get_text(),'.23456789')
        backlash.advanced.set_expanded(True);pump(.05)
        backlash.seconds.set_text('-');backlash.window.close();backlash.open();pump(.05)
        self.assertEqual(backlash.seconds.get_text(),'-')
        self.assertFalse(backlash.start())
        backlash.window.close();gauge.window.close()
        self.assertEqual(a.document.token,token)

    def test_finding_filter_keeps_coverage_and_edit_revokes_report(self):
        from interference import Analysis, Settings
        from dataclasses import asdict
        c=self.app.interference;c.open()
        rows=[dict(kind=kind,index_a=0,index_b=1,part_a='Pinion',part_b='Wheel',expected='',distance=0.,phase_degrees=0.,samples=1,depth_lower_bound=None)
              for kind in ('Separated','Boundary contact / unresolved','Intersection')]
        c.result=Analysis(asdict(Settings(step_degrees=180)),rows=rows,planned_poses=2,completed_poses=1,coverage_complete=False)
        c.present_result();c.finding_filter.set_selected(1)
        self.assertEqual([row['kind'] for row in c.filtered_rows()],['Intersection'])
        self.assertIn('1/2 poses',c.coverage.get_text())
        c.step.set_text('-')
        self.assertIsNone(c.result)
        self.assertFalse(c.save_button.get_sensitive())

    def test_saving_a_partial_report_keeps_coverage_visible(self):
        from combination_search import Settings as SearchSettings
        from interference import Settings as CheckSettings
        a=self.app
        search=a.combination_search
        check=a.interference
        with TemporaryDirectory() as directory:
            for controller,start in (
                (search, lambda: search.start(SearchSettings(target=3,max_candidates=1), {'pinion':(20,21), 'wheel':(60,63)})),
                (check, lambda: check.start(CheckSettings(step_degrees=180,max_poses=1))),
            ):
                with self.subTest(tool=type(controller).__module__):
                    controller.open()
                    start()
                    self.assertTrue(wait_until(lambda:controller.result is not None))
                    status=controller.status.get_text()
                    self.assertRegex(status,'PARTIAL|INCOMPLETE')
                    path=Path(directory)/f'{type(controller).__module__}.txt'
                    with patch.object(Gtk,'FileChooserNative') as factory:
                        chooser=factory.return_value
                        chooser.get_property.return_value=None
                        chooser.get_file.return_value=Gio.File.new_for_path(str(path))
                        controller.save()
                        signal,response=chooser.connect.call_args.args
                        self.assertEqual(signal,'response')
                        response(chooser,Gtk.ResponseType.ACCEPT)
                    self.assertTrue(path.is_file())
                    self.assertEqual(controller.status.get_text(),status)
                    controller.window.close()

    def test_components_reopen_keeps_summary_in_the_current_panel(self):
        a=self.app;c=a.components
        snapshot=a.project_snapshot();token=a.document.token;design=a.design
        summary=c.summary
        for _ in range(3):
            c.open();self.next_frame()
            self.assertIs(c.summary,summary)
            self.assertIs(summary.get_parent(),c.window.body)
            self.assertTrue(summary.get_mapped())
            self.assertTrue(summary.get_text())
            c.window.close();pump(.05)
            self.assertIsNone(c.window)
        self.assertEqual(a.project_snapshot(),snapshot)
        self.assertEqual(a.document.token,token)
        self.assertIs(a.design,design)

    def test_new_scroll_position_wins_over_an_older_pending_rebuild(self):
        import gui_workflow
        a=self.app
        a.load_config_data(dict(format='solidcraft-riduttori/1',family='cycloidal',parameters=generate('cycloidal',dict(variant='dual')).values))
        gui_workflow.show_page(a,'geometry');a.advanced_expander.set_expanded(True);pump(.3)
        adj=a.page_scrolls['geometry'].get_vadjustment()
        adj.set_value(0);gui_workflow.preserve_scroll(a)
        adj.set_value(100);self.assertEqual(adj.get_value(),100)
        a.make_fields();pump(.3)
        self.assertAlmostEqual(adj.get_value(),100,delta=1)
        self.assertTrue(a.advanced_expander.get_expanded())

    def test_switch_preserves_form_and_selection_without_document_edits(self):
        a=self.app;token=a.document.token
        a.components.open();a.components.select((0,1));component_panel=a.components.window
        a.combination_search.open();search_panel=a.combination_search.window
        a.combination_search.fields['target'].set_text('7.125')
        a.components.open();self.assertIs(a.components.window,component_panel)
        self.assertEqual(a.components.selected,(0,1));self.assertEqual(a.document.token,token)
        a.combination_search.open();self.assertIs(a.combination_search.window,search_panel)
        self.assertEqual(a.combination_search.fields['target'].get_text(),'7.125')
        a.viewport_paned.set_position(450);pump(.05);position=a.viewport_paned.get_position()
        a.components.open();pump(.05);self.assertEqual(a.viewport_paned.get_position(),position)

    def test_measure_and_navigation_are_distinct_and_reversible(self):
        a=self.app;a.pick_mode.set_selected(2);pump(.05)
        self.assertTrue(a.components.measure.get_active())
        self.assertEqual(a.components.inspector_stack.get_visible_child_name(),'measure')
        a.components.inspector_stack.set_visible_child_name('parts')
        self.assertEqual(a.pick_mode.get_selected(),1)
        a.components.inspector_stack.set_visible_child_name('measure')
        self.assertEqual(a.pick_mode.get_selected(),2)
        a.pick_mode.set_selected(0)
        self.assertEqual(a.pick_mode.get_selected(),0);self.assertFalse(a.components.measure.get_active())
        a.components.select((0,));a.canvas.emit('component-click',0,0,False)
        self.assertEqual(a.components.selected,(0,))
        a.pick_mode.set_selected(1);a.canvas.emit('component-click',0,0,False)
        self.assertEqual(a.components.selected,())

    def test_export_scope_counts_and_routes_ignore_visibility(self):
        a=self.app;c=a.components;c.select((0,1));a.export_scope.set_selected(1);a.update_export_scope()
        self.assertIn('2 selected / 4',a.export_count.get_text())
        a.view_options['support'].set_active(True);c.isolate();a.update_export_scope()
        self.assertIn('2 selected / 4',a.export_count.get_text())
        # Select STEP in the current export chooser and confirm the action.
        formats = a.export_format.get_model()
        step = next(i for i in range(formats.get_n_items()) if formats.get_string(i) == 'STEP for CAD')
        a.export_format.set_selected(step)
        self.assertTrue(a.export_confirm.get_sensitive())
        with patch.object(c, 'export') as selected:
            a.export_confirm.emit('clicked')
            selected.assert_called_once_with('step', phase_marks='none')
        a.export_scope.set_selected(0);a.update_export_scope()
        self.assertIn('All 4',a.export_count.get_text())
        c.select(());a.export_scope.set_selected(1);a.update_export_scope()
        self.assertFalse(a.export_confirm.get_sensitive())
        self.assertIn('Select current components', a.export_count.get_text())
        with patch.object(c, 'export') as selected:
            a.export_confirm.emit('clicked')
            selected.assert_not_called()

    def test_interference_coverage_stays_visible_when_a_pose_is_selected(self):
        from interference import Settings
        from test_interference_gui import wait_until
        a=self.app;c=a.interference;c.open();c.start(Settings(step_degrees=180,max_seconds=20))
        self.assertTrue(wait_until(lambda:c.cancel is None,25));self.assertIsNotNone(c.result)
        c.list.select_row(c.list.get_row_at_index(0));pump(.03)
        self.assertTrue(c.coverage.get_visible())
        self.assertIn('Complete sampled coverage' if c.result.coverage_complete else 'INCOMPLETE coverage',c.status.get_text())
        self.assertIn('180°',c.coverage.get_text())
        self.assertIn(f'{c.result.completed_poses}/{c.result.planned_poses} poses',c.coverage.get_text())
        a.inputs['module'].set_text('-')
        self.assertFalse(c.coverage.get_visible());self.assertIsNone(c.result)

    def test_compact_enlarged_tools_keep_actions_and_focus_reachable(self):
        a=self.app
        for scale in (0,1,2):
            with self.subTest(scale=scale):
                a.text_size.set_selected(scale)
                for controller in (a.components,a.combination_search,a.interference,a.backlash,a.gear_measurement):
                    controller.open();self.next_frame()
                    self.assertLessEqual(a.win.get_width(),self.window_limit[0],self.layout_budget())
                    self.assertLessEqual(a.win.get_height(),self.window_limit[1],self.layout_budget())
                    self.assertGreater(a.canvas.get_width(),250)
                    for control in (a.tools.menu,a.export_menu,a.cad_menu,a.motion_reset):
                        ok,rect=control.compute_bounds(a.win)
                        self.assertTrue(ok)
                        self.assertGreaterEqual(rect.get_x(),0)
                        self.assertLessEqual(rect.get_x()+rect.get_width(),a.win.get_width())
                        self.assertGreaterEqual(rect.get_y(),0)
                        self.assertLessEqual(rect.get_y()+rect.get_height(),a.win.get_height())
                    panel=controller.window
                    self.assertGreater(panel.scroll.get_height(),80)
                    target=controller.export_buttons[0] if controller is a.components else controller.run_button
                    if controller is a.components:
                        a.components.inspector_stack.set_visible_child_name('parts')
                        a.components.select((0,))
                    else:
                        # The primary command stays pinned outside the scrolling form.
                        self.assertFalse(target.is_ancestor(panel.scroll))
                    self.assertTrue(target.grab_focus())
                    # The dock may scroll the target into view after paint.
                    def focused_in_window():
                        ok,rect=target.compute_bounds(a.win)
                        return (ok and target.is_focus() and rect.get_y()>=0 and
                                rect.get_y()+rect.get_height()<=a.win.get_height())
                    self.wait_for(focused_in_window)
                    ok,bounds=target.compute_bounds(a.win)
                    self.assertTrue(ok);self.assertGreaterEqual(bounds.get_y(),0)
                    self.assertLessEqual(bounds.get_y()+bounds.get_height(),a.win.get_height())
                    self.assertGreaterEqual(bounds.get_x(),0)
                    self.assertLessEqual(bounds.get_x()+bounds.get_width(),a.win.get_width())
        a.text_size.set_selected(0)

    def test_expand_restore_preserves_document_selection_scene_and_parent_visibility(self):
        a=self.app;c=a.components;c.open();c.select((0,1));pump(.05)
        a.workspace_paned.set_position(330);a.viewport_paned.set_position(420);pump(.05)
        positions=(a.workspace_paned.get_position(),a.viewport_paned.get_position())
        token=a.document.token;snapshot=a.project_snapshot();scene=a.canvas.scene;design=a.design;panel=c.window
        visibility=(a.parameter_panel.get_visible(),a.preview_overlay.get_visible(),a.workspace_extras.get_visible())
        child_visible=a.warning_bar.get_visible()
        a.tools.expand_button.emit('clicked');self.assertTrue(a.tools.expanded)
        self.wait_for(lambda:a.tools.box.get_width()>=a.win.get_width()-32)
        for parent in (a.parameter_panel,a.canvas,a.workspace_extras):self.assertFalse(parent.get_visible())
        self.assertTrue(a.preview_overlay.get_visible())
        self.assertEqual(a.warning_bar.get_visible(),child_visible)
        # New child state while the parent is hidden must remain current.
        a.warning_bar.set_visible(not child_visible)
        self.assertEqual(a.tools.expand_button.get_label(),'Restore workspace');self.assert_reachable(a.tools.expand_button)
        self.assertIs(c.window,panel);self.assertEqual(c.selected,(0,1))
        a.tools.expand_button.emit('clicked');self.wait_for(lambda:not a.tools.restoring)
        self.assertEqual((a.parameter_panel.get_visible(),a.preview_overlay.get_visible(),a.workspace_extras.get_visible()),visibility)
        self.assertEqual(a.warning_bar.get_visible(),not child_visible)
        self.assertEqual((a.workspace_paned.get_position(),a.viewport_paned.get_position()),positions)
        self.assertEqual(a.document.token,token);self.assertEqual(a.project_snapshot(),snapshot)
        self.assertIs(a.design,design);self.assertIs(a.canvas.scene,scene);self.assertEqual(c.selected,(0,1))
        self.assertIs(c.window,panel);self.assertFalse(a.tools.expanded)

    def test_switch_and_nonactive_close_keep_expansion_and_existing_forms(self):
        a=self.app;a.components.open();a.components.select((0,));components=a.components.window
        a.combination_search.open();a.combination_search.fields['target'].set_text('7.125')
        search=a.combination_search.window;a.components.open();a.tools.expand_button.emit('clicked')
        a.combination_search.open();self.assertTrue(a.tools.expanded);self.assertIs(a.combination_search.window,search)
        self.assertEqual(a.combination_search.fields['target'].get_text(),'7.125')
        a.components.open();self.assertIs(a.components.window,components);self.assertEqual(a.components.selected,(0,))
        search.close();self.assertTrue(a.tools.expanded);self.assertEqual(a.tools.active,'components')
        self.assertFalse(a.parameter_panel.get_visible());self.assertFalse(a.canvas.get_visible())
        a.tools.expand_button.emit('clicked');self.wait_for(lambda:not a.tools.restoring)
        self.assertEqual(a.components.selected,(0,))

    def test_restore_then_close_same_frame_keeps_normal_reopen_width(self):
        a=self.app;a.components.open();a.viewport_paned.set_position(450);self.next_frame()
        self.assertGreater(a.tools.box.get_width(),0)
        normal=a.tools.box.get_width();a.tools.expand_button.emit('clicked')
        self.wait_for(lambda:a.tools.box.get_width()>=a.win.get_width()-32)
        self.assertGreater(a.tools.box.get_width(),normal)
        a.tools.expand_button.emit('clicked');a.tools.close_button.emit('clicked')
        self.assertFalse(a.tools.expanded);self.assertIsNone(a.components.window)
        self.assertEqual(a.tools.last_width,normal)
        self.wait_for(lambda:not a.tools.restoring)
        a.components.open();self.next_frame()
        self.assertAlmostEqual(a.tools.box.get_width(),normal,delta=2)
        self.assertTrue(a.parameter_panel.get_visible());self.assertTrue(a.preview_overlay.get_visible())

    def test_escape_registered_action_restores_before_normal_tool_close(self):
        a=self.app;a.components.open();a.components.select((0,));token=a.document.token
        a.tools.expand_button.emit('clicked')
        self.assertTrue(a.tools.shortcuts.get_item(0).get_action().activate(Gtk.ShortcutActionFlags.EXCLUSIVE,a.win,None))
        self.assertFalse(a.tools.expanded);self.assertIsNone(a.components.window)
        self.assertTrue(a.parameter_panel.get_visible());self.assertTrue(a.preview_overlay.get_visible())
        self.assertTrue(a.workspace_extras.get_visible());self.assertEqual(a.document.token,token)
        self.assertEqual(a.components.selected,(0,))

    def test_expanded_tools_use_compact_workspace_at_normal_and_large_font(self):
        a=self.app
        monitor=Gdk.Display.get_default().get_monitor_at_surface(a.win.get_surface())
        area=monitor.get_workarea() if hasattr(monitor,'get_workarea') else monitor.get_geometry()
        for width in (1280,1366):
            self.window_limit=(min(width,area.width),min(768,area.height))
            a.win.set_visible(False);a.win.set_default_size(*self.window_limit);a.win.present();pump(.12)
            a.win.unmaximize();self.wait_for(lambda:not a.win.is_maximized())
            for scale in (0,2):
                a.text_size.set_selected(scale)
                for controller in (a.components,a.combination_search,a.interference):
                    with self.subTest(width=width,scale=scale,tool=type(controller).__module__):
                        controller.open();self.next_frame()
                        normal_height=controller.window.scroll.get_height()
                        a.tools.expand_button.emit('clicked')
                        try:
                            self.wait_for(lambda:a.tools.box.get_width()>=a.win.get_width()-32 and controller.window.scroll.get_height()>0)
                            self.next_frame()
                            self.assertLessEqual(a.win.get_width(),self.window_limit[0],self.layout_budget())
                            self.assertLessEqual(a.win.get_height(),self.window_limit[1],self.layout_budget())
                            self.assertGreaterEqual(controller.window.scroll.get_height(),max(220,normal_height+80))
                            self.assert_reachable(a.tools.expand_button);self.assert_reachable(a.tools.close_button)
                            self.assert_reachable(a.tools.menu)
                            self.assert_reachable(a.view_menu)
                            if controller is a.components:
                                controller.select((0,));target=controller.export_buttons[0]
                            else:
                                self.assert_reachable(controller.cancel_button);target=controller.run_button
                            self.assertTrue(target.grab_focus())
                            # The new selection first allocates its nominal dimensions.
                            # The dock then scrolls after paint; the next frame applies it.
                            self.next_frame()
                            self.next_frame()
                            self.assertTrue(target.is_focus())
                            self.assert_reachable(target)
                            if controller is a.components:
                                viewport = controller.window.scroll
                                ok, rect = target.compute_bounds(viewport)
                                self.assertTrue(ok)
                                self.assertGreaterEqual(rect.get_y(), 0)
                                self.assertLessEqual(rect.get_y() + rect.get_height(), viewport.get_height())
                        finally:
                            a.tools.restore_workspace();self.wait_for(lambda:not a.tools.restoring)
        a.text_size.set_selected(0)

    def test_reference_controls_use_local_vectors_and_separate_buttons(self):
        from copy import deepcopy
        from navigation_cube import NavigationCube
        a=self.app
        self.assertFalse(hasattr(a,'help_button'))
        self.assertFalse(hasattr(a,'app_guide'))
        self.assertIsInstance(a.navigation_cube,NavigationCube)
        self.assertTrue(a.navigation_cube.get_mapped())
        self.assertEqual((a.navigation_cube.get_width(),a.navigation_cube.get_height()),(116,116))
        buttons=(a.view_menu,a.pan_button,a.tools.menu)
        for button,name in zip(buttons,('sliders','pan','wrench')):
            with self.subTest(glyph=name):
                icon=button.workspace_icon if button is a.tools.menu else button.get_child()
                self.assertTrue(button.get_mapped())
                self.assertIsInstance(icon,Gtk.DrawingArea)
                self.assertEqual(icon.glyph_name,name)
                size=16 if button is a.tools.menu else 19
                self.assertEqual((icon.get_width(),icon.get_height()),(size,size))
                self.assertTrue(icon.is_ancestor(button.get_parent()))
                wrapper=button.get_parent()
                ok,glyph=icon.compute_bounds(wrapper);self.assertTrue(ok)
                ok,action=button.compute_bounds(wrapper);self.assertTrue(ok)
                self.assertGreaterEqual(glyph.get_x(),action.get_x())
                self.assertLessEqual(glyph.get_x()+glyph.get_width(),action.get_x()+action.get_width())
        self.assertEqual(a.tools.menu.get_label(),'Tools')
        self.assertEqual(a.view_menu.get_tooltip_text(),'Display options')
        self.assertEqual(a.preview_toolbar.get_spacing(),6)
        ok,view=a.view_menu.compute_bounds(a.navigation_controls);self.assertTrue(ok)
        ok,pan=a.pan_button.compute_bounds(a.navigation_controls);self.assertTrue(ok)
        self.assertEqual(round(view.get_x()-pan.get_x()-pan.get_width()),2)
        self.assertEqual(round(view.get_height()),29)
        self.assertEqual(round(pan.get_y()),round(view.get_y()))
        ok,tools=a.tools.menu.compute_bounds(a.win);self.assertTrue(ok)
        ok,cube=a.navigation_cube.compute_bounds(a.win);self.assertTrue(ok)
        self.assertLessEqual(tools.get_y()+tools.get_height(),cube.get_y())
        self.assertEqual(round(tools.get_height()),34)
        self.assertEqual(round(a.preview_toolbar.get_height()),34)
        snapshot=deepcopy(a.project_snapshot());token=a.document.token
        self.assertIsInstance(a.theme_switch,Gtk.Switch)
        self.assertIs(a.appearance_button,a.settings_button)
        self.assertIsNone(a.theme_switch.get_parent())
        self.assertFalse(a.theme_switch.get_mapped())
        theme=a.theme_switch.get_active();design=a.design
        try:
            a.theme_switch.set_active(not theme);pump(.05)
            self.assertEqual(a.workspace_theme,'light' if not theme else 'dark')
            self.assertIs(a.design,design)
        finally:a.theme_switch.set_active(theme)
        a.pan_button.set_active(True);self.assertTrue(a.canvas.pan_mode)
        a.pan_button.set_active(False);self.assertFalse(a.canvas.pan_mode)
        keys=next(c for c in a.navigation_cube.observe_controllers()
                  if isinstance(c,Gtk.EventControllerKey))
        self.assertTrue(keys.emit('key-pressed',Gdk.KEY_5,0,Gdk.ModifierType(0)))
        self.assertTrue(wait_until(lambda:a.canvas.camera_transition is None))
        self.assertEqual((a.canvas.yaw,a.canvas.tilt),(0,0))
        self.assertTrue(keys.emit('key-pressed',Gdk.KEY_Home,0,Gdk.ModifierType(0)))
        # Display and Tools still control their actual mutually exclusive overlays.
        a.view_menu.emit('clicked');self.next_frame()
        self.assertTrue(a.view_panel.get_visible());self.assertTrue(a.view_menu.get_active())
        self.assertIs(a.view_panel.get_parent(),a.preview_overlay)
        self.assertTrue(a.view_panel.has_css_class('tool-dock'))
        ok,view=a.view_menu.compute_bounds(a.preview_overlay);self.assertTrue(ok)
        ok,panel=a.view_panel.compute_bounds(a.preview_overlay);self.assertTrue(ok)
        anchor = round(view.get_y()+view.get_height())
        bottom = round(panel.get_y()+panel.get_height())
        if anchor+6+panel.get_height() <= a.preview_overlay.get_height()-4:
            self.assertEqual(round(panel.get_y()-view.get_y()-view.get_height()),6)
        else:
            # Short previews lift the panel to keep its controls reachable.
            self.assertLess(round(panel.get_y()),anchor+6)
            self.assertGreaterEqual(round(panel.get_y()),54)
            self.assertEqual(bottom,a.preview_overlay.get_height()-4)
        self.assertEqual(round(panel.get_x()+panel.get_width()-view.get_x()-view.get_width()),0)
        self.assertLessEqual(panel.get_y()+panel.get_height(),a.preview_overlay.get_height())
        self.assertTrue(a.pick_mode.get_mapped());self.assertTrue(a.explode_slider.get_mapped())
        a.tools.menu.emit('clicked');pump(.05)
        self.assertTrue(a.tools.box.get_visible());self.assertTrue(a.tools.menu.get_active())
        self.assertFalse(a.view_menu.get_active());self.assertFalse(a.view_panel.get_visible())
        a.tools.close_current()
        self.assertEqual(a.project_snapshot(),snapshot);self.assertEqual(a.document.token,token)

    def test_reference_tool_chooser_uses_local_vectors_and_compact_rows(self):
        a=self.app
        a.tools.menu.set_active(True);pump(.1)
        try:
            self.assertEqual(len(a.tools.command_buttons),7)
            for button in a.tools.command_buttons:
                with self.subTest(action=button.get_label()):
                    self.assertIsInstance(button.workspace_icon,Gtk.DrawingArea)
                    self.assertEqual(button.workspace_icon.get_width(),16)
                    self.assertEqual(button.workspace_icon.get_height(),16)
                    row=button.get_parent()
                    ok,rect=button.compute_bounds(row);self.assertTrue(ok)
                    self.assertEqual(round(rect.get_height()),41)
                    ok,icon=button.workspace_icon.compute_bounds(row);self.assertTrue(ok)
                    ok,text=button.get_child().compute_bounds(row);self.assertTrue(ok)
                    self.assertEqual(round(text.get_x()-icon.get_x()-icon.get_width()),6)
        finally:a.tools.close_current()

    def test_tools_button_chooser_back_and_view_keep_actual_forms(self):
        a=self.app;tools=a.tools
        width,height=a.canvas.get_width(),a.canvas.get_height()
        token=a.document.token;scene=a.canvas.scene
        tools.menu.emit('clicked');pump(.05)
        self.assertTrue(tools.menu.get_active());self.assertTrue(tools.box.get_visible())
        self.assertEqual(tools.stack.get_visible_child_name(),'chooser')
        self.assertFalse(tools.back_button.get_visible())
        self.assertFalse(tools.expand_button.get_visible())
        self.assertEqual(set(tools.controllers),{'components','search','interference','gear_measurement','backlash'})
        rows=[];row=tools.commands.get_first_child()
        while row:
            rows.append(row.get_child());row=row.get_next_sibling()
        self.assertEqual(rows[:4],[tools.controllers[key].button for key in
            ('components','interference','gear_measurement','backlash')])
        self.assertNotIn('Find combinations', {button.get_label().rstrip('…') for button in rows})
        self.assertNotIn('Find combinations', tools.context.get_text())
        self.assertEqual(len(tools.command_buttons),7)
        self.assertTrue({'Bill of materials','Calculation report','Model notes'} <= {button.get_label() for button in tools.command_buttons})
        for button in tools.command_buttons:
            self.assertTrue(button.is_ancestor(tools.commands))
        a.find_combinations_button.emit('clicked');pump(.05)
        panel=a.combination_search.window
        a.combination_search.mode_button.emit('clicked')
        a.combination_search.fields['target'].set_text('7.125')
        self.assertEqual(tools.stack.get_visible_child_name(),'search')
        self.assertTrue(tools.back_button.get_visible());self.assertTrue(tools.menu.get_active())
        tools.back_button.emit('clicked');pump(.05)
        self.assertEqual(tools.stack.get_visible_child_name(),'chooser')
        tools.close_button.emit('clicked');pump(.05)
        self.assertFalse(tools.menu.get_active());self.assertFalse(tools.box.get_visible())
        self.assertIs(a.combination_search.window,panel)
        tools.menu.emit('clicked');a.find_combinations_button.emit('clicked');pump(.05)
        self.assertEqual(a.combination_search.fields['target'].get_text(),'7.125')
        tools.expand_button.emit('clicked');self.assertTrue(tools.expanded)
        a.view_menu.set_active(True);pump(.1)
        self.assertFalse(tools.expanded);self.assertFalse(tools.menu.get_active())
        self.assertTrue(a.view_panel.get_visible());self.assertFalse(tools.box.get_visible())
        tools.menu.emit('clicked');pump(.05)
        self.assertFalse(a.view_menu.get_active());self.assertFalse(a.view_panel.get_visible())
        self.assertEqual(tools.stack.get_visible_child_name(),'chooser')
        a.find_combinations_button.emit('clicked');pump(.05)
        self.assertIs(a.combination_search.window,panel)
        self.assertEqual(a.combination_search.fields['target'].get_text(),'7.125')
        self.assertEqual((a.canvas.get_width(),a.canvas.get_height()),(width,height))
        self.assertEqual(a.document.token,token);self.assertEqual(id(a.canvas.scene),id(scene))
        tools.close_current();pump(.05)
        self.assertIsNone(a.combination_search.window)
        self.assertFalse(tools.menu.get_active());self.assertFalse(tools.box.get_visible())

    def test_view_and_all_tools_overlay_preserve_camera_viewport_and_drafts(self):
        a=self.app
        a.canvas.view('front');pump(.05)
        a.inputs['module'].set_text('-')
        self.assertFalse(a.refresh());pump(.2)
        scene=a.canvas.scene;token=a.document.token
        width,height=a.canvas.get_width(),a.canvas.get_height()
        raw=a.inputs['module'].get_text()
        for controller in (a.components,a.combination_search,a.interference,a.gear_measurement,a.backlash):
            controller.open();self.next_frame()
            self.assertIs(controller.window.get_parent(),a.tools.stack)
            self.assertTrue(a.tools.box.get_visible())
            self.assertEqual((a.canvas.get_width(),a.canvas.get_height()),(width,height))
            ok,panel=a.tools.box.compute_bounds(a.preview_overlay)
            self.assertTrue(ok);self.assertGreaterEqual(panel.get_x(),0)
            self.assertLessEqual(panel.get_x()+panel.get_width(),a.preview_overlay.get_width())
            self.assertEqual(a.inputs['module'].get_text(),raw)
            a.view_menu.set_active(True);pump(.05)
            self.assertFalse(a.tools.box.get_visible());self.assertTrue(a.view_panel.get_visible())
            self.assertEqual((a.canvas.get_width(),a.canvas.get_height()),(width,height))
            a.view_menu.set_active(False)
            controller.window.close()
        self.assertEqual(id(a.canvas.scene),id(scene));self.assertEqual(a.document.token,token)

    def test_bom_exposes_internal_bushings_in_the_assembled_pose(self):
        app = self.app
        design = generate('planetary', {'variant': 'two_stage_double', 'planet_bushing': 'GSM-0608-04'})
        app.load_config_data(dict(format='solidcraft-riduttori/1', family=design.family, parameters=design.values))
        main_selection = app.canvas.selected_indices
        window = app.show_bom()
        try:
            bom = window.bom
            preview = bom.preview
            self.wait_for(lambda: preview.scene and preview.render_serial and bom.list.get_selected_row(), 25)
            bushings = bom.list.get_selected_row()
            self.assertEqual(bushings.bom_item['kind'], 'planet_bushing')
            indices = set(bushings.bom_item['indices'])
            self.assertEqual(set(preview.selected_indices), indices)
            self.assertEqual(preview.exploded, 0)
            self.assertIsNone(preview.isolated_indices)
            self.assertEqual(app.canvas.selected_indices, main_selection)

            def visible_ids():
                pixels = preview._part_id_frame()
                self.assertIsNotNone(pixels)
                return {r+256*g+65536*b-1 for r,g,b in zip(pixels[0::4], pixels[1::4], pixels[2::4])}

            self.assertTrue(indices & visible_ids())
            preview.context_opacity = None
            preview.pickable_indices = None
            self.assertFalse(indices & visible_ids(), 'fixture must cover the bushings in the opaque assembly')
        finally:
            window.close()


if __name__=='__main__':unittest.main()
