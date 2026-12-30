# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Release gates must accept current payloads and reject incomplete or extra data."""
import importlib.util
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


artifacts=load('release_artifacts_test',ROOT/'scripts/verify-artifacts.py')
mcp=load('release_mcp_test',ROOT/'scripts/check-installed-mcp.py')


class CatalogVerificationTests(unittest.TestCase):
    def test_mcp_requires_the_exact_current_family_inventory(self):
        from geometry import FAMILIES
        self.assertEqual(mcp.EXPECTED_FAMILIES,set(FAMILIES))
        rows=[dict(id=key) for key in FAMILIES]
        mcp.verify_families(rows);mcp.verify_families(list(reversed(rows)))
        for invalid in [None,{},rows[:-1],rows[:-1]+[rows[0]],rows[:-1]+[dict(id='unknown')],
                        rows+[dict(id='extra')],rows[:-1]+[dict(id=None)]]:
            with self.subTest(invalid=invalid),self.assertRaises(RuntimeError):mcp.verify_families(invalid)

    def test_previous_ten_family_runtime_and_duplicate_wolfrom_are_rejected(self):
        from geometry import FAMILIES
        current = [dict(id=key) for key in FAMILIES]
        previous = [dict(id=key) for key in ('spur','helical','double','planetary',
                    'cycloidal','harmonic','worm','parallel','internal','differential')]
        self.assertEqual(len(previous), 10)
        for rows in (previous, [row for row in current if row['id'] != 'rack'],
                     [row for row in current if row['id'] != 'wolfrom'],current+[dict(id='wolfrom')],
                     [row for row in current if row['id'] != 'spur']+[dict(id='wolfrom')]):
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                mcp.verify_families(rows)


