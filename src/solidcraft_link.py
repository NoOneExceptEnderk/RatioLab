# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Editable SolidCraft parameters backed by the RatioLab model generator."""
from hashlib import sha256
from dataclasses import replace
from math import hypot, isclose, isfinite
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

import cad_contract
import cad_export
import solidcraft_za
from app_paths import data_dir
from engineering import LOAD_FIELDS
from export_transaction import directory
from geometry import FAMILIES, generate, get_specs
from geometry_quality import representation
from precise_numbers import SOURCE_KEY
from solidcraft_recipe import _insert_compiled, _live_input, _next_part_number, compile_live
from solid_geometry import signature


METADATA_KEY = 'local.ratiolab.linked_parameters'
SCHEMA = 'ratiolab.solidcraft-linked-model/1'
PREFIX = {
    'spur': 'Spur', 'helical': 'Helical', 'double': 'DoubleHelical',
    'parallel': 'Parallel', 'internal': 'Internal', 'planetary': 'Planetary',
    'cycloidal': 'Cycloidal', 'harmonic': 'Harmonic', 'worm': 'Worm',
    'differential': 'Differential', 'wolfrom': 'Wolfrom', 'bevel': 'Bevel',
    'hypoid': 'Hypoid', 'rack': 'Rack', 'face': 'FaceGear',
}
PHYSICAL_NAMES = {
    'bore': 'BoreDiameter', 'width': 'FaceWidth', 'pressure': 'PressureAngle',
    'helix': 'HelixAngle', 'teeth': 'Teeth', 'pinion': 'PinionTeeth',
    'wheel': 'WheelTeeth', 'sun': 'SunTeeth', 'planet': 'PlanetTeeth',
    'planets': 'PlanetCount',
}
FAMILY_NAMES = {
    'cycloidal': {'width': 'DiscThickness', 'radius': 'RollerPitchRadius',
                 'pins': 'RingRollerCount', 'bore': 'EccentricSeatDiameter'},
    'harmonic': {'teeth': 'FlexsplineTeeth'},
    'worm': {'teeth': 'WheelTeeth', 'width': 'WheelFaceWidth',
             'diameter': 'PitchDiameter', 'length': 'Length', 'worm_hand': 'Hand'},
}
OPERATING_FIELDS = {key for key, *_ in LOAD_FIELDS} | {'input_b_rpm', 'output_difference_rpm'}
DECIMAL_LITERAL = re.compile(r'\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s*(mm|deg)?\s*', re.I)
LINK_ID = re.compile(r'[a-f0-9]{32}')
TRANSFER_FACE_BUDGET = 88000


def _fields(family, values):
    names = FAMILY_NAMES.get(family, {})
    variant = values.get('variant')
    specs = get_specs(family, variant, values.get('double_style'))
    result = {}
    for key, label, *_ in specs:
        if family == 'planetary' and variant == 'mixed' and key == 'stage_count':
            continue
        value = values.get(key)
        if key in OPERATING_FIELDS or isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        base = names.get(key) or PHYSICAL_NAMES.get(key) or ''.join(piece.capitalize() for piece in key.split('_'))
        unit = 'mm' if '[mm]' in label else 'deg' if '[°]' in label else ''
        result[key] = (base, unit, label)
    return result


def _bindings(design, existing):
    fields = _fields(design.family, design.values)
    prefix = PREFIX[design.family]
    number = _next_part_number(prefix, existing)
    occupied = {name.casefold() for name in existing}
    while any(f'{prefix}{base}{number}'.casefold() in occupied for base, _, _ in fields.values()):
        number += 1
    return {key: dict(name=f'{prefix}{base}{number}', unit=unit, comment=label)
            for key, (base, unit, label) in fields.items()}


def _rows(client):
    return {row['name']: row for row in client.execute('parameters.list', filter='user')['parameters']}


