# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Company-authored component documents, separate from nominal geometry.

Only existing construction metadata supplies automatic inspection dimensions.
Limits are absolute values in mm, entered by the company; no pass/fail is inferred.
"""
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import hashlib
import json
from math import degrees
import re

FORMAT = 'ratiolab-component-sheets/1'
COMPANY_FIELDS = dict(company='Company', customer='Customer', order='Order / job', author='Prepared by')
PART_FIELDS = dict(code='Part code', revision='Drawing revision', drawing='Drawing reference',
    lot='Lot / batch', quantity='Lot quantity', material='Material', stock='Stock / blank',
    treatment='Heat treatment', finish='Surface finish', operations='Operations defined by company',
    notes='Production notes')
CHECK_FIELDS = ('id', 'label', 'nominal', 'unit', 'lower', 'upper', 'method', 'instrument', 'datum')
MAX_CHECKS = 40
MAX_ACTIVE_SHEETS = 500
MAX_ARCHIVED_SHEETS = 500
ARCHIVE_KIND = 'stage_chain_archive'
ARCHIVE_PREFIX = f'["{ARCHIVE_KIND}",'


def text(value):
    if not isinstance(value, str) or len(value) > 4000 or any(
            ord(c) < 32 and c not in '\n\t' for c in value):
        raise ValueError('Sheet fields must be text, at most 4000 characters without control codes.')
    return value


def decimal(value):
    try:
        number = Decimal(text(value).strip().replace(',', '.'))
    except (InvalidOperation, ValueError):
        raise ValueError('Inspection dimensions and limits must be finite decimal numbers.') from None
    if not number.is_finite() or abs(number) > Decimal('1e12'):
        raise ValueError('Inspection dimensions and limits must be finite and at most 1e12 in magnitude.')
    return number


def normalize(value=None):
    if value is None or value == {}:
        return {}
    if not isinstance(value, dict) or set(value) != {'format', 'company', 'components'} or value['format'] != FORMAT:
        raise ValueError('Invalid component sheet format.')
    def fields(obj, allowed):
        if not isinstance(obj, dict) or set(obj) - set(allowed):
            raise ValueError('Invalid component sheet fields.')
        return {key: text(v) for key, v in obj.items()}
    company = fields(value['company'], COMPANY_FIELDS)
    components = value['components']
    if not isinstance(components, dict) or len(components) > MAX_ACTIVE_SHEETS + MAX_ARCHIVED_SHEETS:
        raise ValueError('Invalid component sheet collection (maximum 500 active and 500 archived).')
    archived = sum(isinstance(key, str) and key.startswith(ARCHIVE_PREFIX) for key in components)
    if archived > MAX_ARCHIVED_SHEETS:
        raise ValueError('A project supports at most 500 archived component sheets.')
    if len(components) - archived > MAX_ACTIVE_SHEETS:
        raise ValueError('A project supports at most 500 active component sheets.')
    result = {}
    for key, record in components.items():
        text(key)
        if not isinstance(record, dict) or set(record) != {'fingerprint', 'fields', 'checks'}:
            raise ValueError('Invalid component sheet record.')
        if not isinstance(record['fingerprint'], str) or not re.fullmatch('[0-9a-f]{64}', record['fingerprint']):
            raise ValueError('Invalid component geometry fingerprint.')
        checks = record['checks']
        if not isinstance(checks, list) or len(checks) > MAX_CHECKS:
            raise ValueError('A sheet supports at most 40 inspection characteristics.')
        ids = set()
        normalized = []
        for check in checks:
            row = fields(check, CHECK_FIELDS)
            if set(row) != set(CHECK_FIELDS) or not row['id'] or row['id'] in ids or not row['label'].strip():
                raise ValueError('Inspection characteristics need unique identifiers and a name.')
            ids.add(row['id'])
            if row['id'].startswith('auto:') and row['unit'] != 'mm':
                raise ValueError('Automatic inspection dimensions use mm.')
            for field in ('nominal', 'lower', 'upper'):
                if row[field].strip():decimal(row[field])
            if row['lower'].strip() and row['upper'].strip() and decimal(row['lower']) > decimal(row['upper']):
                raise ValueError('The lower inspection limit exceeds the upper limit.')
            normalized.append(row)
        result[key] = dict(fingerprint=record['fingerprint'], fields=fields(record['fields'], PART_FIELDS), checks=normalized)
    return dict(format=FORMAT, company=company, components=result)


def component_key(design, index):
    if type(index) is not int or not 0 <= index < len(design.parts):
        raise ValueError('Select one existing component.')
    return json.dumps([design.family, design.parts[index].name], ensure_ascii=False)


def _geometry_values(values, *, ignored=()):
    from motion import SPEED_KEYS
    from precise_numbers import SOURCE_KEY
    skipped = SPEED_KEYS.union(ignored)
    parameters = {k: v for k, v in values.items() if k not in skipped and k != SOURCE_KEY}
    sources = {k: v for k, v in values.get(SOURCE_KEY, {}).items() if k not in skipped}
    if sources:
        parameters[SOURCE_KEY] = sources
    return parameters


def _chain_numbers(value):
    """JS serializes integral doubles as integers. Keep exact source text intact."""
    if isinstance(value, dict):
        return {key: _chain_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_chain_numbers(item) for item in value]
    if isinstance(value, float) and value.is_integer() and abs(value) < 2**53:
        return int(value)
    return value


def fingerprint(design, index, *, legacy=False):
    component_key(design, index)
    identity = dict(family=design.family, parameters=_geometry_values(design.values),
                    part=design.parts[index].name, position=index+1)
    if design.stages is not None:
        identity['stages'] = [dict(stage, parameters=_geometry_values(stage['parameters']))
                              for stage in design.stages]
        if not legacy:
            identity = _chain_numbers(identity)
            for row in identity['stages']:
                if isinstance(row['angle'], (int, float)) and abs(row['angle']) >= 2**53:
                    row['angle'] = str(row['angle'])
    return hashlib.sha256(json.dumps(identity, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _matches(design, index, record):
    matches_fingerprint = (record['fingerprint'] == fingerprint(design, index) or
                           design.stages is not None and record['fingerprint'] == fingerprint(design, index, legacy=True))
    part = design.parts[index]
    if not matches_fingerprint or part.bom_kind != 'interstage_shaft':
        return matches_fingerprint
    # The chain planner can change an emitted shaft's length without changing
    # its authored stages, name or position in the assembly.
    saved = next((row['nominal'] for row in record['checks'] if row['id'] == 'auto:width'), '')
    current = next((row['nominal'] for row in automatic_checks(part) if row['id'] == 'auto:width'), None)
    return bool(saved.strip()) and number(decimal(saved)) == current


def upgrade_chain_sheets(design, metadata):
    """Verify legacy records against the original JSON types before crossing JS."""
    data = normalize(metadata)
    if data and design.stages is not None:
        for i in range(len(design.parts)):
            record = data['components'].get(component_key(design, i))
            if record and _matches(design, i, record):
                record['fingerprint'] = fingerprint(design, i)
    return data


def _archive(components, key, record):
    digest = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
    archive_key = json.dumps([ARCHIVE_KIND, key, digest], ensure_ascii=False)
    if archive_key in components and components[archive_key] != record:
        raise ValueError('Conflicting component sheet archive records.')
    components[archive_key] = record


def _sheet_stages(design):
    if design.stages is None:
        return [(design.family, design.values, range(len(design.parts)))]
    return [(row['family'], params['values'], row['part_indices']) for row, params in
            zip(design.analysis['stage_chain']['stages'], design.analysis['stage_parameters'], strict=True)]


def _relative_parts(design, stage_index, indices):
    parts = defaultdict(list)
    prefix = f'S{stage_index+1}_'
    for i in indices:
        # Chain generation replaces the ordinary S1_ prefix, if present.
        parts[design.parts[i].name.removeprefix(prefix)].append(i)
    return parts


def _stage_geometry(values):
    from shaft_connections import field_active, field_port
    ignored = {'input_torque', 'efficiency'}
    ignored.update(key for key in values if field_port(key) and not field_active(key, values))
    ignored.update(key for key in ('input_shaft_profile', 'output_shaft_profile')
                   if values.get(key) == 'standard')
    return _geometry_values(values, ignored=ignored)


def remap_chain(before, after, old_to_new, metadata):
    """Re-key proven child components; treat an ordinary design as one stage."""
    data = normalize(metadata)
    old_count = len(before.stages) if before.stages is not None else 1
    new_count = len(after.stages) if after.stages is not None else 1
    if not isinstance(old_to_new, (list, tuple)) or len(old_to_new) != old_count:
        raise ValueError('A sheet remap requires a destination position for each source stage.')
    indices = [i for i in old_to_new if i is not None]
    if (any(type(i) is not int or not 0 <= i < new_count for i in indices)
            or len(set(indices)) != len(indices)):
        raise ValueError('Sheet remap destinations must be unique stage indices or null.')
    if not data:
        return data
    if before.stages is not None and before.stages == after.stages and indices == list(range(old_count)):
        return upgrade_chain_sheets(before, data)
    positions = {component_key(before, i): i for i in range(len(before.parts))}
    destination_keys = {component_key(after, i) for i in range(len(after.parts))}
    old_rows, new_rows = _sheet_stages(before), _sheet_stages(after)
    mapping = {}
    for j, k in enumerate(old_to_new):
        if k is None:
            continue
        old_family, old_values, old_parts = old_rows[j]
        new_family, new_values, new_parts = new_rows[k]
        if old_family != new_family or _stage_geometry(old_values) != _stage_geometry(new_values):
            continue
        destinations = _relative_parts(after, k, new_parts)
        for name, sources in _relative_parts(before, j, old_parts).items():
            targets = destinations.get(name, ())
            if len(sources) == len(targets) == 1:
                mapping[sources[0]] = targets[0]
    components = {}
    archives = []
    for key, record in data['components'].items():
        i = positions.get(key)
        if i in mapping and _matches(before, i, record):
            dest = mapping[i]
            components[component_key(after, dest)] = dict(record, fingerprint=fingerprint(after, dest))
        elif i is not None or key in destination_keys or key.startswith('["stage_chain",'):
            archives.append((key, record))
        else:
            components[key] = record
    for key, record in archives:
        _archive(components, key, record)
    return normalize(dict(data, components=components))


def number(value):
    # Display decimals, not a manufacturing tolerance or a rounded acceptance limit.
    return format(float(value), '.12g')


def automatic_checks(part):
    rows = []
    def add(key, label, value, method=''):
        rows.append(dict(id='auto:'+key, label=label, nominal=number(value), unit='mm',
            lower='', upper='', method=method, instrument='', datum=''))
    if not part.mesh:
        length = max(s['z'] for s in part.stations)-min(s['z'] for s in part.stations) if part.stations else part.width
        add('width', 'Axial length (local Z)', length)
    # CircleProfile carries explicit construction provenance. Never fit a circle
    # to an arbitrary polygon and turn the fit into a nominal diameter.
    from geometry import CircleProfile
    for i, hole in enumerate(part.holes):
        if isinstance(hole, CircleProfile) and hole.intact():
            add('hole:'+str(i), f'Circular hole {i+1} diameter', 2*hole.radius)
    profile = part.profile_metadata.get('tooth_profile', {})
    geometry = profile.get('measurement_geometry', {})
    if geometry:
        add('tip', 'Internal tooth tip diameter' if geometry.get('internal') else 'Tooth tip diameter', 2*geometry['tip_radius_mm'])
    span = profile.get('wildhaber_span', {})
    if span.get('status') == 'ok':
        k = span['recommended_k']
        chosen = next(row for row in span['usable_spans'] if row['k'] == k)
        add('span', f'Wildhaber span over {k} teeth', chosen['span_mm'], f'Symmetric flat jaws; k = {k}')
    gauge = profile.get('over_gauges', {})
    if gauge.get('status') == 'ok':
        add('gauges', 'Dimension over / between gauges', gauge['dimension_mm'],
            f"{gauge['gauge_type']}; diameter {number(gauge['gauge_diameter_mm'])} mm; {gauge['dimension_kind']}")
    return rows


def draft(design, index, metadata=None):
    metadata = normalize(metadata)
    old = metadata.get('components', {}).get(component_key(design, index))
    stale = bool(old and not _matches(design, index, old))
    if stale and design.stages is not None:
        old = None
    auto = automatic_checks(design.parts[index])
    saved = {r['id']: r for r in old['checks']} if old else {}
    checks = []
    for row in auto:
        if row['id'] in saved:
            for key in ('lower', 'upper', 'instrument', 'datum'):
                row[key] = saved[row['id']][key]
            # Nominal and contact method always come from current geometry.
            if not row['method']:row['method'] = saved[row['id']]['method']
        checks.append(row)
    checks += [deepcopy(r) for r in saved.values() if not r['id'].startswith('auto:')]
    return dict(company=deepcopy(metadata.get('company', {})), fields=deepcopy(old['fields']) if old else {},
                checks=checks, stale=stale)


def apply(design, index, metadata, company, fields, checks):
    result = normalize(metadata) or dict(format=FORMAT, company={}, components={})
    result['company'] = deepcopy(company)
    # Reconstruct automatic values even when called outside the GUI.
    auto = {r['id']: r for r in automatic_checks(design.parts[index])}
    checks = deepcopy(checks)
    if {r['id'] for r in checks if r['id'].startswith('auto:')} != set(auto):
        raise ValueError('Automatic characteristics do not match the current component.')
    for row in checks:
        if row['id'] in auto:
            for key in ('label', 'nominal', 'unit'):
                row[key] = auto[row['id']][key]
            if auto[row['id']]['method']:row['method'] = auto[row['id']]['method']
    key, current = component_key(design, index), fingerprint(design, index)
    old = result['components'].get(key)
    if old and design.stages is not None and not _matches(design, index, old):
        _archive(result['components'], key, old)
    result['components'][key] = dict(fingerprint=current, fields=deepcopy(fields), checks=checks)
    return normalize(result)


def report(design, index, metadata, project_name='', document_revision=''):
    metadata = normalize(metadata)
    record = metadata.get('components', {}).get(component_key(design, index))
    if record is None or not _matches(design, index, record):
        raise ValueError('Review and apply the component sheet for the current geometry before exporting.')
    part = design.parts[index]
    # Rebuild calculated values: saved JSON cannot override nominal dimensions.
    current = draft(design, index, metadata)
    profile = part.profile_metadata.get('tooth_profile', {})
    geometry = profile.get('measurement_geometry', {})
    tool = profile.get('tool', {})
    nominal = []
    for label, value in [('Teeth', geometry.get('teeth')), ('Normal module [mm]', tool.get('normal_module')),
            ('Profile shift coefficient', tool.get('shift')), ('Helix angle magnitude [deg]', geometry.get('helix_angle_abs_deg'))]:
        if value is not None:nominal.append((label, number(value)))
    if 'alpha_normal' in tool:nominal.append(('Normal pressure angle [deg]', number(degrees(tool['alpha_normal']))))
    if 'reference_radius_mm' in geometry:
        nominal.append(('Reference diameter (theoretical) [mm]', number(2*geometry['reference_radius_mm'])))
    return dict(format=FORMAT, family=design.family, source_position=index+1, source_name=part.name,
        project=project_name, document_revision=str(document_revision), fingerprint=record['fingerprint'],
        company=metadata['company'], fields=record['fields'], checks=current['checks'],
        profile=deepcopy(profile), nominal=nominal,
        outline=deepcopy(part.stations[0]['outer'] if part.stations else part.outer),
        holes=deepcopy(part.stations[0].get('holes', part.holes) if part.stations else part.holes),
        role=part.role, purchased=bool(part.catalog_code or part.procurement))
