#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Audit source interface messages against the shared offline language catalog."""
import argparse
import ast
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from string import Formatter

ROOT = Path(__file__).resolve().parents[1]


def normalize_fields(text):
    names = {}
    def replace(match):
        name = match[1]
        if re.fullmatch(r'(?:arg\d+|message\d+|value)', name):
            return match[0]
        if name not in names:
            names[name] = '{arg'+str(len(names))+'}'
        return names[name]
    return re.sub(r'\{([A-Za-z_]\w*)(?::[^{}]+)?\}', replace, text)


def is_message(text, *, visible=False):
    """Exclude identifiers, units, code, paths and markup rather than translate data."""
    if not isinstance(text, str):
        return False
    if text.strip() in ('mm', 'rpm', 'deg', 'px', 'Nm'):
        return False
    # Short captions also occur in tables of choices, outside widgets.
    if re.fullmatch(r'(?:[A-Z][a-z]|OK)(?: [a-z]{1,2})*[.:!?…]?', text):
        return True
    if visible and re.fullmatch(r'[a-z]{2,}|[A-Z]{2,}', text):
        return True
    if re.fullmatch(r'(?:e\.g\. |[\d, :]+ or )\d[\d, :]*(?: or [\d, :]+)?', text):
        return True
    if not re.search(r'[A-Za-z]{3}', text):
        return False
    if re.fullmatch(r'[A-Za-z0-9_\\|?*+()\[\]0-9:\-]+', text) and ('_' in text or '\\d' in text):
        return False  # Generated component identifiers and regular expressions.
    literal = re.sub(r'\{(?:arg\d+|value|[A-Za-z_]\w*(?::[^{}]+)?)\}', '', text)
    if not re.search(r'[A-Za-z]{3}', literal):
        return False
    if not re.search(r'[a-z]{2}|[A-Z]{3} [A-Z]{3}', literal):
        return False
    if text.startswith(('~/', '#!', '@define-color ', 'Software\\')):
        return False
    if re.fullmatch(r'\.[\w-]+\s+[.\w:#()\-]+', literal):
        return False
    if re.fullmatch(r'(?:alpha|cubic-bezier|calc|rgba?|matrix|translate)\('
                    r'(?:[\d.,%+ \-]|black|px)*\)(?: scale\([ \d.]*\))?', literal):
        return False
    # Words such as "import" and "return" also occur in backend diagnostics.
    if re.match(r'\s*(?:import |def |return |uniform |precision |void )', text):
        return False
    if any(word in text for word in ('://', ' xmlns', '<svg', '<div', '<!doctype',
            'function(', '=>', 'self.', 'Gtk.',
            'background:', 'border:', 'font-size:', 'ratiolab_', 'SELECT ',
            'PROTOCOL_VERSION', 'sys.', '__name__', '\x00', '$', '&&', '||',
            '#version', 'gl_', '::',
            'trap -', 'finish;', 'Log-Failure', 'Get-Process', 'Start-Sleep', 'FILE_DESCRIPTION', 'FILE_NAME')):
        return False
    if re.fullmatch(r'[\w./#:@+*?=\-]+', literal) and not re.fullmatch(r'[A-Z][a-z]+', literal):
        return False
    if re.search(r'[{}]', literal):
        return False
    if re.match(r'^\s*(?:if\s*\[|then\b|fi\b|done\b|exit \d|sleep\s+\d|mkdir\b|chmod\b|set -|exec |cp |mv |rm |kill |while )', text):
        return False
    if '\n' in text and (re.search(r'^\s*(?:# |//|class |try:|from |if |\[)', text, re.M)
                         or text.count('{') > 8):
        return False
    if re.fullmatch(r'[\w./*?\-]+\.(?:py|json|png|svg|js|css|md|txt|so|dll|exe|ttf|ttc)', text):
        return False
    return True


# These assignments contain native identifiers, patterns or script lines. Other
# strings in the same modules (including exceptions) still need coverage.
NON_TEXT_ASSIGNMENTS = {
    'solidcraft_link.py': {'PREFIX', 'PHYSICAL_NAMES', 'FAMILY_NAMES'},
    'solidcraft_za.py': {'prefix', 'tag', 'axis', 'axis_sketch', 'profile', 'ridge', 'name'},
    'theme_preferences.py': {'MATTE_FINISHES'},
    'update_install.py': {'lines', 'checks'},
    'update_macos.py': {'prefix'},
}


