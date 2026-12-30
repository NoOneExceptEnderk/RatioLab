# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Ordered ordinary-model transmission, with placement and rates owned by Rust."""
from copy import copy, deepcopy
from math import hypot, isfinite

from geometry import Design, Part, VARIANTS, circle, circle_info, defaults
from precise_numbers import SOURCE_KEY, PreciseFloat, attach, restore, source, valid_sources

PROJECT_FORMAT = 'ratiolab-stage-chain/1'
FAMILY = 'stage_chain'  # Design identity only; never a model selector entry.
MAX_STAGES = 4
OPERATING_INPUTS = ('input_rpm', 'input_torque', 'efficiency')
_VARIANTS = {
    'planetary': ('spur', 'helical', 'double'),
    'parallel': ('spur', 'helical', 'double'),
    **{family: tuple(VARIANTS[family]) for family in (
        'internal', 'bevel', 'hypoid', 'face', 'worm', 'cycloidal', 'harmonic', 'wolfrom',
        'differential', 'rack')},
}
_DELEGATED_PORTS = frozenset(('cycloidal', 'harmonic', 'wolfrom'))
_IDENTITY = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))


def _number(value):
    try:
        return type(value) is not bool and isinstance(value, (int, float)) and isfinite(value)
    except OverflowError:
        return False


def _angle(value):
    from precise_numbers import canonical
    if isinstance(value, str):
        canonical(value)
        # Decimal consumers need a point. Preserve all digits and full turns.
        return value.replace(',', '.')
    elif not _number(value):
        raise ValueError('Stage angle requires a finite number or exact decimal text.')
    return value


def _draft(stage):
    if not isinstance(stage, dict) or set(stage) != {'family', 'parameters', 'angle'}:
        raise ValueError('A stage requires family, parameters and angle.')
    family, parameters = stage['family'], stage['parameters']
    if not isinstance(family, str) or family not in _VARIANTS or not isinstance(parameters, dict):
        raise ValueError('Choose an ordinary reducer with rotary input and output.')
    draft = deepcopy(parameters)
    if not all(isinstance(k, str) and (
        valid_sources(v) if k == SOURCE_KEY else isinstance(v, (str, bool)) or _number(v)
    ) for k, v in draft.items()) or any(not _number(draft.get(k)) for k in draft.get(SOURCE_KEY, {})):
        raise ValueError('Invalid stage parameters or exact numeric sources.')
    for key, value in tuple(draft.items()):
        if isinstance(value, PreciseFloat):
            attach(draft, key, value)
    angle = stage['angle']
    if isinstance(angle, PreciseFloat):
        if not isinstance(angle.expression, str):
            raise ValueError('An exact stage angle must be decimal text.')
        angle = angle.expression
    return dict(family=family, parameters=draft, angle=_angle(angle))


def drafts(stages):
    """Return independent, structurally checked drafts; geometry is validated on generate."""
    if not isinstance(stages, (list, tuple)) or not 1 <= len(stages) <= MAX_STAGES:
        raise ValueError('A transmission requires one to four stages.')
    rows = [_draft(stage) for stage in stages]
    for row in rows:
        _eligible(row['family'], row['parameters'])
    return rows


def _eligible(family, parameters):
    from kinematics import default, options
    if parameters.get('variant', next(iter(VARIANTS[family]))) not in _VARIANTS[family]:
        raise ValueError('Choose a single ordinary stage; nested trains are not supported.')
    if family == 'rack':
        raise ValueError('A rack has a finite linear stroke rather than a rotary output.')
    if family == 'differential':
        if parameters.get('configuration') == 'classic':
            raise ValueError('A classic differential has two side outputs with no mechanically fixed speed split.')
        raise ValueError('A wrist differential requires two input conditions and has a moving output axis.')
    if any(parameters.get(f'{port}_shaft_profile', 'standard') != 'standard'
           for port in ('input', 'output')):
        raise ValueError('Stage chains require circular shaft connections.')
    if family in _DELEGATED_PORTS:
        from stage_ports import eligible
        eligible(family, parameters)
        return
    scheme = parameters.get('io_scheme', default(family))
    if family == 'worm' and scheme == 'reverse':
        raise ValueError('Worm stages require worm input and wheel output.')
    if scheme not in options(family):
        raise ValueError('Input/output arrangement unavailable for this stage.')


