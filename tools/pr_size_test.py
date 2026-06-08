"""Sample module used for exercising GitHub PR behaviour.

This module is intentionally self-contained and has no third-party
dependencies. It implements a handful of small utilities: a token
counter, a tiny in-memory key/value store, a moving-average tracker,
a very small CSV-ish parser, and a couple of toy data classes. The
goal is purely to add a meaningful number of lines of valid Python
to a repository so we can observe how GitHub renders the diff and
how downstream tooling reacts.

Nothing in this file is intended to be used in production. It is
safe to delete at any time.
"""

from __future__ import annotations

import math
import re
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_WINDOW_SIZE = 16
DEFAULT_PRECISION = 6
WORD_PATTERN = re.compile(r"[A-Za-z0-9_']+")


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Point:
    """A 2D point with a couple of convenience helpers."""

    x: float
    y: float

    def distance_to(self, other: "Point") -> float:
        """Return the Euclidean distance to another point."""
        dx = self.x - other.x
        dy = self.y - other.y
        return math.hypot(dx, dy)

    def translated(self, dx: float, dy: float) -> "Point":
        """Return a new point translated by (dx, dy)."""
        return Point(self.x + dx, self.y + dy)


@dataclass
class Rectangle:
    """An axis-aligned rectangle described by two opposite corners."""

    lower_left: Point
    upper_right: Point

    @property
    def width(self) -> float:
        return self.upper_right.x - self.lower_left.x

    @property
    def height(self) -> float:
        return self.upper_right.y - self.lower_left.y

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)

    def contains(self, point: Point) -> bool:
        """Return True if `point` is inside the rectangle (inclusive)."""
        return (
            self.lower_left.x <= point.x <= self.upper_right.x
            and self.lower_left.y <= point.y <= self.upper_right.y
        )


# ---------------------------------------------------------------------------
# Tiny key/value store
# ---------------------------------------------------------------------------


class MemoryStore:
    """A minimal in-memory key/value store with TTL-less semantics.

    The class is deliberately tiny but exposes enough surface area to
    demonstrate dict-like behaviour, iteration, and basic statistics.
    """

    def __init__(self, initial: Optional[Dict[str, str]] = None) -> None:
        self._data: Dict[str, str] = dict(initial or {})
        self._reads = 0
        self._writes = 0

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        self._reads += 1
        return self._data.get(key, default)

    def set(self, key: str, value: str) -> None:
        self._writes += 1
        self._data[key] = value

    def delete(self, key: str) -> bool:
        if key in self._data:
            del self._data[key]
            return True
        return False

    def keys(self) -> Iterator[str]:
        return iter(self._data.keys())

    def items(self) -> Iterator[Tuple[str, str]]:
        return iter(self._data.items())

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: object) -> bool:
        return key in self._data

    def stats(self) -> Dict[str, int]:
        """Return some lightweight runtime stats about the store."""
        return {
            "size": len(self._data),
            "reads": self._reads,
            "writes": self._writes,
        }


# ---------------------------------------------------------------------------
# Moving average tracker
# ---------------------------------------------------------------------------


class MovingAverage:
    """Track a moving average over the most recent N samples."""

    def __init__(self, window_size: int = DEFAULT_WINDOW_SIZE) -> None:
        if window_size <= 0:
            raise ValueError("window_size must be positive")
        self._window_size = window_size
        self._samples: deque[float] = deque(maxlen=window_size)
        self._running_sum = 0.0

    @property
    def window_size(self) -> int:
        return self._window_size

    def add(self, value: float) -> float:
        """Add a sample and return the new moving average."""
        if len(self._samples) == self._window_size:
            self._running_sum -= self._samples[0]
        self._samples.append(value)
        self._running_sum += value
        return self.value

    @property
    def value(self) -> float:
        if not self._samples:
            return 0.0
        return self._running_sum / len(self._samples)

    def reset(self) -> None:
        self._samples.clear()
        self._running_sum = 0.0

    def __len__(self) -> int:
        return len(self._samples)


# ---------------------------------------------------------------------------
# Word counter
# ---------------------------------------------------------------------------


def tokenize(text: str) -> List[str]:
    """Tokenize text into lowercased word-like tokens."""
    return [match.group(0).lower() for match in WORD_PATTERN.finditer(text)]


