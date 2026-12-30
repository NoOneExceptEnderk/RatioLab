# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Construction choices shared by the desktop and browser combination searches."""
from combination_planner import COUNT_KEYS, reject_mixed, stage_count
from geometry import TOOTH_TYPES as TEETH, VARIANTS, catalog_variants, defaults, is_double, normalized_parameters
from kinematics import default, options as schemes
from parallel_multistage import tooth_type
from precise_numbers import attach, restore
from shaft_connections import PORT_LABELS, PROFILES, profile_key, targets
import bushings
import catalog
import hardware_catalog as hardware

RADIAL = frozenset(('planetary', 'cycloidal', 'harmonic', 'internal', 'wolfrom'))


def available_variants(family, current):
    if family in ('planetary', 'parallel', 'internal', 'wolfrom', 'cycloidal', 'bevel', 'face'):
        return catalog_variants(family)
    return {current: VARIANTS[family][current]}


def variant_teeth(family, variant):
    return 'double' if family == 'planetary' and variant == 'two_stage_double' else tooth_type(variant)


def bearing_modes(family, values):
    if family == 'parallel':
        enabled = stage_count(family, values['variant']) == 1
    elif family in ('planetary', 'cycloidal'):
        scheme = default(family)
        enabled = values.get('io_scheme', scheme) == scheme and (
            stage_count(family, values['variant']) == 1 or values.get('io_scheme2', scheme) == scheme)
        enabled = enabled and values.get('eccentric_design') != 'fdm_bolted'
    else:
        enabled = family == 'internal'
    return {k: v for k, v in catalog.MODES.items() if k == 'manual' or
            enabled and (k != 'gear' or family in ('planetary', 'cycloidal'))}


def fixed_connection(family, values, port):
    if family == 'cycloidal':
        from printed_shaft import DESIGNS
        member = values['io_scheme'].split('_')[0 if port == 'input' else 1]
        return {'eccentric': DESIGNS[values.get('eccentric_design', 'integral')],
                'output': 'Pin flange', 'ring': 'Ring / housing flange'}[member]
    if family in ('internal', 'wolfrom'):
        return 'Annular ring'
    if family == 'harmonic':
        member = values['io_scheme'].split('_')[0 if port == 'input' else 1]
        return 'Flexspline flange' if member == 'flex' else 'Circular spline flange'
    if family == 'planetary':
        scheme = values.get('io_scheme2', values['io_scheme']) if (
            port == 'output' and stage_count(family, values['variant']) == 2) else values['io_scheme']
        member = scheme.split('_')[0 if port == 'input' else 1]
        return {'sun': 'Standard shaft', 'carrier': 'Planet carrier flange', 'ring': 'Annular ring'}[member]
    return 'Standard connection'


def construction(family, base, variant, options):
    """Retain shared dimensions and I/O while adapting the active construction."""
    current = base['variant']
    reject_mixed(current, variant)
    values = restore(dict(base, variant=variant))
    variant_defaults = defaults(family, variant)
    if variant != current:
        for key in ('helix', 'helix2', 'helix3', 'gap', 'gap2', 'gap3'):
            if key not in variant_defaults:
                values.pop(key, None)
        if 'helix' in variant_defaults and base.get('helix', 0) == 0 and variant_defaults['helix'] != 0:
            for key in ('helix', 'helix2', 'helix3'):
                if key in variant_defaults:
                    attach(values, key, variant_defaults[key])
    if variant != current and is_double(family, variant) and values.get('double_style') == 'separated':
        for key in ('gap', 'gap2', 'gap3'):
            if key in variant_defaults and values.get(key, 0) <= 0:
                attach(values, key, variant_defaults[key])
    for key in COUNT_KEYS[family]:
        if key in variant_defaults:
            values.setdefault(key, variant_defaults[key])
        else:
            values.pop(key, None)
    values.update(options)
    if not is_double(family, variant):
        values.pop('double_style', None)
    if family == 'planetary' and stage_count(family, variant) == 2:
        values.setdefault('io_scheme2', values['io_scheme'])
    else:
        values.pop('io_scheme2', None)
    modes = bearing_modes(family, values)
    if values.get('bearing_mode', 'manual') not in modes:
        if options.get('bearing_mode', 'manual') != 'manual':
            return None
        values.update(bearing_mode='manual', hardware_mode='none')
    if len(modes) == 1 and values.get('hardware_mode') == 'standard':
        if options.get('hardware_mode') == 'standard':
            return None
        values['hardware_mode'] = 'none'
    for port in ('input', 'output'):
        key = profile_key(port)
        if port not in targets(family, values):
            if options.get(key, 'standard') != 'standard':
                return None
            if key in values:
                values[key] = 'standard'
        if key not in base and values.get(key) == 'standard':
            values.pop(key)
    return values


