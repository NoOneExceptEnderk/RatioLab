# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Body details outside the working profiles of non-core families.

The nominal builders retain the signed motion and working surfaces (references
in docs/technical/variants.md). These edits use local millimetres: the positive
axial direction is the Part frame's +Z, including for the crossed-axis pairs.
"""
from copy import copy
from dataclasses import replace
from math import atan2, hypot, pi, sin, tau

from construction_core import _carrier_outline, _radius, _sector, _xy
from construction_core import _at, _wall_faces as _walls
from geometry import Part, circle, circle_info
from parameter_errors import ParameterError
from shaft_connections import _edge_radius, profile_key, targets
from solid_geometry import faces, rings
from special_drives import round_loop


def _fail(part, message, *fields):
    raise ParameterError('construction.space', ('construction_preset', *fields),
                         f'{part.name}: {message}')


def _part(design, name):
    return next(p for p in design.parts if p.name == name)


def _edit(design, part, new):
    design.parts[design.parts.index(part)] = new


def _wall(design):
    return max(.55, min(1.35, design.values['module']*.45))


def _local(part):
    return replace(part, z=0., center=(0., 0.), frame=(), axis_x=False)


def _station(z, outer, holes):
    return dict(z=z, outer=outer, holes=holes)


def _sections(part):
    if part.stations:
        return part.stations
    return [_station(outer[0][2], [(x, y) for x, y, _ in outer],
                     [[(x, y) for x, y, _ in loop[::-1]] for loop in holes])
            for outer, *holes in rings(_local(part))]


def _drill(part, inner, outer, wall, count=6):
    """Nominal axial clearance holes in an annular land."""
    pitch = (inner+outer)/2
    radius = min((outer-inner)/2-wall, 2.5*wall, pitch*sin(pi/count)-wall)
    if radius < wall*.55:
        _fail(part, 'No room for mounting holes and their ligaments.', 'module', 'rim')
    return [circle(radius, 48, _xy(pitch, tau*i/count)) for i in range(count)]


def _annular_end(mesh, cap, length, outline, opening, holes):
    """Replace one cap of a positively oriented shell by an annular collar."""
    old_outer, old_inner = cap
    z = old_outer[0][2]
    lower = length < 0
    outer = _at(outline[::-1] if lower else outline, z)
    inner = _at(opening if lower else opening[::-1], z)
    end = z+length
    outer_end = [(x, y, end) for x, y, _ in outer]
    inner_end = [(x, y, end) for x, y, _ in inner]
    mesh.append([inner[::-1], old_inner])
    starts = [_at(h if lower else h[::-1], z) for h in holes]
    ends = [[(x, y, end) for x, y, _ in loop] for loop in starts]
    # An overhang with fixing holes faces back toward the original body.
    mesh.append([outer[::-1], old_outer, *[h[::-1] for h in starts]]
                if holes else [old_outer, outer[::-1]])
    mesh.extend([[outer_end, inner_end, *ends], *_walls(outer, outer_end),
                 *_walls(inner, inner_end)])
    for start, finish in zip(starts, ends):
        mesh.extend(_walls(start, finish))


def _shift_mesh(mesh, dz):
    return [[[(x, y, z+dz) for x, y, z in loop] for loop in face] for face in mesh]


def _ring(design, preset):
    internal = design.family == 'internal'
    part = _part(design, 'Ring_output' if internal else 'Circular_spline_generated')
    rows = _sections(part)
    cut = max(_radius(s['holes'][0]) for s in rows)
    outside = min(_edge_radius(s['outer']) for s in rows)
    wall = _wall(design)
    if preset == 'drilled':
        holes = _drill(part, cut, outside, wall*.72)
        _edit(design, part, replace(part, holes=[*part.holes, *holes], stations=[
            _station(s['z'], s['outer'], [*s['holes'], *holes]) for s in rows]))
        design.requirements.append('Ring fixing holes are nominal through-holes. Define mounting and retention in CAD.')
        return
    if preset == 'hollow':
        # A back pocket leaves the tooth wall, outer locating rim and upper
        # mounting face intact. Its open mouth can be printed without trapping
        # material in an enclosed void.
        pocket_inner, pocket_outer = cut+wall, outside-wall
        depth = part.width*.45
        if pocket_outer-pocket_inner < wall or depth < .35:
            _fail(part, 'Insufficient circular spline wall for an annular back pocket.', 'rim', 'width')
        mesh = faces(_local(part))
        cap = mesh.pop(-2)
        _recess_cap(mesh, cap, pocket_inner, pocket_outer, depth, lower=True)
        _edit(design, part, _with_mesh(part, mesh))
        return
    # Keep the original upper face available for the automatic coaxial mount.
    # The collar never protrudes radially inward of the sampled tooth root.
    inside = cut+wall*.35
    peak = _radius(part.outer)
    flanged = preset == 'flanged'
    radius = peak+4*wall if flanged else outside-(wall*.65 if internal else wall*.14)
    if radius-inside < wall or abs(radius-outside) < .02:
        _fail(part, 'Insufficient wall for an axial ring collar.', 'rim', 'width')
    length = min(part.width*.36, 3.5*wall)
    if not internal:
        # A short hat can have a wide rigid flange directly below the teeth.
        # Keep the collar above that plane throughout the flexspline's motion.
        v = design.values
        length = min(length, v['cup_length']-v['diaphragm']-.25*wall)
    if internal:
        from bushings import selected as selected_bushing
        v = design.values
        pinion = _part(design, 'Pinion_input')
        distance = hypot(*pinion.center)
        if v['bearing_mode'] == 'shaft':
            from catalog import selected
            b = selected(v)
            block = (b.D+v['seat_allowance'])/2+max(3, v['shoulder'])
            if length > 2 and distance+block >= inside-wall*.2:
                _fail(part, 'The ring collar would overlap the catalog pinion bearing block.', 'bearing', 'rim')
        bushing = selected_bushing(v, 'shaft_bushing')
        if bushing and length > .5 and distance+bushing.D/2+3 >= inside-wall*.2:
            _fail(part, 'The ring collar would overlap the pinion bushing block.', 'shaft_bushing', 'rim')
    mesh = faces(_local(part))
    cap, upper = mesh[-2:]
    mesh = mesh[:-2] + [upper]
    holes = _drill(part, peak, radius, wall*.8) if flanged else []
    _annular_end(mesh, cap, -length, round_loop(radius), round_loop(inside), holes)
    _edit(design, part, _with_mesh(part, mesh, lower=length))
    design.requirements.append('The lower ring collar provides a nominal locating surface; define its fit and axial retention.')


def _pin_seats(part):
    return [((x, y), r) for hole in part.holes[1:] for x, y, r in [circle_info(hole)]]


def _skeleton(part, seats, wall):
    center = _radius(part.holes[0])
    inner = center+1.3*wall
    outer = min(hypot(*xy)-r-wall for xy, r in seats)
    sweep = tau/len(seats)
    if outer-inner < 1.65*wall or 2*inner*sin(sweep*.16) < wall:
        _fail(part, 'Insufficient material for carrier windows.', 'bore', 'plate')
    return [_sector(inner, outer, sweep*(i+.5), sweep*.68) for i in range(len(seats))]


def _cycloidal(design, preset):
    v = design.values
    flange = _part(design, 'Flange_output')
    seats = _pin_seats(flange)
    wall = max(.55, min(1., flange.width*.23))
    lower_z = None
    if preset == 'lobed':
        outline = _carrier_outline(flange, flange, seats, preset, _radius(flange.holes[0]), wall)
        _edit(design, flange, replace(flange, outer=outline))
    elif preset == 'skeleton':
        _edit(design, flange, replace(flange, holes=[*flange.holes, *_skeleton(flange, seats, wall)]))
    else:
        t, gap = flange.width, v['assembly_clearance']
        # This plate rides on the output pins around the independently moving
        # input shaft. Use the actual shaft radius and a positive running gap.
        bore = v['input_shaft']/2+max(gap, .2)
        if any(hypot(*xy)-radius < bore+wall for xy, radius in seats):
            _fail(flange, 'The second support leaves insufficient wall at the pin seats.', 'input_shaft', 'output_radius')
        low = replace(flange, name='Flange_output_lower', z=-gap-t,
                      holes=[round_loop(bore), *flange.holes[1:]], bom_kind='cycloidal_pin_support',
                      manufacturing=dict(description='Lower cycloidal pin support',
                                         dimensions=f'Ø{2*_radius(flange.outer):.9g} × {t:.9g} mm · bore Ø{2*bore:.9g}'))
        design.parts.append(low)
        lower_z = low.z
        design.requirements.append('Both flanges support the extended pin journals. Define pin retention and assembly access on each side.')
    for i, (xy, _) in enumerate(seats, 1):
        p = _part(design, f'Pin_output_{i}')
        # Match the actual seat polygon to avoid a faceted interference
        # between equal nominal diameters with different sample counts.
        seat = [(x-xy[0], y-xy[1]) for x, y in flange.holes[i]]
        z = p.z if lower_z is None else lower_z
        _edit(design, p, replace(p, outer=seat, width=p.width+p.z-z, z=z))


def _wolfrom(design, preset):
    lower, upper = (_part(design, 'Carrier_'+side) for side in ('lower', 'upper'))
    seats = _pin_seats(upper)
    v = design.values
    wall = max(.45, min(.9, upper.width*.24))
    for i, hole in enumerate(upper.holes[1:], 1):
        p = _part(design, f'Carrier_pin_{i}')
        x, y = p.center
        _edit(design, p, replace(p, outer=[(a-x, b-y) for a, b in hole]))
    if preset == 'lobed':
        outline = _carrier_outline(lower, upper, seats, preset, _radius(upper.holes[0]), wall)
        for plate in (lower, upper):
            _edit(design, plate, replace(plate, outer=outline))
        return
    if preset == 'skeleton':
        windows = _skeleton(upper, seats, wall)
        for plate in (lower, upper):
            _edit(design, plate, replace(plate, holes=[*plate.holes, *windows]))
        return

    fixed, output = (_part(design, 'Ring_'+name) for name in ('fixed', 'output'))
    planets = [p for p in design.parts if p.name.startswith('Compound_') and '_rim' in p.name]
    sun = _part(design, 'Sun_input')
    count = len(seats)
    journal = max(.6, min(1.3, upper.width*.39))
    shoulder = journal+wall*.55
    gap = v['assembly_clearance']
    available = min(_edge_radius(upper.outer)-journal-wall,
                    *(_edge_radius(r.holes[0])-shoulder-gap for r in (fixed, output)))
    minimum = max(_radius(sun.outer)+shoulder+gap, _radius(upper.holes[0])+journal+wall)
    centers = None
    x, y = seats[0][0]
    phase = atan2(y, x)
    for i in range(33):
        radius = available-(available-minimum)*i/32
        if radius <= minimum or 2*radius*sin(pi/count) <= 2*shoulder+gap:
            break
        trial = [_xy(radius, phase+tau*(j+.5)/count) for j in range(count)]
        if all(hypot(x-p.center[0], y-p.center[1]) > _radius(p.outer)+shoulder+gap
               for x, y in trial for p in planets) and all(
                   hypot(x-cx, y-cy) > journal+r+wall
                   for x, y in trial for (cx, cy), r in seats):
            centers = trial
            break
    if centers is None:
        _fail(upper, 'Cage bridges cannot clear the swept compound teeth and both rings.', 'planet', 'planet2', 'planets')
    holes = [circle(journal, 48, center) for center in centers]
    for plate in (lower, upper):
        _edit(design, plate, replace(plate, holes=[*plate.holes, *holes]))
    length = upper.z+upper.width-lower.z
    for i, ((x, y), hole) in enumerate(zip(centers, holes), 1):
        end = [(a-x, b-y) for a, b in hole]
        body = circle(shoulder, len(end))
        levels = [(0., end), (lower.width, end), (lower.width, body),
                  (length-upper.width, body), (length-upper.width, end), (length, end)]
        design.parts.append(Part(f'Carrier_cage_bridge_{i}', end, [], length, lower.z, (x, y),
                                 role='support', color=upper.color, port=dict(upper.port),
                                 stations=[_station(z, loop, []) for z, loop in levels],
                                 bom_kind='wolfrom_cage_bridge', manufacturing=dict(
                                     description='Wolfrom carrier bridge',
                                     dimensions=f'Ø{2*shoulder:.9g} body × {length:.9g} mm · journals Ø{2*journal:.9g}')))
    # Only the output ring receives connection holes; never tie it to the cage.
    rows = _sections(output)
    cut = max(_radius(row['holes'][0]) for row in rows)
    holes = _drill(output, cut, _edge_radius(output.outer), wall*.7)
    _edit(design, output, replace(output, holes=[*output.holes, *holes], stations=[
        _station(s['z'], s['outer'], [*s['holes'], *holes]) for s in rows]))
    design.requirements.append('Carrier bridge journals locate both plates independently of the rotating ring. Specify journal retention and the output-ring fasteners in CAD.')


def _rectangle(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _differential(design, preset):
    v = design.values
    cheeks = [_part(design, 'Carrier_cheek_'+tag) for tag in ('A', 'B')]
    rear = _part(design, 'Carrier_rear_bridge')
    cross = _part(design, 'Carrier_spider_bridge' if v['configuration'] == 'classic'
                  else 'Carrier_output_bridge')
    wall = _wall(design)
    span = min(p.z for p in cheeks)
    if preset == 'windowed':
        for cheek in cheeks:
            seat = _radius(cheek.holes[0])
            x = max(p[0] for p in cheek.outer)-wall
            bottom, top = min(y for _, y in cheek.outer), max(y for _, y in cheek.outer)
            # Keep full material at both bridge joints and the bearing seat.
            bottom += rear.width+wall
            top -= cross.width+wall
            if min(x, -seat-wall-bottom, top-seat-wall) <= wall:
                _fail(cheek, 'Insufficient space for cheek windows beside the bearing seat.', 'plate')
            windows = [_rectangle(-x, x, bottom, -seat-wall),
                       _rectangle(-x, x, seat+wall, top)]
            _edit(design, cheek, replace(cheek, holes=[*cheek.holes, *windows]))
        for bridge in (rear, cross):
            half_y = max(y for _, y in bridge.outer)
            _edit(design, bridge, replace(bridge, outer=_rectangle(-span, span, -half_y, half_y)))
        return

    radial = max(_radius(p.outer) for p in design.parts if p.name.startswith('Bevel_'))
    inside = radial+v['assembly_clearance']+wall
    outside = inside+max(wall, rear.width*.65)
    for cheek in cheeks:
        lo, hi = min(y for _, y in cheek.outer), max(y for _, y in cheek.outer)
        _edit(design, cheek, replace(cheek, outer=_rectangle(-outside, outside, lo, hi)))
    for bridge in (rear, cross):
        _edit(design, bridge, replace(bridge, outer=_rectangle(-span, span, -outside, outside)))
    z0, z1 = rear.z+rear.width, cross.z
    for tag, low, high in (('front', inside, outside), ('rear', -outside, -inside)):
        design.parts.append(Part(f'Carrier_cage_wall_{tag}', _rectangle(-span, span, low, high),
                                 [], z1-z0, z0, role='support', color=rear.color,
                                 port=dict(rear.port), bom_kind='differential_cage_wall',
                                 manufacturing=dict(description='Differential cage wall',
                                     dimensions=f'{2*span:.9g} × {high-low:.9g} × {z1-z0:.9g} mm')))
    design.requirements.append('The cage sidewalls join the original bearing cheeks and bridges. Specify the joints and their fasteners in CAD.')


def _rack(design, preset):
    v = design.values
    if preset == 'hub_pinion':
        pinion = design.parts[0]
        rows = _sections(pinion)
        root = min(_edge_radius(s['outer']) for s in rows)
        bore = _radius(pinion.holes[0]) if pinion.holes else 0
        limit = min(root, design.analysis['rack']['pitch_radius_mm']-v['module']*1.6)
        radius = max(bore+2*_wall(design), limit*.36)
        if radius >= limit-_wall(design):
            _fail(pinion, 'Insufficient root and stroke clearance for the pinion hub.', 'bore', 'module')
        _edit(design, pinion, _upper_hub(pinion, rows, radius, _length(pinion, _wall(design))))
        return
    rack = design.parts[1]
    rows = rack.stations
    base = v['base']
    wall = max(.55, v['module']*.35)
    radius = min(base*.23, 1.5*wall)
    mouth = radius*1.65
    if (mouth if preset == 'counterbore' else radius)+wall >= base/2:
        _fail(rack, 'The rack base is too shallow for the mounting hole and its edge ligaments.', 'base')
    x0, y0 = rows[0]['outer'][0]
    x1, _ = rows[0]['outer'][1]
    y = y0+base/2
    centers = [(x0+(x1-x0)*f, y) for f in (.15, .5, .85)]
    holes = [circle(radius, 48, xy) for xy in centers]
    if preset == 'counterbore':
        if rack.width < 1.4:
            _fail(rack, 'Insufficient axial thickness for the counterbore shoulders.', 'width')
        mouths = [circle(mouth, 48, xy) for xy in centers]
        shoulder = rack.width*.68
        # Replace only the caps; even the original side triangles stay intact.
        mesh = faces(_local(rack))
        for hole, opening in zip(holes, mouths):
            low, stop = _at(hole, 0), _at(hole[::-1], shoulder)
            ledge, high = _at(opening, shoulder), _at(opening[::-1], rack.width)
            mesh[-2].append(low)
            mesh[-1].append(high)
            walls = [[ledge, stop], *_walls(low[::-1], stop), *_walls(ledge[::-1], high)]
            mesh[-2:-2] = walls
        shaped = replace(rack, holes=holes, mesh=mesh)
    else:
        shaped = replace(rack, holes=holes, stations=[
            _station(s['z'], s['outer'], holes) for s in rows])
    _edit(design, rack, shaped)
    sizes = f'{len(holes)} × Ø{2*radius:.6g} mm through'
    if preset == 'counterbore':
        sizes += f', with Ø{2*mouth:.6g} mm counterbores {rack.width-shoulder:.6g} mm deep'
    design.requirements.append(f'Rack mounting: {sizes}. Select fasteners and confirm head and guide clearance in CAD.')


def _length(part, wall):
    return min(part.width*.36, 3.5*wall)


def _with_mesh(part, mesh, lower=0., upper=0., **changes):
    metadata = dict(part.profile_metadata)
    if (lower or upper) and 'tooth_profile' in metadata:
        metadata['tooth_profile'] = dict(metadata['tooth_profile'], tooth_sweep=dict(
            offset_mm=lower, width_mm=part.width, twist_deg=part.twist))
    return replace(part, z=part.z-lower, width=part.width+lower+upper,
                   mesh=_shift_mesh(mesh, lower) if lower else mesh,
                   profile_metadata=metadata, **changes)


def _extend_cap(mesh, cap, length, radius):
    """Move a cap's bores through a smaller coaxial hub, retaining the shoulder."""
    outer, *holes = cap
    z = outer[0][2]
    loop = round_loop(radius)
    outline = _at(loop if length > 0 else loop[::-1], z)
    new = [[(x, y, z+length) for x, y, _ in wire] for wire in [outline, *holes]]
    mesh.extend([[outer, outline[::-1]], new])
    for old, end in zip([outline, *holes], new):
        mesh.extend(_walls(old, end))


