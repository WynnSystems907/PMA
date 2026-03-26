from pathlib import Path

from pma.api.share_store import ShareStore


def test_share_store_roundtrip(tmp_path: Path):
    s = ShareStore(db_path=tmp_path / "share.sqlite3")
    token = s.save_report({"x": 1, "y": {"z": 2}})
    loaded = s.load_report(token)
    assert loaded == {"x": 1, "y": {"z": 2}}