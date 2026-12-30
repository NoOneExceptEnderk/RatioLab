# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Compile source recipes into native SolidCraft curves and features.

Regeneration is driven by RatioLab, using the same Rust definition each time.
SolidCraft stores a native feature timeline and the source recipe. It has no
RatioLab gear feature that automatically reacts to tooth-count/pressure edits.
The initial native adapter qualifies straight extrusions only. Unsupported
sweeps fail before any CAD mutation; they never become faceted STEP imports.
"""
import json
import re
from math import cos, sin
from uuid import uuid4

from cad_contract import validate,evaluate_component

METADATA_KEY='local.ratiolab.mathematical_recipe'
PARAMETRIC_METADATA_KEY = 'local.ratiolab.parametric_source'


def _mm(value):return repr(float(value))+' mm'


def _live_input(value, unit):
    """Keep the recipe's decimal and arithmetic sources in user dimensions."""
    if isinstance(value, dict):
        if 'exact' in value:
            return _live_input(value['exact'], unit)
        if 'choose' in value:
            operation, *operands = value['choose']
            arguments = ', '.join(_live_input(operand, '') for operand in operands)
            expression = f'{operation}({arguments})'
        else:
            operation, *operands = value['expression']
            if operation == 'neg':
                expression = f'-({_live_input(operands[0], "")})'
            else:
                symbol = {'add': '+', 'sub': '-', 'mul': '*', 'div': '/', 'pow': '^'}[operation]
                left, right = (_live_input(operand, '') for operand in operands)
                expression = f'({left}) {symbol} ({right})'
        return f'({expression}) {unit}' if unit else expression
    return f'{value} {unit}' if unit else str(value)


def _next_part_number(prefix, taken):
    pattern = re.compile(re.escape(prefix) + r'[a-z]+(\d+)', re.IGNORECASE)
    used = [int(match[1]) for name in taken if (match := pattern.fullmatch(name))]
    return max(used, default=0) + 1


