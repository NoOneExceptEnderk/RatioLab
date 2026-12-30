# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Native SolidCraft recipe for the nominal cylindrical ZA worm pair."""
from bisect import bisect_right
from itertools import accumulate
from math import hypot, isclose, sqrt

from precise_numbers import SOURCE_KEY
from rust_geometry import call
from solid_geometry import signature
from solidcraft_recipe import _live_input


GROUP_PREFIX = 'RatioLab_ZA_'
SCHEMA = 'ratiolab.solidcraft-native-za/1'
LOFT_LAYOUT = 2
SECTIONS = 13
FIT_POINTS = (17, 17, 9, 17, 17, 9)


def topology(values):
    return (values['starts'], values['worm_hand'], values['journal_length'] > 0,
            values['bore'] > 0, values['wheel_bore'] > 0)


def supported(design):
    return (design.family == 'worm' and design.values['variant'] == 'za'
            and design.values.get('construction_preset', 'standard') == 'standard'
            and [part.name for part in design.parts] == ['Screw_ZA', 'Wheel_generated']
            and not any(part.machining for part in design.parts))


def _section(values, fraction):
    return call('worm_section', {'values': values, 'height': fraction * values['width']})


def _curve(section, index, t):
    return call('worm_section_curve', {'section': section, 'index': index, 't': t})


def _station_fractions(values):
    """Space stations more closely where the nominal section changes faster."""
    intervals = 8
    profiles = []
    for i in range(-2 * intervals, 2 * intervals + 1):
        section = _section(values, i / (4 * intervals))
        profiles.append([_curve(section, segment, t)
                         for segment in (0, 1, 3, 4) for t in (0., .25, .5, .75, 1.)])
    deviations = []
    for i in range(0, 4 * intervals, 2):
        deviations.append(max(hypot(r[0] - (p[0] + q[0]) / 2, r[1] - (p[1] + q[1]) / 2)
                              for p, r, q in zip(*profiles[i:i + 3])))
    # At constant curvature the chord error scales with the square of the
    # interval. Use both sides so the measured asymmetry cannot skew the loft.
    densities = [sqrt(max(a, b, 1e-12)) for a, b in
                 zip(reversed(deviations[:intervals]), deviations[intervals:])]
    cumulative = list(accumulate(densities, initial=0.))
    half = SECTIONS // 2
    positive = []
    for j in range(1, half):
        target = cumulative[-1] * j / half
        i = bisect_right(cumulative, target) - 1
        part = (target - cumulative[i]) / densities[i]
        positive.append((i + part) / (2 * intervals))
    positive.append(.5)
    return [-fraction for fraction in reversed(positive)] + [0.] + positive


def _sections(values, prefix, layout=LOFT_LAYOUT):
    """Fit the nominal flanks, transitions, root and tip at each station."""
    legacy = layout == 1
    fractions = (-.5, -.25, 0., .25, .5) if legacy else _station_fractions(values)
    counts = (9,) * 6 if legacy else FIT_POINTS
    for i, fraction in enumerate(fractions, 1):
        section = _section(values, fraction)
        coordinates = {}
        curves = []
        for segment, count in enumerate(counts):
            line = [curves[-1][-1]] if segment else []
            for j in range(bool(segment), count):
                xy = _curve(section, segment, j / (count - 1))
                point = f'p{len(coordinates) + 1}'
                key = f'{prefix}S{i}P{len(coordinates) + 1}'
                coordinates[point] = (key, xy)
                line.append(point)
            curves.append(line)
        yield fraction, coordinates, curves


def _inputs(values, inputs, sections, prefix, layout):
    editable = values.get(SOURCE_KEY, {})
    for key, (name, unit) in inputs.items():
        yield name, _live_input(editable.get(key, values[key]), unit), unit
    for i, (fraction, coords, _) in enumerate(sections, 1):
        if layout == LOFT_LAYOUT:
            yield f'{prefix}S{i}Fraction', _live_input(fraction, ''), ''
        for stem, (x, y) in coords.values():
            for suffix, value in (('X', x), ('Y', y)):
                yield stem + suffix, _live_input(value, 'mm'), 'mm'


