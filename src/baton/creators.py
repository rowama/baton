"""One name per model creator (§8.4; Decision 0239, item 5).

Sources spell some creators differently (``xai`` and ``x-ai``). Compared as
text, two spellings of one company would pass as two vendors, so independence
(``routing.same_at``) compares the names this module gives. The spellings are
shipped data (``defaults/creator-names.yaml``), not code. Recorded identities
are never rewritten: names are resolved only when they are compared.
"""

from __future__ import annotations

from functools import lru_cache

from . import data

FILE = "creator-names.yaml"
FORMAT = "baton-creator-names/1"


@lru_cache(maxsize=1)
def names() -> dict[str, str]:
    """Other spelling -> the one name, both lower case."""
    raw = data.load_yaml(data.path("defaults") / FILE)
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise ValueError(f"{FILE}: expected format {FORMAT}")
    return {str(k).lower(): str(v).lower() for k, v in raw["names"].items()}


def canonical(creator: str | None) -> str | None:
    """The one name for ``creator``; ``None`` when it is unknown."""
    if not creator:
        return None
    low = creator.lower()
    return names().get(low, low)


def canonical_model(model_id: str | None) -> str | None:
    """``model_id`` with its creator part under the one name."""
    if model_id is None:
        return None
    creator, sep, name = model_id.partition("/")
    return f"{canonical(creator)}/{name}" if sep and creator else model_id
