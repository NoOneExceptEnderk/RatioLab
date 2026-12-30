# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Desktop project container. Geometry validation belongs to checked_config."""
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
from struct import unpack
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

from project_document import atomic_bytes, atomic_json

MANIFEST = {'format': 'ratiolab-project/1'}
LIMITS = {'manifest.json': 4096, 'project.json': 16 << 20, 'preview.png': 2 << 20}
MAX_ARCHIVE = 32 << 20
INVALID = 'Invalid or unsupported RatioLab project'


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError(INVALID)
    return obj


def _number(text):
    value = float(text)
    if not isfinite(value):
        raise ValueError(INVALID)
    return value


def _config(value):
    if not isinstance(value, dict) or value.get('format') not in (
            'solidcraft-riduttori/1', 'ratiolab-stage-chain/1'):
        raise ValueError(INVALID)
    return value


def _png(data):
    if (len(data) < 33 or not data.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR')
            or not data.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82')
            or not all(0 < size <= 1024 for size in unpack('>II', data[16:24]))):
        raise ValueError(INVALID)
    return data


def _read(path, member):
    # Never extract paths or decompress the model just to show a recent file.
    def entry(name):
        info = archive.getinfo(name)
        if (info.file_size > LIMITS[name] or info.flag_bits & 1
                or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
            raise ValueError(INVALID)
        with archive.open(info) as stream:
            data = stream.read(LIMITS[name]+1)
        if len(data) != info.file_size:
            raise ValueError(INVALID)
        if name == 'preview.png':
            return _png(data)
        return json.loads(data.decode('utf-8'), object_pairs_hook=_object,
                          parse_constant=_number, parse_float=_number)

    try:
        if not path.is_file() or path.stat().st_size > MAX_ARCHIVE:
            raise ValueError(INVALID)
        with ZipFile(path) as archive:
            names = [item.orig_filename for item in archive.infolist()]
            if (len(set(names)) != len(names) or set(names) - LIMITS.keys()
                    or 'project.json' not in names or entry('manifest.json') != MANIFEST):
                raise ValueError(INVALID)
            return entry(member)
    except (BadZipFile, KeyError, EOFError, ValueError, RuntimeError, zlib.error, OverflowError) as error:
        raise ValueError(INVALID) from error


def read_project(path):
    path = Path(path)
    if path.suffix.lower() == '.rtlb':
        return _config(_read(path, 'project.json'))
    return json.loads(path.read_text(encoding='utf-8'))


def read_preview(path):
    path = Path(path)
    if path.suffix.lower() == '.rtlb':
        try:
            return _read(path, 'preview.png')
        except (OSError, ValueError):
            pass
    return None


def write_project(path, config, preview):
    if Path(path).suffix.lower() != '.rtlb':
        return atomic_json(path, config)
    entries = {'manifest.json': json.dumps(MANIFEST).encode(),
               'project.json': json.dumps(_config(config), ensure_ascii=False,
                                          allow_nan=False, indent=2).encode('utf-8')}
    if preview is not None:
        entries['preview.png'] = _png(preview)
    buffer = BytesIO()
    with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            if len(data) > LIMITS[name]:
                raise ValueError(INVALID)
            archive.writestr(name, data)
    if buffer.tell() > MAX_ARCHIVE:
        raise ValueError(INVALID)
    atomic_bytes(path, buffer.getvalue())
