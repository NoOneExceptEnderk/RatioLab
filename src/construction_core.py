# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Nominal carrier supports and wheel bodies; the existing teeth own the mesh."""
from dataclasses import replace
from math import acos, asin, atan2, ceil, cos, hypot, pi, sin, tau

from geometry import Part, circle, circle_info, contains, transformed
from parameter_errors import ParameterError
from shaft_connections import _edge_radius


def _failure(part, reason, *fields):
    return ParameterError('construction.space', fields,
                          f'{part.name}: {reason}')


def _xy(radius, angle):
    return radius*cos(angle), radius*sin(angle)


def _arc(radius, start, end, steps):
    return [_xy(radius, start+(end-start)*i/steps) for i in range(steps+1)]


def _sector(inner, outer, angle, sweep):
    start, end = angle-sweep/2, angle+sweep/2
    steps = max(8, ceil(sweep/acos(1-min(.01/outer, .5))))
    return _arc(outer, start, end, steps) + _arc(inner, end, start, steps)


def _radius(loop):
    return max(hypot(*p) for p in loop)


def _round_radius(loop):
    if getattr(loop, 'intact', lambda: False)():
        return loop.radius
    info = circle_info(loop)
    if info is None:
        raise ParameterError('construction.seat', ('construction_preset',),
                             'Carrier construction requires round through-seats.')
    return info[2]


def _straight_arms(seats, hub, half, sector):
    angle = asin(half/hub)
    outer = []
    for (x, y), _ in seats:
        theta = atan2(y, x)
        outer.extend((x+u, y+v) for u, v in _arc(half, theta-pi/2, theta+pi/2, 24))
        outer.extend(_arc(hub, theta+angle, theta+sector-angle, 24))
    return outer


def _carrier_outline(lower, upper, seats, preset, center_clearance, wall):
    count = len(seats)
    sector = tau/count
    pitch = hypot(*seats[0][0])
    pin = max(radius for _, radius in seats)
    outer_radius = min(_radius(lower.outer), _radius(upper.outer))
    if preset == 'straight_arms':
        half = pin+wall*1.1
        hub = max(center_clearance+wall*1.1, half/max(sin(sector*.38), .1))
        if pitch+half >= outer_radius or hub >= pitch-half or half >= hub:
            raise _failure(upper, 'Insufficient material for straight carrier arms.', 'bore', 'plate')
        outer = _straight_arms(seats, hub, half, sector)
    else:
        inner = max(center_clearance+2*wall, pitch*.76)
        if inner >= outer_radius-wall:
            raise _failure(upper, 'Insufficient material for the lobed carrier.', 'bore', 'plate')
        angles = [i*sector/64 for i in range(64*count)]
        outer = [_xy(inner+(outer_radius-inner)*(1+cos(count*theta))/2, theta)
                 for theta in angles]
    # Check every pin against the manufactured polygon, not just its radial peak.
    for (cx, cy), radius in [*seats, ((0, 0), center_clearance)]:
        local = [(x-cx, y-cy) for x, y in outer]
        if not contains(local, (0, 0)) or _edge_radius(local) < radius+wall:
            raise _failure(upper, 'Insufficient material around a carrier seat.', 'bore', 'plate', 'planets')
    return outer


