"""D-001: Weighted shuffle rotation without replacement within a round.

Algorithm: Efraimidis-Spirakis.
Each item receives key = u^(1/w), u ~ Uniform(0,1), w = weight.
Descending sort by key produces a random permutation where selection probability
is proportional to weight, and every item appears exactly once per round.

Reference: Efraimidis & Spirakis, "Weighted random sampling with a reservoir"
(Information Processing Letters 97, 2006).
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class PlaylistItem:
    ad_order_id: str
    asset_id: str
    weight: float


class Rotator:
    """Round-based weighted rotator implementing D-001.

    Invariant: every item in the playlist appears exactly once per round.
    """

    def __init__(self, items: list[PlaylistItem]) -> None:
        self._items: list[PlaylistItem] = []
        self._queue: list[PlaylistItem] = []
        self._round_number: int = 0
        self.update_playlist(items)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def update_playlist(self, items: list[PlaylistItem]) -> None:
        """Replace the playlist.  Current round is discarded; new one starts immediately."""
        self._items = list(items)
        self._queue = []
        if self._items:
            self._start_new_round()

    def next_item(self) -> PlaylistItem | None:
        """Return the next asset to play, or None when the playlist is empty."""
        if not self._items:
            return None
        if not self._queue:
            self._start_new_round()
        return self._queue.pop(0)

    @property
    def round_number(self) -> int:
        return self._round_number

    @property
    def round_id(self) -> str:
        return f"round-{self._round_number}"

    @property
    def has_items(self) -> bool:
        return bool(self._items)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _start_new_round(self) -> None:
        self._round_number += 1
        self._queue = _weighted_shuffle(self._items)


def _weighted_shuffle(items: list[PlaylistItem]) -> list[PlaylistItem]:
    """Return a copy of items in weighted-random order (Efraimidis-Spirakis)."""
    if not items:
        return []
    keyed = [
        (random.random() ** (1.0 / max(item.weight, 1e-9)), item)
        for item in items
    ]
    keyed.sort(key=lambda t: t[0], reverse=True)
    return [item for _, item in keyed]
