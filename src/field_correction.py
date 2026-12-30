# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Find an admissible boundary for the numeric model field the user edited."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from math import inf, nextafter
from time import monotonic

from parameter_errors import ParameterError, bound_side
from precise_numbers import attach, canonical, from_text


def _endpoint(value, *, lower, exclusive, integer):
    number = Decimal(str(value))
    if integer:
        edge = number.to_integral_value(rounding=ROUND_CEILING if lower else ROUND_FLOOR)
        return edge + (1 if lower else -1) if exclusive and edge == number else edge
    if exclusive:
        return Decimal(str(nextafter(float(number), inf if lower else -inf)))
    return number


def _text(number):
    if number == number.to_integral_value():
        return str(int(number))
    text = str(number)
    return text.rstrip('0') if '.' in text and 'E' not in text else text


def reported_targets(limits, integer_fields):
    """Use the same limit as the inline error, including open endpoints."""
    targets = {}
    for key, limit in limits.items():
        side = bound_side(limit)
        if side is not None:
            edge = _endpoint(limit[side], lower=side == 'lower',
                             exclusive=limit.get(side + '_exclusive'), integer=key in integer_fields)
            targets[key] = _text(edge)
    return targets


def boundary(family, values, key, raw, bounds, *, integer=False, previous=None,
             quality=None, check=lambda: None):
    """Change only key, and return the exact text checked with the model generator.

    Use limits reported by the validator when available. Otherwise search the
    side towards a compatible value with the other current parameters fixed.
    """
    from geometry import defaults, generate
    from rust_geometry import control_scope

    try:
        entered = Decimal(canonical(raw))
    except ValueError:
        return None
    low, high = (Decimal(str(v)) for v in bounds)
    tested = {}
    deadline = monotonic() + 6
    best = None

    class SearchLimit(Exception):
        pass

    def trial(number):
        nonlocal best
        check()
        if number not in tested:
            if len(tested) >= 256 or monotonic() >= deadline:
                raise SearchLimit
            candidate = dict(values)
            value = from_text(_text(number))
            attach(candidate, key, value)
            try:
                model = generate(family, candidate, quality=quality)
                tested[number] = (model.values.get(key) == value, {})
                if tested[number][0] and (best is None or abs(number - entered) < abs(best - entered)):
                    best = number
            except ParameterError as error:
                tested[number] = (False, error.limits.get(key, {}))
            except ValueError:
                tested[number] = (False, {})
        return tested[number]

    def search():
        nonlocal low, high
        # A form limit may expose a tighter limit for this assembly.
        while low <= high:
            clipped = min(max(entered, low), high)
            if integer and clipped != clipped.to_integral_value():
                break
            feasible, limits = trial(clipped)
            if feasible:
                return _text(clipped) if clipped != entered else None
            old_bounds = low, high
            if limits.get('lower') is not None:
                low = max(low, _endpoint(limits['lower'], lower=True,
                                         exclusive=limits.get('lower_exclusive'), integer=integer))
            if limits.get('upper') is not None:
                high = min(high, _endpoint(limits['upper'], lower=False,
                                           exclusive=limits.get('upper_exclusive'), integer=integer))
            if old_bounds == (low, high):
                break
        if low > high:
            return None
        # Recheck known values against this draft. A formerly accepted field
        # alone does not prove the rest of the current assembly still fits.
        for seed in (previous, defaults(family, values.get('variant')).get(key)):
            if seed is not None:
                anchor = min(max(Decimal(str(seed)), low), high)
                if (not integer or anchor == anchor.to_integral_value()) and trial(anchor)[0]:
                    break
        if integer:
            # Equal spacing and parity can leave holes inside an integer range.
            left = clipped.to_integral_value(rounding=ROUND_FLOOR)
            right = left + 1
            while left >= low or right <= high:
                if right > high or (left >= low and clipped - left <= right - clipped):
                    candidate, left = left, left - 1
                else:
                    candidate, right = right, right + 1
                if trial(candidate)[0]:
                    return _text(candidate)
            return None
        quantum = Decimal('0.000001')
        if best is None:
            for endpoint in sorted((low, high), key=lambda v: abs(v - entered)):
                if trial(endpoint)[0]:
                    break
        # A valid interval can lie strictly between two rejected endpoints.
        divisions = 2
        while best is None and divisions <= 256:
            probes = (low + (high-low)*i/divisions for i in range(1, divisions, 2))
            for point in sorted(probes, key=lambda v: abs(v - entered)):
                point = min(high, max(low, point.quantize(quantum)))
                if trial(point)[0]:
                    break
            divisions *= 2
        if best is None:
            return None
        good, bad = best, clipped
        # Match the six-decimal resolution used for inferred geometric limits.
        # Keep the exact accepted value for narrow or off-grid intervals.
        while abs(good - bad) > quantum:
            # Inferred probes have six decimal places. Passing arbitrary
            # bisection tails into the exact-decimal engine is both slower
            # and less useful than testing the value the editor will show.
            middle = ((good + bad) / 2).quantize(quantum)
            if not min(good, bad) < middle < max(good, bad):
                break
            if trial(middle)[0]:
                good = middle
            else:
                bad = middle
        toward_bad = ROUND_FLOOR if good > bad else ROUND_CEILING
        edge = good.quantize(quantum, rounding=toward_bad)
        if low <= edge <= high and trial(edge)[0]:
            return _text(edge)
        inward = edge + (quantum if good > bad else -quantum)
        if low <= inward <= high and trial(inward)[0]:
            good = inward
        return _text(good)

    with control_scope(check):
        try:
            return search()
        except SearchLimit:
            return _text(best) if best is not None and best != entered else None