def _index(index, count):
    if type(index) is not int or not 0 <= index < count:
        raise ValueError('Invalid zero-based stage position.')


def operating_inputs(first):
    """The first row stores the transmission's operating point, including exact sources."""
    parameters = restore(first['parameters'])
    fallback = defaults(first['family'])
    return {key: parameters.get(key, fallback[key]) for key in OPERATING_INPUTS}


def _checked_rpm(rpm):
    from precise_numbers import from_text
    from rust_geometry import call
    if isinstance(rpm, str):
        rpm = from_text(rpm)
    if not _number(rpm):
        raise ValueError('Input RPM must be finite.')
    call('validate_number', dict(value=source(rpm), lower=-100000, upper=100000,
                                 compatibility_value=float(rpm)))
    return rpm


def _preserve_inputs(rows, previous):
    if rows[0] is not previous:
        target = rows[0]['parameters']
        fallback = defaults(rows[0]['family'])
        for key, value in operating_inputs(previous).items():
            # Keep implicit defaults implicit, including during a placement-only edit.
            if key in previous['parameters'] or key in target or value != fallback[key]:
                attach(target, key, value)
    return rows


def insert(stages, index, stage):
    """Insert at a zero-based gap (including the end); preserve system input."""
    rows = drafts(stages)
    if len(rows) == MAX_STAGES:
        raise ValueError('A transmission supports at most four stages.')
    _index(index, len(rows) + 1)
    previous = rows[0]
    new = _draft(stage)
    _eligible(new['family'], new['parameters'])
    rows.insert(index, new)
    return _preserve_inputs(rows, previous)


def move(stages, source, target):
    """Move a stage to its final zero-based index (no insertion-gap adjustment)."""
    rows = drafts(stages)
    _index(source, len(rows))
    _index(target, len(rows))
    previous = rows[0]
    rows.insert(target, rows.pop(source))
    return _preserve_inputs(rows, previous)


def remove(stages, index):
    """Remove a stage and keep at least one; an edit returns a new candidate."""
    rows = drafts(stages)
    _index(index, len(rows))
    if len(rows) == 1:
        raise ValueError('A transmission requires at least one stage.')
    previous = rows[0]
    rows.pop(index)
    return _preserve_inputs(rows, previous)


def replace(stages, index, stage, *, keep_input=True):
    """Replace a draft, keeping the operating point unless explicitly overridden."""
    rows = drafts(stages)
    _index(index, len(rows))
    previous = rows[0]
    rows[index] = _draft(stage)
    _eligible(rows[index]['family'], rows[index]['parameters'])
    return _preserve_inputs(rows, previous) if keep_input else rows


def edit(stages, operation, *, index=None, stage=None, source=None, target=None, keep_input=True):
    """Return candidate and explicit old-index → new-index sheet remap."""
    if operation == 'insert':
        candidate = insert(stages, index, stage)
        order = list(range(len(stages)))
        order.insert(index, None)
    elif operation == 'remove':
        candidate = remove(stages, index)
        order = list(range(len(stages)))
        order.pop(index)
    elif operation == 'move':
        candidate = move(stages, source, target)
        order = list(range(len(stages)))
        order.insert(target, order.pop(source))
    elif operation == 'replace':
        if type(keep_input) is not bool:
            raise ValueError('keep_input must be a boolean.')
        candidate = replace(stages, index, stage, keep_input=keep_input)
        order = list(range(len(stages)))
    else:
        raise ValueError('Unknown stage edit operation.')
    old_to_new = [None] * len(stages)
    for new_index, old_index in enumerate(order):
        if old_index is not None:
            old_to_new[old_index] = new_index
    return dict(stages=candidate, old_to_new=old_to_new,
                changed=candidate != list(stages) or old_to_new != list(range(len(stages))))


def _frame(part):
    if part.frame:
        return part.frame
    if part.axis_x:
        # Preserve the legacy solid.point offset, including its extra center Y.
        return ((-part.width/2, part.center[1], part.z),
                (0, 0, -1), (0, 1, 0), (1, 0, 0))
    return _IDENTITY


def _circle_radius(loop):
    info = circle_info(loop)
    if info is not None and hypot(*info[:2]) < 1e-8:
        return info[2]
    return None


