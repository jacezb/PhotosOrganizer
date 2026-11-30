"""Index asset descriptions into sqlite-vec and FTS5, and run hybrid RRF search."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Asset, Description
from photos_organizer.search.descriptions import ensure_descriptions
from photos_organizer.search.embedder import Embedder, pack_vector


def index_descriptions(
    engine: Engine,
    sf: sessionmaker[Session],
    embedder: Embedder,
    *,
    batch_size: int = 64,
) -> int:
    """Ensure descriptions exist for all assets and index them into vec_descriptions & fts_descriptions."""
    ensure_descriptions(sf)
    with sf() as s:
        rows = s.query(Description.asset_id, Description.text).order_by(Description.asset_id).all()
    if not rows:
        return 0

    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        vecs = embedder.embed([txt for _, txt in chunk])
        with engine.begin() as conn:
            for (aid, txt), vec in zip(chunk, vecs, strict=True):
                conn.execute(text("DELETE FROM vec_descriptions WHERE asset_id = :id"), {"id": aid})
                conn.execute(
                    text("INSERT INTO vec_descriptions(asset_id, embedding) VALUES (:id, :v)"),
                    {"id": aid, "v": pack_vector(vec)},
                )
                conn.execute(text("DELETE FROM fts_descriptions WHERE rowid = :id"), {"id": aid})
                conn.execute(
                    text("INSERT INTO fts_descriptions(rowid, text) VALUES (:id, :t)"),
                    {"id": aid, "t": txt},
                )
    return len(rows)


def hybrid_search(
    engine: Engine,
    sf: sessionmaker[Session],
    embedder: Embedder,
    query: str,
    *,
    limit: int = 60,
    country: str | None = None,
    city: str | None = None,
    media_kind: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> list[dict[str, object]]:
    """Combine vector KNN and FTS5 BM25 via Reciprocal Rank Fusion (RRF), then filter."""
    q_clean = query.strip()
    if not q_clean:
        return []

    q_vec = pack_vector(embedder.embed([q_clean])[0])
    k_candidates = max(limit * 4, 100)

    vec_ranks: dict[int, int] = {}
    fts_ranks: dict[int, int] = {}

    with engine.connect() as conn:
        v_rows = conn.execute(
            text(
                "SELECT asset_id FROM vec_descriptions "
                "WHERE embedding MATCH :q AND k = :k ORDER BY distance"
            ),
            {"q": q_vec, "k": k_candidates},
        ).fetchall()
        for rank, (aid,) in enumerate(v_rows, start=1):
            vec_ranks[int(aid)] = rank

        # Safe FTS5 query: quote each alphanumeric token joined by OR
        tokens = ["".join(c for c in w if c.isalnum()) for w in q_clean.split()]
        tokens = [t for t in tokens if t]
        if tokens:
            fts_q = " OR ".join(f'"{t}"' for t in tokens)
            try:
                f_rows = conn.execute(
                    text(
                        "SELECT rowid FROM fts_descriptions "
                        "WHERE fts_descriptions MATCH :q ORDER BY bm25(fts_descriptions) LIMIT :k"
                    ),
                    {"q": fts_q, "k": k_candidates},
                ).fetchall()
                for rank, (aid,) in enumerate(f_rows, start=1):
                    fts_ranks[int(aid)] = rank
            except Exception:  # noqa: BLE001
                pass

    rrf: dict[int, float] = defaultdict(float)
    for aid, r in vec_ranks.items():
        rrf[aid] += 1.0 / (60 + r)
    for aid, r in fts_ranks.items():
        rrf[aid] += 1.0 / (60 + r)

    if not rrf:
        return []

    ranked_ids = sorted(rrf, key=lambda aid: rrf[aid], reverse=True)
    with sf() as s:
        assets = {a.id: a for a in s.query(Asset).filter(Asset.id.in_(ranked_ids)).all()}
        descs = {
            d.asset_id: d.text
            for d in s.query(Description).filter(Description.asset_id.in_(ranked_ids)).all()
        }

    results: list[dict[str, object]] = []
    for aid in ranked_ids:
        a = assets.get(aid)
        if a is None:
            continue
        if country and (a.country or "").lower() != country.lower():
            continue
        if city and (a.city or "").lower() != city.lower():
            continue
        if media_kind and a.media_kind != media_kind:
            continue
        if date_from and (a.taken_at is None or a.taken_at < date_from):
            continue
        if date_to and (a.taken_at is None or a.taken_at > date_to):
            continue
        results.append(
            {
                "asset_id": a.id,
                "score": round(rrf[aid], 5),
                "taken_at": a.taken_at.isoformat() if a.taken_at else None,
                "media_kind": a.media_kind,
                "country": a.country,
                "city": a.city,
                "place": a.place,
                "description": descs.get(a.id, ""),
            }
        )
        if len(results) >= limit:
            break
    return results
