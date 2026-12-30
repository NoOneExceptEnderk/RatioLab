# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Construction preset registry for carrier and wheel bodies.

Ids are snake_case and stable across projects. 'standard' is always the
unchanged default generation and is a no-op everywhere, so ordinary designs
keep their historical identity. Non-standard presets dispatch lazily to the
solid builders: construction_core for the gear families it generates,
construction_other for every other family. No GUI imports here.
"""

from parameter_errors import ParameterError

# Families whose solids construction_core.apply can reshape.
CORE_FAMILIES = frozenset({'planetary', 'spur', 'helical', 'double', 'parallel'})

_WHEEL_BODIES = {
    'standard': 'Standard · solid',
    'hub': 'Single hub',
    'double_hub': 'Double hub',
    'webbed': 'Webbed',
    'perforated': 'Perforated',
    'spoked': 'Spoked',
}

PRESETS = {
    'planetary': {
        'standard': 'Standard · double plate',
        'single_disc': 'Single disc',
        'cage': 'Cage',
        'straight_arms': 'Straight arms',
        'lobed': 'Lobed',
        'skeleton': 'Skeleton',
        'split_cage': 'Split cage',
    },
    'spur': dict(_WHEEL_BODIES),
    'helical': dict(_WHEEL_BODIES),
    'parallel': dict(_WHEEL_BODIES),
    'double': {
        'standard': 'Standard · continuous hub',
        'webbed': 'Webbed',
        'reinforced_web': 'Reinforced web',
    },
    'internal': {
        'standard': 'Plain ring',
        'drilled': 'Drilled ring',
        'flanged': 'Flanged ring',
        'stepped_ring': 'Stepped ring',
    },
    'cycloidal': {
        'standard': 'Pin flange',
        'lobed': 'Lobed',
        'skeleton': 'Skeleton',
        'two_sided_pin_support': 'Two-sided pin support',
    },
    'harmonic': {
        'standard': 'Plain interface',
        'drilled': 'Drilled interface',
        'hub': 'Hub interface',
        'hollow': 'Hollow-backed rigid interface',
    },
    'wolfrom': {
        'standard': 'Double plate',
        'lobed': 'Lobed',
        'skeleton': 'Skeleton',
        'cage_ring_output': 'Cage with ring output',
    },
    'worm': {
        'standard': 'Solid',
        'hub': 'Hub',
        'web': 'Web',
        'separate_rim': 'Separate rim',
    },
    'differential': {
        'standard': 'Open / split',
        'cage': 'Cage',
        'windowed': 'Windowed',
    },
    'bevel': {
        'standard': 'Solid',
        'hub': 'Hub',
        'web': 'Web',
        'flange': 'Flange',
    },
    'hypoid': {
        'standard': 'Standard',
        'shaft_pinion': 'Integral pinion shaft',
        'flanged_ring': 'Flanged ring',
        'bolted_ring': 'Bolted ring',
    },
    'face': {
        'standard': 'Solid',
        'hub': 'Hub',
        'annular': 'Annular',
        'flanged': 'Flanged',
    },
    'rack': {
        'standard': 'Plain',
        'through_bore': 'Through bore',
        'counterbore': 'Counterbored',
        'hub_pinion': 'Hub pinion',
    },
}


def _assembly_conflict(family, values):
    if family == 'differential' and values.get('carrier_style', 'open') != 'open':
        return (('cage', 'windowed'), 'carrier_style',
                'Select the open carrier as the base for cage or windowed construction; split seams and joining holes need a separate design.')
    if family == 'cycloidal' and values.get('bearing_mode') == 'shaft':
        return (('two_sided_pin_support',), 'bearing_mode',
                'The second pin support occupies the input bearing-block plane.')
    return (), None, None


def choices(family, variant=None, values=None):
    """Return construction choices compatible with the model's assembly options."""
    if family == 'planetary' and variant == 'mixed':
        return {}
    presets = dict(PRESETS.get(family, {}))
    if family == 'parallel':
        from parallel_multistage import VARIANTS
        if isinstance(variant, str) and variant in VARIANTS:
            # Compound shafts have no clearance on both sides of each wheel.
            presets.pop('double_hub')
    excluded, _, _ = _assembly_conflict(family, values or {})
    for preset in excluded:
        presets.pop(preset)
    return presets


def validate_preset(family, variant, preset, values=None):
    available = choices(family, variant, values)
    if not isinstance(preset, str) or preset not in available:
        excluded, field, reason = _assembly_conflict(family, values or {})
        if preset in excluded:
            raise ParameterError(f'construction.{field}', ('construction_preset', field),
                                 reason, 'Select a compatible construction preset or assembly option.', kind='input')
        message = ('A compound stage has no clearance for a double hub on both sides of the wheel.'
                   if family == 'parallel' and preset == 'double_hub' else
                   'Unknown construction preset for this model.')
        raise ParameterError('construction.preset', ('construction_preset',),
                             message, 'Select a listed construction preset.', kind='input')


def apply(design, preset):
    """Reshape an already generated design in place. 'standard' (or None)
    keeps the unchanged default generation and never imports a builder."""
    if preset is None or preset == 'standard':
        return design
    validate_preset(design.family, design.values.get('variant'), preset, design.values)
    if design.family in CORE_FAMILIES:
        from construction_core import apply as core_apply
        core_apply(design, preset)
    else:
        from construction_other import apply as other_apply
        other_apply(design, preset)
    return design
