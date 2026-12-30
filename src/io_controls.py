# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""GTK controls for selecting physical members without decoding permutations."""
import gi
from parallel_multistage import VARIANTS as PARALLEL_MULTISTAGE_VARIANTS
gi.require_version('Gtk', '4.0')
from gui_workflow import choice_dropdown
from language_ui import accessible_label
from gi.repository import Gtk, Pango
from kinematics import PAIRS, TRIPLES, options, default
MEMBER_HELP = {'sun': 'Central gear.', 'carrier': 'Support carrying the planet gears.', 'ring': 'Outer ring gear / housing.', 'eccentric': 'Shaft with an eccentric driving the discs.', 'output': 'Flange connected to the disc output pins.', 'wave': 'Generator that deforms the flexible gear.', 'flex': 'Flexible gear.', 'circular': 'Rigid ring gear.', 'input': 'First stage pinion.', 'case': 'Outer reducer housing.', 'cam': 'Cam driving the rollers.', 'cage': 'Cage carrying the rollers.'}

def label(text, style='muted'):
    p = Gtk.Label(label=text, xalign=0, wrap=True, css_classes=[style])
    p.set_max_width_chars(38)
    return p

def role_row(box, title, style):
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, css_classes=['io-role', style])
    body.append(label(title, 'field-label'))
    box.append(body)
    return body


def row(box, title, value, style):
    body = role_row(box, title, style)
    member = label(value, 'io-value')
    member.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    member.set_hexpand(True)
    body.append(member)
    return member


def readout(app, box, stage=0):
    result = label('', 'io-result')
    box.append(result)
    app.io_results.append((stage, result))


def three_members(app, body, key, stage, names, printed):
    source, target, fixed = app.option_values[key].split('_')
    controls = app.io_role_selectors[key] = {}
    for role, title, selected, members in (
        ('fixed', 'Fixed member', fixed, [m for m in names if not printed or m != 'eccentric']),
        ('input', 'Input', source, ['eccentric'] if printed else [m for m in names if m != fixed]),
    ):
        if len(members) == 1:
            member = row(body, title, names[selected], 'io-' + role)
            member.set_tooltip_text('The FDM shaft uses eccentric input. Select the standard construction for other driving members.')
            continue
        group = role_row(body, title, 'io-' + role)
        dropdown = choice_dropdown([names[m] for m in members], wrap_selection=True)
        accessible_label(app, dropdown, f'Stage {stage}', title)
        group.get_first_child().set_mnemonic_widget(dropdown)
        dropdown.set_selected(members.index(selected))
        dropdown.set_tooltip_text(MEMBER_HELP[selected])
        group.append(dropdown)

        def changed(widget, *_, role=role, members=members):
            if app.building:
                return
            member = members[widget.get_selected()]
            held = member if role == 'fixed' else fixed
            # Locking the current driver exchanges its role with the old fixed member.
            driver = member if role == 'input' else fixed if held == source else source
            output = next(m for m in names if m not in (driver, held))
            app.rebuild_options({key: '_'.join((driver, output, held))})

        dropdown.connect('notify::selected', changed)
        controls[role] = dropdown
    row(body, 'Output', names[target], 'io-output').set_tooltip_text(MEMBER_HELP[target])


def pair(app, box, active, values, variant):
    multistage = app.family == 'parallel' and variant in PARALLEL_MULTISTAGE_VARIANTS
    a, b = PAIRS[app.family]
    if multistage:
        from parallel_multistage import count
        a, b = 'Shaft 1', f'Shaft {count(values)+1}'
    group = role_row(box, 'Input', 'io-input')
    cards = Gtk.Box(spacing=3, homogeneous=True, hexpand=True, css_classes=['drive-member-cards'])
    group.append(cards)
    for key, member in (('forward', a), ('reverse', b)):
        button = Gtk.CheckButton(hexpand=True, css_classes=['drive-member-card'])
        title = label(member.partition(' · ')[0], 'drive-member-name')
        if ' · ' in member:
            button.set_tooltip_text(member)
        title.set_xalign(.5)
        title.set_hexpand(True)
        title.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        title.set_width_chars(1)
        button.set_child(title)
        if key == 'reverse':
            button.set_group(app.io_mode_buttons['forward'])
        button.set_active(key == active)

        def toggled(widget, key=key):
            if widget.get_active() and not app.building:
                app.rebuild_options({'io_scheme': key})

        button.connect('toggled', toggled)
        cards.append(button)
        app.io_mode_buttons[key] = button
    output = b if active == 'forward' else a
    value = row(box, 'Output', output.partition(' · ')[0], 'io-output')
    if ' · ' in output:
        value.set_tooltip_text(output)
    if app.family in ('bevel', 'hypoid', 'face'):
        details = Gtk.Expander(label='Motion details', css_classes=['motion-notes'])
        details.set_child(label('Positive rotation: pinion about local +X, wheel about local +Z.' if app.stage_ui.rows else
                                'Positive speeds use right-hand rotation about pinion world +X and wheel world +Z. Swapping roles preserves the physical gears and bores.'))
        box.append(details)
    if multistage:
        readout(app, box)


