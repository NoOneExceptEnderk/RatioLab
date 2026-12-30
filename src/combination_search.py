# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Finite geometric combination search; standard library only, no document mutation.

The inputs specify finite construction and dimension domains. Every accepted
candidate is regenerated and its nominal envelope is measured. Cancellation
and time budgets are observed between core operations.
"""
from bisect import bisect_right
from copy import deepcopy
from combination_planner import (COUNT_KEYS, PRUNED_BRANCH, DimensionGrid, Domain, changed,
                                 estimated_ratio, matches, planned_candidates, reject_mixed)
from dataclasses import dataclass, field
from functools import lru_cache
from math import floor, hypot, isfinite, prod, ulp
from time import monotonic
from geometry import generate, get_specs, INTEGER
from ratio_display import ratio_parts
from precise_numbers import SOURCE_KEY

FAMILIES = ('parallel', 'internal', 'planetary', 'cycloidal', 'harmonic', 'worm', 'bevel', 'hypoid', 'face', 'wolfrom')
CYCLOID_SIZE_KEYS = ('radius', 'pin_radius', 'eccentric', 'output_radius', 'output_pin')
SIZE_KEYS = ('module', 'module2', 'module3', 'width', 'width2', 'width3', *CYCLOID_SIZE_KEYS)


def fixed_roller_size(family, values):
    if family != 'cycloidal':
        return False
    from catalog import RING_ROLLER_BEARINGS
    return (values.get('ring_roller_bearing') in RING_ROLLER_BEARINGS
            and values.get('io_scheme', 'eccentric_output_ring').split('_')[1] != 'ring')


def variables(family, values):
    """Only these geometrical dimensions can be unlocked. Every other key is fixed."""
    if values.get('variant') == 'mixed':
        return []
    geometry_keys = ('pressure', 'helix', 'profile_shift', 'center_extra')
    allowed = set(COUNT_KEYS.get(family, ())).union(SIZE_KEYS, geometry_keys)
    if family == 'parallel':
        allowed.update(f'{key}{stage}' for stage in (2, 3) for key in (*geometry_keys, 'layout_angle'))
    if family == 'cycloidal':
        allowed.add('output_count')
        if fixed_roller_size(family, values):
            allowed.discard('pin_radius')
    return [s for s in get_specs(family, values.get('variant'), values.get('double_style')) if s[0] in allowed]


def suggested_range(spec, current):
    """Initial editable grid. Only the axes explicitly unlocked are searched."""
    key, _, _, low, high, step = spec
    if key == 'pins':
        return low, high, step
    if key in INTEGER:
        return max(low, current-4), min(high, current+4), step if key == 'teeth' else 1
    value = float(current)
    dimension = key.rstrip('23')
    if key in SIZE_KEYS or dimension == 'center_extra':
        divisor = 4 if key in CYCLOID_SIZE_KEYS else 2
        start = max(low, value/divisor) if key in SIZE_KEYS else low
        intervals = {'radius': 4, 'output_radius': 3, 'eccentric': 3}.get(key, 2)
        return start, value, (value-start)/intervals if start < value else step
    if dimension in ('pressure', 'helix', 'profile_shift', 'layout_angle'):
        span, spacing = {'profile_shift': (.1, step), 'layout_angle': (90, 45)}.get(dimension, (2.5, min(.5, step)))
        if dimension == 'helix':
            if value == 0:
                return value, value, step
            if value > 0:
                low = max(low, min(value, step))
            else:
                high = min(high, max(value, -step))
        below = floor(min(span, value-low)/spacing + 1e-10)
        above = floor(min(span, high-value)/spacing + 1e-10)
        return max(low, value-below*spacing), min(high, value+above*spacing), spacing
    return value, value, step


def parse_grid(text):
    """Explicit comma separated numbers or inclusive low:high:step grids."""
    result = []
    for term in text.split(','):
        fields = term.strip().split(':')
        if len(fields) == 1:
            numbers = [float(fields[0])]
        elif len(fields) == 3:
            lo, hi, step = map(float, fields)
            if not all(map(isfinite, (lo, hi, step))) or step <= 0 or hi < lo:
                raise ValueError('Grid requires finite low ≤ high and step > 0.')
            span = (hi-lo)/step
            if not isfinite(span) or span >= 1000:
                raise ValueError('At most 1000 values per variable.')
            count = int(span+1e-10)+1
            if count > 1000:
                raise ValueError('At most 1000 values per variable.')
            numbers = [lo+i*step for i in range(count)]
        else:
            raise ValueError('Use comma separated values or low:high:step.')
        for number in numbers:
            if not isfinite(number):
                raise ValueError('Grid values must be finite.')
            if number not in result:
                result.append(number)
            if len(result) > 1000:
                raise ValueError('At most 1000 values per variable.')
    if not result:
        raise ValueError('Empty variable grid.')
    return tuple(result)


@dataclass(frozen=True)
class Settings:
    target: float = 3.0
    tolerance_percent: float = 1.0
    direction: str = 'either'
    max_xyz: tuple = (1000., 1000., 1000.)
    max_candidates: int = 50000
    max_seconds: float = 30.
    max_results: int = 100
    ranking: str = 'ratio'
    min_profile_contact: float = 0.
    max_diameter: float | None = None

    def validate(self):
        if self.max_diameter is not None and (isinstance(self.max_diameter, bool)
                or not isinstance(self.max_diameter, (int, float)) or not isfinite(self.max_diameter) or self.max_diameter <= 0):
            raise ValueError('Enter a positive size in mm.')
        if self.ranking not in ('ratio', 'compact', 'contact'):
            raise ValueError('Choose ratio, compact or contact ranking.')
        if isinstance(self.min_profile_contact, bool) or not isinstance(self.min_profile_contact, (int, float)) or not isfinite(self.min_profile_contact) or self.min_profile_contact < 0:
            raise ValueError('Minimum usable contact ratio must be finite and nonnegative.')
        if isinstance(self.target, bool) or not isfinite(self.target) or self.target <= 0:
            raise ValueError('Target magnitude |input speed / output speed| must be finite and positive.')
        if not isfinite(self.tolerance_percent) or not 0 <= self.tolerance_percent < 100:
            raise ValueError('Relative tolerance must be finite, from 0 to less than 100 percent.')
        if self.direction not in ('either', 'same', 'opposite'):
            raise ValueError('Choose either, same or opposite direction.')
        if len(self.max_xyz) != 3 or not all(isfinite(x) and x > 0 for x in self.max_xyz):
            raise ValueError('All three nominal XYZ limits must be finite and positive in mm.')
        for value, low, high, name in ((self.max_candidates, 1, 1000000, 'candidate budget'), (self.max_results, 1, 500, 'result limit')):
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise ValueError(f'Invalid {name}.')
        if not isfinite(self.max_seconds) or not 0 < self.max_seconds <= 3600:
            raise ValueError('Time limit must be positive, at most 3600 seconds.')


def cycloidal_profiles(values, reference_pins, max_diameter):
    """Seed a finite set of coupled layouts; generate() decides which actually fit."""
    specs = {s[0]: s for s in variables('cycloidal', values)}

    def sampled(key, value):
        if value == values[key]:
            return value
        _, _, _, low, high, step = specs[key]
        return min(high, max(low, round(round(value/step)*step, 12)))

    pitch = values['radius']
    radii = [pitch*f for f in (.75, .5, .4, .625, .875, 1)]
    if max_diameter is not None:
        # Start near the requested envelope and leave room for rollers and the housing.
        radii[:0] = [min(pitch, max_diameter*f) for f in (.4, .32, .35, .375)]
    radii = list(dict.fromkeys(sampled('radius', r) for r in radii))
    smallest = sorted(radii)[:2]
    refinements = []
    if len(smallest) == 2:
        low, neighbour = smallest
        lower = sampled('radius', low-(neighbour-low))
        if lower < low:
            refinements.append(lower)
    width = sampled('width', values['width']/2)
    profiles = [{}, {'width': width}]
    alternatives = []
    for radius in radii + refinements:
        scale = radius/pitch
        # Preserve the relative eccentricity and roller size as the spacing between
        # neighbouring ring rollers changes. Seats, clearances and shafts stay fixed.
        spacing = scale*reference_pins/values['pins']
        ring = dict(radius=radius, eccentric=sampled('eccentric', values['eccentric']*spacing))
        if 'pin_radius' in specs:
            ring['pin_radius'] = sampled('pin_radius', values['pin_radius']*spacing)
        layout = dict(ring, output_radius=sampled('output_radius', values['output_radius']*scale),
                      output_pin=sampled('output_pin', values['output_pin']*scale))
        profiles.append(dict(layout, width=width))
        if radius in refinements:
            # The eccentric seat stays fixed as the pitch shrinks. Try moving
            # the output circle one grid step out to leave room around the seat.
            pitch_step = specs['output_radius'][5]
            profiles.append(dict(layout, width=width,
                                 output_radius=sampled('output_radius', layout['output_radius']+pitch_step)))
            continue
        alternatives.extend((layout, dict(ring, width=width),
                             dict(layout, width=width, eccentric=sampled('eccentric', ring['eccentric']*.75))))
        if values['output_count'] > specs['output_count'][3]:
            alternatives.append(dict(layout, width=width, output_count=values['output_count']-1))
        if values.get('ring_roller_bearing', 'none') != 'none' and 'pin_radius' in ring:
            alternatives.append(dict(layout, width=width, pin_radius=values['pin_radius']))
    return profiles + alternatives


def dimension_profiles(family, values, reference_pins=None, max_diameter=None):
    """Sample coupled and independent sizes without multiplying every dimension."""
    if family == 'cycloidal':
        samples = cycloidal_profiles(values, reference_pins or values['pins'], max_diameter)
        return unique_profiles(samples, values)
    half, middle, mild, adjustments = {}, {}, {}, []
    for spec in variables(family, values):
        key, _, default, *_ = spec
        if key in COUNT_KEYS[family]:
            continue
        current = values.get(key, default)
        low, high, _ = suggested_range(spec, current)
        if key in SIZE_KEYS or key.startswith('center_extra'):
            if low < current:
                half[key] = low
                middle[key] = (low + float(current))/2
                mild[key] = (middle[key] + float(current))/2
        else:
            for end in (low, high):
                if end != current:
                    adjustments.append((key, end))

    profiles = [middle, {}, half, mild]
    for keys in (('module', 'module2', 'module3', 'radius', 'center_extra', 'center_extra2', 'center_extra3'),
                 ('width', 'width2', 'width3'), ('module2', 'width2'), ('module3', 'width3')):
        profiles.append({k: half[k] for k in keys if k in half})
    profiles.append({k: half[k] if k.startswith('width') else value for k, value in mild.items()})
    for key, value in adjustments:
        profiles.append(dict(middle, **{key: value}))
    return unique_profiles(profiles, values)


def unique_profiles(profiles, values):
    # Omitting unchanged values also preserves their original decimal expressions.
    unique = dict.fromkeys(tuple(sorted((k, v) for k, v in p.items() if values.get(k) != v)) for p in profiles)
    return [dict(items) for items in unique]


def nominal_bounds(design, check=lambda: None):
    """AABB of shared nominal surface vertices, all generated parts, world XYZ mm.

    Ring vertices include all facets of lofts/twists and station profiles. Mesh
    vertices use the same point transform as faces(). No motion sweep or view filters.
    """
    low = [float('inf')]*3
    high = [-float('inf')]*3
    from rust_surfaces import surface
    for part in design.parts:
        check()
        bounds=surface(part,check).call('solid_bounds',check)
        for axis in range(3):
            low[axis]=min(low[axis],bounds[0][axis])
            high[axis]=max(high[axis],bounds[1][axis])
    if not all(map(isfinite, low+high)):
        raise ValueError('No finite solid geometry.')
    return tuple(low), tuple(high)


def nominal_diameter(design, check=lambda: None):
    """Diameter of the sampled assembly around its central ring axis (world +Z)."""
    from rust_surfaces import surface
    radius = 0.
    for part in design.parts:
        check()
        snapshot = surface(part, check)
        levels = snapshot.faces(check) if part.mesh else snapshot.geometry('solid_rings', check)
        for level in levels:
            check()
            radius = max(radius, max(hypot(x, y) for loop in level for x, y, _ in loop))
    return 2*radius


def exceeds_limit(length, limit):
    # A sampled point on a circle can exceed its nominal radius by a few
    # binary64 rounding units. Accept that rounding at the inclusive limit.
    return length > limit and length-limit > 4*ulp(length)


def locked_values(values, keys):
    # Varying a numeric axis also varies the source expression for that axis.
    result = {k: v for k, v in values.items() if k not in keys and k != SOURCE_KEY}
    sources = {k: v for k, v in values.get(SOURCE_KEY, {}).items() if k not in keys}
    if sources:
        result[SOURCE_KEY] = sources
    return result


def parameter_changes(base, values, keys):
    before, after = base.get(SOURCE_KEY, {}), values.get(SOURCE_KEY, {})
    return {k: (base.get(k), values.get(k)) for k in keys if
            k != SOURCE_KEY and (base.get(k) != values.get(k) or before.get(k) != after.get(k))}


@dataclass
class Proposal:
    values: dict
    ratio: float
    error_percent: float
    minimum: tuple
    maximum: tuple
    changes: dict
    comparison: dict = field(default_factory=dict)

    @property
    def xyz(self):
        return tuple(b-a for a, b in zip(self.minimum, self.maximum))

    @property
    def sort_key(self):
        return (self.error_percent, prod(self.xyz), self.xyz, repr(sorted(self.changes.items())))


@dataclass
class Result:
    family: str
    base: dict
    axes: dict
    settings: Settings
    total: int
    visited: int = 0
    generated: int = 0
    valid: int = 0
    matched: int = 0
    rejected: int = 0
    elapsed: float = 0.
    reason: str = ''
    proposals: list = field(default_factory=list)
    revision: object = None
    exclusions: dict = field(default_factory=dict)
    pruned: int = 0
    fixed_base: dict | None = None

    @property
    def covered(self):
        return self.visited + self.pruned + self.exclusions.get('planet phasing', 0)

    @property
    def complete(self):
        return self.covered == self.total and not self.reason

    def text(self):
        s = self.settings
        lines = ['Finite geometric combination search', f'Family: {self.family}; document revision: {self.revision}',
                 f'Target |input speed / output speed| = {s.target:g}; relative tolerance ±{s.tolerance_percent:g}%; direction: {s.direction}',
                 f'Nominal world XYZ limits [mm]: {s.max_xyz}',
                 'Envelope: all generated components, including supports/housing/hardware; nominal sampled shared preview/STL surface vertices in the export pose. Not a motion swept envelope. STEP analytic circles can extend slightly beyond the sampled bound.',
                 'Variants, stages, I/O and all keys outside the enumerated grids remain fixed.',
                 'Ratio comparison uses a 1e-12 relative floating-point guard. Cancellation/time limits are cooperative: one generation or surface section build can finish before the stop is observed.',
                 'Locked baseline parameters: '+repr(locked_values(self.fixed_base or self.base, self.axes)),
                 'Enumerated grids: '+repr(self.axes),
                 f'Budget: {s.max_candidates} candidates, {s.max_seconds:g} s; {s.max_results} retained results.',
                 f'{"Complete finite domain" if self.complete else "PARTIAL search: "+self.reason} · {self.covered}/{self.total} covered · {self.pruned} excluded by ratio before generation · {self.visited} visited · {self.generated} generated · {self.valid} valid · {self.matched} matching · {self.rejected} rejected · {self.elapsed:.3f} s',
                 f'Ranking: {s.ranking}; minimum usable profile contact ratio: {s.min_profile_contact:g}. Only the visited finite domain is compared; no continuous or global optimum claim.',
                 'Exclusions: '+repr(self.exclusions),
                 f'{len(self.proposals)} retained proposals'+(' · No results satisfy this finite search.' if not self.proposals else ''),
                 'Generator validation is not a motion interference check or a strength/load rating.']
        if s.max_diameter is not None:
            lines.append(f'Diameter ≤ {s.max_diameter:g} mm')
        for n, p in enumerate(self.proposals, 1):
            ratio = ''.join(ratio_parts(p.ratio, 10))
            lines.append(f'{n}. {ratio} (i={p.ratio:+.12g}); error={p.error_percent:.9g}%; XYZ={p.xyz} mm; changes={p.changes}; comparison={p.comparison}')
        return '\n'.join(lines)


class Halt(Exception):
    pass


def validate_request(family, settings):
    settings.validate()
    if family not in FAMILIES:
        raise ValueError('Ratio search requires a single fixed input/output ratio. Select a supported reducer assembly.')
    if settings.max_diameter is not None:
        from search_assembly import RADIAL
        if family not in RADIAL:
            raise ValueError('A diameter limit requires a coaxial construction.')
    if (settings.ranking == 'contact' or settings.min_profile_contact > 0) and family not in ('parallel', 'internal', 'planetary'):
        raise ValueError('Usable profile contact comparison requires cylindrical parallel, internal or planetary meshes.')


def search(family, base, axes, settings=None, cancel=None, progress=lambda message, fraction: None, *, quality=None, fixed_base=None):
    """Search exactly the unlocked finite grids. Geometry generation is cooperative."""
    reject_mixed(base.get('variant'), fixed_base.get('variant') if fixed_base is not None else None)
    settings = deepcopy(settings or Settings())
    validate_request(family, settings)
    # Preparation counts toward elapsed time; generation itself is cooperative.
    started = monotonic()
    if cancel is not None and cancel.is_set():
        # No selectable proposal exists, so canonicalizing the baseline is not
        # necessary. Preserve the caller's baseline only for this cancelled report.
        grids = {key: tuple(values) for key, values in axes.items()}
        return Result(family, deepcopy(base), grids, settings, prod(map(len, grids.values())),
                      elapsed=monotonic()-started, reason='cancelled')
    # Baseline generated once to make all default/derived options explicit.
    document = deepcopy(base)
    base = deepcopy(fixed_base) if fixed_base is not None else deepcopy(generate(family, deepcopy(base)).values)
    specs = {s[0]: s for s in variables(family, base)}
    grids = {}
    for key, values in axes.items():
        if key not in specs:
            raise ValueError(f'{key}: not an unlockable geometric variable.')
        values = tuple(values)
        if not values or len(values) > 1000:
            raise ValueError(f'{key}: use between 1 and 1000 discrete values.')
        spec = specs[key]
        grid = []
        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not spec[3] <= value <= spec[4]:
                raise ValueError(f'{key}: grid outside [{spec[3]}, {spec[4]}].')
            if key in INTEGER and int(value) != value:
                raise ValueError(f'{key}: integer grid required.')
            if value not in grid:
                grid.append(int(value) if key in INTEGER else value)
        grids[key] = tuple(grid)
    result = Result(family, document if fixed_base is not None else base, grids, settings, prod(map(len, grids.values())),
                    fixed_base=base if fixed_base is not None and base != document else None)

    counts = {k: v for k, v in grids.items() if k in COUNT_KEYS[family] and k != 'planets'}
    dimensions = DimensionGrid({k: v for k, v in grids.items() if k not in counts and k != 'planets'})
    # Equally spaced planet phasing depends on the chosen number of planets.
    # Give every allowed construction its own turn, including custom singleton lists.
    domains = ([Domain(changed(base, {'planets': n}), counts, dimensions) for n in sorted(grids['planets'])]
               if 'planets' in grids else [Domain(base, counts, dimensions)])
    return evaluate(result, domains, started, cancel, progress,
                    locked=locked_values(base, grids), quality=quality,
                    radial=settings.max_diameter is not None, max_diameter=settings.max_diameter)


def evaluate(result, domains, started, cancel, progress, *, locked=None, radial=False,
             max_diameter=None, quality=None):
    """Plan, regenerate and rank the finite domains supplied by either search mode."""
    family, settings, base, grids = result.family, result.settings, result.base, result.axes
    seen = set()
    retained_keys = []
    geometry_keys = []
    choose_components = getattr(result, 'auto_components', False)

    @lru_cache(None)
    def quick_fields(variant, style):
        return tuple(spec[0] for spec in get_specs(family, variant, style)) + tuple(result.construction_options)

    def prune(amount, reason='ratio'):
        if amount:
            if reason == 'ratio':
                result.pruned += amount
            result.exclusions[reason] = result.exclusions.get(reason, 0) + amount

    def hints(row):
        if settings.ranking != 'compact':
            return ()
        envelope = min(*settings.max_xyz[:2], max_diameter or float('inf')) if family == 'cycloidal' else None
        return dimension_profiles(family, row, base.get('pins'), envelope)

    def exclude(reason):
        result.exclusions[reason] = result.exclusions.get(reason, 0)+1

    def check():
        if cancel is not None and cancel.is_set():
            raise Halt('cancelled')
        if monotonic()-started >= settings.max_seconds:
            raise Halt('time budget reached')

    def rank(p):
        if choose_components:
            # At equal size and ratio prefer a resolved fitting over an
            # unspecified interface. Quantities of repeated pins give no bonus.
            fitted = bool(p.comparison['components'])
            size = p.comparison['envelope_volume_mm3']
            priority = (size, p.error_percent) if settings.ranking == 'compact' else (p.error_percent, size)
            if settings.ranking == 'contact':
                priority = (-p.comparison['min_profile_contact'], *priority)
            return (*priority, not fitted, len(p.changes), p.sort_key)
        if settings.ranking == 'compact':
            return p.comparison['envelope_volume_mm3'], p.error_percent, len(p.changes), p.sort_key
        if settings.ranking == 'contact':
            return -p.comparison['min_profile_contact'], p.sort_key
        return p.sort_key

    try:
        check()
        prepared = []
        for domain in domains:
            check()
            prepared.append(domain)
        result.total = sum(domain.size for domain in prepared)
        for candidate in planned_candidates(family, prepared, settings, hints, check, prune):
            check()
            if candidate is PRUNED_BRANCH:
                continue
            if result.visited >= settings.max_candidates:
                raise Halt('candidate budget reached')
            result.visited += 1
            progress(f'Evaluating candidate {result.covered}/{result.total} · {result.generated} generated',
                     result.covered/result.total)
            check()
            result.generated += 1
            try:
                design = generate(family, candidate, quality=quality) if quality else generate(family, candidate)
                check()
                if locked is not None:
                    if locked_values(design.values, grids) != locked:
                        exclude('locked parameters')
                        result.rejected += 1
                        continue
                    if any(design.values.get(k) != candidate[k] for k in grids):
                        exclude('normalized grid values')
                        result.rejected += 1
                        continue
                else:
                    fields = quick_fields(candidate['variant'], candidate.get('double_style'))
                    sources = design.values.get(SOURCE_KEY, {})
                    if (any(design.values.get(k) != candidate[k] for k in fields if k in candidate) or
                            any(sources.get(k) != v for k, v in candidate.get(SOURCE_KEY, {}).items() if k in fields)):
                        exclude('normalized parameters')
                        result.rejected += 1
                        continue
                ratio = design.analysis['signed_ratio']
                result.valid += 1
                if not matches(ratio, settings):
                    exclude('ratio')
                    continue
                minimum, maximum = nominal_bounds(design, check)
                xyz = tuple(b-a for a, b in zip(minimum, maximum))
                if any(exceeds_limit(length, limit) for length, limit in zip(xyz, settings.max_xyz)) or (
                        max_diameter is not None and exceeds_limit(max(xyz[:2]), max_diameter)):
                    exclude('size limits')
                    continue
                diameter = nominal_diameter(design, check) if radial else None
                if max_diameter is not None and exceeds_limit(diameter, max_diameter):
                    exclude('size limits')
                    continue
                contacts = [m.get('profile_contact_total') for m in design.analysis.get('meshes', [])]
                contact = min(contacts) if contacts and all(isinstance(v, (int, float)) and isfinite(v) for v in contacts) else None
                if (settings.min_profile_contact > 0 and (contact is None or contact < settings.min_profile_contact)
                        or settings.ranking == 'contact' and contact is None):
                    exclude('usable contact ratio')
                    continue
                from engineering import geometry_warnings
                comparison = dict(min_profile_contact=contact,
                                  warning_count=len(geometry_warnings(design)),
                                  envelope_volume_mm3=prod(xyz))
                keys = grids if locked is not None and result.fixed_base is None else dict.fromkeys((*base, *design.values))
                changes = parameter_changes(base, design.values, keys)
                if radial:
                    comparison['diameter_mm'] = diameter
                if locked is None:
                    identity = repr(sorted(design.values.items()))
                    if identity in seen:
                        exclude('duplicate geometry')
                        continue
                    seen.add(identity)
                result.matched += 1
                proposal = Proposal(design.values, ratio, abs(abs(ratio)-settings.target)/settings.target*100,
                                    minimum, maximum, changes, comparison)
                if choose_components:
                    from search_assembly import fitted_components
                    comparison['components'] = fitted_components(design)
                    geometry_key = tuple((k, design.values.get(k)) for k in
                        ('variant', 'double_style', *(s[0] for s in variables(family, design.values))))
                key = rank(proposal)
                if choose_components and geometry_key in geometry_keys:
                    old = geometry_keys.index(geometry_key)
                    if retained_keys[old] <= key:
                        continue
                    del retained_keys[old], result.proposals[old], geometry_keys[old]
                position = bisect_right(retained_keys, key)
                if position < settings.max_results:
                    if choose_components:
                        geometry_keys.insert(position, geometry_key)
                    else:
                        from search_assembly import fitted_components
                        comparison['components'] = fitted_components(design)
                    proposal.values = deepcopy(proposal.values)
                    retained_keys.insert(position, key)
                    result.proposals.insert(position, proposal)
                    if len(retained_keys) > settings.max_results:
                        retained_keys.pop()
                        result.proposals.pop()
                        if choose_components:
                            geometry_keys.pop()
            except (ValueError, KeyError, OverflowError, ZeroDivisionError) as error:
                exclude('invalid geometry')
                if locked is None:
                    message = str(error)
                    result.geometry_errors[message] = result.geometry_errors.get(message, 0)+1
                result.rejected += 1
            finally:
                progress(f'{result.covered}/{result.total} candidates · {result.generated} generated · {result.valid} valid', result.covered/result.total)
    except Halt as error:
        result.reason = str(error)
    result.elapsed = monotonic()-started
    fraction = result.covered/result.total if result.total else 1.
    progress('Search complete' if result.complete else 'Partial search · '+result.reason, fraction)
    return result
