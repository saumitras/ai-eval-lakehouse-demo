from __future__ import annotations
import json
from kafka import KafkaProducer
from evallakehouse.config.settings import get_settings, KafkaConfig
from evallakehouse.trace_capture.models import TraceEvent


class TraceEmitter:
    def __init__(self, kafka_config: KafkaConfig | None = None):
        cfg = kafka_config or get_settings().kafka
        self._producer = KafkaProducer(
            bootstrap_servers=cfg.bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode(),
            key_serializer=lambda k: k.encode() if k else None,
            acks="all",
            retries=3,
        )
        self._topic_traces = cfg.topic_traces
        self._topic_metrics = cfg.topic_metrics

    def emit_trace(self, event: TraceEvent):
        self._producer.send(
            self._topic_traces,
            key=event.run_id,
            value=event.to_dict(),
        )

    def emit_metric(self, run_id: str, case_id: str, step_id: int,
                    metric_name: str, metric_value: float):
        self._producer.send(
            self._topic_metrics,
            key=run_id,
            value={
                "run_id": run_id,
                "case_id": case_id,
                "step_id": step_id,
                "metric_name": metric_name,
                "metric_value": metric_value,
            },
        )

    def flush(self):
        self._producer.flush()

    def close(self):
        self._producer.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.flush()
        self.close()