def _upper_hub(part, rows, radius, length, extra_holes=()):
    source = part
    if extra_holes:
        source = replace(part, holes=[*part.holes, *extra_holes], stations=[
            _station(s['z'], s['outer'], [*s['holes'], *extra_holes]) for s in rows])
    mesh = faces(_local(source))
    top = mesh.pop()
    _extend_cap(mesh, top, length, radius)
    return _with_mesh(source, mesh, upper=length)


def _guard_machining(design, part):
    for port, (name, _) in targets(design.family, design.values).items():
        key = profile_key(port)
        if part.name == name and design.values.get(key, 'standard') != 'standard':
            raise ParameterError('construction.machining', ('construction_preset', key),
                                 f'{part.name}: this construction requires a round, unmodified bore.')
    if part.machining:
        _fail(part, 'The preset cannot change an already machined end face.')


def _recess_cap(mesh, cap, hub, rim, depth, *, lower):
    """Machine one annular recess; rim, hub and remaining web stay connected."""
    tooth, *bores = cap
    z = tooth[0][2]
    floor = z+depth if lower else z-depth
    inner, outer = round_loop(hub), round_loop(rim)
    if lower:
        inner, outer = inner[::-1], outer[::-1]
    hub_face, rim_face = _at(inner, z), _at(outer, z)
    hub_floor, rim_floor = _at(inner, floor), _at(outer, floor)
    mesh.extend([[tooth, rim_face[::-1]], [hub_face, *bores], [rim_floor, hub_floor[::-1]],
                 *_walls(hub_floor, hub_face), *_walls(rim_face, rim_floor)])


