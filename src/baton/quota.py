"""Machine-wide quota exhaustion and busy models (§8.8; Decisions 0114, 0243).

A route that reports its quota used up (a free route's daily limit, a
subscription's limit) is left out of routing until the quota resets, so the
step re-routes to the next eligible worker instead of trying it again.
Kept in ``~/.baton/quota.yaml`` by profile name, never in a profile file, so
recording one changes no profile hash (as capability states, 0084).

A route whose model is **at capacity** is left out the same way, for
``CAPACITY_WAIT``, under its own key so nobody is told a quota is used up.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

FILE = "quota.yaml"
FORMAT = "baton-quota/1"
#: How long a route whose model is at capacity is left out (0243).
CAPACITY_WAIT = dt.timedelta(minutes=15)
QUOTA, CAPACITY = "profiles", "at_capacity"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def next_reset(now: dt.datetime) -> dt.datetime:
    """The next UTC midnight: when daily request quotas (OpenRouter's free models) reset."""
    return (now + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def load(home: Path, now: dt.datetime | None = None, key: str = QUOTA) -> dict[str, dt.datetime]:
    """Profile -> the time its quota resets (``key=CAPACITY``: its model is tried again), for entries still in the
    future. An unreadable file means none."""
    now = now or _now()
    try:
        raw = yaml.safe_load((Path(home) / FILE).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):  # expected: no or unreadable file means no recorded exhaustion
        return {}
    out: dict[str, dt.datetime] = {}
    for name, until in (raw.get(key) or {}).items():
        try:
            t = dt.datetime.fromisoformat(str(until))
        except ValueError:  # expected: a bad entry is ignored
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
        if t > now:
            out[str(name)] = t
    return out


def record(home: Path, profile: str, now: dt.datetime | None = None, key: str = QUOTA) -> dt.datetime:
    """Record ``profile``'s quota exhausted until the next reset, or its model at capacity for a while; returns that time."""
    now = now or _now()
    until = next_reset(now) if key == QUOTA else now + CAPACITY_WAIT
    found = {k: load(home, now, k) for k in (QUOTA, CAPACITY)}
    found[key][profile] = until
    path = Path(home) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"format": FORMAT, **{k: {n: t.isoformat() for n, t in sorted(v.items())} for k, v in found.items() if v or k == QUOTA}}
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(yaml.safe_dump(body, sort_keys=False), encoding="utf-8")
    tmp.replace(path)
    return until
