# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Presentation of discrete mesh findings and optional ISO 286 dimensional limits.

The limits are independent of the sampled surface distances. No hypothesis is
stored in a Design, an Analysis or project history.
"""
from dataclasses import asdict
from decimal import Decimal, InvalidOperation, localcontext
import json
from math import ceil, isfinite, pi
import re

from geometry import CircleProfile
from interference import period
from precise_numbers import SOURCE_KEY


def required_poses(plan, step):
    """Same labelled period / finite stroke and both endpoints as analyze()."""
    if not plan or not plan.supported or not .1 <= step <= 180:
        return None
    bounds = plan.phase_limits
    turns = (bounds[1]-bounds[0])/(2*pi) if bounds is not None else period(plan)
    if turns is None or not isfinite(turns) or turns < 0:
        return None
    return ceil(360*turns/float(step)) + 1


def pair_key(row):
    return row['index_a'], row['index_b']


def pair_name(row):
    names = {'S1_Pinion': 'Pinion', 'S1_Wheel': 'Wheel',
             'Shaft_input': 'Input shaft', 'Shaft_output': 'Output shaft'}
    return ' ↔ '.join(names.get(row[key], row[key]) for key in ('part_a', 'part_b'))


def meshing(row):
    return bool(re.search(r'\bmesh\b|matching screw/wheel envelope',
                          row.get('expected', '').partition(' · ')[0], re.I))


def priority(row):
    """Expected interfaces refine unresolved contacts only."""
    kind = row['kind']
    if kind == 'Intersection':
        return 0
    if kind == 'Containment':
        return 1
    if kind == 'Separated':
        return 4
    if kind == 'Boundary contact / unresolved' and row.get('expected', '').startswith(
            ('Same kinematic member', 'Same rigid ')):
        return 3
    return 2


def classification(row):
    return ('Intersection', 'Containment', 'Unresolved contact',
            'Unresolved · same member', 'Separated')[priority(row)]


def consistent_counts(data):
    """Cross-check coverage against the analysis counters and per-class samples."""
    if not data or not data['completed_poses'] == data['planned_poses'] > 0:
        return False
    parts = len(data['parts'])
    pairs = data['pairs_per_pose']
    if pairs != parts * (parts - 1) // 2:
        return False
    return (data['completed_pairs'] == pairs * data['completed_poses']
            == sum(row['samples'] for row in data['rows']))


def complete(data):
    return bool(data and data['coverage_complete'] and not data['cancelled']
                and not data['issues'] and data['rows'] and consistent_counts(data))


# ISO 286-1:2010 §§3.3, 5.3; ISO 286-2:2010 tables, corroborated against
# MISUMI US2010 p.3540. Inclusive upper diameter [mm], IT7, IT6, g6 upper,
# k6 lower, p6 lower deviations [µm]. The UI limits the last band to 100 mm.
FIT_CLASSES = ('H7/g6', 'H7/h6', 'H7/k6', 'H7/p6')
_BANDS = (
    (3, 10, 6, -2, 0, 6),
    (6, 12, 8, -4, 1, 12),
    (10, 15, 9, -5, 1, 15),
    (18, 18, 11, -6, 1, 18),
    (30, 21, 13, -7, 2, 22),
    (50, 25, 16, -9, 2, 26),
    (80, 30, 19, -10, 2, 32),
    (100, 35, 22, -12, 3, 37),
)


def _number(value):
    return type(value) is not bool and isinstance(value, (int, float)) and isfinite(value)


def _circle(profile):
    return (isinstance(profile, CircleProfile) and profile.intact() and profile.center == (0, 0)
            and _number(profile.radius) and profile.radius > 0)


def nominal_contact(design, row):
    """Return a verified common nominal, never an inferred polygon diameter."""
    if (not design or design.family != 'parallel' or design.stages is not None
            or len(design.analysis.get('meshes', ())) != 1
            or row['kind'] != 'Boundary contact / unresolved'
            or not row.get('expected', '').startswith('Same kinematic member')):
        return None
    indices = pair_key(row)
    if not all(type(i) is int and 0 <= i < len(design.parts) for i in indices):
        return None
    a, b = (design.parts[i] for i in indices)
    if (a.name, b.name) != (row['part_a'], row['part_b']):
        return None
    gear, shaft = (b, a) if a.role == 'support' else (a, b)
    identity = {('S1_Pinion', 'Shaft_input'): ('A', 'input', 'bore'),
                ('S1_Wheel', 'Shaft_output'): ('B', 'output', 'output_bore')}.get((gear.name, shaft.name))
    if not identity or shaft.role != 'support':
        return None
    member, role, key = identity
    for p in (gear, shaft):
        if (p.axis_x or p.frame or p.internal or p.mesh or p.stations or p.machining or p.end_recess
                or not p.port or p.port.get('member') != member or p.port.get('role') != role
                or not _number(p.port.get('rpm')) or len(p.center) != 2 or not all(map(_number, p.center))
                or not _number(p.z) or not _number(p.width) or p.width <= 0):
            return None
    if (gear.port.get('stage') != shaft.port.get('stage') or gear.port['rpm'] != shaft.port['rpm']
            or gear.center != shaft.center
            or max(gear.z, shaft.z) >= min(gear.z+gear.width, shaft.z+shaft.width)
            or not gear.profile_metadata.get('tooth_profile', {}).get('measurement_geometry')
            or len(gear.holes) != 1 or not _circle(gear.holes[0]) or not _circle(shaft.outer)
            or gear.holes[0].radius != shaft.outer.radius):
        return None
    diameter = 2*float(shaft.outer.radius)
    sources = design.values.get(SOURCE_KEY, {})
    if not isinstance(sources, dict) or design.values.get(key) != diameter:
        return None
    source = sources.get(key, str(diameter))
    if _number(source):
        source = str(source)
    if not isinstance(source, str) or len(source) > 512:
        return None
    source = source.strip().replace(',', '.')
    if not re.fullmatch(r'\+?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', source, re.ASCII):
        return None
    try:
        exact = Decimal(source)
    except InvalidOperation:
        return None
    return exact if 1 <= exact <= 100 and float(exact) == diameter else None


def diameter_text(value, places=0):
    whole, _, digits = format(Decimal(str(value)), 'f').partition('.')
    digits = digits.rstrip('0').ljust(places, '0')
    return whole + ('.' + digits if digits else '')


def _json_mm(value):
    # Decide independently for each limit; converting even a correctly
    # represented nominal plus its deviation may lose the final digit.
    number = float(value)
    return number if Decimal(str(number)) == value else diameter_text(value)


def iso_fit(size, fit):
    if (fit not in FIT_CLASSES or not isinstance(size, Decimal)
            or not size.is_finite() or not 1 <= size <= 100):
        return None
    _, it7, it6, g, k, p = next(band for band in _BANDS if size <= band[0])
    lower = {'H7/g6': g-it6, 'H7/h6': -it6, 'H7/k6': k, 'H7/p6': p}[fit]
    minimum, maximum = -(lower+it6), it7-lower
    meaning = 'Clearance' if minimum >= 0 else 'Interference' if maximum <= 0 else 'Transition'
    if minimum <= 0 <= maximum:
        meaning += ' · zero possible'
    with localcontext() as ctx:
        ctx.prec = max(16, len(size.as_tuple().digits)+5)
        def mm(offset):
            return _json_mm(size + Decimal(offset).scaleb(-3))
        return dict(nominal_mm=mm(0), fit=fit, bore_mm=[mm(0), mm(it7)],
                    shaft_mm=[mm(lower), mm(lower+it6)], clearance_um=[minimum, maximum],
                    meaning=meaning)


FIT_NOTE = 'Theoretical limits are independent of sampled distances.'
FIT_SIGNS = 'Bore − shaft: + clearance, − interference.'


def fit_lines(data):
    def limits(key):
        return ' – '.join(diameter_text(n, 3) for n in data[key]) + ' mm'
    interval = ' … '.join(f'{n:+d}'.replace('-', '−') if n else '0' for n in data['clearance_um'])
    return (f'Bore {limits("bore_mm")}', f'Shaft {limits("shaft_mm")}',
            f'Bore − shaft: {interval} µm · {data["meaning"]}')


def report_content(design, result, choices, kind):
    """Keep the original report unchanged unless an eligible row has a choice."""
    pairs = []
    for row in result.rows:
        fit = choices.get(pair_key(row))
        if fit:
            data = iso_fit(nominal_contact(design, row), fit)
            if data:
                data.update({k: row[k] for k in ('index_a', 'index_b', 'part_a', 'part_b')})
                pairs.append(data)
    if not pairs:
        return result.json() if kind == 'json' else result.text()
    reference = 'ISO 286-1/2:2010'
    if kind == 'json':
        packet = asdict(result)
        packet['supplemento_iso_286'] = dict(riferimento=reference, nota=FIT_NOTE,
                                             segni=FIT_SIGNS, coppie=pairs)
        return json.dumps(packet, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    lines = [result.text(), '', f'Supplement · {reference} hypotheses', FIT_NOTE, FIT_SIGNS]
    for pair in pairs:
        lines += [f'[{pair["index_a"]}] {pair["part_a"]} ↔ [{pair["index_b"]}] {pair["part_b"]}'
                  f' · Ø {diameter_text(pair["nominal_mm"])} mm · {pair["fit"]}',
                  ' · '.join(fit_lines(pair))]
    return '\n'.join(lines) + '\n'