def build(app, values, variant, choice):
    box = app.io_box
    box.set_spacing(5)
    app.io_frame.set_label('Drive · input and output')
    app.io_frame.get_label_widget().set_wrap(True)
    box.set_tooltip_text(None)
    while (child := box.get_first_child()):
        box.remove(child)
    schemes = options(app.family)
    app.io_frame.set_visible(bool(schemes) or app.family in ('differential', 'rack'))
    app.io_selectors = {}
    app.io_role_selectors = {}
    app.io_mode_buttons = {}
    app.io_results = []
    app.io_policy_note = None
    if app.family == 'rack':
        row(box, 'Input', 'Pinion', 'io-input')
        row(box, 'Output', 'Rack', 'io-output')
        stroke = row(box, 'Remaining travel', '—', 'io-fixed')
        stroke.set_tooltip_text('Preview stops at the travel limit')
        app.io_results.append((0, stroke))
        return
    if app.family == 'wolfrom':
        app.option_values['io_scheme'] = 'sun_output_ring'
        row(box, 'Fixed member', 'First ring', 'io-fixed')
        row(box, 'Input', 'Sun', 'io-input')
        row(box, 'Output', 'Second ring · exposed annulus', 'io-output')
        details=Gtk.Expander(label='Motion details',css_classes=['motion-notes'])
        detail=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=7)
        details.set_child(detail)
        detail.append(label('The common carrier is free. Both planet rims are rigidly joined. This topology has no input/output swap.'))
        detail.append(label('Signs about local shaft axes' if app.stage_ui.rows else
                            'Positive rotation is counterclockwise viewed from +Z toward the XY plane. Physical backdrivability is not established.'))
        readout(app, detail)
        box.append(details)
        return
    if app.family == 'differential':
        classic=values.get('configuration','wrist')=='classic'
        details = Gtk.Expander(label='Motion details', css_classes=['motion-notes'])
        notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        notes.append(label('Carrier input and two side outputs' if classic else 'Two independent inputs'))
        notes.append(label('A=C−(B−A)/2 and B=C+(B−A)/2. All signs use world +X. Output split is not predicted from loads.' if classic else 'Input A is set in the motion bar. Set input B here. Both signs use the same world +X direction; the shafts face opposite sides.'))
        if not classic:
            notes.append(label('Equal speeds → carrier tilt. Opposing speeds → output spin. Other combinations move both axes.'))
        details.set_child(notes)
        demos = Gtk.Grid(column_homogeneous=True, column_spacing=4, row_spacing=4, css_classes=['motion-demos'])
        choices=[('Equal',12,0),('A held',12,24),('Counterrotate',0,24)] if classic else [('Tilt', 12, 12), ('Spin', 12, -12), ('Combined', 12, 0)]
        for i, (title, a, b) in enumerate(choices):
            button = Gtk.Button(label=title)
            button.get_child().set_wrap(True)
            button.get_child().set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            button.set_tooltip_text(f'Prescribe carrier C / difference B−A = {a:+g} / {b:+g} rpm; A held is a speed boundary, not a differential lock.' if classic else f'Demonstrate with inputs A / B = {a:+g} / {b:+g} rpm.')
            button.connect('clicked', lambda _, a=a, b=b, classic=classic: app.rebuild_options({'input_rpm':a,'output_difference_rpm' if classic else 'input_b_rpm':b}))
            demos.attach(button, i % 2, i // 2, 2 if i == 2 else 1, 1)
            app.io_mode_buttons[title.lower().replace(' ','_')] = button
        box.append(demos)
        readout(app, notes)
        box.append(details)
        return
    if not schemes:
        return
    legacy = 'wave_circular_flex' if app.family == 'harmonic' and values.get('harmonic_output') == 'circular' else default(app.family)
    active = values.get('io_scheme', legacy)
    app.option_values['io_scheme'] = active
    if app.family == 'worm':
        row(box, 'Input', 'Worm', 'io-input')
        row(box, 'Output', 'Wheel', 'io-output')
        if app.stage_ui.rows:
            readout(app, box)
        return

    commit = app.rebuild_options
    if app.family in TRIPLES:
        names = TRIPLES[app.family]
        two = app.family == 'planetary' and variant in ('two_stage', 'two_stage_double')
        printed = app.family == 'cycloidal' and values.get('eccentric_design') == 'fdm_bolted'
        for stage in range(1, 3 if two else 2):
            key = 'io_scheme' if stage == 1 else 'io_scheme2'
            scheme = values.get(key, active)
            app.option_values[key] = scheme
            body = box
            if two:
                frame = Gtk.Frame(label=f'Stage {stage}', css_classes=['io-stage'])
                body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7,
                               margin_start=8, margin_end=8, margin_top=8, margin_bottom=8)
                frame.set_child(body)
                box.append(frame)
            three_members(app, body, key, stage, names, printed)
            if two:
                readout(app, body, stage)
            if two and stage == 1:
                box.append(label('↓ Stage 1 output drives stage 2 input.', 'field-label'))
        custom = any(app.option_values[k] != default(app.family) for k in app.io_role_selectors)
        automatic = values.get('bearing_mode', 'manual') != 'manual' or values.get('hardware_mode', 'none') != 'none'
        if app.family in ('planetary', 'cycloidal') and custom and automatic:
            box.append(label('This connection requires manual dimensions: automatic supports are defined for the default arrangement.', 'error'))
            manual = Gtk.Button(label='Use manual dimensions for this arrangement')
            manual.connect('clicked', lambda _: commit({'bearing_mode': 'manual', 'hardware_mode': 'none'}))
            box.append(manual)
    else:
        pair(app, box, active, values, variant)
    if app.stage_ui.rows:
        readout(app, box)
    if app.family == 'harmonic':
        app.io_policy_note = label('')
        box.append(app.io_policy_note)
    box.set_tooltip_text('Interfaces follow the selected arrangement and are visible when Supports is enabled in the preview.')
    keys = tuple(app.io_role_selectors) or ('io_scheme',)
    defaults = {key: default(app.family) for key in keys}
    if any(app.option_values[key] != value for key, value in defaults.items()):
        reset = Gtk.Button(label='Reset arrangement', css_classes=['flat', 'drive-reset'])
        reset.get_child().set_wrap(True)
        reset.connect('clicked', lambda _: commit(defaults))
        box.append(reset)