def _live_cylindrical(add, component, source, prefix, number, name, tolerance):
    """Translate the normal-rack and involute formulas in profiles.rs.

    The tangential rack/flank join has a closed form. The undercut branch in
    RatioLab finds a second intersection iteratively and needs its own adapter.
    """
    parameters = component['parameters']
    def parameter(label, expression, unit='', *, input_key=None):
        cad_name = f'{prefix}{label}{number}'
        editable = input_key is not None
        if editable:
            expression = _live_input(parameters[input_key], unit)
        add('parameters.add', name=cad_name, expression=expression, unit=unit,
            favorite=editable, comment=f"{component['name']} · {label}")
        return cad_name

    module = parameter('Module', None, 'mm', input_key='m')
    teeth = parameter('Teeth', None, input_key='z')
    width = parameter('FaceWidth', None, 'mm', input_key='width')
    pressure = parameter('PressureAngle', None, 'deg', input_key='pressure')
    backlash = parameter('Backlash', None, 'mm', input_key='backlash')
    shift = parameter('ProfileShift', None, input_key='shift')
    addendum = parameter('Addendum', None, input_key='ha')
    dedendum = parameter('Dedendum', None, input_key='hf')
    topping = parameter('Topping', None, 'mm', input_key='topping_mm')

    helical = prefix == 'Helical'
    if helical:
        helix = parameter('HelixAngle', None, 'deg', input_key='helix')
        cos_helix = parameter('CosHelix', f'cos({helix})')
        transverse = parameter('TransversePressureAngle', f'atan(tan({pressure}) / {cos_helix})', 'deg')
    else:
        cos_helix = '1'
        transverse = pressure
    pitch = parameter('PitchRadius', f'{module} * {teeth} / (2 * {cos_helix})', 'mm')
    base = parameter('BaseRadius', f'{pitch} * cos({transverse})', 'mm')
    land = parameter('RackTipLand',
                     f'pi * {module} / 4 + {backlash} * {cos_helix} / 4'
                     f' - {dedendum} * {module} * tan({pressure})', 'mm')
    radius = parameter('RackTipRadius',
                       f'min(0.3 * {module}, ({land} - 0.025 * {module}) * cos({pressure}) / (1 - sin({pressure})))', 'mm')
    rack_u = parameter('RackCentreU', f'{land} - {radius} * (1 - sin({pressure})) / cos({pressure})', 'mm')
    rack_v = parameter('RackCentreV', f'({shift} - {dedendum}) * {module} + {radius}', 'mm')
    root = parameter('RootRadius', f'{pitch} - {module} * ({dedendum} - {shift})', 'mm')
    tip = parameter('TipRadius', f'{pitch} + {module} * ({addendum} + {shift}) - {topping}', 'mm')
    flank_phase = parameter(
        'FlankPhase', f'pi / (2 * {teeth}) + 2 * {shift} * tan({pressure}) / {teeth}'
        f' - {backlash} / (4 * {pitch}) + tan({transverse}) - {transverse} / (1 rad)')
    # The tangent branch reaches the rack flank at t = -pressure. A negative
    # roll at the join requires the distinct undercut intersection instead.
    join_height = parameter('RackJoinHeight', f'{rack_v} - {radius} * sin({pressure})', 'mm')
    flank_start = parameter('FlankStartRoll',
                            f'sqrt(({join_height} + {pitch} * sin({transverse})^2) / (1 mm)) * 0'
                            f' + sqrt((({pitch} + {join_height}) / {base})^2'
                            f' + ({join_height} / ({base} * tan({transverse})))^2 - 1)')
    flank_end = parameter('FlankEndRoll', f'sqrt(({tip} / {base})^2 - 1)')
    root_angle = parameter('RootAngle', f'pi / {teeth} - {rack_u} / ({cos_helix} * {pitch})')
    tip_angle = parameter('TipAngle', f'{flank_phase} - {flank_end} + atan({flank_end}) / (1 rad)')

    placement = component['placement']
    phase = placement['phase_rad']
    cx, cy = placement['center_mm']
    sketch_plane = {'origin': [cx, cy, placement['z_mm']],
                    'x_dir': [cos(phase), sin(phase), 0], 'y_dir': [-sin(phase), cos(phase), 0]}
    sketch = f'{name}_Teeth'
    add('sketch.create', name=sketch, plane=sketch_plane)

    def equation(x, y, start, end):
        add('sketch.equation_curve', x=x, y=y, start=start, end=end, tolerance=tolerance)

    def polar(r, angle, start, end):
        equation(f'({r}) * cos(({angle}) rad)', f'({r}) * sin(({angle}) rad)', start, end)

    def corner(mirror):
        v = f'({rack_v} + {radius} * sin(t rad))'
        u = f'(({rack_u} + {radius} * cos(t rad)) / {cos_helix})'
        x = f'({v} * {cos_helix} * cos(t rad) / sin(t rad))'
        y = f'({pitch} + {v})'
        rotation = f'(-pi / 2 + pi / {teeth} - ({u} - {x}) / {pitch}) rad'
        sign = '-' if mirror else ''
        equation(f'{x} * cos({rotation}) - {y} * sin({rotation})',
                 f'{sign}({x} * sin({rotation}) + {y} * cos({rotation}))', '-pi / 2', f'-{pressure}')

    flank_radius = f'{base} * sqrt(1 + t^2)'
    flank_angle = f'{flank_phase} - t + atan(t) / (1 rad)'
    corner(False)
    polar(flank_radius, flank_angle, flank_start, flank_end)
    polar(tip, 't', f'-{tip_angle}', tip_angle)
    polar(flank_radius, f'-({flank_angle})', flank_start, flank_end)
    corner(True)
    polar(root, 't', root_angle, f'2 * pi / {teeth} - {root_angle}')
    # Curve IDs are local to this fresh sketch. Only the six seed splines exist.
    add('sketch.pattern.circular', entities=[f's{i}' for i in range(1, 7)], center='origin', count=teeth)
    add('sketch.finish')
    body = f'{name}_Body'
    if helical:
        path = f'{name}_Axis'
        add('sketch.create', name=path, plane={
            'origin': sketch_plane['origin'], 'x_dir': [0, 0, 1], 'y_dir': [0, 1, 0]})
        add('sketch.line', points=[[0, 0], [width, 0]], connect=False)
        add('sketch.finish')
        add('solid.sweep', sketch=sketch, profiles='all', path_sketch=path, path=['l1'],
            orientation='parallel', twist=f'({width} * tan({helix}) / {pitch}) rad',
            operation='new', name=f'{name}_Sweep', body_name=body)
    else:
        add('solid.extrude', sketch=sketch, profiles='all', operation='new',
            distance=width, name=f'{name}_Extrusion', body_name=body)

    if source['circular_radius_mm'] > 0:
        bore = parameter('BoreDiameter', None, 'mm', input_key='bore')
        bore_sketch = f'{name}_Bore'
        add('sketch.create', name=bore_sketch, plane=sketch_plane)
        add('sketch.circle.center', center='origin', diameter=bore)
        add('sketch.finish')
        add('solid.extrude', sketch=bore_sketch, distance=width, operation='cut',
            targets=[body], name=f'{name}_BoreCut')
    return body


