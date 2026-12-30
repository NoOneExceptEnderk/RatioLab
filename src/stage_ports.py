# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Nominal axial shaft seats for ordinary coaxial and eccentric stages."""
from math import hypot, sqrt

from geometry import Part, VARIANTS, circle, circle_info
from kinematics import prepare
from special_drives import round_loop

FAMILIES = ('cycloidal', 'harmonic', 'wolfrom')
_AXIAL_GAP = 0.25  # Free axial space before an annular neck closes into a web.
_RADIAL_GAP = 0.05
_MIN_WALL = 0.5
_SAMPLED_BORE_GAP = 0.001  # mm radially beyond the facet error; not a fit class.
_TOL = 1e-8


def eligible(family, parameters):
    """Raise for unsupported drafts; geometric route checks follow generation."""
    if family not in FAMILIES:
        raise ValueError('This family has no coaxial stage-port adapter.')
    if parameters.get('variant', next(iter(VARIANTS[family]))) not in VARIANTS[family]:
        raise ValueError('Choose an ordinary variant for the rotary stage.')
    if any(parameters.get(f'{role}_shaft_profile', 'standard') != 'standard'
           for role in ('input', 'output')):
        raise ValueError('Stage chains require circular shaft connections.')
    scheme = prepare(family, parameters)['io_scheme']
    if family == 'cycloidal' and 'eccentric' in scheme.split('_')[:2]:
        construction = parameters.get('eccentric_design', 'integral')
        if construction not in ('standard', 'integral'):
            raise ValueError('A moving eccentric requires a round seat or the integral shaft; '
                             'shaped cam bores and the printed bolt stack have no circular chain seat.')


def _round_radius(loop, center=(0, 0)):
    fitted = circle_info(loop)
    if fitted and hypot(fitted[0]+center[0], fitted[1]+center[1]) < _TOL:
        return fitted[2]
    return None


def _outer_radius(loop, center=(0, 0)):
    return max(hypot(x+center[0], y+center[1]) for x, y in loop)


def _face(part, side):
    if part.frame or part.axis_x or part.center != (0, 0):
        raise ValueError(f'{part.name} has no supported coaxial attachment face.')
    if part.mesh:
        z = 0 if side < 0 else part.width
        faces = [[[(x, y) for x, y, _ in loop] for loop in face]
                 for face in part.mesh
                 if all(abs(w-z) < _TOL for loop in face for _, _, w in loop)]
        if not faces:
            raise ValueError(f'{part.name} has no planar coaxial attachment face.')
        # A hollow ring's back pocket splits the end face into two annuli.
        # The outer seating rim stays clear of the flexspline.
        outer, *holes = max(faces, key=lambda face: _outer_radius(face[0]))
        return outer, holes
    if part.stations:
        station = part.stations[0 if side < 0 else -1]
        return station['outer'], station['holes']
    # Twisting a centered profile doesn't change its radial dimensions.
    return part.outer, part.holes


def _bore(part):
    """Exact concentric cylindrical bore throughout the complete part."""
    stations = part.stations or [dict(holes=part.holes)]
    radii = [next((r for loop in s['holes']
                   if (r := _round_radius(loop, part.center)) is not None), None)
             for s in stations]
    if radii[0] and all(r and abs(r-radii[0]) < _TOL for r in radii):
        return radii[0]
    return None


def _hole_clearance(loop, center, *, sampled=False):
    """Radius of a centered disk contained by a nominal opening."""
    if not sampled and (fit := circle_info(loop)):
        x, y, radius = fit
        return max(0, radius-hypot(x+center[0], y+center[1]))
    points = [(x+center[0], y+center[1]) for x, y in loop]
    inside = False
    distance = float('inf')
    for (x, y), (a, b) in zip(points, points[1:]+points[:1]):
        dx, dy = a-x, b-y
        if (y > 0) != (b > 0) and x-y*dx/dy > 0:
            inside = not inside
        square = dx*dx+dy*dy
        along = min(1, max(0, -(x*dx+y*dy)/square)) if square else 0
        distance = min(distance, hypot(x+along*dx, y+along*dy))
    return distance if inside else 0


def _bore_clearance(part):
    """Conservative clearance through the part at its centered axis."""
    stations = part.stations or [dict(holes=part.holes)]
    return min(max((_hole_clearance(hole, part.center) for hole in s['holes']), default=0)
               for s in stations)