def _split_wheel(design, part, rows, bore, root, limit, wall):
    """Two separate solids: open toothed rim and heel-mounted piloted hub."""
    land = min(limit, root-wall)
    split = max(bore+1.6*wall, land*.49)
    holes = _drill(part, split, land, wall)
    flange_radius = max(map(_radius, holes))+wall
    # Both pieces use this exact contour, including the sample count and phase.
    pilot = round_loop(split)
    rim = replace(part, holes=[pilot, *holes],
                  stations=[_station(s['z'], s['outer'], [pilot, *holes]) for s in rows])
    length = _length(part, wall)
    z = part.width
    lower = _at(pilot, 0)
    shoulder = _at(pilot, z)
    flange = _at(round_loop(flange_radius), z)
    end = [(x, y, z+length) for x, y, _ in flange]
    bores = [h[::-1] for h in part.holes]
    bolt_slots = [h[::-1] for h in holes]
    mesh = [[lower[::-1], *[_at(h[::-1], 0) for h in bores]],
            [flange[::-1], shoulder, *[_at(h[::-1], z) for h in bolt_slots]],
            [end, *[_at(h, z+length) for h in bores+bolt_slots]],
            *_walls(lower, shoulder), *_walls(flange, end)]
    for h in bores:
        mesh.extend(_walls(_at(h, 0), _at(h, z+length)))
    for h in bolt_slots:
        mesh.extend(_walls(_at(h, z), _at(h, z+length)))
    name = 'Wheel_Hub' if design.family == 'worm' else 'Hypoid_Wheel_Hub'
    bolt_diameter = 2*holes[0].radius
    bore_dimensions = f' · shaft bore Ø{2*bore:.9g} mm' if bore else ''
    hub = Part(name, round_loop(flange_radius), [*part.holes, *holes], z+length, part.z,
               part.center, frame=part.frame, mesh=mesh, color=part.color, port=dict(part.port),
               bom_kind='piloted_wheel_hub', manufacturing=dict(description='Piloted wheel hub',
                    dimensions=(f'Ø{2*split:.9g} pilot × {z:.9g} mm · flange Ø{2*flange_radius:.9g}'
                                f' × {length:.9g} mm{bore_dimensions} · {len(holes)} × Ø{bolt_diameter:.9g} mm through')))
    _edit(design, part, rim)
    design.parts.append(hub)
    design.requirements.append('The piloted hub and toothed rim have matching axial through-holes. Define pilot fit, fasteners and torque transfer in CAD.')


