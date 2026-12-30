# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from project_document import Document
from test_project_document import snapshot
from project_tabs import Tabs


class ProjectTabsTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tabs = Tabs(self.root)

    def test_alias_and_independent_recovery(self):
        first, second = (self.root / name / 'a.json' for name in ('one', 'two'))
        for path in first, second:
            path.parent.mkdir()
            path.touch()
        alias = self.root / 'alias.json'
        alias.hardlink_to(first)
        a = self.tabs.add(Document(snapshot(), first))
        b = self.tabs.add(Document(snapshot(), second))
        self.assertIs(self.tabs.owner(alias), a)
        self.assertIs(self.tabs.owner(second), b)
        for tab in a, b:
            tab.document.record(snapshot('-'))
            tab.store.checkpoint(tab.document)
        self.assertEqual(self.tabs.recoveries(), [])
        b.document.mark_saved(second)
        b.store.checkpoint(b.document)
        self.assertFalse(b.store.session.exists())
        self.assertTrue(a.store.session.exists())
        self.assertTrue(a.document.dirty)
        self.assertEqual(self.tabs.recoveries(), [])
        self.assertEqual(Tabs(self.root).recoveries(), [a.store.session])
        self.tabs.drop(a.document.identity)
        self.assertEqual(self.tabs.recoveries(), [a.store.session])

    def test_resolved_future_path_and_independent_view(self):
        alias = self.root / 'dir'
        alias.symlink_to(self.root, target_is_directory=True)
        a = self.tabs.add(Document(snapshot(), self.root / 'future.json'))
        b = self.tabs.add(Document(snapshot()))
        a.view['stage'] = 2
        self.assertEqual(b.view, {})
        self.assertIs(self.tabs.owner(alias / 'future.json'), a)
        self.assertIsNone(self.tabs.owner(self.root / 'other.json'))

    def test_activation_changes_even_when_document_does_not(self):
        a, b = [self.tabs.add(Document(snapshot())) for _ in range(2)]
        self.assertIsNone(self.tabs.active)
        self.tabs.select(a.document.identity)
        old = self.tabs.stamp()
        self.tabs.select(b.document.identity)
        self.assertIs(self.tabs.select(a.document.identity), a)
        self.assertEqual(self.tabs.stamp()[:2], old[:2])
        self.assertGreater(self.tabs.stamp()[2], old[2])
        a.document.record(snapshot('22'))
        self.assertEqual(self.tabs.stamp()[:2], a.document.token)
        self.tabs.drop(a.document.identity)
        self.assertIsNone(self.tabs.active)
