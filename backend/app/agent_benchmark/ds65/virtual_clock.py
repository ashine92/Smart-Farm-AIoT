"""One consistent virtual time per DS65 case (2026-12-20, owner decision on DS15).

Fixtures are written at ``context_fixture.reference_time`` (e.g. 2026-12-15T08:00+07:00). Shifting every fixture
timestamp to the moment the replay happens to run (the earlier ``time_rebase``) moved the local time of day as
well: a "sáng nay" forecast for 08:00 became 18:37. Here the clock is moved instead: during one case, wall-clock
reads in the capture process start at the fixture's reference_time and then advance in real time. "Hôm nay",
"sáng nay", dates and data age ("46 giờ trước") are all interpreted from that same instant, and fixtures are
replayed unshifted.

Scope: the capture process only (``python -m app.agent_benchmark.ds65 ... capture``), never the API server.
Patched: ``datetime.datetime`` / ``datetime.date`` (now, utcnow, today) and ``time.time`` / ``time.time_ns``,
in the stdlib modules and in already-imported modules that hold those names. Monotonic/perf counters (budgets,
timeouts, latency) are real. ``isinstance`` checks keep accepting real datetimes. Everything is restored on exit.
"""
from __future__ import annotations

import datetime as _dt
import sys
import time as _time

_REAL_DATETIME = _dt.datetime
_REAL_DATE = _dt.date
_REAL_TIME = _time.time
_REAL_TIME_NS = _time.time_ns


class _DatetimeMeta(type):
    def __instancecheck__(cls, obj):
        return isinstance(obj, _REAL_DATETIME)

    def __subclasscheck__(cls, sub):
        return issubclass(sub, _REAL_DATETIME)


class _DateMeta(type):
    def __instancecheck__(cls, obj):
        return isinstance(obj, _REAL_DATE)

    def __subclasscheck__(cls, sub):
        return issubclass(sub, _REAL_DATE)


class VirtualClock:
    """Context manager: wall clock = real clock + (reference - real start)."""

    def __init__(self, reference: _REAL_DATETIME):
        if reference.tzinfo is None:
            raise ValueError('reference_time must be timezone-aware')
        self.reference = reference
        self.offset = _REAL_DATETIME.now(reference.tzinfo) - reference  # subtract from real now
        self._saved: list[tuple[object, str, object]] = []

    # -- clock -------------------------------------------------------------------------------------------
    def time(self) -> float:
        return _REAL_TIME() - self.offset.total_seconds()

    def time_ns(self) -> int:
        return _REAL_TIME_NS() - int(self.offset.total_seconds() * 1_000_000_000)

    def describe(self) -> dict:
        return {'mode': 'virtual_clock', 'reference_time': self.reference.isoformat(),
                'offset_seconds': -round(self.offset.total_seconds(), 3)}

    # -- patching ----------------------------------------------------------------------------------------
    def _set(self, obj, attr, value):
        self._saved.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    def __enter__(self):
        clock = self

        class VirtualDatetime(_REAL_DATETIME, metaclass=_DatetimeMeta):
            @classmethod
            def now(cls, tz=None):
                return _REAL_DATETIME.now(tz) - clock.offset

            @classmethod
            def utcnow(cls):
                return _REAL_DATETIME.utcnow() - clock.offset

            @classmethod
            def today(cls):
                return _REAL_DATETIME.now() - clock.offset

        class VirtualDate(_REAL_DATE, metaclass=_DateMeta):
            @classmethod
            def today(cls):
                return (_REAL_DATETIME.now(clock.reference.tzinfo) - clock.offset).date()

        self.datetime_class, self.date_class = VirtualDatetime, VirtualDate
        self._set(_dt, 'datetime', VirtualDatetime)
        self._set(_dt, 'date', VirtualDate)
        self._set(_time, 'time', self.time)
        self._set(_time, 'time_ns', self.time_ns)
        for name, module in list(sys.modules.items()):
            if module is None or not name.startswith('app.') or name.startswith('app.agent_benchmark.ds65.virtual_clock'):
                continue
            namespace = getattr(module, '__dict__', {})
            for attr, value in list(namespace.items()):
                if value is _REAL_DATETIME:
                    self._set(module, attr, VirtualDatetime)
                elif value is _REAL_DATE:
                    self._set(module, attr, VirtualDate)
                elif value is _REAL_TIME:
                    self._set(module, attr, self.time)
        return self

    def __exit__(self, *exc):
        for obj, attr, value in reversed(self._saved):
            setattr(obj, attr, value)
        self._saved.clear()
        # Modules first imported inside the case bound the virtual classes at import time; point them back.
        swap = {id(self.datetime_class): _REAL_DATETIME, id(self.date_class): _REAL_DATE}
        for name, module in list(sys.modules.items()):
            if module is None or not name.startswith('app.'):
                continue
            namespace = getattr(module, '__dict__', {})
            for attr, value in list(namespace.items()):
                if id(value) in swap:
                    setattr(module, attr, swap[id(value)])
                elif getattr(value, '__self__', None) is self and getattr(value, '__name__', '') in ('time', 'time_ns'):
                    setattr(module, attr, _REAL_TIME if value.__name__ == 'time' else _REAL_TIME_NS)
        return False