def _cage(lower, upper, stage, seats, planets, nearby, clearance, wall, split):
    # Posts are placed between planets. Conservative swept tip cylinders cover
    # every tooth phase, including twisted and double-helical stages.
    count = len(seats)
    sun = nearby[stage+'_Sun']
    ring = nearby[stage+'_Ring']
    plate_limit = min(_edge_radius(lower.outer), _edge_radius(upper.outer))
    ring_limit = _edge_radius(ring.holes[0])
    sun_limit = _radius(sun.outer)
    fixed_limit = min((_edge_radius(p.holes[0]) for name, p in nearby.items()
                       if name == 'Housing_tubular' or name.startswith(stage+'_Retainer_ring')),
                      default=ring_limit)
    seat = max(.7, min(1.6, upper.width*.38))
    shoulder = seat+max(.3, wall*(.8 if split else .55))
    limit = min(plate_limit-seat-wall, ring_limit-shoulder-clearance,
                fixed_limit-shoulder-clearance)
    start = max(sun_limit+shoulder+clearance,
                _round_radius(lower.holes[0])+seat+wall,
                _round_radius(upper.holes[0])+seat+wall)
    obstacle = [(p.center, _radius(p.outer)) for p in planets]
    chosen = None
    for i in range(33):
        radius = limit-(limit-start)*i/32
        if limit <= start or 2*radius*sin(pi/count) <= 2*shoulder+clearance:
            break
        centers = [_xy(radius, tau*(j+.5)/count) for j in range(count)]
        if all(hypot(x-cx, y-cy) > tip+shoulder+clearance
               for x, y in centers for (cx, cy), tip in obstacle) and all(
                   hypot(x-cx, y-cy) > pin+seat+wall
                   for x, y in centers for (cx, cy), pin in seats):
            chosen = centers
            break
    if chosen is None:
        raise _failure(upper, 'Insufficient space for cage bridges between the rotating planets and fixed ring.',
                       'planets', 'planet', 'sun', 'module', 'plate')

    z0, z1 = lower.z, upper.z+upper.width
    span = z1-z0
    top = upper.z-z0
    result, holes = [], []
    for j, center in enumerate(chosen, 1):
        holes.append(circle(seat, 48, center))
        journal, barrel = circle(seat, 48), circle(shoulder, 48)
        tie = circle(seat*.46, 48) if split else None
        bore = [tie] if split else []
        # Pin_planet is the existing Mixed carrier-member prefix; the bridge
        # names and bom_kind distinguish these pieces from the actual planet pins.
        prefix = f'{stage}_Pin_planet_CageBridge_{j}'

        def bridge(name, offset, sections, journal_lengths):
            length = sections[-1][0]
            journals = ' + '.join(f'{size:.9g}' for size in journal_lengths)
            sizes = (f'Ø{2*shoulder:.9g} body · Ø{2*seat:.9g} journal ({journals} mm) '
                     f'· {length:.9g} mm overall')
            if split:
                sizes += f' · Ø{2*tie.radius:.9g} through-bore'
            return Part(name, sections[0][1], bore, length, z0+offset, center,
                        role='support', color=upper.color, port=dict(upper.port),
                        bom_kind='split_cage_bridge' if split else 'cage_bridge',
                        manufacturing=dict(description='Split carrier bridge' if split else 'Carrier bridge',
                                           dimensions=sizes),
                        stations=[dict(z=z, outer=loop, holes=bore) for z, loop in sections])

        if split:
            mid = (lower.width+top)/2
            result.extend([
                bridge(prefix+'_lower', 0, [(0, journal), (lower.width, journal),
                                            (lower.width, barrel), (mid, barrel)], (lower.width,)),
                bridge(prefix+'_upper', mid, [(0, barrel), (top-mid, barrel),
                                              (top-mid, journal), (span-mid, journal)], (upper.width,)),
                Part(prefix+'_tie', tie, [], span, z0, center, role='support',
                     color=upper.color, port=dict(upper.port), bom_kind='cage_bridge_tie',
                     manufacturing=dict(description='Split carrier bridge tie',
                                         dimensions=f'Ø{2*tie.radius:.9g} × {span:.9g} mm')),
            ])
        else:
            result.append(bridge(prefix, 0, [(0, journal), (lower.width, journal),
                                            (lower.width, barrel), (top, barrel),
                                            (top, journal), (span, journal)],
                                 (lower.width, upper.width)))
    return holes, result


