"""In-memory hierarchical menu context independent of rendering and actions."""

from dataclasses import dataclass, field


@dataclass
class MenuNavigation:
    """Remember the current path and last selection in each visited menu.

    One instance lives for the lifetime of the menu launcher, including
    transitions into and out of examination curses sessions.
    """
    path: list[str] = field(default_factory=lambda: ["main"])
    positions: dict[tuple[str, ...], str] = field(default_factory=dict)

    @property
    def current(self):
        return self.path[-1]

    @property
    def selected(self):
        return self.positions.get(tuple(self.path))

    def remember(self, key):
        self.positions[tuple(self.path)] = key

    def enter(self, key):
        self.remember(key)
        self.path.append(key)

    def back(self):
        """Return False at the root; otherwise unwind exactly one level."""
        if len(self.path) == 1:
            return False
        self.path.pop()
        return True


def collect_steps(*steps):
    """Collect a staged workflow; None backs up exactly one step.

    Each step receives the earlier answers and its own previous answer.
    Keep prior answers while moving backwards, but never commit anything
    until all steps have completed. Empty strings can be valid answers.
    """
    values = [None] * len(steps)
    index = 0
    while index < len(steps):
        answer = steps[index](tuple(values[:index]), values[index])
        if answer is None:
            if index == 0:
                return None
            index -= 1
        else:
            values[index] = answer
            index += 1
    return tuple(values)
