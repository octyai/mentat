"""Block timestamp resolver for Polymarket blockchain trades.

Resolves block numbers to POSIX timestamps via an in-memory LRU cache
backed by an optional JSON persistence file, so repeated analysis runs
avoid redundant RPC calls.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from mentat.research.common.storage import RESEARCH_DATA_DIR
from mentat.research.indexers.polymarket.models import BlockchainTrade

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# Default cache file location relative to the research data dir.
_DEFAULT_CACHE_PATH = RESEARCH_DATA_DIR / "polymarket" / ".block_timestamps.json"

# Maximum number of block→timestamp mappings held in memory before the
# least-recently-used entry is evicted.  Polygon produces ~1 block/s so
# 100 000 entries ≈ 27 hours of coverage; this is intentionally generous.
_DEFAULT_LRU_MAXSIZE = 100_000


class BlockTimestampResolver:
    """Resolve Polygon block numbers to POSIX timestamps.

    The resolver maintains a two-level cache:

    1. **In-memory LRU** — fast O(1) lookups via ``collections.OrderedDict``
       limited to ``lru_maxsize`` entries.
    2. **Persistent JSON file** — populated from disk at construction time and
       flushed after every ``resolve`` / ``bulk_resolve`` call (when
       ``cache_path`` is set).  This survives process restarts.

    Resolution order for a given block number:

    1. Memory cache hit → return immediately.
    2. Disk cache hit → promote to memory, return.
    3. ``resolve_fn`` call → store in both caches, return.

    Args:
        resolve_fn: Callable that maps a block number to its POSIX timestamp.
            If ``None`` the resolver will attempt to create a
            :class:`~mentat.research.indexers.polymarket.blockchain.PolygonClient`
            on first use (requires web3 and ``POLYGON_RPC`` to be set).
        cache_path: Path to the JSON persistence file.  Pass ``None`` to
            disable disk persistence.
        lru_maxsize: Maximum number of entries kept in the in-memory cache.

    Examples:
        >>> resolver = BlockTimestampResolver(resolve_fn=lambda b: 1_700_000_000)
        >>> resolver.resolve(58_000_000)
        1700000000
    """

    def __init__(
        self,
        resolve_fn: Callable[[int], int] | None = None,
        cache_path: Path | str | None = _DEFAULT_CACHE_PATH,
        lru_maxsize: int = _DEFAULT_LRU_MAXSIZE,
    ) -> None:
        self._resolve_fn: Callable[[int], int] | None = resolve_fn
        self._cache_path: Path | None = Path(cache_path) if cache_path is not None else None
        self._lru_maxsize = lru_maxsize

        # OrderedDict used as an LRU: most-recently-used is at the *end*.
        from collections import OrderedDict

        self._memory: OrderedDict[int, int] = OrderedDict()

        # Disk cache loaded eagerly; if the file is corrupt we warn and
        # continue with an empty in-memory cache rather than raising.
        self._disk: dict[int, int] = {}
        if self._cache_path is not None:
            self._disk = self._load_disk_cache()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def resolve(self, block_number: int) -> int:
        """Return the POSIX timestamp for *block_number*.

        Args:
            block_number: Polygon block number (non-negative integer).

        Returns:
            POSIX timestamp (seconds since Unix epoch) as reported by the
            block header.

        Raises:
            RuntimeError: If no ``resolve_fn`` was provided and web3 /
                ``POLYGON_RPC`` are unavailable.
            ValueError: If *block_number* is negative.
        """
        if block_number < 0:
            raise ValueError(f"block_number must be non-negative, got {block_number!r}")

        # 1. Memory hit
        if block_number in self._memory:
            self._memory.move_to_end(block_number)
            return self._memory[block_number]

        # 2. Disk hit — promote to memory
        if block_number in self._disk:
            ts = self._disk[block_number]
            self._put_memory(block_number, ts)
            return ts

        # 3. Live resolution
        ts = self._fetch(block_number)
        self._put_memory(block_number, ts)
        self._put_disk(block_number, ts)
        return ts

    def bulk_resolve(self, block_numbers: list[int]) -> dict[int, int]:
        """Resolve multiple block numbers, deduplicating RPC calls.

        Args:
            block_numbers: A list of Polygon block numbers.  Duplicates are
                handled transparently — each unique block is fetched at most
                once.

        Returns:
            Mapping of block_number → POSIX timestamp for every block in
            *block_numbers* (including duplicates, using the same timestamp).
        """
        unique = list(dict.fromkeys(block_numbers))  # deduplicate, preserve order
        result: dict[int, int] = {}

        to_fetch: list[int] = []
        for bn in unique:
            if bn in self._memory:
                self._memory.move_to_end(bn)
                result[bn] = self._memory[bn]
            elif bn in self._disk:
                ts = self._disk[bn]
                self._put_memory(bn, ts)
                result[bn] = ts
            else:
                to_fetch.append(bn)

        if to_fetch:
            fetched: dict[int, int] = {}
            for bn in to_fetch:
                ts = self._fetch(bn)
                fetched[bn] = ts
                result[bn] = ts
            # Batch-write to both caches
            for bn, ts in fetched.items():
                self._put_memory(bn, ts)
            self._disk.update(fetched)
            self._flush_disk_cache()

        return {bn: result[bn] for bn in block_numbers}

    def resolve_trades(self, trades: list[BlockchainTrade]) -> list[BlockchainTrade]:
        """Fill in ``timestamp`` for every trade whose timestamp is ``None``.

        Trades whose ``timestamp`` is already set are left unchanged.
        Resolution is performed in a single ``bulk_resolve`` call, so each
        unique block number triggers at most one RPC request.

        Args:
            trades: List of :class:`BlockchainTrade` instances to mutate
                in-place.

        Returns:
            The same list passed in (mutated in-place) for convenience.
        """
        unresolved_blocks = [
            t.block_number for t in trades if t.timestamp is None
        ]

        if not unresolved_blocks:
            return trades

        timestamps = self.bulk_resolve(unresolved_blocks)

        for trade in trades:
            if trade.timestamp is None:
                trade.timestamp = timestamps[trade.block_number]

        return trades

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_resolve_fn(self) -> Callable[[int], int]:
        """Return *resolve_fn*, constructing a PolygonClient if needed.

        web3 is imported lazily here so that the module can be imported in
        environments without web3 installed.

        Raises:
            RuntimeError: If web3 / PolygonClient initialisation fails.
        """
        if self._resolve_fn is not None:
            return self._resolve_fn

        try:
            from mentat.research.indexers.polymarket.blockchain import PolygonClient

            client = PolygonClient()
            self._resolve_fn = client.get_block_timestamp
            return self._resolve_fn
        except Exception as exc:
            raise RuntimeError(
                "No resolve_fn was provided and a PolygonClient could not be "
                "constructed automatically.  Either pass resolve_fn= or ensure "
                "web3 is installed and POLYGON_RPC is set in your environment."
            ) from exc

    def _fetch(self, block_number: int) -> int:
        """Call *resolve_fn* and return the raw timestamp integer."""
        fn = self._get_resolve_fn()
        ts = fn(block_number)
        logger.debug("Resolved block %d → timestamp %d", block_number, ts)
        return int(ts)

    def _put_memory(self, block_number: int, ts: int) -> None:
        """Insert or refresh a memory-cache entry, evicting LRU if full."""
        if block_number in self._memory:
            self._memory.move_to_end(block_number)
        else:
            self._memory[block_number] = ts
            self._memory.move_to_end(block_number)
            if len(self._memory) > self._lru_maxsize:
                self._memory.popitem(last=False)

    # ------------------------------------------------------------------
    # Disk cache I/O
    # ------------------------------------------------------------------

    def _load_disk_cache(self) -> dict[int, int]:
        """Read the JSON cache file, returning an empty dict on any error."""
        assert self._cache_path is not None  # narrowing for type checker
        if not self._cache_path.exists():
            return {}
        try:
            raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
            # Keys are stored as strings in JSON; convert back to int.
            result = {int(k): int(v) for k, v in raw.items()}
            logger.debug(
                "Loaded %d cached block timestamps from %s",
                len(result),
                self._cache_path,
            )
            return result
        except Exception as exc:
            logger.warning(
                "Could not read block timestamp cache at %s (%s); starting fresh.",
                self._cache_path,
                exc,
            )
            return {}

    def _put_disk(self, block_number: int, ts: int) -> None:
        """Add a single entry to the disk cache and flush."""
        if self._cache_path is None:
            return
        self._disk[block_number] = ts
        self._flush_disk_cache()

    def _flush_disk_cache(self) -> None:
        """Atomically write the in-memory disk cache to the JSON file."""
        if self._cache_path is None or not self._disk:
            return
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            # JSON keys must be strings.
            serialisable = {str(k): v for k, v in self._disk.items()}
            tmp = self._cache_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(serialisable), encoding="utf-8")
            tmp.replace(self._cache_path)
        except Exception as exc:
            logger.warning(
                "Could not persist block timestamp cache to %s: %s",
                self._cache_path,
                exc,
            )