def _planetary(design, preset):
    v = design.values
    if v['bearing_mode'] == 'gear':
        raise ParameterError('construction.catalog', ('bearing_mode',),
                             'Carrier presets require nominal pins or shaft bearings; bearing-in-planet catalog conversion changes the pin seats.')
    if preset == 'single_disc' and any(v.get(k, 'sun_carrier_ring') != 'sun_carrier_ring'
                                      for k in ('io_scheme', 'io_scheme2')):
        raise ParameterError('construction.carrier_mount', ('io_scheme',),
                             'A single disc needs an upper carrier output; the selected mounting uses the lower plate.')
    parts = {p.name: p for p in design.parts}
    edits, additions, removed = {}, [], set()
    wall = max(.55, min(.95, v['plate']*.24))
    for stage in (p.name.split('_')[0] for p in design.parts if p.name.endswith('_Flange_output')):
        lower = parts[stage+'_PlanetCarrier_lower']
        upper = parts[stage+'_Flange_output']
        planets = [p for p in design.parts if p.name.startswith(stage+'_Planet_')
                   and p.name.rsplit('_', 1)[1].isdigit()]
        seats = [(p.center, _round_radius(hole)) for p, hole in zip(planets, upper.holes[1:])]
        center = max(_round_radius(p.holes[0]) for p in (lower, upper))
        center = max(center, v['bore']/2+v['assembly_clearance'])
        if v['bearing_mode'] == 'shaft':
            from catalog import selected
            center = max(center, (selected(v).D+v['seat_allowance'])/2)
        if min(hypot(*xy)-radius for xy, radius in seats) < center+wall:
            raise _failure(upper, 'Insufficient material between the pin seats and the central bore.', 'bore', 'plate')
        for i, (_, radius) in enumerate(seats, 1):
            name = f'{stage}_Pin_planet_{i}'
            pin = parts[name]
            changes = dict(outer=circle(radius, 48))
            if preset == 'single_disc':
                z = lower.z+lower.width
                changes.update(z=z, width=pin.z+pin.width-z)
            edits[name] = replace(pin, **changes)
        # The ring and both retainers share the same fixing-hole loops.
        for i, hole in enumerate(parts[stage+'_Ring'].holes[1:], 1):
            name = f'{stage}_TieRod_ring_{i}'
            if name in parts:
                edits[name] = replace(parts[name], outer=circle(_round_radius(hole), len(hole)))
        if preset == 'single_disc':
            removed.update((lower.name, stage+'_Bearing_planetcarrier_envelope'))
        elif preset in ('straight_arms', 'lobed'):
            outline = _carrier_outline(lower, upper, seats, preset, center, wall)
            for plate in (lower, upper):
                edits[plate.name] = replace(plate, outer=outline, stations=[])
        else:
            if preset == 'skeleton':
                inner = center+wall*1.3
                outer = min(hypot(*xy)-radius-wall for xy, radius in seats)
                sweep = tau/len(seats)
                if outer-inner < 2*wall or 2*inner*sin(sweep*.16) < wall:
                    raise _failure(upper, 'Insufficient material for carrier windows.', 'bore', 'plate', 'planets')
                holes = [_sector(inner, outer, sweep*(i+.5), sweep*.68) for i in range(len(seats))]
            else:
                holes, bridges = _cage(lower, upper, stage, seats, planets, parts,
                                       v['assembly_clearance'], wall, preset == 'split_cage')
                additions.extend(bridges)
            for plate in (lower, upper):
                edits[plate.name] = replace(plate, holes=[*plate.holes, *holes], stations=[])
    design.parts[:] = [edits.get(p.name, p) for p in design.parts if p.name not in removed] + additions
    if preset == 'single_disc':
        design.requirements.append('Single-disc carrier: retain the cantilevered planet pins at the output flange; size them for bending and define planet axial restraint in CAD.')
    elif preset in ('cage', 'split_cage'):
        design.requirements.append('Cage bridge journals locate both plates. Define journal fits and axial retention in CAD; split bridges use nominal through ties without modelled threads or heads.')


def _at(loop, z):
    return [(x, y, z) for x, y in loop]


def _wall_faces(lower, upper):
    return [[[a, lower[(i+1) % len(lower)], upper[(i+1) % len(upper)], upper[i]]]
            for i, a in enumerate(lower)]


def _rings_with_fixed_bore(part, tolerance):
    return replace(part, z=0., center=(0., 0.), surface_tolerance_mm=tolerance,
                   fixed_first_bore=True)


def _recess(part, hub, rim, depth, tolerance):
    """Replace each cap with the hub face, rim face and a recessed floor."""
    from solid_geometry import faces
    mesh = faces(_rings_with_fixed_bore(part, tolerance))
    caps = mesh[-2:]
    mesh = mesh[:-2]
    inner, outer = circle(hub, _circle_count(hub)), circle(rim, _circle_count(rim))
    for side, (tooth, *bores) in enumerate(caps):
        z = 0. if side == 0 else float(part.width)
        recess_z = depth if side == 0 else z-depth
        # Work in positive-Z winding, then reverse all faces for the lower cap.
        inner_lip, outer_lip = _at(inner, z), _at(outer, z)
        inner_floor, outer_floor = _at(inner, recess_z), _at(outer, recess_z)
        new_faces = [
            [inner_lip, *(bores if side else [h[::-1] for h in bores])],
            [tooth if side else tooth[::-1], outer_lip[::-1]],
            [outer_floor, inner_floor[::-1]],
            *_wall_faces(inner_floor, inner_lip),
            *_wall_faces(outer_floor[::-1], outer_lip[::-1]),
        ]
        mesh.extend(new_faces if side else [[loop[::-1] for loop in face] for face in new_faces])
    return replace(part, mesh=mesh, fixed_first_bore=True)


