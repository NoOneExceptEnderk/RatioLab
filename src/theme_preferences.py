# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Validated appearance preferences, independent of GTK and geometry."""
import json
import re

MODES = ('dark', 'light')
PRESETS = {'ratiolab': 'RatioLab', 'slate': 'Slate', 'nord': 'Nord', 'warm': 'Warm'}
MAX_THEME_BYTES = 128 * 1024
INTERFACE_ROLES = {'window': 'Window background', 'surface': 'Panels and buttons',
                   'input': 'Input fields', 'text': 'Primary text', 'muted': 'Secondary text',
                   'accent': 'Accent color', 'line': 'Borders and dividers'}
VIEW_ROLES = {'background': 'View background', 'grid': 'Grid color',
              'axes': 'Orientation labels', 'selection': 'Selection color'}
BASE_PALETTES = {'dark': {'window': '#13191f',
          'text': '#f4f6f7',
          'muted': '#aab6c0',
          'accent': '#78e1d3',
          'on_accent': '#09221f',
          'line': '#2d373f',
          'surface': '#1b232b',
          'hover': '#25313a',
          'focus': '#9aece1',
          'field_label': '#c0cbd3',
          'input': '#0d1217',
          'active': '#1d2b31',
          'selected': '#193736',
          'preview': '#0c1014',
          'preview_state': '#182529',
          'preview_text': '#ccd9df',
          'preview_line': '#43555f',
          'error_bg': '#361e21',
          'error': '#ffaaa4',
          'error_line': '#b26867',
          'number': '#f4f8fa',
          'warning_bg': '#30271b',
          'warning_line': '#967446',
          'invalid_line': '#b26867',
          'warning': '#ffcd86',
          'derived': '#152e2f',
          'field_error': '#ff988e',
          'io_line': '#647986',
          'io_input': '#f3b573',
          'io_output': '#78e1d3',
          'io_result': '#a9eee4',
          'status': '#84d7b6',
          'trough': '#35444f',
          'slider': '#ecfffc'},
 'light': {'window': '#f7f9fa',
           'text': '#263846',
           'muted': '#627380',
           'accent': '#aa633d',
           'on_accent': '#ffffff',
           'line': '#d6dfe5',
           'surface': '#ffffff',
           'hover': '#eef3f5',
           'focus': '#a15b35',
           'field_label': '#354c5b',
           'input': '#ffffff',
           'active': '#e9eef1',
           'selected': '#ead8cb',
           'preview': '#e9eef1',
           'preview_state': '#f7f9fa',
           'preview_text': '#425565',
           'preview_line': '#bbcbd5',
           'error_bg': '#fbe9e5',
           'error': '#9b362b',
           'error_line': '#bc7368',
           'number': '#122638',
           'warning_bg': '#f8edda',
           'warning_line': '#d7b98d',
           'invalid_line': '#bc7368',
           'warning': '#805518',
           'derived': '#edf2f5',
           'field_error': '#9b362b',
           'io_line': '#718499',
           'io_input': '#a15b35',
           'io_output': '#28775b',
           'io_result': '#466777',
           'status': '#37694f',
           'trough': '#c6d2da',
           'slider': '#263846'}}
BASE_PREVIEW = {'dark': {'background': (12/255, 16/255, 20/255),
          'grid': (28/255, 42/255, 50/255),
          'axes': (224/255, 237/255, 241/255),
          'selection': (1., 225/255, 94/255)},
 'light': {'background': (0.9137254901960784, 0.9333333333333333, 0.9450980392156862),
           'grid': (0.7450980392156863, 0.796078431372549, 0.8313725490196079),
           'axes': (0.25882352941176473, 0.3333333333333333, 0.396078431372549),
           'selection': (0.72, 0.36, 0.14)}}

_FAMILIES = {
    'slate': {
        'dark': ('#1b1d22','#24272d','#14161a','#eef2f7','#bac3cf','#94a3b8','#3a404a',
                 '#101216','#252a34','#b5bfce','#fbbf24'),
        'light': ('#f3f4f6','#ffffff','#ffffff','#263344','#667487','#475569','#cdd3dd',
                  '#e5e7eb','#c4ccd5','#526171','#cf640e')},
    'nord': {
        'dark': ('#2e3440','#3b4252','#242933','#eceff4','#b9c5d6','#88c0d0','#4c566a',
                 '#242933','#3b4252','#b4c7d8','#ebcb8b'),
        'light': ('#eceff4','#ffffff','#e5e9f0','#2e3440','#526178','#4c6f8c','#c7ceda',
                  '#e5e9f0','#c0c9d6','#4c566a','#a66128')},
    'warm': {
        'dark': ('#282321','#332b27','#211c1a','#f2e7db','#c8b7a4','#deac86','#514239',
                 '#1e1917','#41352d','#d2bca4','#e9ba79'),
        'light': ('#f8f4ee','#fffcf7','#fffefd','#3c2f28','#79685b','#a35b36','#dccfc1',
                  '#eee6db','#d1c0ad','#786252','#b85d26')},
}

