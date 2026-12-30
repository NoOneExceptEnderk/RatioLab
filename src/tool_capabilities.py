# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Shared presentation capabilities, derived from generated construction metadata."""


def gauge_components(design):
    if design is None:
        return []
    return [i for i, part in enumerate(design.parts)
            if (g := part.profile_metadata.get('tooth_profile', {}).get('measurement_geometry'))
            and g.get('helix_angle_abs_deg') == 0]


def backlash_supported(design):
    return bool(design is not None and design.family == 'parallel'
                and design.values.get('variant') in ('spur', 'helical', 'double')
                and len(design.analysis.get('meshes', [])) == 1
                and not design.analysis['meshes'][0].get('internal'))


def search_restriction(family, variant, chain=False):
    from geometry import catalog_variants
    if chain:
        return 'Find Combinations does not support ordered stage chains.'
    if variant == 'mixed':
        return 'Find Combinations does not support Mixed multistage trains.'
    if variant and family in ('planetary', 'parallel') and variant not in catalog_variants(family):
        return 'Find combinations requires a single stage.'
    return None


def capabilities(design):
    from combination_search import FAMILIES
    from backlash_solver import adjustment_limits
    ready = design is not None
    restriction = search_restriction(design.family, design.values.get('variant'), design.stages is not None) if ready else None
    searchable = ready and design.family in FAMILIES and not restriction
    search_reason = restriction or ('Compare finite combinations for ratio and size.' if searchable else
                                    'Choose a supported reducer with a single input/output ratio.')
    gauges = gauge_components(design)
    return {
        'components': dict(available=ready, reason='Select, isolate, measure and export components.' if ready else 'Generate a valid model first.'),
        'search': dict(available=searchable, reason=search_reason),
        'interference': dict(available=ready, reason='Inspect sampled component clearances over motion.' if ready else 'Generate a valid model first.'),
        'metrology': dict(available=bool(gauges), components=gauges,
                          reason='Theoretical gauge dimensions and usable tooth spans.' if gauges else 'Requires a generated external or internal spur involute component.'),
        'backlash': dict(available=backlash_supported(design), limits=adjustment_limits(design) if backlash_supported(design) else None,
                         reason='Propose centre distance for a target working backlash.' if backlash_supported(design) else 'Requires one external parallel gear pair; multistage trains are not supported.'),
    }