def _selected_values(record, rows):
    values = dict(record['parameters'])
    sources = dict(values.pop(SOURCE_KEY, {}))
    changes = {}
    for key, binding in record['bindings'].items():
        name, unit = binding['name'], binding['unit']
        row = rows.get(name, {})
        sample = [row.get('expression'), row.get('value')]
        if row.get('error') or not isinstance(sample[1], (int, float)) or not isfinite(sample[1]):
            raise ValueError(f'SolidCraft parameter {name} is missing or invalid.')
        if key == 'stage_count' and record['family'] == 'planetary' and values.get('variant') == 'mixed':
            if sample[1] != values[key]:
                raise ValueError('Create a new SolidCraft link to change the Mixed stage count.')
            continue
        if sample == record['baseline'].get(key):
            continue
        literal = DECIMAL_LITERAL.fullmatch(str(sample[0]))
        if literal and literal[2] == (unit or None):
            changes[key] = literal[1]
        else:
            changes[key] = sample[1]
        sources.pop(key, None)
    if sources:
        values[SOURCE_KEY] = sources
    values.update(changes)
    return values, changes


def _baseline(bindings, rows):
    return {key: [rows[binding['name']]['expression'], rows[binding['name']]['value']]
            for key, binding in bindings.items()}


def _path(link_id):
    return data_dir() / 'solidcraft-parametric' / link_id / 'model.step'


def _digest(path):
    digest = sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _retain_axial_sections(part, threshold):
    """Keep the original transverse profiles and trim redundant axial stations."""
    stations = part.stations
    if len(stations) < 3 or any(a['z'] >= b['z'] or len(a['outer']) != len(b['outer'])
                               or a['holes'] != b['holes'] for a, b in zip(stations, stations[1:])):
        return part, 0.

    def displacement(start, end):
        lower, upper = stations[start], stations[end]
        dz = upper['z'] - lower['z']
        limit = 0.
        for station in stations[start+1:end]:
            fraction = (station['z'] - lower['z']) / dz
            for a, b, point in zip(lower['outer'], upper['outer'], station['outer']):
                distance = hypot(a[0] + fraction * (b[0] - a[0]) - point[0],
                                 a[1] + fraction * (b[1] - a[1]) - point[1])
                if distance > threshold:
                    return distance
                limit = max(limit, distance)
        return limit

    keep = [0]
    max_deviation = candidate_deviation = 0.
    for end in range(2, len(stations)):
        error = displacement(keep[-1], end)
        if error > threshold:
            keep.append(end - 1)
            max_deviation = max(max_deviation, candidate_deviation)
            candidate_deviation = 0.
        else:
            candidate_deviation = error
    keep.append(len(stations)-1)
    return replace(part, stations=[stations[i] for i in keep]), max(max_deviation, candidate_deviation)


def _transfer_parts(design):
    parts = representation(design, 'export').parts
    axial_deviation = 0.
    sweep_tolerance = 0.
    for i, part in enumerate(parts):
        # An explicit mesh is already frozen; trimming its source stations
        # would not change the STEP body or reduce its face count.
        if part.mesh or signature(part)['faces'] <= TRANSFER_FACE_BUDGET:
            continue
        # Dense bodies can exhaust the stock portable B-rep reader's item
        # budget. Preserve the transverse profile and reduce axial sampling.
        if part.stations:
            allowance = min(.015, part.surface_tolerance_mm * .75) if design.family == 'worm' else .02
            for fraction in (.55, .7, .85, 1.):
                candidate, deviation = _retain_axial_sections(part, allowance * fraction)
                parts[i] = candidate
                if signature(candidate)['faces'] <= TRANSFER_FACE_BUDGET:
                    break
            axial_deviation = max(axial_deviation, deviation)
        elif part.twist or part.double:
            for tolerance in (.03, .04, .06, .08):
                if tolerance <= part.surface_tolerance_mm:
                    continue
                candidate = replace(part, surface_tolerance_mm=tolerance)
                parts[i] = candidate
                sweep_tolerance = max(sweep_tolerance, tolerance)
                if signature(candidate)['faces'] <= TRANSFER_FACE_BUDGET:
                    break
    return parts, dict(axial_station_deviation_mm=axial_deviation,
                       adjusted_sweep_tolerance_mm=sweep_tolerance)


def _assets(design, path, link_id):
    prefix = f'RL{link_id[:10]} '
    parts, sampling = _transfer_parts(design)
    info = cad_export.write(path, parts, name_prefix=prefix)
    expected = {f"{prefix}{row['index']:03d} {row['name']}": row['cad_volume_mm3'] for row in info}
    return expected, sampling


