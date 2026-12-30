# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Verify a one-field correction against the current draft before applying it."""
from concurrent.futures import CancelledError
from copy import deepcopy

from gi.repository import GLib, Gtk, Pango

from field_correction import boundary
from geometry import INTEGER
from geometry_refresh import LatestOnly
from gui_workflow import _set_explicit_numeric_text, numeric_value
from parameter_errors import ParameterError, compact
from precise_numbers import attach


def limit_button(app, key):
    from workspace_ui import workspace_glyph
    button = Gtk.Button(visible=False, halign=Gtk.Align.START, css_classes=['field-limit-action'])
    content = Gtk.Box(spacing=6)
    icon = workspace_glyph('check', button)
    icon.set_valign(Gtk.Align.CENTER)
    content.append(icon)
    caption = Gtk.Label(label='Fix', wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, xalign=0)
    caption.set_mnemonic_widget(button)
    content.append(caption)
    button.set_child(content)
    button.connect('clicked', lambda clicked: app.field_correction.apply(key, clicked))
    return button


class Controller:
    def __init__(self, app):
        self.app = app
        self.key = self.request = None
        self.offers = {}
        self.worker = LatestOnly(self.prepare, GLib.idle_add, self.completed)
        app.win.connect('unrealize', lambda *_: self.worker.close())

    def widget(self, key):
        return self.app.motion_speed_text if key == 'input_rpm' else self.app.inputs.get(key)

    def current(self, key):
        widget = self.widget(key)
        if widget is not None and widget.get_sensitive() and hasattr(self.app, 'document'):
            return self.app.document.token, self.app.family, key, widget, widget.get_text()
        return None

    def edited(self, key):
        if key in self.offers and self.current(key) == self.offers[key][0]:
            return  # GTK can repeat the same edit when focus moves to Fix.
        self.worker.invalidate()
        self.key, self.request = key, None
        for _, button, _ in self.offers.values():
            button.set_visible(False)
            button.set_sensitive(True)
        self.offers.clear()
        self.app.motion_limit_feedback.set_visible(False)

    def feedback(self, key):
        return self.app.motion_limit_feedback if key == 'input_rpm' else self.app.field_feedback[key]

    def offer(self, error):
        if not isinstance(error, ValueError):
            return
        fields = getattr(error, 'fields', ())
        keys = dict.fromkeys(getattr(error, 'limits', {}))
        if self.key and (not fields or self.key in fields):
            keys[self.key] = None
        if not keys:
            keys = dict.fromkeys(fields)
        for key in keys:
            stamp = self.current(key)
            button = self.app.field_buttons.get(key)
            if stamp is None or button is None:
                continue
            try:
                value = numeric_value(stamp[3])
            except ValueError:
                continue
            message = compact(error, key)
            if key == 'input_rpm':
                low, high = self.app.motion_rate_limits
                if not low <= value <= high:
                    limits = {key: dict(lower=low, upper=high, violation='lower' if value < low else 'upper')}
                    message = compact(ParameterError('number.bounds', (key,), '', limits=limits), key)
            if not message:
                continue
            self.offers[key] = stamp, button, message
            feedback = self.feedback(key)
            if self.request == stamp:
                self.show_status(key, 'Checking compatible values…')
            else:
                feedback.set_text(message)
            feedback.set_visible(True)
            button.set_tooltip_text('Find a compatible value for this field.')
            button.set_sensitive(self.request is None)
            button.set_visible(True)

    def show_status(self, key, status):
        self.feedback(key).set_text(self.offers[key][2] + '\n' + status)

    def apply(self, key, button):
        a = self.app
        offer = self.offers.get(key)
        stamp = self.current(key)
        if not offer or offer[1] is not button or not stamp or self.request or a.busy:
            return
        if stamp != offer[0]:
            # Recovery can record the final document revision after showing its
            # validation. Recheck the same widget and raw text in that revision.
            if stamp[1:] != offer[0][1:]:
                return
            self.edited(None)
            a.refresh()
            if self.offers.get(key, ())[:2] != (stamp, button):
                return
        try:
            for other, widget in a.inputs.items():
                if other != key and widget.get_sensitive():
                    number = numeric_value(widget)
                    adjustment = widget.get_adjustment()
                    if not adjustment.get_lower() <= number <= adjustment.get_upper():
                        raise ValueError
            rate = numeric_value(a.motion_speed_text)
            low, high = a.motion_rate_limits
            if key != 'input_rpm' and not low <= rate <= high:
                raise ValueError
        except ValueError:
            self.show_status(key, 'Check the other invalid fields first.')
            return
        values = deepcopy(a.collect_fields())
        attach(values, 'input_rpm', rate)
        if key != 'input_rpm':
            adjustment = stamp[3].get_adjustment()
            low, high = adjustment.get_lower(), adjustment.get_upper()
        design = a.canvas.design
        args = dict(family=a.family, values=values, key=key, raw=stamp[4], bounds=(low, high),
                    integer=key in INTEGER, previous=design.values.get(key) if design and design.family == a.family else None,
                    quality=dict(a.quality))
        self.request = stamp
        self.show_status(key, 'Checking compatible values…')
        for _, action, _ in self.offers.values():
            action.set_sensitive(False)
        self.worker.submit((stamp, args))

    @staticmethod
    def prepare(request, current):
        def check():
            if not current():
                raise CancelledError
        return boundary(**request[1], check=check)

    def completed(self, request, value, error):
        a = self.app
        stamp, _ = request
        key, widget = stamp[2:4]
        if self.request != stamp:
            return
        self.request = None
        if self.current(key) != stamp or key not in self.offers:
            self.edited(None)
            return
        for _, button, _ in self.offers.values():
            button.set_sensitive(True)
        if a.busy:
            self.feedback(key).set_text(self.offers[key][2])
            return
        if error or value is None:
            self.show_status(key, 'Calculation failed.' if error else 'No compatible value found for this field.')
            return
        self.edited(None)
        a.document.barrier()
        _set_explicit_numeric_text(widget, value)
        if key == 'input_rpm':
            a.motion_rate_editing = True
            a.commit_motion_rate()
        else:
            a.changed(widget)
        a.document.barrier()
        widget.grab_focus()
