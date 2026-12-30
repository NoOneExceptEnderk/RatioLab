# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Finite tooth and dimension domains used by both combination search modes."""
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass
from fractions import Fraction
from itertools import islice, product
from math import gcd, isfinite, prod
from typing import NamedTuple

from kinematics import coefficients
from parallel_multistage import count, stage_key
from precise_numbers import attach


COUNT_KEYS = dict(parallel=('pinion', 'wheel', 'pinion2', 'wheel2', 'pinion3', 'wheel3'),
                  planetary=('sun', 'planet', 'sun2', 'planet2', 'planets'),
                  cycloidal=('pins',), harmonic=('teeth',), worm=('teeth', 'starts'),
                  wolfrom=('sun', 'planet', 'planet2', 'output_ring', 'planets'))
for family in ('internal', 'bevel', 'hypoid', 'face'):
    COUNT_KEYS[family] = ('pinion', 'wheel')


def reject_mixed(*variants):
    if 'mixed' in variants:
        raise ValueError('Find Combinations does not support Mixed multistage trains.')


def stage_count(family, variant):
    if family == 'parallel':
        return count({'variant': variant})
    return 2 if family == 'planetary' and variant.startswith('two_stage') else 1


def stage_ratio(family, values, stage):
    reject_mixed(values.get('variant'))
    if family in ('planetary', 'cycloidal', 'harmonic'):
        scheme = values['io_scheme'] if stage == 1 else values.get('io_scheme2', values['io_scheme'])
        driving, driven, _ = scheme.split('_')
        terms = coefficients(family, values, stage)
        return -terms[driven]/terms[driving]
    if family == 'wolfrom':
        s, p1, p2, ro = (values[k] for k in COUNT_KEYS[family][:4])
        rf = s + 2*p1
        determinant = p1*ro - rf*p2
        return (s+rf)*p1*ro/(s*determinant) if ro > p2 and determinant else float('inf')
    if family == 'worm':
        ratio = values['worm_hand']*values['teeth']/values['starts']
    else:
        sign = -1 if family in ('parallel', 'bevel', 'hypoid') else 1
        ratio = sign*values[stage_key('wheel', stage)]/values[stage_key('pinion', stage)]
    return 1/ratio if values['io_scheme'] == 'reverse' else ratio


def estimated_ratio(family, values):
    return prod(stage_ratio(family, values, n) for n in range(1, stage_count(family, values['variant'])+1))


def phase_mismatch(family, values, stage):
    # These are the integer assembly conditions enforced by geometry.validate
    # and the Wolfrom kernel. The selected planet count is fixed in a domain.
    if family == 'planetary':
        terms = coefficients(family, values, stage)
        return (terms['sun'] + terms['ring']) % values['planets'] != 0
    if family == 'wolfrom':
        sun, p1, p2, ring = (values[k] for k in COUNT_KEYS[family][:4])
        planets = values['planets']
        return bool((2*(sun+p1)) % planets or (p1*ring+p2*sun) % (planets*gcd(p1, p2)))
    return False


def matches(ratio, settings):
    return (isfinite(ratio) and ratio != 0 and
            (settings.direction == 'either' or (ratio > 0) == (settings.direction == 'same')) and
            abs(abs(ratio)/settings.target-1) <= settings.tolerance_percent/100 + 1e-12)


def index_bounds(settings):
    # Include rounding in products and binary searches. Every surviving leaf
    # is checked with the original signed ratio and tolerance.
    tolerance = settings.tolerance_percent/100 + 1.02e-12
    return max(0., settings.target*(1-tolerance)), settings.target*(1+tolerance)


def magnitude_window(grid, lower, upper, magnitude, increasing, start, stop):
    if not increasing:
        key = lambda value: -magnitude(value)
        lower, upper = -upper, -lower
    else:
        key = magnitude
    a = bisect_left(grid, lower, start, stop, key=key)
    b = bisect_right(grid, upper, a, stop, key=key)
    return grid[a:b]


