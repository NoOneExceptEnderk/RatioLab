# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""One modal project card, with a stationary action row across decisions."""
from gi.repository import Gdk, GLib, Gtk, Pango

from model_catalog_ui import catalog_image
from ui_language import translate


class CloseCard(Gtk.Dialog):
    def __init__(self, app, context, count):
        super().__init__(application=app, transient_for=app.win, modal=True,
                         destroy_with_parent=True, decorated=False, resizable=False,
                         use_header_bar=False, default_width=500,
                         css_classes=['reducers', 'close-card'])
        self._ratiolab_no_translate = True
        self.language = app.language.language
        self.context = self.text(context)
        self.count = count
        self.workspace = app.win.get_child()
        self.opacity = self.workspace.get_opacity()
        self.answer = None
        self.entry_tick = 0
        self.exit_source = 0
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=['close-panel'])
        self.get_content_area().append(self.panel)
        heading = Gtk.Box(spacing=8, css_classes=['close-header'])
        heading.append(Gtk.Label(label='●', css_classes=['close-dot']))
        self.progress = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=['muted'])
        heading.append(self.progress)
        close = Gtk.Button(label='×', tooltip_text=self.text('Close dialog'), css_classes=['flat'])
        close.update_property([Gtk.AccessibleProperty.LABEL], [self.text('Close dialog')])
        close.connect('clicked', self.choose, Gtk.ResponseType.CANCEL)
        heading.append(close)
        handle = Gtk.WindowHandle(child=heading)
        self.panel.append(handle)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, css_classes=['close-body'])
        self.panel.append(body)
        body.append(Gtk.Label(label=self.text('Save changes?'), xalign=0, wrap=True,
                              css_classes=['close-question']))
        self.cards = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               css_classes=['close-file'])
        body.append(self.cards)
        hint = ('If you cancel, all projects stay open.' if count > 1 else
                'If you discard, unsaved changes will be lost.')
        body.append(Gtk.Label(label=self.text(hint), xalign=0, wrap=True,
                              wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=52,
                              css_classes=['close-hint']))
        actions = Gtk.Box(spacing=8, css_classes=['close-actions'])
        self.panel.append(actions)
        self.cancel = Gtk.Button(label=self.text('Cancel'), css_classes=['flat'])
        self.discard = Gtk.Button(label=self.text('Discard'), css_classes=['discard'])
        save = Gtk.Button(label=self.text('Save'), css_classes=['primary'])
        for button, code in ((self.cancel, Gtk.ResponseType.CANCEL),
                             (self.discard, Gtk.ResponseType.REJECT),
                             (save, Gtk.ResponseType.ACCEPT)):
            button.connect('clicked', self.choose, code)
            actions.append(button)
            if button is self.cancel:
                actions.append(Gtk.Box(hexpand=True))
        self.set_default_widget(self.cancel)
        self.connect('response', self.respond)
        self.connect('close-request', self.cancel_request)
        self.connect('unrealize', self.stop)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', lambda _, key, *_args: key == Gdk.KEY_Escape and self.cancel_request())
        self.add_controller(keys)

    def text(self, message):
        return translate(message, self.language)

    def animated(self):
        return self.get_settings().get_property('gtk-enable-animations')

    def ask(self, app, position, answer):
        self.answer = answer
        self.last = position == self.count
        path = app.document.path
        name = app.tabs.active.title(self.text('Untitled'))
        folder = str(path.parent) if path else self.text('Never saved')
        self.set_title(f'{self.text("Save changes?")} — {path or name}')
        caption = self.context
        if self.count > 1:
            caption += ' · ' + self.text('{arg0} of {arg1}').format(arg0=position, arg1=self.count)
        self.progress.set_text(caption)
        row = Gtk.Box(spacing=14, height_request=55)
        if getattr(app, 'canvas', None) is not None:
            try:
                # GtkImage reserves a square. Keep the 3:2 artwork inside a fixed
                # 82 × 55 slot so a shorter filename never moves the action row.
                picture = Gtk.Image(paintable=catalog_image(app, app.family), pixel_size=55,
                                    width_request=82, css_classes=['close-thumb'])
            except (GLib.Error, OSError):
                picture = Gtk.Image(icon_name='text-x-generic-symbolic', width_request=82)
            row.append(picture)
        labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        row.append(labels)
        for value, style in ((name, 'close-name'), (folder, 'muted')):
            labels.append(Gtk.Label(label=value, xalign=0, hexpand=True, max_width_chars=32,
                                    ellipsize=Pango.EllipsizeMode.MIDDLE, tooltip_text=value,
                                    css_classes=[style]))
        # Retain only the incoming and outgoing children for the crossfade.
        old = self.cards.get_first_child()
        if old is not None and old != self.cards.get_visible_child():
            self.cards.remove(old)
        self.cards.set_transition_duration(160 if self.animated() else 0)
        self.cards.add_child(row)
        self.cards.set_visible_child(row)
        app.project_dialog = self
        if not self.get_visible():
            self.workspace.set_opacity(self.opacity * .45)
            if self.animated():
                # First layout and the incoming model may take longer than the
                # entrance itself. Start on the mapped dialog's own frame clock.
                self.panel.set_opacity(0)
                self.entry_tick = self.panel.add_tick_callback(self.enter)
            self.present()
        self.cancel.grab_focus()

    def enter(self, panel, clock):
        self.entry_tick = 0
        panel.set_opacity(1)
        if self.animated() and not self.exit_source:
            panel.add_css_class('focus-in')
        return False

    def cancel_request(self, *_):
        self.choose(None, Gtk.ResponseType.CANCEL)
        return True

    def choose(self, button, code):
        if self.exit_source or not self.answer:
            return
        if code != Gtk.ResponseType.CANCEL and self.cards.get_transition_running():
            return
        if (self.last or code == Gtk.ResponseType.CANCEL) and self.animated() and self.get_mapped():
            self.panel.remove_css_class('focus-in')
            self.panel.add_css_class('focus-out')
            def finish():
                self.exit_source = 0
                self.response(code)
                return False
            self.exit_source = GLib.timeout_add(165, finish)
        else:
            self.response(code)

    def respond(self, _, code):
        app = self.get_application()
        if app and app.project_dialog is self and self.answer and not self.exit_source:
            answer, self.answer = self.answer, None
            app.project_dialog = None
            answer(code)

    def stop(self, *_):
        self.workspace.set_opacity(self.opacity)
        if self.entry_tick:
            self.panel.remove_tick_callback(self.entry_tick)
            self.entry_tick = 0
        if self.exit_source:
            GLib.source_remove(self.exit_source)
            self.exit_source = 0
        self.answer = None