def assembly_fields(family, values):
    """Active selectors for exactly one construction, in dependency order."""
    modes = bearing_modes(family, values)
    if len(modes) > 1:
        yield 'bearing_mode', 'Catalog ball bearings', modes, 'manual'
        if values.get('bearing_mode', 'manual') in ('shaft', 'gear'):
            yield 'bearing', 'NSK bearing', {k: b.label for k, b in catalog.BEARINGS.items()}, '608' if family == 'cycloidal' else '626'
        yield 'hardware_mode', 'Hardware and assembly', hardware.MODES, 'none'
        if values.get('hardware_mode') == 'standard':
            flags = [('retaining', 'Retaining rings and grooves'), ('keys', 'Compatible keys and keyways'),
                     ('shims', 'Shims and spacers')]
            if family == 'planetary':
                flags.append(('bolts', 'Flange screws, nuts and holes'))
            for key, label in flags:
                yield 'hardware_'+key, label, {True: 'Yes', False: 'No'}, True
            if values.get('hardware_shims', True):
                yield 'hardware_shim', 'Shim thickness', hardware.SHIM_THICKNESSES, '.5'
            if family == 'planetary' and values.get('hardware_bolts', True):
                yield 'hardware_screw', 'Screw size', {k: k for k in hardware.FASTENERS}, 'M3'
    if family == 'cycloidal' and values['io_scheme'].split('_')[1] != 'ring':
        yield 'ring_roller_bearing', 'Ring rollers', catalog.RING_ROLLER_CHOICES, 'none'
    for key, label, choices in bushings.fields(family):
        if not bushings.unavailable(key, values):
            yield key, label, choices, 'none'


def port_fields(family, values):
    adjustable = targets(family, values)
    for port in ('input', 'output'):
        choices = PROFILES if port in adjustable else {'standard': fixed_connection(family, values, port)}
        yield profile_key(port), PORT_LABELS[port], choices, 'standard'


def panel_fields(family, base, variants, draft, *, advanced):
    """Resolve dependencies once for both UIs. The order also defines the request."""
    if not variants or base.get('variant') == 'mixed' or 'mixed' in variants:
        return []
    values = dict(base, variant=variants[0])
    rows = []

    def add(key, title, choices, initial):
        value = draft.get(key, values.get(key, initial))
        if value not in choices:
            value = initial
        values[key] = value
        rows.append(dict(key=key, label=title, choices=list(choices.items()), value=value,
                         implicit=key not in base and value == initial and initial in ('standard', 'none')))
    io = schemes(family)
    if family == 'cycloidal' and values.get('eccentric_design') == 'fdm_bolted':
        from printed_shaft import SUPPORTED_SCHEMES
        io = {k: v for k, v in io.items() if k in SUPPORTED_SCHEMES}
    if family == 'parallel':
        stages = {stage_count(family, v) for v in variants}
        if len(stages) == 1 and min(stages) > 1:
            last = min(stages) + 1
            io = {'forward': f'Shaft 1 → Shaft {last}', 'reverse': f'Shaft {last} → Shaft 1'}
        elif len(stages) > 1:
            io = {'forward': 'First shaft → last shaft', 'reverse': 'Last shaft → first shaft'}
    two = family == 'planetary' and any(stage_count(family, v) == 2 for v in variants)
    add('io_scheme', 'Stage 1 · input and output' if two else 'Input and output', io, default(family))
    if two:
        add('io_scheme2', 'Stage 2 · input and output', io, base.get('io_scheme', default(family)))
    for port in ('input', 'output'):
        options = [list(port_fields(family, dict(values, variant=v))) for v in variants]
        index = int(port == 'output')
        key, title, choices, initial = max((fields[index] for fields in options), key=lambda row: len(row[2]))
        add(key, title, choices, initial)
    if advanced:
        if len(bearing_modes(family, values)) == 1:
            values.update(bearing_mode='manual', hardware_mode='none')
        for field in assembly_fields(family, values):
            add(*field)
    return rows


