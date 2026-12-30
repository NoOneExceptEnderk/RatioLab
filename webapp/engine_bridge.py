# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Browser RPC boundary for the shared Rust geometry and Python application adapters.

Only the active design is retained. The Rust analytic API retains extended precision; sampled coordinates are binary64.
Float32 little-endian arrays are a display transport only.
All part selections are zero-based; export source positions stay one-based.
"""
from array import array
from dataclasses import asdict, fields
from copy import deepcopy
from io import BytesIO
import json
from math import isfinite, sqrt
from pathlib import Path
import sys
import tempfile
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

import geometry
import motion
import catalog as bearings
import hardware_catalog as hardware
import kinematics
import parameter_help
import stage_chain
from tool_capabilities import search_restriction
import stage_placement
from precise_numbers import SOURCE_KEY, canonical, restore, valid_sources

API_VERSION = 1
PROJECT_FORMAT = 'solidcraft-riduttori/1'
MAX_INPUT_BYTES = 1048576
MAX_TRIANGLES = 1000000
MAX_EXPORT_BYTES = 134217728
LIMITATIONS = [
    'Units are millimetres. Exports use nominal assembly coordinates.',
    'Display buffers use float32; sampled source geometry uses binary64. Extended-precision analytic results have a separate precision record.',
    'Sampled geometry and ideal motion do not establish strength, service life or manufacturing readiness.',
    'SVG/DXF are local planar sections with placement metadata; twisted/deformed sections are not manufacturing developments.',
    'Strain-wave motion is prescribed deformation, not an elastic solution.',
]
# This controls the compact editor only; every canonical numeric field is exposed.
ADVANCED = {'pressure', 'backlash', 'face_addendum', 'profile_shift', 'addendum', 'dedendum',
            'clearance', 'assembly_clearance', 'output_clearance', 'profile_tolerance',
            'wave_clearance', 'wave_factor'}


class BridgeError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def json_text(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def help_diagram_context(family, key, values):
    """Finite structural choices used by the canonical schematic renderer.

    Numeric sizes/counts are deliberately schematic in the original drawings.
    Keep these flags and the development asset generator in sync when its
    renderer starts using another context value. No Cairo enters the worker.
    """
    variant = values.get('variant')
    double = geometry.is_double(family,variant)
    joined = values.get('double_style') == 'joined' or family == 'double' and variant == 'joined'
    za = family == 'worm' and values.get('variant', 'za') == 'za'
    left = family == 'worm' and values.get('worm_hand', 1) == -1
    return '/'.join((family, key, str(int(double)), str(int(joined)), str(int(za)), str(int(left))))


def help_for(family, key, values, *, placed=False):
    try:
        result = asdict(parameter_help.lookup(family, key, values, placed=placed))
        if not (placed and key == 'input_rpm'):
            result['diagram_context'] = help_diagram_context(family, key, values)
        return result
    except KeyError:
        return None


def option_definitions(family, variant=None, values=None):
    fields = {}

    def choices(key, values, default):
        fields[key] = dict(key=key, type='choice', choices=[dict(value=k, label=v) for k, v in values.items()], default=default)

    if family == 'planetary' and variant == 'mixed':
        # Mixed multistage exposes only its stage schema; no legacy option groups.
        choices('variant', geometry.VARIANTS[family], 'mixed')
        from mixed_train import options as mixed_options
        for key, (label, option_choices, default) in mixed_options().items():
            fields[key] = dict(key=key, label=label, type='choice',
                               choices=[dict(value=k, label=v) for k, v in option_choices.items()],
                               default=default)
        return fields
    choices('bearing_mode', bearings.MODES, 'manual')
    choices('bearing', {k: b.label for k, b in bearings.BEARINGS.items()}, '608' if family == 'cycloidal' else '626')
    choices('fit', bearings.FITS, 'nominal')
    choices('hardware_mode', hardware.MODES, 'none')
    choices('hardware_screw', {k: k for k in hardware.FASTENERS}, 'M3')
    choices('hardware_shim', hardware.SHIM_THICKNESSES, '.5')
    for key in ('retaining', 'keys', 'bolts', 'shims'):
        fields['hardware_'+key] = dict(key='hardware_'+key, type='boolean', default=not (family in ('parallel', 'internal') and key == 'bolts'))
    from shaft_connections import PORT_LABELS, PROFILES, ports, profile_key
    for port in ports(family):
        key = profile_key(port)
        choices(key, PROFILES, 'standard')
        fields[key].update(label=PORT_LABELS[port], shaft_connection_port=port)
    for key, default, low, high, step in [('seat_allowance', 0, -.08, .8, .01), ('shaft_allowance', 0, -.8, .08, .01), ('shoulder', 1, .5, 5, .1)]:
        fields[key] = dict(key=key, type='number', default=default, minimum=low, maximum=high, step=step)
    if family in geometry.VARIANTS:
        choices('variant', geometry.VARIANTS[family], next(iter(geometry.VARIANTS[family])))
    if geometry.is_double(family) or any(geometry.is_double(family, v) for v in geometry.VARIANTS.get(family, {})):
        choices('double_style', geometry.DOUBLE_STYLES, 'joined' if family in ('double','face') else 'separated')
    if kinematics.options(family):
        choices('io_scheme', kinematics.options(family), kinematics.default(family))
        if family == 'planetary':
            choices('io_scheme2', kinematics.options(family), kinematics.default(family))
    if family == 'harmonic':
        choices('harmonic_output', geometry.HARMONIC_OUTPUTS, 'flex')
    if family == 'cycloidal':
        from printed_shaft import DESIGNS
        choices('eccentric_design', DESIGNS, 'integral')
        choices('ring_roller_bearing', bearings.RING_ROLLER_CHOICES, 'none')
        fields['ring_roller_bearing']['label'] = 'Ring rollers'
    from bushings import fields as bushing_fields
    for key, label, bushing_choices in bushing_fields(family):
        choices(key, bushing_choices, 'none')
        fields[key].update(label=label, bushing_option=True)
    if family == 'differential':
        import differential_wrist as wrist
        for key, source in [('configuration', wrist.CONFIGURATIONS), ('output_interface', wrist.OUTPUT_INTERFACES), ('carrier_style', wrist.CARRIER_STYLES), ('ratio_mode', wrist.RATIO_MODES)]:
            choices(key, source, wrist.OPTION_DEFAULTS[key])
    from construction_presets import choices as construction_choices
    presets = construction_choices(family, variant, values)
    if presets:
        choices('construction_preset', presets, 'standard')
    return fields


def family_check(family):
    if not isinstance(family, str) or family not in geometry.FAMILIES:
        raise BridgeError('invalid_parameters', 'Unknown gear or reducer family.')
    return family


def transactional_model(family, parameters):
    variant = parameters.get('variant') if isinstance(parameters, dict) else None
    return (family == 'wolfrom' or family == 'planetary' and variant == 'mixed' or
            family == 'parallel' and isinstance(variant, str) and variant in geometry.PARALLEL_MULTISTAGE_VARIANTS)


def parameters_check(family, values):
    family_check(family)
    if not isinstance(values, dict) or not all(isinstance(key, str) for key in values):
        raise BridgeError('invalid_parameters', 'Parameters must be an object with string keys.')
    variant = values.get('variant')
    numeric = geometry.numeric_parameter_keys(family, variant)
    options = option_definitions(family, variant, values)
    for key, value in values.items():
        if key==SOURCE_KEY:
            if not valid_sources(value) or any(source not in values or source not in numeric
                                               and options.get(source, {}).get('type') != 'number'
                                               for source in value):
                raise BridgeError('invalid_parameters','Invalid precise numeric source map.')
            continue
        if key == 'construction_preset':
            from construction_presets import validate_preset
            validate_preset(family, variant, value, values)
            continue
        field = options.get(key)
        if key in numeric or field and field['type'] == 'number':
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not isfinite(value):
                raise BridgeError('invalid_parameters', key+': a finite numeric value is required.')
        elif field and field['type'] == 'boolean':
            if type(value) is not bool:
                raise BridgeError('invalid_parameters', key+': a boolean value is required.')
        elif field and field['type'] == 'choice':
            if type(value) is not str or value not in [choice['value'] for choice in field['choices']]:
                raise BridgeError('invalid_parameters', key+': unknown option.')
        else:
            raise BridgeError('invalid_parameters', 'Unknown parameter: '+key)
    return geometry.validate(family, dict(values))


def editor_metadata():
    from ratiolab_resources import root
    metadata_file = root()/'web-catalog.json'
    return json.loads(metadata_file.read_text(encoding='utf-8')) if metadata_file.is_file() else {}


def schema(family, parameters=None, *, placed=False, for_catalog=False):
    family_check(family)
    supplied = dict(parameters or {})
    # Schema does not generate geometry, but rejects invalid option names.
    variant = supplied.get('variant')
    if family=='face' and variant=='double_helical' and 'double_style' not in supplied:
        supplied['double_style']='joined' if supplied.get('gap',0)==0 else 'separated'
    specs = geometry.get_specs(family, variant, supplied.get('double_style'))
    defaults = geometry.editor_defaults(family, variant)
    specs = [(key, label, defaults[key] if key == 'input_rpm' else value, low, high, step)
             for key, label, value, low, high, step in specs]
    if family == 'planetary' and variant == 'mixed':
        # Mixed multistage schema: stage specs plus the mixed option set only.
        fields = []
        for key, label, default, low, high, step in specs:
            fields.append(dict(key=key, label=label, type='integer' if key in geometry.INTEGER else 'number',
                               default=default, minimum=low, maximum=high, step=step, advanced=False, inactive=False,
                               help=help_for(family, key, supplied)))
        options = option_definitions(family, 'mixed')
        for field in options.values():
            field['help'] = help_for(family, field['key'], supplied)
        return dict(family=family, fields=fields, options=list(options.values()),
                    defaults=defaults, bearing_supported=False, hardware_supported=False)
    if family == 'differential':
        from differential_wrist import labelled_specs, inactive_fields
        specs = labelled_specs(specs, supplied)
        inactive = inactive_fields(supplied)
    else:
        inactive = set()
    if family == 'cycloidal':
        from printed_shaft import DIRECT_FIELDS, direct_field_active
        inactive.update(key for key,*_ in DIRECT_FIELDS
                        if not direct_field_active(key,supplied.get('eccentric_design','integral')))
    from shaft_connections import field_active, field_port, fields as connection_fields, ports, profile_key, targets
    inactive.update(key for key, *_ in connection_fields(family) if not field_active(key, supplied))
    fields = []
    advanced = set(editor_metadata().get('advanced', ADVANCED))
    for key, label, default, low, high, step in specs:
        fields.append(dict(key=key, label=label, type='integer' if key in geometry.INTEGER else 'number', default=default,
                           minimum=low, maximum=high, step=step, advanced=key in advanced,
                           inactive=key in inactive, help=help_for(family, key, supplied, placed=placed)))
        from tooth_tips import group as tip_group
        tips = tip_group(family,supplied.get('variant'),key)
        if tips:
            fields[-1]['tooth_tip_group'] = tips[1]
            fields[-1]['tooth_tip_member'] = tips[0]
        if port := field_port(key):
            fields[-1]['shaft_connection_port'] = port
    options = option_definitions(family, supplied.get('variant'), supplied)
    if for_catalog and 'double_style' in options:
        options['double_style']['label'] = 'Double helix construction'
    if for_catalog and family in ('planetary', 'parallel'):
        options['variant'].update(label='Tooth type', choices=[
            dict(value=key, label=label) for key, label in geometry.catalog_variants(family).items()])
    if ports(family):
        available = targets(family, supplied)
        for port in ports(family):
            if port not in available:
                options[profile_key(port)]['shaft_connection_unavailable'] = True
    multistage = family == 'parallel' and supplied.get('variant') in geometry.PARALLEL_MULTISTAGE_VARIANTS
    if multistage:
        from parallel_multistage import count
        n = count(supplied)
        for choice in options['io_scheme']['choices']:
            choice['label'] = f'Shaft 1 → shaft {n+1}' if choice['value'] == 'forward' else f'Shaft {n+1} → shaft 1'
    from bushings import unavailable as bushing_unavailable
    for key, field in options.items():
        field.update(help=help_for(family, key, supplied, placed=placed))
        if field.get('bushing_option'):
            field['unavailable_reason'] = bushing_unavailable(key, supplied)
    presentation = {}
    if family == 'cycloidal':
        from printed_shaft import interface_presets
        presentation['eccentric_interface_presets']=interface_presets(supplied)
    if family == 'parallel' and not for_catalog:
        from parallel_multistage import selectors, SELECTOR_NOTICE
        presentation = dict(parallel_selectors=selectors(variant or 'spur'), parallel_selector_notice=SELECTOR_NOTICE)
        for control in presentation['parallel_selectors']:
            control['help'] = help_for(family, 'variant', supplied)
    if family=='face' and variant=='double_helical':
        style=supplied.get('double_style','joined' if supplied.get('gap',0)==0 else 'separated')
        defaults.update(double_style=style,gap=4 if style=='separated' else 0)
    return dict(family=family, fields=fields, options=list(options.values()), defaults=defaults, **presentation,
                bearing_supported=family in bearings.SUPPORTED and not multistage, hardware_supported=family in hardware.SUPPORTED and not multistage)


def stage_schema(row):
    form = schema(row['family'], row['values'], placed=True)
    if row['family'] == 'wolfrom':
        from wolfrom import dimensions
        derived = dimensions(row['values'])
        form['wolfrom'] = {key: derived[key] for key in ('fixed_ring_teeth', 'module2_mm')}
    return form


def catalog():
    metadata = editor_metadata()
    labels = metadata.get('catalog', {})
    return dict(api_version=API_VERSION, project_format=PROJECT_FORMAT,
                stage_chain_format=stage_chain.PROJECT_FORMAT, max_stages=stage_chain.MAX_STAGES, units='mm', index_base=0,
                families=[dict(key=family, label=labels.get(family, [label, ''])[0], description=labels.get(family, [label, ''])[1],
                               **{k: v for k, v in schema(family, for_catalog=True).items() if k != 'family'}) for family, label in geometry.FAMILIES.items()],
                bearings={key: value.data() for key, value in bearings.BEARINGS.items()},
                hardware=dict(fasteners=hardware.FASTENERS, keys=hardware.KEYS, shims=hardware.SHIMS,
                              shim_thicknesses=hardware.SHIM_THICKNESSES, verified=hardware.VERIFIED), limitations=LIMITATIONS)


def float_bytes(values):
    packed = array('f', values)
    if sys.byteorder != 'little':
        packed.byteswap()
    return packed.tobytes()


def archive(folder):
    stream = BytesIO()
    with ZipFile(stream, 'w', ZIP_DEFLATED, compresslevel=6) as output:
        total = 0
        for path in sorted(Path(folder).rglob('*')):
            if path.is_file():
                data = path.read_bytes()
                total += len(data)
                if total > MAX_EXPORT_BYTES:
                    raise BridgeError('resource_limit', 'Export exceeds the 128 MiB uncompressed limit.')
                from zipfile import ZipInfo
                info = ZipInfo(path.relative_to(folder).as_posix(), (1980, 1, 1, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                output.writestr(info, data)
    return stream.getvalue()


def number(value, name, low=None, high=None):
    if type(value) not in (int, float) or not isfinite(value) or (low is not None and value < low) or (high is not None and value > high):
        raise BridgeError('invalid_arguments', name+': a finite number in the supported range is required.')
    return value


def vector(value, name, size=3):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise BridgeError('invalid_arguments', name+': expected '+str(size)+' finite coordinates.')
    return tuple(number(x, name) for x in value)


def settings_check(cls, supplied, **defaults):
    """Reject mistyped settings before the canonical domain/range validation."""
    if not isinstance(supplied, dict) or set(supplied)-{f.name for f in fields(cls)}:
        raise BridgeError('invalid_arguments', 'Unknown analysis settings.')
    baseline = cls(**defaults)
    for key, value in supplied.items():
        default = getattr(baseline, key)
        if key == 'max_diameter' and default is None:
            if value is not None:
                number(value, key)
        elif type(default) is int:
            if type(value) is not int:
                raise BridgeError('invalid_arguments', key+': an integer is required.')
        elif type(default) is float:
            number(value, key)
        elif isinstance(default, tuple):
            vector(value, key, len(default))
        elif type(value) is not type(default):
            raise BridgeError('invalid_arguments', key+': invalid setting type.')
    result = cls(**dict(defaults, **supplied))
    result.validate()
    return result


def search_result_data(result):
    data = asdict(result)
    data.update(complete=result.complete, partial=not result.complete)
    if result.total > 2**53-1:
        # JSON numbers reach the browser as binary64. Preserve exact counts
        # for the summary when many unlocked dimensions exceed that range.
        data['exact_counts'] = dict(total=str(result.total), covered=str(result.covered), pruned=str(result.pruned))
        if result.exclusions.get('planet phasing'):
            data['exact_counts']['phase'] = str(result.exclusions['planet phasing'])
    for row, proposal in zip(data['proposals'], result.proposals):
        row['xyz'] = proposal.xyz
    return data


class Engine:
    def __init__(self):
        self.design = None
        self.plan = None
        self.design_id = 0
        self.buffers = []
        self.query = None
        self.proposal = None
        self.progress = lambda message, fraction: None

    def invalidate_queries(self):
        self.query = self.proposal = None

    def remember(self, method, data, text, proposal=None):
        # One completed query and at most one candidate assembly. No history of
        # meshes, queries or solver proposals survives the next analysis query.
        query_id = uuid4().hex
        self.proposal = proposal
        self.query = dict(design_id=self.design_id, query_id=query_id, method=method,
                          data=deepcopy(data), text=text)
        return deepcopy(self.query)

    def require(self, args):
        if self.design is None or type(args.get('design_id')) is not int or args['design_id'] != self.design_id:
            raise BridgeError('stale_design', 'This operation requires the active design_id.')
        return self.design

    def add_buffer(self, data):
        index = len(self.buffers)
        self.buffers.append(data)
        return index

    def project(self, args=None):
        from geometry_quality import project
        value = project(self.design)
        if args is not None and 'component_sheets' in args:
            from component_sheets import normalize
            metadata = normalize(args['component_sheets'])
            if metadata:
                value['component_sheets'] = metadata
            else:
                value.pop('component_sheets', None)
        return value

    def generate(self, family, parameters, quality=None, component_sheets=None):
        from component_sheets import normalize as normalize_sheets
        metadata = normalize_sheets(component_sheets)
        transactional = transactional_model(family, parameters)
        if not transactional:
            self.design = self.plan = None
            self.invalidate_queries()
            self.design_id += 1
        values = parameters_check(family, parameters)
        design = geometry.generate(family, values, quality=quality)
        design.component_sheets = metadata
        plan = motion.build_plan(design)
        if transactional:
            self.invalidate_queries()
            self.design_id += 1
        result = self.pack_design(design, plan)
        if metadata:result['component_sheets'] = deepcopy(metadata)
        self.design, self.plan = design, plan
        return result

    def accept_design(self, candidate, *, placement_phase=None):
        """Publish only after geometry, motion and browser buffers all succeed."""
        plan = motion.build_plan(candidate)
        frames = {}
        if placement_phase is not None:
            # Only placement may differ. Never apply offsets by index after
            # replacement, reordering, a rate edit or a topology change.
            def identity(design):
                return [(p.name, p.role) for p in design.parts]
            if (not motion.stage_roll_only(self.design, candidate)
                    or identity(candidate) != identity(self.design)
                    or plan.coordinate_rates != self.plan.coordinate_rates):
                raise BridgeError('geometry_changed', 'Only stage angles may change during placement.')
            frames['nominal_frame'] = self.frame(candidate, plan, 0)
            plan = motion.build_plan(candidate, previous=self.plan, phase=placement_phase)
            frames['display_frame'] = self.frame(candidate, plan, placement_phase)
        self.design_id += 1
        result = self.pack_design(candidate, plan)
        result.update(frames)
        if candidate.component_sheets:
            result['component_sheets'] = deepcopy(candidate.component_sheets)
        self.design, self.plan = candidate, plan
        self.invalidate_queries()
        return result

    def stage_generate(self, args):
        source = self.require(args) if any(k in args for k in ('design_id','stage_remap','phase')) else None
        candidate = stage_chain.generate(args.get('stages'), quality=args.get('quality'))
        phase = number(args['phase'], 'phase', -1e9, 1e9) if 'phase' in args else None
        return self.accept_stage_edit(candidate, args, source, placement_phase=phase)

    def accept_stage_edit(self, candidate, args, source, *, placement_phase=None):
        from component_sheets import normalize, remap_chain
        metadata = args.get('component_sheets', source.component_sheets if source is not None else None)
        if 'stage_remap' in args:
            metadata = remap_chain(source, candidate, args['stage_remap'], metadata)
        else:
            metadata = normalize(metadata)
        candidate.component_sheets = metadata
        return self.accept_design(candidate, placement_phase=placement_phase)

    @staticmethod
    def stage_edit(args):
        """Prepare a pure draft edit; no scene, document or lease is changed."""
        return stage_chain.edit(args.get('stages'), args.get('operation'),
                                index=args.get('index'), stage=args.get('stage'),
                                source=args.get('source'), target=args.get('target'),
                                keep_input=args.get('keep_input', True))

    def set_quality(self, args):
        from geometry_quality import with_quality, settings, summary
        source = self.require(args)
        candidate = with_quality(source, args.get('quality', {}))
        preview_changed = settings(source).get('preview_mm') != settings(candidate).get('preview_mm')
        self.design_id += 1
        result = self.pack_design(candidate, self.plan) if preview_changed else dict(
            design_id=self.design_id,quality=candidate.quality,representation=summary(candidate),buffers_retained=True)
        self.invalidate_queries()
        self.design = candidate
        return result

    def precision_bounds(self, args):
        """Read-only UI comparison; retain the active construction and lease."""
        from decimal import Decimal, ROUND_CEILING
        from geometry_quality import PRESETS, normalize, with_quality, deviation
        source = self.require(args)
        quality = normalize(args.get('quality', {}))
        rows = [(name, dict(preview_mm=value, export_mm=value), 'export') for name, value in PRESETS]
        rows += [('Part default', {}, 'export'), ('Preview', quality, 'preview'), ('Export', quality, 'export')]
        result = {}
        cache = {}
        def text(value):
            if value is None:return None
            number = Decimal.from_float(value)
            if number:number = number.quantize(Decimal(1).scaleb(number.adjusted()-3), rounding=ROUND_CEILING)
            def plain(number):
                value = format(number, 'f')
                return value.rstrip('0').rstrip('.') if '.' in value else value
            return '≤ '+plain(number)+' mm · '+plain(number*1000)+' µm'
        for name, requested, purpose in rows:
            key = (tuple(sorted(requested.items())), purpose)
            if key not in cache:
                try:cache[key] = deviation(with_quality(source, requested), purpose)
                except ValueError as error:cache[key] = dict(interpolation_mm=None, model_mm=None, error=str(error))
            record = cache[key]
            result[name] = dict(record, interpolation_text=text(record['interpolation_mm']), model_text=text(record['model_mm']))
        return dict(design_id=self.design_id, rows=result)

    def pack_design(self, design, plan):
        """Pack an independent assembly without replacing the active source."""
        from component_geometry import preview_explosion_layout
        from component_labels import component_title
        from bom import part_info
        from tooth_view import supported as has_tooth_view
        import stl_export
        from solid_geometry import PALETTE,profile_report,sampling_report
        from engineering import geometry_warnings
        from geometry_quality import summary
        from tool_capabilities import capabilities
        from phase_markers import for_part
        values = design.values
        if len(design.parts) > 256:
            raise BridgeError('resource_limit', 'The browser supports at most 256 components.')
        parts, boxes, triangles, purchases = [], [], 0, 0
        lower, upper = [float('inf')]*3, [-float('inf')]*3
        for index, part in enumerate(design.parts):
            from rust_surfaces import surface
            options=dict(triangle_limit=MAX_TRIANGLES-triangles,compensated_sum=sys.version_info>=(3,12))
            if index in plan.flex:
                (a, b, rp, length, diaphragm), _, _ = motion.flex_shape(design, index)
                options['wave']=dict(a=a,b=b,rp=rp,length=length,diaphragm=diaphragm,
                    metadata=part.profile_metadata.get('wave_mapping',{}))
            try:
                from geometry_quality import part as representation_part
                shown=representation_part(design,part,'preview')
                packed,positions,normals,materials=surface(shown).web_mesh(**options)
            except ValueError as error:
                if 'triangle limit' in str(error):raise BridgeError('resource_limit',str(error)) from error
                if str(error).startswith(('Degenerate triangle','Component has no mesh')):
                    raise BridgeError('invalid_geometry',str(error)+': '+part.name) from error
                raise
            triangles+=packed['triangles'];lo,hi=packed['bounds']
            boxes.append((lo, hi))
            mesh=dict(positions=self.add_buffer(positions),normals=self.add_buffer(normals),vertex_count=len(positions)//12)
            if materials:mesh['material']=self.add_buffer(materials)
            for axis in range(3):
                lower[axis] = min(lower[axis], lo[axis]); upper[axis] = max(upper[axis], hi[axis])
            info = part_info(part)
            marker = for_part(part)
            purchases += info['category'] == 'PURCHASE'
            parts.append(dict(index=index, source_index=index+1, name=part.name, role=part.role,
                              title=component_title(part), bom_code=info['code'], tooth_view=has_tooth_view(part),
                              color=part.color if part.color != (.35, .72, .9) else PALETTE[index % len(PALETTE)],
                              bounds_mm=dict(minimum=lo, maximum=hi), mesh=mesh, port=part.port,
                              phase_markers=marker.preview(part) if marker is not None else None,
                              preview_cap_corners=packed.get('preview_cap_corners', ()),
                              center=part.center, frame=part.frame, axis_x=part.axis_x,
                              profile_geometry=profile_report(shown), manufacturing=part.manufacturing,
                              preview_sampling=sampling_report(shown)))
        offsets, explosion_minimum, explosion_gradual_views = preview_explosion_layout(design, boxes)
        for part, offset in zip(parts, offsets):
            part['explosion_offset_mm'] = offset
        return dict(design_id=self.design_id, family=design.family, values=design.values, metrics=design.metrics,
                    **({'stages': deepcopy(design.stages),
                        'stage_angles': [canonical(row['angle']) for row in design.stages],
                        'stage_schemas': [stage_schema(row) for row in design.analysis['stage_parameters']]}
                       if design.stages is not None else {}),
                    notes=design.notes, warnings=geometry_warnings(design), requirements=design.requirements, purchase_count=purchases,
                    analysis=design.analysis, quality=design.quality, representation=summary(design), parts=parts, triangle_count=triangles,
                    tool_capabilities=capabilities(design),
                    bounds_mm=dict(minimum=lower, maximum=upper), explosion_minimum=explosion_minimum,
                    explosion_gradual_views=explosion_gradual_views,
                    motion=self.motion_metadata(design, plan), limitations=LIMITATIONS)

    def motion_metadata(self, design=None, plan=None):
        design, plan = design or self.design, plan or self.plan
        result = dict(supported=plan.supported, message=plan.message, reference_rpm=plan.reference_rpm,
                      phase_limits=plan.phase_limits,
                      phase_units='radians', phase_radians_per_second=plan.reference_rpm*2*__import__('math').pi/60,
                      matrix_layout='column-major', rates=plan.rates,
                      angular_rates=plan.angular_rates, angular_offsets=plan.angular_offsets,
                      coordinates=[dict(index=k[0], coordinate=k[1], rate=v, offset=plan.coordinate_offsets[k]) for k, v in plan.coordinate_rates.items()],
                      deforming_indices=list(plan.flex), warping_indices=list(plan.warps))
        if plan.flex and design.stages is None:
            from wave_geometry import arc_coefficients
            a, b = design.analysis['pitch_ellipse_semiaxes_mm']
            rp = design.values['module']*design.values['teeth']/2
            result['wave_arc_coefficients'] = arc_coefficients(a, b, rp)
        return result

    def pose(self, args):
        design = self.require(args)
        phases = args.get('phases', [0])
        if not isinstance(phases, list) or not 1 <= len(phases) <= 64 or any(type(p) not in (int, float) or not isfinite(p) or abs(p)>1e9 for p in phases):
            raise BridgeError('invalid_arguments', 'Supply 1 to 64 finite phases in radians (magnitude at most 1e9).')
        return dict(design_id=self.design_id, frames=[self.frame(design, self.plan, phase) for phase in phases])

    @staticmethod
    def frame(design, plan, phase):
        return dict(phase=phase, parts=[dict(index=i, matrix=plan.matrix(i, phase),
                    deformation=plan.deformation(i, phase), warp=plan.warp(i, phase)) for i in range(len(design.parts))])

    def documents(self, args):
        design = self.require(args)
        self.proposal = None
        if args.get('indices') is not None:
            indices = args['indices']
            if not isinstance(indices, list):
                raise BridgeError('invalid_arguments', 'indices must be an explicit component list.')
            from selected_export import subset
            design = subset(design, indices, self.design_id)
        import bom
        from engineering import report_text
        bill = bom.build(design)
        prefix = 'SELECTED COMPONENTS ONLY. Calculations below describe the SOURCE configuration.\n\n' if hasattr(design, 'export_scope') else ''
        report = prefix+report_text(design)
        return self.remember('documents', dict(bom=bill, bom_text=bom.as_text(bill), analysis=design.analysis,
                            report_text=report, scope=getattr(design, 'export_scope', None)), bom.as_text(bill)+'\n'+report)

    def bom_view(self, args):
        from bom import presentation
        return dict(design_id=self.design_id, **presentation(self.require(args)))

    def metrology(self, args):
        design = self.require(args)
        import gear_measurement as measurement
        index = args.get('source_index')
        gauge_type = args.get('gauge_type', 'ball')
        if gauge_type not in ('ball', 'roller'):
            raise BridgeError('invalid_arguments', 'Gauge type must be ball or roller.')
        diameter = args.get('gauge_diameter')
        if diameter is not None:
            number(diameter, 'gauge_diameter', 1e-300)
        self.proposal = None
        # The canonical query owns family/profile validation and unsupported text.
        query = measurement.measurement_query(design, index, diameter if diameter is not None else 1., gauge_type, self.design_id)
        if diameter is None:
            default = measurement.default_gauge(query['geometry'])
            if 'gauge_diameter_mm' in default:
                query = measurement.measurement_query(design, index, default['gauge_diameter_mm'], gauge_type, self.design_id)
                if 'diameter_selection_basis' in default:
                    query['result']['diameter_selection_basis'] = default['diameter_selection_basis']
            else:
                query['result'] = default
        return self.remember('metrology', query, measurement.measurement_query_text(query))

    def search_schema(self, args):
        design = self.require(args)
        import combination_search as search
        supported = design.family in search.FAMILIES and not search_restriction(
            design.family, design.values.get('variant'), design.stages is not None)
        from search_assembly import available_variants, compatible_variants, fixed_assembly, panel_fields, panel_options
        axes, choices, eligible = [], [], ()
        values = design.values
        assembly_error = None
        if supported:
            variants = args.get('variants', [values['variant']])
            draft = args.get('draft', {})
            advanced = args.get('advanced', False)
            available = available_variants(design.family, values['variant'])
            if (not isinstance(variants, list) or len(variants) > len(available)
                    or any(not isinstance(v, str) or v not in available for v in variants)
                    or not isinstance(draft, dict) or type(advanced) is not bool
                    or any(type(v) not in (str, bool) for v in draft.values()) or advanced and len(variants) != 1):
                raise BridgeError('invalid_arguments', 'Choose a supported construction.')
            choices = panel_fields(design.family, values, variants, draft, advanced=advanced)
            eligible = compatible_variants(design.family, values, variants, panel_options(choices))
            if advanced:
                try:
                    values = fixed_assembly(design.family, values, variants[0], panel_options(choices))
                except ValueError as error:
                    assembly_error = str(error)
        for spec in search.variables(design.family, values) if supported else ():
            key, label, default, low, high, step = spec
            current = values.get(key, default)
            axes.append(dict(key=key, label=label, default=default, minimum=low, maximum=high, step=step,
                             integer=key in geometry.INTEGER, current=current,
                             initial_range=search.suggested_range(spec, current), size_parameter=key in search.SIZE_KEYS,
                             vary=key in search.COUNT_KEYS.get(design.family, ()) and key != 'planets'))
        return dict(design_id=self.design_id, supported=supported,
                    variables=axes, settings=asdict(search.Settings()), max_results=100,
                    construction_fields=choices, eligible_variants=eligible, assembly_error=assembly_error,
                    construction_changed=values != design.values,
                    quick=self.quick_search_schema(design) if supported else None)

    @staticmethod
    def quick_search_schema(design):
        import quick_combination_search as quick
        from shaft_connections import PORT_LABELS, PROFILES, profile_key, targets
        family, base = design.family, design.values
        variants = []
        for variant, label in quick.available_variants(family, base['variant']).items():
            values = dict(base, variant=variant)
            ports = targets(family, values)
            variants.append(dict(value=variant, label=label, stages=quick.stage_count(family, variant),
                teeth=quick.variant_teeth(family, variant), bearings=list(quick.bearing_modes(family, values)),
                ports={profile_key(port): None if port in ports else quick.fixed_connection(family, values, port)
                       for port in ('input', 'output')}))
        return dict(radial=family in quick.RADIAL, variants=variants, teeth=quick.TEETH,
                    modes=bearings.MODES, bearings={key: b.label for key, b in bearings.BEARINGS.items()},
                    profiles=PROFILES, port_labels={profile_key(port): PORT_LABELS[port] for port in ('input', 'output')},
                    fixed_bearing='NSK 6804' if base.get('eccentric_design') == 'fdm_bolted' else None)

    def search_quick(self, args):
        design = self.require(args)
        import combination_search as search
        import quick_combination_search as quick
        if reason := search_restriction(design.family, design.values.get('variant'), design.stages is not None):
            raise BridgeError('unsupported_family', reason)
        if design.family not in search.FAMILIES:
            raise BridgeError('invalid_arguments', 'Choose a supported reducer with a single input/output ratio.')
        target_text = args.get('ratio')
        if not isinstance(target_text, str) or len(target_text) > 64:
            raise BridgeError('invalid_arguments', 'Enter a positive ratio magnitude, for example 5:1.')
        target, direction = quick.parse_ratio(target_text)
        meta = self.quick_search_schema(design)
        variants = args.get('variants')
        available = {item['value']: item for item in meta['variants']}
        if (not isinstance(variants, list) or not variants or len(variants) > len(available)
                or any(not isinstance(v, str) or v not in available for v in variants)):
            raise BridgeError('invalid_arguments', 'Choose a supported construction.')
        variants = tuple(dict.fromkeys(variants))
        options = args.get('construction', {})
        from search_assembly import panel_fields
        if not isinstance(options, dict) or any(type(v) is not str for v in options.values()):
            raise BridgeError('invalid_arguments', 'Invalid construction settings.')
        rows = panel_fields(design.family, design.values, variants, options, advanced=False)
        if any(not any(row['key'] == k and v in dict(row['choices']) for row in rows) for k, v in options.items()):
            raise BridgeError('invalid_arguments', 'Invalid construction settings.')
        limits = args.get('limits', {})
        expected = {'diameter'} if meta['radial'] else {'x', 'y'}
        if not isinstance(limits, dict) or limits.keys()-expected:
            raise BridgeError('invalid_arguments', 'Invalid assembly size limits.')
        limits = {key: number(value, key) for key, value in limits.items()}
        if any(value <= 0 for value in limits.values()):
            raise BridgeError('invalid_arguments', 'Enter a positive size in mm.')
        compact = args.get('vary_dimensions', True)
        if not isinstance(compact, bool):
            raise BridgeError('invalid_arguments', 'Invalid construction settings.')
        maximum = sys.float_info.max
        settings = search.Settings(target=target, direction=direction,
            max_xyz=(limits.get('x', maximum), limits.get('y', maximum), maximum),
            ranking='compact' if compact else 'ratio',
            max_candidates=80, max_seconds=15, max_results=12)
        result = quick.quick_search(design.family, deepcopy(design.values), variants, options,
            settings, limits.get('diameter'), progress=self.progress, quality=design.quality, auto_components=True)
        result.revision = self.design_id
        data = search_result_data(result)
        data['quick'] = True
        for row, proposal in zip(data['proposals'], result.proposals):
            row['size_text'] = quick.size_text(design.family, proposal)
            row['dimension_changes'] = quick.dimension_changes(design.family, proposal)
        return self.remember('search', data, result.text())

    def search(self, args):
        design = self.require(args)
        if reason := search_restriction(design.family, design.values.get('variant'), design.stages is not None):
            raise BridgeError('unsupported_family', reason)
        import combination_search as search
        settings = settings_check(search.Settings, args.get('settings', {}))
        if settings.max_results > 100:
            raise BridgeError('resource_limit', 'Browser search retains at most 100 results.')
        from search_assembly import fixed_assembly
        fixed = fixed_assembly(design.family, design.values, args.get('variant', design.values['variant']),
                               args.get('construction', {}))
        grids = args.get('grids')
        if not isinstance(grids, dict) or (not grids and fixed == design.values) or len(grids) > len(search.variables(design.family, fixed)):
            raise BridgeError('invalid_arguments', 'Supply explicit finite grids for unlocked variables.')
        axes = {}
        for key, grid in grids.items():
            if isinstance(grid, str):
                axes[key] = search.parse_grid(grid)
            elif isinstance(grid, list) and 1 <= len(grid) <= 1000:
                axes[key] = tuple(number(value, key) for value in grid)
            else:
                raise BridgeError('invalid_arguments', 'Each grid must be a string or 1 to 1000 finite numbers.')
        self.proposal = None
        result = search.search(design.family, deepcopy(design.values), axes, settings, progress=self.progress, quality=design.quality, fixed_base=fixed)
        result.revision = self.design_id
        return self.remember('search', search_result_data(result), result.text())

    def require_query(self, args, method=None):
        self.require(args)
        if not self.query or args.get('query_id') != self.query['query_id'] or self.query['design_id'] != self.design_id or (method and self.query['method'] != method):
            raise BridgeError('stale_query', 'This query is no longer current; run it again.')
        return self.query

    def search_apply(self, args, *, preview=False):
        query = self.require_query(args, 'search')
        import combination_search as search
        data = query['data']
        index = args.get('proposal_index')
        if type(index) is not int or not 0 <= index < len(data['proposals']):
            raise BridgeError('invalid_arguments', 'Select a current search proposal.')
        if self.design.values != data['base']:
            raise BridgeError('stale_query', 'The search baseline has changed.')
        row = data['proposals'][index]
        checked = geometry.generate(self.design.family, deepcopy(row['values']),quality=self.design.quality)
        settings = settings_check(search.Settings, data['settings'])
        lo, hi = search.nominal_bounds(checked)
        quick = data.get('quick', False)
        outside = search.exceeds_limit
        max_diameter = data.get('max_diameter', settings.max_diameter)
        if (checked.values != row['values']
                or not quick and search.locked_values(checked.values, data['axes']) != search.locked_values(data.get('fixed_base') or data['base'], data['axes'])
                or not quick and any(checked.values[k] not in grid for k, grid in data['axes'].items())
                or max_diameter is not None and outside(search.nominal_diameter(checked), max_diameter)
                or not search.matches(checked.analysis['signed_ratio'], settings)
                or checked.analysis['signed_ratio'] != row['ratio']
                or any(outside(b-a, limit) for a, b, limit in zip(lo, hi, settings.max_xyz))
                or tuple(lo) != tuple(row['minimum']) or tuple(hi) != tuple(row['maximum'])):
            raise BridgeError('invalid_proposal', 'Fresh candidate no longer matches the finite search proposal.')
        if settings.min_profile_contact > 0:
            contact = [m.get('profile_contact_total') for m in checked.analysis.get('meshes', [])]
            if not contact or any(v is None or v < settings.min_profile_contact for v in contact):
                raise BridgeError('invalid_proposal', 'Fresh candidate does not meet the usable contact ratio limit.')
        if preview:
            if not quick:
                raise BridgeError('invalid_arguments', 'Preview requires a quick search proposal.')
            return dict(candidate=self.pack_design(checked, motion.build_plan(checked)))
        if quick or data.get('fixed_base') is not None:
            return dict(design_id=self.design_id, query_id=query['query_id'],
                        values=deepcopy(checked.values), schema=schema(checked.family, checked.values))
        # Canonical values can contain hidden fields (joined helices retain
        # gap=0). Apply only freshly checked unlocked changes to the editor,
        # preserving locked raw entries and their original precision.
        changes = {key: deepcopy(checked.values[key]) for key in data['axes']
                   if checked.values[key] != data['base'][key]}
        return dict(design_id=self.design_id, query_id=query['query_id'],
                    values=deepcopy(checked.values), changes=changes)

    def interference(self, args):
        design = self.require(args)
        import interference
        settings = settings_check(interference.Settings, args.get('settings', {}))
        self.proposal = None
        result = interference.analyze(design, settings=settings, progress=self.progress, plan=self.plan)
        result.revision = self.design_id
        return self.remember('interference', asdict(result), result.text())

    def backlash(self, args):
        design = self.require(args)
        import backlash_solver
        from interference import Settings
        target = number(args.get('desired_backlash_mm'), 'desired_backlash_mm', 0)
        settings = settings_check(Settings, args.get('settings', {}), step_degrees=30., max_seconds=60.)
        # Release the old candidate before constructing a successor.
        self.proposal = self.query = None
        proposal = backlash_solver.solve(design, target, settings=settings, progress=self.progress)
        proposal.revision = self.design_id
        proposal_id = uuid4().hex
        result = self.remember('backlash', dict(proposal_id=proposal_id, **proposal.payload(), applicable=proposal.applicable), proposal.text(), proposal)
        if proposal.design is not None:
            from geometry_quality import with_quality
            proposal.design=with_quality(proposal.design,design.quality)
            result['candidate'] = self.pack_design(proposal.design, motion.build_plan(proposal.design))
            result['candidate']['proposal_id'] = proposal_id
            result['candidate']['is_candidate'] = True
        return result

    def proposal_apply(self, args):
        self.require(args)
        import backlash_solver
        if not self.query or self.query['method'] != 'backlash' or not self.proposal or args.get('proposal_id') != self.query['data']['proposal_id']:
            raise BridgeError('stale_proposal', 'No matching current backlash proposal.')
        if self.proposal.source_values != self.design.values or self.proposal.revision != self.design_id:
            raise BridgeError('stale_proposal', 'The proposal source has changed.')
        checked = backlash_solver.revalidate(self.proposal)
        return dict(design_id=self.design_id, proposal_id=args['proposal_id'], center_extra=checked.values['center_extra'])

    def query_export(self, args):
        query = self.require_query(args)
        kind = args.get('format')
        if kind not in ('txt', 'json'):
            raise BridgeError('invalid_arguments', 'Query export format must be txt or json.')
        data = (query['text'] if kind == 'txt' else json_text(query)+'\n').encode('utf-8')
        return dict(design_id=self.design_id, query_id=query['query_id'], name='ratiolab-'+query['method']+'.'+kind,
                    mime='text/plain;charset=utf-8' if kind == 'txt' else 'application/json', bytes=len(data), buffer=self.add_buffer(data))

    def rates(self, args):
        design = self.require(args)
        phase = number(args.get('phase'), 'phase', -1e9, 1e9)
        if ('parameters' in args) == ('rpm_patch' in args):
            raise BridgeError('invalid_arguments', 'Supply either full parameters or an RPM patch.')
        if 'rpm_sources' in args and 'rpm_patch' not in args:
            raise BridgeError('invalid_arguments', 'RPM sources require an RPM patch.')
        if 'rpm_patch' in args:
            patch = args['rpm_patch']
            if not isinstance(patch, dict) or not patch or set(patch)-motion.SPEED_KEYS or set(patch)-set(design.values):
                raise BridgeError('invalid_arguments', 'The RPM patch may contain only current operating speed keys.')
            supplied = dict(design.values, **patch)
            patch_sources = args.get('rpm_sources', {})
            try:
                compatible_sources = valid_sources(patch_sources) and patch_sources.keys() <= patch.keys()
            except OverflowError:
                compatible_sources = False
            if not compatible_sources:
                raise BridgeError('invalid_arguments', 'RPM sources must refer only to patched speed keys.')
            sources = {key: value for key, value in supplied.pop(SOURCE_KEY, {}).items() if key not in patch}
            sources.update(patch_sources)
            if sources:
                supplied[SOURCE_KEY] = sources
        else:
            supplied = args['parameters']
            if not isinstance(supplied, dict) or set(supplied) != set(design.values):
                raise BridgeError('invalid_arguments', 'Supply all validated source parameters.')
        if design.stages is not None:
            if 'rpm_patch' not in args:
                raise BridgeError('invalid_arguments', 'Stage chains require an input RPM patch.')
            updated = stage_chain.with_input_rpm(design, restore(supplied)['input_rpm'])
        else:
            values = parameters_check(design.family, supplied)
            if not motion.same_geometry(design, design.family, values):
                raise BridgeError('geometry_changed', 'Only operating speed keys may change in a rates update.')
            updated = motion.update_operating_rates(design, values)
        plan = motion.build_plan(updated, previous=self.plan, phase=phase)
        # Everything above can fail without modifying active source or queries.
        self.design, self.plan = updated, plan
        self.design_id += 1
        self.invalidate_queries()
        from engineering import geometry_warnings
        return dict(design_id=self.design_id, family=updated.family, phase=phase, values=updated.values,
                    **({'stages': deepcopy(updated.stages)} if updated.stages is not None else {}),
                    analysis=updated.analysis, metrics=updated.metrics, notes=updated.notes, warnings=geometry_warnings(updated),
                    requirements=updated.requirements, motion=self.motion_metadata(),
                    ports=[dict(index=i, port=p.port) for i, p in enumerate(updated.parts)])

    def motion_reset(self, args):
        """Restore construction phase without changing source values or meshes."""
        design = self.require(args)
        plan = motion.build_plan(design)
        self.plan = plan
        self.design_id += 1
        self.invalidate_queries()
        return dict(design_id=self.design_id, phase=0., motion=self.motion_metadata())

    def pick(self, args):
        design = self.require(args)
        from component_geometry import pick_displayed
        from geometry_quality import part as preview_part
        from rust_surfaces import surface
        origin = vector(args.get('ray_origin'), 'ray_origin')
        direction = vector(args.get('ray_direction'), 'ray_direction')
        if sum(x*x for x in direction) < 1e-24:
            raise BridgeError('invalid_arguments', 'Ray direction must be nonzero.')
        indices = args.get('visible_indices')
        if not isinstance(indices, list) or len(indices) > len(design.parts) or len(set(indices)) != len(indices) or any(type(i) is not int or not 0 <= i < len(design.parts) for i in indices):
            raise BridgeError('invalid_arguments', 'Supply explicit visible source indices.')
        animated = args.get('animated', False)
        if type(animated) is not bool:
            raise BridgeError('invalid_arguments', 'animated must be a boolean.')
        if animated and (self.plan.flex or self.plan.warps):
            raise BridgeError('unsupported_pose', 'Animated nonrigid surface picking is unavailable; pause and use nominal geometry.')
        section = args.get('section_y')
        if section is not None:
            number(section, 'section_y')
        transforms, offsets = {}, {}
        for name, target, key, size in [('matrices', transforms, 'matrix', 16), ('explosion_offsets', offsets, 'offset', 3)]:
            rows = args.get(name, [])
            if not isinstance(rows, list) or len(rows) > len(design.parts):
                raise BridgeError('invalid_arguments', name+': expected per-part records.')
            for row in rows:
                if not isinstance(row, dict) or type(row.get('index')) is not int or row['index'] not in indices or row['index'] in target:
                    raise BridgeError('invalid_arguments', name+': duplicate or non-visible component.')
                target[row['index']] = vector(row.get(key), name, size)
        for m in transforms.values():
            axes = [m[k:k+3] for k in (0, 4, 8)]
            dot = lambda a, b: sum(x*y for x, y in zip(a, b))
            determinant = dot(axes[0], (axes[1][1]*axes[2][2]-axes[1][2]*axes[2][1], axes[1][2]*axes[2][0]-axes[1][0]*axes[2][2], axes[1][0]*axes[2][1]-axes[1][1]*axes[2][0]))
            if (any(abs(m[k]) > 1e-7 for k in (3, 7, 11)) or abs(m[15]-1) > 1e-7 or abs(determinant-1) > 1e-7
                    or any(abs(dot(a, b)-(1 if i == j else 0)) > 1e-7 for i, a in enumerate(axes) for j, b in enumerate(axes))):
                raise BridgeError('invalid_arguments', 'Picking matrices must be rigid column-major transforms.')
        if animated and set(transforms) != set(indices):
            raise BridgeError('invalid_arguments', 'Animated picking requires the actual current matrix of every visible part.')
        def displayed_surfaces():
            for index in indices:
                matrix = transforms.get(index, motion.IDENTITY)
                offset = offsets.get(index, (0, 0, 0))
                if any(offset):
                    # The viewer adds the explosion offset in world coordinates.
                    x, y, z = (value + shift for value, shift in zip(matrix[12:15], offset))
                    matrix = (*matrix[:12], x, y, z, matrix[15])
                snapshot = surface(preview_part(design, design.parts[index], 'preview'))
                yield index, snapshot, None if matrix == motion.IDENTITY else matrix

        # Use the same per-surface Rust raycast as the desktop. The bounded
        # surface cache can reuse snapshots prepared for the browser meshes.
        hit = pick_displayed(origin, direction, displayed_surfaces(), section, sys.float_info.max)
        return dict(design_id=self.design_id, hit=None if hit is None else dict(source_index=hit[0], point=hit[1], triangle=hit[2]),
                    basis='Discrete sampled surface facets in mm; no analytic CAD measurement.')

    def surface_distance(self, args):
        self.require(args)
        import component_geometry as component
        points = args.get('points')
        if not isinstance(points, list) or len(points) != 2:
            raise BridgeError('invalid_arguments', 'Supply exactly two world surface points.')
        a, b = (vector(p, 'point') for p in points)
        return dict(design_id=self.design_id, points=[a, b], distance_mm=component.distance(a, b),
                    basis='Euclidean distance between supplied sampled surface points, not minimum surface clearance.')

    def export(self, args):
        original = self.require(args)
        kind = args.get('kind', 'project')
        if kind not in ('project', 'stl', 'svg', 'dxf', 'profiles', 'step', 'bom', 'report', 'package'):
            raise BridgeError('invalid_arguments', 'Unknown export format.')
        from phase_markers import PhaseMarkError, step_options
        try:
            options = step_options(kind, args.get('phase_marks', 'none'))
        except PhaseMarkError as error:
            raise BridgeError('invalid_arguments', str(error)) from error
        indices = args.get('indices')
        if indices is not None:
            if not isinstance(indices, list):
                raise BridgeError('invalid_arguments', 'indices must be a list of zero-based component positions.')
            from selected_export import subset
            design = subset(original, indices, self.design_id)
        else:
            design = original
        config = self.project(args)
        files = []
        if kind == 'project':
            if indices is not None:
                raise BridgeError('invalid_arguments', 'A desktop project always describes the full source configuration. Use a selected geometry export.')
            data, filename, mime = (json_text(config)+'\n').encode('utf-8'), 'model.config.json', 'application/json'
        else:
            import bom
            import cad_export
            import profile_export
            import stl_export
            from engineering import report_text
            with tempfile.TemporaryDirectory(prefix='ratiolab-web-') as temporary:
                folder = Path(temporary)/'export'
                if kind == 'package':
                    preview = args.get('preview_png')
                    if not isinstance(preview, (bytes, bytearray, memoryview, list)) or len(preview)>16777216 or (isinstance(preview, list) and any(type(n) is not int or not 0 <= n <= 255 for n in preview)):
                        raise BridgeError('invalid_arguments', 'Complete packages require an encoded preview_png byte array (at most 16 MiB).')
                    import package_export
                    package_export.export(design, config, folder, bytes(preview))
                else:
                    folder.mkdir()
                    if kind == 'stl': stl_export.export(design, folder/'model')
                    if kind == 'step':
                        if design.stages is not None or design.family == 'bevel' and design.values['variant'] == 'herringbone':
                            options['max_step_bytes'] = MAX_EXPORT_BYTES-1024*1024
                        cad_export.write_files(design, folder, **options)
                    if kind in ('svg', 'dxf', 'profiles'): profile_export.write_files(design, folder)
                    if kind == 'bom': bom.export(design, folder/'model')
                    if kind == 'report':
                        (folder/'model.calculations.txt').write_text(('SELECTED COMPONENTS ONLY. Calculations below describe the SOURCE configuration.\n\n' if hasattr(design, 'export_scope') else '')+report_text(design), encoding='utf-8')
                        (folder/'model.calculations.json').write_text(json_text(design.analysis)+'\n', encoding='utf-8')
                    if kind in ('stl','step','svg','dxf','profiles'):
                        from geometry_quality import report
                        (folder/'geometry-quality.json').write_text(json_text(report(design,'export'))+'\n',encoding='utf-8')
                    if hasattr(design, 'export_scope'):
                        (folder/'selection.json').write_text(json_text(design.export_scope)+'\n', encoding='utf-8')
                    # Project parameters describe the source assembly, including for a subset.
                    (folder/'model.config.json').write_text(json_text(dict(config, selected_export=design.export_scope) if hasattr(design, 'export_scope') else config)+'\n', encoding='utf-8')
                files = sorted(str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_file())
                data = archive(folder)
            filename, mime = 'ratiolab-'+kind+'.zip', 'application/zip'
        return dict(design_id=self.design_id, name=filename, mime=mime, bytes=len(data), buffer=self.add_buffer(data),
                    scope=getattr(design, 'export_scope', None), files=files, component_count=len(design.parts))

    def field_correction(self, args):
        from field_correction import boundary
        family = family_check(args.get('family'))
        parameters = args.get('parameters', {})
        key, raw = args.get('key'), args.get('text')
        if not isinstance(parameters, dict) or not isinstance(raw, str) or len(raw) > 512:
            raise BridgeError('invalid_parameters', 'Select a numeric model field.')
        form = schema(family, parameters)
        field = next((f for f in (*form['fields'], *form['options']) if f['key'] == key
                      and f['type'] in ('number', 'integer') and not f.get('inactive')), None)
        if field is None:
            raise BridgeError('invalid_parameters', 'Select a numeric model field.')
        prior = args.get('previous')
        if type(prior) not in (int, float) or not isfinite(prior):
            prior = None
        value = boundary(family, parameters, key, raw, (field['minimum'], field['maximum']),
                         previous=prior, integer=field['type'] == 'integer', quality=args.get('quality'))
        return dict(value=value)

    def minimum_fields(self, args):
        from empty_field_search import Request, prepare
        family = family_check(args.get('family'))
        parameters = args.get('parameters', {})
        if not isinstance(parameters, dict):
            raise BridgeError('invalid_parameters', 'Parameters must be an object with string keys.')
        fields = {field['key']:field for field in schema(family, parameters)['fields']
                  if not field['inactive'] and field['key'] != 'input_rpm'}
        keys = args.get('keys')
        if not isinstance(keys, list) or not keys or any(
                not isinstance(key, str) or key not in fields or key not in parameters for key in keys):
            raise BridgeError('invalid_parameters', 'Select numeric model fields to search.')
        bounds = tuple((key, tuple(fields[key][name] for name in ('minimum','maximum','step')))
                       for key in dict.fromkeys(keys))
        return dict(values=prepare(Request(family, parameters, bounds, None, args.get('quality') or {}), lambda: True))

    def tooth_view(self, args):
        from rust_surfaces import surface
        from tooth_view import component_index, member_for_field, prepare_view, visible_context
        from view_navigation import paper_orientation
        design = self.require(args)
        if 'field' in args:
            try:
                if design.stages is None:
                    index = component_index(design, args['field'])
                else:
                    stage = args.get('stage')
                    if type(stage) is not int or not 0 <= stage < len(design.stages):
                        raise ValueError('Invalid zero-based stage position.')
                    row = design.analysis['stage_parameters'][stage]
                    role = member_for_field(row['family'], row['values'].get('variant'), args['field'])
                    if not role:
                        raise ValueError('This control does not edit tooth tips.')
                    name = f'S{stage+1}_{role.title()}' + ('_1' if role == 'planet' else '')
                    index = next(i for i in design.analysis['stage_chain']['stages'][stage]['part_indices']
                                 if design.parts[i].name == name)
            except StopIteration:
                raise ValueError('Tooth view requires one supported gear.') from None
        else:
            index = args.get('index')
        view = prepare_view(design, index)
        visible = args.get('visible_indices')
        if not isinstance(visible, list) or any(type(i) is not int or not 0 <= i < len(design.parts) for i in visible):
            raise ValueError('Invalid visible component list.')
        _, occluded = visible_context(design, index, view, set(visible) | {index})
        ghosts = []
        for part in view.ghosts or ():
            _, positions, normals, _ = surface(part).web_mesh(triangle_limit=MAX_TRIANGLES)
            ghosts.append(dict(color=part.color, mesh=dict(positions=self.add_buffer(positions),
                              normals=self.add_buffer(normals), vertex_count=len(positions)//12)))
        return dict(design_id=self.design_id, index=index, name=design.parts[index].name,
                    target=view.target, radius=view.radius, orientation=paper_orientation(view.direction, view.up),
                    occluded_indices=occluded, ghosts=ghosts)

    def component_sheet(self, args):
        import component_sheets as sheets
        design = self.require(args)
        index = args.get('index')
        if type(index) is not int or not 0 <= index < len(design.parts):
            raise ValueError('Select one current component.')
        metadata = args.get('metadata')
        if args.get('action') == 'draft':
            return dict(draft=sheets.draft(design,index,metadata), company_fields=sheets.COMPANY_FIELDS,
                        part_fields=sheets.PART_FIELDS, max_checks=sheets.MAX_CHECKS)
        if args.get('action') != 'apply':
            raise ValueError('Unknown component sheet action.')
        values = sheets.apply(design,index,metadata,args['company'],args['fields'],args['checks'])
        reply = dict(metadata=values)
        if args.get('pdf'):
            from datetime import datetime, timezone
            from sheet_content import document_plans, output_language
            revision = args.get('revision','')
            if type(revision) is int and values != sheets.normalize(metadata):
                revision += 1
            report = sheets.report(design,index,values,args.get('project',''),revision)
            report.update(language=output_language(args.get('language','en')),generated_at=datetime.now(timezone.utc).isoformat())
            reply.update(report=report,pages=document_plans(report))
        return reply

    def call(self, method, args):
        # Preserve the accepted source and query leases for transactional models.
        # A failed RPC never returns that source as a result for the new draft.
        target = args.get('family') if isinstance(args, dict) else None
        project = args.get('project') if isinstance(args, dict) else None
        if method == 'import_project' and isinstance(project, dict):
            target = project.get('family')
        parameters = project.get('parameters') if method == 'import_project' and isinstance(project, dict) else args.get('parameters') if isinstance(args, dict) else None
        retained_chain = self.design is not None and self.design.stages is not None
        retained_source = self.design is not None and transactional_model(self.design.family, self.design.values)
        chain_project = isinstance(project, dict) and project.get('format') == stage_chain.PROJECT_FORMAT
        remapped_generate = method == 'generate' and isinstance(args, dict) and 'stage_remap' in args
        transactional = remapped_generate or method in ('quality', 'stage_generate') or method in ('generate', 'import_project') and (
            transactional_model(target, parameters) or retained_chain
            or method == 'import_project' and (retained_source or chain_project))
        if not transactional:
            return self._call(method, args)
        retained = dict(self.__dict__, buffers=list(self.buffers))
        try:
            return self._call(method, args, transactional=True)
        except Exception:
            self.__dict__.update(retained)
            raise

    def _call(self, method, args, transactional=False):
        if method != 'precision_bounds':self.buffers.clear()
        if method in ('generate', 'import_project') and not transactional:
            self.design = self.plan = None
            self.invalidate_queries()
        if not isinstance(args, dict):
            raise BridgeError('invalid_arguments', 'RPC payload must be an object.')
        if method == 'catalog': return catalog()
        if method == 'schema': return schema(args.get('family'), args.get('parameters'), placed=args.get('placed', False))
        if method == 'minimum_fields': return self.minimum_fields(args)
        if method == 'field_correction': return self.field_correction(args)
        if method == 'tooth_view': return self.tooth_view(args)
        if method == 'component_sheet': return self.component_sheet(args)
        if method == 'validate': return dict(family=family_check(args.get('family')), values=parameters_check(args['family'], args.get('parameters', {})))
        if method == 'generate':
            family, parameters, quality = args.get('family'), args.get('parameters', {}), args.get('quality')
            if 'stage_remap' in args:
                source = self.require(args)
                candidate = geometry.generate(family, parameters_check(family, parameters), quality=quality)
                return self.accept_stage_edit(candidate, args, source)
            return self.generate(family, parameters, quality, args.get('component_sheets'))
        if method == 'stage_check':
            stage_chain.drafts(args.get('stages'))
            return dict(eligible=True)
        if method == 'stage_supports': return dict(supported=stage_chain.supports(args.get('family'), args.get('parameters', {})))
        if method == 'stage_preview':
            return stage_placement.preview(self.require(args), args.get('index'), args.get('angle'))
        if method == 'stage_edit': return self.stage_edit(args)
        if method == 'stage_generate': return self.stage_generate(args)
        if method == 'quality': return self.set_quality(args)
        if method == 'precision_bounds': return self.precision_bounds(args)
        if method == 'import_project':
            project = args.get('project')
            if isinstance(project, dict) and project.get('format') == stage_chain.PROJECT_FORMAT:
                from component_sheets import upgrade_chain_sheets
                design = stage_chain.from_project(project)
                design.component_sheets = upgrade_chain_sheets(design, design.component_sheets)
                # The worker returns JSON through JS Number. Carry large rolls
                # as exact decimal text for later edits, recovery and exports.
                for row in design.stages:
                    if isinstance(row['angle'], (int, float)) and abs(row['angle']) >= 2**53:
                        row['angle'] = str(row['angle'])
                return self.accept_design(design)
            if not isinstance(project, dict) or project.get('format') != PROJECT_FORMAT or 'selected_export' in project:
                raise BridgeError('invalid_project', 'Expected a complete solidcraft-riduttori/1 project.')
            family = family_check(project.get('family'))
            parameters = project.get('parameters')
            if not isinstance(parameters, dict) or not all(isinstance(key, str) for key in parameters):
                raise BridgeError('invalid_parameters', 'Parameters must be an object with string keys.')
            if family == 'bevel' and parameters.get('variant') == 'double_spiral':
                # Reject this saved construction before filtering old fields.
                geometry.get_specs(family, 'double_spiral')
            # Desktop project loading ignores retired and unknown settings. Keep
            # this compatibility at the import boundary; live RPCs stay strict.
            if family == 'wolfrom':
                unsupported = set(parameters) & {'profile_shift', 'module2', 'fixed_ring', 'one_rim'}
                if unsupported:
                    raise BridgeError('invalid_parameters', 'Unsupported Wolfrom parameter(s): '+', '.join(sorted(unsupported)))
            variant = parameters.get('variant')
            known = geometry.numeric_parameter_keys(family, variant) | option_definitions(family, variant, parameters).keys() | {SOURCE_KEY}
            # A saved explicit preset must be validated, never silently replaced.
            if 'construction_preset' in parameters:
                known.add('construction_preset')
            compatible = kinematics.migrate_saved_parameters(family, parameters)
            accepted = {key: value for key, value in compatible.items() if key in known}
            if SOURCE_KEY in accepted and valid_sources(accepted[SOURCE_KEY]):
                accepted[SOURCE_KEY] = {key: value for key, value in accepted[SOURCE_KEY].items() if key in known}
            result = self.generate(family, accepted, project.get('quality'), project.get('component_sheets'))
            if compatible.get('io_scheme') != parameters.get('io_scheme'):
                result['migrated_worm_drive'] = True
            result['ignored_parameters'] = sorted(parameters.keys() - known)
            return result
        if method == 'project':
            self.require(args)
            return dict(design_id=self.design_id, project=self.project(args))
        if method == 'pose': return self.pose(args)
        if method == 'export': return self.export(args)
        if method == 'search_preview': return self.search_apply(args, preview=True)
        if method in ('documents', 'bom_view', 'metrology', 'search_schema', 'search', 'search_quick', 'search_apply', 'interference',
                      'backlash', 'proposal_apply', 'query_export', 'rates', 'motion_reset', 'pick', 'surface_distance'):
            return getattr(self, method)(args)
        if method == 'clear':
            self.design = self.plan = None
            self.invalidate_queries()
            self.design_id += 1
            return dict(cleared=True)
        raise BridgeError('unknown_method', 'Unknown engine method: '+str(method))


_engine = Engine()


def set_progress(callback):
    """Optional native/JS callback(message, fraction); synchronous worker progress.

    A callback cannot process queued cancellation messages during Python work.
    Cancellation continues to terminate the entire worker and its source design.
    """
    _engine.progress = callback if callback is not None else lambda message, fraction: None


def dispatch(method, payload, preview=None):
    """Return JSON metadata; retrieve indexed binary blocks before the next call."""
    try:
        if not isinstance(payload, str) or len(payload.encode('utf-8')) > MAX_INPUT_BYTES:
            raise BridgeError('resource_limit', 'RPC JSON exceeds 1 MiB.')
        args = json.loads(payload)
        if method == 'import_project_json':
            method, args = 'import_project', {'project': args}
        if preview is not None:
            if method != 'export' or not isinstance(args, dict):
                raise BridgeError('invalid_arguments', 'Binary preview data is supported only for exports.')
            args['preview_png'] = preview
        result = _engine.call(method, args)
        return json_text(dict(ok=True, result=result, buffer_count=len(_engine.buffers)))
    except (ValueError, TypeError, KeyError, OverflowError, RuntimeError) as error:
        _engine.buffers.clear()
        from parameter_errors import record
        diagnostic = record(error)
        if diagnostic.get('limits'):
            from field_correction import reported_targets
            from geometry import INTEGER
            diagnostic['corrections'] = reported_targets(diagnostic['limits'], INTEGER)
        return json_text(dict(ok=False, error=diagnostic))


def buffer(index):
    return _engine.buffers[index]


def clear_buffers():
    _engine.buffers.clear()
