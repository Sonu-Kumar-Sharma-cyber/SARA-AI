"""SARA Working-Time & Deadline Back-Scheduler.

Ported and adapted for SARA (com.sara.desktop) from ITACHI's Planner engine
(https://github.com/techgptoffical/ITACHI, MIT License, commit 63225c27).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, Iterable, List, Optional, Sequence


@dataclass(frozen=True)
class TimeSpan:
    start: datetime
    end: datetime

    @property
    def minutes(self) -> float:
        return max(0.0, (self.end - self.start).total_seconds() / 60.0)


@dataclass(frozen=True)
class SaraRoutine:
    home: time = time(13, 0)
    work_start: time = time(15, 0)
    work_end: time = time(21, 0)


@dataclass(frozen=True)
class ScheduledTask:
    task_id: str
    title: str
    duration_minutes: float
    deadline: Optional[datetime] = None


@dataclass(frozen=True)
class PlannedBlock:
    task_id: str
    title: str
    start: datetime
    end: datetime
    at_risk: bool = False


class SaraWorkTime:
    """Computes real available working spans (routine hours minus busy calendar blocks)."""

    def __init__(self, routine: SaraRoutine, busy: Sequence[TimeSpan] = ()) -> None:
        self.routine = routine
        self.busy = sorted(busy, key=lambda s: s.start)

    def day_free_spans(self, day: date) -> List[TimeSpan]:
        cur = datetime.combine(day, self.routine.work_start)
        end_day = day if self.routine.work_end > self.routine.work_start else (day + timedelta(days=1))
        end = datetime.combine(end_day, self.routine.work_end)
        free: List[TimeSpan] = []
        for b in self.busy:
            if b.end <= cur or b.start >= end:
                continue
            if b.start > cur:
                free.append(TimeSpan(cur, b.start))
            if b.end > cur:
                cur = b.end
        if cur < end:
            free.append(TimeSpan(cur, end))
        return free

    def free_from(self, start_at: datetime, horizon_days: int = 30) -> Iterable[TimeSpan]:
        base = start_at.date()
        for offset in range(horizon_days):
            for span in self.day_free_spans(base + timedelta(days=offset)):
                if span.end > start_at:
                    yield TimeSpan(max(start_at, span.start), span.end)

    def latest_start_before(self, deadline: datetime, needed_minutes: float, lookback_days: int = 30) -> datetime:
        """Latest moment work can start and still finish by `deadline`."""
        rem = float(needed_minutes)
        base = deadline.date()
        for offset in range(lookback_days):
            spans = list(reversed(self.day_free_spans(base - timedelta(days=offset))))
            for span in spans:
                if span.start >= deadline:
                    continue
                eff_end = min(span.end, deadline)
                have = (eff_end - span.start).total_seconds() / 60.0
                if have >= rem:
                    return eff_end - timedelta(minutes=rem)
                rem -= have
        return deadline - timedelta(days=lookback_days)


def plan_day(
    tasks: Sequence[ScheduledTask],
    now: datetime,
    routine: Optional[SaraRoutine] = None,
    busy: Sequence[TimeSpan] = (),
) -> List[PlannedBlock]:
    """Schedule tasks greedily by earliest deadline into real free working spans."""
    wt = SaraWorkTime(routine or SaraRoutine(), busy)
    ordered = sorted(
        tasks,
        key=lambda t: (t.deadline or datetime.max, t.duration_minutes),
    )
    cursor = now
    blocks: List[PlannedBlock] = []
    for task in ordered:
        rem = max(5.0, float(task.duration_minutes))
        first_start: Optional[datetime] = None
        last_end: Optional[datetime] = None
        for span in wt.free_from(cursor):
            if span.minutes <= 0:
                continue
            if first_start is None:
                first_start = span.start
            take = min(rem, span.minutes)
            last_end = span.start + timedelta(minutes=take)
            rem -= take
            cursor = last_end
            if rem <= 0.01:
                break
        if first_start and last_end:
            at_risk = bool(task.deadline and last_end > task.deadline)
            blocks.append(PlannedBlock(task.task_id, task.title, first_start, last_end, at_risk=at_risk))
    return blocks