def wolfrom_rings(source, rings, direction, lower, upper):
    # With the two compound rims fixed, |i| increases below the stationary
    # output and decreases above it. Split at the exact integer determinant.
    p1, p2 = source['planet'], source['planet2']
    pole = (source['sun']+2*p1)*p2
    result = []

    def magnitude(ring):
        return abs(stage_ratio('wolfrom', dict(source, output_ring=ring), 1))

    if direction != 'same':
        start = bisect_right(rings, p2)
        stop = bisect_left(rings, (pole+p1-1)//p1)
        result.extend(magnitude_window(rings, lower, upper, magnitude, True, start, stop))
    if direction != 'opposite':
        start = bisect_right(rings, pole//p1)
        result.extend(magnitude_window(rings, lower, upper, magnitude, False, start, len(rings)))
    return result


def wolfrom_seeds(base, axes, settings, check):
    """Find integer output-ring/compound pairs for a rational target near the current construction."""
    target = Fraction(settings.target).limit_denominator(10000)
    if not target:
        return
    keys = COUNT_KEYS['wolfrom'][:4]
    grids = {k: sorted(axes.get(k, (base[k],)), key=lambda v: (abs(v-base[k]),v)) for k in keys}
    second_rims = set(grids['planet2'][:33])
    rings = set(grids['output_ring'])
    signs = (1,-1) if settings.direction == 'either' else (1 if settings.direction == 'same' else -1,)
    candidates = []
    for sun in grids['sun'][:17]:
        check()
        for first in grids['planet'][:29]:
            fixed = sun+2*first
            if (sun+fixed) % base['planets']:
                continue
            for sign in signs:
                # Rearrange the determinant equation into Ro/P2 = a/b. Integer
                # solutions are multiples of the reduced numerator/denominator.
                numerator = sign*target.numerator*sun
                a = numerator*fixed
                b = first*(numerator-target.denominator*(sun+fixed))
                if b == 0 or a*b <= 0:
                    continue
                divisor = gcd(a,b)
                ring_step, rim_step = abs(a)//divisor, abs(b)//divisor
                for second in second_rims:
                    if second % rim_step:
                        continue
                    ring = second//rim_step*ring_step
                    if ring not in rings or ring <= second:
                        continue
                    counts = (sun,first,second,ring)
                    row = dict(base, **dict(zip(keys, counts)))
                    if not phase_mismatch('wolfrom',row,1) and matches(estimated_ratio('wolfrom',row),settings):
                        distance = sum(abs(v-base[k]) for k,v in zip(keys,counts))
                        candidates.append((distance,sum(counts),counts))
    if candidates:
        near = sorted(candidates)[:3]
        small = sorted(candidates, key=lambda item: (item[1],item[0],item[2]))[:3]
        for pair in zip(near, small):
            for _, _, counts in pair:
                yield changed(base, dict(zip(keys, counts)))


def changed(base, updates):
    candidate = dict(base)
    for key, value in updates.items():
        if candidate.get(key) != value:
            attach(candidate, key, value)
    return candidate


def interleave(streams):
    """Visit growing diagonals of lazy streams. Every item is reached exactly once."""
    streams = iter(streams)
    active = deque()
    while True:
        stream = next(streams, None)
        if stream is not None:
            active.append(iter(stream))
        if not active:
            return
        for _ in range(len(active)):
            row = active.popleft()
            item = next(row, None)
            if item is not None:
                active.append(row)
                yield item


class DimensionGrid:
    def __init__(self, axes):
        self.axes = {key: tuple(sorted(axes[key])) for key in sorted(axes)}
        self.size = prod(map(len, self.axes.values()))
        # Coprimality visits the entire mixed-radix grid exactly once, even when
        # its size exceeds a machine integer. The large stride spreads early trials.
        stride = max(1, self.size*618033988749894849//10**18)
        while gcd(stride, self.size) != 1:
            stride += 1
        self.stride = stride

    def samples(self, base, hints=()):
        axes = self.axes

        def index_near(values, target):
            i = bisect_left(values, target)
            if i and (i == len(values) or target-values[i-1] <= values[i]-target):
                i -= 1
            return i

        def closest(hint):
            result = 0
            for key, values in axes.items():
                result = result*len(values) + index_near(values, hint.get(key, base[key]))
            return result

        def decode(index):
            result = {}
            for key, values in reversed(axes.items()):
                index, i = divmod(index, len(values))
                result[key] = values[i]
            return result

        seeds = dict.fromkeys((0, closest({}), *(closest(hint) for hint in hints), self.size-1))
        # Alternate construction-aware seeds with widely separated grid points.
        spread = ((i*self.stride) % self.size for i in range(self.size))
        spread = (index for index in spread if index not in seeds)
        for index in interleave((iter(seeds), spread)):
            yield decode(index)


@dataclass
class Domain:
    base: dict
    counts: dict
    dimensions: object  # DimensionGrid or a finite list of coupled automatic profiles

    batch: int = 1

    @property
    def dimension_count(self):
        return self.dimensions.size if isinstance(self.dimensions, DimensionGrid) else len(self.dimensions)

    @property
    def size(self):
        return self.dimension_count * prod(map(len, self.counts.values()))


class ToothRow(NamedTuple):
    ratio: float
    phase_mismatch: bool
    distance: tuple
    size: int
    counts: tuple


class StageIndex:
    """Store one stage once; every prefix reads slices of the same ratio index."""
    def __init__(self, keys, rows, nominal):
        self.keys = keys
        self.nominal = nominal
        self.rows = sorted(rows, key=lambda row: (abs(row.ratio), row.phase_mismatch, row.distance, row.counts))
        self.magnitudes = [abs(row.ratio) for row in self.rows]
        self.orders = {}

    def size_key(self, i):
        row = self.rows[i]
        return row.phase_mismatch, row.size, row.distance, row.counts

    def by_ratio(self, first, last, aim):
        # Walk groups with equal ratios on either side of the target. Inside
        # each group prefer counts compatible with the current construction.
        left = right = bisect_left(self.magnitudes, aim, first, last)
        while left > first or right < last:
            if left > first and (right == last or aim-self.magnitudes[left-1] < self.magnitudes[right]-aim):
                stop = left
                left = bisect_left(self.magnitudes, self.magnitudes[left-1], first, left)
                yield from range(left, stop)
            else:
                start = right
                right = bisect_right(self.magnitudes, self.magnitudes[right], right, last)
                yield from range(start, right)

    def ordered_slice(self, first, last, order):
        key = self.size_key if order == 'size' else lambda i: (self.rows[i].phase_mismatch, self.rows[i].distance)
        if last-first < len(self.rows)//8:
            return sorted(range(first, last), key=key)
        if order not in self.orders:
            self.orders[order] = sorted(range(len(self.rows)), key=key)
        return (i for i in self.orders[order] if first <= i < last)

    def ordered(self, first, last, aim, compact, remaining=0):
        nearest = self.by_ratio(first, last, aim)
        if remaining:
            # Try holding upstream stages close to the current design, changing
            # one stage, and sharing the change among the remaining stages.
            balanced = self.nominal*(aim/self.nominal)**(1/(remaining+1))
            streams = [self.ordered_slice(first, last, 'current'), nearest, self.by_ratio(first, last, balanced)]
        else:
            streams = [nearest, self.ordered_slice(first, last, 'current')]
        if compact:
            streams.append(self.ordered_slice(first, last, 'size'))
        seen = set()
        for batch in zip(*streams):
            for i in batch:
                if i not in seen:
                    seen.add(i)
                    yield self.rows[i]


def compact_stage_seeds(stages, base, settings, check):
    """Try compact joint tooth sets for proportional and equal stage reductions."""
    if sum(len(s.rows) > 1 for s in stages) < 2:
        return
    scale = (settings.target/prod(s.nominal for s in stages))**(1/len(stages))
    equal = settings.target**(1/len(stages))
    splits = dict.fromkeys((tuple(s.nominal*scale for s in stages), (equal,)*len(stages)))
    for targets in splits:
        pools = []
        for stage, aim in zip(stages, targets):
            nearest = (stage.rows[i] for i in stage.by_ratio(0, len(stage.rows), aim))
            pools.append(list(islice((row for row in nearest if not row.phase_mismatch), 12)))
        fits = []
        for i, rows in enumerate(product(*pools)):
            if i % 128 == 0:
                check()
            ratio = prod(row.ratio for row in rows)
            if matches(ratio, settings):
                fits.append((sum(row.size for row in rows), abs(abs(ratio)/settings.target-1), rows))
        if fits:
            fits.sort()
            # Smallest counts and closest ratio are distinct priorities. The full
            # indexed traversal below still visits every other compatible choice.
            choices = [*fits[:2], min(fits, key=lambda item: (item[1],item[0],item[2]))]
            for _, _, rows in choices:
                yield changed(base, {k:v for stage, row in zip(stages, rows) for k,v in zip(stage.keys, row.counts)})


# An empty branch can be large. Yield control to other active branches and to
# the caller after excluding it, including when no geometry trial was needed.
PRUNED_BRANCH = object()


def count_rows(family, domain, settings, check, prune):
    """Join discrete stage ratios, counting the size of every excluded subtree."""
    base, axes = domain.base, domain.counts
    dimension_count = domain.dimension_count
    compact = settings.ranking == 'compact'
    if not axes:
        if not matches(estimated_ratio(family, base), settings):
            prune(dimension_count)
        elif any(phase_mismatch(family, base, n) for n in range(1, stage_count(family, base['variant'])+1)):
            prune(dimension_count, 'planet phasing')
        else:
            yield base
        return

    def records(source, keys, n, choices=axes):
        rows = []
        for index, numbers in enumerate(product(*(choices[key] for key in keys))):
            if index % 128 == 0:
                check()
            values = dict(source, **dict(zip(keys, numbers)))
            ratio = stage_ratio(family, values, n)
            distance = tuple(abs(source[k]-v) for k, v in zip(keys, numbers))
            rows.append(ToothRow(ratio, phase_mismatch(family, values, n), distance, sum(numbers), numbers))
        return rows

    lower, upper = index_bounds(settings)
    if family == 'wolfrom':
        pivot = next(k for k in reversed(COUNT_KEYS[family]) if k in axes)
        prefix = DimensionGrid({k: v for k, v in axes.items() if k != pivot})
        rings = sorted(axes[pivot]) if pivot == 'output_ring' else None
        seeded = set()
        if len(axes) > 1:
            for values in wolfrom_seeds(base, axes, settings, check):
                identity = tuple(values[k] for k in axes)
                if identity not in seeded:
                    seeded.add(identity)
                    yield values

        def wolfrom_rows(updates):
            check()
            source = changed(base, updates)
            choices = axes if rings is None else {pivot: wolfrom_rings(source, rings, settings.direction, lower, upper)}
            rows = records(source, (pivot,), 1, choices)
            matching = [r for r in rows if matches(r.ratio, settings)]
            valid = [r for r in matching if not r.phase_mismatch]
            prune((len(axes[pivot])-len(matching))*dimension_count)
            prune((len(matching)-len(valid))*dimension_count, 'planet phasing')
            if not valid:
                yield PRUNED_BRANCH
                return
            index = StageIndex((pivot,), valid, settings.target)
            for row in index.ordered(0, len(valid), settings.target, compact):
                values = changed(source, {pivot: row.counts[0]})
                if not seeded or tuple(values[k] for k in axes) not in seeded:
                    yield values

        # Try nearby compound rims as well as proportionally smaller counts
        # and the dispersed full grid. Hints are snapped to allowed values.
        hints = [{k: base[k]*scale for k in prefix.axes} for scale in (.75, .5)]
        hints.extend({k: base[k]+delta} for delta in (-1, 1, -2, 2) for k in prefix.axes)
        yield from interleave(wolfrom_rows(updates) for updates in prefix.samples(base, hints))
        return

    # The sign is fixed by the selected I/O for every remaining family. Wolfrom,
    # handled above, is the exception: its output may reverse as counts change.
    if settings.direction != 'either' and (estimated_ratio(family, base) > 0) != (settings.direction == 'same'):
        prune(domain.size)
        return
    stages = []
    count = stage_count(family, base['variant'])
    for n in range(1, count+1):
        keys = tuple(k for k in COUNT_KEYS[family] if k in axes and
                     (int(k[-1]) if k[-1].isdigit() else 1) == n)
        if count == 1 and len(keys) == 2:
            # For ordinary pairs and a single planetary stage the magnitude is
            # monotone in one count with the other fixed, including reverse I/O.
            fixed, varying = sorted(keys, key=lambda k: len(axes[k]))
            grid = sorted(axes[varying])
            rows = []
            for value in axes[fixed]:
                def magnitude(other):
                    return abs(stage_ratio(family, dict(base, **{fixed:value, varying:other}), n))
                increasing = magnitude(grid[0]) <= magnitude(grid[-1])
                available = magnitude_window(grid, lower, upper, magnitude, increasing, 0, len(grid))
                rows.extend(records(base, keys, n, {fixed:(value,), varying:available}))
                check()
            prune((len(axes[fixed])*len(grid)-len(rows))*dimension_count)
            if not rows:
                return
        else:
            rows = records(base, keys, n)
        stage = StageIndex(keys, rows, abs(stage_ratio(family, base, n)))
        stages.append(stage)

    # Index the largest variable stage last. Earlier choices then look up their
    # compatible partners by binary search. A locked stage has one ratio.
    stages.sort(key=lambda stage: len(stage.rows))
    seeded = set()
    if compact and len(stages) > 1:
        for values in compact_stage_seeds(stages, base, settings, check):
            counts = tuple(values[k] for k in axes)
            if counts not in seeded and matches(estimated_ratio(family, values), settings):
                seeded.add(counts)
                yield values

    def branches(level, source, factor, phase_ok):
        check()
        stage = stages[level]
        remaining = stages[level+1:]
        smallest = prod(s.magnitudes[0] for s in remaining)
        largest = prod(s.magnitudes[-1] for s in remaining)
        first = bisect_left(stage.magnitudes, lower/(factor*largest))
        last = bisect_right(stage.magnitudes, upper/(factor*smallest))
        prune((len(stage.rows)-(last-first))*prod(len(s.rows) for s in remaining)*dimension_count)
        if first == last:
            yield PRUNED_BRANCH
            return
        aim = settings.target/(factor*prod(s.nominal for s in remaining))
        ordered = stage.ordered(first, last, aim, compact, len(remaining))
        if remaining:
            yield from interleave(branches(level+1, changed(source, dict(zip(stage.keys, row.counts))),
                                           factor*abs(row.ratio), phase_ok and not row.phase_mismatch)
                                  for row in ordered)
        else:
            for row in ordered:
                check()
                values = changed(source, dict(zip(stage.keys, row.counts)))
                if not matches(estimated_ratio(family, values), settings):
                    prune(dimension_count)
                    yield PRUNED_BRANCH
                elif not phase_ok or row.phase_mismatch:
                    prune(dimension_count, 'planet phasing')
                    yield PRUNED_BRANCH
                elif not seeded or tuple(values[k] for k in axes) not in seeded:
                    yield values

    yield from branches(0, base, 1., True)


def planned_candidates(family, domains, settings, hints, check, prune):
    def explore(domain):
        def dimensions(row):
            if row is PRUNED_BRANCH:
                yield PRUNED_BRANCH
                return
            if isinstance(domain.dimensions, DimensionGrid):
                profiles = domain.dimensions.samples(row, hints(row) if domain.dimension_count > 1 else ())
            else:
                profiles = domain.dimensions
            for profile in profiles:
                yield changed(row, profile)

        rows = iter(count_rows(family, domain, settings, check, prune))
        for first in rows:
            if first is PRUNED_BRANCH:
                yield PRUNED_BRANCH
                continue
            # Give the leading tooth set time to try profile and layout changes
            # while continuing to open other tooth sets. A compact set may only
            # fit after an angle or profile adjustment late in its dimension list.
            leading = dimensions(first)
            alternatives = interleave(dimensions(row) for row in rows)
            yield from interleave((leading, alternatives))
            return

    # Admit each selected construction immediately; a variant with many tooth
    # counts cannot consume the whole budget before the next variant starts.
    active = deque((explore(domain), domain.batch) for domain in domains)
    while active:
        check()
        stream, batch = active.popleft()
        for _ in range(batch):
            candidate = next(stream, None)
            if candidate is None:
                break
            yield candidate
        else:
            active.append((stream, batch))