def _envelope(part):
    """Conservative axial/radial bounds around Z, including an off-axis orbit."""
    if part.mesh or part.frame or part.axis_x:
        raise ValueError(f'{part.name} has no supported coaxial clearance envelope.')
    if part.name.startswith('Flexspline'):
        # A convex blend of the circular reference and the ellipse plus its
        # normal offset is bounded by the same blend of their radial bounds.
        from wave_geometry import material_vertices
        mapping = part.profile_metadata['wave_mapping']
        a, b = mapping['ellipse_axes_mm']
        pitch = mapping['pitch_radius_mm']
        # E·n >= b, where E is on the ellipse and n is its unit outer normal.
        # For an inward offset d, |E+d*n|² <= a²+2*b*d+d².
        outer = max((1-weight)*(pitch+offset) + weight*(
                        a+offset if offset >= 0 else sqrt(a*a+2*b*offset+offset*offset))
                    for _, offset, weight in material_vertices(part).values())
        return 0, outer
    outlines = [s['outer'] for s in part.stations] if part.stations else [part.outer]
    center = hypot(*part.center)
    local_outer = max(_outer_radius(loop) for loop in outlines)
    outer = center + local_outer
    # Off-axis gears, pins and bolts preserve their radial centre distance in
    # all of these ordinary mechanisms. A central through bore is also clear.
    clearance = _bore(part) if part.twist or part.double else _bore_clearance(part)
    inner = max(0, center-local_outer, clearance or 0)
    return inner, outer


def _terminal(part, side):
    return part.z + (part.width if side > 0 else 0)


def _span(part, low, high):
    return max(part.z, low) < min(part.z + part.width, high) - _TOL


def _obstacles(parts, start, end):
    low, high = sorted((start, end))
    for part in parts:
        if _span(part, low, high):
            inner, outer = _envelope(part)
            yield part.name, inner, outer


def _piece(name, tag, start, end, outer, inner=0):
    kind = 'stage_shaft' if name.endswith('_Shaft') else 'stage_coupling'
    return Part(name, circle(outer) if kind == 'stage_shaft' else round_loop(outer),
                [circle(inner)] if inner else [],
                width=abs(end-start), z=min(start, end), role='support',
                color=(.65, .72, .8), port=dict(tag), bom_kind=kind)


def _shaft(name, tag, start, end, radius, obstacles):
    for blocker, inner, _ in _obstacles(obstacles, start, end):
        if radius > inner + _TOL:
            raise ValueError(f'{name} has no clear shaft seat through {blocker}.')
    return _piece(name, tag, start, end, radius)


def _receiver(name, tag, parts, anchor, side, radius, *, annular):
    """Seat on a rigid face, wrapping any internal obstruction before closing."""
    contact = _terminal(anchor, side)
    outer, holes = _face(anchor, side)
    if not annular:
        # Separate solid foot and bored socket: the shaft stop is outside the
        # intact parent. The foot can overhang the parent face, never enter it.
        face_r = _round_radius(outer) or min(hypot(x, y) for x, y in outer)
        wall = max(radius + 1, min(face_r, 1.5*radius))
        for hole in holes:
            fit = circle_info(hole)
            if not fit:
                raise ValueError(f'{anchor.name} has an unsupported attachment face opening.')
            x, y, hole_radius = fit
            wall = min(wall, hypot(x, y)-hole_radius-_RADIAL_GAP)
        if face_r <= _MIN_WALL or wall-radius < _MIN_WALL:
            raise ValueError(f'{anchor.name} has no solid attachment face for a coaxial socket.')
        end = contact + side*_MIN_WALL
        fit_end = end + side*max(2, radius)
        for blocker, inner, _ in _obstacles(parts, contact, fit_end):
            if wall > inner - _RADIAL_GAP:
                raise ValueError(f'{anchor.name} has no clear socket route through {blocker}.')
        foot = _piece(name+'_Foot', tag, contact, end, wall)
        socket = _piece(name+'_Seat', tag, end, fit_end, wall, radius)
        return [foot, socket], end, fit_end

    if not holes:
        raise ValueError(f'{anchor.name} has no continuous annular attachment face.')
    inner = max(radius+_MIN_WALL, _outer_radius(holes[0])+_RADIAL_GAP)
    # Flanges may carry off-axis bolt holes: use only the uninterrupted band
    # between their innermost edge and the center opening.
    outside = _round_radius(outer) or min(hypot(x, y) for x, y in outer)
    for hole in holes[1:]:
        fitted = circle_info(hole)
        if not fitted:
            raise ValueError(f'{anchor.name} has an unsupported attachment face opening.')
        outside = min(outside, hypot(*fitted[:2])-fitted[2]-_RADIAL_GAP)
    end = side*(max(side*_terminal(p, side) for p in parts) + _AXIAL_GAP)
    limiting = anchor.name
    for blocker, _, outer_radius in _obstacles(parts, contact, end):
        if outer_radius+_RADIAL_GAP > inner:
            inner = outer_radius+_RADIAL_GAP
            limiting = blocker
    if outside-inner < _MIN_WALL:
        raise ValueError(f'{anchor.name} has no clear annular adapter route past {limiting}.')
    close = end + side*max(2, radius)
    neck = _piece(name+'_Neck', tag, contact, end, outside, inner)
    web = _piece(name+'_Seat', tag, end, close, outside, radius)
    return [neck, web], end, close


