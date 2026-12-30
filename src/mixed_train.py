# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Mixed multistage train: composition of validated planetary and parallel stages.

All mechanical decisions — ratios, speeds, axis positions, stage datum planes,
shaft spans and link types — come from the shared Rust operation
`mixed_train_plan`. This adapter supplies the existing validated single-stage
child geometry, collects the real tooth-plane envelope and bore seats from it,
sends one plan request, places every component exactly as instructed and
refreshes ports from the returned member rates. There is no fallback solver
and no Python replica of the kinematics.

Conventions: signed_ratio is input/output, matching engineering.attach_report;
rotation_rad is the pair placement angle in radians and zero for planetary
stages; a real parallel stage keeps its overlapping input/output seats because
its two axes differ. The stage member that carries motion determines the
connection; every part keeps exactly one port identity from the plan.
"""
from copy import deepcopy
from math import acos, cos, hypot, isfinite, pi, sin

from geometry import Design, Part, circle
from parameter_errors import ParameterError, field_context
from precise_numbers import PreciseFloat, attach, from_text, restore

KINDS = {'planetary': 'Planetary · sun input, carrier output',
         'parallel': 'Parallel spur pair'}
LINKS = {'plain': 'Plain solid shaft', 'hollow': 'Hollow shaft'}
DEFAULT_KINDS = {1: 'planetary', 2: 'planetary', 3: 'parallel', 4: 'planetary'}
CHILD_INPUT_RPM = 1500
_INPUT_KEYS = ('input_rpm', 'bore', 'width')
_LOAD_KEYS = ('input_torque', 'efficiency')
INTEGER_KEYS = {'stage_count'} | {f'{name}{n}' for name in
                                  ('sun', 'planet', 'planets', 'pinion', 'wheel')
                                  for n in range(1, 5)}


def _bodies():
    """Union of the planetary and parallel construction bodies."""
    from construction_presets import PRESETS
    result = {'standard': 'Standard'}
    for family in ('planetary', 'parallel'):
        for key, label in PRESETS[family].items():
            result.setdefault(key, label)
    return result


def options():
    """{key: (label, {id: label}, default)} for the stage editor and agent."""
    bodies = _bodies()
    result = {}
    for n in range(1, 5):
        result[f'kind{n}'] = (f'Stage {n} · type', dict(KINDS), DEFAULT_KINDS[n])
        result[f'body{n}'] = (f'Stage {n} · construction', dict(bodies), 'standard')
        if n > 1:
            result[f'link{n}'] = (f'Stage {n} · incoming connection',
                                  dict(LINKS), 'plain')
    return result


def specs():
    """Six-tuple numeric specs; kind/body/link choices live in options()."""
    result = [('stage_count', 'Number of stages', 3, 1, 4, 1),
              ('input_rpm', 'Input speed [rpm]', 3000, -100000, 100000, 1),
              ('bore', 'Shaft bore diameter [mm]', 6, 0.5, 100, 0.5),
              ('width', 'Face width [mm]', 10, 1, 100, 1)]
    for n in range(1, 5):
        result.append((f'module{n}', f'Normal module · stage {n} [mm]',
                       1.5 if n == 3 else 2, 0.1, 10, 0.1))
    for n in range(1, 5):
        result.append((f'sun{n}', f'Sun teeth · stage {n}', 18, 8, 80, 1))
        result.append((f'planet{n}', f'Planet teeth · stage {n}', 12, 8, 60, 1))
        result.append((f'planets{n}', f'Planet count · stage {n}', 4, 2, 6, 1))
    for n in range(1, 5):
        result.append((f'pinion{n}', f'Pinion teeth · stage {n}', 18, 12, 100, 1))
        result.append((f'wheel{n}', f'Wheel teeth · stage {n}', 54, 22, 200, 1))
        result.append((f'angle{n}', f'Wheel axis angle · stage {n} [°]', 10, 0, 360, 1))
    for n in range(2, 5):
        result.append((f'spacing{n}', f'Stage spacing · stage {n} [mm]', 29, 0, 200, 0.5))
    from engineering import LOAD_FIELDS
    result.extend(LOAD_FIELDS[1:])
    return result


def _number(supplied, key, label, default, low, high, integer):
    """One validated active value, mirroring the family parameter contract."""
    from rust_geometry import call
    v = supplied.get(key, default)
    if isinstance(v, bool):
        raise ParameterError('number.required', (key,),
                             f'{label}: a numeric value is required', kind='input')
    if isinstance(v, str):
        try:
            v = from_text(v)
        except ValueError as error:
            raise ParameterError('number.required', (key,),
                                 f'{label}: a numeric value is required',
                                 kind='input') from error
    exact = v if isinstance(v, PreciseFloat) else None
    if exact is not None:
        try:
            call('validate_number', dict(value=exact.expression, lower=low,
                                         upper=high, integer=integer,
                                         compatibility_value=float(v)))
        except ValueError as error:
            number = float(v)
            violation = 'lower' if number < low else 'upper' if number > high else None
            limits = {key: dict(lower=low, upper=high, violation=violation)} \
                if violation and isfinite(number) else {}
            raise ParameterError('number.domain', (key,), label + ': ' + str(error),
                                 kind='input', limits=limits) from error
    try:
        v = float(v)
    except (ValueError, TypeError, OverflowError) as error:
        raise ParameterError('number.required', (key,),
                             f'{label}: a numeric value is required', kind='input') from error
    if not isfinite(v) or not low <= v <= high:
        raise ParameterError('number.bounds', (key,),
                             f'{label}: must be between {low} and {high}', kind='input',
                             limits={key: dict(lower=low, upper=high,
                                               violation='lower' if v < low
                                               else 'upper' if v > high else None)})
    if integer:
        if v != int(v):
            raise ParameterError('number.integer', (key,),
                                 f'{label}: an integer is required', kind='input')
        v = int(v)
    return v, exact


def normalize(supplied):
    """Resolve the mixed schema: active values, sources and stage rules only."""
    from construction_presets import PRESETS, validate_preset

    if 'construction_preset' in supplied:
        validate_preset('planetary', 'mixed', supplied['construction_preset'])
    supplied = restore(dict(supplied))
    spec_map = {spec[0]: spec for spec in specs()}
    result = {'variant': 'mixed'}

    def take(key):
        label, default, low, high, step = spec_map[key][1:6]
        v, exact = _number(supplied, key, label, default, low, high,
                           key in INTEGER_KEYS)
        attach(result, key, PreciseFloat(v, exact.expression)
               if exact is not None and key not in INTEGER_KEYS else v)
        return result[key]

    stage_count = take('stage_count')
    for key in _INPUT_KEYS:
        take(key)
    for key in _LOAD_KEYS:
        take(key)
    for n in range(1, stage_count + 1):
        kind = supplied.get(f'kind{n}', DEFAULT_KINDS[n])
        if not isinstance(kind, str) or kind not in KINDS:
            raise ParameterError('mixed.kind', (f'kind{n}',),
                                 f'Stage {n}: choose a planetary or parallel stage.',
                                 kind='input')
        result[f'kind{n}'] = kind
        # The schema keeps the union of bodies; each stage accepts only the
        # constructions of its own family (the editor narrows the list).
        body = supplied.get(f'body{n}', 'standard')
        if not isinstance(body, str) or body not in PRESETS[kind]:
            raise ParameterError('mixed.body', (f'body{n}',),
                                 f'Stage {n}: unknown construction body for a '
                                 f'{kind} stage.', kind='input')
        result[f'body{n}'] = body
        take(f'module{n}')
        if kind == 'planetary':
            take(f'sun{n}')
            take(f'planet{n}')
            take(f'planets{n}')
        else:
            pinion, wheel = take(f'pinion{n}'), take(f'wheel{n}')
            take(f'angle{n}')
            if wheel <= pinion:
                raise ParameterError('parallel.reduction', (f'pinion{n}', f'wheel{n}'),
                                     'For a reducer, choose more driven wheel teeth '
                                     'than pinion teeth.',
                                     'Increase the wheel tooth count or reduce the '
                                     'pinion tooth count.',
                                      limits={f'pinion{n}': dict(upper=wheel - 1),
                                              f'wheel{n}': dict(lower=pinion + 1)})
        _validate_stage(kind, n, result)
        if n > 1:
            link = supplied.get(f'link{n}', 'plain')
            # An unsupported link must never silently become plain.
            if not isinstance(link, str) or link not in LINKS:
                raise ParameterError('mixed.link', (f'link{n}',),
                                     f'Stage {n}: unsupported incoming connection.',
                                     'Choose a plain or hollow link.', kind='input')
            result[f'link{n}'] = link
            take(f'spacing{n}')
    return result


def _child_values(kind, v, n):
    """The single-stage child input for one mixed stage.

    Children always use the plain spur construction of their family; the
    mixed schema owns the stage keys, this maps them onto child keys. There
    is no per-stage backlash draft: children keep the shared default
    tangential backlash used by their own validators.
    """
    from geometry import defaults
    child = defaults(kind, 'spur')
    child.update(module=v[f'module{n}'], width=v['width'], bore=v['bore'],
                 pressure=25 if kind == 'planetary' else 20)
    if kind == 'planetary':
        child.update(sun=v[f'sun{n}'], planet=v[f'planet{n}'],
                     planets=v[f'planets{n}'])
    else:
        child.update(pinion=v[f'pinion{n}'], wheel=v[f'wheel{n}'],
                     output_bore=v['bore'])
    # Children receive a positive nominal speed; the composed plan carries the
    # signed/zero operating rates separately.
    child['input_rpm'] = abs(v['input_rpm']) or CHILD_INPUT_RPM
    return child


def _child_fields(n):
    return {**{key: f'{key}{n}' for key in
               ('module', 'sun', 'planet', 'planets', 'pinion', 'wheel')},
            **{key: key for key in (*_INPUT_KEYS, *_LOAD_KEYS)},
            'teeth': f'sun{n}', 'output_bore': 'bore',
            'construction_preset': f'body{n}'}


def _validate_stage(kind, n, result):
    """Use the child geometry constraints and report numbered stage fields."""
    from geometry import validate
    with field_context(_child_fields(n)):
        validate(kind, _child_values(kind, result, n))


def _child(kind, v, n, quality):
    """One validated single-stage child plus its real seats and envelope."""
    from geometry import generate
    child_values = _child_values(kind, v, n)
    with field_context(_child_fields(n)):
        design = generate(kind, child_values, quality=quality)
        base_requirements = len(design.requirements)
        body = v.get(f'body{n}', 'standard')
        if body != 'standard':
            from construction_presets import apply as apply_preset
            apply_preset(design, body)
    removed = {'Shaft_input', 'S1_Shaft_output'} if kind == 'planetary' \
        else {'Shaft_input', 'Shaft_output'}
    kept = [p for p in design.parts if p.name not in removed]
    if kind == 'planetary':
        from geometry import circle_info
        # A sampled hole is inscribed: its edges must clear the shaft too.
        shaft_radius = v['bore'] / 2
        for part in kept:
            if part.bom_kind in ('carrier_bearing', 'end_bearing'):
                hole = part.holes[0]
                x, y, radius = circle_info(hole)
                if radius * cos(pi / len(hole)) <= shaft_radius:
                    count = int(pi / acos(shaft_radius / radius)) + 1
                    part.holes[0] = circle(radius, count, (x, y))
        sun = next(p for p in kept if p.name == 'S1_Sun')
        flange = next(p for p in kept if p.name == 'S1_Flange_output')
        seats = ((sun.z, sun.z + sun.width), (flange.z, flange.z + flange.width))
        center_distance = None
    else:
        pinion = next(p for p in kept if p.name == 'S1_Pinion')
        wheel = next(p for p in kept if p.name == 'S1_Wheel')
        seats = ((pinion.z, pinion.z + pinion.width),
                 (wheel.z, wheel.z + wheel.width))
        center_distance = design.analysis['meshes'][0]['center_distance_mm']
    envelope = (min(p.z for p in kept), max(p.z + p.width for p in kept))
    meshes = []
    for mesh in design.analysis['meshes']:
        mesh.pop('forces', None)
        mesh['torque_factor'] = None
        mesh['stage'] = n
        meshes.append(mesh)
    # Keep body-specific assembly instructions; child bearing catalog options
    # do not apply to a composed train.
    requirements = [f'Stage {n}: {line}' for line in design.requirements[base_requirements:]]
    return dict(parts=kept, seats=seats, envelope=envelope, requirements=requirements,
                center_distance_mm=center_distance, meshes=meshes)


def _plan_mapping(count):
    """Remap kernel stage-field identities onto the project stage keys."""
    mapping = {'input_rpm': 'input_rpm', 'bore': 'bore'}
    keys = ('kind', 'module', 'spacing', 'link', 'sun', 'planet', 'planets',
            'pinion', 'wheel', 'angle')
    for i in range(count):
        for key in keys:
            mapping[f'stages[{i}].{key}'] = f'{key}{i + 1}'
    return mapping


def generate(values, quality=None):
    """Compose the mixed train; the Rust plan owns every mechanical decision."""
    from rust_geometry import call
    v = normalize(values)
    from geometry_quality import normalize as quality_normalize
    d = Design('planetary', v, quality=quality_normalize(quality))
    count = v['stage_count']
    plan_inputs = {'input_rpm': v['input_rpm'], 'bore': v['bore'], 'stages': []}
    collected = []
    for n in range(1, count + 1):
        kind = v[f'kind{n}']
        child = _child(kind, v, n, quality)
        seats = child['seats']
        stage = {'kind': kind, 'module': v[f'module{n}'],
                 'z_min': child['envelope'][0], 'z_max': child['envelope'][1],
                 'input_start': seats[0][0], 'input_end': seats[0][1],
                 'output_start': seats[1][0], 'output_end': seats[1][1]}
        if n > 1:
            stage['spacing'] = v[f'spacing{n}']
            stage['link'] = v[f'link{n}']
        if kind == 'planetary':
            stage.update(sun=v[f'sun{n}'], planet=v[f'planet{n}'],
                         planets=v[f'planets{n}'])
        else:
            stage.update(pinion=v[f'pinion{n}'], wheel=v[f'wheel{n}'],
                         angle=v[f'angle{n}'],
                         center_distance_mm=child['center_distance_mm'])
        plan_inputs['stages'].append(stage)
        collected.append((n, kind, child))
    with field_context(_plan_mapping(count)):
        plan = call('mixed_train_plan', plan_inputs)
    _place(d, plan, collected)
    rows = plan['stage_results']
    d.analysis['signed_ratio'] = plan['signed_ratio']
    path = ' → '.join(KINDS[v[f'kind{n}']].split(' · ')[0] for n in range(1, count + 1))
    d.analysis['kinematics'] = {'scheme': 'mixed', 'label': f'Mixed train · {path}',
                                'stage_results': rows}
    d.analysis['meshes'] = [mesh for _, _, child in collected for mesh in child['meshes']]
    d.requirements.extend(line for _, _, child in collected for line in child['requirements'])
    # Immutable plan inputs keep rate-only recalculation independent of drafts.
    d.analysis['mixed_plan_inputs'] = deepcopy(plan_inputs)
    d.metrics = [f'1 mixed stage · {path}' if count == 1 else f'{count} mixed stages · {path}',
                 f"Input/output ratio {plan['signed_ratio']:+.6g}:1"]
    # Both meshes in a planetary stage share the same centre distance.
    distances = [child['meshes'][0]['center_distance_mm'] for _, _, child in collected]
    d.metrics.append('Stage centre distances: '
                     + ' / '.join(f'{q:.3f}' for q in distances) + ' mm')
    d.notes.extend([
        'Mixed multistage: each planetary stage keeps its fixed ring, sun input and '
        'carrier output; parallel stages are external spur pairs. All ratios, speeds, '
        'axis positions and shaft spans come from the shared mixed_train_plan operation.',
        'Shafts are nominal continuous spans from the plan: fits, keys, retainers, '
        'bearings and housing attachments are finished in CAD. No load capacity or '
        'manufacturing qualification is established.',
    ])
    from engineering import attach_report
    attach_report(d)
    d.analysis['tooth_profiles'] = [dict(part=p.name, **p.profile_metadata['tooth_profile'])
                                    for p in d.parts if 'tooth_profile' in p.profile_metadata]
    treated = [dict(part=p.name, **p.profile_metadata['tooth_profile']['tip_treatment'])
               for p in d.parts if p.profile_metadata.get('tooth_profile', {}).get('tip_treatment')]
    if treated:
        d.analysis['tooth_tip_treatments'] = treated
    return d


def _member(part, kind, suffix):
    source = part.port or {}
    member = source.get('member')
    if kind == 'parallel':
        return {'A': 'pinion', 'B': 'wheel'}.get(member) or {
            'Pinion': 'pinion', 'Wheel': 'wheel'}.get(suffix, 'frame')
    if member in ('sun', 'carrier', 'planet', 'ring'):
        return member
    tag, _, number = suffix.partition('_')
    if tag == 'Planet' and number.isdigit():
        return 'planet'
    if suffix.startswith('Pin_planet_') or suffix in ('Flange_output', 'PlanetCarrier_lower'):
        return 'carrier'
    return 'sun' if suffix == 'Sun' else 'ring'


def _rotate_pair_part(part, angle):
    """Rotate local detail while keeping the concentric bore aligned to the shaft."""
    from construction_core import rotate_wheel_geometry
    from geometry import circle_info

    holes = part.holes
    sections = [station['holes'] for station in part.stations]
    mesh = part.mesh

    def axial_radius(loop):
        profile = circle_info(loop)
        if profile and hypot(*profile[:2]) < 1e-9:
            return profile[2]
        return None

    radii = [axial_radius(loop) for loop in holes]
    rotate_wheel_geometry(part, angle)
    for index, radius in enumerate(radii):
        if radius is not None:
            part.holes[index] = holes[index]
    for station, loops in zip(part.stations, sections, strict=True):
        for index, loop in enumerate(loops):
            if axial_radius(loop) is not None:
                station['holes'][index] = loop
    if mesh and any(radius is not None for radius in radii):
        bore_radii = [radius for radius in radii if radius is not None]
        for face, old_face in zip(part.mesh, mesh, strict=True):
            for loop, old_loop in zip(face, old_face, strict=True):
                for index, point in enumerate(old_loop):
                    if any(abs(hypot(*point[:2]) - radius) < 1e-9 for radius in bore_radii):
                        loop[index] = point


def _place(design, plan, collected):
    """Move and rename child parts exactly as the plan instructs, then add shafts."""
    from geometry import circle_info

    rows = {row['stage']: row for row in plan['stage_results']}
    roles = {'sun': 'input', 'carrier': 'output', 'planet': 'internal',
             'ring': 'fixed', 'pinion': 'input', 'wheel': 'output', 'frame': 'fixed'}
    colors = {'input': (0.96, 0.66, 0.33), 'output': (0.23, 0.75, 0.65),
              'fixed': (0.5, 0.55, 0.63)}
    for n, kind, child in collected:
        row = rows[n]
        origin, output = tuple(row['origin_xy']), tuple(row['output_xy'])
        ox, oy = origin
        rotation = row['rotation_rad']
        c, s = cos(rotation), sin(rotation)
        for p in child['parts']:
            suffix = p.name.removeprefix('S1_')
            member = _member(p, kind, suffix)
            p.name = f'S{n}_{suffix}'
            x, y = p.center
            p.center = (ox + c*x - s*y, oy + s*x + c*y)
            p.z += row['z_mm']
            pivot = output if member == 'wheel' else origin
            if kind == 'parallel':
                if suffix in ('Pinion', 'Wheel'):
                    p.center = pivot
                if rotation:
                    _rotate_pair_part(p, rotation)
            else:
                # Only the actual journal pins and ring rods need resampling.
                # Cage bridges and ties already match their own section seats.
                if p.bom_kind == 'planet_pin' or suffix.startswith('TieRod_ring_'):
                    px, py, radius = circle_info(p.outer)
                    p.outer = circle(radius, 48 if p.bom_kind == 'planet_pin' else 32,
                                     center=(px, py))
            rate = row['rates_rpm'].get(member, 0.)
            role = roles[member]
            p.port = dict(stage=n, member=member, role=role, rpm=rate, pivot_xy=pivot)
            if member == 'planet':
                # Rust planet spin, rigid pins on the carrier orbit.
                p.port['orbital_rpm'] = row['rates_rpm']['carrier']
            p.color = colors.get(role, p.color)
        design.parts.extend(child['parts'])
    for shaft in plan['shafts']:
        stage, role = shaft['stage'], shaft['role']
        center = tuple(shaft['center_xy'])
        name = (f'S{stage}_Shaft_input' if role == 'input'
                else f'S{stage}_Shaft_output' if role == 'output'
                else f'S{stage}_Shaft_intermediate')
        p = Part(name, circle(shaft['radius_mm']),
                 [circle(shaft['bore_radius_mm'])] if shaft['bore_radius_mm'] else [],
                 shaft['width'], shaft['z_mm'], center, role='support',
                 color=(0.65, 0.72, 0.8))
        p.port = dict(stage=stage, member=role, role=role, rpm=shaft['rpm'],
                      pivot_xy=center)
        design.parts.append(p)


def apply_rates(design):
    """Refresh stage results and port rates in place; never regenerate geometry.

    Copy the plan inputs and replace their speed with design.values['input_rpm'].
    Motion owns the scalar input/output and power update.
    """
    from rust_geometry import call
    inputs = deepcopy(design.analysis['mixed_plan_inputs'])
    inputs['input_rpm'] = design.values['input_rpm']
    with field_context(_plan_mapping(len(inputs['stages']))):
        plan = call('mixed_train_plan', inputs)
    rows = {row['stage']: row for row in plan['stage_results']}
    design.analysis['mixed_plan_inputs'] = inputs
    design.analysis['kinematics']['stage_results'] = list(plan['stage_results'])
    design.analysis['signed_ratio'] = plan['signed_ratio']
    shafts = {(row['stage'], row['role']): row for row in plan['shafts']}
    for p in design.parts:
        port = p.port
        if not port or 'stage' not in port:
            continue
        row = rows.get(port['stage'])
        member = port.get('member')
        if row is not None and member in row['rates_rpm']:
            port['rpm'] = row['rates_rpm'][member]
            if member == 'planet':
                port['orbital_rpm'] = row['rates_rpm']['carrier']
        else:
            shaft = shafts.get((port['stage'], member))
            if shaft is not None:
                port['rpm'] = shaft['rpm']
    return design
