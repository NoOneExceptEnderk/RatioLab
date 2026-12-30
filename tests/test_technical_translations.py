# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Technical message coverage, substitutions and unchanged engineering data."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from ui_language import catalog, translate

ROOT = Path(__file__).resolve().parents[1]


def load_audit():
    spec = importlib.util.spec_from_file_location('ui_translation_audit', ROOT/'scripts/check-ui-translations.py')
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    return audit


class MessageCollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = load_audit()

    def test_short_captions_and_numeric_examples(self):
        for module, collect in [('src/combination_search_ui.py', self.audit.python_messages),
                                ('webapp/tools.js', self.audit.javascript_messages)]:
            with self.subTest(module=module):
                messages = set(collect(ROOT/module))
                self.assertFalse({'From', 'To', 'Step', 'Target ratio', 'e.g. 5:1'} - messages)
        self.assertIn('On', set(self.audit.python_messages(ROOT/'src/parameter_help_ui.py')))

    def test_accessible_and_visible_html_text(self):
        parser = self.audit.HTMLMessages()
        parser.feed('<img alt="Side view"><button aria-description="Move the wheel">Go</button>'
                    '<button title="Go up">OK</button><input placeholder="To:">'
                    '<label>To</label><span>ISOMETRIC</span><style>.wheel { color: red }</style>'
                    '<script>show("Not a label")</script>')
        self.assertCountEqual(parser.messages, [
            'Side view', 'Move the wheel', 'Go', 'Go up', 'OK', 'To:', 'To', 'ISOMETRIC',
        ])

    def test_python_filters_are_not_messages_but_their_descriptions_are(self):
        messages = set(self.audit.python_messages(ROOT/'src/calculation_reader.py'))
        self.assertLessEqual({'Nominal forces', 'Profile and backlash', 'Inspection dimensions'}, messages)
        self.assertFalse({'nominal forces', 'backlash|tooth profiles?|fillet|profile shift',
                          'Total nominal pair backlash is shared'} & messages)
        self.assertFalse(any(text.startswith('Il gioco nominale') for text in messages))

    def test_backend_errors_survive_code_and_pattern_filters(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'solidcraft_recipe.py'
            path.write_text(r'''
pattern = re.compile(r'Key Shaft_(input|output): diameter (\S+) mm')
if note.startswith('Nominal output '):
    raise ValueError(f'Cannot import {name}: {error}')
flank = f'{base} * sqrt(1 + t^2)'
help_text = 'The curve uses sqrt(1 + t^2) at uniform pitch.'
raise RuntimeError('The export did not return a completed result.')
''', encoding='utf-8')
            self.assertCountEqual(self.audit.python_messages(path), [
                'Cannot import {arg0}: {message1}', 'The curve uses sqrt(1 + t^2) at uniform pitch.',
                'The export did not return a completed result.',
            ])

    def test_engineering_labels_survive_identifier_filters(self):
        labels = set(self.audit.python_messages(ROOT/'src/parameter_help_diagrams.py'))
        self.assertFalse({'D seat', 'Band', 'threaded length'} - labels)
        self.assertFalse({'Ro', 'Lj'} & labels)
        properties = set(self.audit.python_messages(ROOT/'src/bom.py'))
        self.assertIn('Member speed [rpm]', properties)
        native = set(self.audit.python_messages(ROOT/'src/solidcraft_za.py'))
        self.assertIn('SolidCraft did not produce the two closed native ZA bodies.', native)
        self.assertFalse({'Za', ' tooth sector', '{arg0} axial profile {arg1}'} & native)

    def test_api_metadata_does_not_hide_errors(self):
        messages = set(self.audit.python_messages(ROOT/'src/ratiolab_agent.py'))
        self.assertIn('Import accepts UTF-8 JSON configuration files only.', messages)
        self.assertFalse({
            'The generator resolves the active stages and their I/O rates.',
            'The generator recomputes bearing-linked bores/widths, nominal fits, printed-shaft seats, dependent teeth and I/O rates.',
            ' Returned canonical parameters are authoritative; compare them after every change.',
        } & messages)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'api.py'
            path.write_text('''
data = dict(derived_parameters="Canonical discovery notes.")
error = dict(derived_parameters=tr("Missing derived parameter."))
raise ValueError("Invalid discovery arguments.")
''', encoding='utf-8')
            self.assertCountEqual(self.audit.python_messages(path), [
                'Missing derived parameter.', 'Invalid discovery arguments.',
            ])

    def test_browser_engine_limitations_and_errors_reach_the_inventory(self):
        sources = self.audit.inventory()
        # A failed desktop transfer also displays the add-in's reply. Collect
        # complete errors without exposing transport metadata as UI labels.
        bridge = 'src/ratiolab_resources/fusion_addin/RatioLabBridge/'
        for text, module in [
                ('Fusion STEP import failed for {arg0}', 'fusion_import.py'),
                ('Fusion bridge is busy; wait for pending work', 'bridge_server.py'),
                ('Could not dispatch work to Fusion', 'bridge_server.py')]:
            self.assertIn(bridge + module, sources.get(text, []))
        self.assertNotIn('[redacted]', sources)
        self.assertNotIn('Fusion STEP import failed for ', sources)
        for text in [
                'Units are millimetres. Exports use nominal assembly coordinates.',
                'Display buffers use float32; sampled source geometry uses binary64. '
                'Extended-precision analytic results have a separate precision record.',
                'Sampled geometry and ideal motion do not establish strength, service life or manufacturing readiness.',
                'SVG/DXF are local planar sections with placement metadata; twisted/deformed sections are not manufacturing developments.',
                'Strain-wave motion is prescribed deformation, not an elastic solution.',
                'Export exceeds the 128 MiB uncompressed limit.',
                'Unknown component sheet action.',
                'Discrete sampled surface facets in mm; no analytic CAD measurement.',
                '{arg0}: expected {arg1} finite coordinates.',
        ]:
            with self.subTest(text=text):
                self.assertIn('webapp/engine_bridge.py', sources.get(text, []))
        self.assertNotIn('text/plain;charset=utf-8', sources)

    def test_bridge_errors_keep_complete_templates_and_nested_messages(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'adapter.py'
            path.write_text('''
data = dict(mime='text/plain;charset=utf-8' if plain else 'application/json')
warnings.append('Expected text/plain;charset=utf-8 for this file.')
raise BridgeError('invalid_arguments', name + ': expected ' + str(size) + ' finite coordinates.')
raise BridgeError('invalid_parameters', key + ': a boolean value is required.')
raise BridgeError('unknown_method', 'Unknown engine method: ' + str(method))
raise BridgeError('invalid_parameters', 'Unsupported options: ' + ', '.join(sorted(options)))
raise BridgeError('invalid_geometry', str(error) + ': ' + part.name)
raise BridgeError('invalid_geometry', tr('Check the profile.') + ': ' + part.name)
raise ValueError('Missing source component.')
''', encoding='utf-8')
            self.assertCountEqual(self.audit.python_messages(path), [
                'Expected text/plain;charset=utf-8 for this file.',
                '{arg0}: expected {arg1} finite coordinates.', '{arg0}: a boolean value is required.',
                'Unknown engine method: {arg0}', 'Unsupported options: {arg0}',
                'Check the profile.', 'Missing source component.',
            ])

    def test_kernel_diagnostics_reach_the_inventory_with_origins(self):
        sources = self.audit.inventory()
        for module, text in [
                ('engineering', 'Negative working backlash in the internal pair: reduce centre distance or increase tooth allowance.'),
                ('engineering', 'Nominal tip-to-tip contact extends outside the generated usable involutes. '
                 'Non-involute root contact may interfere even when the usable contact ratio exceeds one; qualify the paired root/tip geometry.'),
                ('engineering', 'Wheel {arg0}: rounded-rack undercut; actual envelope and trimming are recorded per part.'),
                ('engineering', 'Planetary internal polygon clearance unresolved: {message0}'),
                ('engineering', 'missing verification'),
                ('construction', 'Bore too large for the worm root diameter.'),
                ('construction', 'Reduce the bore or module, or increase the worm diameter.'),
                ('internal_mesh', 'Interval evaluation budget exhausted.'),
                ('internal_mesh', 'Unsupported axial placement or section construction.'),
                ('measurement', 'The two measuring gauges overlap or touch each other.'),
                ('measurement', 'No integer tooth span has symmetric contacts on both useful involute flanks.'),
                ('meshing', 'usable involute coverage below one tooth period'),
                ('preview', 'Nonfinite preview material'),
                ('protocol', 'Geometry calculation panicked'),
                ('protocol', 'Invalid input buffer'),
                ('buffers', 'Geometry calculation panicked'),
                ('kinematics', 'Wolfrom determinant P1*Ro−Rf*P2 is zero: the output is stationary; no finite reducer ratio exists.'),
                ('collision', 'Invalid collision {arg0}'),
                ('mixed_train', 'stages[{arg0}]: the {arg1} must be nonempty.'),
                ('cylindrical', 'Desired backlash exceeds {arg0} mm at the parameter limit {arg1} mm.'),
        ]:
            with self.subTest(text=text):
                self.assertIn(f'rust/geometry-kernel/src/{module}.rs', sources.get(text, []))
        self.assertIn('src/engineering.py', sources.get(
            'Rounded-rack undercut: minimum x {arg0}; indicative virtual-tooth limit {arg1}. Actual trimming is reported per part.', []))

    def test_kernel_gauge_report_omits_unrendered_measurement_metadata(self):
        messages = set(self.audit.rust_messages(ROOT/'rust/geometry-kernel/src/measurement.rs'))
        self.assertLessEqual({
            'external/internal spur involute; balls or axial cylindrical rollers; theoretical dimensions only',
            'ISO 21771:2007 A.5 equations (A.42)-(A.46), A.6, A.7 equations (A.47)-(A.48); actual allowance-reduced profile',
            'target useful involute contact nearest the reference circle, then interval midpoint; not a stock gauge size',
            'external/internal spur involute', 'ISO 21771:2007 A.5-A.7',
        }, messages)
        self.assertFalse({
            'point contact for balls; axial line contact for rollers',
            'external spur cylindrical involute; symmetric flat jaws; theoretical dimensions only',
            'ISO 21771:2007 A.2.1 equations (A.6), (A.9); actual allowance-reduced profile; no gauge tolerances or strength assessment',
        } & messages)

    def test_kernel_nested_test_attributes_keep_the_module_boundary(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'sample.rs'
            path.write_text('''
#[cfg(test)]
mod tests {
    #[test]
    fn example() { Err("Test-only rejection".into()) }
    fn helper() { Err("Hidden helper failure".into()) }
}
fn validate() { Err("Visible production failure".into()) }
''', encoding='utf-8')
            self.assertEqual(list(self.audit.rust_messages(path)), ['Visible production failure'])

    def test_kernel_dynamic_precision_consumes_an_implicit_argument(self):
        self.assertEqual(self.audit.rust_format('{:.*} and {1} vs {}'), '{arg0} and {arg1} vs {arg2}')
        self.assertEqual(self.audit.rust_format('{x:.*} {x:.*} {x:.0$} {2} {}'),
                         '{arg0} {arg1} {arg0} {arg2} {arg2}')

    def test_kernel_diagnostic_context_and_format_fields(self):
        with TemporaryDirectory() as folder:
            audit = load_audit()
            audit.ROOT = Path(folder)
            kernel = audit.ROOT/'rust/geometry-kernel/src'
            kernel.mkdir(parents=True)
            (audit.ROOT/'webapp').mkdir()
            (audit.ROOT/'webapp/index.html').touch()
            (kernel/'sample.rs').write_text(r'''
// Err("Developer note in a comment")
/* warnings.push("A commented warning"); */
#[cfg(test)]
mod tests { fn check() { Err("Test-only rejection".into()) } }
#[test]
fn example() { Err("Another test failure".into()) }
let trace = json!({"method":"Continuous nominal trace", "relation":"roll2 = a sin(alpha_w) - roll1"});
eprintln!("Unrendered console trace");
let log = "{\"message\":\"Private protocol trace\"}";
let log = json!({"message":"Unrendered protocol trace"});
fn metadata() { Ok(json!("Nominal trace description")) }
let tag = format!("{} cylindrical screw flanks", variant);
data["status"] = json!("not_evaluated");
let err = data.map_err(|e| format!("{key}: {e}"));
let value = source.ok_or("Missing numeric parameter")?;
let r = item.map_err(|_| "Invalid mesh radius")?;
warnings.push(format!("Wheel {}: shift {x:.3} vs {x:.3}; pair {1:?} and {0}", wheel, pair));
Err(constraint("internal.pair", &[format!("shafts[{stage}].{role}"), "opaque field"],
    &format!("Stage {index}: {value} exceeds {limit:.2} mm."), "Reduce the bore."));
Err(format!("{}: bore too large.", part["internal name"].as_str().unwrap_or("opaque fallback")));
Err(if variant == "za" { "Invalid ZA profile." } else { "Invalid ZI flank." }.into());
''', encoding='utf-8')
            self.assertCountEqual(audit.inventory(), [
                'Missing numeric parameter', 'Invalid mesh radius',
                'Wheel {arg0}: shift {arg1} vs {arg1}; pair {arg2} and {arg0}',
                'Stage {arg0}: {arg1} exceeds {arg2} mm.', 'Reduce the bore.',
                '{arg0}: bore too large.', 'Invalid ZA profile.', 'Invalid ZI flank.',
            ])

    def test_javascript_template_branches_and_regex_quotes(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'example.js'
            path.write_text(r'''
const pattern = /["']Not a caption["']/g;
const label = `Stage ${n}: ${ready ? `Output ${name}` : 'No result yet'}`;
const detail = `${problem ? 'Check geometry' : 'OK'}`;
const key = `${part.role ?? 'gear'}:${part.name}`;
const state = dirty ? 'not saved' : 'saved';
label.textContent = localize(state);
if (target.closest?.('.group button')) show('Previous stage');
node.querySelector(`[data-stage="${n}"]`).textContent = `Failure: ${error.message}`;
''', encoding='utf-8')
            self.assertCountEqual(self.audit.javascript_messages(path), [
                'Stage {arg0}: {arg1}', 'Output {arg0}', 'No result yet', 'Check geometry',
                'OK', 'not saved', 'saved', 'Previous stage', 'Failure: {message0}',
            ])

    def test_javascript_dom_captions(self):
        app = set(self.audit.javascript_messages(ROOT/'webapp/app.js'))
        self.assertFalse({'SEL', 'VIEW', 'COMPONENT', 'ROLE', 'saved'} - app)

    def test_document_title_preserves_the_filename_and_brand(self):
        app = set(self.audit.javascript_messages(ROOT/'webapp/app.js'))
        self.assertNotIn('{arg0} · RatioLab', app)

    def test_javascript_localized_state_handles_line_breaks(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'example.js'
            path.write_text('''
const ids = ['MODE', 'ROLE_ID', 'flag'];
node('span', 'VIEW', 'HEADING');
element('div', 'ROLE');
const state =
  dirty ? 'not saved' :
  'saved';
label.textContent = localize (
  state
);
document.title = `${name} · RatioLab`;
show(`${name} · RatioLab preview`);
''', encoding='utf-8')
            self.assertCountEqual(self.audit.javascript_messages(path), [
                'VIEW', 'ROLE', 'not saved', 'saved', '{arg0} · RatioLab preview',
            ])

    def test_pdf_and_css_syntax_are_not_messages(self):
        pdf = set(self.audit.javascript_messages(ROOT/'webapp/sheet-pdf.js'))
        self.assertIn('Could not encode the component sheet.', pdf)
        self.assertFalse({'<< /Type /Catalog /Pages 2 0 R >>', '\nendobj\n', '9px "RatioLab Noto Tamil"'} & pdf)
        app = set(self.audit.javascript_messages(ROOT/'webapp/app.js'))
        self.assertFalse({'field-group mixed-editor', '(max-width: 600px)', 'calc({arg0}% + {arg1}px)'} & app)
        workspace = set(self.audit.python_messages(ROOT/'src/workspace_ui.py'))
        self.assertFalse({'.results-strip flowboxchild:first-child', 'alpha(black, 0.13)'} & workspace)


class TechnicalTranslationTests(unittest.TestCase):
    def test_import_diagnostics_leave_component_names_intact(self):
        name = 'Pinion · Open / STEP\nClose {arg1}  '
        for language in catalog()['languages']:
            for prefix in ('Fusion STEP import failed for ',
                           'Imported bounds do not match the millimetre manifest for ',
                           'Imported volume does not match the millimetre manifest for '):
                with self.subTest(language=language, prefix=prefix):
                    message = translate(prefix + name, language)
                    self.assertIn(name, message)
                    if language != 'en':
                        self.assertNotIn(prefix, message)
            if language != 'en':
                self.assertNotIn('component name', translate('Invalid manifest component name', language))
                context = translate('Model: planetary / two_stage · I/O sun_carrier / stage 2 ring_input', language)
                self.assertNotIn('stage 2', context)
                for code in ('planetary', 'two_stage', 'sun_carrier', 'ring_input'):
                    self.assertIn(code, context)

    def test_source_message_inventory_has_every_language(self):
        inventory = load_audit().inventory()
        for language,messages in catalog()['translations'].items():
            self.assertFalse(set(inventory)-messages.keys(),language)

    def test_dynamic_values_and_embedded_placeholder_text_remain_literal(self):
        source = 'Configuration saved: {arg0}'
        filename = '/tmp/Tools/{arg1}/progetto α −0,000000000003.json'
        reason = 'Centre distance bounds are reversed.'
        for language,messages in catalog()['translations'].items():
            expected = source if language=='en' else messages[source]
            self.assertEqual(translate(source.replace('{arg0}',filename),language),expected.replace('{arg0}',filename))
            outer = 'Proposal not applied: {message0}'
            expected = outer if language=='en' else messages[outer]
            self.assertEqual(translate(outer.replace('{message0}',reason),language),expected.replace('{message0}',translate(reason,language)))
        self.assertEqual(translate('Triangolo STL degenere: −2.5e+12','en'),
                         'Degenerate STL triangle: −2.5e+12')

    def test_file_references_and_named_engineering_symbols_remain_canonical(self):
        for language,messages in catalog()['translations'].items():
            for source,target in messages.items():
                names = set(re.findall(r'\b[\w.-]+\.(?:json|step|stl|svg|dxf|py|png|csv|txt)\b',source))
                names.update(re.findall(r'\b(?:m[123]|P[12]|R[of]|mn|mx|mt|dref|cos|sin|tan|atan|atan2|sqrt|x_mm|pinion_angle_rad|pitch_radius_mm)\b',source))
                for name in names:
                    with self.subTest(language=language,source=source,name=name):
                        self.assertIn(name,target)

    def test_python_and_browser_match_on_rendered_technical_templates(self):
        node = os.environ.get('RATIOLAB_TEST_NODE') or shutil.which('node')
        if not node:
            self.skipTest('Node.js required for cross-runtime translation check')
        cases = []
        fields = re.compile(r'\{(value|arg\d+|message\d+)\}')
        for source in catalog()['translations']['en']:
            if not fields.search(source):
                continue
            raw = fields.sub(lambda match: '−0,000000000003' if match[1]=='value'
                             else 'Centre distance bounds are reversed.' if match[1].startswith('message')
                             else '/tmp/value{arg9} α' if match[1]=='arg0' else '-2.50000000001e+12',source)
            cases.append([raw,{code:translate(raw,code) for code in catalog()['languages']}])
        with TemporaryDirectory() as folder:
            path = Path(folder)/'cases.json';path.write_text(json.dumps(cases,ensure_ascii=False))
            result = subprocess.run([node,'--experimental-vm-modules',str(ROOT/'tests/webapp_technical_translations.mjs'),str(path)],
                capture_output=True,text=True,timeout=40)
        self.assertEqual(result.returncode,0,result.stdout+'\n'+result.stderr)


if __name__ == '__main__':
    unittest.main()
