"""Monotonic, invocation-local study budget."""
from math import isfinite, ceil


class StudyTimer:
    def __init__(self, minutes, now):
        if minutes is not None and (not isfinite(minutes) or minutes <= 0):
            raise ValueError("Study minutes must be finite and positive")
        self.deadline = None if minutes is None else now + minutes * 60

    def exclude(self, seconds):
        if self.deadline is not None:
            self.deadline += seconds

    def expired(self, now):
        return self.deadline is not None and now >= self.deadline

    def label(self, now):
        if self.deadline is None:
            return ""
        seconds = max(0, ceil(self.deadline-now))
        return f"Study {seconds//60}:{seconds%60:02d} | "