def _measure(client, expected):
    bodies = client.execute('inspect.measure', bodies=list(expected))['bodies']
    actual = {body['name']: body for body in bodies}
    if len(bodies) != len(expected) or actual.keys() != expected.keys() or any(
            not body.get('closed') or not isclose(body.get('volume_mm3', 0), expected[name],
                                                  rel_tol=2e-4, abs_tol=1e-5)
            for name, body in actual.items()):
        raise ValueError('SolidCraft did not reconstruct every closed body with the expected volume.')


def _measure_at_feature(client, measure, source_feature, current):
    marker = current['marker']
    if marker and current['timeline'][marker - 1]['id'] == source_feature:
        measure()
        return
    # Later CAD operations can legitimately remove material or consume a body.
    # Compare the transferred solids at their import feature, then replay that
    # machining at the user's original timeline position.
    client.execute('timeline.rollback', feature=source_feature)
    try:
        measure()
    finally:
        client.execute('timeline.rollback', position=marker)


def _measure_source(client, expected, source_feature, current):
    _measure_at_feature(client, lambda: _measure(client, expected), source_feature, current)


def _check_link_warnings(result):
    warnings = [warning for warning in result.get('warnings', [])
                if 'seam edges added to faces that wind around their surface' not in warning]
    if warnings:
        raise ValueError('\n'.join(warnings[:4]))


def _check_revision(client, revision):
    if client.execute('document.revision') != revision:
        raise ValueError('The SolidCraft document changed. Run the operation again.')


def _open_document(client):
    revision = client.execute('document.revision')
    current = client.call('document.inspect')
    if current.get('active_sketch'):
        raise ValueError('Finish the active sketch in SolidCraft before inserting the model.')
    return revision, current


def _parameter_record(design, bindings):
    return dict(family=design.family, parameters=design.values, quality=design.quality, bindings=bindings)


def _insert_za(client, design, bindings, revision):
    token = uuid4().hex[:10]
    compiled = solidcraft_za.compile(design, bindings, token)
    _check_revision(client, revision)
    checkpoint = client.execute('edit.checkpoint')['checkpoint']
    try:
        result = _insert_compiled(client, compiled)
        group = result['group']
        solidcraft_za.measure(client, design, compiled['bodies'])
        current = client.call('document.inspect')
        record = dict(_parameter_record(design, bindings), schema=solidcraft_za.SCHEMA, token=token,
                      loft_layout=solidcraft_za.LOFT_LAYOUT,
                      bodies=compiled['bodies'], baseline=_baseline(bindings, _rows(client)),
                      source_feature=current['timeline'][current['marker'] - 1]['id'])
        client.execute('component.metadata.set', component=group, values={METADATA_KEY: record})
        client.execute('edit.restore_checkpoint', checkpoint=checkpoint, forget=True)
    except Exception:
        _restore(client, revision, checkpoint)
        raise
    return {'group': group, 'mode': 'native_za'}


def insert(client, design):
    """Use native equations when qualified, or create a resizable CAD link."""
    result = _insert(client, design)
    client.frame_component(result['group'])
    return result


