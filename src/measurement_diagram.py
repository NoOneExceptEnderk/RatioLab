# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Cairo contact sketch from a generated transverse contour and a kernel reading."""
from math import acos, atan2, cos, hypot, pi, sin, sqrt, tau

import cairo
from ui_language import translate


GOLD = (1, .81, .49)
MINT = (.44, .88, .82)
WHITE = (.86, .92, .95)
DARK = (.045, .10, .13)


def _line(cr, points, color, width=1.3, dash=()):
    cr.move_to(*points[0])
    for point in points[1:]:
        cr.line_to(*point)
    cr.set_line_width(width)
    cr.set_source_rgb(*color)
    cr.set_dash(dash)
    cr.stroke()
    cr.set_dash(())


def _disc(cr, x, y, radius, fill, border=None, width=1):
    cr.new_sub_path()
    cr.arc(x, y, radius, 0, tau)
    if isinstance(fill, cairo.Pattern):
        cr.set_source(fill)
    else:
        cr.set_source_rgb(*fill)
    cr.fill_preserve()
    if border:
        cr.set_source_rgb(*border)
        cr.set_line_width(width)
        cr.stroke()
    else:
        cr.new_path()


def _text(cr, x, y, caption, size=17, color=WHITE, max_width=222):
    cr.set_font_size(size)
    bounds = cr.text_extents(caption)
    if bounds.width > max_width:
        cr.set_font_size(size * max_width / bounds.width)
        bounds = cr.text_extents(caption)
    cr.move_to(x - bounds.width / 2 - bounds.x_bearing, y)
    cr.set_source_rgb(*color)
    cr.show_text(caption)
    cr.new_path()