def _crossed(design, preset):
    family = design.family
    wheel = _part(design, {'worm': 'Wheel_generated', 'bevel': 'Bevel_wheel',
                           'hypoid': 'Hypoid_wheel'}[family])
    pinion = design.parts[0]
    part = pinion if preset == 'shaft_pinion' else wheel
    _guard_machining(design, part)
    rows = _sections(part)
    bore = _radius(part.holes[0]) if part.holes else 0
    root = min(_edge_radius(s['outer']) for s in rows)
    wall = _wall(design)
    if family == 'worm':
        # World Y separation from the screw's swept addendum cylinder.
        distance = hypot(*part.center)
        limit = distance-_radius(pinion.outer)-wall
        from bushings import selected
        v = design.values
        bushing = selected(v, 'worm_bushing')
        if bushing:
            x = (v['length']+v['journal_length']-bushing.B)/2
            y = max(0., distance-bushing.D/2-3)
            limit = min(limit, hypot(x, y)-wall)
    elif part is wheel:
        # The bevel/hypoid pinion begins at its toe on world +X.
        limit = pinion.z-wall
    else:
        # In the pinion's frame local X = world Y, Y = world Z.
        limit = wheel.z-wall
    usable = min(root, limit)
    hub = max(usable*.33, bore+2*wall)
    if hub+wall >= usable:
        _fail(part, 'Insufficient material or crossed-axis clearance at the hub.', 'bore', 'output_bore', 'width')
    if preset in ('hub', 'shaft_pinion'):
        _edit(design, part, _upper_hub(part, rows, hub, _length(part, wall)))
        if preset == 'shaft_pinion':
            design.requirements.append(f'The pinion and Ø{2*hub:.9g} mm shaft extension are one blank. Complete the journal fit, thrust support and shaft end connection in CAD.')
    elif preset == 'web':
        depth = part.width*.27
        rim = root-1.6*wall
        if rim-hub < 1.65*wall or depth < .32:
            _fail(part, 'The gear blank is too small for a recessed web.', 'width', 'output_bore')
        mesh = faces(_local(part))
        top = mesh.pop()
        if family == 'worm':
            lower = mesh.pop()
            _recess_cap(mesh, lower, hub, rim, depth, lower=True)
        _recess_cap(mesh, top, hub, rim, depth, lower=False)
        _edit(design, part, _with_mesh(part, mesh))
    elif preset in ('separate_rim', 'bolted_ring'):
        _split_wheel(design, part, rows, bore, root, limit, wall)
    else:
        holes = _drill(part, bore+wall, usable-wall, wall)
        radius = max(map(_radius, holes))+wall
        _edit(design, part, _upper_hub(part, rows, radius, _length(part, wall), holes))
        design.requirements.append('The heel flange has nominal through mounting holes; define its interface and fasteners in CAD.')


