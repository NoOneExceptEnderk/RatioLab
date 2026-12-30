# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Presentation of the current construction. Keep the two original documents intact."""
import re

from ui_language import translate


def _selection_bounds(previous, text, start, end):
    """Track a literal within its logical lines, independently of GTK line wrapping."""
    selected = previous[start:end]
    first = previous.count('\n', 0, start)
    last = first + selected.count('\n')
    column = start - previous.rfind('\n', 0, start) - 1
    lines = text.split('\n')
    # A manual selection can start at either pair of zeros in "000".
    pattern = re.compile(f'(?={re.escape(selected)})')

    def occurrences(rows):
        block = '\n'.join(rows[first:last+1])
        return [m.start() for m in pattern.finditer(block)]

    def bounded(row, col):
        if row >= len(lines):
            return len(text)
        return sum(len(line) + 1 for line in lines[:row]) + min(col, len(lines[row]))

    old, new = occurrences(previous.split('\n')), occurrences(lines)
    if len(old) == len(new) and column in old:
        found = bounded(first, new[old.index(column)])
        return found, found + len(selected)
    # A translated or ambiguous selection keeps each endpoint on its own line.
    return bounded(first, column), bounded(last, end - previous.rfind('\n', 0, end) - 1)


def update_label(label, text):
    """Keep a manual selection when relabelling a document field."""
    previous = label.get_text()
    if previous == text:
        return
    selected, start, end = label.get_selection_bounds()
    label.set_text(text)
    if selected:
        label.select_region(*_selection_bounds(previous, text, start, end))


class DocumentStatus:
    """Localize application messages while keeping external errors verbatim."""
    def __init__(self, app, label):
        self.app = app
        self.label = label
        # Opt out before the language controller can bind notify::label.
        label._ratiolab_no_translate = True
        self.source = None

    def show(self, message):
        self.source = message
        self.refresh()

    def error(self, error):
        self.source = None
        self.label.set_text(str(error))

    def refresh(self):
        if self.source is not None:
            self.label.set_text(translate(self.source, self.app.language.language))


def save_text(parent, filename, content, status, current):
    """Write the displayed document's original UTF-8 bytes after explicit selection."""
    from gi.repository import Gio, GLib, Gtk
    from ui_language import localize_native_dialog
    chooser = Gtk.FileChooserNative(title='Save text report', transient_for=parent, modal=True,
                                    action=Gtk.FileChooserAction.SAVE, accept_label='Save',
                                    cancel_label='Cancel')
    localize_native_dialog(chooser, parent.get_application().language.language)
    chooser.set_current_name(filename)

    def finish(dialog, response):
        try:
            if response == Gtk.ResponseType.ACCEPT and parent.get_visible() and current():
                target = dialog.get_file()
                if target:
                    target.replace_contents(content.encode('utf-8'), None, False,
                                            Gio.FileCreateFlags.REPLACE_DESTINATION, None)
                    status.show('Text report saved')
        except GLib.Error as error:
            status.error(error)
        finally:
            dialog.destroy()
    chooser.connect('response', finish)
    chooser.show()


def shaft_index(design, member):
    """Use physical membership, even when the input and output roles swap."""
    return next((i for i, p in enumerate(design.parts) if p.role == 'support'
                 and p.port.get('member') == member
                 and re.fullmatch(r'Shaft_(input|output|lato_A|lato_B)', p.name)), None)


def shaft_equipment(design, rows, member):
    """Count generated hardware; a block's internal rings never restrain the shaft."""
    items = [r for r in rows if r['status'] == 'buy']

    def count(label):
        return sum(design.parts[i].port.get('member') == member
                   for r in items if r['kind'] == 'hardware' and r['label'] == label
                   for i in r['indices'])

    kind = 'pinion_bearing' if member == 'A' else 'wheel_bearing'
    return (count('Square ended parallel key'), count('Retaining ring external'),
            next((r for r in items if r['kind'] == kind), None))