def _insert(client, design):
    if design.stages is not None:
        raise ValueError('Editable SolidCraft links do not support ordered stage chains. Use nominal STEP.')
    revision, _ = _open_document(client)
    rows = _rows(client)
    if solidcraft_za.supported(design):
        return _insert_za(client, design, _bindings(design, rows), revision)
    compiled = None
    try:
        recipe = cad_contract.create(design.family, design.values)
        if ([part.name for part in design.parts] == [part['name'] for part in recipe['components']]
                and not any(part.machining for part in design.parts)):
            compiled = compile_live(recipe, taken=rows)
    except ValueError:
        # The already accepted Design also contains variants and members outside
        # the native recipe contract. Always retain their generator and geometry.
        pass
    if compiled is not None:
        _check_revision(client, revision)
        return {**_insert_compiled(client, compiled), 'mode': 'native'}

    link_id = uuid4().hex
    path = _path(link_id)
    name = f'RatioLab {FAMILIES[design.family]} {link_id[:8]}'
    bindings = _bindings(design, rows)
    with directory(path.parent) as staging:
        expected, sampling = _assets(design, staging/path.name, link_id)
    record = dict(_parameter_record(design, bindings), schema=SCHEMA, link_id=link_id, asset_sha256=_digest(path),
                  **sampling)
    checkpoint = None
    try:
        _check_revision(client, revision)
        checkpoint = client.execute('edit.checkpoint')['checkpoint']
        client.execute('component.activate', component='root')
        imported = client.execute('file.insert_step', path=str(path), name=name, names='solid',
                                  up='z', flatten=True, link=True)
        _check_link_warnings(imported)
        _measure(client, expected)
        record['source_feature'] = imported['feature']
        sources = design.values.get(SOURCE_KEY, {})
        params = [{'command': 'parameters.add', 'params': dict(
            name=binding['name'], expression=_live_input(sources.get(key, design.values[key]), binding['unit']),
            unit=binding['unit'], comment=binding['comment'], favorite=True,
        )} for key, binding in bindings.items()]
        result = client.execute_commands(params)
        if result.get('failed'):
            raise ValueError(str(result['failed']))
        record['baseline'] = _baseline(bindings, _rows(client))
        client.execute('component.metadata.set', component=imported['component'], values={METADATA_KEY: record})
        client.execute('edit.restore_checkpoint', checkpoint=checkpoint, forget=True)
    except Exception:
        if checkpoint is not None:
            _restore(client, revision, checkpoint)
        shutil.rmtree(path.parent)
        raise
    return {'group': name, 'mode': 'linked', 'sampling_adjusted': any(sampling.values())}


def _restore(client, revision, checkpoint):
    if client.execute('document.revision')['document_id'] != revision['document_id']:
        raise ValueError('The active SolidCraft document changed. Reopen the original document to check the result.')
    client.execute('edit.restore_checkpoint', checkpoint=checkpoint)


def _target(client):
    links = client.execute('component.links')['links']
    candidates = {}
    for link in links:
        component = link['component']
        record = client.execute('component.metadata', component=component)['metadata'].get(METADATA_KEY)
        if isinstance(record, dict) and record.get('schema') == SCHEMA:
            candidates[component] = (link, record)
    components = client.execute('component.list')['components']
    for row in components:
        if row['name'].startswith(solidcraft_za.GROUP_PREFIX):
            component = row['id']
            record = client.execute('component.metadata', component=component)['metadata'].get(METADATA_KEY)
            if isinstance(record, dict) and record.get('schema') == solidcraft_za.SCHEMA:
                candidates[component] = ({'component': component}, record)
    selected = client.execute('selection.get')['items']
    if selected:
        occurrences = {occurrence['id']: row['id'] for row in components for occurrence in row['occurrences']}
        ids = {item['component']['id'] if isinstance(item.get('component'), dict)
               else occurrences.get(item.get('id')) for item in selected}
        candidates = {key: item for key, item in candidates.items() if key in ids}
    if len(candidates) != 1:
        raise ValueError('Select one RatioLab linked model in SolidCraft before regenerating.')
    return next(iter(candidates.values()))


def _validated_path(link, record):
    link_id = record.get('link_id', '')
    if not isinstance(link_id, str) or not LINK_ID.fullmatch(link_id):
        raise ValueError('This SolidCraft component has invalid RatioLab link data.')
    path = _path(link_id)
    if (path.is_symlink() or path.parent.is_symlink() or not path.is_file()
            or Path(link.get('file') or '').resolve() != path.resolve()
            or _digest(path) != record.get('asset_sha256')):
        raise ValueError('The RatioLab link file is missing or has changed outside this edit.')
    return path


def _generate_update(record, values, changes):
    design = generate(record['family'], values, quality=record['quality'])
    if any(not isclose(float(design.values[key]), float(value), rel_tol=1e-10, abs_tol=1e-12)
           for key, value in changes.items()):
        raise ValueError('A changed parameter is controlled by another RatioLab setting.')
    return design


def _check_timeline(original, final):
    previous_errors = {item['id'] for item in original.get('timeline', []) if item.get('error')}
    if any(item.get('error') and item['id'] not in previous_errors for item in final.get('timeline', [])):
        raise ValueError('A SolidCraft timeline operation failed after regeneration.')


