"""A recipe's role renames (§5.1, §8.6; Decisions 0213 Q5, 0214).

A role may say ``renamed_from: <old role>``. A recipe id's **aliases** are the union of those declarations over every
vendored version, followed in version order, so ``a -> b`` in one version and ``b -> c`` in a later one resolve ``a``
to ``c``. Old pins, bindings and run logs resolve through them permanently; nothing is rewritten. One old name that
leads to two different current roles is **ambiguous**: it resolves to nothing, and the caller reports
``role.ambiguous_rename`` with the candidates instead of guessing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .packet import EngineError


@dataclass
class Aliases:
    """Old role name -> the current names it leads to (one, or several when ambiguous)."""

    to: dict[str, set[str]] = field(default_factory=dict)

    def resolve(self, role: str) -> str | None:
        """The current name of ``role``: itself when it was never renamed, ``None`` when ambiguous."""
        found = self.to.get(role)
        if not found:
            return role
        return next(iter(found)) if len(found) == 1 else None

    def candidates(self, role: str) -> list[str]:
        return sorted(self.to.get(role) or {role})

    def names_of(self, role: str) -> set[str]:
        """``role`` and every earlier name that resolves to it unambiguously."""
        return {role} | {old for old, to in self.to.items() if to == {role}}

    def in_version(self, role: str, declared: Iterable[str]) -> str | None:
        """The name one version (whose roles are ``declared``) uses for ``role``: ``role`` itself when that version
        declares it, else the name it has there among its aliases' (an earlier or a later one: a workstream may be
        pinned to a version before the rename), else its current name; ``None`` when ambiguous."""
        names = set(declared)
        if role in names:
            return role
        cur = self.resolve(role)
        if cur is None:
            return None
        here = sorted(self.names_of(cur) & names)
        return here[0] if len(here) == 1 else cur

    def require(self, role: str, where: str) -> str:
        """``resolve``, or ``EngineError role.ambiguous_rename`` naming the candidates."""
        cur = self.resolve(role)
        if cur is None:
            raise EngineError("role.ambiguous_rename", f"{where}: {role!r} was renamed to more than one role "
                                                       f"({', '.join(self.candidates(role))}); name the one you mean")
        return cur


def aliases(recipes: Iterable[Any]) -> Aliases:
    """The aliases of one recipe id over its versions (``Recipe`` objects, any order)."""
    direct: dict[str, set[str]] = {}
    for r in sorted(recipes, key=lambda r: r.version):
        for e in (*r.project_inputs, *r.project_outputs):
            for old in e.renamed_from:
                if old != e.role:
                    direct.setdefault(old, set()).add(e.role)

    def follow(name: str, seen: frozenset[str]) -> set[str]:
        nxt = direct.get(name)
        if not nxt or name in seen:
            return {name}
        out: set[str] = set()
        for n in nxt:
            out |= follow(n, seen | {name})
        return out

    return Aliases({old: follow(old, frozenset()) for old in direct})
