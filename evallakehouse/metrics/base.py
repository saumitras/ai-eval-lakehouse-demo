from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class MetricResult:
    metric_name: str
    metric_value: float
    reason: str = ""


class BaseMetric(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def compute(self, response: str, case_context: dict) -> MetricResult: ...
