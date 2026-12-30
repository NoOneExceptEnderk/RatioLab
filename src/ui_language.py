# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Presentation-only UI messages shared with the browser. Never localize model data."""
import json
import re
from functools import lru_cache
from typing import NamedTuple


@lru_cache(maxsize=1)
def catalog():
    from app_paths import resource_path
    return json.loads(resource_path('ui-translations.json').read_text(encoding='utf-8'))


def localize_native_dialog(dialog, language):
    """Translate portal-facing captions at creation, leaving file data untouched."""
    for prop in ('title', 'accept-label', 'cancel-label'):
        value = dialog.get_property(prop)
        if value:
            dialog.set_property(prop, translate(value, language))
    return dialog


_PLACEHOLDER = re.compile(r'\{(value|arg\d+|message\d+)\}')
_NUMBER = re.compile(r'[+−\-0-9.,eE]+')
_INTEGER = re.compile(r'[0-9]+')
# Capture indentation and the text through its last non-space. Include a BOM
# in both runtimes; never strip padding from a captured argument.
_PADDED = re.compile(r'^([\s\ufeff]*)(.*[^\s\ufeff])?', re.DOTALL)
_THIN_DOT = '\u2009·\u2009'
_DELIMITERS = (' / ', ' → ', ' · ', _THIN_DOT)
_ROWS = ('\r\n', '\n', *_DELIMITERS)
_COUNT_BREAK = re.compile(r'(?<=[0-9])( · |\u2009·\u2009)')
_COUNT_ITEM = re.compile(r'([^0-9{}\n]+?) ([0-9]+)(?: ([0-9]+))?')
# QuickResult.text has very little fixed text. Admit it only with its
# numbered result, signed ratio, size_text() and opaque changes dictionary.
_QUICK_ROW = '{value}. i={arg1}; {message2}; {arg3}'
_DECIMAL = r'[0-9]+(?:[.,][0-9]+)?(?:[eE][+−-]?[0-9]+)?'
_QUICK_FIELDS = {
    'value': r'[1-9][0-9]*',
    'arg1': r'[+−-]' + _DECIMAL,
    'message2': rf'(?:Ø |{_DECIMAL} × ){_DECIMAL} mm · {_DECIMAL} mm (?:axial|along Z)',
    'arg3': r'\{[^\n]*\}',
}
_UNIT = re.compile(r'(.+?)((?: · |\u2009·\u2009| \[)(?:mm|°|rpm|N|N[.· ]m|%)(?:\])?)')
_CONTROL = re.compile(r'(.+?)( · |\u2009·\u2009|, )(Step size|Use Up/Down to step|'
                      r'minimum [+−\-0-9.,eE]+(?:, maximum [+−\-0-9.,eE]+)?|maximum [+−\-0-9.,eE]+)')
# Identify external data by the catalog literals that introduce it. Names,
# commands and paths may themselves contain line breaks and UI messages.
_DATA_FIELD = re.compile(
    r'\b(?:Opened|saved in|saved:|installed in|exported ·|[Ff]older\b[^{}\n]*|'
    r'resource(?: missing)?:|already exists:|not found:|Details in|see|'
    r'TXT \+ JSON ·|source positions? · nominal mm ·|Log:|Result:|'
    r'Active design:|Connected ·|Verified package ready\.|'
    r'millimetre manifest for|Fusion STEP import failed for|editable hybrid design:|'
    r'parameter(?:\(s\))?:|Unknown [^{}\n]+(?:method|operation):?) \{arg')


class _Template(NamedTuple):
    source: str
    target: str
    prefix: str
    suffix: str
    literals: list
    pattern: re.Pattern
    raw_data: bool
    wrapper: bool

    def match(self, text):
        if not text.startswith(self.prefix) or not text.endswith(self.suffix):
            return None
        # Reject missing separators before a regex can backtrack across many rows.
        if any(literal not in text for literal in self.literals):
            return None
        return self.pattern.fullmatch(text)

    def render(self, match, localize):
        # A single pass leaves braces within user values untouched.
        return _PLACEHOLDER.sub(lambda field: localize(match[field[1]])
                                if field[1].startswith('message') else match[field[1]], self.target)