def _regenerate_za(client, revision, original, component, record, rows, design):
    if (not solidcraft_za.supported(design)
            or solidcraft_za.topology(design.values) != solidcraft_za.topology(record['parameters'])):
        raise ValueError('Create a new native ZA model when changing hand, starts, or adding or removing a bore or journal.')
    token = record['token']
    layout = record.get('loft_layout', 1)
    bodies = [f'{solidcraft_za.GROUP_PREFIX}{token} {member}' for member in ('screw', 'wheel')]
    if (not re.fullmatch(r'[0-9a-f]{10}', token) or bodies != record['bodies']
            or layout not in (1, solidcraft_za.LOFT_LAYOUT)):
        raise ValueError('This SolidCraft component has invalid RatioLab link data.')
    commands = solidcraft_za.updates(design, record['bindings'], token, rows, layout)
    _check_revision(client, revision)
    checkpoint = client.execute('edit.checkpoint')['checkpoint']
    try:
        if commands:
            result = client.call('engine.batch', {'commands': commands, 'rollback': True,
                                                  'coalesce_parameters': True})
            if result.get('failed'):
                raise ValueError(str(result['failed']))
        _measure_at_feature(client, lambda: solidcraft_za.measure(client, design, bodies),
                            record['source_feature'], client.call('document.inspect'))
        _check_timeline(original, client.call('document.inspect'))
        updated = dict(record, parameters=design.values, baseline=_baseline(record['bindings'], rows))
        client.execute('component.metadata.set', component=component, values={METADATA_KEY: updated})
        client.execute('edit.restore_checkpoint', checkpoint=checkpoint, forget=True)
    except Exception:
        _restore(client, revision, checkpoint)
        raise
    return {'sampling_adjusted': False, 'native_za': True}


def regenerate(client):
    revision, original = _open_document(client)
    link, record = _target(client)
    family, parameters = record['family'], record['parameters']
    bound_fields = set(record['bindings'])
    if family == 'planetary' and parameters.get('variant') == 'mixed':
        # Older links may still contain the original, now fixed stage count.
        bound_fields.discard('stage_count')
    if (family not in FAMILIES
            or bound_fields != set(_fields(family, parameters))
            or type(record.get('source_feature')) is not int):
        raise ValueError('This SolidCraft component has invalid RatioLab link data.')
    source_feature = record['source_feature']
    if not any(item['id'] == source_feature and not item['rolled_back'] for item in original['timeline']):
        raise ValueError('Move the SolidCraft timeline to the RatioLab model before regenerating.')
    rows = _rows(client)
    values, changes = _selected_values(record, rows)
    if not changes:
        return None
    design = _generate_update(record, values, changes)
    if record['schema'] == solidcraft_za.SCHEMA:
        return _regenerate_za(client, revision, original, link['component'], record, rows, design)

    path = _validated_path(link, record)
    with TemporaryDirectory(prefix='.regenerate-', dir=path.parent) as temporary:
        fresh = Path(temporary)/path.name
        expected, sampling = _assets(design, fresh, record['link_id'])
        previous = Path(temporary)/'previous.step'
        shutil.copyfile(path, previous)
        if _digest(previous) != record['asset_sha256']:
            raise ValueError('The RatioLab link file is missing or has changed outside this edit.')
        updated = dict(record, parameters=design.values, baseline=_baseline(record['bindings'], rows),
                       asset_sha256=_digest(fresh), **sampling)
        _check_revision(client, revision)
        checkpoint = client.execute('edit.checkpoint')['checkpoint']
        promoted = False
        try:
            os.replace(fresh, path)
            promoted = True
            result = client.execute('component.update_links', component=link['component'])
            if result.get('failed'):
                raise ValueError(str(result['failed']))
            _check_link_warnings(result)
            _measure_source(client, expected, source_feature, client.call('document.inspect'))
            _check_timeline(original, client.call('document.inspect'))
            client.execute('component.metadata.set', component=link['component'], values={METADATA_KEY: updated})
            client.execute('edit.restore_checkpoint', checkpoint=checkpoint, forget=True)
        except Exception:
            if promoted:
                os.replace(previous, path)
            _restore(client, revision, checkpoint)
            raise
    return {'sampling_adjusted': any(sampling.values())}