def _live_round(add, component, prefix, number, name):
    parameters = component['parameters']
    for label, key in (('OuterRadius', 'radius_mm'), ('FaceWidth', 'width')):
        add('parameters.add', name=f'{prefix}{label}{number}', expression=_live_input(parameters[key], 'mm'),
            unit='mm', favorite=True, comment=component['name'])
    placement = component['placement']
    sketch = f'{name}_Section'
    add('sketch.create', name=sketch, plane={
        'origin': [*placement['center_mm'], placement['z_mm']], 'x_dir': [1, 0, 0], 'y_dir': [0, 1, 0]})
    add('sketch.circle.center', center='origin', radius=f'{prefix}OuterRadius{number}')
    if parameters['bore_radius_mm'] > 0:
        bore = f'{prefix}BoreRadius{number}'
        add('parameters.add', name=bore, expression=_live_input(parameters['bore_radius_mm'], 'mm'),
            unit='mm', favorite=True, comment=component['name'])
        add('sketch.circle.center', center='origin', radius=bore)
    add('sketch.finish')
    body = f'{name}_Body'
    add('solid.extrude', sketch=sketch, operation='new', distance=f'{prefix}FaceWidth{number}',
        name=f'{name}_Extrusion', body_name=body)
    return body


def compile_live(recipe, *, taken=()):
    """Compile the currently qualified SolidCraft equation-driven constructions."""
    recipe = validate(recipe)
    group = 'RatioLab_live_' + uuid4().hex[:12]
    commands = []
    bodies = []
    taken = list(taken)

    def add(command, **params):
        commands.append({'command': command, 'params': params})

    add('component.activate', component='root')
    add('component.create', name=group)
    add('component.metadata.set', component=group, values={PARAMETRIC_METADATA_KEY: {
        'source_at_import': recipe, 'regeneration': 'SolidCraft equation curves'}})
    for index, component in enumerate(recipe['components']):
        label = component['name']
        kind = component['kind']
        if kind == 'cylindrical_gear':
            source = evaluate_component(recipe, index)
            if source['internal'] or component['parameters'].get('rack_tip_radius_mm'):
                raise ValueError(f'{label}: native equation-driven reconstruction is not qualified for this gear.')
            if source['profile']['source_profile']['undercut_trimmed']:
                raise ValueError(f'{label}: native equation-driven reconstruction does not yet cover the undercut branch.')
            prefix = 'Helical' if recipe['family'] == 'helical' or source['sweep']['twist_rad'] else 'Spur'
        elif kind == 'circular_extrusion':
            prefix = 'Hub' if component['parameters']['bore_radius_mm'] > 0 else 'Shaft'
        else:
            raise ValueError(f'{label}: native equation-driven reconstruction is not qualified for this geometry.')
        number = _next_part_number(prefix, taken)
        taken.append(f'{prefix}Part{number}')
        name = f'{group}_{prefix}{number}'
        add('component.create', name=name, parent=group)
        add('component.activate', component=name)
        if kind == 'cylindrical_gear':
            body = _live_cylindrical(add, component, source, prefix, number, name, recipe['cad_tolerance_mm'])
        else:
            body = _live_round(add, component, prefix, number, name)
        bodies.append(body)
    add('component.activate', component='root')
    return {'group': group, 'commands': commands, 'bodies': bodies}