def shafts(design, rows):
    """Link only the corresponding support or CAD row to each generated shaft."""
    if design.family != 'parallel' or design.stages or len(design.analysis.get('meshes', ())) != 1:
        return {}
    result = {}
    for member, gear in [('A', 'S1_Pinion'), ('B', 'S1_Wheel')]:
        index = shaft_index(design, member)
        if index is None or not any(p.name == gear and p.port.get('member') == member for p in design.parts):
            continue
        shaft = design.parts[index]
        keys, rings, bearing = shaft_equipment(design, rows, member)
        bushing = design.analysis.get('shaft_bushings', {}).get('part') == shaft.name
        for i, row in enumerate(rows):
            pending = (row['status'] == 'interface' and row['label'] == 'Shaft support'
                       and index in row['indices'])
            if pending or row is bearing or (bushing and row['kind'] == 'shaft_bushing'):
                result[i] = dict(open=pending, keys=keys, rings=rings, bushing=bushing)
                break
    return result


def assembly_checks(shaft):
    if shaft['open']:
        support = 'Support to select'
    elif shaft['bushing']:
        support = 'Check block alignment and seat fits'
    else:
        support = 'Check shoulders and block alignment'
    return '\n'.join((support,
                      'Shaft–gear connection: check the key' if shaft['keys'] else
                      'Check the shaft–gear connection',
                      'Axial retention: check the external rings' if shaft['rings'] else
                      'Define axial retention'))


def mounting(design, rows, language):
    """Distinguish the base shaft geometry from the current optional equipment."""
    chinese = language == 'zh-CN'
    colon = '：' if chinese else ': '
    item_separator = '、' if chinese else ', '
    period = '。' if chinese else '.'
    sentence_gap = '' if chinese else ' '

    def tr(text):
        return translate(text, language)

    def equipment(member, name):
        keys, rings, bearing = shaft_equipment(design, rows, member)
        items = []
        present = shaft_index(design, member) is not None
        if not present:
            items.append(tr('shaft not generated'))
        if present or keys or rings:
            items.append(tr('no key') if not keys else tr('1 key') if keys == 1 else tr(f'{keys} keys'))
            items.append(tr('no external ring') if not rings else tr('1 external retaining ring')
                         if rings == 1 else tr(f'{rings} external retaining rings'))
        if bearing:
            quantity = bearing['quantity']
            items.append(tr('1 bearing' if quantity == 1 else f'{quantity} bearings') + ' ' + bearing['code'])
        return tr(name) + colon + item_separator.join(items) + period

    internal = design.family == 'internal'
    pair = ((internal or design.family == 'parallel') and not design.stages
            and len(design.analysis.get('meshes', ())) == 1)
    lines = []
    for text in design.requirements:
        if pair and text.startswith('Nominal shafts without keys or retainers;'):
            lines.append(tr('Base pinion shaft without key or stops.' if internal else
                            'Base shafts without keys or stops.') + sentence_gap +
                         tr('Complete the design of the supports, bearings, fasteners and housing.'))
            lines.append(tr('Keys, external rings and bearings generated in the current project:'))
            lines.append(equipment('A', 'Pinion'))
            if not internal:
                lines.append(equipment('B', 'Wheel'))
            lines.append(tr('Check the parts for each shaft in the bill of materials before assembly.'))
            if design.values.get('construction_preset') in ('hub', 'double_hub'):
                lines.append(tr('The hub shifts the seats. Catalogue supports are incompatible.'))
            elif internal:
                lines.append(tr('The catalogue covers the pinion only. Design separate ring support and retention.'))
            else:
                lines.append(tr('Check catalogue support compatibility for both shafts.'))
            continue
        exclusion = re.fullmatch(r'Key Shaft_(input|output): diameter (\S+) mm is outside the initial catalog \((.+)\)\.', text)
        short = re.fullmatch(r'Key Shaft_(input|output): at least (\S+) mm of hub is required for the minimum catalog length\.', text)
        ring = re.fullmatch(r'Shaft_(input|output): external retaining ring unavailable for Ø (\S+) mm\.', text)
        if pair and (match := exclusion or short or ring):
            prefix = tr('Pinion' if match[1] == 'input' else 'Wheel') + ' · '
            if exclusion:
                detail = tr('Key outside the catalogue') + f' · Ø {match[2]} mm ({match[3]})' + period
            elif short:
                detail = tr('Minimum hub length for the key') + colon + f'{match[2]} mm' + period
            else:
                detail = tr('External retaining ring unavailable') + f' · Ø {match[2]} mm'
                count = design.requirements.count(text)
                if count > 1:
                    detail += ' · ' + tr(f'{count} positions')
                if chinese:
                    detail += period
            if prefix + detail not in lines:
                lines.append(prefix + detail)
        else:
            lines.append(tr(text))
    return '\n'.join(lines)