@lru_cache(maxsize=16)
def _templates(language):
    buckets, blocks = {}, {}
    for source, target in catalog()['translations'].get(language, {}).items():
        fields = list(_PLACEHOLDER.finditer(source))
        if not fields:
            continue
        fixed = _PLACEHOLDER.sub('', source)
        quick = source == _QUICK_ROW
        if not quick and not re.search(r'[A-Za-z]{3}', fixed):
            continue
        prefix = source[:fields[0].start()]
        opaque = bool(prefix and _DATA_FIELD.search(source))
        # A search count requires both a stage index and a tooth count.
        stage_count = prefix.endswith(' · stage ') and source[len(prefix):] == '{value} {arg1}'
        # A summary has a fixed number of lines. Only names and standalone
        # message wrappers can contain arbitrary line breaks.
        nested = len(fields) == 1 and fields[0][1].startswith('message')
        multiline = prefix and '\n' not in source and (opaque or nested)
        wildcard = r'.*' if multiline else r'[^\n]*'
        chunks, names, literals, position = [], [], [], 0
        for i, field in enumerate(fields):
            literal = source[position:field.start()]
            if position and literal:
                literals.append(literal)
            chunks.append(re.escape(literal))
            name = field[1]
            if name in names:
                chunks.append(r'(?P='+name+')')
            else:
                names.append(name)
                # A nested message can include its own separator. A path can
                # also contain the sentence that introduces a trailing error.
                before_arg = i + 1 < len(fields) and fields[i+1][1].startswith('arg')
                before_notice = opaque and name.startswith('arg') and source.startswith('. ', field.end())
                greedy = (name.startswith('message') and before_arg and not opaque) or before_notice
                capture = wildcard if greedy else wildcard + '?'
                # Numeric fields also delimit W indices and component counts,
                # so "Wildhaber" and names containing " and " stay intact.
                index = i == 0 and prefix == 'W' and source.startswith(' = ', field.end())
                if quick:
                    capture = _QUICK_FIELDS[name]
                elif stage_count:
                    capture = _INTEGER.pattern
                elif name == 'value' or index or (opaque and source.startswith(' components ', field.end())):
                    capture = _NUMBER.pattern
                chunks.append(r'(?P<'+name+'>'+capture+')')
            position = field.end()
        suffix = source[position:]
        chunks.append(re.escape(suffix))
        pattern = re.compile(''.join(chunks), re.DOTALL)
        entry = _Template(source, target, prefix, suffix, literals, pattern, opaque or quick, nested)
        buckets.setdefault(prefix[:1], []).append(entry)
        if '\n' in source:
            blocks.setdefault(source.count('\n') + 1, []).append(entry)

    def priority(entry):
        source = entry.source
        # Equivalent catalog entries can arrive in a different order in each language.
        # An advanced-search literal can also appear inside a changes dictionary.
        return (source == _QUICK_ROW, len(entry.prefix), len(_PLACEHOLDER.sub('', source)),
                source.count('{message'), source.count('{value}'), -source.count('{arg'), source)

    for entries in buckets.values():
        entries.sort(key=priority, reverse=True)
    wrappers = [entry for entry in buckets.get('', ()) if entry.source.startswith('{message')
                and '\n' not in entry.source and entry.source.count('{') <= 2]
    return buckets, sorted(blocks.items(), reverse=True), wrappers


