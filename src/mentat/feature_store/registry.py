"""Feature registry: CRUD for feature definitions and feature sets."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class FeatureRegistry:
    """CRUD operations for feature definitions and feature sets."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def register_feature(
        self,
        name: str,
        description: str = "",
        data_type: str = "float64",
        source: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Register a new feature definition."""
        feature_id = str(uuid4())
        now = _now_iso()
        self._db.execute_write(
            """INSERT INTO feature_definitions (feature_id, name, version, description, data_type, source, status, created_at, updated_at, metadata_json)
               VALUES (%s, %s, 1, %s, %s, %s, 'active', %s, %s, %s)""",
            (feature_id, name, description, data_type, source, now, now, json.dumps(metadata or {})),
        )
        _try_emit("feature.registered", {"feature_id": feature_id, "name": name})
        return {"feature_id": feature_id, "name": name, "version": 1}

    def get_feature(self, name: str) -> dict[str, Any] | None:
        """Get feature definition by name."""
        rows = self._db.execute(
            "SELECT * FROM feature_definitions WHERE name=%s", (name,)
        )
        if not rows:
            return None
        row = rows[0]
        try:
            row["metadata"] = json.loads(row.pop("metadata_json", "{}"))
        except (json.JSONDecodeError, TypeError):
            row["metadata"] = {}
        return row

    def list_features(self, status: str | None = None, limit: int = 1000) -> list[dict[str, Any]]:
        """List feature definitions."""
        if status:
            rows = self._db.execute(
                "SELECT * FROM feature_definitions WHERE status=%s ORDER BY name LIMIT %s",
                (status, limit),
            )
        else:
            rows = self._db.execute(
                "SELECT * FROM feature_definitions ORDER BY name LIMIT %s",
                (limit,),
            )
        for r in rows:
            try:
                r["metadata"] = json.loads(r.pop("metadata_json", "{}"))
            except (json.JSONDecodeError, TypeError):
                r["metadata"] = {}
        return rows

    def update_feature(self, name: str, **kwargs: Any) -> bool:
        """Update a feature definition. Bumps version."""
        existing = self.get_feature(name)
        if not existing:
            return False
        updates = []
        params: list[Any] = []
        for key in ("description", "data_type", "source", "status"):
            if key in kwargs:
                updates.append(f"{key}=%s")
                params.append(kwargs[key])
        if "metadata" in kwargs:
            updates.append("metadata_json=%s")
            params.append(json.dumps(kwargs["metadata"]))
        updates.append("version=version+1")
        updates.append("updated_at=%s")
        params.append(_now_iso())
        params.append(name)
        self._db.execute_write(
            f"UPDATE feature_definitions SET {', '.join(updates)} WHERE name=%s",
            tuple(params),
        )
        _try_emit("feature.updated", {"name": name})
        return True

    def deprecate_feature(self, name: str) -> bool:
        """Mark a feature as deprecated."""
        result = self.update_feature(name, status="deprecated")
        if result:
            _try_emit("feature.deprecated", {"name": name})
        return result

    # ── Feature Sets ──

    def create_feature_set(
        self,
        name: str,
        feature_names: list[str],
        description: str = "",
    ) -> dict[str, Any]:
        """Create a named feature set."""
        set_id = str(uuid4())
        now = _now_iso()
        # Resolve feature_ids from names
        feature_ids = []
        for fn in feature_names:
            feat = self.get_feature(fn)
            if feat:
                feature_ids.append(feat["feature_id"])
        self._db.execute_write(
            """INSERT INTO feature_sets (set_id, name, description, feature_ids_json, created_at, updated_at)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (set_id, name, description, json.dumps(feature_ids), now, now),
        )
        return {"set_id": set_id, "name": name, "feature_count": len(feature_ids)}

    def get_feature_set(self, name: str) -> dict[str, Any] | None:
        """Get a feature set by name."""
        rows = self._db.execute("SELECT * FROM feature_sets WHERE name=%s", (name,))
        if not rows:
            return None
        row = rows[0]
        try:
            row["feature_ids"] = json.loads(row.pop("feature_ids_json", "[]"))
        except (json.JSONDecodeError, TypeError):
            row["feature_ids"] = []
        return row

    def list_feature_sets(self) -> list[dict[str, Any]]:
        """List all feature sets."""
        rows = self._db.execute("SELECT * FROM feature_sets ORDER BY name")
        for r in rows:
            try:
                r["feature_ids"] = json.loads(r.pop("feature_ids_json", "[]"))
            except (json.JSONDecodeError, TypeError):
                r["feature_ids"] = []
        return rows

    def seed_defaults(self) -> int:
        """Seed default features from FEATURE_NAMES constant."""
        try:
            from mentat.features.pipeline import FEATURE_NAMES
        except ImportError:
            from mentat.features import feature_names as _fn
            FEATURE_NAMES = _fn()

        count = 0
        for name in FEATURE_NAMES:
            existing = self.get_feature(name)
            if not existing:
                self.register_feature(name=name, source="mentat.features.pipeline")
                count += 1
        return count