def _seat(part, role, outward, radius, depth):
    """Resolve the actual seat face and spin/travel polarity in the child frame."""
    from solid_geometry import points
    travel = -outward if role == 'input' else outward
    at = part.width if outward > 0 else 0
    origin, positive, transverse = points(part, [[0, 0, at, 0], [0, 0, at+1, 0], [1, 0, at, 0]])
    return dict(origin=origin, direction=[travel*(a-b) for a, b in zip(positive, origin)],
                transverse=[a-b for a, b in zip(transverse, origin)],
                inside_mm=depth, radius_mm=radius, speed_sign=travel)


def _flange_adapter(child, mount, flange):
    """Add a drilled plate and, where needed, a clear annular stand-off."""
    from rust_surfaces import surface

    role, outward = mount['role'], mount['direction']
    if flange.frame or flange.axis_x:
        raise ValueError(f'The {role} flange requires a supported cylindrical mounting frame.')
    outer = _circle_radius(flange.outer)
    if outer is None:
        raise ValueError(f'The {role} flange requires a circular mounting plate.')
    central = _circle_radius(flange.holes[0]) if flange.holes else None
    bolts = flange.holes[1:] if central else flange.holes
    holes = [circle_info(h) for h in bolts]
    if not holes or any(h is None for h in holes):
        raise ValueError(f'The {role} flange requires circular bolt holes.')
    bx, by, br = holes[0]
    pitch_radius = hypot(bx, by)
    bolt_radius = min(hypot(x, y) - r for x, y, r in holes)
    depth = flange.width
    wall = depth / 4
    radius = min(depth if central else mount['neck_outer_radius_mm'], bolt_radius - wall)
    at = flange.z + (depth if outward > 0 else 0.)
    cx, cy = flange.center
    overhang, opening = 0., central or 0.
    for other in child.parts:
        low, high = surface(other).call('solid_bounds') if other.mesh or other.axis_x or other.frame else (
            (*other.center, other.z), (*other.center, other.z + other.width))
        excess = high[2] - at if outward > 0 else at - low[2]
        if other is flange or excess <= 1e-8:
            continue
        if other.mesh or other.axis_x or other.frame:
            near = hypot(max(low[0]-cx, cx-high[0], 0), max(low[1]-cy, cy-high[1], 0))
            far = hypot(max(abs(low[0]-cx), abs(high[0]-cx)), max(abs(low[1]-cy), abs(high[1]-cy)))
        else:
            extent = max(hypot(x, y) for loop in [other.outer, *(s['outer'] for s in other.stations)]
                         for x, y in loop)
            separation = hypot(other.center[0]-cx, other.center[1]-cy)
            near, far = max(0., separation-extent), separation+extent
        if near < outer:
            overhang, opening = max(overhang, excess), max(opening, far+.1)
    if radius <= 0 or (overhang and (not central or opening + wall >= bolt_radius)):
        raise ValueError(f'The {role} flange has no clear adapter route past the neighboring parts.')

    def plate(suffix, inner, length, face):
        p = Part(f'Chain_{role}_{suffix}', flange.outer, [circle(inner), *bolts], length,
                 face if outward > 0 else face-length, flange.center, color=flange.color,
                 role='support', port=dict(flange.port), bom_kind='stage_adapter',
                 manufacturing=dict(description=f'Chain flange {suffix}',
                     dimensions=f'Ø{2*outer:.6g} / Ø{2*inner:.6g} × {length:.6g} mm · '
                                f'{len(bolts)} × Ø{2*br:.6g} mm through on Ø{2*pitch_radius:.6g} mm PCD'))
        child.parts.append(p)
        return p

    if overhang:
        stand_off = overhang + .5
        plate('spacer', opening, stand_off, at)
        at += outward * stand_off
    adapter = plate('adapter', radius, depth, at)
    return _seat(adapter, role, outward, radius, depth)


