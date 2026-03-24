"""Prometheus metrics for Mentat API."""

from __future__ import annotations

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
)

# Dedicated registry (avoids polluting default with process/gc collectors in tests).
REGISTRY = CollectorRegistry()

# -- Request metrics --
REQUEST_LATENCY = Histogram(
    "mentat_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path", "status"],
    registry=REGISTRY,
)
REQUEST_COUNT = Counter(
    "mentat_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
    registry=REGISTRY,
)

# -- SSE --
ACTIVE_SSE_CONNECTIONS = Gauge(
    "mentat_sse_active_connections",
    "Currently active SSE connections",
    registry=REGISTRY,
)

# -- EventBus --
EVENT_BUS_PUBLISHED = Counter(
    "mentat_event_bus_published_total",
    "Total events published to the event bus",
    ["event_type"],
    registry=REGISTRY,
)
EVENT_BUS_SUBSCRIBERS = Gauge(
    "mentat_event_bus_subscribers",
    "Current number of event bus subscribers",
    registry=REGISTRY,
)
EVENT_BUS_DROPPED = Counter(
    "mentat_event_bus_dropped_total",
    "Total events dropped because a subscriber queue was full",
    ["source", "event_type"],
    registry=REGISTRY,
)

# -- Scheduler --
SCHEDULER_JOB_DURATION = Histogram(
    "mentat_scheduler_job_duration_seconds",
    "Scheduler job execution duration in seconds",
    ["job_id"],
    registry=REGISTRY,
)
SCHEDULER_JOB_TOTAL = Counter(
    "mentat_scheduler_job_executions_total",
    "Total scheduler job executions",
    ["job_id", "status"],
    registry=REGISTRY,
)

# -- Training / Retraining --
TRAINING_DURATION = Histogram(
    "mentat_training_duration_seconds",
    "Training pipeline stage duration in seconds",
    ["stage"],
    registry=REGISTRY,
)
RETRAIN_CYCLES = Counter(
    "mentat_retrain_cycles_total",
    "Total retraining cycles completed",
    ["status"],
    registry=REGISTRY,
)

# -- Drift --
DRIFT_ALERTS = Counter(
    "mentat_drift_alerts_total",
    "Total drift alerts raised",
    ["detector_type"],
    registry=REGISTRY,
)

# -- Inference --
INFERENCE_COUNT = Counter(
    "mentat_inference_requests_total",
    "Total inference requests",
    registry=REGISTRY,
)

# -- Models --
MODEL_COUNT = Gauge(
    "mentat_models_loaded",
    "Number of models currently available",
    registry=REGISTRY,
)

# -- Dragonfly Subscriber --
DRAGONFLY_MESSAGES_RECEIVED = Counter(
    "mentat_dragonfly_messages_received_total",
    "Total messages received from Dragonfly channels",
    ["channel"],
    registry=REGISTRY,
)
DRAGONFLY_SUBSCRIBER_RECONNECTS = Counter(
    "mentat_dragonfly_subscriber_reconnects_total",
    "Total Dragonfly subscriber reconnect attempts",
    registry=REGISTRY,
)

# -- Attribution --
ATTRIBUTION_COMPUTED = Counter(
    "mentat_attribution_computed_total",
    "Total trade attributions computed",
    registry=REGISTRY,
)

# -- Rebalancing --
REBALANCE_TOTAL = Counter(
    "mentat_rebalance_total",
    "Total portfolio rebalances triggered",
    ["trigger"],
    registry=REGISTRY,
)
REBALANCE_COOLDOWN_SKIPPED = Counter(
    "mentat_rebalance_cooldown_skipped_total",
    "Rebalance requests skipped due to cooldown",
    registry=REGISTRY,
)
REBALANCE_DURATION_MS = Histogram(
    "mentat_rebalance_duration_ms",
    "Rebalance optimization duration in milliseconds",
    registry=REGISTRY,
)
REBALANCE_WEIGHT_DELTA_AVG = Gauge(
    "mentat_rebalance_weight_delta_avg",
    "Average absolute weight delta from last rebalance",
    registry=REGISTRY,
)
DISCOVERY_CANDIDATES = Counter(
    "mentat_discovery_candidates_total",
    "Total leader candidates discovered",
    registry=REGISTRY,
)
DISCOVERY_NEW_LEADERS = Counter(
    "mentat_discovery_new_leaders_total",
    "Total new leaders discovered and registered",
    registry=REGISTRY,
)

# -- Reputation --
LEADER_REPUTATION_SCORE = Gauge(
    "mentat_leader_reputation_score",
    "Current reputation score for a leader",
    ["leader_address"],
    registry=REGISTRY,
)

# -- Research --
RESEARCH_ANALYSIS_DURATION = Histogram(
    "mentat_research_analysis_duration_seconds",
    "Research analysis execution duration in seconds",
    ["analysis_name"],
    registry=REGISTRY,
)
RESEARCH_ANALYSIS_TOTAL = Counter(
    "mentat_research_analysis_executions_total",
    "Total research analysis executions",
    ["analysis_name", "status"],
    registry=REGISTRY,
)
RESEARCH_INDEXER_DURATION = Histogram(
    "mentat_research_indexer_duration_seconds",
    "Research indexer execution duration in seconds",
    ["indexer_name"],
    registry=REGISTRY,
)
RESEARCH_INDEXER_TOTAL = Counter(
    "mentat_research_indexer_executions_total",
    "Total research indexer executions",
    ["indexer_name", "status"],
    registry=REGISTRY,
)

__all__ = [
    "REGISTRY",
    "REQUEST_LATENCY",
    "REQUEST_COUNT",
    "ACTIVE_SSE_CONNECTIONS",
    "EVENT_BUS_PUBLISHED",
    "EVENT_BUS_SUBSCRIBERS",
    "EVENT_BUS_DROPPED",
    "SCHEDULER_JOB_DURATION",
    "SCHEDULER_JOB_TOTAL",
    "TRAINING_DURATION",
    "RETRAIN_CYCLES",
    "DRIFT_ALERTS",
    "INFERENCE_COUNT",
    "MODEL_COUNT",
    "DRAGONFLY_MESSAGES_RECEIVED",
    "DRAGONFLY_SUBSCRIBER_RECONNECTS",
    "ATTRIBUTION_COMPUTED",
    "REBALANCE_TOTAL",
    "REBALANCE_COOLDOWN_SKIPPED",
    "REBALANCE_DURATION_MS",
    "REBALANCE_WEIGHT_DELTA_AVG",
    "DISCOVERY_CANDIDATES",
    "DISCOVERY_NEW_LEADERS",
    "LEADER_REPUTATION_SCORE",
    "RESEARCH_ANALYSIS_DURATION",
    "RESEARCH_ANALYSIS_TOTAL",
    "RESEARCH_INDEXER_DURATION",
    "RESEARCH_INDEXER_TOTAL",
    "generate_latest",
    "CONTENT_TYPE_LATEST",
]
