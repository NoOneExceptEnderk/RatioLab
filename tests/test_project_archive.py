# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED
import warnings

from project_archive import read_preview, read_project, write_project


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'Coppia Ω.RTLB'
        self.config = dict(format='solidcraft-riduttori/1', family='spur', parameters={'teeth': 32})
        self.members = [('manifest.json', '{"format":"ratiolab-project/1"}'),
                        ('project.json', json.dumps(self.config))]

    def pack(self, entries):
        with warnings.catch_warnings(), ZipFile(self.path, 'w', ZIP_DEFLATED) as z:
            warnings.filterwarnings('ignore', 'Duplicate name', UserWarning)
            for name, value in entries:
                z.writestr(name, value)

    def test_round_trip(self):
        from geometry import defaults
        from precise_numbers import SOURCE_KEY
        params = dict(defaults('parallel'), **{SOURCE_KEY: {'module': '2.00000000000000000001'}})
        chain = dict(format='ratiolab-stage-chain/1',
                     stages=[dict(family='parallel', parameters=params, angle=n*15) for n in range(4)],
                     quality={'preview_mm': .005}, component_sheets={
                         'format': 'ratiolab-component-sheets/1', 'company': {'company':'Ruota Ø'}, 'components': {}})
        mixed = dict(self.config, family='planetary', parameters=defaults('planetary', 'mixed'))
        for config in (self.config, mixed, chain):
            write_project(self.path, config, None)
            self.assertEqual(read_project(self.path), config)
            with ZipFile(self.path) as z:
                self.assertEqual(json.loads(z.read('manifest.json')), {'format': 'ratiolab-project/1'})
                self.assertEqual(json.loads(z.read('project.json')), config)
        legacy = self.path.with_suffix('.json')
        write_project(legacy, chain, None)
        self.assertEqual(json.loads(legacy.read_text()), chain)

    def test_invalid_archive(self):
        manifest, project = self.members
        for entries in ([project], [manifest], [manifest, project, project],
                        [manifest, project, ('../extra', '')],
                        [('manifest.json', '{"format":"ratiolab-project/2"}'), project],
                        [('manifest.json', ' '*5000 + manifest[1]), project],
                        [manifest, ('project.json', '{"format":"ratiolab-recovery/1"}')],
                        [manifest, ('project.json', '{"format":"solidcraft-riduttori/1","a":NaN}')],
                        [manifest, ('project.json', ' '*17000000 + project[1])]):
            self.pack(entries)
            with self.assertRaises(ValueError):
                read_project(self.path)
        self.path.write_bytes(self.path.read_bytes()[:-12])
        with self.assertRaises(ValueError):
            read_project(self.path)
        self.assertIsNone(read_preview(self.path))

    def test_optional_preview(self):
        for extras in ([], [('preview.png', b'bad png')]):
            self.pack(self.members + extras)
            self.assertEqual(read_project(self.path), self.config)
            self.assertIsNone(read_preview(self.path))

    def test_atomic_failure(self):
        self.path.write_bytes(b'old')
        with patch('project_document.os.replace', side_effect=OSError('full')), self.assertRaises(OSError):
            write_project(self.path, self.config, None)
        self.assertEqual(self.path.read_bytes(), b'old')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
