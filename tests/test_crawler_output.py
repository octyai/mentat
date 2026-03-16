# Tests for mentat.polymarket.crawler_output — Dragonfly publisher.
#
# These tests validate the CrawlerPublisher logic without a real Dragonfly.
# We mock the redis client to verify key writes and pub/sub calls.

from unittest.mock import MagicMock, patch

import pytest

from mentat.polymarket.crawler_output import CrawlerPublisher


@pytest.fixture
def publisher():
    """Publisher with a mocked redis client."""
    p = CrawlerPublisher()
    p._client = MagicMock()
    return p


# ── Connection ────────────────────────────────────────────────────────


def test_no_connection_without_url():
    p = CrawlerPublisher()
    assert not p.connected


def test_connected_when_client_set(publisher):
    assert publisher.connected


# ── publish_candidates ────────────────────────────────────────────────


def test_publish_candidates_calls_set(publisher):
    candidates = [{"wallet": "0x1", "pnl_usd": 50000}]
    result = publisher.publish_candidates(candidates)
    assert result is True
    publisher._client.set.assert_called_once()
    call_args = publisher._client.set.call_args
    assert call_args[0][0] == "crank:crawler:candidates"
    assert "0x1" in call_args[0][1]  # JSON payload contains wallet


def test_publish_candidates_with_ttl(publisher):
    publisher.publish_candidates([{"wallet": "0x1"}])
    call_kwargs = publisher._client.set.call_args
    assert call_kwargs[1]["ex"] == 7200  # default TTL


def test_publish_candidates_no_client():
    p = CrawlerPublisher()
    result = p.publish_candidates([{"wallet": "0x1"}])
    assert result is False


def test_publish_candidates_handles_error(publisher):
    publisher._client.set.side_effect = Exception("connection lost")
    result = publisher.publish_candidates([{"wallet": "0x1"}])
    assert result is False


# ── publish_pipeline_status ───────────────────────────────────────────


def test_publish_pipeline_status_calls_set(publisher):
    status = {"status": "idle", "candidates_evaluated": 100}
    result = publisher.publish_pipeline_status(status)
    assert result is True
    publisher._client.set.assert_called_once()
    assert publisher._client.set.call_args[0][0] == "crank:crawler:pipeline_status"


def test_publish_pipeline_status_no_client():
    p = CrawlerPublisher()
    result = p.publish_pipeline_status({"status": "idle"})
    assert result is False


# ── notify_updated ────────────────────────────────────────────────────


def test_notify_updated_publishes(publisher):
    publisher.notify_updated()
    publisher._client.publish.assert_called_once_with("crank:crawler:updated", "")


def test_notify_updated_no_client():
    p = CrawlerPublisher()
    p.notify_updated()  # should not raise


def test_notify_updated_handles_error(publisher):
    publisher._client.publish.side_effect = Exception("network error")
    publisher.notify_updated()  # should not raise


# ── publish_all ───────────────────────────────────────────────────────


def test_publish_all_calls_all_three(publisher):
    publisher.publish_all([{"wallet": "0x1"}], {"status": "idle"})
    assert publisher._client.set.call_count == 2
    publisher._client.publish.assert_called_once()


# ── close ─────────────────────────────────────────────────────────────


def test_close_clears_client(publisher):
    publisher.close()
    assert publisher._client is None
    assert not publisher.connected


def test_close_handles_error():
    p = CrawlerPublisher()
    p._client = MagicMock()
    p._client.close.side_effect = Exception("already closed")
    p.close()  # should not raise
    assert p._client is None


# ── Custom keys ───────────────────────────────────────────────────────


def test_custom_keys():
    p = CrawlerPublisher(
        candidates_key="custom:cand",
        pipeline_key="custom:pipe",
        update_channel="custom:ch",
        ttl_secs=3600,
    )
    p._client = MagicMock()
    p.publish_candidates([{"w": 1}])
    assert p._client.set.call_args[0][0] == "custom:cand"
    assert p._client.set.call_args[1]["ex"] == 3600