def compatible_variants(family, base, variants, options):
    io = dict(base, **options)
    first = io.get('io_scheme', default(family))
    two_required = family == 'planetary' and 'io_scheme2' in options and options['io_scheme2'] != first
    ports = {port for port in ('input', 'output') if options.get(profile_key(port), 'standard') != 'standard'}
    return tuple(v for v in variants if (not two_required or stage_count(family, v) == 2)
                 and (not ports or ports.issubset(targets(family, dict(io, variant=v)))))


def panel_options(rows):
    return {row['key']: row['value'] for row in rows if not row['implicit']}


def fixed_assembly(family, base, variant, options):
    reject_mixed(base.get('variant'), variant)
    if not isinstance(variant, str) or variant not in available_variants(family, base['variant']) or not isinstance(options, dict):
        raise ValueError('Choose a supported construction.')
    if any(type(v) not in (str, bool) for v in options.values()):
        raise ValueError('Invalid construction settings.')
    fields = panel_fields(family, base, [variant], options, advanced=True)
    resolved = {row['key']: row['value'] for row in fields}
    if any(key not in resolved or resolved[key] != v for key, v in options.items()):
        raise ValueError('Invalid construction settings.')
    values = construction(family, base, variant, options)
    if values is None:
        raise ValueError('No variant supports the selected construction.')
    return normalized_parameters(family, values)


def automatic_assemblies(family, values):
    """Try the current assembly and catalog alternatives for its actual interfaces."""
    yield values
    original = values
    values = dict(values, bearing_mode='manual', hardware_mode='none')
    for key in ('ring_roller_bearing', *(k for k, _, _ in bushings.fields(family))):
        if key in values:
            values[key] = 'none'
    if values != original:
        yield values
    fields = {key: choices for key, _, choices, _ in assembly_fields(family, values)}
    options = []
    for key, _, choices in bushings.fields(family):
        if key not in fields:
            continue
        if key == 'output_pin_sleeve':
            options.append({key: 'sleeved'})
            continue
        size = values.get('bore', 0)
        if key == 'worm_bushing':
            size = values['journal_diameter']
        elif key == 'shaft_bushing' and family == 'parallel' and values['io_scheme'] != 'reverse':
            size = values['output_bore']
        candidates = [b for code, b in bushings.BUSHINGS.items() if code in choices]
        if key == 'eccentric_bushing':
            candidates = [b for b in candidates if b.D == size]
        elif key in ('shaft_bushing', 'worm_bushing'):
            candidates = [b for b in candidates if b.d == size]
        if candidates:
            b = min(candidates, key=lambda b: (abs(b.d-size), b.B, b.D))
            options.append({key: b.code})
    if 'hardware_mode' in fields:
        options.append({'hardware_mode': 'standard'})
    if 'bearing_mode' in fields:
        for mode in fields['bearing_mode']:
            if mode == 'manual':
                continue
            size = values.get('input_shaft', values.get('bore', 0))
            bearing = min(catalog.BEARINGS.values(), key=lambda b: (abs((b.D if mode=='gear' else b.d)-size), b.B, b.D))
            options.append({'bearing_mode': mode, 'bearing': bearing.code})
    if 'ring_roller_bearing' in fields:
        rollers = catalog.RING_ROLLER_BEARINGS.values()
        roller = min(rollers, key=lambda b: abs(b.D-2*values['pin_radius']))
        options.append({'ring_roller_bearing': roller.code})
    if 'hardware_mode' in fields:
        options.extend(dict(option, hardware_mode='standard') for option in list(options)
                       if 'bearing_mode' in option)
    interfaces = ('bore', 'input_shaft', 'output_shaft', 'output_bore', 'journal_diameter')
    for option in options:
        trial = dict(values, **option)
        if trial == original or trial == values:
            continue
        try:
            resolved = normalized_parameters(family, trial)
        except ValueError:
            continue
        # Automatic hardware must fit the model's specified shaft and bore
        # diameters, including the exact source of a user-entered dimension.
        if any(resolved.get(k) != values.get(k) or resolved.get('_decimal_inputs', {}).get(k) !=
               values.get('_decimal_inputs', {}).get(k) for k in interfaces):
            continue
        yield resolved


def fitted_components(design):
    """Count the components actually present in the nominal solids."""
    from collections import Counter
    parts = Counter()
    for part in design.parts:
        if part.procurement:
            parts[part.procurement['code']] += 1
        elif part.catalog_code:
            parts['NSK '+part.catalog_code] += 1
        elif part.bom_kind in ('output_sleeve', 'spacer'):
            parts['Output pin sleeves' if part.bom_kind == 'output_sleeve' else 'Spacers'] += 1
    return list(parts.items())
