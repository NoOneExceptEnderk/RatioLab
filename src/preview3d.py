# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""OpenGL viewport through GTK: depth buffer and even/odd stencil section caps.
Profiles and twist use the shared geometry sent to CAD; no pip GL dependency.
"""
import ctypes as C
import re
import sys
from array import array
from contextlib import contextmanager
from dataclasses import dataclass
from math import sin,cos,radians,ceil,sqrt,pi
from app_paths import prepare_native_runtime
prepare_native_runtime()
import gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk, Gdk, GLib, GObject
from motion import build_plan,IDENTITY,wrapped_angle,same_geometry,stage_roll_only,flex_shape,frame_matrix
from gl_loader import load_epoxy, bind_function




from solid_geometry import point,section_loops,PALETTE
from component_geometry import displayed_part,preview_explosion_layout,explosion_scale
import mouse_navigation


def normal(a,b,c):
    u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
    n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);size=sqrt(sum(x*x for x in n)) or 1
    return tuple(x/size for x in n)


def vertex(data,p,n):data.extend((*p,*n))
def triangle(data,a,b,c,n=None):
    if a==b or b==c or a==c:return
    n=n or normal(a,b,c)
    for p in (a,b,c):vertex(data,p,n)

@dataclass
class Cap:
    fan: tuple
    plane: tuple

@dataclass
class MeshPart:
    side: tuple
    edges: tuple
    caps: list
    color: tuple
    source_index: int = 0
    explosion: tuple = (0.,0.,0.)
    opacity: float = 1.
    center: tuple = None
    context: bool = False
    phase_markers: dict | None = None
    bottom_z: float = 0.

@dataclass
class Scene:
    vertices: array
    parts: list
    grid: tuple
    center: tuple
    radius: float
    bounds: tuple
    materials: array
    explosion_minimum: float = 0.
    nominal_bounds: tuple | None = None


def build_scene(design,show_support=False,show_housing=False,exploded=False,*,frame_explosion=False,
                visible_indices=None,layout_explosion=True):
    from rust_surfaces import surface
    from rust_geometry import preview_scene,control_check
    from phase_markers import for_part
    held=[];items=[]
    phase_markers = {}
    def keep(part):
        snapshot=surface(part);held.append(snapshot)
        if snapshot._identity!=held[0]._identity:raise RuntimeError('Rust backend changed while preparing a scene.')
        return snapshot
    nominal = [displayed_part(design, index) for index in range(len(design.parts))]
    snapshots = [keep(part) for part in nominal]
    bounds = [snapshot.call('solid_bounds') for snapshot in snapshots]
    offsets, minimum, views = (preview_explosion_layout(design, bounds)
        if layout_explosion else ([(0.,0.,0.)]*len(snapshots), 0., ()))
    view = int(show_support) + 2*int(show_housing)
    if view in views:
        minimum = 0.
    scale = explosion_scale(exploded, minimum)
    for index,source in enumerate(design.parts):
        control_check()
        if visible_indices is not None and index not in visible_indices:continue
        if source.role=='support' and not show_support:continue
        if source.role=='housing' and not show_housing:continue
        part = nominal[index]
        snapshot = snapshots[index]
        if scale:
            part = displayed_part(design, index, shift=tuple(v*scale for v in offsets[index]))
            snapshot = keep(part)
        marker = for_part(part)
        if marker is not None:
            phase_markers[index] = marker.preview(part)
        normal=part.frame[3] if part.frame else ((1,0,0) if part.axis_x else (0,0,1))
        color=PALETTE[index%len(PALETTE)] if part.color==(.35,.72,.9) else part.color
        grooves=[]
        if part.double and part.gap and part.stations:
            grooves=[i for i,s in enumerate(part.stations) if min(abs(s['z']-(part.width-part.gap)/2),abs(s['z']-(part.width+part.gap)/2))<1e-7]
        item = dict(snapshot.parameters(),source_index=index,color=color,
            explosion=offsets[index],bottom_normal=tuple(-x for x in normal),top_normal=normal,
            groove_sections=grooves)
        if not exploded and (flex := flex_shape(design, index)):
            (a, b, rp, length, diaphragm), _, _ = flex
            item['wave'] = dict(a=a, b=b, rp=rp, length=length, diaphragm=diaphragm)
        items.append(item)
    args=dict(parts=items,frame_explosion=bool(frame_explosion),compensated_sum=sys.version_info>=(3,12),
              fallback_parts=[] if items else [snapshot.parameters() for snapshot in snapshots])
    metadata,vertices,materials=preview_scene(args,_backend=held[0]._backend if held else None)
    control_check()
    parts=[MeshPart(tuple(row['side']),tuple(row['edges']),
        [Cap(tuple(cap['fan']),tuple(cap['plane'])) for cap in row['caps']],tuple(row['color']),
        row['source_index'],tuple(row['explosion']),phase_markers=phase_markers.get(row['source_index']),
        bottom_z=bounds[row['source_index']][0][2]+scale*row['explosion'][2])
        for row in metadata['parts']]
    return Scene(vertices,parts,tuple(metadata['grid']),tuple(metadata['center']),metadata['radius'],
                 tuple(tuple(p) for p in metadata['bounds']),materials,minimum,
                 tuple(tuple(fn(axis) for axis in zip(*(box[i] for box in bounds)))
                       for i, fn in enumerate((min, max))) if getattr(design, 'stages', None) else None)


class GL:
    """Small, explicitly typed OpenGL ABI; use the current Gtk.GLArea context."""
    def __init__(self):
        self.lib=load_epoxy()
        u=C.c_uint;i=C.c_int;f=C.c_float;p=C.c_void_p
        signatures={
            'CreateShader':(u,[u]),'ShaderSource':(None,[u,i,C.POINTER(C.c_char_p),C.POINTER(i)]),'CompileShader':(None,[u]),
            'GetShaderiv':(None,[u,u,C.POINTER(i)]),'GetShaderInfoLog':(None,[u,i,C.POINTER(i),p]),'DeleteShader':(None,[u]),
            'CreateProgram':(u,[]),'AttachShader':(None,[u,u]),'LinkProgram':(None,[u]),'GetProgramiv':(None,[u,u,C.POINTER(i)]),
            'GetProgramInfoLog':(None,[u,i,C.POINTER(i),p]),'DeleteProgram':(None,[u]),'UseProgram':(None,[u]),
            'GetUniformLocation':(i,[u,C.c_char_p]),'Uniform4f':(None,[i,f,f,f,f]),'UniformMatrix4fv':(None,[i,i,C.c_ubyte,C.POINTER(f)]),'Uniform1f':(None,[i,f]),'Uniform2f':(None,[i,f,f]),'Uniform3f':(None,[i,f,f,f]),
            'GenVertexArrays':(None,[i,C.POINTER(u)]),'BindVertexArray':(None,[u]),'DeleteVertexArrays':(None,[i,C.POINTER(u)]),
            'GenBuffers':(None,[i,C.POINTER(u)]),'BindBuffer':(None,[u,u]),'BufferData':(None,[u,C.c_ssize_t,p,u]),'DeleteBuffers':(None,[i,C.POINTER(u)]),
            'EnableVertexAttribArray':(None,[u]),'DisableVertexAttribArray':(None,[u]),
            'VertexAttrib3f':(None,[u,f,f,f]),'VertexAttribPointer':(None,[u,i,u,C.c_ubyte,i,p]),
            'Viewport':(None,[i,i,i,i]),'Enable':(None,[u]),'Disable':(None,[u]),'ClearColor':(None,[f,f,f,f]),'Clear':(None,[u]),
            'DepthFunc':(None,[u]),'DepthMask':(None,[C.c_ubyte]),'BlendFunc':(None,[u,u]),'BlendFuncSeparate':(None,[u,u,u,u]),'ColorMask':(None,[C.c_ubyte]*4),'StencilMask':(None,[u]),
            'StencilFunc':(None,[u,i,u]),'StencilOp':(None,[u,u,u]),'DrawArrays':(None,[u,i,i]),'PolygonOffset':(None,[f,f]),
            'ReadPixels':(None,[i,i,i,i,u,u,p]),'GetError':(u,[]),
            'GetIntegerv':(None,[u,C.POINTER(i)]),'IsEnabled':(C.c_ubyte,[u]),
            'GenFramebuffers':(None,[i,C.POINTER(u)]),'BindFramebuffer':(None,[u,u]),'DeleteFramebuffers':(None,[i,C.POINTER(u)]),
            'GenRenderbuffers':(None,[i,C.POINTER(u)]),'BindRenderbuffer':(None,[u,u]),'DeleteRenderbuffers':(None,[i,C.POINTER(u)]),
            'RenderbufferStorage':(None,[u,u,i,i]),'FramebufferRenderbuffer':(None,[u,u,u,u]),
            'CheckFramebufferStatus':(u,[u]),
        }
        for name,(restype,args) in signatures.items():
            setattr(self,name,bind_function(self.lib,name,restype,args))
    def shader(self,kind,source):
        shader=self.CreateShader(kind);string=C.c_char_p(source.encode());self.ShaderSource(shader,1,C.byref(string),None);self.CompileShader(shader)
        status=C.c_int();self.GetShaderiv(shader,0x8B81,C.byref(status))
        if not status.value:
            log=C.create_string_buffer(4096);self.GetShaderInfoLog(shader,4096,None,log);raise RuntimeError(log.value.decode())
        return shader

VERTEX='''#version 330 core
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 material;
uniform vec3 center;
uniform vec2 orbit;
uniform float roll;
uniform vec3 projection;
uniform float edge;
uniform float section, sectionY;
uniform mat4 model;
uniform vec3 explosion;
uniform vec4 flexShape; // flex material angle, wave angle, ellipse a,b
uniform vec4 flexBody;  // pitch radius, body length, diaphragm, enabled
uniform mat4 flexFrame; // placed material frame; position and normal arrive in world space
uniform mat4 placement;
uniform vec4 stretchStart, stretchAxis; // old free span and signed length change
uniform float placing;
uniform vec4 arcFirst;
uniform vec4 arcSecond;
uniform vec4 ropeShape; // mode, cx,cy,left-end y
uniform vec2 ropeEnds;  // right-end y, right-end x
uniform vec3 ropeLeft;
uniform vec3 ropeRight;
uniform vec3 ropeWheel;
out vec3 n;
out vec3 world;
out vec3 restPosition;
vec3 rotate(vec3 p){float c=cos(orbit.x),s=sin(orbit.x),a=cos(orbit.y),b=sin(orbit.y);vec3 q=vec3(c*p.x-s*p.y,s*p.x+c*p.y,p.z);vec3 r=vec3(q.x,a*q.y-b*q.z,b*q.y+a*q.z);return vec3(cos(roll)*r.x-sin(roll)*r.y,sin(roll)*r.x+cos(roll)*r.y,r.z);}
// Explicit range reduction avoids implementation-dependent native trig
// precision on wave material coordinates (verified by transform feedback).
float waveSin(float angle){
 float x=mod(angle+3.141592653589793,6.283185307179586)-3.141592653589793;
 if(x>1.570796326794897)x=3.141592653589793-x;
 if(x< -1.570796326794897)x= -3.141592653589793-x;
 float q=x*x;
 return x*(1.0+q*(-0.166666666666667+q*(0.008333333333333+q*(-0.000198412698413+q*(0.000002755731922+q*(-0.000000025052108+q*0.000000000160590))))));
}
float waveCos(float angle){return waveSin(angle+1.570796326794897);}
float arcCoeff(int k){return k<4?arcFirst[k]:arcSecond[k-4];}
vec2 waveFrame(float u,float d,float w,float flex,float wave,out vec2 tangent){
 float angle=u+flex-wave,t=angle;
 for(int j=0;j<4;j++){
  float f=t-angle,der=1.0;
  for(int k=0;k<8;k++){float h=2.0*float(k+1);f+=arcCoeff(k)*waveSin(h*t);der+=h*arcCoeff(k)*waveCos(h*t);}
  t-=f/der;
 }
 float ct=waveCos(t),st=waveSin(t),cu=waveCos(u+flex),su=waveSin(u+flex);
 vec2 E=vec2(flexShape.z*ct,flexShape.w*st);
 vec2 N=normalize(vec2(ct/flexShape.z,st/flexShape.w));
 vec2 T=vec2(-flexShape.z*st,flexShape.w*ct);float speed=length(T);
 float curvature=flexShape.z*flexShape.w/(speed*speed*speed);
 T*=flexBody.x*(1.0+d*curvature)/speed;
 E+=d*N;float c=waveCos(wave),s=waveSin(wave);mat2 rotation=mat2(c,s,-s,c);E=rotation*E;
 tangent=normalize(mix((flexBody.x+d)*vec2(-su,cu),rotation*T,w));
 return mix((flexBody.x+d)*vec2(cu,su),E,w);
}
vec2 wavePoint(float u,float d,float w,float flex,float wave){vec2 tangent;return waveFrame(u,d,w,flex,wave,tangent);}
vec3 deform(vec3 p){
 if(flexBody.w>0.5){
  vec3 x=flexFrame[0].xyz,y=flexFrame[1].xyz,q=p-flexFrame[3].xyz;
  vec2 xy=wavePoint(material.x,material.y,material.z,flexShape.x,flexShape.y);
  vec2 delta=xy-vec2(dot(q,x),dot(q,y));
  p+=delta.x*x+delta.y*y;
 }
 if(ropeShape.x>0.5){
  bool left=p.x<ropeShape.y;
  bool arc=ropeShape.x<1.5 ? p.y>=ropeShape.z : ropeShape.x<2.5 ? p.y<=ropeShape.z : p.y>=ropeShape.z && p.x<=ropeShape.y;
  if(arc)p+=ropeWheel;
  else{
   bool horizontal=ropeShape.x>2.5 && !left;
   float endpoint=horizontal?ropeEnds.y:left?ropeShape.w:ropeEnds.x;
   float tangent=horizontal?ropeShape.y:ropeShape.z;
   float coordinate=horizontal?p.x:p.y;
   float t=clamp((coordinate-endpoint)/(tangent-endpoint),0.0,1.0);
   p+=mix(left?ropeLeft:ropeRight,ropeWheel,t);
  }
 }
 return p;
}
void main(){
 restPosition=position;
 if(section==3.0){
  vec2 clip=vec2((gl_VertexID%2)*2-1,(gl_VertexID/2)*2-1);
  n=rotate(vec3(0,1,0));
  // Solve the world-Y plane equation in camera coordinates.
  float z=(sectionY-center.y-dot(n.xy,clip/projection.xy))/n.z;
  gl_Position=vec4(clip,-z*projection.z,1);
  world=vec3(0,sectionY,0);
  return;
 }
 world=(model*vec4(deform(position),1.0)).xyz;
 if(placing>0.5){
  if(stretchStart.w>0.0){
   float t=dot(world-stretchStart.xyz,stretchAxis.xyz)/stretchStart.w;
   world+=stretchAxis.xyz*stretchAxis.w*clamp(t,0.0,1.0);
  }
  world=(placement*vec4(world,1.0)).xyz;
 }
 world+=explosion;vec3 p=rotate(world-center);gl_Position=vec4(p.x*projection.x,p.y*projection.y,-p.z*projection.z-edge*0.00005,1);
 if(section==2.0){gl_Position.z=0.0;n=vec3(0,1,0);return;}
 vec3 nn=normal;
 if(flexBody.w>0.5){
  vec3 x=flexFrame[0].xyz,y=flexFrame[1].xyz;
  vec2 local=vec2(dot(nn,x),dot(nn,y)),oldT,newT;
  waveFrame(material.x,material.y,material.z,0.0,0.0,oldT);
  waveFrame(material.x,material.y,material.z,flexShape.x,flexShape.y,newT);
  vec2 oldN=vec2(oldT.y,-oldT.x),newN=vec2(newT.y,-newT.x);
  vec2 delta=dot(local,oldT)*newT+dot(local,oldN)*newN-local;
  nn+=delta.x*x+delta.y*y;
 }
 nn=mat3(model)*nn;
 if(placing>0.5)nn=mat3(placement)*nn;
 n=rotate(nn);
}
'''
FRAGMENT='''#version 330 core
in vec3 n;
in vec3 world;
in vec3 restPosition;
uniform vec3 center;
uniform float section, sectionY;
uniform vec3 color;
uniform float lit, opacity, frontOnly, matte;
uniform vec3 markerOrigin;
uniform vec4 markerDot, markerEnds, markerDirection, markerPlane;
out vec4 frag;
float slotInset(vec3 p, float along, vec2 span){
 if(span.x>=span.y) return 0.0;
 return 1.0-length(p-clamp(along,span.x,span.y)*markerDirection.xyz)/markerDirection.w;
}
float markerShade(){
 vec3 p=restPosition-markerOrigin;
 if(markerPlane.w<=0.0 || abs(dot(p,markerPlane.xyz))>markerPlane.w) return 1.0;
 float inset=0.0;
 if(markerDot.w>0.0) inset=max(inset,1.0-length(restPosition-markerDot.xyz)/markerDot.w);
 if(markerDirection.w>0.0){
  float along=dot(p,markerDirection.xyz);
  inset=max(inset,max(slotInset(p,along,markerEnds.xy),slotInset(p,along,markerEnds.zw)));
 }
 return 1.0-0.67*smoothstep(0.0,0.22,inset);
}
void main(){
 if((section==1.0 && world.y>sectionY)||(section==2.0 && world.y>=sectionY))discard;
 if(frontOnly>0.5 && n.z<=0.0)discard;
 float light=0.48+0.52*max(dot(normalize(n),normalize(vec3(-0.35,-0.25,1.0))),0.0);
 if(matte>0.5){
  vec3 face=normalize(n.z<0.0 ? -n : n);
  light=0.41+0.57*max(0.0,dot(face,normalize(vec3(-0.43,0.67,0.67))));
 }
 float shade=(lit>0.5 && section<2.0) ? markerShade() : 1.0;
 frag=vec4(color*mix(1.0,light,lit)*shade,opacity);
}
'''


def shader_source(source, use_es=False):
    if use_es:
        return source.replace('#version 330 core', '#version 300 es\nprecision highp float;\nprecision highp int;', 1)
    return source


def context_uses_es(context):
    """Validate the realized context before choosing its GLSL dialect."""
    api=context.get_api()
    if api not in (Gdk.GLAPI.GL,Gdk.GLAPI.GLES):
        raise RuntimeError('The 3D preview requires an OpenGL or OpenGL ES context')
    use_es=api==Gdk.GLAPI.GLES
    if tuple(context.get_version()) < ((3,0) if use_es else (3,3)):
        raise RuntimeError('OpenGL ES 3.0 or desktop OpenGL 3.3 or newer is required')
    return use_es


def create_preview_context(surface, allowed_apis):
    """Try each supported API with its own minimum, without an OS assumption.

    GLArea has one required-version property for both APIs. Requesting 3.3
    there would also request nonexistent GLES 3.3 and exclude GLES 3.0 devices.
    Create separate candidates so a backend can reject desktop GL and still
    provide GLES (or the reverse), while retaining both renderer requirements.
    """
    errors=[]
    for api,version,name in ((Gdk.GLAPI.GL,(3,3),'OpenGL 3.3'),
                             (Gdk.GLAPI.GLES,(3,0),'OpenGL ES 3.0')):
        if not allowed_apis & api:continue
        try:
            context=surface.create_gl_context()
            context.set_allowed_apis(api)
            context.set_required_version(*version)
            context.realize()
            context_uses_es(context)
            return context
        except (GLib.Error,RuntimeError) as error:
            errors.append(f'{name}: {error}')
    message='Could not create the 3D preview context (OpenGL 3.3 / GLES 3.0): '+('; '.join(errors) or 'no API allowed')
    raise GLib.Error.new_literal(Gdk.gl_error_quark(),message,int(Gdk.GLError.NOT_AVAILABLE))


def framebuffer_argb32(pixels, width, height):
    """Convert bottom-up GL_RGBA bytes to Cairo's native-endian ARGB32."""
    raw=bytearray().join(pixels[row*width*4:(row+1)*width*4] for row in range(height-1,-1,-1))
    if sys.byteorder == 'little':
        raw[0::4],raw[2::4]=raw[2::4],raw[0::4]
    else:
        red,green,blue,alpha=raw[0::4],raw[1::4],raw[2::4],raw[3::4]
        raw[0::4],raw[1::4],raw[2::4],raw[3::4]=alpha,red,green,blue
    return raw