def _hat_radius(anchor, side, diaphragm):
    """Keep the preferred radius only where the actual rigid opening allows it."""
    _, holes = _face(anchor, side)
    if not holes or (opening := _hole_clearance(holes[0], (0, 0), sampled=True)) <= _TOL:
        raise ValueError(f'{anchor.name} has no centered opening for the hat adapter.')
    return min(2*diaphragm, opening)


def _layout(child, names, member, mate):
    """Return rigid attachment, seat side and a dimensional construction."""
    v = child.values
    if child.family == 'wolfrom':
        if member == 'sun':
            return names['Shaft_input'], -1, 'shaft', None
        return names['Ring_output'], 1, 'annular', v['bore']/2
    if child.family == 'cycloidal':
        if member == 'eccentric':
            if v['eccentric_design'] == 'integral':
                anchor = names[child.analysis['eccentric_connection']['part']]
                return anchor, -1, 'socket', v['input_shaft']/2
            return names['Eccentric_1'], -1, 'cams', None
        if member == 'output':
            anchor = names.get('Flange_output') or names['Flange_pincarrier']
            return anchor, 1, 'bore', None
        side = 1 if mate == 'eccentric' else -1
        anchor = (names.get('Attachment_ring_Flange') if side < 0 else None)
        return anchor or names['Ring_pin_carrier'], side, 'annular', v['output_shaft']/2

    if member == 'wave':
        cam = names['Generator_wave_prescribed']
        if anchor := names.get('Attachment_wave_Flange'):
            hub = names['Attachment_wave_Hub']
            return anchor, 1, 'socket', _round_radius(hub.outer)
        if _bore(cam):
            return cam, 1, 'wave_bore', None
        return cam, 1, 'socket', min(hypot(x, y) for x, y in cam.outer)/4
    if member == 'flex':
        flex = next(p for p in names.values() if p.name.startswith('Flexspline'))
        anchor = names.get('Attachment_flex_Flange', flex)
        if v['variant'] == 'hat':
            return anchor, -1, 'annular', _hat_radius(anchor, -1, v['diaphragm'])
        return anchor, -1, 'bore' if anchor is not flex else 'diaphragm', None
    side = -1 if mate == 'wave' else 1
    ring = names['Circular_spline_generated']
    anchor = names.get('Attachment_circular_Flange', ring) if side > 0 else ring
    radius = (v['output_bore']/2 if 'output_bore' in v else
              _hat_radius(anchor, side, v['diaphragm']))
    return anchor, side, 'annular', radius


