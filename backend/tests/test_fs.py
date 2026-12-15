from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from photos_organizer.config import Settings
from photos_organizer.db.models import SourceFolder
from photos_organizer.main import create_app


def test_browse_roots_and_directory_navigation(tmp_path: Path) -> None:
    sub_a = tmp_path / "Alpha"
    sub_b = tmp_path / "Beta"
    sub_a.mkdir()
    sub_b.mkdir()
    (tmp_path / "file.txt").write_text("ignored", encoding="utf-8")

    app = create_app(Settings(data_dir=tmp_path / "data"))
    client = TestClient(app)

    roots_res = client.get("/api/fs/browse")
    assert roots_res.status_code == 200
    roots_body = roots_res.json()
    assert roots_body["current"] is None
    assert len(roots_body["roots"]) >= 1

    dir_res = client.get("/api/fs/browse", params={"path": str(tmp_path)})
    assert dir_res.status_code == 200
    body = dir_res.json()
    assert body["current"] == str(tmp_path.resolve())
    assert body["parent"] == str(tmp_path.resolve().parent)
    names = [e["name"] for e in body["entries"]]
    assert names == ["Alpha", "Beta", "data"]

    missing = client.get("/api/fs/browse", params={"path": str(tmp_path / "missing")})
    assert missing.status_code == 422


def test_mkdir_creates_folder_and_blocks_source_folders(tmp_path: Path) -> None:
    src = tmp_path / "src"
    out = tmp_path / "out"
    src.mkdir()
    out.mkdir()

    app = create_app(Settings(data_dir=tmp_path / "data"))
    with app.state.session_factory() as s:
        s.add(SourceFolder(path=str(src)))
        s.commit()

    client = TestClient(app)

    ok = client.post("/api/fs/mkdir", json={"parent": str(out), "name": "Organized"})
    assert ok.status_code == 201
    assert (out / "Organized").is_dir()

    # Duplicate returns 409
    dup = client.post("/api/fs/mkdir", json={"parent": str(out), "name": "Organized"})
    assert dup.status_code == 409

    # Reserved / invalid names rejected
    bad = client.post("/api/fs/mkdir", json={"parent": str(out), "name": "CON"})
    assert bad.status_code == 422

    # Writing into a source folder is forbidden (Hard Rule #2)
    blocked = client.post("/api/fs/mkdir", json={"parent": str(src), "name": "Sub"})
    assert blocked.status_code == 422
    assert not (src / "Sub").exists()