# Display-only colors: scene vertices, model materials and export data are untouched.
from theme_preferences import BASE_PREVIEW as PREVIEW_PALETTES, MATTE_FINISHES

_FINISHES = [(re.compile(pattern, re.I), rgb) for pattern, rgb in MATTE_FINISHES]


def matte_color(part, matrix=None):
    key = f'{part.role}:{part.name}'
    color = next(rgb for pattern, rgb in _FINISHES if pattern.match(key))
    if matrix is None:
        return color
    return tuple(sum(a*b for a, b in zip(row, color)) for row in matrix)


class Preview3D(Gtk.GLArea):
    _MASK_SIZE = 160
    __gsignals__ = {
        # GTK exposes create-context as a signal. Register do_create_context
        # explicitly so the desktop 3.3 minimum is never applied to GLES.
        'create-context': 'override',
        'view-changed': (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        'motion-state': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'inspection-state': (GObject.SignalFlags.RUN_FIRST, None, ()),
        'component-click': (GObject.SignalFlags.RUN_FIRST, None, (float,float,bool)),
        'display-state': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, use_es=None):
        super().__init__()
        # An explicit API remains useful for diagnostics; normal startup lets
        # GTK negotiate either backend, including native Windows desktop GL.
        self.set_allowed_apis((Gdk.GLAPI.GL|Gdk.GLAPI.GLES) if use_es is None else
                              Gdk.GLAPI.GLES if use_es else Gdk.GLAPI.GL)
        self.theme = 'dark'
        self.workspace_plane = False
        self.finish_matrix = None
        self.palette = PREVIEW_PALETTES[self.theme]
        self.use_es=None
        self.set_has_depth_buffer(True);self.set_has_stencil_buffer(True);self.set_auto_render(False)
        self.set_hexpand(True);self.set_vexpand(True);self.set_size_request(320,280);self.set_focusable(True)
        self.inspector_inset = 0
        self.design=None;self.show_support=False;self.show_housing=False;self.exploded=0.;self.section=False;self.scene=None;self.dirty=False;self.gl=None;self.failure=None;self.zoom=1.;self.pan_offset=(0.,0.,0.);self.pan_mode=False;self.yaw=radians(-35);self.tilt=radians(-55)
        self.inspection_phase=None;self.inspection_indices=();self.inspection_motion_plan=None
        self.phase_marks = 'both'
        self.tooth_detail=None;self._tooth_detail_camera=None;self.tooth_detail_closed=None
        self.roll=0.
        self.camera_tick=0;self.camera_transition=None;self._transition_radius=None
        self._returning_from_detail=False
        self.selected_indices=();self.isolated_indices=None;self.drag_distance=0.;self.rendered_phase=0.
        self.context_opacity=None;self.pickable_indices=None
        self.stage_focus = self.stage_highlight = self.stage_bounds = None
        self.stage_context = set()
        self.stage_preview = None
        self._stage_mask = None
        self._blocked_stages = set()
        self.mouse_navigation='ratiolab';self.drag_kind=None;self._drag_button=0;self._drag_offset=(0.,0.)
        self._freecad_buttons=0;self._freecad_origin=None;self._freecad_right_orbit=False;self._navigation_click=False
        self.render_serial=0;self.render_size=None
        self.motion_plan=None;self.motion_enabled=False;self.motion_playing=False;self.motion_speed=1.;self.motion_phase=0.;self.motion_tick=0;self.motion_last=None;self.motion_valid=True
        self.connect('realize',self.on_realize);self.connect('unrealize',self.on_unrealize);self.connect('render',self.on_render)
        drag=Gtk.GestureDrag.new();drag.set_button(0);drag.connect('drag-begin',self.drag_begin);drag.connect('drag-update',self.drag_update);drag.connect('drag-end',self.drag_end);self.add_controller(drag)
        scroll=Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL);scroll.connect('scroll',self.scroll);self.add_controller(scroll)
        self.set_tooltip_text('Left drag to orbit · right drag to pan · scroll to zoom · double click to fit')
        click=Gtk.GestureClick.new();click.set_button(1);click.connect('released',self.component_click);self.add_controller(click)
        # GtkGestureSingle resets when another mouse button is pressed. Observe
        # FreeCAD's multi-button chord before those gestures, retaining GTK's
        # normal dispatch/grab/release handling and ordinary primary selection.
        chord=Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        chord.connect('event',self.freecad_pointer_event);self.add_controller(chord)
    def set_theme(self, theme, palette=None):
        self.palette = dict(palette or PREVIEW_PALETTES[theme])
        self.theme = theme
        self.queue_render()

    def do_create_context(self):
        try:
            return create_preview_context(self.get_native().get_surface(),self.get_allowed_apis())
        except GLib.Error as error:
            self.set_error(error)
            return None
    def set_design(self,design,*,reuse_scene=False,prepared_scene=None,placement=False,reset_phase=False):
        changed=design is not self.design
        was_inspecting=self.inspection_phase is not None
        same_scene=bool(design and same_geometry(self.design,design.family,design.values,stages=design.stages))
        if reuse_scene and not same_scene:raise ValueError('Scene reuse requires identical geometry.')
        # A reorder of otherwise identical stages can look exactly like a roll.
        keep_phase=not reset_phase and (same_scene or (placement and stage_roll_only(self.design,design)))
        if changed:self.stage_preview=None
        self.advance_motion(GLib.get_monotonic_time()/1000000)
        if self.design is not None and (not design or design.family!=self.design.family or design.values!=self.design.values or design.stages!=self.design.stages):self.clear_inspection()
        self.design=design
        if not reuse_scene:
            self._stage_mask = None
            self._blocked_stages.clear()
            scene=(prepared_scene if prepared_scene is not None else build_scene(design,self.show_support,self.show_housing,frame_explosion=True)) if design else None
            if self.workspace_plane and not self.tooth_detail:
                # Resolve the old camera against its own scene, never the incoming one.
                if self._returning_from_detail:
                    self.finish_camera_transition()
                elif self.camera_transition:
                    self.cancel_camera_transition()
                    self.emit('view-changed','custom')
                previous_radius=self.base_camera_radius
                self.scene=scene
                ratio=self.base_camera_radius/previous_radius
                self.pan_offset=tuple(v*ratio for v in self.pan_offset)
            else:
                self.scene=scene
            self.dirty=True
        if changed:
            previous=self.motion_plan if keep_phase else None
            self.motion_plan=build_plan(design,previous,self.motion_phase) if design else None
            if not keep_phase:self.motion_phase=0.;self.motion_last=None
            self.motion_valid=True
            if not self.motion_plan or not self.motion_plan.supported or self.explosion_blocks_motion:self.set_motion_playing(False)
            self.emit('motion-state')
        # A paused rate-only rebuild retains the exact displayed pose and GPU
        # scene. Updating RPM metadata does not require drawing all teeth again.
        if not reuse_scene or self.motion_playing or was_inspecting or self.dirty:self.queue_render()
    def show_inspection(self,phase,indices):
        self.clear_tooth_detail()
        self.set_motion_playing(False)
        if self.design and self.inspection_motion_plan is None:
            self.inspection_motion_plan=self.motion_plan
            self.motion_plan=build_plan(self.design)
        self.inspection_phase=float(phase);self.inspection_indices=tuple(indices)
        self.queue_render();self.emit('motion-state');self.emit('inspection-state')
    def clear_inspection(self):
        changed=self.inspection_phase is not None
        restore_plan=self.inspection_motion_plan is not None
        self.inspection_phase=None;self.inspection_indices=()
        if self.inspection_motion_plan is not None:
            self.motion_plan=self.inspection_motion_plan;self.inspection_motion_plan=None
        if changed or restore_plan:self.queue_render()
        if changed:self.emit('inspection-state')
    @property
    def mixed_stages(self):
        return bool(self.design and self.design.family=='planetary' and self.design.values.get('variant')=='mixed')
    @property
    def explosion_blocks_motion(self):
        return bool(self.exploded and not self.mixed_stages)
    @property
    def display_motion_plan(self):
        if not self.tooth_detail and not self.explosion_blocks_motion and (self.motion_enabled or self.inspection_phase is not None):
            return self.motion_plan
        return None
    def set_motion_playing(self,playing):
        if playing:
            self.clear_tooth_detail()
            if self.explosion_blocks_motion:self.set_options(self.show_support,self.show_housing,0.,self.section)
            self.clear_inspection()
        playing=bool(playing and self.motion_valid and self.motion_plan and self.motion_plan.supported and not self.explosion_blocks_motion and not self.failure)
        self.motion_playing=playing
        if playing:
            self.motion_enabled=True;self.motion_last=GLib.get_monotonic_time()/1000000
            if not self.motion_tick:self.motion_tick=self.add_tick_callback(self.on_motion_tick)
        elif self.motion_tick:
            self.remove_tick_callback(self.motion_tick);self.motion_tick=0;self.motion_last=None
        self.queue_render();self.emit('motion-state')
    def on_motion_tick(self,widget,clock):
        if not self.motion_playing:self.motion_tick=0;return False
        self.advance_motion(clock.get_frame_time()/1000000)
        self.queue_render();return self.motion_playing
    def advance_motion(self,now):
        """Integrate the old rates up to an event before replacing them.

        GDK frame times and GLib monotonic times share microsecond units and
        origin. A frame older than an input event must never rewind this clock.
        """
        if not self.motion_playing:return
        if self.motion_last is not None:
            if self.design and 'input_rpm' in self.design.values:
                keys=('input_rpm','output_difference_rpm') if self.design.family=='differential' and self.design.values.get('configuration')=='classic' else ('input_rpm','input_b_rpm','secondary_rpm')
                rpm=self.motion_plan.reference_rpm if any(self.design.values.get(key,0) for key in keys) else 0
            else:rpm=12*self.motion_speed
            candidate=self.motion_phase+max(0,now-self.motion_last)*2*pi/60*rpm
            limits=self.motion_plan.phase_limits
            self.motion_phase=max(limits[0],min(limits[1],candidate)) if limits is not None else candidate
            if limits is not None and (candidate>limits[1]+1e-12 or candidate<limits[0]-1e-12):
                self.set_motion_playing(False);return
        self.motion_last=max(now,self.motion_last) if self.motion_last is not None else now
    def reset_motion(self):
        self.clear_tooth_detail()
        self.clear_inspection();self.set_motion_playing(False);self.motion_phase=0.;self.motion_enabled=False
        if self.exploded:self.set_options(self.show_support,self.show_housing,0.,self.section)
        if self.design:self.motion_plan=build_plan(self.design)
        self.queue_render();self.emit('motion-state')
    def seek_motion_phase(self,phase):
        """Seek the existing preview plan without changing rates or model data."""
        from math import isfinite
        phase=float(phase)
        if not isfinite(phase):raise ValueError('Preview phase must be finite.')
        if not (self.motion_valid and self.motion_plan and self.motion_plan.supported) or self.failure:return False
        self.clear_tooth_detail()
        self.set_motion_playing(False)
        self.clear_inspection()
        limits=self.motion_plan.phase_limits
        if limits is not None:phase=max(limits[0],min(limits[1],phase))
        if self.explosion_blocks_motion:self.set_options(self.show_support,self.show_housing,0.,self.section)
        self.motion_phase=phase;self.motion_enabled=True;self.motion_last=None
        self.queue_render();self.emit('motion-state')
        return True
    def invalidate_motion(self):
        self.clear_inspection();self.motion_valid=False;self.set_motion_playing(False)
    def set_motion_speed(self,speed):
        self.motion_speed=max(0.,min(5.,float(speed)));self.emit('motion-state')
    def set_options(self,support,housing,exploded,section):
        self.clear_tooth_detail()
        exploded=max(0.,min(1.,float(exploded)))
        rebuild=(support,housing)!=(self.show_support,self.show_housing)
        if exploded or section:self.clear_inspection()
        if exploded!=self.exploded and self.motion_playing and not self.mixed_stages:
            self.advance_motion(GLib.get_monotonic_time()/1000000)
            self.set_motion_playing(False)
        self.show_support=support;self.show_housing=housing;self.exploded=exploded;self.section=section
        if rebuild:self.set_design(self.design)
        self.queue_render();self.emit('display-state')
    @property
    def framing_bounds(self):
        if self.stage_bounds:
            return self.stage_bounds
        if self.stage_highlight and self.scene and not self.exploded:
            return self.scene.nominal_bounds
        return None
    @property
    def camera_target(self):
        center=self.tooth_detail.target if self.tooth_detail else self.scene.center if self.scene else (0.,0.,0.)
        if self.framing_bounds and not self.tooth_detail:
            center = tuple((lo+hi)/2 for lo,hi in zip(*self.framing_bounds))
        return center
    @property
    def orbit_center(self):
        return tuple(v+p for v,p in zip(self.camera_target,self.pan_offset))
    @property
    def camera_center(self):
        """Offset projection, picks and annotations together without persisting the inset."""
        if not self.inspector_inset:
            return self.orbit_center
        from view_navigation import pan_delta
        delta = pan_delta(-self.inspector_inset / 2, 0, self.camera_radius, self.zoom,
                          self.get_width(), self.get_height(), self.yaw, self.tilt, self.roll)
        return tuple(v + d for v, d in zip(self.orbit_center, delta))
    @property
    def explosion_scale(self):
        return explosion_scale(self.exploded, self.scene.explosion_minimum) if self.scene and not self.tooth_detail else 0.
    @property
    def ground_z(self):
        if self.stage_bounds:
            return self.stage_bounds[0][2]
        scale=self.explosion_scale
        return min((p.bottom_z+scale*p.explosion[2] for p in self.scene.parts
                    if self.isolated_indices is None or p.source_index in self.isolated_indices),
                   default=self.scene.bounds[0][2])
    @property
    def camera_radius(self):
        return self._transition_radius or self.base_camera_radius
    @property
    def base_camera_radius(self):
        if self.framing_bounds and not self.tooth_detail:
            return sqrt(sum((hi-lo)**2 for lo,hi in zip(*self.framing_bounds)))/2
        return self.tooth_detail.radius if self.tooth_detail else self.scene.radius if self.scene else 30.
    def camera_state(self):
        return (self.yaw,self.tilt,self.roll,self.zoom,self.orbit_center,self.camera_radius)
    def cancel_camera_transition(self):
        self._returning_from_detail=False
        if self.camera_tick:self.remove_tick_callback(self.camera_tick)
        self.camera_tick=0;self.camera_transition=None
        if self._transition_radius is not None:
            self.zoom*=self.base_camera_radius/self._transition_radius
            self._transition_radius=None
    def apply_camera_frame(self,state):
        self.yaw,self.tilt,self.roll,self.zoom,center,self._transition_radius=state
        base=self.camera_target
        self.pan_offset=tuple(a-b for a,b in zip(center,base))
    def transition_camera(self,target,*,start=None,name='custom'):
        start=start or self.camera_state()
        self.cancel_camera_transition()
        self.camera_transition=(start,target,GLib.get_monotonic_time()/1000000,name)
        self.apply_camera_frame(start)
        if not self.get_mapped() or start==target:
            self.finish_camera_transition();return
        self.camera_tick=self.add_tick_callback(self.on_camera_tick)
        self.queue_render();self.emit('view-changed',name)
    def finish_camera_transition(self):
        if self.camera_transition is None:return
        self._returning_from_detail=False
        _,target,_,name=self.camera_transition
        if self.camera_tick:self.remove_tick_callback(self.camera_tick)
        self.camera_tick=0;self.camera_transition=None
        self.apply_camera_frame(target)
        self.zoom*=self.base_camera_radius/target[5];self._transition_radius=None
        self.queue_render();self.emit('view-changed',name)
    def on_camera_tick(self,widget,clock):
        if self.camera_transition is None:self.camera_tick=0;return False
        from view_navigation import camera_frame
        start,target,when,name=self.camera_transition
        fraction=(clock.get_frame_time()/1000000-when)/.35
        if fraction>=1:
            self.camera_tick=0;self.finish_camera_transition();return False
        self.apply_camera_frame(camera_frame(start,target,fraction))
        self.queue_render();self.emit('view-changed',name);return True
    def reset_tooth_camera(self):
        if self.tooth_detail is None:return
        from view_navigation import paper_orientation
        d=self.tooth_detail
        self.transition_camera((*paper_orientation(d.direction,d.up),1.,d.target,d.radius))
    def show_tooth_detail(self,detail):
        start=self.camera_state()
        same=self.tooth_detail is not None and self.tooth_detail.part_name==detail.part_name
        self.advance_motion(GLib.get_monotonic_time()/1000000)
        self.set_motion_playing(False);self.clear_inspection()
        if self._tooth_detail_camera is None:
            self._tooth_detail_camera=start
        self.tooth_detail=detail
        self.dirty=True
        if same:
            # Rebuilt geometry must not take ownership of the user's camera.
            self.apply_camera_frame(start)
            if self.camera_transition is None:
                self.zoom*=detail.radius/start[5];self._transition_radius=None
        else:
            from view_navigation import paper_orientation
            self.transition_camera((*paper_orientation(detail.direction,detail.up),1.,detail.target,detail.radius),start=start)
        self.queue_render();self.emit('view-changed','custom')
    def clear_tooth_detail(self,*,restore=True):
        if self.tooth_detail is None:
            if self.tooth_detail_closed:self.tooth_detail_closed()
            return
        start=self.camera_state();target=self._tooth_detail_camera
        self.tooth_detail=None
        self._tooth_detail_camera=None;self.dirty=True;self.queue_render()
        if restore:
            self.transition_camera(target,start=start)
            self._returning_from_detail=self.camera_transition is not None
        else:
            self.cancel_camera_transition();self.apply_camera_frame(start)
            self.zoom*=self.base_camera_radius/start[5];self._transition_radius=None
        self.emit('view-changed','custom')
        if self.tooth_detail_closed:self.tooth_detail_closed()
    def orient(self,direction):
        from view_navigation import orientation,FACES
        name=next((label.lower() for label,n,*_ in FACES if tuple(direction)==n),'custom')
        self.transition_camera((*orientation(direction),0.,self.zoom,self.orbit_center,self.camera_radius),name=name)
    def view(self,name):
        start=self.camera_state();self.clear_tooth_detail(restore=False)
        from view_navigation import FACES, orientation
        direction=next((n for label,n,*_ in FACES if label.lower()==name),None)
        angles=orientation(direction) if direction is not None else (radians(-35),radians(-55))
        center=self.camera_target
        self.transition_camera((*angles,0.,1.,center,self.base_camera_radius),start=start,name=name)
    def component_click(self,gesture,n,x,y):
        self.grab_focus()
        if self.drag_distance>4 or self.pan_mode or self._navigation_click:return
        if n==2:self.view('iso');return
        if self.tooth_detail:return
        from gi.repository import Gdk
        modifiers=gesture.get_current_event_state()
        self.emit('component-click',x,y,bool(modifiers & (Gdk.ModifierType.CONTROL_MASK|Gdk.ModifierType.SHIFT_MASK)))
    def drag_begin(self,g,x,y):
        if self.mouse_navigation=='freecad' and isinstance(g,Gtk.GestureDrag):return
        self.grab_focus()
        button=g.get_current_button() if g is not None else 1
        state=g.get_current_event_state() if g is not None and hasattr(g,'get_current_event_state') else 0
        self._drag_button=button;self.drag_distance=0.;self._navigation_click=False
        self._anchor_drag(self._mouse_mode(self._button_mask(state)|(1<<(button-1)) if 1<=button<=3 else 0,state),0,0)
        if self.drag_kind is None and g is not None:g.set_state(Gtk.EventSequenceState.DENIED)
    def drag_update(self,g,x,y):
        if self.mouse_navigation=='freecad' and isinstance(g,Gtk.GestureDrag):return
        if g is not None and hasattr(g,'get_current_event_state'):
            state=g.get_current_event_state()
            buttons=self._button_mask(state)|(1<<(self._drag_button-1)) if 1<=self._drag_button<=3 else 0
            kind=self._mouse_mode(buttons,state)
            if kind!=self.drag_kind:self._anchor_drag(kind,x,y)
        self._move_drag(x,y)

    def _anchor_drag(self,kind,x,y):
        self.cancel_camera_transition()
        self.drag_kind=kind;self._drag_offset=(x,y)
        self.drag_origin=(self.yaw,self.tilt);self.drag_pan=self.pan_offset;self.drag_zoom=self.zoom
        self.drag_roll=self.roll
        if kind:self.set_cursor_from_name('grabbing')

    def _move_drag(self,x,y):
        self.drag_distance=max(self.drag_distance,sqrt(x*x+y*y))
        if self.drag_distance<=4 or self.drag_kind is None:return
        x-=self._drag_offset[0];y-=self._drag_offset[1]
        if self.drag_kind=='pan':
            from view_navigation import pan_delta
            delta=pan_delta(x,y,self.camera_radius,self.zoom,self.get_width(),self.get_height(),*self.drag_origin,self.drag_roll)
            self.pan_offset=tuple(a+b for a,b in zip(self.drag_pan,delta))
        elif self.drag_kind=='orbit':
            speed = .008*getattr(self, 'rotation_speed', 1)
            self.yaw=self.drag_origin[0]+x*speed;self.tilt=max(-pi,min(pi,self.drag_origin[1]+y*speed))
        elif self.drag_kind=='zoom':
            direction=-1 if getattr(self,'invert_zoom',False) else 1
            delta=max(-20.,min(20.,-y/20*direction*getattr(self,'zoom_speed',1)))
            self.zoom=max(.25,min(8,self.drag_zoom*1.12**delta))
        self.queue_render();self.emit('view-changed','custom')
    def drag_end(self,*args):
        if self.mouse_navigation=='freecad' and args and isinstance(args[0],Gtk.GestureDrag):return
        self.drag_kind=None;self._drag_button=0
        self.set_cursor_from_name('grab' if self.pan_mode else 'default')

    def set_mouse_navigation(self,value):
        self.mouse_navigation=mouse_navigation.profile(value)
        self._freecad_buttons=0;self._freecad_origin=None;self._freecad_right_orbit=False;self._navigation_click=False
        self.drag_kind=None;self._drag_button=0
        self.set_cursor_from_name('grab' if self.pan_mode else 'default')
        self.set_tooltip_text(mouse_navigation.SUMMARIES[self.mouse_navigation])

    @staticmethod
    def _button_mask(state):
        return sum(bit for mask,bit in ((Gdk.ModifierType.BUTTON1_MASK,1),(Gdk.ModifierType.BUTTON2_MASK,2),
                                       (Gdk.ModifierType.BUTTON3_MASK,4)) if state&mask)

    def _mouse_mode(self,buttons,state):
        return mouse_navigation.drag_mode(self.mouse_navigation,buttons,
            shift=bool(state&Gdk.ModifierType.SHIFT_MASK),control=bool(state&Gdk.ModifierType.CONTROL_MASK),
            alt=bool(state&Gdk.ModifierType.ALT_MASK),pan_mode=self.pan_mode)

    def freecad_pointer_event(self,controller,event):
        if self.mouse_navigation!='freecad':return False
        # Some GTK/PyGObject versions omit the signal argument, while the
        # controller still owns the current event (as with the motion slider).
        event=event or controller.get_current_event()
        if event is None:return False
        kind=event.get_event_type()
        if kind in (Gdk.EventType.GRAB_BROKEN,Gdk.EventType.TOUCH_CANCEL):
            self._freecad_buttons=0;self._freecad_origin=None;self.drag_end();return False
        if kind not in (Gdk.EventType.BUTTON_PRESS,Gdk.EventType.BUTTON_RELEASE,Gdk.EventType.MOTION_NOTIFY):return False
        valid,x,y=event.get_position()
        if not valid:return False
        state=event.get_modifier_state();buttons=self._button_mask(state)
        if kind==Gdk.EventType.BUTTON_PRESS:
            button=event.get_button()
            if not 1<=button<=3:return False
            buttons|=1<<(button-1)
            if self._freecad_origin is None:
                self.grab_focus();self._freecad_origin=(x,y);self.drag_distance=0.;self._navigation_click=False;self._freecad_right_orbit=False
        elif kind==Gdk.EventType.BUTTON_RELEASE:
            button=event.get_button()
            if 1<=button<=3:buttons&=~(1<<(button-1))
        if self._freecad_origin is None:return False
        dx,dy=x-self._freecad_origin[0],y-self._freecad_origin[1]
        self._navigation_click=self._navigation_click or bool(buttons&mouse_navigation.MIDDLE)
        self._freecad_right_orbit=self._freecad_right_orbit or buttons==(mouse_navigation.MIDDLE|mouse_navigation.RIGHT)
        next_kind=self._mouse_mode(buttons,state)
        if self._freecad_right_orbit and buttons==mouse_navigation.RIGHT:next_kind='orbit'
        if next_kind!=self.drag_kind or not self._freecad_buttons:self._anchor_drag(next_kind,dx,dy)
        if kind==Gdk.EventType.MOTION_NOTIFY:self._move_drag(dx,dy)
        self._freecad_buttons=buttons
        if not buttons:self._freecad_origin=None;self.drag_end()
        return False
    def scroll(self,c,dx,dy):
        self.cancel_camera_transition()
        direction = -1 if getattr(self, 'invert_zoom', False) else 1
        delta = max(-20., min(20., -dy*direction*getattr(self, 'zoom_speed', 1)))
        self.zoom=max(.25,min(8,self.zoom*1.12**delta));self.queue_render();self.emit('view-changed','custom');return True
    def on_realize(self,*args):
        self.failure=None;self.use_es=None
        # Observe the native window, including when this GLArea is already
        # hidden by an expanded tool and receives no further unmap signal.
        if self.get_display().__gtype__.name=='GdkWaylandDisplay':
            native=self.get_native()
            self._native_unmap=(native,native.connect('unmap',self.on_native_unmap))
        self.make_current()
        if self.get_error():self.failure=str(self.get_error());return
        try:
            self.use_es=context_uses_es(self.get_context())
            g=self.gl=GL()
            vs=g.shader(0x8B31,shader_source(VERTEX,self.use_es));fs=g.shader(0x8B30,shader_source(FRAGMENT,self.use_es))
            self.program=g.CreateProgram();g.AttachShader(self.program,vs);g.AttachShader(self.program,fs);g.LinkProgram(self.program)
            status=C.c_int();g.GetProgramiv(self.program,0x8B82,C.byref(status));g.DeleteShader(vs);g.DeleteShader(fs)
            if not status.value:raise RuntimeError('Could not initialize the 3D shader')
            self.locations={k:g.GetUniformLocation(self.program,k.encode()) for k in ['center','orbit','roll','projection','color','lit','opacity','frontOnly','matte','edge','section','sectionY','model','explosion','flexShape','flexBody','flexFrame','arcFirst','arcSecond','ropeShape','ropeEnds','ropeLeft','ropeRight','ropeWheel','placement','placing','stretchStart','stretchAxis']}
            for key in ('markerDot', 'markerOrigin', 'markerEnds', 'markerDirection', 'markerPlane'):
                self.locations[key] = g.GetUniformLocation(self.program, key.encode())
            self.vao=C.c_uint();self.vbo=C.c_uint();g.GenVertexArrays(1,C.byref(self.vao));g.GenBuffers(1,C.byref(self.vbo));g.BindVertexArray(self.vao.value);g.BindBuffer(0x8892,self.vbo.value)
            for index,offset in [(0,0),(1,12)]:g.EnableVertexAttribArray(index);g.VertexAttribPointer(index,3,0x1406,0,24,C.c_void_p(offset))
            self.material_vbo=C.c_uint();g.GenBuffers(1,C.byref(self.material_vbo));g.BindBuffer(0x8892,self.material_vbo.value);g.EnableVertexAttribArray(2);g.VertexAttribPointer(2,3,0x1406,0,12,C.c_void_p(0))
            self.dirty=True;self.queue_render()
        except Exception as e:self.failure=str(e);__import__('traceback').print_exc()
    def on_unrealize(self,*args):
        self.finish_camera_transition()
        link=getattr(self,'_native_unmap',None)
        if link:
            link[0].disconnect(link[1]);self._native_unmap=None
        self.set_motion_playing(False)
        if self.gl and not self.get_error() and hasattr(self,'vbo'):
            self.make_current();self.gl.DeleteBuffers(1,C.byref(self.vbo));self.gl.DeleteBuffers(1,C.byref(self.material_vbo));self.gl.DeleteVertexArrays(1,C.byref(self.vao));self.gl.DeleteProgram(self.program)
        self.gl=None
    def on_native_unmap(self,*args):
        # A realized GL context retains the native Wayland drawable. Release it
        # before a hidden toplevel destroys/recreates its xdg_surface role; an
        # old drawable otherwise triggers "already has a buffer committed" on
        # remap. GTK realizes the GLArea again when the window is shown.
        # Hiding only this widget (e.g. expanding a tool) keeps the native
        # window alive: retain that context for offscreen package captures.
        if self.get_realized():
            self.unrealize()
    def save_png(self,path):
        if self.failure or self.get_error():raise RuntimeError('3D preview unavailable')
        self.capture_path=str(path);self.queue_render()
    def capture_png(self,callback):
        """Capture complete bytes on GTK's main thread; callback(data, error).

        GLArea.attach_buffers explicitly supports rendering outside its render
        signal. Capture synchronously once allocated so compositor throttling
        cannot leave a complete export waiting for an unrelated display frame.
        Before the first allocation, GTK must first create a sized framebuffer.
        """
        if self.failure or self.get_error() or not self.gl or not self.scene:
            raise RuntimeError('3D preview unavailable')
        if getattr(self,'capture_callback',None):
            raise RuntimeError('A preview capture is already pending')
        if self.get_width() <= 0 or self.get_height() <= 0:
            # Realize/map precede the first allocation. Attaching zero-sized
            # buffers here creates an incomplete framebuffer. Let GTK allocate
            # and deliver its first native render before reading pixels.
            self.capture_callback=callback
            self.queue_render()
            return
        self.make_current()
        if self.get_error():raise RuntimeError('3D preview context unavailable')
        self.attach_buffers()
        self.capture_callback=callback
        try:self.on_render(self,None)
        except Exception:
            self.capture_callback=None
            raise
    def motion_uniforms(self,index,*,presented=False):
        g=self.gl;loc=self.locations
        phase = self.rendered_phase if presented else self.inspection_phase if self.inspection_phase is not None else self.motion_phase
        g.Uniform3f(loc['explosion'],0.,0.,0.)
        plan=self.display_motion_plan
        matrix=plan.matrix(index,phase) if plan and index is not None else IDENTITY
        preview = self.stage_preview if index is not None else None
        g.Uniform1f(loc['placing'], float(bool(preview)))
        if preview:
            g.UniformMatrix4fv(loc['placement'],1,0,(C.c_float*16)(*preview['matrices'][index]))
            shaft = next((s for s in preview['stretches'] if s['index'] == index), None)
            if shaft:
                g.Uniform4f(loc['stretchStart'], *shaft['origin'], shaft['span'])
                g.Uniform4f(loc['stretchAxis'], *shaft['direction'], shaft['delta'])
            else:
                g.Uniform4f(loc['stretchStart'], 0, 0, 0, 0)
        g.UniformMatrix4fv(loc['model'],1,0,(C.c_float*16)(*matrix))
        flex=plan.deformation(index,phase) if plan and index is not None else None
        if flex:
            a,b,c,d,e,f,t=flex;a=wrapped_angle(a);b=wrapped_angle(b);g.Uniform4f(loc['flexShape'],a,b,c,d);g.Uniform4f(loc['flexBody'],e,f,t,1)
            _, frame, coefficients = flex_shape(self.design, index)
            flex_frame = frame_matrix(frame) if frame is not None else IDENTITY
            g.UniformMatrix4fv(loc['flexFrame'],1,0,(C.c_float*16)(*flex_frame))
            g.Uniform4f(loc['arcFirst'],*coefficients[:4]);g.Uniform4f(loc['arcSecond'],*coefficients[4:])
        else:g.Uniform4f(loc['flexBody'],0,1,0,0)
        rope=plan.warp(index,phase) if plan and index is not None else None
        if rope:
            mode,cx,cy,ly,ry,rx,lx,ld,rdx,rdy,wx,wy=rope
            g.Uniform4f(loc['ropeShape'],mode,cx,cy,ly);g.Uniform2f(loc['ropeEnds'],ry,rx)
            g.Uniform3f(loc['ropeLeft'],lx,ld,0);g.Uniform3f(loc['ropeRight'],rdx,rdy,0);g.Uniform3f(loc['ropeWheel'],wx,wy,0)
        else:g.Uniform4f(loc['ropeShape'],0,0,0,0)
    def render_parts(self,scene):
        """Opaque surfaces establish depth before back-to-front transparency."""
        from view_navigation import rotate
        opaque=[p for p in scene.parts if p.opacity>=1.]
        translucent=[p for p in scene.parts if p.opacity<1.]
        def depth(part):
            center=part.center or scene.center
            return rotate(tuple(a-b for a,b in zip(center,self.camera_center)),self.yaw,self.tilt,self.roll)[2]
        return opaque+sorted(translucent,key=depth)

    def marker_uniforms(self, markers):
        uniform, loc = self.gl.Uniform4f, self.locations
        if markers is None or self.phase_marks == 'none':
            uniform(loc['markerPlane'], 0., 0., 0., 0.)
            return
        dot, direction = markers['dot'], markers['axis']
        uniform(loc['markerDot'], *dot[:3], dot[3] if self.phase_marks != 'lines' else 0.)
        self.gl.Uniform3f(loc['markerOrigin'], *markers['origin'])
        uniform(loc['markerEnds'], *markers['ends'])
        uniform(loc['markerDirection'], *direction[:3], direction[3] if self.phase_marks != 'dimples' else 0.)
        uniform(loc['markerPlane'], *markers['plane'])

    def render_section_cap(self, part, color):
        g,loc=self.gl,self.locations
        # Each ray through the kept half crosses an odd number of triangles
        # exactly where the plane cuts material. End-face fans already use
        # parity, so the same pass accounts for their holes and concave edges.
        g.Uniform1f(loc['section'],2.)
        g.StencilMask(1);g.Clear(0x0400);g.Enable(0x0B90);g.Disable(0x0B71)
        g.DepthMask(0);g.ColorMask(0,0,0,0)
        g.StencilFunc(0x0207,0,1);g.StencilOp(0x1E00,0x1E00,0x150A)
        g.DrawArrays(4,*part.side)
        for cap in part.caps:
            g.DrawArrays(4,*cap.fan)
        g.ColorMask(1,1,1,1);g.DepthMask(1);g.Enable(0x0B71)
        g.StencilMask(0);g.StencilFunc(0x0202,1,1);g.StencilOp(0x1E00,0x1E00,0x1E00)
        g.Uniform1f(loc['section'],3.)
        g.Uniform1f(loc['lit'],0.);g.Uniform3f(loc['color'],*(x*.85 for x in color))
        g.DrawArrays(5,0,4)
        g.Disable(0x0B90);g.Uniform1f(loc['section'],1.)

    def _visible_neighbours(self, w, h, focus, context, picking):
        """Test each neighbour against the focused surfaces, not against each other."""
        mapping = self.design.analysis['stage_chain']['part_to_stage']
        groups = {}
        for part in context:
            groups.setdefault(mapping[part.source_index], []).append(part)
        stages = tuple(groups)
        key = (w, h, self.camera_state(), self.inspector_inset, self.explosion_scale, self.motion_enabled,
               tuple(p.source_index for p in focus), tuple(p.source_index for p in context))
        previous = self._stage_mask
        now = GLib.get_monotonic_time()
        # A camera change is immediate. Only resample continuous playback at
        # intervals; a click uses the mask and pose of the presented frame.
        if (previous is None or previous[0] != key or previous[1] is not self.stage_preview
                or not picking and self.motion_phase != previous[2]
                and (not self.motion_playing or now-previous[3] >= 120_000)):
            if previous is None or previous[0][-2] != key[-2]:
                self._blocked_stages.clear()
            size, g = self._MASK_SIZE, self.gl
            with self._offscreen_target(size, size) as ready:
                if not ready:
                    self._stage_mask = None
                    return context
                # Retain the screen projection, including its aspect ratio.
                # Red establishes depth. Green and blue only test against it.
                g.Viewport(0, 0, size, size)
                g.ClearColor(0, 0, 0, 0)
                g.Clear(0x4000 | 0x0100 | 0x0400)
                # The manager can also show the two connecting shafts. They
                # stay pick-opaque but do not determine the gear's coverage.
                bodies = [p for p in focus if self.design.parts[p.source_index].bom_kind != 'interstage_shaft']
                passes = [('mask', parts) for parts in (bodies, *groups.values())]
                self._draw_groups(passes, picking=True, presented=picking)
                pixels = C.create_string_buffer(size*size*4)
                g.ReadPixels(0, 0, size, size, 0x1908, 0x1401, pixels)
            raw = pixels.raw
            # Each covered sample contributes eight set bits (unlit white).
            active = int.from_bytes(raw[::4], 'little')
            total = active.bit_count() // 8
            blocked = set()
            for channel, stage in enumerate(stages, 1):
                overlap = (active & int.from_bytes(raw[channel::4], 'little')).bit_count() // 8
                threshold = .012 if stage in self._blocked_stages else .04
                if overlap >= 3 and overlap > threshold*total:
                    blocked.add(stage)
            self._blocked_stages = blocked
            self._stage_mask = (key, self.stage_preview, self.motion_phase, now, stages, raw)
        return [p for p in context if mapping[p.source_index] not in self._blocked_stages]

    def over_neighbour(self, x, y):
        """Cursor hint only. Selection uses the full-resolution ID buffer."""
        if not self._stage_mask or not self.stage_focus or not self.stage_context:
            return False
        size = self._MASK_SIZE
        col = int(x*size/max(1, self.get_width()))
        row = size-1-int(y*size/max(1, self.get_height()))
        if not (0 <= col < size and 0 <= row < size):
            return False
        stages, raw = self._stage_mask[-2:]
        offset = 4*(row*size+col)
        return not raw[offset] and any(raw[offset+channel] and stage not in self._blocked_stages
                                       for channel, stage in enumerate(stages, 1))

    def _draw_frame(self,w,h,*,picking=False,capture=False,neighbours=False):
        g=self.gl
        # Only the main on-screen surface is composited over the window plane.
        transparent=self.workspace_plane and not (picking or capture)
        background=(0.,0.,0.) if picking or transparent else self.palette['background']
        g.Viewport(0,0,w,h);g.ClearColor(*background,float(not transparent));g.DepthMask(1);g.ColorMask(1,1,1,1);g.StencilMask(0xFF);g.Clear(0x4000|0x0100|0x0400)
        if not self.scene:return
        s=self.tooth_detail.scene if self.tooth_detail else self.scene;g.UseProgram(self.program);g.BindVertexArray(self.vao.value);g.BindBuffer(0x8892,self.vbo.value)
        if self.dirty:
            raw=s.vertices.tobytes();buf=C.create_string_buffer(raw);g.BufferData(0x8892,len(raw),buf,0x88E8)
            g.BindBuffer(0x8892,self.material_vbo.value);raw=s.materials.tobytes();buf=C.create_string_buffer(raw);g.BufferData(0x8892,len(raw),buf,0x88E8);g.BindBuffer(0x8892,self.vbo.value);self.dirty=False
        if s.materials:g.EnableVertexAttribArray(2)
        else:g.DisableVertexAttribArray(2);g.VertexAttrib3f(2,0.,0.,0.)
        loc=self.locations
        matte=transparent and not self.tooth_detail and self.inspection_phase is None
        g.Uniform1f(loc['matte'],float(matte))
        section=self.section and not self.tooth_detail
        cap_visible=section and abs(cos(self.yaw)*sin(self.tilt))>1e-6
        section_y = self.camera_target[1] if self.stage_bounds and not self.tooth_detail else s.center[1]
        g.Uniform1f(loc['section'],float(section));g.Uniform1f(loc['sectionY'],section_y)
        center = self.orbit_center if capture else self.camera_center
        g.Uniform3f(loc['center'],*center);g.Uniform2f(loc['orbit'],self.yaw,self.tilt);g.Uniform1f(loc['roll'],self.roll)
        scale=.86/self.camera_radius*self.zoom;aspect=max(w,1)/max(h,1)
        g.Uniform3f(loc['projection'],scale/max(aspect,1),scale*min(aspect,1),1/(max(self.scene.radius,s.radius)*4))
        self.motion_uniforms(None)
        g.Uniform1f(loc['edge'],0);g.Enable(0x0B71);g.DepthFunc(0x0203);g.Disable(0x0B90)
        g.Disable(0x0BE2);g.Uniform1f(loc['opacity'],1.);g.Uniform1f(loc['frontOnly'],0.)
        g.Uniform1f(loc['lit'],0);g.Uniform3f(loc['color'],*self.palette['grid'])
        if not picking:
            if not self.tooth_detail and not transparent:g.DrawArrays(1,*s.grid)
            self.rendered_phase=0. if self.tooth_detail else self.inspection_phase if self.inspection_phase is not None else self.motion_phase
        parts = [part for part in self.render_parts(s)
                 if (self.tooth_detail or self.isolated_indices is None or part.source_index in self.isolated_indices)
                 and (not picking or self.pickable_indices is None or part.source_index in self.pickable_indices)]
        context_opacity = self.context_opacity
        if self.stage_focus is not None and not self.tooth_detail:
            focus = [p for p in parts if p.source_index in self.stage_focus]
            context = [p for p in parts if p.source_index in self.stage_context] if not picking or neighbours else []
            if context and focus and not section and self.inspection_phase is None:
                context = self._visible_neighbours(w, h, focus, context, picking)
            elif not picking:
                self._stage_mask = None
            context_opacity = .23
            passes = [('opaque', context)] if picking else [('depth', context), ('context', context)]
            passes.append(('focus', focus))
        elif self.context_opacity is not None and self.selected_indices and not (section or self.tooth_detail):
            selected = set(self.selected_indices)
            context = [part for part in parts if part.source_index not in selected]
            focus = [part for part in parts if part.source_index in selected]
            # Composite only the nearest ghost surface at each pixel. The
            # selected opaque parts paint over that context at their real pose.
            passes = [('opaque', context)] if picking else [('depth', context), ('context', context)]
            passes.append(('focus', focus))
        else:
            passes = [('opaque', parts)]
        self._draw_groups(passes, picking=picking, presented=picking and neighbours, matte=matte,
                          transparent=transparent, cap_visible=cap_visible, context_opacity=context_opacity)
        g.DepthFunc(0x0203);g.ColorMask(1,1,1,1)
        g.Disable(0x0BE2);g.DepthMask(1);g.Uniform1f(loc['opacity'],1.);g.Uniform1f(loc['frontOnly'],0.)
        g.StencilMask(0xFF);g.BindVertexArray(0);g.UseProgram(0)

    def _draw_groups(self, passes, *, picking, presented=False, matte=False, transparent=False,
                     cap_visible=False, context_opacity=None):
        g, loc, exploded = self.gl, self.locations, self.explosion_scale
        for channel, (phase, group) in enumerate(passes):
            depth_only = phase == 'depth'
            ghost = phase == 'context'
            mask = phase == 'mask'
            if phase == 'focus':
                g.DepthMask(1);g.Clear(0x0100)
            g.DepthFunc(0x0202 if ghost else 0x0203)
            write_color = (channel == 0, channel == 1, channel == 2, False) if mask else (not depth_only,)*4
            g.ColorMask(*write_color)
            for part in group:
                opacity = context_opacity if ghost else 1. if picking or depth_only else part.opacity
                g.Uniform1f(loc['opacity'],opacity)
                g.Uniform1f(loc['frontOnly'],float(part.context))
                if opacity<1.:
                    g.Enable(0x0BE2)
                    if ghost or transparent:g.BlendFuncSeparate(0x0302,0x0303,1,0x0303)
                    else:g.BlendFunc(0x0302,0x0303)
                else:g.Disable(0x0BE2)
                write_depth = opacity == 1. and (not mask or channel == 0)
                g.DepthMask(write_depth)
                self.motion_uniforms(part.source_index, presented=presented)
                g.Uniform3f(loc['explosion'],*(v*exploded for v in part.explosion))
                if not (picking or depth_only):
                    self.marker_uniforms(None if self.tooth_detail else part.phase_markers)
                color=part.color if self.tooth_detail else ((1.,.42,.08) if part.source_index==self.inspection_indices[0] else (.95,.12,.65)) if part.source_index in self.inspection_indices else (.28,.32,.37) if self.inspection_phase is not None else self.palette['selection'] if part.source_index in self.selected_indices else part.color
                if matte and part.source_index not in self.selected_indices:
                    color=matte_color(self.design.parts[part.source_index], self.finish_matrix)
                    if self.stage_highlight and part.source_index in self.stage_highlight:
                        color = tuple(.52*a+.48*b for a,b in zip(color,self.palette['selection']))
                if mask:
                    color = (1., 1., 1.)
                elif picking:
                    component=part.source_index+1
                    color=tuple(((component >> shift) & 255)/255 for shift in (0,8,16))
                g.Uniform1f(loc['lit'],0 if picking else 1);g.Uniform3f(loc['color'],*color);g.Enable(0x8037);g.PolygonOffset(1,1);g.DrawArrays(4,*part.side)
                for cap in part.caps:
                    g.StencilMask(1);g.Clear(0x0400);g.Enable(0x0B90);g.Disable(0x0B71);g.DepthMask(0);g.ColorMask(0,0,0,0)
                    g.Uniform1f(loc['frontOnly'],0.)
                    g.StencilFunc(0x0207,0,1);g.StencilOp(0x1E00,0x1E00,0x150A);g.DrawArrays(4,*cap.fan)
                    g.Uniform1f(loc['frontOnly'],float(part.context))
                    g.ColorMask(*write_color);g.DepthMask(write_depth);g.Enable(0x0B71);g.StencilMask(0);g.StencilFunc(0x0202,1,1);g.StencilOp(0x1E00,0x1E00,0x1E00);g.DrawArrays(4,*cap.plane);g.Disable(0x0B90)
                g.Disable(0x8037)
                if opacity==1. and not (picking or depth_only):
                    if cap_visible:self.render_section_cap(part,color)
                    g.Uniform1f(loc['lit'],0);g.Uniform1f(loc['edge'],1);g.Uniform3f(loc['color'],*(x*.55 for x in color));g.DrawArrays(1,*part.edges);g.Uniform1f(loc['edge'],0)

    def _part_id_frame(self, *, point=None, neighbours=False):
        """Read unlit IDs from the same geometry, camera and depth ordering.

        The separate single-sampled target avoids blending neighboring IDs,
        touching GTK's displayed color buffer, or sending triangles to Python.
        Only stage navigation opts into translucent parts and the displayed
        motion pose. Ordinary component inspection stays focus-only.
        """
        if (not self.gl or self.failure or not self.scene or self.section or self.tooth_detail
                or (self.motion_enabled and self.stage_highlight is None and not neighbours)
                or self.inspection_phase is not None):
            return None
        ratio=self.get_scale_factor()
        w,h=self.get_width()*ratio,self.get_height()*ratio
        if w <= 0 or h <= 0:
            return None
        if point is not None:
            x,y=int(point[0]*ratio),h-1-int(point[1]*ratio)
            if not (0 <= x < w and 0 <= y < h):
                return None
        else:
            x=y=0
        self.make_current()
        if self.get_error():
            return None
        with self._offscreen_target(w, h) as ready:
            if not ready:
                return None
            self._draw_frame(w,h,picking=True,neighbours=neighbours)
            width,height=(1,1) if point is not None else (w,h)
            raw=C.create_string_buffer(width*height*4)
            self.gl.ReadPixels(x,y,width,height,0x1908,0x1401,raw)
            return raw.raw

    @contextmanager
    def _offscreen_target(self, w, h):
        """Single-sampled RGBA and depth/stencil, nested inside GTK or a pick."""
        g=self.gl
        viewport = (C.c_int*4)()
        g.GetIntegerv(0x0BA2, viewport)
        draw,read,renderbuffer=C.c_int(),C.c_int(),C.c_int()
        g.GetIntegerv(0x8CA6,C.byref(draw));g.GetIntegerv(0x8CAA,C.byref(read));g.GetIntegerv(0x8CA7,C.byref(renderbuffer))
        dither=g.IsEnabled(0x0BD0)
        srgb=not self.use_es and g.IsEnabled(0x8DB9)
        target=C.c_uint()
        attachments=(C.c_uint*2)()
        g.GenFramebuffers(1,C.byref(target));g.GenRenderbuffers(2,attachments)
        try:
            g.BindFramebuffer(0x8D40,target.value)
            for buffer,format_,attachment in zip(attachments,(0x8058,0x88F0),(0x8CE0,0x821A)):
                g.BindRenderbuffer(0x8D41,buffer)
                g.RenderbufferStorage(0x8D41,format_,w,h)
                g.FramebufferRenderbuffer(0x8D40,attachment,0x8D41,buffer)
            if g.CheckFramebufferStatus(0x8D40)!=0x8CD5:
                yield False
                return
            g.Disable(0x0BD0)
            if srgb:g.Disable(0x8DB9)
            yield True
        finally:
            if dither:g.Enable(0x0BD0)
            if srgb:g.Enable(0x8DB9)
            g.BindFramebuffer(0x8CA9,draw.value);g.BindFramebuffer(0x8CA8,read.value)
            g.BindRenderbuffer(0x8D41,renderbuffer.value)
            g.DeleteRenderbuffers(2,attachments);g.DeleteFramebuffers(1,C.byref(target))
            g.Viewport(*viewport)
            g.DepthMask(1);g.ColorMask(1,1,1,1);g.StencilMask(0xFF)

    def pick_component(self,x,y,*,neighbours=False):
        raw=self._part_id_frame(point=(x,y),neighbours=neighbours)
        return int.from_bytes(raw[:3],'little')-1 if raw and any(raw[:3]) else None

    def on_render(self,area,context):
        if not self.gl or self.failure:return True
        g=self.gl;ratio=self.get_scale_factor();w,h=self.get_width()*ratio,self.get_height()*ratio
        capture=bool(getattr(self,'capture_path',None) or getattr(self,'capture_callback',None))
        self._draw_frame(w,h,capture=capture)
        if not self.scene:return True
        if capture:
            callback=getattr(self,'capture_callback',None);self.capture_callback=None
            try:
                import cairo
                import io
                pixels=C.create_string_buffer(w*h*4);g.ReadPixels(0,0,w,h,0x1908,0x1401,pixels)
                if self.workspace_plane:self._draw_frame(w,h)
                if g.GetError():raise RuntimeError('OpenGL framebuffer capture failed')
                raw=framebuffer_argb32(pixels.raw,w,h)
                surface=cairo.ImageSurface.create_for_data(raw,cairo.FORMAT_ARGB32,w,h,w*4)
                if getattr(self,'capture_path',None):
                    surface.write_to_png(self.capture_path);self.capture_path=None
                if callback:
                    encoded=io.BytesIO();surface.write_to_png(encoded);callback(encoded.getvalue(),None)
            except Exception as error:
                if callback:callback(None,error)
                else:raise
        self.render_serial+=1;self.render_size=(w,h)
        return True