def bridge_template(expression, excluded):
    """Join the literal operands of a bridge error, preserving nested calls."""
    pieces, index = [], 0
    pending = [expression]
    while pending:
        part = pending.pop()
        if isinstance(part, ast.BinOp) and isinstance(part.op, ast.Add):
            pending.extend((part.right, part.left))
        elif isinstance(part, ast.Constant) and isinstance(part.value, str):
            excluded.add(part)
            pieces.append(part.value)
        else:
            pieces.append(f'{{arg{index}}}')
            index += 1
    return ''.join(pieces)


def python_context(tree, filename):
    """Classify occurrences, so the same words can still be collected elsewhere."""
    excluded = set()
    visible = set()
    templates = {}
    for block in ast.walk(tree):
        if isinstance(block, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if ast.get_docstring(block, clean=False) is not None:
                excluded.add(block.body[0].value)
        elif isinstance(block, ast.JoinedStr):
            # Keep literals in the expressions (e.g. tr('Stage')), not fragments.
            excluded.update(block.values)
        elif isinstance(block, ast.Call):
            func = block.func
            if isinstance(func, ast.Name) and func.id == 'dict':
                # The discovery API returns this prose as canonical metadata.
                for keyword in block.keywords:
                    if keyword.arg == 'derived_parameters' and not any(
                            isinstance(node, ast.Call) for node in ast.walk(keyword.value)):
                        excluded.update(ast.walk(keyword.value))
            if not block.args:
                continue
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
            arg = block.args[0]
            if name in ('tr', 'translate', 'set_placeholder_text'):
                visible.add(arg)
            elif name == 'BridgeError' and len(block.args) == 2:
                message = block.args[1]
                if isinstance(message, ast.BinOp) and isinstance(message.op, ast.Add):
                    templates[message] = bridge_template(message, excluded)
            elif name in ('startswith', 'endswith', 'require_version'):
                excluded.update(arg.elts if isinstance(arg, ast.Tuple) else [arg])
            elif (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                  and func.value.id == 're' and name != 'escape'):
                excluded.update(ast.walk(arg))
            elif filename == 'solidcraft_recipe.py' and (name == 'parameter' or ast.unparse(func) == 'taken.append'):
                excluded.add(arg)  # Prefix or reserved native CAD parameter name.
            elif filename == 'solidcraft_za.py' and name == 'add':
                for keyword in block.keywords:
                    if keyword.arg == 'name':
                        excluded.update(ast.walk(keyword.value))
            elif filename == 'parameter_help_diagrams.py' and name == 'dimension' and len(block.args) >= 3:
                symbol = block.args[2]
                if isinstance(symbol, ast.Constant) and re.fullmatch(r'[A-Z][a-z]', str(symbol.value)):
                    excluded.add(symbol)  # Two-letter dimension symbols such as Ro.
        elif isinstance(block, ast.BinOp) and isinstance(block.op, ast.Div):
            excluded.add(block.right)  # pathlib directory or filename.
        elif isinstance(block, ast.Subscript) and isinstance(block.slice, ast.JoinedStr):
            excluded.add(block.slice)
        elif isinstance(block, ast.Compare) and isinstance(block.ops[0], (ast.In, ast.NotIn)):
            excluded.add(block.left)
        elif isinstance(block, (ast.Assign, ast.AugAssign)):
            target = block.targets[0] if isinstance(block, ast.Assign) else block.target
            name = getattr(target, 'id', None)
            if filename == 'calculation_reader.py' and name == 'categories' and isinstance(block.value, ast.List):
                # Only the first column is a search regex; the second is a heading.
                excluded.update(pair.elts[0] for pair in block.value.elts if isinstance(pair, ast.Tuple) and pair.elts)
            if name in NON_TEXT_ASSIGNMENTS.get(filename, ()):
                excluded.update(ast.walk(block.value))
        elif filename == 'solidcraft_recipe.py' and isinstance(block, ast.Dict):
            for key, value in zip(block.keys, block.values):
                if isinstance(key, ast.Constant) and key.value == 'regeneration':
                    excluded.add(value)  # Serialized component metadata.
        elif isinstance(block, ast.If) and filename in ('calculation_reader.py', 'bom_ui.py'):
            # Already-localized Italian note overrides and dimension replacements.
            test = block.test.values[0] if isinstance(block.test, ast.BoolOp) else block.test
            if ast.unparse(test) != "language == 'it'":
                continue
            for statement in block.body:
                for child in ast.walk(statement):
                    if isinstance(child, ast.Assign) and getattr(child.targets[0], 'id', None) in ('translated', 'text'):
                        excluded.update(ast.walk(child.value))
    return excluded, visible, templates


def python_messages(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    excluded, visible, templates = python_context(tree, path.name)
    for node in ast.walk(tree):
        if node in excluded:
            continue
        if node in templates:
            text = templates[node]
        elif isinstance(node, ast.JoinedStr):
            pieces, index = [], 0
            for part in node.values:
                if isinstance(part, ast.Constant):
                    pieces.append(part.value)
                else:
                    message = ast.unparse(part.value) in ('error', 'str(error)', 'reason', 'message', 'error.message')
                    pieces.append('{'+('message' if message else 'arg')+str(index)+'}')
                    index += 1
            text = ''.join(pieces)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        else:
            continue
        text = normalize_fields(text)
        if re.fullmatch(r'[\w.+-]+/[\w.+-]+;\s*charset=[\w.-]+', text, re.I):
            continue  # MIME type with charset, not a sentence mentioning it.
        if path.name.startswith('solidcraft_') and re.fullmatch(
                r'(?:\{arg\d+\}|[0-9.,()+*/^ \-]|pi|t|mm|rad|(?:sin|cos|tan|atan|sqrt|min)\()+', text):
            continue
        if path.name == 'install_desktop.py' and re.match(r'\[Desktop Entry\]|[A-Z]\w+(?:\[\w+\])?=', text):
            continue
        diagram = path.name == 'parameter_help_diagrams.py' and re.fullmatch(r'[A-Za-z-]{3,}', text)
        if diagram or is_message(text, visible=node in visible):
            yield text


# Argument positions carrying prose to the native/Wasm adapters. In particular
# the first two arguments of constraint() are a stable ID and a list of fields.
RUST_DIAGNOSTICS = {
    'Err': (0,), 'ok_or': (0,), 'ok_or_else': (0,), 'map_err': (0,),
    'warnings.push': (0,), 'failures.push': (0,), 'constraint': (2, 3),
    'reject': (2,), 'append_floats': (2,),
}
RUST_TOKEN = re.compile(
    r'//[^\n]*|/\*.*?\*/|#\[\s*(?:cfg\s*\(\s*test\s*\)|test)\s*\]'
    r'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])'|[()\[\]{},]'''
    r'|(?P<fn>\bfn\s+)?(?P<call>\b(?:(?:warnings|failures)\s*\.\s*push|\w+!?))\s*\(', re.S)
RUST_JSON_TEXT = re.compile(
    r'(?:\["(?:reason|failure_reason|dimension_kind)"\]\s*='
    r'|\["failures"\]\.as_array_mut\(\)\.unwrap\(\)\.push\()\s*$')
RUST_JSON_FIELD = re.compile(r'(?:"(?:reason|gauge_note)"|"error"\s*:\s*\{[^{}]*"(?:message|remedy)")\s*:\s*$')
RUST_GAUGE_FIELD = re.compile(
    r'(?:"(?:scope|basis)"\s*:|\[\s*"diameter_selection_basis"\s*\]\s*=\s*json!\s*\()\s*$')


def rust_format(text):
    """Rust format!: implicit indices advance independently of named/numbered ones."""
    out, fields, implicit = [], {}, 0
    for literal, name, spec, _ in Formatter().parse(text):
        out.append(literal)
        if name is None:
            continue
        if '.*' in spec:
            # Rust consumes the precision argument before the value.
            spec = spec.replace('.*', f'.{implicit}$')
            implicit += 1
        if not name:
            name = str(implicit)
            implicit += 1
        # Backreferences require identical rendered values, including precision.
        index = fields.setdefault((name, spec), len(fields))
        out.append('{arg'+str(index)+'}')
    return ''.join(out)


def rust_diagnostic(call, index, function, before):
    if call == 'json!':
        # axial() returns a failure reason or null, even on the Ok channel.
        return RUST_JSON_FIELD.search(before) or (function == 'axial' and re.search(r'\bOk\(\s*json!\(\s*$', before))
    if call == 'unwrap_or':
        return re.search(r'\["failure_reason"\]\s*\.as_str\(\)\s*\.unwrap_or\(\s*$', before)
    return call == 'json_text' or index in RUST_DIAGNOSTICS.get(call, ())


def rust_messages(path):
    """Track delimiters and call arguments for the kernel's diagnostic forms."""
    source = path.read_text(encoding='utf-8')
    stack = [('', 0)]
    function = ''
    test_depth = None
    for match in RUST_TOKEN.finditer(source):
        token = match[0]
        if token.startswith('#') and test_depth is None:
            test_depth = 0
        elif test_depth is not None:
            # Test modules and individual tests can precede production code.
            if token == '{':
                test_depth += 1
            elif token == '}':
                test_depth = test_depth - 1 or None
        elif match['call'] or token == '(':
            call = re.sub(r'\s+', '', match['call'] or '')
            if match['fn']:
                function = call
            if call == 'json!' and RUST_JSON_TEXT.search(source[max(0, match.start()-100):match.start()]):
                call = 'json_text'
            stack.append((call, 0))
        elif token == '{':
            stack.append(stack[-1])  # if/else alternatives in Err or reject.
        elif token == '[':
            stack.append(('', 0))
        elif token in ')]}':
            stack.pop()
        elif token == ',':
            call, index = stack[-1]
            stack[-1] = (call, index+1)
        elif token.startswith('"'):
            call, index = stack[-1]
            before = source[max(0, match.start()-100):match.start()]
            formatted = (call, index) == ('format!', 0)
            if formatted:
                call, index = stack[-2]
            gauge_report = (call == 'json!' and function in ('gauges', 'default_gauge')
                            and RUST_GAUGE_FIELD.search(before))
            if (function in ('ratiolab_request', 'dispatch') and
                    token.startswith((r'"{\"ok\":false,\"error\":', r'"\x01{\"code\":'))):
                # The two ABI failure envelopes contain one displayable field.
                record = json.loads(ast.literal_eval(token).removeprefix('\x01'))
                text = record.get('error', record)['message']
            elif gauge_report or rust_diagnostic(call, index, function, before):
                text = ast.literal_eval(token)
                if formatted:
                    text = rust_format(text)
                    # The verification reason is itself a translatable diagnostic.
                    if re.match(r'\s*,\s*\w+\["verification"\]\["failure_reason"\]', source[match.end():match.end()+100]):
                        text = text.replace('{arg0}', '{message0}')
            else:
                continue
            # gauge_report_lines also displays a bare ISO reference.
            if (gauge_report and text.strip()) or is_message(text):
                yield text


JS_REGEX = re.compile(r'/(?:\\.|[^/\\\[\r\n]|\[(?:\\.|[^\]\\\r\n])*\])+/[a-z]*')
JS_DOM_CAPTION = re.compile(r"""\b(?:node|element|make|el)\s*\(\s*['"][\w-]+['"]\s*,\s*$""")
JS_NON_TEXT = re.compile(
    r'(?:\b(?:querySelector(?:All)?|matches|closest|matchMedia|startsWith|RegExp|fonts\.load)(?:\?\.)?\('
    r'|\.(?:className|fontFamily)\s*\+?='
    r'|setAttribute\([\'"](?:transform|gradientTransform|class)[\'"],'
    # DOM helper calls: (tag, text, className).
    r'|\b(?:node|element|make|el)\([^,()]+,[^,()]*,)\s*$')
PDF_SYNTAX = re.compile(
    r'(?:[<>\[\]\s\d]|/\w+|\(\w+\)|R|cm|Do|Q|obj|endobj|stream|endstream|xref|startxref|trailer)+')


def javascript_messages(path):
    """Scan literal text, re-entering JavaScript at each template interpolation."""
    source = path.read_text(encoding='utf-8')
    messages = []

    def scan(index, nested=False):
        depth = 0
        while index < len(source):
            char = source[index]
            if source.startswith('//', index):
                end = source.find('\n', index)
                index = len(source) if end < 0 else end + 1
            elif source.startswith('/*', index):
                end = source.find('*/', index+2)
                index = len(source) if end < 0 else end+2
            elif char in "'\"`":
                index = string(index, nested)
            elif char == '/' and re.search(r'(?:^|[=(:,!?&|;>{]|\breturn)\s*$', source[max(0, index-32):index]):
                # Regex character classes can themselves contain quotes, / and `.
                regex = JS_REGEX.match(source, index)
                index = regex.end() if regex else index+1
            else:
                if char == '}' and nested and depth == 0:
                    return index+1
                depth += (char == '{') - (char == '}')
                index += 1
        return index

    def string(index, nested):
        before = source[max(0, index-160):index]
        quote = source[index]
        index += 1
        pieces, number = [], 0
        while index < len(source):
            char = source[index]
            if char == '\\' and index+1 < len(source):
                escape = source[index+1]
                pieces.append({'n':'\n','t':'\t','r':'\r'}.get(escape, escape))
                index += 2
            elif char == quote:
                index += 1
                break
            elif quote == '`' and source.startswith('${', index):
                start = index+2
                index = scan(start, nested=True)
                expression = source[start:index-1].strip()
                pieces.append('{'+('message' if expression in ('error', 'error.message', 'reason', 'message') else 'arg')+str(number)+'}')
                number += 1
            else:
                pieces.append(char)
                index += 1
        text = ''.join(pieces)
        if quote == '`' and text == '{arg0} · RatioLab':
            return index  # User document name and application brand.
        # A ternary can supply a single lower-case word; ?? often supplies an ID.
        visible = JS_DOM_CAPTION.search(before) or (nested and re.search(r'(?<!\?)[?:]\s*$', before))
        if not visible and text.isalpha() and text.islower():
            # A caption can also be stored just before localize(caption).
            assignment = re.search(r'\bconst\s+(\w+)\s*=[^;{}]*$', before)
            visible = (re.search(r'\blocalize\s*\(\s*$', before) or
                       (assignment and re.search(rf'\blocalize\s*\(\s*{assignment[1]}\s*\)', source[index:index+256])))
        if (is_message(text, visible=visible) and not JS_NON_TEXT.search(before)
                and not (path.name == 'ui-catalog.js' and re.match(r'\^\w+:', text))  # Matte finish regexes.
                and not (path.name == 'sheet-pdf.js' and PDF_SYNTAX.fullmatch(text))):
            messages.append(text)
        return index

    scan(0)
    return messages


class HTMLMessages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.messages = []
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.ignored += 1
        if self.ignored:
            return
        for key, value in attrs:
            if key in ('title', 'aria-label', 'aria-description', 'alt', 'placeholder') and is_message(value, visible=True):
                self.messages.append(value)

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.ignored = max(0, self.ignored-1)

    def handle_data(self, data):
        if not self.ignored and is_message(data.strip(), visible=True):
            self.messages.append(data.strip())


def inventory():
    messages = {}
    # Backend exceptions/notes can reach UI dialogs; include their public source
    # text while keeping canonical serialized output and APIs in English.
    python_sources = sorted((ROOT/'src').glob('*.py'))
    # Fusion sends exception strings and error replies back to the desktop.
    # Thread names, endpoints and log text in the add-in stay internal.
    for path in sorted((ROOT/'src/ratiolab_resources/fusion_addin/RatioLabBridge').glob('*.py')):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and node.exc.args:
                expression = node.exc.args[0]
            elif isinstance(node, ast.keyword) and node.arg == 'error':
                expression = node.value
            else:
                continue
            if isinstance(expression, (ast.Constant, ast.BinOp)):
                text = bridge_template(expression, set())
                if is_message(text):
                    messages.setdefault(text, set()).add(str(path.relative_to(ROOT)))
    bridge = ROOT/'webapp/engine_bridge.py'
    if bridge.is_file():
        python_sources.append(bridge)
    for path in python_sources:
        if path.name in ('ui_language.py', 'ratiolab_mcp.py', 'ratiolab_cli.py'):
            continue
        for text in python_messages(path):
            messages.setdefault(text, set()).add(str(path.relative_to(ROOT)))
    for path in sorted((ROOT/'rust/geometry-kernel/src').rglob('*.rs')):
        for text in rust_messages(path):
            messages.setdefault(text, set()).add(str(path.relative_to(ROOT)))
    for path in sorted((ROOT/'webapp').glob('*.js')):
        if path.name == 'ui-language.js':
            continue
        for text in javascript_messages(path):
            messages.setdefault(text, set()).add(str(path.relative_to(ROOT)))
    parser = HTMLMessages()
    parser.feed((ROOT/'webapp/index.html').read_text())
    for text in parser.messages:
        messages.setdefault(text, set()).add('webapp/index.html')
    return {text: sorted(paths) for text, paths in sorted(messages.items())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', type=Path)
    args = parser.parse_args()
    messages = inventory()
    if args.inventory:
        args.inventory.write_text(json.dumps(messages, ensure_ascii=False, indent=2)+'\n')
    catalog = json.loads((ROOT/'src/ratiolab_resources/ui-translations.json').read_text())
    missing = {code:[text for text in messages if text not in translations]
               for code, translations in catalog['translations'].items()}
    print(json.dumps({code:len(values) for code, values in missing.items()}))
    return int(any(missing.values()))


if __name__ == '__main__':
    raise SystemExit(main())