def _ring_mount(child):
    """Fit the internal ring above the pinion without covering its bolt pattern."""
    from mounting import interface
    from rust_surfaces import surface

    ring = next(part for part in child.parts if part.name == 'Ring_output')
    outer = _circle_radius(ring.outer)
    if outer is None or not ring.holes:
        raise ValueError('The internal ring requires an exposed round annular mounting face.')
    mounts = child.analysis.get('mount_interfaces', [])
    previous = next((mount for mount in mounts if mount['anchor'] == ring.name), None)
    if previous:
        # Reverse ordinary generation supplies a flange intended for separate
        # integration. Replace only its ring-side pieces on this chain child.
        child.parts[:] = [part for part in child.parts if part.name not in previous['parts']]
        mounts.remove(previous)

    opening, *bolts = ring.stations[-1]['holes'] if ring.stations else ring.holes
    inner = max(hypot(x, y) for x, y in opening) + .02
    contact = ring.z + ring.width
    top, limiting = contact, ring.name
    for part in child.parts:
        if part.mesh or part.frame or part.axis_x:
            low, high = surface(part).call('solid_bounds')
            end = high[2]
            reach = hypot(max(abs(low[0]), abs(high[0])), max(abs(low[1]), abs(high[1])))
        else:
            end = part.z + part.width
            if end <= contact + 1e-8:
                continue
            outlines = [part.outer, *(row['outer'] for row in part.stations)]
            reach = hypot(*part.center) + max(hypot(x, y) for loop in outlines for x, y in loop)
        if end > contact + 1e-8:
            top = max(top, end)
            if reach + .1 > inner:
                inner, limiting = reach + .1, part.name

    wall = .5
    if inner + wall >= outer:
        raise ValueError(f'The internal ring has no clear annular neck past {limiting}.')
    for bolt in bolts:
        fitted = circle_info(bolt)
        if fitted is None:
            raise ValueError('The internal ring requires round axial mounting holes.')
        x, y, radius = fitted
        pitch = hypot(x, y)
        if pitch - radius < inner + wall or pitch + radius > outer - wall:
            raise ValueError(f'The internal ring mounting holes leave insufficient neck wall past {limiting}.')

    # Keep the flange beyond the highest obstruction and the neck entirely
    # outside every part that projects above the ring's mounting face.
    neck, flange = interface(child, 'Interface_B', ring.name, contact, top + 1, outer, inner, ring.port)
    if bolts:
        # The station profiles share these hole lists. Carry the original bolt
        # axes through the neck, flange and its downstream socket adapter.
        neck.holes.extend(bolts)
        flange.holes[1:] = bolts
        child.analysis['mount_interfaces'][-1]['bolt_count'] = len(bolts)


def _ports(child):
    """Read shaft ends or true back-face bore seats from the ordinary solids."""
    if child.family in _DELEGATED_PORTS:
        from stage_ports import ports
        return ports(child)

    from kinematics import default
    from shaft_connections import targets

    family, scheme = child.family, child.values['io_scheme']
    if family == 'internal':
        _ring_mount(child)
    by_name = {part.name: (index, part) for index, part in enumerate(child.parts)}
    mounts = {row['role']: row for row in child.analysis.get('mount_interfaces', [])}
    interfaces = targets(family, child.values)
    if family == 'worm':
        screw = next(p.name for p in child.parts if p.name.startswith('Screw_'))
        interfaces['input'] = screw, ()
    if family == 'internal':
        # shaft_connections.targets describes editable bore profiles. The
        # annulus has no such bore, but its face can carry a separate adapter.
        interfaces['output' if scheme == 'forward' else 'input'] = 'Ring_output', ()
    if family == 'planetary' and scheme != default(family):
        interfaces = {role: (mounts[role]['anchor'], ()) for role in ('input', 'output')}
    result, shafts = {}, {}
    for role, (hub_name, shaft_names) in interfaces.items():
        if mount := mounts.get(role):
            flange = by_name[mount['parts'][-1]][1]
            result[role] = _flange_adapter(child, mount, flange)
            continue
        candidates = [by_name[name] for name in shaft_names if name in by_name]
        if family in ('bevel', 'hypoid', 'face', 'worm'):
            if hub_name == 'Wheel_generated' and 'Wheel_Hub' in by_name:
                hub_name = 'Wheel_Hub'
            elif hub_name == 'Hypoid_wheel' and 'Hypoid_Wheel_Hub' in by_name:
                hub_name = 'Hypoid_Wheel_Hub'
            hub = by_name[hub_name][1]
            radius = _circle_radius(hub.holes[0]) if hub.holes else None
            if radius is None:
                raise ValueError(f'The {role} requires a positive circular bore.')
            if any(not any(r is not None and abs(r-radius) < 1e-8
                           for r in map(_circle_radius, station['holes'])) for station in hub.stations):
                raise ValueError(f'The {role} requires a constant circular bore through the gear.')
            depth, outward = hub.width, 1
            if hub_name == 'Face_wheel':
                # The explicit bore ends at the root plane, below the teeth.
                root = child.analysis['face_gear']
                pinion_height = 2 * root['pinion_reference_radius_mm']
                root_z = pinion_height - root['height_parameter_interval_mm'][1]
                depth, outward = root_z - hub.z, -1
            elif family == 'worm' and role == 'input':
                outward = -1
        else:
            if len(candidates) != 1:
                raise ValueError(f'The {role} requires one modeled cylindrical shaft.')
            shafts[role], hub = candidates[0]
            radius = _circle_radius(hub.outer)
            if (radius is None or hub.holes or hub.mesh or hub.machining or hub.twist
                    or any(s['holes'] or (r := _circle_radius(s['outer'])) is None
                           or abs(r-radius) > 1e-8 for s in hub.stations)):
                raise ValueError(f'The {role} shaft has a shape without a supported round rotary seat.')
            if family == 'planetary':
                hub.port.setdefault('member', 'sun' if role == 'input' else 'carrier')
                hub.port.setdefault('role', role)
            depth = hub.width
            outward = -1 if role == 'input' else 1
        result[role] = _seat(hub, role, outward, radius, depth)
    if set(result) != {'input', 'output'}:
        raise ValueError('This construction does not provide both rotary ports.')
    if any(p.bom_kind == 'stage_adapter' for p in child.parts):
        child.requirements.append('Flange adapters reuse the modeled bolt pattern. Complete bolt sizes, '
                                  'joint strength, shaft retention and independent supports in CAD.')
    return result, shafts


