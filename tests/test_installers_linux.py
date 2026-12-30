# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Installer lifecycle and frozen paths; runtime bundles have separate real GL tests."""
import os
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

import app_paths
import gl_loader
import install_desktop

ROOT = Path(__file__).resolve().parents[1]


class GtkAssetsTests(unittest.TestCase):
    def test_gtk_bundle_excludes_icons_from_other_installed_applications(self):
        info = SimpleNamespace(available=True, version='4.0',
                               collect_typelib_data=lambda: ([], [], []))
        files = {
            ('icons', 'Adwaita'): [('/native/share/icons/Adwaita/dialog-error.svg', 'share/icons/Adwaita')],
            ('icons', 'hicolor'): [('/native/share/icons/hicolor/index.theme', 'share/icons/hicolor'),
                                   ('/native/share/icons/hicolor/icon-theme.cache', 'share/icons/hicolor'),
                                   ('/native/share/icons/hicolor/48x48/apps/google-chrome.png', 'share/icons/hicolor/48x48/apps')],
            ('glib-2.0', 'schemas'): [('/native/org.gtk.gtk4.Settings.gschema.xml', 'share/glib-2.0/schemas')],
        }
        gi = ModuleType('PyInstaller.utils.hooks.gi')
        gi.GiModuleInfo = lambda *args, **kwargs: info
        gi.collect_glib_share_files = lambda *args: files[args]
        with patch.dict(sys.modules, {'PyInstaller.utils.hooks.gi': gi}):
            hook = runpy.run_path(str(ROOT/'packaging/hooks/hook-gi.repository.Gtk.py'))['hook']
            api = Mock()
            hook(api)
        sources = [source for source, _ in api.add_datas.call_args.args[0]]
        self.assertTrue(any(source.endswith('dialog-error.svg') for source in sources))
        self.assertTrue(any(source.endswith('index.theme') for source in sources))
        self.assertFalse(any('google-chrome' in source or source.endswith('icon-theme.cache') for source in sources))