def _report(text, localize, messages, blocks):
    """Keep complete summaries together and translate all other rows separately."""
    lines = text.split('\n')
    output = []
    start = 0
    while start < len(lines):
        for size, entries in blocks:
            # The entire message was already tried. Only recurse on shorter spans.
            if size >= len(lines) or start + size > len(lines):
                continue
            block = '\n'.join(lines[start:start + size])
            bare = _PADDED.match(block)[2]
            if block in messages or any(entry.match(block) for entry in entries):
                break
            if bare and bare != block and (bare in messages or any(entry.match(bare) for entry in entries)):
                break
        else:
            block, size = lines[start], 1
        output.append(localize(block))
        start += size
    return '\n'.join(output)


def _known_label(label, messages, templates, numeric=_INTEGER):
    """Only indexed labels and known messages can precede a field qualifier."""
    if label in messages:
        return not _PLACEHOLDER.search(label)
    if not re.search('[0-9]', label):
        return False
    for entry in (*templates.get(label[:1], ()), *templates.get('', ())):
        if entry.raw_data:
            continue
        match = entry.match(label)
        if match and all(value in messages if name.startswith('message') else numeric.fullmatch(value)
                         for name, value in match.groupdict().items()):
            return True
    return False


def _caption(core, unit, messages, templates, wrappers, localize):
    def known(label):
        # A desktop control can include the unit in its accessible label.
        bare = _UNIT.fullmatch(label)
        return _known_label(label, messages, templates) or (bare and _known_label(bare[1], messages, templates))

    def count_item(label):
        match = _COUNT_ITEM.fullmatch(label.replace(_THIN_DOT, ' · '))
        if not match:
            return False
        if match[3]:
            return match[1].endswith(' · stage') and match[1] + ' {value} {arg1}' in messages
        return match[1] + ' {value}' in messages

    if core in messages:
        return core, messages[core]
    if '\n' not in core:
        # Quick search joins complete integer counts. A dot inside a title
        # (e.g. "Sun teeth · input") is not a boundary between counts.
        if '·' in core:
            parts = _COUNT_BREAK.split(core)
            if len(parts) > 1 and all(count_item(label) for label in parts[::2]):
                return core, ''.join(part if i % 2 else localize(part) for i, part in enumerate(parts))
        # A catalog command can put its label before or after the action.
        for wrapper in wrappers:
            match = wrapper.match(core)
            if match and all(re.fullmatch('[0-9]+', v) for v in match.groups()[1:]) and known(match[1]):
                return match[1], wrapper.render(match, localize)
        control = _CONTROL.fullmatch(core)
        if control and known(control[1]):
            tail = core[len(control[1]):]
            action = messages[tail] if tail in messages else control[2] + localize(control[3])
            return control[1], localize(control[1]) + action
        if unit and _known_label(unit[1], messages, templates):
            return unit[1], localize(unit[1]) + unit[2]
        if _THIN_DOT in core and ' · ' not in core:
            normal = core.replace(_THIN_DOT, ' · ')
            if _known_label(normal, messages, templates, _NUMBER):
                return core, localize(normal).replace(' · ', _THIN_DOT)
    if ': ' in core:
        heading, _, label = core.partition(': ')
        if heading + ': ' in messages and label in messages:
            return heading + ': ', messages[heading + ': '] + messages[label]
    return core, None


