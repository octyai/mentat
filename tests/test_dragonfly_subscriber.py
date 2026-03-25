"""Tests for the Dragonfly subscriber (M-PRD-118)."""

from __future__ import annotations

import json
import threading
import time
from unittest.mock import MagicMock, patch

from mentat.api.dragonfly_subscriber import (
    CopytradeHandler,
    CrankStateCache,
    DiscoveryCandidateHandler,
    DragonflySubscriber,
    MarketDiscoveryHandler,
    OrdersHandler,
    RegimeHandler,
    RiskHandler,
    StrategyEventsHandler,
    WalletIntelHandler,
    get_crank_state_cache,
    get_dragonfly_subscriber,
    init_dragonfly_subscriber,
    reset_dragonfly_subscriber,
)
from mentat.api.event_bus import EventBus, EventType, init_event_bus, reset_event_bus


# ---------------------------------------------------------------------------
# CrankStateCache
# ---------------------------------------------------------------------------


def test_cache_regime_round_trip() -> None:
    cache = CrankStateCache()
    assert cache.get_regime() is None
    cache.set_regime({"state": "bull", "confidence": 0.9})
    assert cache.get_regime() == {"state": "bull", "confidence": 0.9}


def test_cache_risk_round_trip() -> None:
    cache = CrankStateCache()
    assert cache.get_risk() is None
    cache.set_risk({"drawdown_pct": 5.2})
    assert cache.get_risk() == {"drawdown_pct": 5.2}


def test_cache_markets_round_trip() -> None:
    cache = CrankStateCache()
    assert cache.get_markets() is None
    cache.set_markets({"venues": ["polymarket", "kalshi"]})
    assert cache.get_markets()["venues"] == ["polymarket", "kalshi"]


def test_cache_copytrade_round_trip() -> None:
    cache = CrankStateCache()
    assert cache.get_copytrade() is None
    cache.set_copytrade({"active": True})
    assert cache.get_copytrade() == {"active": True}


def test_cache_wallet_intel_bounded() -> None:
    cache = CrankStateCache(wallet_intel_maxlen=3)
    for i in range(5):
        cache.append_wallet_intel({"idx": i})
    recent = cache.get_wallet_intel_recent()
    assert len(recent) == 3
    assert recent[0]["idx"] == 2  # oldest kept


def test_cache_to_dict() -> None:
    cache = CrankStateCache()
    cache.set_regime({"state": "bear"})
    cache.set_risk({"drawdown": 10})
    cache.append_wallet_intel({"leader": "0xabc"})
    d = cache.to_dict()
    assert d["regime"] == {"state": "bear"}
    assert d["risk"] == {"drawdown": 10}
    assert d["markets"] is None
    assert d["copytrade"] is None
    assert len(d["wallet_intel_recent"]) == 1
    assert "regime" in d["last_updated"]
    assert "risk" in d["last_updated"]


def test_cache_thread_safety() -> None:
    cache = CrankStateCache()
    errors: list[Exception] = []

    def _write(n: int) -> None:
        try:
            for i in range(100):
                cache.set_regime({"thread": n, "i": i})
                cache.set_risk({"thread": n, "i": i})
                cache.append_wallet_intel({"thread": n, "i": i})
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=_write, args=(t,)) for t in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    assert len(errors) == 0
    # Final state should be consistent
    d = cache.to_dict()
    assert d["regime"] is not None
    assert d["risk"] is not None


# ---------------------------------------------------------------------------
# OrdersHandler
# ---------------------------------------------------------------------------


def test_orders_handler_fill() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_ORDER_FILL})
    handler = OrdersHandler()
    handler.handle({"type": "fill", "trade_id": "t1", "price": 0.65})
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.CRANK_ORDER_FILL
    assert e.payload["trade_id"] == "t1"
    bus.unsubscribe(sub)
    reset_event_bus()


def test_orders_handler_settlement() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_ORDER_SETTLEMENT})
    handler = OrdersHandler()
    handler.handle({"type": "settlement", "trade_id": "t2"})
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.CRANK_ORDER_SETTLEMENT
    assert e.payload["trade_id"] == "t2"
    bus.unsubscribe(sub)
    reset_event_bus()


def test_orders_handler_reject() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_ORDER_REJECT})
    handler = OrdersHandler()
    handler.handle({"type": "reject", "order_id": "o1", "reason": "insufficient_funds"})
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.CRANK_ORDER_REJECT
    assert e.payload["order_id"] == "o1"
    assert e.payload["reason"] == "insufficient_funds"
    bus.unsubscribe(sub)
    reset_event_bus()


def test_orders_handler_unknown_type() -> None:
    handler = OrdersHandler()
    handler.handle({"type": "unknown_thing"})  # should not raise


# ---------------------------------------------------------------------------
# RegimeHandler / RiskHandler
# ---------------------------------------------------------------------------


def test_regime_handler_updates_cache_and_emits() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_REGIME_CHANGED})
    cache = CrankStateCache()
    handler = RegimeHandler(cache)
    handler.handle({"state": "bear", "confidence": 0.85})
    assert cache.get_regime() == {"state": "bear", "confidence": 0.85}
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.CRANK_REGIME_CHANGED
    bus.unsubscribe(sub)
    reset_event_bus()


