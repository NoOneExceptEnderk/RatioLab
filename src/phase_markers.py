# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Place matching preview marks and blind recesses on nominal end faces."""
from copy import copy
from dataclasses import dataclass, replace
from math import cos, hypot, pi, radians, sin, sqrt

from rust_geometry import control_check
from solid_geometry import points

MODES = ('none', 'dimples', 'lines', 'both')
LINE_LENGTH_FRACTION = .75


class PhaseMarkError(ValueError):
    """The requested STEP phase marks cannot be produced."""


def step_options(kind, mode):
    """Validate the choice before a multi-format exporter starts writing."""
    if mode == 'none':
        return {}
    if kind != 'step' or mode not in MODES:
        raise PhaseMarkError('Choose a valid phase marker option for STEP export.')
    return {'phase_marks': mode}


def edges(loop):
    return zip(loop, (*loop[1:], loop[0]))


def area(loop):
    return sum(a[0]*b[1] - a[1]*b[0] for a, b in edges(loop))/2


def edge_distance(x, y, segments):
    minimum = float('inf')
    for ax, ay, dx, dy, length_sq in segments:
        t = max(0., min(1., ((x-ax)*dx+(y-ay)*dy)/length_sq))
        minimum = min(minimum, (x-ax-t*dx)**2+(y-ay-t*dy)**2)
    return minimum**.5


def segments(loops):
    return [(ax, ay, bx-ax, by-ay, (bx-ax)**2+(by-ay)**2)
            for loop in loops for (ax, ay), (bx, by) in edges(loop)
            if (ax, ay) != (bx, by)]


@dataclass(frozen=True)
class Cap:
    side: int
    z: float
    loops: list
    thickness: float
    wall_slope: float
    mesh_faces: frozenset = frozenset()


def section_cap(part, side):
    if part.stations:
        cap, neighbor = (part.stations[-1], part.stations[-2]) if side else part.stations[:2]
        thickness = abs(neighbor['z']-cap['z'])
        if thickness <= 0:
            return None
        loops = [cap['outer'], *cap['holes']]
        other = [neighbor['outer'], *neighbor['holes']]
        if list(map(len, loops)) != list(map(len, other)):
            return None
        slope = max(hypot(x-u, y-v) for a, b in zip(loops, other)
                    for (x, y), (u, v) in zip(a, b))/thickness
        return Cap(side, cap['z'], loops, thickness, slope)

    angle = radians(part.twist)
    thickness = part.width
    if part.double:
        thickness = (part.width-part.gap)/2
        thickness -= min(.15, thickness*.08, part.gap*.2)
    loops = [part.outer, *part.holes]
    if side and not part.double and angle:
        c, s = cos(angle), sin(angle)
        loops = [[(x*c-y*s, x*s+y*c) for x, y in loop]
                 if i != 1 or not part.fixed_first_bore else loop
                 for i, loop in enumerate(loops)]
    slope = max(hypot(x, y) for loop in loops for x, y in loop)*abs(angle)/part.width
    return Cap(side, part.width if side else 0., loops, thickness, slope)


def mesh_back_cap(part):
    """Recover the backing face boundary of a meshed wheel without remeshing its teeth."""
    z = min(q[2] for face in part.mesh for loop in face for q in loop)
    flat = set()
    directed = set()
    thickness = float('inf')
    slope = 0.
    for ix, face in enumerate(part.mesh):
        if ix % 1024 == 0:
            control_check()
        contact = [q for loop in face for q in loop if q[2] == z]
        inner = [q for loop in face for q in loop if q[2] > z]
        if inner:
            thickness = min(thickness, *(q[2]-z for q in inner))
            for x, y, height in inner:
                for u, v, _ in contact:
                    slope = max(slope, hypot(x-u, y-v)/(height-z))
        elif contact:
            flat.add(ix)
            for loop in face:
                for a, b in edges([p[:2] for p in loop]):
                    if (b, a) in directed:
                        directed.remove((b, a))
                    else:
                        directed.add((a, b))
    links = dict(directed)
    if not links or len(links) != len(directed):
        return None
    loops = []
    while links:
        a = min(links)
        loop = [a]
        b = links.pop(a)
        while b != a:
            loop.append(b)
            b = links.pop(b, None)
            if b is None:
                return None
        loops.append(loop)
    loops.sort(key=lambda loop: abs(area(loop)), reverse=True)
    if area(loops[0]) >= 0 or any(area(loop) <= 0 for loop in loops[1:]):
        return None
    return Cap(0, z, loops, thickness, slope, frozenset(flat))


def ray_intervals(loops, origin, direction):
    """Intersect the complete cap boundary, including bores and mounting holes."""
    ox, oy = origin
    u, v = direction
    crossings = []
    for loop in loops:
        projected = [((x-ox)*u+(y-oy)*v, (y-oy)*u-(x-ox)*v) for x, y in loop]
        for (s, t), (q, r) in edges(projected):
            if (t > 0) != (r > 0):
                crossings.append(s + (q-s)*t/(t-r))
    crossings.sort()
    return zip(crossings[::2], crossings[1::2])


