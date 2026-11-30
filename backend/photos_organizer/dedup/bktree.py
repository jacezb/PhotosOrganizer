"""BK-tree for fast Hamming-distance search over 64-bit perceptual hashes."""

from __future__ import annotations

from dataclasses import dataclass, field


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


@dataclass
class _Node:
    h: int
    items: list[int]
    children: dict[int, _Node] = field(default_factory=dict)


class BKTree:
    """Metric tree for 64-bit integer hashes under Hamming distance."""

    def __init__(self) -> None:
        self._root: _Node | None = None

    def add(self, item_id: int, h: int) -> None:
        if self._root is None:
            self._root = _Node(h=h, items=[item_id])
            return
        cur = self._root
        while True:
            d = hamming(cur.h, h)
            if d == 0:
                cur.items.append(item_id)
                return
            nxt = cur.children.get(d)
            if nxt is None:
                cur.children[d] = _Node(h=h, items=[item_id])
                return
            cur = nxt

    def query(self, h: int, max_distance: int) -> list[tuple[int, int]]:
        """Return [(item_id, distance)] for all items within max_distance."""
        if self._root is None:
            return []
        out: list[tuple[int, int]] = []
        stack = [self._root]
        while stack:
            node = stack.pop()
            d = hamming(node.h, h)
            if d <= max_distance:
                for iid in node.items:
                    out.append((iid, d))
            lo, hi = d - max_distance, d + max_distance
            for edge_d, child in node.children.items():
                if lo <= edge_d <= hi:
                    stack.append(child)
        return out
