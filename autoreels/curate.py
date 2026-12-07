"""Picking and ordering shots without AI (and pre-filtering before AI)."""

from __future__ import annotations

import math
import random
import re

from .bank import Bank, Item


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-zà-ú0-9]+", text.lower()))


def vibe_score(item: Item, vibe: str) -> float:
    """Keyword overlap between the vibe text and the item's tags/description/path."""
    if not vibe:
        return 0.0
    want = _words(vibe)
    have = _words(" ".join(item.tags) + " " + item.description + " " + item.path)
    return float(len(want & have))


def candidates(bank: Bank, vibe: str = "", allow_reuse: bool = False, exclude: set[str] | None = None,
               limit: int | None = None, rng: random.Random | None = None) -> list[Item]:
    rng = rng or random.Random()
    exclude = exclude or set()
    pool = [it for it in bank.items.values()
            if it.path not in exclude and (allow_reuse or it.path not in bank.used)]
    # vibe match first, then random; small jitter so ties shuffle
    pool.sort(key=lambda it: (vibe_score(it, vibe) + rng.random() * 0.5), reverse=True)
    return pool[:limit] if limit else pool


def _dist(a: Item, b: Item) -> float:
    dh = min(abs(a.hue - b.hue), 1 - abs(a.hue - b.hue)) * 2  # circular, 0..1
    return math.sqrt(dh ** 2 * max(a.saturation, b.saturation)
                     + (a.brightness - b.brightness) ** 2
                     + (a.saturation - b.saturation) ** 2)


def order(items: list[Item], mode: str = "flow", rng: random.Random | None = None) -> list[Item]:
    """flow: smooth colour/brightness transitions; contrast: maximise jumps; random: shuffle."""
    rng = rng or random.Random()
    items = list(items)
    if mode == "random" or len(items) < 3:
        rng.shuffle(items)
        return items
    # start from the darkest shot so the reel "opens up"
    rest = sorted(items, key=lambda it: it.brightness)
    seq = [rest.pop(0)]
    pick = min if mode == "flow" else max
    while rest:
        nxt = pick(rest, key=lambda it: _dist(seq[-1], it))
        rest.remove(nxt)
        seq.append(nxt)
    return seq


def select(bank: Bank, n: int, vibe: str = "", mode: str = "flow", allow_reuse: bool = False,
           exclude: set[str] | None = None, rng: random.Random | None = None) -> list[Item]:
    pool = candidates(bank, vibe, allow_reuse, exclude, rng=rng)
    if len(pool) < n:
        raise SystemExit(f"Only {len(pool)} unused shots left for {n} cuts. "
                         "Add photos, shorten --duration or pass --allow-reuse.")
    return order(pool[:n], mode, rng)