# These semantic roles of the alternate presets are independent of RatioLab.
_DARK_SIGNALS = dict(error_bg='#382623', error='#ffb1a5', error_line='#9b6257',
                     warning_bg='#302a20', warning_line='#504534', invalid_line='#704940',
                     warning='#efbf79', field_error='#f1a596', io_line='#718499',
                     io_output='#74c8a4', status='#a9cdbb')
BASE_PREVIEW['light']['axes'] = (.15, .23, .28)

# Ordered display-only finishes, shared with the web renderer via the UI catalog.
# Never write these tints back to a part, a design or an export.
MATTE_FINISHES = (
    ('^gear:(gear$|.*pinion|.*_sun|sun_|disc_cycloidal|screw_za|generator_wave|bevel_input_a|.*worm|.*flexible_gear)', (.12, .87, .82)),
    ('^gear:(bevel_input_b|.*_rim2|ring|s[0-9]+_ring|circular_spline)', (.71, .79, .87)),
    ('^gear:.*(shaft|eccentric|flexspline_cup|_hub|bushing|sleeve|bearing)', (.47, .53, .61)),
    ('^housing:', (.32, .40, .49)),
    ('^support:.*bearing', (.24, .31, .38)),
    ('^support:', (.47, .53, .61)),
    ('', (.93, .97, 1.)),
)


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?', value.strip()):
        raise ValueError('Use a color in #RRGGBB format.')
    value = value.strip().lower()
    return '#' + ''.join(c * 2 for c in value[1:]) if len(value) == 4 else value


def rgb(value):
    value = color(value)
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


def hex_color(values):
    return '#' + ''.join(f'{round(min(1, max(0, v)) * 255):02x}' for v in values)


def mix(first, second, amount):
    return hex_color(tuple(a * (1 - amount) + b * amount for a, b in zip(rgb(first), rgb(second))))


def luminance(value):
    return sum(weight * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4)
               for weight, v in zip((.2126, .7152, .0722), rgb(value)))


def contrast(first, second):
    a, b = sorted((luminance(first), luminance(second)))
    return (b + .05) / (a + .05)


def accent_ink(accent, background):
    """Keep the saved accent intact; adjust only its use as foreground ink."""
    end = '#ffffff' if luminance(background) < .179 else '#000000'
    for step in range(10):
        ink = mix(accent, end, step / 10)
        if contrast(ink, background) >= 4.5:
            return ink
    return end


def finish_matrix(colors, view):
    """RGB rows for both the live matte materials and their shaded PNGs."""
    accent = colors['accent']
    background = hex_color(view['background'])
    light = luminance(background) >= .179
    if not light and accent == BASE_PALETTES['dark']['accent']:
        return ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
    driver = rgb(accent_ink(accent, background))
    steel = tuple((.51 if light else .83) + .17*c for c in rgb(accent))
    # 2G-R-B is .8 for the mint driver and near zero for all steel grades.
    # The linear transform retains shading and antialiasing without a mask per part.
    mint = MATTE_FINISHES[0][1]
    return tuple(tuple((s if i == j else 0.) + (driver[i]-s*mint[i])*weight
                       for j, weight in enumerate((-1.25, 2.5, -1.25)))
                 for i, s in enumerate(steel))


def _related(palette):
    accent, text, surface = (palette[k] for k in ('accent', 'text', 'surface'))
    palette.update(on_accent=max(('#000000', '#ffffff'), key=lambda c: contrast(c, accent)),
                   focus=mix(accent, text, .2), hover=mix(surface, text, .07),
                   active=mix(surface, accent, .08), selected=mix(surface, accent, .22),
                   field_label=text, number=text, derived=mix(surface, accent, .06),
                   io_input=accent, io_result=mix(accent, text, .35),
                   trough=palette['line'], slider=text,
                   preview_state=surface, preview_text=text, preview_line=palette['line'])
    return palette


def defaults():
    return {'version': 1, 'active': dict.fromkeys(MODES, 'ratiolab'), 'overrides': {}, 'imported': {}}


def _colors(raw, allowed, strict=False):
    if not isinstance(raw, dict):
        if strict:raise ValueError('Invalid theme colors.')
        return {}
    result = {}
    for key, value in raw.items():
        if key not in allowed:
            if strict:raise ValueError('Unknown theme color.')
            continue
        try:result[key] = color(value)
        except ValueError:
            if strict:raise
    return result


