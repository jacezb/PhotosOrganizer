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