def _ordinary(stage, quality=None):
    from geometry import generate
    family, params = stage['family'], dict(stage['parameters'])
    # Use unit input for member coefficients. The chain applies the signed RPM.
    rpm = _checked_rpm(operating_inputs(stage)['input_rpm'])
    attach(params, 'input_rpm', 1)
    result = generate(family, params, quality=quality, _operating_notes=False)
    _eligible(family, result.values)
    return result, rpm


def supports(family, values):
    """Check that the ordinary draft generates and has usable rotary ports."""
    try:
        stage = _draft(dict(family=family, parameters=values, angle=0))
        _eligible(family, stage['parameters'])
        child, _ = _ordinary(stage)
        _ports(child)
        _motion_data(child)
    except ValueError:
        return False
    return True


def _motion_data(child):
    from motion import build_plan
    nominal = build_plan(child)
    result = []
    for index in range(len(child.parts)):
        if index in nominal.flex:
            from motion import stage_flex_motion
            result.append(stage_flex_motion(child, index))
            continue
        if index not in nominal.poses:
            if child.parts[index].port.get('rpm'):
                raise ValueError(f'The moving component {child.parts[index].name} has no supported stage motion.')
            result.append(None)
            continue
        p = nominal.poses[index].parameters
        if p['kind'] == 'rotation':
            result.append(dict(kind='rigid', rate=p['rate'], axis=p['axis'], pivot=p['pivot']))
        elif p['kind'] == 'orbital':
            result.append(dict(kind='orbit', spin=p['spin_rate'], orbit=p['orbit_rate'],
                               axis=(0, 0, 1), center=(*p['center'], 0),
                               pivot=(*p.get('pivot_xy', (0, 0)), 0)))
        else:
            raise ValueError('The stage has an unsupported non-rigid motion.')
    return result


def _union_bounds(boxes):
    return [[fn(box[i][axis] for box in boxes) for axis in range(3)]
            for i, fn in enumerate((min, max))]


def _link_part(link):
    loops = [(z, circle(radius)) for z, radius in link['sections']]
    part = Part(f"S{link['from']+1}_to_S{link['to']+1}_Shaft", loops[0][1],
                width=link['length_mm'], frame=tuple(map(tuple, link['frame'])),
                role='support', color=(.65, .72, .8), bom_kind='interstage_shaft')
    if len(loops) > 2:
        part.stations = [dict(z=z, outer=loop, holes=[]) for z, loop in loops]
    part.port = dict(stage=link['to']+1, member='shaft', role='internal', rpm=link['rpm'],
                     pivot_xyz=link['origin'], axis_xyz=link['direction'])
    return part


