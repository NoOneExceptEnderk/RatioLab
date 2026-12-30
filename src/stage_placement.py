# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Clearance-correct stage-roll previews without regenerating component surfaces."""
from math import dist

from motion import IDENTITY, frame_matrix
from precise_numbers import canonical, source
from rust_geometry import call
from stage_chain import _index, _number


def _frame_delta(old, new):
    """Column-major pose of the new frame relative to the old world pose."""
    if old == new:
        return list(IDENTITY)
    old_origin, *old_axes = old
    new_origin, *new_axes = new
    # Bases are orthonormal: R = new_basis @ old_basis.T.
    rotation = [
        tuple(sum(a * b for a, b in zip(new_row, old_row)) for new_row in zip(*new_axes))
        for old_row in zip(*old_axes)
    ]
    offset = tuple(p - sum(x * y for x, y in zip(row, old_origin))
                   for p, row in zip(new_origin, zip(*rotation)))
    return list(frame_matrix((offset, *rotation)))


def preview(design, index, angle):
    """Return world-space deltas for a zero-based stage and an absolute roll.

    Apply ``matrices`` by global part index, after current motion/deformation.
    Each changed shaft has a ``stretches`` entry: in old posed world space,
    translate along ``direction`` by ``delta`` times the clamped fraction of
    ``span`` from ``origin``, then apply its matrix. This leaves both seat
    depths and diameters intact.
    """
    inputs = getattr(design, '_stage_plan_inputs', None)
    chain = getattr(design, 'analysis', {}).get('stage_chain')
    if not inputs or not chain or hasattr(design, 'export_scope'):
        raise ValueError('Stage roll preview requires a complete ordered transmission.')
    _index(index, len(inputs))
    angle = source(angle)
    if isinstance(angle, str):
        try:
            angle = canonical(angle)
        except ValueError as error:
            raise ValueError(f'Stage angle: {error}') from error
    elif not _number(angle):
        raise ValueError('Stage angle requires a finite number or exact decimal text.')

    # Reuse the same solved bounds, local frames and ports as generate().
    stages = list(inputs)
    stages[index] = dict(stages[index], angle=angle)
    try:
        plan = call('stage_chain_plan', dict(input_rpm=source(design.values['input_rpm']), stages=stages))
    except ValueError as error:
        raise ValueError(f'Cannot preview stage {index + 1} roll: {error}') from error

    matrices = [None] * len(design.parts)
    for old, new in zip(chain['stages'], plan['stages'], strict=True):
        matrix = _frame_delta(old['frame'], new['frame'])
        for i in old['part_indices']:
            matrices[i] = matrix.copy()

    stretches = []
    for old, new in zip(chain['links'], plan['links'], strict=True):
        i = old['part_index']
        matrices[i] = _frame_delta(old['frame'], new['frame'])
        # Both seat depths are invariant for a roll-only edit, so the change
        # in full length is exactly the change in the free gap.
        delta = new['length_mm'] - old['length_mm']
        # A global roll can perturb the clearance calculation by a few ULPs
        # without changing a gap. Suppress sub-picometre roundoff in the packet.
        if abs(delta) > 1e-9:
            stretches.append(dict(index=i, origin=list(old['free_start']),
                                  direction=list(old['direction']),
                                  span=dist(old['free_start'], old['free_end']), delta=delta))
    return dict(matrices=matrices, stretches=stretches)
