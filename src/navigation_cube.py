# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Compact interactive orientation cube for the native workspace."""
from math import atan2, cos, hypot, pi, sin
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gtk, Gdk, Pango, PangoCairo
import keyboard_shortcuts
from ui_language import translate
from view_navigation import FACES, cube_patches, hit_cube


# Keep the camera names and shortcuts independent of the visible captions.
FACE_KEYS = {
    'Front': 'Front face', 'Back': 'Back face', 'Right': 'Right face',
    'Left': 'Left face', 'Top': 'Top face', 'Bottom': 'Bottom face',
}


class NavigationCube(Gtk.DrawingArea):
    def __init__(self, canvas, language='en'):
        super().__init__(width_request=116,height_request=116,focusable=True)
        self.set_halign(Gtk.Align.CENTER)
        self.canvas=canvas;self.hover=None;self.distance=0
        self.set_cursor_from_name('grab')
        # Compose the tooltip here so the language controller never translates
        # accelerator names or interprets a user-defined sequence as a message.
        self._ratiolab_no_translate = True
        self.language = None
        self.refresh_language(language)
        self.set_draw_func(self.draw)
        motion=Gtk.EventControllerMotion.new();motion.connect('motion',self.motion);motion.connect('leave',self.leave);self.add_controller(motion)
        drag=Gtk.GestureDrag.new();drag.set_button(1);drag.connect('drag-begin',self.begin);drag.connect('drag-update',self.drag);drag.connect('drag-end',self.end);self.add_controller(drag)
        keys=Gtk.EventControllerKey.new();keys.connect('key-pressed',self.key);self.add_controller(keys)
        canvas.connect('view-changed',lambda *_:self.queue_draw())

    def refresh_language(self, code):
        if self.language == code:
            return
        # Shape six labels once, outside the orbit animation and hover path.
        context = self.create_pango_context()
        context.set_language(Pango.Language.from_string(code))
        font = Pango.FontDescription.from_string('Noto Sans Tamil, Sans' if code == 'ta' else 'Sans')
        font.set_absolute_size(9 * Pango.SCALE)
        self.labels = {}
        self.face_names = {}
        for name, key in FACE_KEYS.items():
            caption = translate(key, code)
            self.face_names[name] = name if code == 'en' or caption == key else caption
            layout = Pango.Layout.new(context)
            layout.set_font_description(font)
            layout.set_text(self.face_names[name].upper(), -1)
            self.labels[name] = layout, layout.get_pixel_extents()[0]
        self.language = code
        self.refresh_shortcuts()
        self.queue_draw()

    def refresh_shortcuts(self):
        keyboard = getattr(self.canvas, 'keyboard_shortcuts', None)
        bindings = keyboard.config['bindings'] if keyboard else keyboard_shortcuts.DEFAULTS
        names = {'view-'+face.lower(): caption for face, caption in self.face_names.items()}
        # The standalone cube handles Home and the six faces, but has no fit key.
        commands = ('view-iso', 'view-fit') if keyboard else ('view-iso',)
        for command in commands:
            names[command] = translate(keyboard_shortcuts.COMMANDS[command], self.language)
        entries = [f'{caption}: {keyboard_shortcuts.label(bindings[command])}'
                   for command, caption in names.items() if bindings[command]]
        lines = [translate('3D orientation cube. Click a face, edge or corner to orient the view. Drag to orbit.',
                           self.language)]
        lines.extend(' · '.join(entries[i:i+3]) for i in range(0, len(entries), 3))
        help_text = '\n'.join(lines)
        self.set_tooltip_text(help_text)
        self.update_property([Gtk.AccessibleProperty.LABEL], [help_text])

    def patches(self):return cube_patches(self.canvas.yaw,self.canvas.tilt,self.get_width(),getattr(self.canvas,'roll',0.))
    def motion(self,controller,x,y):
        self.hover=hit_cube(self.patches(),x,y);self.queue_draw()
    def leave(self,*_):self.hover=None;self.queue_draw()
    def begin(self,gesture,x,y):
        self.canvas.cancel_camera_transition()
        self.grab_focus();self.start=(x,y);self.orbit=(self.canvas.yaw,self.canvas.tilt);self.distance=0
        self.set_cursor_from_name('grabbing')
    def drag(self,gesture,x,y):
        self.distance=max(self.distance,(x*x+y*y)**.5)
        if self.distance<4:return
        speed=.008*getattr(self.canvas,'rotation_speed',1)
        self.canvas.yaw=self.orbit[0]+x*speed;self.canvas.tilt=max(-pi,min(pi,self.orbit[1]+y*speed))
        self.canvas.queue_render();self.canvas.emit('view-changed','custom')
    def end(self,gesture,x,y):
        if self.distance<4:
            direction=hit_cube(self.patches(),*self.start)
            if direction:self.canvas.orient(direction)
        self.set_cursor_from_name('grab')
    def key(self,controller,keyval,keycode,state):
        key=Gdk.keyval_name(keyval)
        shortcuts=getattr(self.canvas,'keyboard_shortcuts',None)
        if shortcuts is not None:
            if shortcuts.view_key(keyval,state):return True
        else:
            directions=[FACES[i][1] for i in (3,2,0,1,4,5)]
            if key and len(key)==1 and key in '123456':self.canvas.orient(directions[int(key)-1]);return True
            if key=='Home':self.canvas.view('iso');return True
        if key in ('Left','Right','Up','Down'):
            self.canvas.cancel_camera_transition()
            self.canvas.yaw+=.12*((key=='Right')-(key=='Left'))
            self.canvas.tilt=max(-pi,min(pi,self.canvas.tilt+.12*((key=='Down')-(key=='Up'))))
            self.canvas.queue_render();self.canvas.emit('view-changed','custom');return True
        return False
    def draw(self,widget,cr,width,height):
        light=self.canvas.theme=='light'
        patches = self.patches()
        for name,polygon,direction,central,shade in patches:
            cr.move_to(*polygon[0])
            for p in polygon[1:]:cr.line_to(*p)
            cr.close_path()
            if direction==self.hover:cr.set_source_rgb(*((.80,.66,.54) if light else (.29,.53,.55)))
            else:
                value=(.72+.19*shade) if light else (.15+.10*shade)
                cr.set_source_rgb(value,value+.025,value+.045)
            cr.fill_preserve()
            cr.set_source_rgba(*((.40,.49,.54) if light else (.46,.58,.63)),.32)
            cr.set_line_width(.65);cr.stroke()
        cr.set_source_rgb(*self.canvas.palette['axes'])
        for name, polygon, _, central, _ in patches:
            if central:
                self._draw_label(cr, name, polygon)

    def _draw_label(self, cr, name, polygon):
        layout, ink = self.labels[name]
        x, y = polygon[0]
        ux, uy = polygon[1][0] - x, polygon[1][1] - y
        vx, vy = polygon[3][0] - x, polygon[3][1] - y
        area = abs(ux*vy - uy*vx)

        def fit(angle):
            # Project the ink box onto each tile normal, leaving a pixel by
            # each edge. Allow up to 20% condensation to preserve cap height.
            c, s = cos(angle), sin(angle)
            limits = [(area - 2*hypot(dx, dy), ink.width*abs(dx*s - dy*c),
                       ink.height*abs(dx*c + dy*s)) for dx, dy in ((ux, uy), (vx, vy))]
            sy = min(1, *(space/max(1, .8*w + h) for space, w, h in limits))
            sx = 1
            for space, w, h in limits:
                if w > 1e-6:
                    sx = min(sx, (space - sy*h)/w)
            return sx, sy

        angle = 0
        sx, sy = fit(angle)
        if sx < .75:
            # A narrow, oblique tile can fit a much larger word along its
            # longer diagonal. Keep it upright when the gain is small.
            sign = 1 if ux*vx + uy*vy >= 0 else -1
            diagonal = (atan2(uy + sign*vy, ux + sign*vx) + pi/2) % pi - pi/2
            dx, dy = fit(diagonal)
            if dx > sx + .1:
                angle, sx, sy = diagonal, dx, dy
        min_height = 4.5
        if sy * ink.height < min_height:
            # On a thin rolled face the diagonal can still be too steep.
            # Try the long edge only if the label would otherwise disappear.
            ex, ey = (ux, uy) if hypot(ux, uy) >= hypot(vx, vy) else (vx, vy)
            angle = (atan2(ey, ex) + pi/2) % pi - pi/2
            sx, sy = fit(angle)
            sx = min(sx, sy)  # Avoid stretching the word across a shallow tile.
            if sy * ink.height < min_height:
                return
        cr.save()
        cr.translate((x + polygon[2][0])/2, (y + polygon[2][1])/2)
        cr.rotate(angle)
        cr.scale(sx, sy)
        cr.move_to(-ink.x - ink.width/2, -ink.y - ink.height/2)
        PangoCairo.show_layout(cr, layout)
        cr.restore()
        cr.new_path()