class ArtifactVerificationTests(unittest.TestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)/'source';self.root.mkdir()
        self.out=Path(self.directory.name)/'artifacts';self.out.mkdir()
        sources={'pyproject.toml':'[tool.setuptools]\npy-modules=["fixture"]\n',
                 'src/fixture.py':'VALUE=1\n','src/ratiolab_resources/__init__.py':'',
                 'src/ratiolab_resources/version.json':'{"release":"1.2.3"}\n',
                 'LICENSE':'test GPL notice','COPYRIGHT':'test copyright',
                 'CHANGELOG.md':'# Changelog\n\n## 1.2.3\n\nFixture change.\n',
                 'docs/installation.md':'fixture installation','docs/mcp.md':'fixture MCP',
                 'docs/development.md':'fixture development','CONTRIBUTING.md':'fixture contributing',
                 'build-support/ratiolab_build.py':'# fixture build helper',
                 'packaging/mcp_entrypoint.py':'# fixture entrypoint',
                 'Cargo.toml':'# fixture workspace', 'Cargo.lock':'# fixture lock',
                 'rust-toolchain.toml':'# fixture pinned toolchain',
                 'rust/geometry-kernel/src/lib.rs':'// fixture kernel source',
                 'scripts/build-rust-engine.py':'# fixture Rust builder',
                 'scripts/check-installed-mcp.py':'# fixture verifier'}
        for name in ('DejaVuSans.ttf','DejaVuSansMono.ttf','DejaVuSans-Bold.ttf',
                     'LICENSE-DejaVu.txt','AUTHORS-DejaVu.txt','SOURCE.json',
                     'NotoSansCJK-Regular.ttc','NotoSansTamil-Regular.ttf',
                     'LICENSE-NotoCJK.txt','LICENSE-NotoTamil.txt','SOURCE-NOTO.json'):
            sources['packaging/fonts/'+name]='fixture font asset'
        for name,body in sources.items():
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body.encode('utf-8'))
        self.payload={'fixture.py':sources['src/fixture.py'],
                      'ratiolab_resources/__init__.py':'',
                      'ratiolab_resources/version.json':sources['src/ratiolab_resources/version.json'],
                      'fixture-1.2.3.dist-info/METADATA':'License-Expression: GPL-3.0-only\n'}
        for source,destination in [('LICENSE','LICENSE'),('COPYRIGHT','COPYRIGHT'),
                                   ('docs/installation.md','INSTALL.md'),('docs/mcp.md','MCP.md'),
                                   ('CHANGELOG.md','CHANGELOG.md')]:
            self.payload['ratiolab_resources/'+destination]=sources[source]
        for name in ('LICENSE','COPYRIGHT'):self.payload['fixture-1.2.3.dist-info/licenses/'+name]=sources[name]
        self.payload['fixture-1.2.3.dist-info/WHEEL']='Root-Is-Purelib: false\nTag: py3-none-linux_x86_64\n'
        for source,destination,body in (
            ('target/release/libratiolab_geometry.so','native/libratiolab_geometry.so',b'fixture Rust native payload'),
            ('target/ratiolab-rust-notices/components.json','rust-notices/components.json',b'{"format":"fixture"}'),
            ('target/ratiolab-rust-notices/LICENSE','rust-notices/LICENSE',b'fixture dependency notice')):
            path=self.root/source;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body)
            self.payload['ratiolab_resources/'+destination]=body
        self.sdist_payload={name:body.encode() for name,body in sources.items()}
        self.write_sdist(self.sdist_payload)

    def write_sdist(self,payload):
        with tarfile.open(self.out/'fixture-1.2.3.tar.gz','w:gz') as archive:
            for name,data in payload.items():
                member=tarfile.TarInfo('fixture-1.2.3/'+name);member.size=len(data)
                archive.addfile(member,io.BytesIO(data))

    def verify(self,payload=None):
        with zipfile.ZipFile(self.out/'fixture-1.2.3-py3-none-linux_x86_64.whl','w') as archive:
            for name,body in (self.payload if payload is None else payload).items():archive.writestr(name,body)
        with patch.object(artifacts,'__file__',str(self.root/'scripts/verify-artifacts.py')),patch('builtins.print'):
            artifacts.verify(self.out)

    def test_packaged_changelog_is_required_and_compared_to_source(self):
        self.verify()
        missing=dict(self.payload);missing.pop('ratiolab_resources/CHANGELOG.md')
        with self.assertRaisesRegex(AssertionError,'missing'):self.verify(missing)
        stale=dict(self.payload,**{'ratiolab_resources/CHANGELOG.md':'old changelog'})
        with self.assertRaisesRegex(AssertionError,'CHANGELOG.md'):self.verify(stale)

    def test_extra_resources_and_private_update_state_remain_rejected(self):
        for name in ('ratiolab_resources/surplus.md','ratiolab_resources/updates.json','updates.json'):
            payload=dict(self.payload);payload[name]='{}'
            with self.subTest(name=name),self.assertRaises(AssertionError):self.verify(payload)

    def test_lazy_local_imports_must_be_declared_even_when_wheel_matches_list(self):
        (self.root/'src/navigation.py').write_text('VALUE=2\n')
        for statement in ('import navigation', 'from navigation import VALUE'):
            with self.subTest(statement=statement):
                (self.root/'src/fixture.py').write_text('def open_panel():\n    '+statement+'\n')
                with self.assertRaisesRegex(AssertionError,'unpackaged local dependencies.*navigation'):
                    self.verify()

    def test_sdist_requires_public_tests_and_rejects_private_development_files(self):
        public = 'tests/test_example.py'
        private = ('tests/test_development_checks.py', 'scripts/check-development.py')
        for name in (public, *private):
            path = self.root/name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b'# fixture')
        payload = {**self.sdist_payload, public: b'# fixture'}
        self.write_sdist(payload)
        self.verify()
        self.write_sdist(self.sdist_payload)
        with self.assertRaisesRegex(AssertionError, 'missing.*test_example'):
            self.verify()
        for name in private:
            with self.subTest(name=name):
                self.write_sdist({**payload, name: b'# fixture'})
                with self.assertRaisesRegex(AssertionError, 'private development'):
                    self.verify()

    def test_sdist_requires_font_collections_licences_and_provenance(self):
        self.verify()
        for name in ('NotoSansCJK-Regular.ttc','LICENSE-NotoTamil.txt','SOURCE-NOTO.json'):
            with self.subTest(name=name):
                incomplete=dict(self.sdist_payload);incomplete.pop('packaging/fonts/'+name)
                self.write_sdist(incomplete)
                with self.assertRaisesRegex(AssertionError,'missing.*'+name):self.verify()

    def test_sdist_font_bytes_must_match_source(self):
        for name in ('NotoSansCJK-Regular.ttc','NotoSansTamil-Regular.ttf','LICENSE-NotoCJK.txt'):
            with self.subTest(name=name):
                changed=dict(self.sdist_payload);changed['packaging/fonts/'+name]=b'corrupted or old payload'
                self.write_sdist(changed)
                with self.assertRaisesRegex(AssertionError,'changed font payload.*'+name):self.verify()


if __name__=='__main__':unittest.main()
