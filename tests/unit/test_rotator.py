"""Tests for the D-001 weighted shuffle rotator.

Key invariants:
  1. Every item appears exactly once per round.
  2. The round ordering is influenced by weight (statistical, not exact).
  3. An empty playlist returns None indefinitely.
  4. Updating the playlist mid-rotation starts a fresh round.
"""

from __future__ import annotations

from collections import Counter

from auramar_player.rotator import PlaylistItem, Rotator, _weighted_shuffle


def _item(asset_id: str, weight: float = 1.0) -> PlaylistItem:
    return PlaylistItem(ad_order_id="order-1", asset_id=asset_id, weight=weight)


# ------------------------------------------------------------------
# Core invariant: each item appears exactly once per round
# ------------------------------------------------------------------


def test_single_item_repeats_each_round() -> None:
    r = Rotator([_item("a")])
    seen = [r.next_item() for _ in range(5)]
    assert all(x is not None and x.asset_id == "a" for x in seen)


def test_all_items_appear_exactly_once_per_round() -> None:
    items = [_item(f"a{i}") for i in range(6)]
    r = Rotator(items)

    for _ in range(10):  # check 10 complete rounds
        seen: set[str] = set()
        for _ in range(len(items)):
            nxt = r.next_item()
            assert nxt is not None
            assert nxt.asset_id not in seen, f"duplicate {nxt.asset_id} in round"
            seen.add(nxt.asset_id)
        assert seen == {it.asset_id for it in items}


def test_empty_playlist_returns_none() -> None:
    r = Rotator([])
    for _ in range(5):
        assert r.next_item() is None


def test_round_number_increments_each_round() -> None:
    items = [_item("a"), _item("b")]
    r = Rotator(items)
    assert r.round_number == 1
    r.next_item()
    r.next_item()  # round 1 exhausted
    r.next_item()  # round 2 starts
    assert r.round_number == 2


# ------------------------------------------------------------------
# Update playlist
# ------------------------------------------------------------------


def test_update_playlist_resets_round() -> None:
    r = Rotator([_item("a"), _item("b")])
    r.next_item()  # consume one item from round 1

    r.update_playlist([_item("x"), _item("y")])
    seen: set[str] = set()
    for _ in range(2):
        nxt = r.next_item()
        assert nxt is not None
        seen.add(nxt.asset_id)
    assert seen == {"x", "y"}


def test_update_to_empty_returns_none() -> None:
    r = Rotator([_item("a")])
    r.update_playlist([])
    assert r.next_item() is None
    assert not r.has_items


# ------------------------------------------------------------------
# Weight distribution (statistical)
# ------------------------------------------------------------------


def test_weighted_shuffle_higher_weight_tends_to_appear_first() -> None:
    """Item with weight=10 should appear first more often than item with weight=1."""
    heavy = _item("heavy", weight=10.0)
    light = _item("light", weight=1.0)
    items = [heavy, light]

    first_counts: Counter[str] = Counter()
    for _ in range(200):
        shuffled = _weighted_shuffle(items)
        first_counts[shuffled[0].asset_id] += 1

    # With w=10 vs w=1, expect heavy to be first ~90% of the time
    heavy_first_pct = first_counts["heavy"] / 200
    assert heavy_first_pct > 0.70, f"heavy first only {heavy_first_pct:.0%} of the time"


def test_equal_weights_balanced_over_many_rounds() -> None:
    """With equal weights, each item should appear first roughly equally."""
    ids = ["a", "b", "c", "d"]
    items = [_item(i, weight=1.0) for i in ids]
    r = Rotator(items)

    first_counts: Counter[str] = Counter()
    rounds = 400
    n = len(items)
    for _ in range(rounds):
        first = r.next_item()
        assert first is not None
        first_counts[first.asset_id] += 1
        # exhaust the round
        for _ in range(n - 1):
            r.next_item()

    # Each item should appear first ≈ 25% of the time; allow wide tolerance
    for asset_id in ids:
        pct = first_counts[asset_id] / rounds
        assert 0.10 < pct < 0.50, f"{asset_id} first {pct:.0%} — unexpectedly skewed"


# ------------------------------------------------------------------
# round_id
# ------------------------------------------------------------------


def test_round_id_format() -> None:
    r = Rotator([_item("a")])
    assert r.round_id == "round-1"
    r.next_item()
    r.next_item()  # starts round 2
    assert r.round_id == "round-2"