@dataclass(frozen=True)
class Mark:
    cap: Cap
    center: tuple
    axis: tuple
    size: float
    depth: float
    line_origin: tuple = (0., 0.)
    line_axis: tuple = (1., 0.)
    line_spans: tuple = ()

    def offset(self, distance):
        return tuple(p+distance*d for p, d in zip(self.center, self.axis))

    @property
    def dot(self):
        return self.offset(.66*self.size), .23*self.size

    @property
    def line_width(self):
        return .15*self.size

    def preview(self, part):
        """Rest-pose coordinates in the same space as unanimated mesh vertices."""
        (dx, dy), radius = self.dot
        lx, ly = self.line_origin
        u, v = self.line_axis
        z = self.cap.z
        dot, line, along, above = points(part, [
            (dx, dy, z, 0.), (lx, ly, z, 0.),
            (lx+u, ly+v, z, 0.), (lx, ly, z+1, 0.),
        ])
        axis = tuple(a-b for a, b in zip(along, line))
        normal = tuple(a-b for a, b in zip(above, line))
        tolerance = max(.0005, max(map(abs, line))*2e-6)
        ends = tuple(value for span in self.line_spans for value in span)
        return dict(dot=(*dot, radius), origin=line, axis=(*axis, self.line_width),
                    plane=(*normal, tolerance), ends=ends+(0.,)*(4-len(ends)))

    def recess(self, mode, place):
        """One cap hole per mark, with consistently wound walls and a blind floor."""
        z = self.cap.z
        floor_z = z-self.depth if self.cap.side else z+self.depth
        loops = []
        if mode in ('dimples', 'both'):
            (x, y), r = self.dot
            loops.append([(x+r*cos(i*pi/16), y+r*sin(i*pi/16)) for i in range(32)])
        if mode in ('lines', 'both'):
            x, y = self.line_origin
            u, v = self.line_axis
            r = self.line_width
            for low, high in self.line_spans:
                loops.append([
                    (x+(end+r*cos(a))*u-r*sin(a)*v,
                     y+(end+r*cos(a))*v+r*sin(a)*u)
                    for end, start in ((high, -pi/2), (low, pi/2))
                    for a in (start+i*pi/12 for i in range(13))
                ])
        if self.cap.side:
            loops = [loop[::-1] for loop in loops]
        mouths, faces = [], []
        for loop in loops:
            locations = place([(*xy, level, 0.) for level in (z, floor_z) for xy in loop])
            mouth, floor = locations[:len(loop)], locations[len(loop):]
            mouths.append(mouth)
            faces.append([floor[::-1]])
            for i in range(len(mouth)):
                j = (i+1) % len(mouth)
                faces.append([[mouth[j], mouth[i], floor[i], floor[j]]])
        return dict(cap=self.cap.side, mouths=mouths, faces=faces)


def clear_spans(loops, origin, axis, clearance, extent, exclusions):
    """Fit the slot spine in material with room for its walls and blind floor."""
    cx, cy = origin
    u, v = axis
    blocked = list(exclusions)
    for loop in loops:
        projected = [((x-cx)*u+(y-cy)*v, (y-cy)*u-(x-cx)*v) for x, y in loop]
        for (a, b), (c, d) in edges(projected):
            if min(b, d) > clearance or max(b, d) < -clearance:
                continue
            if b != d:
                low, high = sorted(((-clearance-b)/(d-b), (clearance-b)/(d-b)))
                x0, x1 = a+(c-a)*max(low, 0.), a+(c-a)*min(high, 1.)
            else:
                x0, x1 = a, c
            # The expanded projection covers every boundary point that could
            # touch the slot or move into it between the cap and the floor.
            blocked.append((min(x0, x1)-clearance, max(x0, x1)+clearance))
    blocked.sort()
    for start, end in ray_intervals(loops, origin, axis):
        start, end = max(start, -extent), min(end, extent)
        for low, high in blocked:
            if high <= start:
                continue
            if low >= end or start >= end:
                break
            if low > start:
                yield start, low
            start = high
        if start < end:
            yield start, end


