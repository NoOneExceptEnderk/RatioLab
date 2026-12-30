# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Construction references available in the component inspector."""
from math import isfinite


def nominal_dimensions(design, part):
    """Keep analytic construction data separate from sampled preview extents."""
    from geometry import CircleProfile

    def concentric(loop):
        return (isinstance(loop, CircleProfile) and loop.intact() and loop.radius > 0
                and loop.center == (0, 0))

    profile = part.profile_metadata.get('tooth_profile', {}).get('measurement_geometry')
    dims = {}
    if profile:
        dims.update(tip=2*profile['tip_radius_mm'], pitch=2*profile['reference_radius_mm'])
    if part.mesh:
        return dims
    dims['width'] = (max(s['z'] for s in part.stations) - min(s['z'] for s in part.stations)
                     if part.stations else part.width)
    if part.stations or part.machining or part.end_recess:
        return dims
    if len(part.holes) == 1 and concentric(part.holes[0]):
        dims['bore'] = 2*part.holes[0].radius
    meshes = design.analysis.get('meshes') or []
    if (design.family != 'parallel' or design.stages is not None or len(meshes) != 1
            or part.axis_x or part.frame or part.internal):
        return dims
    if part.name in ('S1_Pinion', 'S1_Wheel') and profile:
        if 'bore' in dims:
            dims['axis'] = 'bore'
    elif part.name in ('Shaft_input', 'Shaft_output') and part.role == 'support' and concentric(part.outer):
        dims.update(axis='shaft', shaft=2*part.outer.radius)
    else:
        return dims
    dims['spacing'] = meshes[0]['center_distance_mm']
    return dims


def fixed_axis_point(canvas, index):
    """Only accept an unshifted, undeformed rotation about this member's Z axis."""
    if canvas.section or canvas.exploded or canvas.tooth_detail is not None:
        return None
    part = canvas.design.parts[index]
    if 'axis' not in nominal_dimensions(canvas.design, part):
        return None
    x, y = map(float, part.center)
    plan = canvas.display_motion_plan
    if plan:
        if index in plan.warps or index in plan.flex:
            return None
        phase = canvas.inspection_phase if canvas.inspection_phase is not None else canvas.motion_phase
        m = plan.matrix(index, phase)
        if len(m) != 16 or not all(map(isfinite, m)):
            return None
        # Column-major placement: no tilt, reflection, scale or translation of
        # the centre. Do not infer motion from an arbitrary apparent circle.
        errors = (m[2], m[3], m[6], m[7], m[8], m[9], m[10]-1, m[11], m[14], m[15]-1,
                  m[0]-m[5], m[1]+m[4], m[0]**2+m[1]**2-1,
                  m[0]*x + m[4]*y + m[12]-x, m[1]*x + m[5]*y + m[13]-y)
        if any(abs(error) >= 1e-8 for error in errors):
            return None
    return (x, y, 0.)
