from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable


class InvalidCron(ValueError):
    """5 字段 cron 表达式解析失败时抛出。"""


class CronUnreachable(Exception):
    """next_after 在扫描窗口内找不到匹配时抛出。"""


FIELD_RANGES = [
    (0, 59),  # minute
    (0, 23),  # hour
    (1, 31),  # day-of-month
    (1, 12),  # month
    (0, 6),   # day-of-week，0=Sunday
]
FIELD_NAMES = ["minute", "hour", "day_of_month", "month", "day_of_week"]

SCAN_LIMIT = 5000


@dataclass(frozen=True)
class CronExpr:
    minute: frozenset
    hour: frozenset
    day_of_month: frozenset
    month: frozenset
    day_of_week: frozenset
    raw: str

    def matches(self, dt: datetime) -> bool:
        return (
            dt.minute in self.minute
            and dt.hour in self.hour
            and dt.day in self.day_of_month
            and dt.month in self.month
            and _cron_weekday(dt) in self.day_of_week
        )


def parse_cron(expr: str) -> CronExpr:
    if not isinstance(expr, str):
        raise InvalidCron("cron must be a string")
    parts = expr.strip().split()
    if len(parts) != 5:
        raise InvalidCron(f"cron must have 5 fields, got {len(parts)}")
    sets = []
    for i, part in enumerate(parts):
        lo, hi = FIELD_RANGES[i]
        try:
            sets.append(frozenset(parse_field(part, lo, hi)))
        except InvalidCron:
            raise
        except ValueError as exc:
            raise InvalidCron(f"invalid {FIELD_NAMES[i]}: {exc}") from exc
    return CronExpr(
        minute=sets[0],
        hour=sets[1],
        day_of_month=sets[2],
        month=sets[3],
        day_of_week=sets[4],
        raw=expr.strip(),
    )


def parse_field(field: str, lo: int, hi: int) -> Iterable[int]:
    """把单个 cron 字段解析成允许值集合。

    支持：`*`、`整数`、`*/n`、`a-b`、`a,b` 以及它们的组合。
    """
    if not field:
        raise InvalidCron("empty field")
    values: set = set()
    for token in field.split(","):
        token = token.strip()
        if not token:
            raise InvalidCron("empty token in list")
        step = 1
        base = token
        if "/" in token:
            base, step_s = token.split("/", 1)
            try:
                step = int(step_s)
            except ValueError as exc:
                raise InvalidCron(f"step must be integer: {step_s}") from exc

        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            try:
                a_s, b_s = base.split("-", 1)
                a, b = int(a_s), int(b_s)
            except ValueError as exc:
                raise InvalidCron(f"invalid range: {base}") from exc
            if a > b or a < lo or b > hi:
                raise InvalidCron(f"range out of bounds: {base}")
            start, end = a, b
        else:
            try:
                v = int(base)
            except ValueError as exc:
                raise InvalidCron(f"invalid number: {base}") from exc
            if v < lo or v > hi:
                raise InvalidCron(f"value out of range [{lo},{hi}]: {v}")
            start, end = v, v
        values.update(range(start, end + 1, step))
    return values


def next_after(now: datetime, expr: CronExpr) -> datetime:
    """返回严格大于 ``now`` 的下一个匹配时刻。"""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    base = (now.replace(second=0, microsecond=0) + timedelta(minutes=1))
    for i in range(SCAN_LIMIT):
        candidate = base + timedelta(minutes=i)
        if expr.matches(candidate):
            return candidate
    raise CronUnreachable(
        f"no match within {SCAN_LIMIT} minutes for cron '{expr.raw}'"
    )


def _cron_weekday(dt: datetime) -> int:
    # Python: Monday=0..Sunday=6；cron 风格: Sunday=0..Saturday=6
    return (dt.weekday() + 1) % 7