class FrozenPathsTests(unittest.TestCase):
    def test_bundle_never_searches_host_epoxy(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sys, 'frozen', True, create=True), \
                patch.object(sys, '_MEIPASS', folder, create=True), \
                patch('gl_loader.ctypes.util.find_library', side_effect=AssertionError('host lookup')):
            candidates = list(gl_loader.library_candidates())
            self.assertTrue(candidates)
            self.assertTrue(all(Path(item).is_relative_to(folder) for item in candidates))

    def test_frozen_windows_dll_path_replaces_developer_runtime(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(sys, 'frozen', True, create=True), \
                patch.object(sys, '_MEIPASS', folder, create=True), patch.object(sys, 'platform', 'win32'), \
                patch.object(app_paths, '_dll_directories', []), \
                patch.dict(os.environ, {'PYGI_DLL_PATH': '/old/msys2/path'}), \
                patch.object(os, 'add_dll_directory', create=True) as add:
            app_paths.prepare_native_runtime()
            self.assertEqual(os.environ['PYGI_DLL_PATH'], folder)
            add.assert_called_once_with(folder)
            app_paths.prepare_native_runtime()
            add.assert_called_once()

    def test_frozen_launcher_runs_the_executable_without_python_flags(self):
        executable = '/tmp/RatioLab-multi word/RatioLab'
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', executable):
            _, text = install_desktop.launcher()
        commands = [line for line in text.splitlines() if line.startswith('Exec=')]
        self.assertEqual(commands, [f'Exec="{executable}" %F'])
        self.assertIn('MimeType=application/x-ratiolab-project;\n', text)


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux installer lifecycle')
class LinuxInstallerTests(unittest.TestCase):
    def test_project_mime(self):
        data = Path(self.environment['XDG_DATA_HOME'])
        with patch.dict(os.environ, self.environment), patch.object(install_desktop, 'desktop_directory', return_value=None):
            install_desktop.main(['--dry-run'])
            self.assertFalse((data/'mime').exists())
            install_desktop.main([])
        xml = (data/'mime/packages'/f'{app_paths.APP_ID}.xml').read_text()
        self.assertIn('application/x-ratiolab-project', xml)
        self.assertIn('pattern="*.rtlb"', xml)
        self.assertNotIn('json', xml)
        launcher = (data/'applications'/f'{app_paths.APP_ID}.desktop').read_text()
        self.assertIn(' %F\n', launcher)
        self.assertNotIn('application/json', launcher)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='ratiolab installer tests ')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.package = self.root/'download'
        self.payload = self.package/'RatioLab'
        self.payload.mkdir(parents=True)
        self.destination = self.root/'installed app Ω'
        self.environment = os.environ | {'HOME': str(self.root/'home'),
                                         'XDG_DATA_HOME': str(self.root/'data'),
                                         'XDG_CONFIG_HOME': str(self.root/'config')}
        shutil.copy2(ROOT/'scripts/install-bundle-linux.sh', self.package/'install.sh')
        shutil.copy2(ROOT/'scripts/uninstall-bundle-linux.sh', self.package/'uninstall.sh')
        # A controlled command fixture tests installer rollback/destruction
        # independently of the real GTK/Python payload and its display tests.
        executable = self.payload/'RatioLab'
        executable.write_text('''#!/bin/sh
case "$1" in
  --self-test) test ! -f "$(dirname -- "$0")/fail-check" ;;
  --install-desktop)
    mkdir -p "$XDG_DATA_HOME/applications"
    printf 'Exec="%s"\\n' "$0" > "$XDG_DATA_HOME/applications/local.solidcraft.reducers.desktop" ;;
  *) exit 2 ;;
esac
''')
        executable.chmod(0o755)

    def install(self, *, umask=-1):
        paths = sorted(str(path.relative_to(self.payload)) for path in self.payload.rglob('*') if path.is_file())
        (self.package/'installed-files.txt').write_text('\n'.join(paths)+'\n')
        return subprocess.run(['sh', str(self.package/'install.sh'), '--yes', '--destination', str(self.destination)],
                              env=self.environment, capture_output=True, text=True, umask=umask)

    def test_user_archive_does_not_inherit_shared_write_access_from_build(self):
        package = runpy.run_path(str(ROOT/'scripts/package-linux.py'))
        self.payload.chmod(0o775)
        (self.payload/'RatioLab').chmod(0o775)
        manifest = self.payload/'bundle-manifest.json'
        manifest.write_text('{}')
        manifest.chmod(0o664)
        archive = self.root/'portable.tar'
        with tarfile.open(archive, 'w') as stream:
            package['add_tree'](stream, self.payload, 'RatioLab')
        with tarfile.open(archive) as stream:
            self.assertEqual(stream.getmember('RatioLab').mode, 0o755)
            self.assertEqual(stream.getmember('RatioLab/RatioLab').mode, 0o755)
            self.assertEqual(stream.getmember('RatioLab/bundle-manifest.json').mode, 0o644)
        self.assertEqual(manifest.stat().st_mode & 0o777, 0o664)

    def test_debian_staging_removes_shared_write_access_without_following_links(self):
        package = runpy.run_path(str(ROOT/'scripts/package-linux.py'))
        self.payload.chmod(0o775)
        (self.payload/'RatioLab').chmod(0o775)
        (self.payload/'launcher').symlink_to('RatioLab')

        def check_staging(command, *, check):
            root = Path(command[-2])
            self.assertTrue((root/'opt/ratiolab/launcher').is_symlink())
            self.assertTrue(os.access(root/'opt/ratiolab/RatioLab', os.X_OK))
            for path in root.rglob('*'):
                if not path.is_symlink():
                    self.assertFalse(path.stat().st_mode & 0o022, path)

        with patch.object(shutil, 'which', return_value='/usr/bin/dpkg-deb'), \
                patch.object(subprocess, 'run', side_effect=check_staging) as build:
            package['make_deb'](self.payload, self.root/'test.deb', '1.0.0', 'amd64', '2.39')
            build.assert_called_once()
        self.assertEqual(self.payload.stat().st_mode & 0o777, 0o775)

    def test_group_writable_umask_does_not_disable_native_updates(self):
        import update_install
        self.destination = self.root/'new private parent'/'RatioLab'
        self.payload.chmod(0o755)
        executable = self.payload/'RatioLab'
        (self.payload/'bundle-manifest.json').write_text(json.dumps({
            'format': 'ratiolab-bundle/1',
            'application_id': 'local.solidcraft.reducers',
            'system': 'linux', 'arch': 'x86_64', 'version': '0.1.13',
            'release': {'release': '0.1.13'}, 'executable': 'RatioLab',
            'files': [{'path': 'RatioLab', 'kind': 'file',
                       'size': executable.stat().st_size,
                       'sha256': hashlib.sha256(executable.read_bytes()).hexdigest()}],
        }))
        (self.payload/'bundle-manifest.json').chmod(0o644)
        installed = self.install(umask=0o002)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual((self.destination/'.ratiolab-installation').stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.destination.parent.stat().st_mode & 0o022, 0)
        detected = update_install.detect_installation(
            executable=self.destination/'RatioLab', system='linux',
            machine='x86_64', frozen=True, current='0.1.13')
        self.assertEqual(detected.kind, 'linux-bundle', detected.explanation)
        self.assertTrue(detected.can_install)
        # Upgrading an older marker must also repair its existing permissions;
        # umask alone does not affect a file copied from the previous runtime.
        (self.destination/'.ratiolab-installation').chmod(0o664)
        project = self.destination/'my-project.config.json'
        project.write_text('preserve user data')
        upgraded = self.install(umask=0o002)
        self.assertEqual(upgraded.returncode, 0, upgraded.stderr)
        self.assertEqual((self.destination/'.ratiolab-installation').stat().st_mode & 0o777, 0o600)
        self.assertEqual(project.read_text(), 'preserve user data')

    def test_existing_default_data_folder_permissions_allow_future_updates(self):
        parent = self.root/'data/ratiolab'
        parent.mkdir(parents=True)
        parent.chmod(0o775)
        project = parent/'exports/keep.config.json'
        project.parent.mkdir()
        project.write_text('keep this project')
        (self.package/'installed-files.txt').write_text('RatioLab\n')
        installed = subprocess.run(
            ['sh', str(self.package/'install.sh'), '--yes', '--no-desktop'],
            env=self.environment, capture_output=True, text=True, umask=0o002)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(parent.stat().st_mode & 0o777, 0o755)
        self.assertEqual((parent/'app/.ratiolab-installation').stat().st_mode & 0o777, 0o600)
        self.assertEqual(project.read_text(), 'keep this project')

    def test_custom_parent_sharing_permissions_are_preserved(self):
        parent = self.root/'shared custom parent'
        parent.mkdir(mode=0o775)
        parent.chmod(0o775)
        self.destination = parent/'RatioLab'
        installed = self.install(umask=0o002)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(parent.stat().st_mode & 0o777, 0o775)

    def test_install_update_and_uninstall_keep_projects_and_preferences(self):
        projects = self.root/'data/ratiolab/exports/project.stl'
        prefs = self.root/'config/ratiolab/preferenze-ui.json'
        for path in (projects, prefs):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('keep me')
        (self.payload/'version').write_text('one')
        first = self.install()
        self.assertEqual(first.returncode, 0, first.stderr)
        (self.payload/'version').write_text('two')
        second = self.install()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual((self.destination/'version').read_text(), 'two')
        removed = subprocess.run(['sh', str(self.destination/'uninstall.sh')], env=self.environment,
                                 capture_output=True, text=True)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(self.destination.exists())
        self.assertFalse((self.root/'data/applications/local.solidcraft.reducers.desktop').exists())
        for path in (projects, prefs):
            self.assertEqual(path.read_text(), 'keep me')

    def test_unrelated_destination_is_never_overwritten(self):
        self.destination.mkdir()
        sentinel = self.destination/'personal-file'
        sentinel.write_text('keep me')
        (self.destination/'.ratiolab-installation').write_text('another application')
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(sentinel.read_text(), 'keep me')

    def test_failed_runtime_check_preserves_previous_installation(self):
        (self.payload/'version').write_text('working')
        self.assertEqual(self.install().returncode, 0)
        (self.payload/'version').write_text('broken')
        (self.payload/'fail-check').touch()
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual((self.destination/'version').read_text(), 'working')
        self.assertEqual(list(self.root.glob('.ratiolab-install.*')), [])

    def test_projects_inside_application_folder_survive_update_and_removal(self):
        self.assertEqual(self.install().returncode, 0)
        project = self.destination/'my projects'/'keep.stl'
        project.parent.mkdir()
        project.write_text('personal project')
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(project.read_text(), 'personal project')
        removed = subprocess.run(['sh', str(self.destination/'uninstall.sh')], env=self.environment,
                                 capture_output=True, text=True)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse((self.destination/'RatioLab').exists())
        self.assertEqual(project.read_text(), 'personal project')


if __name__ == '__main__':
    unittest.main(verbosity=2)