def generate(stages, *, quality=None):
    """Validate all children, compute a rigid Rust plan, and publish one Design."""
    from engineering import attach_report, stage_summary
    from geometry_quality import normalize
    from precise_numbers import canonical
    from rust_geometry import call
    from rust_surfaces import surface

    stages, quality = drafts(stages), normalize(quality)
    collected, plans = [], []
    for index, stage in enumerate(stages):
        try:
            child, authored_rpm = _ordinary(stage, quality)
            ports, shafts = _ports(child)
            motions = _motion_data(child)
            removed = {shaft for role, shaft in shafts.items()
                       if (index > 0 if role == 'input' else index+1 < len(stages))}
            parts = [p for i, p in enumerate(child.parts) if i not in removed]
            boxes = [surface(p).call('solid_bounds') for p in child.parts]
            plans.append(dict(**ports, angle=canonical(stage['angle']) if isinstance(stage['angle'], str) else stage['angle'],
                              signed_ratio=child.analysis['signed_ratio'], bounds=_union_bounds(boxes),
                              parts=[dict(frame=_frame(p), motion=m, bounds=box)
                                     for i, (p, m, box) in enumerate(zip(child.parts, motions, boxes, strict=True))
                                     if i not in removed]))
            collected.append((child, parts, authored_rpm))
        except ValueError as error:
            raise ValueError(f'Stage {index+1}: {error}') from error
    values = {k: collected[0][0].values[k] for k in ('input_torque', 'efficiency')}
    values['input_rpm'] = collected[0][2]
    plan = call('stage_chain_plan', dict(input_rpm=source(values['input_rpm']), stages=plans))
    design = Design(FAMILY, values, quality=quality, stages=stages)
    design._stage_plan_inputs = plans
    mapping = []
    stage_results, stage_geometry = [], []
    for index, ((child, parts, rpm), row) in enumerate(zip(collected, plan['stages'], strict=True)):
        first = len(design.parts)
        for p, placement in zip(parts, row.pop('parts'), strict=True):
            p.name = f"S{index+1}_{p.name.removeprefix('S1_')}"
            p.frame, p.axis_x = tuple(map(tuple, placement['frame'])), False
            placement_motion = placement['motion']
            if placement_motion is not None:
                p.port.pop('axis', None)
                p.port = dict(p.port, stage=index+1, **placement_motion)
                p.port.setdefault('member', 'planet' if 'orbital_rpm' in p.port else 'shaft')
                p.port.setdefault('role', 'internal')
            elif p.port:
                p.port = dict(p.port, stage=index+1)
        design.parts.extend(parts)
        mapping.extend([index] * len(parts))
        row['family'] = child.family
        row['part_indices'] = list(range(first, len(design.parts)))
        stage_results.append(dict(**{k: row[k] for k in ('input_rpm', 'output_rpm', 'signed_ratio')},
                                  stage=index+1, kind=child.family))
        design.requirements.extend(f'Stage {index+1}: {line}' for line in child.requirements)
        design.notes.extend(f'Stage {index+1}: {line}' for line in child.notes)
        child_values = dict(child.values)
        attach(child_values, 'input_rpm', rpm)
        stage_geometry.append(dict(index=index, family=child.family, values=child_values,
                                   summary=stage_summary(child),
                                   geometry={key: child.analysis[key] for key in ('bevel_pair', 'hypoid')
                                             if key in child.analysis}))
    for link in plan['links']:
        link['part_index'] = len(design.parts)
        design.parts.append(_link_part(link))
        mapping.append(link['to'])
    design.analysis.update(stage_chain=dict(stages=plan['stages'], links=plan['links'], part_to_stage=mapping),
                           signed_ratio=plan['signed_ratio'],
                           kinematics=dict(scheme=FAMILY, label='Ordered transmission', stage_results=stage_results),
                           stage_parameters=stage_geometry)
    design.analysis['meshes'] = [
        dict({k: v for k, v in mesh.items() if k != 'forces'}, stage=i+1, torque_factor=None)
        for i, (child, _, _) in enumerate(collected) for mesh in child.analysis.get('meshes', [])
    ]
    design.analysis['tooth_profiles'] = [dict(part=p.name, **p.profile_metadata['tooth_profile'])
                                         for p in design.parts if 'tooth_profile' in p.profile_metadata]
    design.metrics = [' → '.join(child.family.title() for child, _, _ in collected),
                      f"Input/output ratio {plan['signed_ratio']:+.6g}:1"]
    design.requirements.append('Complete nominal shaft fits, keys, retention and supports in CAD.')
    design.notes.append('Relative speed signs use local right-hand axes. Nominal packing checks all stages and shaft spans; verify full-motion interference and manufacturing fits.')
    attach_report(design)
    return design


