# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Construction options and automatic finite domains for Quick search."""
from dataclasses import dataclass, field
from math import isfinite
import re
from time import monotonic

from combination_planner import COUNT_KEYS, Domain, changed, reject_mixed, stage_count
from combination_search import Result, dimension_profiles, evaluate, validate_request, variables
from geometry import get_specs
from search_assembly import (RADIAL, TEETH, available_variants, automatic_assemblies, bearing_modes,
                             compatible_variants, construction, fixed_connection, variant_teeth)

def parse_ratio(text):
    parts = text.strip().replace('−', '-').replace(',', '.').split(':')
    try:
        if len(parts) > 2 or any(not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', p.strip())
                                 for p in parts):
            raise ValueError
        numerator = float(parts[0])
        denominator = float(parts[1]) if len(parts) == 2 else 1.
        value = abs(numerator/denominator)
        if not isfinite(numerator) or not isfinite(denominator) or denominator <= 0 or not isfinite(value) or value <= 0:
            raise ValueError
    except (ValueError, ZeroDivisionError):
        raise ValueError('Enter a positive ratio magnitude, for example 5:1.') from None
    direction = {'+': 'same', '-': 'opposite'}.get(parts[0].strip()[0], 'either')
    return value, direction


def dimension_changes(family, proposal):
    """Use the proposed variant's labels, also for stages absent from the source."""
    return [(title, *proposal.changes[key]) for key, title, *_ in variables(family, proposal.values)
            if key not in COUNT_KEYS[family] and key in proposal.changes]


@dataclass
class QuickResult(Result):
    max_diameter: float | None = None
    radial: bool = False
    geometry_errors: dict = field(default_factory=dict)
    variants: tuple = ()
    construction_options: dict = field(default_factory=dict)
    auto_components: bool = False

    def text(self):
        limits = f'Diameter ≤ {self.max_diameter:g} mm' if self.max_diameter is not None else (
            'Diameter unrestricted' if self.radial else ' × '.join(
                f'{v:g}' if v < 1e300 else 'unrestricted' for v in self.settings.max_xyz[:2]) + ' mm (X × Y)')
        lines = [f'Quick combination search · {self.family}', f'Target {self.settings.target:g} · ±{self.settings.tolerance_percent:g}% · {self.settings.direction}',
                 limits, f'Variants: {", ".join(self.variants)}', f'Construction: {self.construction_options}',
                 'Envelope of generated solids in the nominal pose, including supports and hardware.',
                 f'Covered {self.covered}/{self.total} candidates · {self.pruned} excluded by ratio · {self.visited} visited · {self.reason or "complete"}',
                 f'Exclusions: {self.exclusions}', *self.geometry_errors]
        if self.settings.ranking == 'compact':
            lines.append('Vary dimensions for a smaller envelope')
        for index, proposal in enumerate(self.proposals, 1):
            lines.append(f'{index}. i={proposal.ratio:+.12g}; {size_text(self.family, proposal)}; {proposal.changes}')
            for title, quantity in proposal.comparison.get('components', ()):
                lines.append(f'   {quantity} × {title}')
        return '\n'.join(lines)


def size_text(family, proposal):
    diameter = proposal.comparison.get('diameter_mm')
    x, y, z = proposal.xyz
    footprint = f'Ø {diameter:.6g} mm' if diameter is not None else f'{x:.6g} × {y:.6g} mm'
    axial = 'axial' if family in RADIAL or family == 'parallel' else 'along Z'
    return f'{footprint} · {z:.6g} mm {axial}'


def quick_search(family, base, variants, options, settings, max_diameter=None, cancel=None,
                 progress=lambda message, fraction: None, *, quality=None, auto_components=False):
    variants = tuple(variants)
    reject_mixed(base.get('variant'), *variants)
    # Existing trains can still be evaluated by the numerical solver.
    # A new construction must come from the single-stage choices.
    available = available_variants(family, base['variant'])
    if any(v != base['variant'] and v not in available for v in variants):
        raise ValueError('Choose a supported construction.')
    started = monotonic()
    validate_request(family, settings)
    variants = compatible_variants(family, base, variants, options)
    result = QuickResult(family, base, {}, settings, 0, radial=family in RADIAL, max_diameter=max_diameter,
                         variants=variants, construction_options=dict(options), auto_components=auto_components)

    def domains():
        for variant in dict.fromkeys(variants):
            source = construction(family, base, variant, options)
            if source is None:
                continue
            compact = settings.ranking == 'compact'
            assemblies = automatic_assemblies(family, source) if auto_components else (source,)
            for index, assembly in enumerate(assemblies):
                # Give the model assembly enough turns to explore deep geometry
                # refinements while admitting catalog alternatives immediately.
                batch = 6 if auto_components and index == 0 else 1
                specs = {s[0]: s for s in get_specs(family, variant, assembly.get('double_style'))}
                counts = {k: range(int(specs[k][3]), int(specs[k][4])+1) for k in COUNT_KEYS[family]
                          if k in specs and k != 'planets'}
                if not compact and index and any(assembly.get(k, spec[2]) != source.get(k, spec[2])
                                                 for k, spec in specs.items() if k not in counts):
                    continue
                constructions = [assembly]
                if compact and 'planets' in specs:
                    n = assembly['planets']
                    constructions.extend(changed(assembly, {'planets': k}) for k in (n-1, n+1)
                                         if specs['planets'][3] <= k <= specs['planets'][4])
                for values in constructions:
                    if compact and family == 'cycloidal':
                        # Each roller count has its own finite set of coupled dimensions.
                        for n in counts['pins']:
                            row = changed(values, {'pins': n})
                            yield Domain(row, {}, dimension_profiles(family, row, base['pins'], max_diameter), batch)
                    else:
                        profiles = dimension_profiles(family, values) if compact else ({},)
                        yield Domain(values, counts, profiles, batch)

    return evaluate(result, domains(), started, cancel, progress,
                    radial=result.radial, max_diameter=max_diameter, quality=quality)
