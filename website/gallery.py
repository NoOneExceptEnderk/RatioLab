"""Finite public gallery. The full browser editor supports custom values."""

TEETH = (18, 24, 30, 36)
FAMILIES = ('planetary', 'cycloidal', 'worm', 'parallel', 'harmonic')
GALLERY = (*(f'planetary-{s}-{p}' for s in TEETH for p in TEETH), *FAMILIES[1:])
GALLERY_ASSETS = (
    *(key + suffix for key in GALLERY for suffix in ('.json', '.bin')),
    *(key + suffix for key in FAMILIES for suffix in ('.webp', '-sm.webp')),
    *(font + suffix for font in ('inter', 'manrope', 'ibm-plex-mono') for suffix in ('.woff2', '.LICENSE')),
    'three.module.min.js', 'three.core.min.js', 'three.LICENSE',
    'viewer.js', 'machines.js', 'motion.js', 'matte.js', 'showcase.js',
    'logo.png', 'mark.svg', 'docs.css',
    'workspace-motion.webp', 'workspace-export.webp', 'find.webp', 'interference.webp',
    'metrology.webp', 'stages.webp', 'connections.webp',
)