def compile(recipe,*,group=None):
    current=validate(recipe)
    group=group or 'RatioLab_math_'+uuid4().hex[:12]
    if not isinstance(group,str) or not re.fullmatch(r'RatioLab_math_[a-zA-Z0-9_]{1,64}',group):
        raise ValueError('Invalid mathematical CAD group name.')
    commands=[];bodies=[];coverage=[]
    def add(cmd,**params):
        commands.append(dict(command=cmd,params=params))
        if len(commands)>50_000:raise ValueError('Native CAD command budget exhausted.')
    add('component.activate',component='root');add('component.create',name=group)
    add('component.metadata.set',component=group,values={METADATA_KEY:dict(recipe=current,
        regeneration='RatioLab rebuilds source curves and replaces this group transactionally; native tooth-parameter auto-rebuild is unavailable.')})
    def point(p,center):return [_mm(float(p[i])+center[i]) for i in range(2)]
    for index,component in enumerate(current['components']):
        geometry=evaluate_component(current,index,native_uniform_cubic=True)
        name=group+'_'+str(index);body=name+'_body';bodies.append(body)
        placement=component['placement'];center=placement['center_mm'];z=placement['z_mm']
        width=geometry['sweep']['width_mm'] if component['kind']=='cylindrical_gear' else geometry.get('width_mm',component['parameters']['width'])
        if isinstance(width,(str,dict)):
            from rust_geometry import call
            width=call('numeric_compatibility',dict(value=width))
        width=float(width)
        add('component.create',name=name,parent=group)
        add('component.metadata.set',component=name,values={'local.ratiolab.source_component':dict(
            id=component['id'],placement=placement,port=component['port'],source_sha256=current['source_sha256'])})
        add('sketch.create',plane='XY',offset=_mm(z),name=name+'_profile')
        kind=component['kind']
        if kind=='cylindrical_gear':
            if geometry['sweep']['twist_rad']!=0:
                raise ValueError('SolidCraft native helical sweep accuracy is not qualified by this adapter; no mesh fallback.')
            curves=geometry['profile']['curves']
            points=sum(len(c['controls']) if 'controls' in c else 3 for c in curves)
            if points+2>20_000 or len(curves)>20_000:
                raise ValueError('SolidCraft sketch point/curve budget exhausted at the requested CAD tolerance; no coarser fallback.')
            for curve in curves:
                if curve['kind'] in ('cubic','uniform_cubic'):
                    add('sketch.spline.control_point',points=[point(p,center) for p in curve['controls']])
                elif curve['kind']=='circle_arc':
                    a,b=curve['endpoints']
                    add('sketch.arc.center_point',center=point(curve.get('center_mm',[0.,0.]),center),start=point(a,center),end=point(b,center))
                else:raise ValueError('Unsupported native CAD curve construction.')
            circular=geometry['circular_radius_mm']
            if circular:
                add('sketch.draw.dimensioned',command='sketch.circle.center',params=dict(center=point([0.,0.],center),radius=circular),dimensions=dict(radius=_mm(circular)))
            bound=geometry['sweep']['surface_interpolation_bound_mm']
        elif kind=='circular_extrusion':
            p=component['parameters']
            for radius in (p['radius_mm'],p['bore_radius_mm']):
                if radius:add('sketch.draw.dimensioned',command='sketch.circle.center',params=dict(center=point([0.,0.],center),radius=radius),dimensions=dict(radius=_mm(radius)))
            bound=0.
        elif kind=='rack':
            if geometry['lower']!=geometry['upper']:
                raise ValueError('SolidCraft native sheared rack accuracy is not qualified by this adapter; no mesh fallback.')
            add('sketch.line',points=[point(p,center) for p in geometry['lower']],closed=True,infer=False)
            bound=geometry['interpolation_bound_mm']
        else:raise ValueError('Unsupported native SolidCraft construction.')
        add('sketch.finish')
        add('solid.extrude',sketch=name+'_profile',distance=_mm(width),operation='new',name=name+'_extrusion',body_name=body)
        coverage.append(dict(component=component['id'],source_interpolation_bound_mm=bound,
            requested_cad_mm=current['cad_tolerance_mm'],native_operation='straight extrusion',
            reader_accuracy='requires independent CAD verification; excludes certified roundoff'))
    add('component.activate',component='root')
    if len(json.dumps(commands,allow_nan=False).encode())>16*1024*1024-4096:
        raise ValueError('Native mathematical CAD transfer exceeds the local protocol budget.')
    return dict(schema='ratiolab.solidcraft-reconstruction/1',group=group,source_sha256=current['source_sha256'],
                commands=commands,bodies=bodies,coverage=coverage)