def _circle_count(radius):
    return max(96, ceil(pi/acos(1-.002/radius)))


def _hub(part, radius, lower, upper, tolerance):
    """Put shoulders outside the untouched active face; keep its bore axial."""
    from solid_geometry import faces
    mesh = faces(_rings_with_fixed_bore(part, tolerance))
    hub = circle(radius, _circle_count(radius))
    caps = mesh[-2:]
    mesh = mesh[:-2]
    for side, ((tooth, *bores), length) in enumerate(zip(caps, (lower, upper))):
        if not length:
            mesh.append([tooth, *bores])
            continue
        z = 0. if side == 0 else float(part.width)
        end = z+length if side else z-length
        outline = _at(hub if side else hub[::-1], z)
        lip = _at(hub if side else hub[::-1], end)
        end_bores = [[(x, y, end) for x, y, _ in loop] for loop in bores]
        mesh.extend([[tooth, outline[::-1]], [lip, *end_bores]])
        mesh.extend(_wall_faces(outline, lip))
        for old, new in zip(bores, end_bores):
            mesh.extend(_wall_faces(old, new))
    if lower:
        mesh = [[[(x, y, z+lower) for x, y, z in loop] for loop in face] for face in mesh]
    profile = dict(part.profile_metadata['tooth_profile'],
                   tooth_sweep=dict(offset_mm=lower, width_mm=part.width, twist_deg=part.twist))
    return replace(part, z=part.z-lower, width=part.width+lower+upper,
                    mesh=mesh, fixed_first_bore=True,
                    profile_metadata=dict(part.profile_metadata, tooth_profile=profile))


def _hub_extensions(design, part, bore, radius, length, both):
    v = design.values
    if v['bearing_mode'] == 'shaft' or (v['bearing_mode'] == 'gear' and not both):
        # Catalog placement uses Part.width/z. These combinations would move a
        # support block or the centered in-bore bearing from its standard seat.
        raise ParameterError('construction.bearing', ('bearing_mode',),
                             f'{part.name}: this hub extension would move a catalog bearing seat.')
    def available(start, end):
        for other in design.parts:
            if other is part or end <= other.z+1e-8 or other.z+other.width <= start+1e-8:
                continue
            separation = hypot(part.center[0]-other.center[0], part.center[1]-other.center[1])
            extent = _radius(other.outer)
            if separation < 1e-8 and other.name.startswith('Shaft_') and extent <= bore+1e-8:
                continue
            if separation < radius+extent+.2:
                return False
        return True

    top = part.z+part.width
    upper = available(top, top+length)
    if upper and not both:
        return 0., length
    lower = available(part.z-length, part.z)
    if lower and (upper or not both):
        return length, length if both else 0.
    raise _failure(part, 'Insufficient axial space for the hub beside the adjacent shafts or compound stage.',
                   'width', 'module', 'bore')


def _bore_cut_radius(design, bore):
    """Reserve material for cuts that the hardware builder applies later."""
    v = design.values
    if v['hardware_mode'] == 'none':
        return bore
    from hardware_catalog import INTERNAL, KEYS
    if v.get('hardware_keys') and v['bearing_mode'] != 'gear':
        diameter = round(2*bore)
        if abs(2*bore-diameter) < .15 and diameter in KEYS:
            width, _, _, depth = KEYS[diameter]
            bore = max(bore, hypot(bore+depth, width/2))
    if v.get('hardware_retaining') and v['bearing_mode'] == 'gear':
        from catalog import selected
        groove = INTERNAL.get(int(selected(v).D))
        if groove:
            bore = max(bore, groove['groove']/2)
    return bore


