# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Orientation cube captions in the browser viewer."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


class WebCubeTests(unittest.TestCase):
    def test_face_edge_and_corner_captions(self):
        node = os.environ.get('RATIOLAB_TEST_NODE') or shutil.which('node') or shutil.which('nodejs')
        if not node:
            self.skipTest('Node.js is required for the browser cube regression')
        script = Path(__file__).with_name('webapp_cube.mjs')
        result = subprocess.run([node, '--experimental-vm-modules', str(script)],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
