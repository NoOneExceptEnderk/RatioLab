# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Desktop project list over the existing workspace and its live GL canvas."""
from pathlib import Path

from gi.repository import Gdk, GLib, Gtk, Pango

from model_catalog_ui import catalog_image
from project_archive import read_preview
from ui_language import translate
from workspace_ui import workspace_glyph


def _icon(name, button):
    glyph = workspace_glyph(name, button)
    glyph.set_valign(Gtk.Align.CENTER)
    glyph.set_halign(Gtk.Align.CENTER)
    return glyph


class ProjectHome:
    def __init__(self, app, pages):
        self.app = app
        self.tick = 0
        self.workspace = pages.get_child()
        self.page = Gtk.Box(visible=False, spacing=24, css_classes=['project-home'])
        app.workspace_plane.home_page = self.page
        pages.add_overlay(self.page)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                          css_classes=['home-sidebar'])
        commands = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      width_request=220)
        commands.set_child(sidebar)
        self.page.append(commands)
        self.buttons = {}
        for key, title, icon in (
            ('back', 'Back to project', 'back'),
            ('new', 'New project', 'plus'),
            ('open', 'Open project…', 'folder'),
            ('save', 'Save', 'save'),
            ('export', 'Export…', 'download'),
            ('settings', 'Settings', 'settings'),
        ):
            if key in ('new', 'settings'):
                sidebar.append(Gtk.Separator())
            button = Gtk.Button(css_classes=['flat'])
            button.add_css_class(f'home-command-{len(self.buttons)}')
            content = Gtk.Box(spacing=10)
            content.append(_icon(icon, button))
            content.append(Gtk.Label(label=title, xalign=0, wrap=True))
            button.set_child(content)
            button.connect('clicked', self.command, key)
            sidebar.append(button)
            self.buttons[key] = button
        self.back = self.buttons['back']
        self.back.add_css_class('home-back')
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_end=16)
        self.scroll = Gtk.ScrolledWindow(hexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroll.set_child(self.rows)
        self.page.append(self.scroll)
        self.projects = {}
        self.close_buttons = {}
        self.recent = {}
        app.home_button.connect('toggled', self.toggle)
        for key in ('new', 'open', 'save', 'save-as', 'recent', 'undo', 'redo', 'export', 'close'):
            app.lookup_action(key).connect('activate', lambda *_: self.hide())
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.key_pressed)
        app.win.add_controller(keys)
        app.win.connect('unmap', lambda *_: self.finish_motion())

    def key_pressed(self, controller, key, code, state):
        if self.page.get_visible() and key == Gdk.KEY_Escape:
            self.app.home_button.set_active(False)
            return True
        return False

    def hide(self):
        # File commands and modal dialogs need their workspace immediately.
        self.app.home_button.set_active(False)
        self.finish_motion()

    def finish_motion(self):
        if self.tick:
            self.page.remove_tick_callback(self.tick)
            self.tick = 0
        self.page.remove_css_class('home-in')
        self.page.remove_css_class('home-out')
        self.page.set_opacity(1)
        self.page.set_can_target(True)
        if not self.app.home_button.get_active():
            self.page.set_visible(False)
            self.workspace.set_sensitive(True)

    def animate(self, opening):
        settings = self.app.win.get_settings()
        if not settings.get_property('gtk-enable-animations') or not self.page.get_mapped():
            self.finish_motion()
            return
        self.page.add_css_class('home-in' if opening else 'home-out')
        self.page.set_can_target(opening)
        self.page.set_opacity(0 if opening else 1)
        start = None
        duration = 483 + 55*min(len(self.projects) + len(self.recent) - 1, 4) if opening else 345

        def frame(widget, clock):
            nonlocal start
            if start is None:
                start = clock.get_frame_time()
            elapsed = (clock.get_frame_time() - start) / 1000
            if elapsed >= duration or not settings.get_property('gtk-enable-animations'):
                self.tick = 0
                self.finish_motion()
                return False
            t = elapsed / 145 if opening else (345 - elapsed) / 165
            t = max(0., min(1., t))
            widget.set_opacity(t*t*(3-2*t))
            return True

        self.tick = self.page.add_tick_callback(frame)

    def toggle(self, button):
        app = self.app
        if button.get_active():
            self.finish_motion()
            if app.busy or app.project_dialog:
                self.hide()
                return
            app.workspace_plane.finish()
            app.canvas.set_motion_playing(False)
            app.project_changed()
            self.refresh()
            self.scroll.get_vadjustment().set_value(0)
            self.workspace.set_sensitive(False)
            self.page.set_visible(True)
            self.back.grab_focus()
            self.animate(True)
        else:
            button.grab_focus()
            # A second click during the cascade cancels it instead of flashing
            # the yet-unrevealed rows at the start of the reverse sequence.
            if self.tick:
                self.finish_motion()
            else:
                self.animate(False)
        app.workspace_plane.queue_draw()

    def command(self, button, key):
        if key == 'back':
            self.app.home_button.set_active(False)
            return
        if key != 'settings':
            self.hide()
        self.app.activate_action(key, None)

    def open_recent(self, button, path):
        self.hide()
        self.app.open_project_path(path)

    def select_project(self, button, key):
        if self.projects.get(key) is button and self.app.activate_tab(key):
            self.app.home_button.set_active(False)

    def close_project(self, button, key):
        if self.close_buttons.get(key) is button:
            self.app.close_tab(key)

    def project_row(self, tab):
        app = self.app
        document = tab.document
        key, path = document.identity, document.path
        current = tab is app.tabs.active
        snapshot = document.current
        stages = snapshot.get('stages')
        # A chain's compatibility family always describes stage one, which
        # need not be the stage the user was editing when they left it.
        index = app.stage_ui.active if current else tab.view.get('stage', 0)
        family = stages[index]['family'] if stages else snapshot['family']
        language = app.language.language
        name = tab.title(translate('Untitled', language))
        model = translate(app.families[family], language)
        detail = str(path.parent) if path else model
        description = [str(path) if path else name, model]
        if stages:
            stage = translate('Stage {arg0} of {arg1}', language).format(arg0=index+1, arg1=len(stages))
            detail += ' · ' + stage
            description.append(stage)
        active = translate('Active', language)
        if current:
            description.append(active)
        dirty = document.dirty
        status = translate('To save' if dirty else 'Saved' if path else 'Never saved', language)
        description.append(status)
        title = ' · '.join(description)
        row = Gtk.Box(css_classes=['home-row', 'home-active' if current else 'home-compact'])
        # All generated strings are localized above. Never translate a path.
        row._ratiolab_no_translate = True
        button = Gtk.Button(css_classes=['flat'], hexpand=True, tooltip_text=title)
        button.update_property([Gtk.AccessibleProperty.LABEL], [title])
        button.connect('clicked', self.select_project, key)
        self.projects[key] = button
        content = Gtk.Box(spacing=22 if current else 14)
        button.set_child(content)
        try:
            # GtkPicture requests the source PNG's natural 480 × 320 size.
            # Bound the slot as on the close card, independent of title length.
            thumb = Gtk.Image(paintable=catalog_image(app, family), pixel_size=106 if current else 34,
                              width_request=158 if current else 52, css_classes=['home-model'])
        except (GLib.Error, OSError):
            thumb = _icon('report', button)
        slot = Gtk.Box(valign=Gtk.Align.CENTER, css_classes=['home-thumb'])
        slot.append(thumb)
        content.append(slot)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4 if current else 1,
                         hexpand=True, valign=Gtk.Align.CENTER)
        if current:
            labels.append(Gtk.Label(label='✓ ' + active, xalign=0, css_classes=['home-active-label']))
        labels.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                css_classes=['home-current'] if current else []))
        for line in ([detail, model] if current and path else [detail]):
            labels.append(Gtk.Label(label=line, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                    css_classes=['muted', 'home-detail']))
        content.append(labels)
        content.append(Gtk.Label(label=('●  ' if dirty else '') + status,
                                 css_classes=['home-detail', 'home-draft' if dirty else 'muted']))
        row.append(button)
        close = Gtk.Button(css_classes=['flat'], valign=Gtk.Align.CENTER)
        close.set_child(_icon('close', close))
        caption = translate('Close project', language) + ' · ' + title
        close.set_tooltip_text(caption)
        close.update_property([Gtk.AccessibleProperty.LABEL], [caption])
        close.connect('clicked', self.close_project, key)
        self.close_buttons[key] = close
        row.append(close)
        self.rows.append(row)

    def recent_row(self, path):
        button = Gtk.Button(css_classes=['flat'], hexpand=True)
        button._ratiolab_no_translate = True
        content = Gtk.Box(spacing=14)
        button.set_child(content)
        preview = read_preview(path)
        texture = None
        if preview:
            try:
                texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(preview))
            except GLib.Error:
                pass  # The preview is optional; the project may still be valid.
        if texture:
            icon = Gtk.Image(paintable=texture, pixel_size=34, width_request=52)
        else:
            icon = _icon('report', button)
            icon.set_margin_start(18)
            icon.set_margin_end(18)
        icon.add_css_class('home-thumb')
        content.append(icon)
        button.connect('clicked', self.open_recent, path)
        self.recent[path] = button
        content.append(Gtk.Label(label=path.name, xalign=0, hexpand=True,
                                 ellipsize=Pango.EllipsizeMode.MIDDLE))
        button.set_tooltip_text(str(path))
        content.append(Gtk.Label(label=str(path.parent), xalign=1, max_width_chars=42,
                                 ellipsize=Pango.EllipsizeMode.MIDDLE, css_classes=['muted']))
        row = Gtk.Box(css_classes=['home-row'])
        row.append(button)
        self.rows.append(row)

    def refresh(self):
        app = self.app
        self.buttons['export'].set_sensitive(app.export_menu.get_sensitive())
        self.buttons['save'].set_sensitive(app.file_command_buttons['save'].get_sensitive())
        while child := self.rows.get_first_child():
            self.rows.remove(child)
        self.projects.clear()
        self.close_buttons.clear()
        self.recent.clear()
        heading = Gtk.Box(spacing=10, css_classes=['home-heading'])
        heading.append(Gtk.Label(label='Open projects'))
        heading.append(Gtk.Label(label=str(len(app.tabs.by_id)), css_classes=['muted']))
        self.rows.append(heading)
        self.project_row(app.tabs.active)
        for tab in app.tabs.by_id.values():
            if tab is not app.tabs.active:
                self.project_row(tab)
        self.rows.append(Gtk.Label(label='Recent projects', xalign=0, margin_top=16,
                                   css_classes=['action-title']))
        for path in map(Path, app.project_store.recent()):
            try:
                opened = app.tabs.owner(path)
            except (OSError, RuntimeError):
                opened = None
            if opened is None:
                self.recent_row(path)
        if not self.recent:
            self.rows.append(Gtk.Label(label='No recent projects', xalign=0, css_classes=['muted']))
        # Section captions follow the first row in their group. Bound the
        # stagger so a long recent list never delays navigation.
        index = 0
        last = len(self.projects) + len(self.recent) - 1
        for child in self.rows:
            if child.has_css_class('home-heading'):
                continue
            child.add_css_class(f'home-rise-{min(index, 4)}')
            child.add_css_class(f'home-fall-{min(max(last-index, 0), 3)}')
            if child.has_css_class('home-row'):
                index += 1