def _wheel(design, part, preset):
    v = design.values
    tolerance = part.surface_tolerance_mm
    root = _edge_radius(part.outer)
    bore = _radius(part.holes[0]) if part.holes else 0
    wall = max(.55, min(1.5, v['module']*.55))
    hub = max(_bore_cut_radius(design, bore)+2*wall, root*.26)
    rim = root-2*wall
    if preset in ('perforated', 'spoked') and part.double and part.gap:
        rim = min(rim, part.core_radius*cos(pi/32)-2*wall)
    usable = rim-hub
    if usable < 2*wall:
        raise _failure(part, 'Insufficient material between the bore and the tooth root.', 'bore', 'output_bore', 'module')
    if preset in ('hub', 'double_hub', 'webbed', 'reinforced_web'):
        from shaft_connections import targets, profile_key
        shaped = any(v.get(profile_key(port), 'standard') != 'standard' and name == part.name
                     for port, (name, _) in targets(design.family, v).items())
        if shaped or part.machining or (v['hardware_mode'] != 'none' and
                (v.get('hardware_keys') or v.get('hardware_retaining') or v.get('hardware_shims'))):
            raise ParameterError('construction.machining', ('hardware_mode',),
                                 f'{part.name}: this hub or recessed web cannot be combined with automatic shaft machining or retention.')
        if preset in ('hub', 'double_hub'):
            both = preset == 'double_hub'
            radius = hub+usable*.22
            lower, upper = _hub_extensions(design, part, bore, radius, min(3., part.width*.24), both)
            return _hub(part, radius, lower, upper, tolerance)
        depth = part.width*(.16 if preset == 'reinforced_web' else .28)
        if part.double and part.gap:
            half = (part.width-part.gap)/2
            shoulder = min(.15, half*.08, part.gap*.2)
            depth = min(depth, (half-shoulder)*(.40 if preset == 'reinforced_web' else .70))
        if depth < .35 or part.width-2*depth < .7:
            raise _failure(part, 'Insufficient face width for recessed webs.', 'width', 'gap')
        return _recess(part, hub, rim, depth, tolerance)

    count = 6
    pitch = (rim+hub)/2
    if preset == 'perforated':
        radius = min(usable*.33, (2*pitch*sin(pi/count)-wall)/2)
        if radius < wall:
            raise _failure(part, 'Insufficient material for a circle of lightening holes.', 'bore', 'module')
        windows = [circle(radius, _circle_count(radius), _xy(pitch, tau*i/count)) for i in range(count)]
    else:
        sector = tau/count
        spoke_angle = max(sector*.22, 2*asin(min(1., wall/(2*hub))))
        if hub*(sector-spoke_angle) < wall:
            raise _failure(part, 'Insufficient material for spokes and through-windows.', 'bore', 'module')
        windows = [_sector(hub, rim, sector*(i+.5), sector-spoke_angle) for i in range(count)]
    holes = [*part.holes, *windows]
    if not (part.twist or part.double):
        return replace(part, holes=holes)
    # Freeze all canonical tooth stations; the added holes are straight cuts.
    from solid_geometry import rings
    source = _rings_with_fixed_bore(part, tolerance)
    stations = [dict(z=outer[0][2], outer=[(x, y) for x, y, _ in outer], holes=holes)
                for outer, *_ in rings(source)]
    return replace(part, holes=holes, stations=stations, fixed_first_bore=True)


def rotate_wheel_geometry(part, angle):
    """Rotate the whole local section/mesh snapshot when placing a Mixed pair."""
    part.outer = transformed(part.outer, angle=angle)
    part.holes = [transformed(loop, angle=angle) for loop in part.holes]
    for station in part.stations:
        station['outer'] = transformed(station['outer'], angle=angle)
        station['holes'] = [transformed(loop, angle=angle) for loop in station['holes']]
    if part.mesh:
        c, s = cos(angle), sin(angle)
        part.mesh = [[[(c*x-s*y, s*x+c*y, z) for x, y, z in loop] for loop in face]
                     for face in part.mesh]


def apply(design, preset):
    if not preset or preset == 'standard':
        return design
    from construction_presets import CORE_FAMILIES, PRESETS
    if design.family not in CORE_FAMILIES or preset not in PRESETS[design.family]:
        raise ParameterError('construction.preset', ('construction_preset',),
                             'Unknown core construction preset for this family.')
    if design.family == 'planetary':
        _planetary(design, preset)
    else:
        wheels = [p for p in design.parts if p.role == 'gear' and
                  (design.family != 'parallel' or p.name.endswith('_Wheel'))]
        if not wheels:
            raise ParameterError('construction.wheel', ('construction_preset',),
                                 'No compatible driven wheel is available for this preset.')
        changes = {p.name: _wheel(design, p, preset) for p in wheels}
        design.parts[:] = [changes.get(p.name, p) for p in design.parts]
    return design