def test_risk_handler_updates_cache_and_emits() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_RISK_CHANGED})
    cache = CrankStateCache()
    handler = RiskHandler(cache)
    handler.handle({"drawdown_pct": 12.5, "daily_loss": -300})
    assert cache.get_risk() == {"drawdown_pct": 12.5, "daily_loss": -300}
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.CRANK_RISK_CHANGED
    bus.unsubscribe(sub)
    reset_event_bus()


# ---------------------------------------------------------------------------
# Other handlers
# ---------------------------------------------------------------------------


def test_strategy_events_handler() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_STRATEGY_EVENT})
    handler = StrategyEventsHandler()
    handler.handle({"strategy_id": "s1", "signal": "buy"})
    e = sub.get(timeout=1)
    assert e is not None
    assert e.event_type == EventType.CRANK_STRATEGY_EVENT
    bus.unsubscribe(sub)
    reset_event_bus()


def test_wallet_intel_handler() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_WALLET_INTEL})
    cache = CrankStateCache()
    handler = WalletIntelHandler(cache)
    handler.handle({"leader": "0xdef", "action": "buy"})
    assert len(cache.get_wallet_intel_recent()) == 1
    e = sub.get(timeout=1)
    assert e is not None
    bus.unsubscribe(sub)
    reset_event_bus()


def test_market_discovery_handler() -> None:
    reset_event_bus()
    bus = init_event_bus()
    sub = bus.subscribe(filter_types={EventType.CRANK_MARKET_DISCOVERY})
    cache = CrankStateCache()
    handler = MarketDiscoveryHandler(cache)
    handler.handle({"markets": [{"id": "m1"}]})
    assert cache.get_markets() == {"markets": [{"id": "m1"}]}
    e = sub.get(timeout=1)
    assert e is not None
    bus.unsubscribe(sub)
    reset_event_bus()


def test_copytrade_handler() -> None:
    cache = CrankStateCache()
    handler = CopytradeHandler(cache)
    handler.handle({"active": True, "leader": "0x123"})
    assert cache.get_copytrade() == {"active": True, "leader": "0x123"}


# ---------------------------------------------------------------------------
# DragonflySubscriber dispatch
# ---------------------------------------------------------------------------


def test_subscriber_dispatch_routes_to_handler() -> None:
    reset_event_bus()
    init_event_bus()
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    sub._dispatch("crank:regime", json.dumps({"state": "bull"}))
    assert cache.get_regime() == {"state": "bull"}
    stats = sub.get_stats()
    assert stats["messages_received"] == 1
    assert stats["messages_handled"] == 1
    assert stats["per_channel_counts"]["crank:regime"] == 1
    reset_event_bus()


def test_subscriber_dispatch_bad_json() -> None:
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    sub._dispatch("crank:regime", "not-json{{")
    stats = sub.get_stats()
    assert stats["messages_received"] == 1
    assert stats["messages_failed"] == 1
    assert stats["messages_handled"] == 0


def test_subscriber_dispatch_unknown_channel() -> None:
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    sub._dispatch("crank:unknown_channel", json.dumps({"x": 1}))
    stats = sub.get_stats()
    assert stats["messages_failed"] == 1


# ---------------------------------------------------------------------------
# Start / Stop
# ---------------------------------------------------------------------------


def test_subscriber_start_stop_idempotent() -> None:
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    # stop before start should not raise
    sub.stop()
    assert not sub.running
    # start without actual Redis won't crash (daemon thread will hit backoff)
    # but we immediately stop
    sub.stop()


def test_subscriber_stats_defaults() -> None:
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    stats = sub.get_stats()
    assert stats["messages_received"] == 0
    assert stats["messages_handled"] == 0
    assert stats["messages_failed"] == 0
    assert stats["reconnects"] == 0
    assert len(stats["channels"]) == 9


# ---------------------------------------------------------------------------
# Bootstrap snapshots (mocked Redis)
# ---------------------------------------------------------------------------


def test_bootstrap_snapshots_seeds_cache() -> None:
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)

    mock_client = MagicMock()
    mock_client.get.side_effect = lambda key: {
        "crank:regime:snapshot": json.dumps({"state": "sideways"}),
        "crank:risk:snapshot": json.dumps({"drawdown_pct": 2.0}),
        "crank:markets": json.dumps({"venues": ["kalshi"]}),
        "crank:copytrade:state": json.dumps({"active": False}),
        "crank:wallet_intel:recent": json.dumps([{"leader": "0x1"}, {"leader": "0x2"}]),
    }.get(key)

    # Create a mock redis module with Redis.from_url returning our mock_client
    mock_redis_mod = MagicMock()
    mock_redis_mod.Redis.from_url.return_value = mock_client

    import sys
    with patch.dict(sys.modules, {"redis": mock_redis_mod}):
        sub.bootstrap_snapshots()

    assert cache.get_regime() == {"state": "sideways"}
    assert cache.get_risk() == {"drawdown_pct": 2.0}
    assert cache.get_markets() == {"venues": ["kalshi"]}
    assert cache.get_copytrade() == {"active": False}
    assert len(cache.get_wallet_intel_recent()) == 2


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------


