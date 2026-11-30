import random
import time

from photos_organizer.dedup.bktree import BKTree, hamming


def test_bktree_exact_and_radius() -> None:
    tree = BKTree()
    base = 0xAAAAAAAAAAAAAAAA
    near = base ^ 0b111  # distance 3
    far = base ^ 0xFFFF  # distance 16
    tree.add(1, base)
    tree.add(2, base)
    tree.add(3, near)
    tree.add(4, far)

    hits = sorted(tree.query(base, 6))
    assert hits == [(1, 0), (2, 0), (3, 3)]
    assert hamming(base, far) == 16


def test_bktree_100k_performance() -> None:
    rng = random.Random(42)
    tree = BKTree()
    hashes = [rng.getrandbits(64) for _ in range(100_000)]
    for i, h in enumerate(hashes):
        tree.add(i, h)
    t0 = time.perf_counter()
    for q in hashes[:50]:
        tree.query(q, 6)
    elapsed = time.perf_counter() - t0
    assert elapsed < 2.0, f"BK-tree 50 queries over 100k items took {elapsed:.2f}s"