@lru_cache(maxsize=8192)
def translate(text, language='en', _depth=0):
    """Translate known UI labels, preserving surrounding symbols and engineering units.

    Only explicit message fields are translated recursively. Raw arguments and
    numeric fields stay literal. Never use this on serialized data or editable text.
    """
    # Keep unusually deep or malformed nested messages literal. A report's
    # row count does not affect nesting depth.
    if not text or _depth >= 32:
        return text
    messages = catalog()['translations'].get(language, {})
    if text in messages:
        return messages[text]
    indent, core = _PADDED.match(text).groups()
    if not core:
        return text

    def localize(part):
        return translate(part, language, _depth + 1)

    # A complete caption outranks a template with a shorter literal prefix.
    templates, blocks, wrappers = _templates(language)
    unit = _UNIT.fullmatch(core)
    stem, caption = _caption(core, unit, messages, templates, wrappers, localize)
    end = len(indent) + len(core)
    unpadded = text[:end]

    for entry in (*templates.get(text[:1], ()), *templates.get('', ())):
        prefix = entry.prefix
        # Try literal indentation first, then the unindented label before
        # allowing an initial wildcard to consume its leading spaces.
        if not prefix and (indent or caption is not None):
            break
        match = entry.match(text)
        # Keep padding outside a fixed suffix or a numeric stage index.
        # Other arguments, including names with trailing spaces, stay intact.
        if end < len(text) and (not match or
                (entry.source.endswith(' · stage {arg0}') and _INTEGER.fullmatch(unpadded, len(prefix)))):
            match = entry.match(unpadded)
        if match:
            # Padding on an exact caption is not an empty field ("Increase ").
            # External names can themselves consist entirely of spaces.
            if not entry.raw_data and core in messages:
                continue
            # A fully numeric match can be the whole indexed label or range.
            # A shorter wildcard must not absorb words from that caption.
            if (caption is not None and len(prefix) < len(stem) and not entry.raw_data
                    and not all(_NUMBER.fullmatch(value) for value in match.groups())):
                continue
            # A bare argument on the first line must not hide an exact heading
            # followed by a more specific summary (e.g. over gauges).
            if entry.source.startswith('{arg0}\n') and match[1] in messages:
                body = text.partition('\n')[2]
                if any(other.match(body) for other in templates.get(body[:1], ())):
                    continue
            # A repeated template prefix marks the start of another label.
            for delimiter in (() if entry.raw_data else _ROWS):
                boundary = delimiter + prefix
                if boundary not in entry.source and text.find(boundary, len(prefix)) >= 0:
                    # A report row can carry a dictionary as a single raw field.
                    if any(name.startswith('arg') and value.startswith('{') and boundary in value
                           and _PADDED.match(value)[2].endswith('}') for name, value in match.groupdict().items()):
                        continue
                    rows = [prefix + part for part in text[len(prefix):].split(boundary)]
                    # A prefix can be part of a name in a nested error. Split
                    # standalone wrappers only around independently known labels.
                    if prefix and entry.wrapper and not all(
                            (item := entry.match(row)) and _known_label(_PADDED.match(item[1])[2] or '', messages, templates)
                            for row in rows):
                        continue
                    if prefix or all(entry.match(row) for row in rows):
                        return delimiter.join(localize(row) for row in rows)
            return entry.render(match, localize) + text[match.end():]
    if indent:
        return indent + localize(text[len(indent):])
    if caption is not None:
        return text.replace(core, caption, 1)
    if core != text:
        return localize(core) + text[len(core):]
    if '\n' in core:
        # File templates have already consumed the original names verbatim.
        if '\r\n' in core and core.count('\r\n') == core.count('\n'):
            return localize(core.replace('\r\n', '\n')).replace('\n', '\r\n')
        return _report(core, localize, messages, blocks)
    if core[:1].islower() and core.capitalize() in messages:
        return messages[core.capitalize()]
    for prefix in ('☀ ', '☾ ', '文 ', 'A↔ ', '◐ ', '✓ ', '‹ ', '○ ', '● ', '- ', '• '):
        if core.startswith(prefix):
            return prefix + localize(core[len(prefix):])
    for suffix in ('…', '...', ':'):
        if core.endswith(suffix):
            return localize(core[:-len(suffix)]) + suffix
    # Captions retain units and every digit exactly as provided by the engine.
    if unit:
        return localize(unit[1]) + unit[2]
    for delimiter in _DELIMITERS:
        if delimiter in core:
            return delimiter.join(localize(part) for part in core.split(delimiter))
    for prefix in ('Connect ', 'Create in ', 'Import in '):
        if core.startswith(prefix) and core[len(prefix):] in ('SolidCraft', 'Fusion', 'Autodesk Fusion'):
            return localize(prefix.strip()) + ' ' + core[len(prefix):]
    return text