def normalize(raw):
    result = defaults()
    if not isinstance(raw, dict) or type(raw.get('version')) is not int or raw['version'] != 1:
        return result
    imported = raw.get('imported', {})
    if isinstance(imported, dict):
        for mode in MODES:
            item = imported.get(mode)
            if not isinstance(item, dict):continue
            name = item.get('name', 'Imported theme')
            if not isinstance(name, str) or not name.strip() or any(ord(c) < 32 for c in name):name = 'Imported theme'
            result['imported'][mode] = dict(name=name[:80],
                colors=_colors(item.get('colors', {}), BASE_PALETTES[mode]),
                viewport=_colors(item.get('viewport', {}), VIEW_ROLES))
    overrides = raw.get('overrides', {})
    if isinstance(overrides, dict):
        for mode in MODES:
            for preset in (*PRESETS, 'custom'):
                item = overrides.get(mode + ':' + preset)
                if isinstance(item, dict):
                    result['overrides'][mode + ':' + preset] = dict(
                        colors=_colors(item.get('colors', {}), BASE_PALETTES[mode]),
                        viewport=_colors(item.get('viewport', {}), VIEW_ROLES))
    active = raw.get('active', {})
    if isinstance(active, dict):
        for mode in MODES:
            value = active.get(mode)
            if isinstance(value, str) and (value in PRESETS or value == 'custom' and mode in result['imported']):
                result['active'][mode] = value
    return result


def palette(mode, config=None, preset=None, *, customized=True):
    mode = mode if mode in MODES else 'dark'
    config = normalize(config)
    preset = preset or config['active'][mode]
    result = BASE_PALETTES[mode].copy()
    if preset in _FAMILIES:
        if mode == 'dark':
            result.update(_DARK_SIGNALS)
        result.update(zip(INTERFACE_ROLES, _FAMILIES[preset][mode][:7]))
        _related(result)
        result['preview'] = _FAMILIES[preset][mode][7]
    elif preset == 'custom':
        imported = config['imported'].get(mode, {}).get('colors', {})
        if any(k in imported for k in INTERFACE_ROLES):
            result.update({k: v for k, v in imported.items() if k in INTERFACE_ROLES})
            _related(result)
        result.update(imported)
    override = config['overrides'].get(mode + ':' + preset, {}).get('colors', {}) if customized else {}
    if any(k in override for k in INTERFACE_ROLES):
        result.update({k: v for k, v in override.items() if k in INTERFACE_ROLES})
        _related(result)
    result.update(override)
    return result


def viewport(mode, config=None, preset=None, *, customized=True):
    mode = mode if mode in MODES else 'dark'
    config = normalize(config)
    preset = preset or config['active'][mode]
    result = BASE_PREVIEW[mode].copy()
    if preset in _FAMILIES:
        result.update((k, rgb(v)) for k, v in zip(VIEW_ROLES, _FAMILIES[preset][mode][7:]))
    elif preset == 'custom':
        result.update((k, rgb(v)) for k, v in config['imported'].get(mode, {}).get('viewport', {}).items())
    if customized:
        result.update((k, rgb(v)) for k, v in config['overrides'].get(mode + ':' + preset, {}).get('viewport', {}).items())
    return result


def change_color(config, mode, group, key, value):
    result = normalize(config)
    allowed = BASE_PALETTES[mode] if group == 'colors' else VIEW_ROLES if group == 'viewport' else {}
    if key not in allowed:raise ValueError('Unknown theme color.')
    slot = mode + ':' + result['active'][mode]
    entry = result['overrides'].setdefault(slot, {'colors': {}, 'viewport': {}})
    if value is None:entry[group].pop(key, None)
    else:entry[group][key] = color(value)
    return result


def export_theme(mode, config):
    config = normalize(config)
    preset = config['active'][mode]
    name = config['imported'].get(mode, {}).get('name', 'Imported theme') if preset == 'custom' else PRESETS[preset]
    return {'format': 'ratiolab-theme/1', 'name': name, 'mode': mode,
            'colors': palette(mode, config), 'viewport': {k: hex_color(v) for k, v in viewport(mode, config).items()}}


def import_theme(document, config):
    if isinstance(document, (str, bytes)):
        if len(document.encode('utf-8') if isinstance(document, str) else document) > MAX_THEME_BYTES:
            raise ValueError('Theme file is too large.')
        try:document = json.loads(document)
        except (ValueError, UnicodeError):raise ValueError('Not a RatioLab theme file.') from None
    if not isinstance(document, dict) or document.get('format') != 'ratiolab-theme/1':
        raise ValueError('Not a RatioLab theme file.')
    if set(document) - {'format', 'name', 'mode', 'colors', 'viewport'}:
        raise ValueError('Unknown theme field.')
    mode = document.get('mode')
    if not isinstance(mode, str) or mode not in MODES:raise ValueError('Invalid theme mode.')
    name = document.get('name', 'Imported theme')
    if not isinstance(name, str) or not name.strip() or len(name) > 80 or any(ord(c) < 32 for c in name):
        raise ValueError('Invalid theme name.')
    colors = _colors(document.get('colors', {}), BASE_PALETTES[mode], strict=True)
    view = _colors(document.get('viewport', {}), VIEW_ROLES, strict=True)
    if not colors and not view:raise ValueError('Invalid theme colors.')
    result = normalize(config)
    result['imported'][mode] = dict(name=name.strip(), colors=colors, viewport=view)
    result['overrides'].pop(mode + ':custom', None)
    result['active'][mode] = 'custom'
    return result, mode