def _screw(add, group, v, p):
    tag = group + ' screw'
    start = f'-{p.length}/2'
    stop = f'{p.length}/2'
    for i in range(v['starts']):
        profile = f'{tag} axial profile {i + 1}'
        ridge = tag if i == 0 else f'{tag} ridge {i + 1}'
        # Start a whole turn early to preserve phase when the caps are trimmed.
        origin = f'{start}-{p.lead}+{i}*{p.pitch}'
        add('sketch.create', name=profile, plane={'origin': [origin, 0, 0],
            'x_dir': [0, 0, -1], 'y_dir': [1, 0, 0]})
        root = f'{p.root}-{p.overlap}'
        add('sketch.line', points=[[root, f'-{p.half_root}'], [p.tip, f'-{p.half_tip}'],
                                  [p.tip, p.half_tip], [root, p.half_root]], closed=True)
        add('sketch.finish')
        add('solid.coil', sketch=profile, height=f'{p.length}+2*{p.lead}', pitch=p.lead,
            axis='X', clockwise=v['worm_hand'] < 0, operation='new', body_name=ridge,
            name=f'{tag} Coil {i + 1}')
        add('solid.cylinder', radius=f'{p.tip}+1 mm', height=p.length, base=[start, 0, 0],
            axis='X', operation='intersect', targets=[ridge], name=f'{tag} end trim {i + 1}')
        if i == 0:
            add('solid.cylinder', radius=p.root, height=p.length, base=[start, 0, 0],
                axis='X', operation='join', targets=[tag], name=f'{tag} core')
        else:
            add('solid.combine', target=tag, tools=[ridge], operation='join', name=f'{tag} join start {i + 1}')

    if v['journal_length'] > 0:
        # The journals meet the planar caps of the cylindrical core.
        for side, base in (('left', f'{start}-{p.journal_length}'), ('right', stop)):
            add('solid.cylinder', diameter=p.journal_diameter, height=p.journal_length,
                base=[base, 0, 0], axis='X', operation='join', targets=[tag], name=f'{tag} {side} journal')
    if v['bore'] > 0:
        total = f'{p.length}+2*{p.journal_length}'
        add('solid.cylinder', diameter=p.bore, height=total, base=[f'-({total})/2', 0, 0],
            axis='X', operation='cut', targets=[tag], name=f'{tag} bore')
    return tag


def _wheel(add, group, v, p, sections, prefix):
    tag = group + ' wheel'
    axis = tag + ' axis'
    axis_sketch = axis + ' sketch'
    cy = f'-{p.center}'
    half = f'{p.width}/2'
    add('sketch.create', name=axis_sketch, plane={'origin': [0, cy, 0],
        'x_dir': [1, 0, 0], 'y_dir': [0, 0, 1]})
    add('sketch.line', points=[[0, f'-{half}'], [0, half]], construction=True, infer=False)
    add('sketch.finish')
    add('construct.axis.edge', edge={'sketch': axis_sketch, 'curve': 'l1'}, name=axis)

    loft_sections = []
    for i, (_, coords, curves) in enumerate(sections, 1):
        name = f'{tag} sector section {i}'
        add('sketch.create', name=name, plane={'origin': [0, cy, f'{prefix}S{i}Fraction*{p.width}'],
            'x_dir': [1, 0, 0], 'y_dir': [0, 1, 0]})
        for point, (key, _) in coords.items():
            add('sketch.point', point=[key + 'X', key + 'Y'], id=point, connect=False)
        for curve in curves:
            add('sketch.spline.fit_point', points=curve)
        add('sketch.line', points=['s6.end', 'origin', 's1.start'], infer=False)
        add('sketch.finish')
        loft_sections.append({'sketch': name})
    # The first and last rays differ by exactly one tooth pitch. Adjacent
    # sectors share their radial faces, so the CAD can join them in the pattern.
    add('solid.loft', sections=loft_sections, operation='new', body_name=tag, name=tag + ' tooth sector')
    add('solid.pattern.circular', bodies=[tag], axis=axis, count=p.teeth, join=True)
    if v['wheel_bore'] > 0:
        add('solid.cylinder', diameter=p.wheel_bore, height=p.width, base=[0, cy, f'-{half}'],
            axis='Z', operation='cut', targets=[tag], name=tag + ' bore')
    return tag


