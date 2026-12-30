# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Project identities, activation stamps and recovery ownership, independent of GTK."""
from dataclasses import dataclass, field
from pathlib import Path

from project_document import Document, Store


@dataclass
class Tab:
    document: Document
    store: Store
    number: int
    view: dict = field(default_factory=dict)
    last_valid: dict | None = None

    def title(self, untitled: str) -> str:
        return self.document.path.name if self.document.path else f'{untitled} {self.number}'


class Tabs:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.by_id: dict[str, Tab] = {}
        self.active: Tab | None = None
        self._activation = 0

    def add(self, document: Document) -> Tab:
        if document.identity in self.by_id or (document.path and self.owner(document.path)):
            raise ValueError('Project already open')
        return self._register(document, Store(self.folder))

    def _register(self, document: Document, store: Store) -> Tab:
        # A draft keeps its display number even if an earlier draft is saved
        # or closed. The number is local to the workspace, never persisted.
        used = (t.number for t in self.by_id.values() if not t.document.path)
        tab = Tab(document, store, max(used, default=0) + 1)
        self.by_id[document.identity] = tab
        return tab

    def select(self, key: str) -> Tab:
        self.active = self.by_id[key]
        self._activation += 1
        return self.active

    def replace_active(self, document: Document) -> Tab:
        """Reuse the current slot's recovery session after a protected replacement."""
        if self.active is None:
            raise RuntimeError('No active project')
        previous = self.active
        if document.identity in self.by_id or (
                document.path and self.owner(document.path) not in (None, previous)):
            raise ValueError('Project already open')
        self.drop(previous.document.identity)
        self._register(document, previous.store)
        return self.select(document.identity)

    def drop(self, key: str) -> None:
        if self.by_id.pop(key) is self.active:
            self.active = None

    def stamp(self) -> tuple[str, int, int]:
        if self.active is None:
            raise RuntimeError('No active project')
        return (*self.active.document.token, self._activation)

    def owner(self, path: Path, *, exclude: Tab | None = None) -> Tab | None:
        target = Path(path).resolve()
        for tab in self.by_id.values():
            if tab is exclude:
                continue
            other = tab.document.path
            if other is None:
                continue
            if other.resolve() == target:
                return tab
            try:
                if target.samefile(other):
                    return tab
            except FileNotFoundError:
                # Save As can refer to a destination that does not exist yet.
                continue
        return None

    def recoveries(self) -> list[Path]:
        live = {tab.store.session for tab in self.by_id.values()}
        return sorted(path for path in (self.folder / 'recovery').glob('*.json')
                      if path not in live)
