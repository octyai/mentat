# Kalshi-specific analysis pipeline: loader, features, edge model, classification.

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class KalshiMarketMeta:
    """Metadata for a Kalshi market."""
    ticker: str
    title: str = ""
    category: str = ""
    sub_category: str = ""
    expiry_ts_ms: int = 0
    settlement_source: str = ""
    fee_per_contract: float = 0.07  # flat $0.07
    min_tick: float = 0.01  # $0.01

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "title": self.title,
            "category": self.category,
            "sub_category": self.sub_category,
            "expiry_ts_ms": self.expiry_ts_ms,
            "settlement_source": self.settlement_source,
            "fee_per_contract": self.fee_per_contract,
            "min_tick": self.min_tick,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KalshiMarketMeta:
        return cls(
            ticker=data.get("ticker", ""),
            title=data.get("title", ""),
            category=data.get("category", ""),
            sub_category=data.get("sub_category", ""),
            expiry_ts_ms=int(data.get("expiry_ts_ms", 0)),
            settlement_source=data.get("settlement_source", ""),
            fee_per_contract=float(data.get("fee_per_contract", 0.07)),
            min_tick=float(data.get("min_tick", 0.01)),
        )


def load_kalshi_market_meta(path_or_data: Any) -> KalshiMarketMeta:
    """Load KalshiMarketMeta from a file path or dict."""
    import json
    from pathlib import Path
    if isinstance(path_or_data, (str, Path)):
        data = json.loads(Path(path_or_data).read_text())
    else:
        data = path_or_data
    return KalshiMarketMeta.from_dict(data)
