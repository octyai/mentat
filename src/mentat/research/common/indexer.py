"""Base class for data indexers that fetch and store market data.

Ported from PMA src/common/indexer.py (MIT license).
"""

from __future__ import annotations

import importlib
import inspect
from abc import ABC, abstractmethod
from pathlib import Path


class Indexer(ABC):
    """Base class for data indexers.

    Subclasses implement ``run()`` to fetch and store data.
    """

    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description

    @abstractmethod
    def run(self) -> None:
        """Execute the indexer to fetch and store data."""
        ...

    @classmethod
    def load(cls, indexer_dir: Path | str | None = None) -> list[type[Indexer]]:
        """Scan directory for Indexer subclass implementations."""
        if indexer_dir is None:
            indexer_dir = Path(__file__).parent.parent / "indexers"
        indexer_dir = Path(indexer_dir)
        if not indexer_dir.exists():
            return []

        indexers: list[type[Indexer]] = []

        for py_file in indexer_dir.glob("**/*.py"):
            if py_file.name.startswith("_"):
                continue

            relative_path = py_file.relative_to(indexer_dir)
            module_parts = relative_path.with_suffix("").parts
            module_name = "mentat.research.indexers." + ".".join(module_parts)
            try:
                module = importlib.import_module(module_name)
            except ImportError:
                continue

            for _, obj in inspect.getmembers(module, inspect.isclass):
                if issubclass(obj, cls) and obj is not cls and not inspect.isabstract(obj):
                    indexers.append(obj)

        return indexers
