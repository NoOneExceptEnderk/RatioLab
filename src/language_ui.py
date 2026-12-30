# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Localize rendered GTK labels without replacing canonical dropdown models."""
from gi.repository import Gtk, GLib, Pango
import app_paths
from ui_language import catalog, translate


def accessible_label(app, widget, *messages, suffix=''):
    """Bind canonical messages only. A product name in the suffix stays literal."""
    # The workspace and CAD menu are built before the language controller.
    code = getattr(app, 'workspace_preferences', {}).get('language', 'en')
    _render_accessible_label(widget, code, messages, suffix)


def _render_accessible_label(widget, code, messages, suffix):
    # Keep only strings on the control, even when GTK unparents and reuses it.
    previous = getattr(widget, '_ratiolab_accessible_label', None)
    value = ' '.join(translate(message, code) for message in messages)
    if suffix:
        value += ' ' + suffix
    if not previous or previous[3] != value:
        widget.update_property([Gtk.AccessibleProperty.LABEL], [value])
    widget._ratiolab_accessible_label = (code, messages, suffix, value)


class Controller:
    def __init__(self, app):
        self.app = app
        self.language = app.workspace_preferences['language']
        self.bindings = {}
        self.handlers = {}
        self.pending_buffers = {}
        self.writing = False
        self.choices = {}
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        for setter in (body.set_margin_start, body.set_margin_end, body.set_margin_top, body.set_margin_bottom):
            setter(8)
        group = None
        for code, name in catalog()['languages'].items():
            choice = Gtk.CheckButton(label=name)
            choice._ratiolab_no_translate = True
            if group is not None:
                choice.set_group(group)
            else:
                group = choice
            choice.set_active(code == self.language)
            choice.connect('toggled', lambda widget, code=code: self.change(code) if widget.get_active() else None)
            self.choices[code] = choice
            body.append(choice)
        self.error = Gtk.Label(label='Changed for this session. Could not save preference.',
                               visible=False, wrap=True, max_width_chars=30, css_classes=['error'])
        body.append(self.error)
        app.language_popover.set_child(body)
        self.refresh()
        # Newly generated parameter rows and dropdown popup labels join the same
        # presentation bindings. No geometry refresh or selection signals involved.
        self.timer = GLib.timeout_add(150, self.refresh)
        app.win.connect('unrealize', self.stop)

    def stop(self, *_):
        for source in self.pending_buffers.values():
            if GLib.MainContext.default().find_source_by_id(source):
                GLib.source_remove(source)
        self.pending_buffers.clear()
        if self.timer:
            if GLib.MainContext.default().find_source_by_id(self.timer):
                GLib.source_remove(self.timer)
            self.timer = None
        for widget, handlers in self.handlers.items():
            for handler in handlers:
                widget.disconnect(handler)
        self.handlers.clear()
        self.bindings.clear()

    def change(self, code):
        if code not in catalog()['languages']:
            raise ValueError('Unsupported interface language')
        changed = code != self.language
        self.language = code
        self.app.workspace_preferences['language'] = code
        for key, choice in self.choices.items():
            if choice.get_active() != (key == code):
                choice.set_active(key == code)
        self.refresh(include_collapsed=changed)
        if changed:
            self.app.navigation_cube.refresh_language(code)
            self.app.gear_measurement.refresh_language(code)
            for attr, controller in (('reader_window', 'reader'), ('bom_window', 'bom')):
                window = getattr(self.app, attr, None)
                if window is not None:
                    getattr(window, controller).refresh_language()
        if getattr(self.app, 'project_alive', False):
            self.app.update_project_caption()
        if getattr(self.app, 'home', None) and self.app.home_button.get_active():
            self.app.home.refresh()
        help_controller = getattr(self.app, 'parameter_help', None)
        if help_controller:
            help_controller.refresh_language()
        try:
            app_paths.save_preferences(legacy_root=self.app.BASE, language=code)
            self.error.set_visible(False)
        except OSError:
            self.error.set_visible(True)

    def _changed(self, widget, spec):
        if self.writing or widget not in self.bindings:
            return
        sources = self.bindings.get(widget, {})
        prop = spec.name if spec else 'text'
        value = self._read(widget, prop)
        if prop not in sources or value != sources[prop][1]:
            sources[prop] = (value, value)
        if isinstance(widget, Gtk.TextBuffer):
            # set_text emits changed while GTK still owns an insertion iterator.
            # Coalesce delete/insert notifications and render after it returns.
            if widget not in self.pending_buffers:
                self.pending_buffers[widget] = GLib.idle_add(self._render_buffer, widget, priority=GLib.PRIORITY_DEFAULT)
            return
        self._render(widget, prop)

    def _render_buffer(self, buffer):
        self.pending_buffers.pop(buffer, None)
        if buffer in self.bindings:
            current = self._read(buffer, 'text')
            if current != self.bindings[buffer]['text'][1]:
                self.bindings[buffer]['text'] = (current, current)
            self._render(buffer, 'text')
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _read(widget, prop):
        if isinstance(widget, Gtk.TextBuffer):
            return widget.get_text(widget.get_start_iter(), widget.get_end_iter(), True)
        return widget.get_property(prop)

    def _initial_text(self, widget, prop):
        current = self._read(widget, prop)
        saved = getattr(widget, '_ratiolab_detached_text', {}).pop(prop, None)
        # A detached control may have been repurposed by its owner.
        source = saved[0] if saved and current == saved[1] else current
        if prop == 'label':
            source = getattr(widget, '_ratiolab_source_label', source)
        return source, current

    def _render(self, widget, prop):
        source, previous = self.bindings[widget][prop]
        localize = getattr(widget, '_ratiolab_label_localizer', None) if prop == 'label' else None
        value = localize(self.app, source, self.language) if localize else translate(source, self.language)
        transform = getattr(widget, '_ratiolab_label_transform', None) if prop == 'label' else None
        if transform:
            value = transform(value)
        self.writing = True
        try:
            if self._read(widget, prop) != value:
                if isinstance(widget, Gtk.TextBuffer):
                    widget.set_text(value)
                elif (prop == 'label' and isinstance(widget, Gtk.Label)
                      and isinstance(check := widget.get_parent(), Gtk.CheckButton)
                      and check.get_child() is None and check.get_label() is not None
                      and not hasattr(check, '_ratiolab_accessible_label')):
                    # GTK exposes the check button's own label to AT-SPI. Editing
                    # just its internal label leaves the old accessible name.
                    check.set_label(value)
                else:
                    widget.set_property(prop, value)
            self.bindings[widget][prop] = (source, value)
        finally:
            self.writing = False

    def refresh(self, *, include_collapsed=False):
        app = self.app
        file_menu = getattr(app, 'file_menu_controller', None)
        if file_menu is not None:
            file_menu.refresh_language(self.language)
        if self.language == 'en':
            app.win.remove_css_class('localized-ui')
        else:
            app.win.add_css_class('localized-ui')
        excluded = {getattr(app, name, None) for name in ('project_title', 'document_label', 'output_label')}
        seen = set()
        def walk(widget, skip=False):
            try:
                visit(widget, skip)
            except RuntimeError as error:
                # GTK can retire a transient native popup during label/layout
                # notifications. Discard only that disposed widget, not the
                # recurring discovery source or unrelated exceptions.
                if 'not initialized' not in str(error):
                    raise

        def visit(widget, skip):
            seen.add(widget)
            skip = skip or widget in excluded or getattr(widget, '_ratiolab_no_translate', False)
            # Editable text, user filenames and report contents are never messages.
            editable = isinstance(widget, (Gtk.Entry, Gtk.SearchEntry, Gtk.TextView, Gtk.FileChooserWidget))
            if not skip:
                accessible = getattr(widget, '_ratiolab_accessible_label', None)
                if accessible and accessible[0] != self.language:
                    _render_accessible_label(widget, self.language, accessible[1], accessible[2])
                properties = []
                if isinstance(widget, (Gtk.Entry, Gtk.SearchEntry)):
                    properties.append('placeholder-text')
                if isinstance(widget, Gtk.Window) and widget is not app.win:
                    properties.append('title')
                if isinstance(widget, Gtk.Label):
                    properties.append('label')
                    if widget.has_css_class('field-label'):
                        widget.set_wrap(True)
                        widget.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
                        widget.set_width_chars(1)
                if widget.get_tooltip_text() and not getattr(widget, '_ratiolab_literal_tooltip', False):
                    properties.append('tooltip-text')
                sources = self.bindings.setdefault(widget, {}) if properties else {}
                for prop in properties:
                    if prop not in sources:
                        sources[prop] = self._initial_text(widget, prop)
                        self.handlers.setdefault(widget, []).append(widget.connect('notify::'+prop, self._changed))
                    self._render(widget, prop)
                if isinstance(widget, Gtk.TextView) and getattr(widget, '_ratiolab_localize_report', False) and not widget.get_editable():
                    buffer = widget.get_buffer()
                    seen.add(buffer)
                    if buffer not in self.bindings:
                        self.bindings[buffer] = {'text': self._initial_text(buffer, 'text')}
                        self.handlers[buffer] = [buffer.connect('changed', lambda current: self._changed(current, None))]
                    self._render(buffer, 'text')
            child = widget.get_first_child()
            while child:
                # Read the sibling before updating labels: a notification may
                # unparent/destroy the current popup synchronously.
                following = child.get_next_sibling()
                walk(child, skip or editable)
                child = following
            # Gtk.Expander owns its unparented child. Update it on a language
            # change so reopening shows the right text before the next timer.
            if include_collapsed and isinstance(widget, Gtk.Expander):
                content = widget.get_child()
                if content is not None and content.get_parent() is None:
                    walk(content, skip)
        try:
            for window in app.get_windows():
                walk(window)
        finally:
            # The two local functions capture each other. Break the cycle so
            # this scan's widget references cannot outlive their GTK parents.
            del walk, visit
        for widget in set(self.bindings) - seen:
            for handler in self.handlers.pop(widget, []):
                try:
                    widget.disconnect(handler)
                except RuntimeError as error:
                    if 'not initialized' not in str(error):
                        raise
            # Store only strings on the object GTK may reuse. The controller
            # keeps neither handlers nor a reference to the detached widget.
            sources = self.bindings.pop(widget)
            if any(source != rendered for source, rendered in sources.values()):
                widget._ratiolab_detached_text = sources
        return True