def _caption(cr, y, message, language, size):
    """Shape the two translated labels only; keep dimensions in drawing units."""
    import gi
    gi.require_version('Pango', '1.0')
    gi.require_version('PangoCairo', '1.0')
    from gi.repository import Pango, PangoCairo

    layout = PangoCairo.create_layout(cr)
    layout.get_context().set_language(Pango.Language.from_string(language))
    # As in the inspection sheet, shape Tamil vowel signs with their bases.
    font = Pango.FontDescription.from_string('Noto Sans Tamil, Sans' if language == 'ta' else 'Sans')
    font.set_absolute_size(size * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_text(translate(message, language), -1)
    layout.set_width(222 * Pango.SCALE)
    layout.set_alignment(Pango.Alignment.CENTER)
    # The lens ends at y=238 and the jaws start at y=305. Allow a second
    # line for longer captions, scaling both axes together if needed.
    ink = layout.get_pixel_extents()[0]
    fit = min(1, 222 / max(1, ink.width), 54 / max(1, ink.height))
    cr.save()
    cr.translate(568, y)
    cr.scale(fit, fit)
    cr.move_to(-ink.x - ink.width/2, -ink.y - ink.height/2)
    cr.set_source_rgb(*WHITE)
    PangoCairo.show_layout(cr, layout)
    cr.restore()
    cr.new_path()


def _gold(x, y, radius, sphere=False):
    if sphere:
        fill = cairo.RadialGradient(x-.35*radius, y-.5*radius, 0, x, y, radius)
        stops = [(0, (1, .98, .86)), (.5, GOLD), (.92, (.7, .42, .14)), (1, GOLD)]
    else:
        fill = cairo.LinearGradient(x, y-radius, x, y+radius)
        stops = [(0, GOLD), (.23, (1, .96, .8)), (.87, (.69, .39, .13)), (1, GOLD)]
    for t, color in stops:
        fill.add_color_stop_rgb(t, *color)
    return fill


def _tip_direction(profile, n, internal):
    # Average the phases of all sampled tip vertices, modulo one tooth pitch.
    # A single extreme vertex can be on either side of the tip centre.
    radii = [hypot(x, y) for x, y in profile]
    extreme = (min if internal else max)(radii)
    phases = [n * atan2(y, x) for (x, y), r in zip(profile, radii)
              if abs(r - extreme) < extreme * 1e-6]
    return atan2(sum(map(sin, phases)), sum(map(cos, phases))) / n


class ContactDiagram:
    """Cache the oriented contour once; both views use the very same path."""

    def __init__(self, part, geometry, reading, method):
        self.method = method
        self.k = reading.get('k')
        self.n = geometry['teeth']
        self.pitch = tau / self.n
        value = reading['span_mm' if self.k else 'dimension_mm']
        self.x, self.y = 222, 251
        self.scale = 171 / max(geometry['tip_radius_mm'], geometry['root_radius_mm'], value * .47)
        self.half = value * self.scale / 2
        self.root = geometry['root_radius_mm'] * self.scale
        self.reference = geometry['reference_radius_mm'] * self.scale
        self.radius = reading['contact_radius_mm'] * self.scale
        inside = geometry['internal']
        profile = part.holes[0] if inside else part.outer
        if self.k:
            angle = -pi/2 + (self.pitch/2 if self.k % 2 == 0 else 0)
            self.offset = self.half
            self.height = -sqrt(max(0, self.radius**2 - self.half**2))
            self.zoom = max(2, self.n * .076)
        else:
            # With odd tooth counts the gauges sit on a chord, off the axis.
            centre = reading['centre_circle_diameter_mm'] * self.scale / 2
            self.offset = reading['gauge_centre_separation_mm'] * self.scale / 2
            self.height = sqrt(max(0, centre**2 - self.offset**2))
            self.gauge = reading['gauge_diameter_mm'] * self.scale / 2
            cosine = (self.radius**2 + centre**2 - self.gauge**2) / (2 * self.radius * centre)
            self.contact_angle = acos(max(-1, min(1, cosine)))
            angle = atan2(self.height, self.offset) + self.pitch/2
            self.zoom = min(28, max(1.7, 63 / self.gauge))
        angle -= _tip_direction(profile, self.n, inside)
        a, b = self.scale * cos(angle), self.scale * sin(angle)
        cr = cairo.Context(cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, None))
        for loop in [profile] + ([] if inside else list(part.holes)):
            cr.new_sub_path()
            for u, v in loop:
                cr.line_to(self.x + a*u - b*v, self.y + b*u + a*v)
            cr.close_path()
        if inside:
            # A schematic rim keeps the contact readable for large ring gears.
            cr.new_sub_path()
            cr.arc(self.x, self.y, 179, 0, tau)
        self.path = cr.copy_path()

    def _profile(self, cr, *, lens=False):
        # Zoom the contours, keeping the contact marks and outlines thin
        # enough to distinguish the two flanks even on large ring gears.
        pen = 1/self.zoom if lens else 1
        cr.new_path()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.append_path(self.path)
        fill = cairo.LinearGradient(75, 80, 310, 420)
        fill.add_color_stop_rgb(0, .13, .43, .42)
        fill.add_color_stop_rgb(1, .065, .19, .22)
        cr.set_source(fill)
        cr.fill_preserve()
        cr.set_source_rgb(*MINT)
        cr.set_line_width(1.8*pen if lens else min(1.65, 60 / self.n))
        cr.stroke()
        dot = 5*pen if lens else 1.4 if self.n > 80 else 2.45 if self.n > 40 else 3.1
        for side in (-1, 1):
            u, v = self.x + side*self.offset, self.y + self.height
            if self.k:
                jaw = side * max(2, min(11, self.pitch*self.radius*.26))
                tip = v + min(9, self.scale)
                cr.move_to(u, tip)
                cr.line_to(u, 63)
                cr.rel_line_to(jaw * 1.35, 0)
                cr.rel_line_to(0, 15)
                cr.line_to(u + jaw, tip)
                cr.close_path()
                fill = cairo.LinearGradient(u, 0, u+jaw, 0)
                for t, color in [(0, GOLD), (.47, (1, .95, .73)), (1, (.72, .46, .2))]:
                    fill.add_color_stop_rgb(t, *color)
                cr.set_source(fill)
                cr.fill_preserve()
                cr.set_line_width(pen)
                cr.set_source_rgb(*GOLD)
                cr.stroke()
                _disc(cr, u, v, dot, (1, .96, .79), (.34, .22, .09), pen)
            else:
                _disc(cr, u, v, self.gauge, _gold(u, v, self.gauge, self.method == 'ball'), GOLD, pen)
                mid = atan2(self.height, side*self.offset)
                for sign in (-1, 1):
                    angle = mid + sign*self.contact_angle
                    _disc(cr, self.x + self.radius*cos(angle), self.y + self.radius*sin(angle),
                          dot, (1, .96, .79), (.34, .22, .09), pen)

    def draw(self, cr, width, height, language):
        cr.save()
        cr.set_source_rgb(*DARK)
        cr.paint()
        cr.set_source_rgb(.075, .14, .17)
        cr.set_line_width(.6)
        for x in range(0, width, 26):
            cr.move_to(x, 0)
            cr.line_to(x, height)
        for y in range(0, height, 26):
            cr.move_to(0, y)
            cr.line_to(width, y)
        cr.stroke()
        scale = min(width/685, height/452)
        cr.translate((width - scale*685)/2, (height - scale*452)/2)
        cr.scale(scale, scale)
        self._profile(cr)
        x, y = self.x, self.y
        ax = (.52, .77, .77)
        cr.arc(x, y, self.reference, 0, tau)
        _line(cr, [(x-205, y), (x+205, y)], ax, .85, [9, 3, 2, 3])
        _line(cr, [(x, y-185), (x, y+185)], ax, .85, [9, 3, 2, 3])
        for i in range(self.k or 0):
            a = (i - (self.k-1)/2) * self.pitch - pi/2
            u, v = x + (self.root-13)*cos(a), y + (self.root-13)*sin(a)
            r = min(11, self.pitch * self.root * .38)
            _disc(cr, u, v, r, DARK, GOLD)
            if r >= 5:
                _text(cr, u, v + r*.39, str(i+1), min(13, r*1.15))
        _line(cr, [(x-self.half, 45), (x+self.half, 45)], GOLD)
        for side in (-1, 1):
            u = x + side*self.half
            _line(cr, [(u, 62 if self.k else y+self.height), (u, 38)], GOLD)
            head = side * (-11 if self.half > 22 else 11)
            cr.move_to(u, 45)
            cr.rel_line_to(head, -3.2)
            cr.rel_line_to(0, 6.4)
            cr.fill()
        _text(cr, x, 32, f'W{self.k}' if self.k else 'M', max(24, min(36, 13/scale)), GOLD)
        # Contact lens and an independent axial sketch of the instrument.
        u, v = x + self.offset, y + self.height
        r = 16 if self.k else 22
        cr.new_sub_path()
        cr.arc(u, v, r, 0, tau)
        cr.set_source_rgb(*WHITE)
        cr.set_dash([4, 3])
        cr.stroke()
        _line(cr, [(u+r, v), (435, v), (482, 109 if self.k else 181)], WHITE)
        _disc(cr, 568, 145, 92, DARK, WHITE, 2)
        cr.save()
        cr.arc(568, 145, 91, 0, tau)
        cr.clip()
        cr.translate(568, 145)
        cr.scale(self.zoom, self.zoom)
        cr.translate(-u, -v)
        self._profile(cr, lens=True)
        cr.restore()
        caption_size = max(17, min(30, 12/scale))
        _caption(cr, 270, 'Contact detail', language, caption_size)
        if self.k:
            for u in (503, 618):
                cr.rectangle(u, 305, 15, 68)
            cr.set_source(_gold(568, 339, 34))
            cr.fill()
            _line(cr, [(518, 347), (618, 347)], GOLD, 1, [4, 4])
            _text(cr, 568, 338, f'k = {self.k}', 22, MINT)
            caption = 'Teeth spanned'
        else:
            _line(cr, [(492, 370), (643, 370)], MINT, 3)
            if self.method == 'roller':
                cr.rectangle(518, 308, 102, 62)
                cr.set_source(_gold(568, 339, 31))
                cr.fill()
                cr.save()
                cr.translate(518, 339)
                cr.scale(.35, 1)
                _disc(cr, 0, 0, 31, (.76, .52, .26), GOLD)
                cr.restore()
                _line(cr, [(518, 370), (620, 370)], (1, .96, .79), 5)
                caption = 'Line contact'
            else:
                _disc(cr, 568, 337, 33, _gold(568, 337, 33, True), GOLD)
                _disc(cr, 568, 370, 4, WHITE, GOLD)
                caption = 'Point contact'
        _caption(cr, 410, caption, language, caption_size)
        cr.restore()