def top_words(text: str, n: int = 5) -> List[Tuple[str, int]]:
    """Return the `n` most common tokens in `text`, descending."""
    if n < 0:
        raise ValueError("n must be non-negative")
    counts = Counter(tokenize(text))
    return counts.most_common(n)


def word_count(text: str) -> int:
    """Return the total number of tokens in `text`."""
    return len(tokenize(text))


# ---------------------------------------------------------------------------
# Lightweight CSV-ish parser
# ---------------------------------------------------------------------------


def parse_simple_csv(
    text: str, separator: str = ",", strip: bool = True
) -> List[List[str]]:
    """Parse a very simple CSV-style string into rows of fields.

    This intentionally does not handle quoted fields or embedded
    separators — it is a toy parser meant for small, well-formed inputs.
    """
    if not separator:
        raise ValueError("separator must be a non-empty string")
    rows: List[List[str]] = []
    for raw_line in text.splitlines():
        if not raw_line:
            continue
        fields = raw_line.split(separator)
        if strip:
            fields = [field.strip() for field in fields]
        rows.append(fields)
    return rows


# ---------------------------------------------------------------------------
# Functional helpers
# ---------------------------------------------------------------------------


def chunked(items: Iterable, size: int) -> Iterator[List]:
    """Yield successive `size`-element chunks from `items`."""
    if size <= 0:
        raise ValueError("size must be positive")
    chunk: List = []
    for item in items:
        chunk.append(item)
        if len(chunk) == size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def safe_divide(
    numerator: float,
    denominator: float,
    fallback: float = 0.0,
) -> float:
    """Divide two numbers, returning `fallback` when the divisor is zero."""
    if denominator == 0:
        return fallback
    return numerator / denominator


def round_to(value: float, precision: int = DEFAULT_PRECISION) -> float:
    """Round a float to a given precision, defaulting to six places."""
    if precision < 0:
        raise ValueError("precision must be non-negative")
    return round(value, precision)


# ---------------------------------------------------------------------------
# Tiny task pipeline
# ---------------------------------------------------------------------------


@dataclass
class Pipeline:
    """A trivially small pipeline that applies a chain of callables."""

    steps: List[Callable[[object], object]] = field(default_factory=list)

    def add(self, step: Callable[[object], object]) -> "Pipeline":
        self.steps.append(step)
        return self

    def run(self, value: object) -> object:
        current = value
        for step in self.steps:
            current = step(current)
        return current


# ---------------------------------------------------------------------------
# Demo helpers
# ---------------------------------------------------------------------------


def _demo_geometry() -> None:
    a = Point(0.0, 0.0)
    b = Point(3.0, 4.0)
    rect = Rectangle(Point(-1.0, -1.0), Point(5.0, 5.0))
    print(f"distance(a, b) = {a.distance_to(b):.2f}")
    print(f"rect contains b? {rect.contains(b)}")
    print(f"rect area = {rect.area:.2f}")


def _demo_store() -> None:
    store = MemoryStore({"alpha": "1", "beta": "2"})
    store.set("gamma", "3")
    store.delete("alpha")
    print(f"store snapshot: {dict(store.items())}")
    print(f"store stats: {store.stats()}")


def _demo_moving_average() -> None:
    tracker = MovingAverage(window_size=4)
    for sample in (1.0, 2.0, 3.0, 4.0, 5.0):
        tracker.add(sample)
    print(f"moving average value: {round_to(tracker.value, 3)}")


def _demo_text() -> None:
    text = "Quick brown fox. The quick brown dog! A FOX appears."
    print(f"tokens: {tokenize(text)}")
    print(f"top words: {top_words(text, 3)}")
    print(f"total word count: {word_count(text)}")


def _demo_pipeline() -> None:
    pipeline = (
        Pipeline()
        .add(lambda value: value * 2)
        .add(lambda value: value + 1)
        .add(lambda value: f"result={value}")
    )
    print(pipeline.run(5))


def main() -> None:
    """Run all the small demos for visual inspection."""
    print("== geometry ==")
    _demo_geometry()
    print("== store ==")
    _demo_store()
    print("== moving average ==")
    _demo_moving_average()
    print("== text ==")
    _demo_text()
    print("== pipeline ==")
    _demo_pipeline()


if __name__ == "__main__":
    main()