def compile(design, bindings, token):
    from types import SimpleNamespace

    values = design.values
    group = GROUP_PREFIX + token
    prefix = 'Za' + token
    inputs = {key: (prefix + binding['name'], binding['unit'])
              for key, binding in bindings.items() if key != 'length'}
    section_data = list(_sections(values, prefix))
    commands = []

    def add(command, **params):
        commands.append({'command': command, 'params': params})

    add('component.activate', component='root')
    add('component.create', name=group)
    add('component.activate', component=group)
    sources = values.get(SOURCE_KEY, {})
    for key, binding in bindings.items():
        add('parameters.add', name=binding['name'], unit=binding['unit'],
            expression=_live_input(sources.get(key, values[key]), binding['unit']),
            comment=binding['comment'], favorite=True)
    for name, expression, unit in _inputs(values, inputs, section_data, prefix, LOFT_LAYOUT):
        add('parameters.add', name=name, expression=expression, unit=unit)

    p = SimpleNamespace(**{key: name for key, (name, _) in inputs.items()}, length=bindings['length']['name'])

    def derived(key, expression):
        name = prefix + key.title().replace('_', '')
        setattr(p, key, name)
        add('parameters.add', name=name, expression=expression, unit='mm')

    derived('pitch_radius', f'{p.diameter}/2')
    derived('pitch', f'pi*{p.module}')
    derived('lead', f'{p.pitch}*{p.starts}')
    derived('root', f'{p.pitch_radius}-1.25*{p.module}')
    derived('tip', f'{p.pitch_radius}+{p.module}')
    derived('overlap', f'0.05*{p.module}')
    derived('half_root', f'{p.pitch}/4-({p.root}-{p.overlap}-{p.pitch_radius})*tan({p.pressure})-{p.backlash}/4')
    derived('half_tip', f'{p.pitch}/4-({p.tip}-{p.pitch_radius})*tan({p.pressure})-{p.backlash}/4')
    derived('center', f'{p.pitch_radius}+{p.module}*{p.teeth}/2')
    bodies = [_screw(add, group, values, p), _wheel(add, group, values, p, section_data, prefix)]
    add('component.activate', component='root')
    return {'group': group, 'token': token, 'commands': commands, 'bodies': bodies}


def updates(design, bindings, token, rows, layout):
    prefix = 'Za' + token
    inputs = {key: (prefix + binding['name'], binding['unit'])
              for key, binding in bindings.items() if key != 'length'}
    section_data = list(_sections(design.values, prefix, layout))
    return [{'command': 'parameters.change', 'params': {'name': name, 'expression': expression}}
            for name, expression, _ in _inputs(design.values, inputs, section_data, prefix, layout)
            if name not in rows or rows[name]['expression'] != expression]


def measure(client, design, names):
    rows = client.execute('inspect.measure', bodies=names)['bodies']
    actual = {row['name']: row for row in rows}
    if actual.keys() != set(names) or any(not row.get('closed') for row in rows):
        raise ValueError('SolidCraft did not produce the two closed native ZA bodies.')
    for name, part in zip(names, design.parts):
        volume = actual[name]['volume_mm3']
        if not isclose(volume, signature(part)['volume_mm3'], rel_tol=.005):
            raise ValueError(f'{part.name}: the native SolidCraft volume differs from the RatioLab nominal model.')