def with_input_rpm(design, rpm):
    """Return a speed-only snapshot, reusing surfaces and preserving exact input."""
    from math import tau
    from rust_geometry import call
    if design.stages is None or hasattr(design, 'export_scope'):
        raise ValueError('A complete ordered transmission is required.')
    rpm = _checked_rpm(rpm)
    planned = call('stage_chain_plan', dict(input_rpm=source(rpm), stages=design._stage_plan_inputs))
    result = copy(design)
    result.stages = deepcopy(design.stages)
    attach(result.stages[0]['parameters'], 'input_rpm', rpm)
    result.values = dict(result.values, input_rpm=float(rpm))
    result.parts = [copy(p) for p in design.parts]
    analysis = result.analysis = dict(design.analysis)
    chain = analysis['stage_chain'] = deepcopy(analysis['stage_chain'])
    kinematics = analysis['kinematics'] = deepcopy(analysis['kinematics'])
    stage_parameters = list(analysis['stage_parameters'])
    first_params = dict(stage_parameters[0]['values'])
    attach(first_params, 'input_rpm', rpm)
    stage_parameters[0] = dict(stage_parameters[0], values=first_params)
    analysis['stage_parameters'] = stage_parameters
    for row, kinematic, current in zip(chain['stages'], kinematics['stage_results'], planned['stages'], strict=True):
        rates = {k: current[k] for k in ('input_rpm', 'output_rpm')}
        row.update(rates)
        kinematic.update(rates)
        for index, part in zip(row['part_indices'], current['parts'], strict=True):
            if part['motion'] is not None:
                old = result.parts[index].port
                result.parts[index].port = dict(old, **part['motion'])
    for link, current in zip(chain['links'], planned['links'], strict=True):
        link['rpm'] = current['rpm']
        part = result.parts[link['part_index']]
        part.port = dict(part.port, rpm=link['rpm'])
    output = planned['stages'][-1]['output_rpm']
    power = float(rpm) * result.values['input_torque'] * tau / 60
    eta = analysis['assumed_efficiency']
    analysis['input'] = dict(analysis['input'], rpm=float(rpm), power_W=power)
    analysis['output'] = dict(analysis['output'], rpm=output, power_W=power*eta)
    nominal = (f"Nominal output {output:.2f} rpm · estimated torque "
               f"{analysis['output']['torque_magnitude_Nm']:.3f} N·m (assumed η {eta*100:g}%)")
    result.metrics = [nominal if text.startswith('Nominal output ') else text for text in design.metrics]
    return result


def project(design):
    from component_sheets import normalize
    from geometry_quality import settings
    if design.stages is None:
        raise ValueError('Expected an ordered transmission.')
    result = dict(format=PROJECT_FORMAT, stages=deepcopy(design.stages))
    if settings(design):
        result['quality'] = settings(design)
    if metadata := normalize(design.component_sheets):
        result['component_sheets'] = metadata
    return result


def from_project(value):
    """Load a complete chain project. No fallback to a standalone model."""
    from component_sheets import normalize
    if (not isinstance(value, dict) or value.get('format') != PROJECT_FORMAT
            or set(value) - {'format', 'stages', 'quality', 'component_sheets'}):
        raise ValueError('Expected a complete ordered transmission project.')
    metadata = normalize(value.get('component_sheets'))
    design = generate(value.get('stages'), quality=value.get('quality'))
    design.component_sheets = metadata
    return design


def stage_bounds(design, index, *, purpose='preview'):
    """Nominal world bounds of the active child alone, excluding all links."""
    from geometry_quality import part
    from rust_surfaces import surface
    if design.stages is None or hasattr(design, 'export_scope'):
        raise ValueError('Stage bounds require a complete ordered transmission.')
    rows = design.analysis['stage_chain']['stages']
    _index(index, len(rows))
    return _union_bounds([surface(part(design, design.parts[i], purpose)).call('solid_bounds')
                          for i in rows[index]['part_indices']])