def _face_boundary(part, patches, old_bore):
    """Recover the oriented cap perimeter from the kernel's triangle strip."""
    edges = set()
    for loop in patches:
        for a, b in zip(loop, loop[1:]+loop[:1]):
            if (b, a) in edges:
                edges.remove((b, a))
            else:
                edges.add((a, b))
    outside = [(a, b) for a, b in edges if not (old_bore(a) and old_bore(b))]
    links = dict(outside)
    if not links or len(links) != len(outside):
        _fail(part, 'The original face backing has no single machinable perimeter.')
    start = min(links)
    boundary = [start]
    while (point := links.pop(boundary[-1], None)) is not None and point != start:
        boundary.append(point)
    if point != start or links:
        _fail(part, 'Could not isolate a closed perimeter of the original face backing.')
    return boundary


def _face_wheel(design, preset):
    part = _part(design, 'Face_wheel')
    _guard_machining(design, part)
    wall = _wall(design)
    bore = _radius(part.holes[0]) if part.holes else 0
    root_z = design.values['base']

    def old_bore(q):
        return abs(hypot(*q[:2])-bore) < 1e-7

    mesh, bottom, top = [], [], []
    for face in part.mesh:
        loop = face[0]
        if all(abs(z) < 1e-8 for _, _, z in loop):
            bottom.append(loop)
        elif all(old_bore(q) for q in loop):
            continue
        elif any(old_bore(q) for q in loop) and all(abs(z-root_z) < 1e-8 for _, _, z in loop):
            top.append(loop)
        else:
            mesh.append(face)
    lower = _face_boundary(part, bottom, old_bore)
    upper = _face_boundary(part, top, old_bore)
    land = _edge_radius([(x, y) for x, y, _ in upper])
    if bore+3*wall >= land:
        _fail(part, 'The bore leaves insufficient backing land below the tooth band.', 'output_bore', 'width')
    holes = list(part.holes)
    radius = max(bore+2*wall, land*.27)
    if preset == 'annular':
        holes = [round_loop(bore+(land-bore)*.69)]
    elif preset == 'flanged':
        holes.extend(_drill(part, bore+wall, land*.78, wall))
        radius = max(map(_radius, holes[len(part.holes):]))+wall
    z0, z1 = lower[0][2], upper[0][2]
    bottom_bores = [_at(h, z0) for h in holes]
    top_bores = [_at(h[::-1], z1) for h in holes]
    mesh.append([upper, *top_bores])
    for low, high in zip(bottom_bores, top_bores):
        mesh.extend(_walls(low[::-1], high))
    length = 0.
    if preset == 'annular':
        mesh.append([lower, *bottom_bores])
    else:
        length = min(root_z*.45, 3.5*wall)
        _extend_cap(mesh, [lower, *bottom_bores], -length, radius)
    _edit(design, part, _with_mesh(part, mesh, lower=length, holes=holes))
    if preset == 'annular':
        design.requirements.append(f'Annular wheel passage: Ø{2*_radius(holes[0]):.9g} mm replaces the nominal shaft bore; design annular support and retention.')
    elif preset == 'flanged':
        design.requirements.append('Face wheel backing flange has nominal through mounting holes; define mounting and fasteners in CAD.')


def apply(design, preset):
    """Apply a supported construction to the canonical assembly in place."""
    from construction_presets import validate_preset

    if preset in (None, 'standard'):
        return design
    validate_preset(design.family, design.values.get('variant'), preset, design.values)
    builder = {
        'internal': _ring, 'harmonic': _ring, 'cycloidal': _cycloidal,
        'wolfrom': _wolfrom, 'differential': _differential, 'rack': _rack,
        'worm': _crossed, 'bevel': _crossed, 'hypoid': _crossed, 'face': _face_wheel,
    }[design.family]
    trial = copy(design)
    trial.parts = list(design.parts)
    trial.requirements = list(design.requirements)
    builder(trial, preset)
    design.parts[:] = trial.parts
    design.requirements[:] = trial.requirements
    return design