def test_singleton_without_url() -> None:
    reset_dragonfly_subscriber()
    with patch.dict("os.environ", {}, clear=False):
        # Remove DRAGONFLY_URL if set
        import os
        os.environ.pop("DRAGONFLY_URL", None)
        result = init_dragonfly_subscriber()
        assert result is None
        assert get_dragonfly_subscriber() is None
        assert get_crank_state_cache() is None


def test_singleton_with_url() -> None:
    reset_dragonfly_subscriber()
    sub = init_dragonfly_subscriber(url="redis://localhost:6379")
    assert sub is not None
    assert get_dragonfly_subscriber() is sub
    assert get_crank_state_cache() is sub.state_cache
    # Idempotent
    sub2 = init_dragonfly_subscriber(url="redis://localhost:6379")
    assert sub2 is sub
    reset_dragonfly_subscriber()
    assert get_dragonfly_subscriber() is None


def test_channel_filtering() -> None:
    reset_dragonfly_subscriber()
    sub = init_dragonfly_subscriber(
        url="redis://localhost:6379",
        channels=["crank:orders", "crank:regime"],
    )
    assert sub is not None
    stats = sub.get_stats()
    assert len(stats["channels"]) == 2
    assert "crank:orders" in stats["channels"]
    assert "crank:regime" in stats["channels"]
    reset_dragonfly_subscriber()


# ---------------------------------------------------------------------------
# DiscoveryCandidateHandler (leader discovery v2)
# ---------------------------------------------------------------------------


def test_discovery_handler_filters_non_sa_tiers() -> None:
    """DiscoveryCandidateHandler ignores tier B/C/unknown candidates."""
    handler = DiscoveryCandidateHandler()
    # These should not spawn any threads
    handler.handle({"tier": "B", "proxy_wallet": "0x1"})
    handler.handle({"tier": "C", "proxy_wallet": "0x2"})
    handler.handle({"tier": "", "proxy_wallet": "0x3"})
    handler.handle({"proxy_wallet": "0x4"})  # missing tier


def test_discovery_handler_dispatches_tier_s() -> None:
    """DiscoveryCandidateHandler spawns scoring thread for tier S."""
    handler = DiscoveryCandidateHandler()
    with patch.object(handler, "_score") as mock_score:
        # Patch Thread to capture the target
        with patch("mentat.api.dragonfly_subscriber.threading.Thread") as MockThread:
            mock_thread_instance = MagicMock()
            MockThread.return_value = mock_thread_instance
            handler.handle({"tier": "S", "proxy_wallet": "0xtest"})
            MockThread.assert_called_once()
            mock_thread_instance.start.assert_called_once()


def test_discovery_handler_dispatches_tier_a() -> None:
    """DiscoveryCandidateHandler spawns scoring thread for tier A."""
    handler = DiscoveryCandidateHandler()
    with patch("mentat.api.dragonfly_subscriber.threading.Thread") as MockThread:
        mock_thread_instance = MagicMock()
        MockThread.return_value = mock_thread_instance
        handler.handle({"tier": "A", "proxy_wallet": "0xtest"})
        MockThread.assert_called_once()
        mock_thread_instance.start.assert_called_once()


def test_discovery_handler_in_subscriber_handler_map() -> None:
    """DiscoveryCandidateHandler is wired in the subscriber handler map."""
    from mentat.api.dragonfly import CH_DISCOVERY_CANDIDATE
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    assert CH_DISCOVERY_CANDIDATE in sub._handlers
    assert isinstance(sub._handlers[CH_DISCOVERY_CANDIDATE], DiscoveryCandidateHandler)


def test_discovery_channel_in_all_channels() -> None:
    """crank:discovery:new_candidate is in ALL_CRANK_CHANNELS."""
    from mentat.api.dragonfly import ALL_CRANK_CHANNELS, CH_DISCOVERY_CANDIDATE
    assert CH_DISCOVERY_CANDIDATE in ALL_CRANK_CHANNELS


def test_discovery_dispatch_routes_correctly() -> None:
    """Full dispatch path: subscriber routes discovery channel to handler."""
    from mentat.api.dragonfly import CH_DISCOVERY_CANDIDATE
    cache = CrankStateCache()
    sub = DragonflySubscriber(url="redis://localhost:6379", state_cache=cache)
    # Dispatch a tier B message — should be handled (handler.handle called) but
    # no thread spawned since tier B is filtered
    sub._dispatch(CH_DISCOVERY_CANDIDATE, json.dumps({"tier": "B", "proxy_wallet": "0x1"}))
    stats = sub.get_stats()
    assert stats["messages_received"] == 1
    assert stats["messages_handled"] == 1
    assert stats["per_channel_counts"][CH_DISCOVERY_CANDIDATE] == 1