def update_rack_travel(app, position):
    """Distances from the displayed pose to each physical end stop."""
    if app.family != 'rack' or not app.canvas.motion_valid:
        return
    low, high = app.canvas.design.analysis['rack']['travel_limits_mm']
    for _, widget in app.io_results:
        widget.set_text(f'−X   {max(0., position-low):.3f} mm\n+X   {max(0., high-position):.3f} mm')


def update(app, design):
    note = getattr(app, 'io_policy_note', None)
    if note is not None and design is not None:
        assessment = design.analysis.get('backdrivability', {})
        note.set_text(assessment.get('message', ''))
        note.set_visible(assessment.get('status') != 'not_evaluated')
    if design is None:
        for _, widget in app.io_results:
            widget.set_text('Result out of date · correct the parameters.')
        return
    if design.family == 'rack':
        update_rack_travel(app, app.canvas.motion_plan.matrix(1, app.canvas.motion_phase)[12])
        return
    if design.family == 'stage_chain':
        stage = design.analysis['kinematics']['stage_results'][app.stage_ui.active]
        for _, widget in app.io_results:
            widget.set_text(f"Input: {stage['input_rpm']:+.6g} rpm\nOutput: {stage['output_rpm']:+.6g} rpm")
        return
    if design.family == 'wolfrom':
        rates = design.analysis['kinematics']['rates_rpm']
        for _, widget in app.io_results:
            widget.set_text('Sun input: {sun:+.9g} rpm\nCommon carrier: {carrier:+.9g} rpm\nCompound spin: {planet:+.9g} rpm\nOutput ring: {output:+.9g} rpm\nFirst ring: 0 rpm · signs about +Z'.format(**rates))
        return
    if design.family == 'differential':
        q = design.analysis['kinematics']['rates_rpm']
        for _, widget in app.io_results:
            widget.set_text(f"Side output A / B: {q['side_a']:+.3g} / {q['side_b']:+.3g} rpm\nInternal spider spin: {q['spider_spin']:+.3g} rpm relative to carrier" if design.values.get('configuration')=='classic' else f"Carrier tilt: {q['carrier']:+.3g} rpm\nOutput spin relative to carrier: {q['output_spin']:+.3g} rpm")
        return
    if design.family == 'parallel' and design.values.get('variant') in PARALLEL_MULTISTAGE_VARIANTS:
        rates = design.analysis['kinematics']['shaft_rates_rpm']
        for _, widget in app.io_results:
            widget.set_text('\n'.join(f'Shaft {i+1}: {rpm:+.9g} rpm' for i, rpm in enumerate(rates)))
        return
    stages = design.analysis.get('kinematics', {}).get('stage_results', [])
    for stage, widget in app.io_results:
        if not 1 <= stage <= len(stages):
            continue
        q = stages[stage-1]
        ratio = q['signed_ratio']
        gain = abs(ratio)
        text = f'Reduces speed by a factor of {gain:.3g} times' if gain > 1 + 1e-09 else f'Increases speed by a factor of {1 / gain:.3g} times' if gain < 1 - 1e-09 else 'Same absolute speed'
        text += ' · ' + ('opposite direction' if ratio < 0 else 'same direction')
        widget.set_text(text + f"\nOutput: {q['rates_rpm'][q['output']]:+.2f} rpm")