def center_line(mark, origin, root, inner_radius, span):
    if mark is None:
        return None
    width = mark.line_width
    gap = .10*mark.size
    clearance = width + gap + mark.cap.wall_slope*mark.depth
    extent = root-clearance
    target = LINE_LENGTH_FRACTION*span/2-width
    # A transverse diameter leaves the dimple clear. The rack uses its travel axis.
    axis = (1., 0.) if root == float('inf') else (-mark.axis[1], mark.axis[0])
    u, v = axis
    exclusions = []
    if inner_radius:
        exclusions.append((-inner_radius-clearance, inner_radius+clearance))
    (x, y), dot_radius = mark.dot
    x, y = x-origin[0], y-origin[1]
    keepout = dot_radius + width + gap
    across = abs(y*u-x*v)
    if across < keepout:
        along = x*u+y*v
        delta = sqrt(keepout**2-across**2)
        exclusions.append((along-delta, along+delta))
    runs = tuple(clear_spans(mark.cap.loops, origin, axis, clearance, extent, exclusions))

    # Retain a single centered groove across solid stock. Around a bore, fit
    # one span per side and keep the same diameter through the empty center.
    half = max((min(-lo, hi, target) for lo, hi in runs), default=0.)
    line = []
    if half >= gap:
        line.append((-half, half))
    else:
        # A large bore may extend beyond the nominal target. Use the rim
        # stock on that diameter if there is no usable run within the target.
        def choose_spans(rows):
            candidates = [(max(lo, width+gap), hi) for lo, hi in rows]
            preferred = [(lo, min(hi, target)) for lo, hi in candidates]
            for options in (preferred, candidates):
                best = max(options, key=lambda row: row[1]-row[0], default=(0., 0.))
                if best[1]-best[0] >= gap:
                    return best
            return None
        left = choose_spans([(-hi, -lo) for lo, hi in runs])
        right = choose_spans(runs)
        if left:
            line.append((-left[1], -left[0]))
        if right:
            line.append(right)
    return replace(mark, line_origin=origin, line_axis=axis, line_spans=tuple(line))


def fit_mark(part, cap):
    if cap is None:
        return None
    outer, *holes = cap.loops
    boundary = segments(cap.loops)
    outer_radius = max(hypot(x, y) for x, y in outer)
    target = min(4.5, max(.5, .115*outer_radius))
    span = 2*outer_radius
    if part.port.get('velocity_mm_s') is not None:
        # Full back of the rack, away from either end of its travel direction.
        bounds = [(min(axis), max(axis)) for axis in zip(*outer)]
        origin = tuple((lo+hi)/2 for lo, hi in bounds)
        span = bounds[0][1]-bounds[0][0]
        root, inner_radius = float('inf'), 0.
    else:
        origin = (0., 0.)
        root = edge_distance(*origin, segments([outer]))
        inner_radius = max(hypot(x, y) for x, y in holes[0]) if part.internal and holes else 0.
    best = None
    for step in range(12):
        control_check()
        direction = cos(step*pi/6), sin(step*pi/6)
        for a, b in ray_intervals(cap.loops, origin, direction):
            low, high = max(a, inner_radius), min(b, root)
            if high-low < .4:
                continue
            distance = (low+high)/2
            center = tuple(q+distance*d for q, d in zip(origin, direction))
            clearance = min((high-low)/2, edge_distance(*center, boundary))
            # All cutter points lie inside this clearance disk even at the
            # floor, after allowing for the largest adjacent wall displacement.
            safe_extent = .85*clearance/(1+.20*cap.wall_slope)
            size = min(target, safe_extent)
            depth = min(.36, .20*size, .45*cap.thickness)
            if size >= .24 and depth >= .012 and (best is None or size > best.size):
                best = Mark(cap, center, direction, size, depth)
            if best is not None and best.size >= target:
                return center_line(best, origin, root, inner_radius, span)
    return center_line(best, origin, root, inner_radius, span)


def for_part(part):
    if part.role != 'gear' or part.procurement or part.bom_kind in ('output_pin', 'output_pin_sleeve'):
        return None
    if part.mesh:
        return fit_mark(part, mesh_back_cap(part))
    # Prefer the face seen from local +Z. The opposite end can have more
    # material, for example where a hollow cup has a solid diaphragm.
    top = fit_mark(part, section_cap(part, 1))
    if top is not None and top.size >= .65:
        return top
    bottom = fit_mark(part, section_cap(part, 0))
    return bottom if bottom is not None and (top is None or bottom.size > top.size) else top


def with_recesses(design, mode):
    """Decorate an export snapshot only, retaining component and recipe identity."""
    if mode == 'none':
        return design
    if mode not in MODES:
        raise PhaseMarkError('Choose a valid phase marker option for STEP export.')
    from rust_geometry import call
    if not call('capabilities').get('end_recesses'):
        raise PhaseMarkError('The geometry engine must be rebuilt to export phase markers.')

    result = copy(design)
    result.parts = []
    count = 0
    for part in design.parts:
        mark = for_part(part)
        if mark is not None and (mode != 'lines' or mark.line_spans):
            count += 1
            if mark.cap.mesh_faces:
                patch = mark.recess(mode, lambda rows: [row[:3] for row in rows])
                cap = [[(x, y, mark.cap.z) for x, y in loop] for loop in mark.cap.loops]
                mesh = [face for i, face in enumerate(part.mesh) if i not in mark.cap.mesh_faces]
                part = replace(part, mesh=[*mesh, [*cap, *patch['mouths']], *patch['faces']])
            else:
                part = replace(part, end_recess=mark.recess(mode, lambda rows: points(part, rows)))
        result.parts.append(part)
    if not count:
        raise PhaseMarkError('The exported components have no suitable flat face for phase markers.')
    return result
