"""The data download step refuses unexpected files (no network needed)."""
from __future__ import annotations

import zipfile

import pytest

from pipeline import fetch_data


def test_archive_members_cannot_escape_the_data_folder(tmp_path):
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("good.csv", "1")
        bundle.writestr("../escaped.csv", "2")
        bundle.writestr("sub/nested.csv", "3")
    assert fetch_data.extract(archive, tmp_path / "out") == 1
    assert sorted(p.name for p in tmp_path.rglob("*.csv")) == ["good.csv"]


def test_a_changed_download_is_rejected(tmp_path):
    (tmp_path / "a.zip").write_bytes(b"not the file we built on")
    with pytest.raises(SystemExit, match="not the expected file"):
        fetch_data.fetch(tmp_path / "csv", "a.zip", "https://example.invalid/a.zip", "0" * 64)
    assert not (tmp_path / "csv").exists()
