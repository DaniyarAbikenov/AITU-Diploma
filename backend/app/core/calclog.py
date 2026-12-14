"""Calculation log (development only): the steps a number was computed by, as a tree.

A calculation calls `step(...)` for a leaf and `with group(...)` for a step made of steps. Nothing is recorded unless
a caller opened `collect(...)` in the same context (contextvars: one request, one log, threads and tasks do not share
it); without it every call returns at once and nothing is kept. The log lives only in the response that asked for it
(`?log=1`, outside production): it is never written to the server log and never stored.

Step: {name, output, inputs, source, rules, fx, note, ms, steps}
  inputs: {key: {value, source}}; source is one of SOURCES (where the value comes from)
  output: what the step produced; money is in tenge (major units), as the screens show it
"""
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, datetime
from fractions import Fraction

# where a value comes from
SOURCES = ("statement", "manual", "detected", "confirmed", "default", "system", "rate", "computed")

_current: ContextVar["CalcLog | None"] = ContextVar("calclog", default=None)


def clean(v):
    """Plain JSON: dates as ISO text, fractions as floats, containers recursively."""
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, Fraction):
        return float(v)
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [clean(x) for x in v]
    return v


def inp(value, source: str = "computed") -> dict:
    """One input with its source."""
    return {"value": value, "source": source}


@dataclass
class CalcLog:
    meta: dict
    steps: list[dict] = field(default_factory=list)
    _stack: list[list[dict]] = field(default_factory=list)
    _started: float = field(default_factory=time.perf_counter)

    def __post_init__(self):
        self._stack.append(self.steps)

    def add(self, node: dict) -> dict:
        self._stack[-1].append(node)
        return node

    def tree(self) -> dict:
        return clean({**self.meta, "ms": round((time.perf_counter() - self._started) * 1000, 2), "steps": self.steps})

    def last(self, name: str | None = None) -> dict | None:
        """The last top-level step (with `name`: the last top-level step of that name)."""
        return next((s for s in reversed(self.steps) if name is None or s["name"] == name), None)


def on() -> bool:
    """Whether a log is being collected: guard costly input lists with it."""
    return _current.get() is not None


def _node(name: str, output, inputs, source, rules, fx, note) -> dict:
    n: dict = {"name": name}
    if output is not None:
        n["output"] = output
    if inputs:
        n["inputs"] = inputs
    if source:
        n["source"] = source
    if rules:
        n["rules"] = rules
    if fx:
        n["fx"] = fx
    if note:
        n["note"] = note
    return n


def step(name: str, output=None, *, inputs: dict | None = None, source: str | None = None,
         rules: list | None = None, fx: dict | None = None, note: str | None = None) -> None:
    log = _current.get()
    if log is None:
        return
    log.add(_node(name, output, inputs, source, rules, fx, note))


class _Off:
    """What `group` yields when no log is collected: setting the output does nothing."""

    def __setitem__(self, key, value):
        pass


_OFF = _Off()


@contextmanager
def group(name: str, *, inputs: dict | None = None, source: str | None = None, rules: list | None = None,
          fx: dict | None = None, note: str | None = None) -> Iterator[dict]:
    """A step made of steps; set `node["output"]` inside the block. Its duration is recorded."""
    log = _current.get()
    if log is None:
        yield _OFF  # type: ignore[misc]
        return
    node = log.add(_node(name, None, inputs, source, rules, fx, note))
    node["steps"] = []
    log._stack.append(node["steps"])
    started = time.perf_counter()
    try:
        yield node
    finally:
        node["ms"] = round((time.perf_counter() - started) * 1000, 2)
        log._stack.pop()


@contextmanager
def collect(**meta) -> Iterator[CalcLog]:
    """Turns the log on for the code inside the block; the log is what the block yields."""
    log = CalcLog(meta)
    token = _current.set(log)
    try:
        yield log
    finally:
        _current.reset(token)
