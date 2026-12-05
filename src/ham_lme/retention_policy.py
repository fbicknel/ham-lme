"""Pure retention scheduling policy; no database or wall-clock access."""
from dataclasses import dataclass
from math import isfinite, log2


@dataclass(frozen=True)
class RetentionPolicy:
    initial_review_interval_days: float = 2
    min_review_interval_days: float = 0.25
    max_review_interval_days: float = 30
    min_positive_interval_days: float = 1
    recovery_window_days: float = 1
    success_multiplier: float = 2.0
    failure_penalty_base: float = 0.8
    review_threshold: float = 0.8
    regular_weight: float = 1.0
    weak_weight: float = 2.0
    due_weight: float = 3.0
    overdue_multiplier_cap: float = 5.0

    def __post_init__(self):
        for name, value in vars(self).items():
            if type(value) not in (int, float) or not isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if not 0 < self.min_review_interval_days <= self.initial_review_interval_days <= self.max_review_interval_days:
            raise ValueError("Invalid review interval bounds")
        if self.min_positive_interval_days < 1 or self.recovery_window_days < 0:
            raise ValueError("Invalid positive interval or recovery window")
        if self.success_multiplier <= 1 or not 0 < self.failure_penalty_base < 1:
            raise ValueError("Invalid interval multipliers")
        if not 0 < self.regular_weight <= self.weak_weight <= self.due_weight or self.overdue_multiplier_cap < 1:
            raise ValueError("Invalid selection weights")
        if not 0 < self.review_threshold < 1:
            raise ValueError("Invalid review threshold")

    def _validate(self, interval, elapsed):
        if not isfinite(interval) or not self.min_review_interval_days <= interval <= self.max_review_interval_days:
            raise ValueError("Invalid review interval")
        if not isfinite(elapsed) or elapsed < 0:
            raise ValueError("Invalid elapsed time")

    def half_life(self, interval):
        self._validate(interval, 0)
        return interval / -log2(self.review_threshold)

    def retention(self, interval, elapsed):
        self._validate(interval, elapsed)
        return self.review_threshold ** (elapsed / interval)

    def due(self, interval, elapsed):
        self._validate(interval, elapsed)
        return elapsed >= interval

    def successful_interval(self, interval, elapsed):
        self._validate(interval, elapsed)
        if elapsed < max(interval, self.min_positive_interval_days):
            return interval
        return min(self.max_review_interval_days,
                   self.success_multiplier * max(interval, elapsed))

    def failed_interval(self, interval, consecutive_failures):
        self._validate(interval, 0)
        if type(consecutive_failures) is not int or consecutive_failures < 1:
            raise ValueError("Expected positive consecutive failure count")
        return max(self.min_review_interval_days,
                   interval * self.failure_penalty_base ** consecutive_failures)
