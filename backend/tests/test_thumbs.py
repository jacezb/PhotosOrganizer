from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, File, SourceFolder
from photos_organizer.main import create_app
from photos_organizer.scanning.images import make_thumbnail


def _write_color_jpg(path: Path, color: tuple[int, int, int]) -> None:
    Image.new("RGB", (64, 64), color).save(path, format="JPEG", quality=95)


def test_reused_asset_id_never_serves_stale_thumbnail(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    red = src / "red.jpg"
    blue = src / "blue.jpg"
    _write_color_jpg(red, (230, 20, 20))
    _write_color_jpg(blue, (20, 20, 230))

    app = create_app(Settings(data_dir=tmp_path / "data"))
    sf = app.state.session_factory
    client = TestClient(app)

    # First scan: asset #1 is red.jpg
    with sf() as s:
        folder = SourceFolder(path=str(src))
        s.add(folder)
        s.flush()
        a1 = Asset(media_kind="photo")
        s.add(a1)
        s.flush()
        st = red.stat()
        s.add(File(path=str(red), size=st.st_size, mtime=st.st_mtime, kind="photo", source_id=folder.id, asset_id=a1.id))
        s.commit()

    assets1 = client.get("/api/assets").json()["items"]
    url1 = assets1[0]["thumb_url"]
    r1 = client.get(url1)
    assert r1.status_code == 200
    px1 = Image.open(BytesIO(r1.content)).getpixel((10, 10))
    assert px1[0] > 180 and px1[2] < 80  # red

    # Simulate reset + rescan where asset #1 is now blue.jpg (even if thumbs dir wasn't wiped)
    with sf() as s:
        s.query(File).delete()
        s.query(Asset).delete()
        s.commit()
        folder = s.query(SourceFolder).first()
        assert folder is not None
        a_new = Asset(id=1, media_kind="photo")
        s.add(a_new)
        s.flush()
        st2 = blue.stat()
        s.add(File(path=str(blue), size=st2.st_size, mtime=st2.st_mtime, kind="photo", source_id=folder.id, asset_id=a_new.id))
        s.commit()

    assets2 = client.get("/api/assets").json()["items"]
    url2 = assets2[0]["thumb_url"]
    assert url2 != url1
    r2 = client.get(url2)
    assert r2.status_code == 200
    px2 = Image.open(BytesIO(r2.content)).getpixel((10, 10))
    assert px2[2] > 180 and px2[0] < 80  # blue


def test_make_thumbnail_concurrent_writes_are_safe(tmp_path: Path) -> None:
    img_path = tmp_path / "sample.jpg"
    _write_color_jpg(img_path, (30, 200, 50))
    dest = tmp_path / "thumbs" / "out.jpg"

    def run(_i: int) -> Path:
        return make_thumbnail(str(img_path), "photo", dest)

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(run, range(8)))
    assert all(p == dest and p.is_file() and p.stat().st_size > 0 for p in results)


def test_thumbs_batch_endpoint_and_validation(tmp_path: Path) -> None:
    import base64

    src = tmp_path / "src"
    src.mkdir()
    p1 = src / "p1.jpg"
    p2 = src / "p2.jpg"
    Image.new("RGB", (1200, 900), (200, 40, 40)).save(p1, format="JPEG", quality=90)
    Image.new("RGB", (1200, 900), (40, 40, 200)).save(p2, format="JPEG", quality=90)

    app = create_app(Settings(data_dir=tmp_path / "data"))
    sf = app.state.session_factory
    client = TestClient(app)

    with sf() as s:
        folder = SourceFolder(path=str(src))
        s.add(folder)
        s.flush()
        a1, a2 = Asset(media_kind="photo"), Asset(media_kind="photo")
        s.add_all([a1, a2])
        s.flush()
        for a, p in [(a1, p1), (a2, p2)]:
            st = p.stat()
            s.add(
                File(
                    path=str(p),
                    size=st.st_size,
                    mtime=st.st_mtime,
                    kind="photo",
                    source_id=folder.id,
                    asset_id=a.id,
                )
            )
        id1, id2 = a1.id, a2.id
        s.commit()

    res = client.post("/api/thumbs/batch", json={"asset_ids": [id1, id2, 99999]})
    assert res.status_code == 200
    thumbs = res.json()["thumbs"]
    assert set(thumbs.keys()) == {str(id1), str(id2)}
    assert thumbs[str(id1)].startswith("data:image/jpeg;base64,")
    raw = base64.b64decode(thumbs[str(id1)].split(",", 1)[1])
    im = Image.open(BytesIO(raw))
    assert max(im.size) <= 320

    # Batch size > 60 rejected by validation
    too_many = client.post("/api/thumbs/batch", json={"asset_ids": list(range(61))})
    assert too_many.status_code == 422