def insert(client,recipe,*,replace=None):
    """Build and validate everything before replacing an explicitly owned group."""
    compiled=compile(recipe)
    return _insert_compiled(client, compiled, replace=replace)


def insert_live(client, recipe):
    existing = client.execute('parameters.list', filter='user')['parameters']
    compiled = compile_live(recipe, taken=[row['name'] for row in existing])
    return _insert_compiled(client, compiled)


def _insert_compiled(client, compiled, *, replace=None):
    before=client.call('document.inspect')
    if before.get('active_sketch'):raise ValueError('Finish the active CAD sketch before mathematical reconstruction.')
    if replace is not None:
        # Ownership is read from the existing CAD document, never inferred from
        # a similar display name. An unrelated component must not be deleted.
        components=client.execute('component.list')
        rows=components.get('components',components) if isinstance(components,dict) else components
        target=next((r for r in rows if r.get('name')==replace or str(r.get('id'))==str(replace)),None)
        if target is None:raise ValueError('Mathematical CAD group to replace was not found.')
        metadata=client.execute('component.metadata',component=replace)
        values=metadata.get('metadata',{})
        owned=values.get(METADATA_KEY)
        if not isinstance(owned,dict):raise ValueError('Refusing to replace a CAD group without RatioLab recipe ownership.')
        validate(owned.get('recipe'))
    registry=client.call('engine.commands');known={c['id'] for c in registry}
    needed={c['command'] for c in compiled['commands']}
    if replace is not None:needed.add('component.delete')
    if missing:=needed-known:raise ValueError('This SolidCraft version lacks '+', '.join(sorted(missing)))
    checkpoint=client.execute('edit.checkpoint')['checkpoint']
    try:
        result=client.execute_commands(compiled['commands'])
        if result.get('failed'):raise ValueError('Native CAD reconstruction failed: '+str(result['failed']))
        after=client.call('document.inspect');old={str(t.get('id')) for t in before.get('timeline',[])}
        errors=[t for t in after.get('timeline',[]) if str(t.get('id')) not in old and (t.get('error') or t.get('warning'))]
        if errors:raise ValueError('Native CAD timeline errors: '+str(errors)[:1800])
        measured=client.execute('inspect.measure',bodies=compiled['bodies'])
        rows=measured.get('bodies',[])
        if len(rows)!=len(compiled['bodies']) or any(not b.get('closed') or b.get('volume_mm3',0)<=0 for b in rows):
            raise ValueError('Native CAD reconstruction did not produce all closed positive-volume bodies.')
        if replace is not None:client.execute('component.delete',component=replace)
        client.execute('edit.restore_checkpoint',checkpoint=checkpoint,forget=True)
        return {**{key: value for key, value in compiled.items() if key not in ('commands', 'bodies')},
                'measurement': measured}
    except Exception as error:
        try:client.execute('edit.restore_checkpoint',checkpoint=checkpoint)
        except Exception as restore_error:
            from connection import ControlError
            raise ControlError(str(error)+'\nCAD restore not confirmed: '+str(restore_error)) from error
        raise