def _fit(parts, anchor, side, construction, size, tag):
    extension = 8.0
    name = f"Stage_{tag['member']}"
    if construction == 'shaft':
        outer, holes = _face(anchor, side)
        radius = _round_radius(outer)
        if (radius is None or holes or anchor.mesh or anchor.stations or anchor.machining
                or anchor.twist or anchor.double):
            raise ValueError(f'{anchor.name} is not a replaceable cylindrical shaft.')
        return [], anchor, radius
    if construction in ('annular', 'socket'):
        sleeves, start, end = _receiver(name, tag, parts, anchor, side, size,
                                        annular=construction == 'annular')
        shaft = _shaft(name+'_Shaft', tag, start, end + side*extension, size, parts)
        return sleeves, shaft, size

    contact = _terminal(anchor, side)
    depth = anchor.width
    if construction == 'diaphragm':
        # The lower rigid station, before the change of bore into the cup.
        radius = _round_radius(_face(anchor, side)[1][0])
        depth = anchor.profile_metadata['wave_mapping']['diaphragm_mm']
    else:
        radius = _bore(anchor)
    engaged = [anchor]
    if construction == 'cams':
        engaged = [p for p in parts if p.name in ('Eccentric_1', 'Eccentric_2')]
        if not radius or any(not (r := _bore(p)) or abs(r-radius) > _TOL for p in engaged):
            raise ValueError('Eccentric cams require one common round through bore.')
        depth = max(p.z+p.width for p in engaged)-contact
    elif construction == 'wave_bore':
        # The validated envelope nests the bearing, flex wall and circular
        # spline outside the cam. The ring collar/pocket leaves this nesting
        # intact. The cam bore stays inside them throughout the cam span.
        engaged.extend(p for p in parts
                       if (p.name.startswith('Flexspline') or
                           p.name in ('Bearing_wave_envelope', 'Circular_spline_generated'))
                       and _terminal(p, 1) <= contact + _TOL)
    if not radius:
        raise ValueError(f'{anchor.name} has no supported positive circular bore.')
    if construction in ('diaphragm', 'wave_bore'):
        # STEP exports the shaft as a cylinder but these harmonic bores as
        # planar facets. Fit the full cylinder inside the engaged sections;
        # surface quality changes do not resample these explicit stations.
        stations = [s for s in anchor.stations if s['z'] <= depth + _TOL]
        opening = min(max((_hole_clearance(hole, anchor.center, sampled=True)
                           for hole in s['holes']), default=0) for s in stations)
        radius = min(radius, opening-_SAMPLED_BORE_GAP)
        if radius <= _TOL:
            raise ValueError(f'{anchor.name} has no clearance for a cylindrical STEP shaft.')
    shaft = _shaft(name+'_Shaft', tag, contact-side*depth, contact+side*extension, radius,
                   [p for p in parts if all(p is not mate for mate in engaged)])
    return [], shaft, radius


def ports(child):
    """Add nominal stage-only parts and return ({input, output}, shaft indices).

    Invoke on the ordinary generated child before extracting motion. An input
    travels inward, an output outward; both spin rates remain in local +Z.
    """
    eligible(child.family, child.values)
    if child.family == 'cycloidal':
        # The ordinary generator can skip requested hardware. Check its
        # actual output parts and the machining left by the omitted shaft.
        has_hardware = any(p.name.startswith(('Shaft_output_Key', 'Retainer_output_', 'Shim_output'))
                           for p in child.parts)
        has_machining = any(row['member'] == 'output' and row.get('machining')
                            for row in child.analysis.get('external_shafts', []))
        if has_hardware or has_machining:
            raise ValueError('Cycloidal output shaft hardware requires its original machined shaft. '
                             'Disable generated keys, retaining rings and shims for a stage chain.')
    if 'stage_ports' not in child.analysis:
        names = {p.name: p for p in child.parts}
        q = child.analysis['kinematics']['stage_results'][0]
        parts, records, requirements = list(child.parts), {}, []
        for role, other in (('input', 'output'), ('output', 'input')):
            member = q[role]
            anchor, side, construction, radius = _layout(child, names, member, q[other])
            tag = dict(stage=1, member=member, role=role, rpm=q['rates_rpm'][member])
            coupling, shaft, radius = _fit(parts, anchor, side, construction, radius, tag)
            parts.extend(coupling)
            if shaft is not anchor:
                parts.append(shaft)
            attachment = anchor.name
            if child.family == 'harmonic' and member == 'flex':
                attachment = next(p.name for p in names.values() if p.name.startswith('Flexspline'))
            records[role] = dict(member=member, attachment=attachment, anchor=anchor.name,
                                 coupling_parts=[p.name for p in coupling], shaft=shaft.name,
                                 side=side, radius_mm=radius, shaft_length_mm=shaft.width)
            requirements.append(f'{role.capitalize()} connection at {attachment}: '
                                f'Ø {2*radius:g} mm nominal rotary seat; define torque transfer, '
                                'fasteners, fit and axial retention in CAD.')
        child.parts[:] = parts
        child.analysis['stage_ports'] = records
        child.requirements.extend(requirements)
    result, shafts = {}, {}
    indices = {part.name: i for i, part in enumerate(child.parts)}
    for role, record in child.analysis['stage_ports'].items():
        i = shafts[role] = indices[record['shaft']]
        shaft, side = child.parts[i], record['side']
        travel = side if role == 'output' else -side
        result[role] = dict(origin=[0, 0, _terminal(shaft, side)], direction=[0, 0, travel],
                            transverse=[1, 0, 0], inside_mm=shaft.width,
                            radius_mm=record['radius_mm'], speed_sign=travel)
    return result, shafts
