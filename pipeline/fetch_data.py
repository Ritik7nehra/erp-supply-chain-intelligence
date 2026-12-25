"""Download the two public datasets and check they are the files this was built on.

    python -m pipeline.fetch_data

AdventureWorks comes from Microsoft's sql-server-samples release. M5 comes from
Nixtla's public copy of the competition files, not from Kaggle, which needs an
account and acceptance of the competition rules. Read the data owners' terms
before using either beyond study.
"""
from __future__ import annotations

import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path

from .config import RAW_AW, RAW_M5

SOURCES = [
    (RAW_AW, "aw.zip",
     "https://github.com/Microsoft/sql-server-samples/releases/download/adventureworks/"
     "AdventureWorks-oltp-install-script.zip",
     "58962e94ea386ef7cd3d8a08211bfd42a79d9b81bdd68fd4b6b0051de6c5bd42"),
    (RAW_M5, "m5.zip", "https://github.com/Nixtla/m5-forecasts/raw/main/datasets/m5.zip",
     "cc704ba15d6802f8262e6ec7d4c6041e4ad6366a94365e8c84f721e450eed774"),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def extract(archive: Path, folder: Path) -> int:
    """Unpack plain files only: a name with a path in it could write elsewhere."""
    folder.mkdir(parents=True, exist_ok=True)
    written = 0
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            name = Path(member.filename).name
            if member.is_dir() or name != member.filename:
                continue
            with bundle.open(member) as source, open(folder / name, "wb") as target:
                shutil.copyfileobj(source, target)
            written += 1
    return written


def fetch(folder: Path, filename: str, url: str, expected: str) -> str:
    archive = folder.parent / filename
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        partial = archive.with_suffix(".part")
        request = urllib.request.Request(url, headers={"User-Agent": "data-fetch"})
        with urllib.request.urlopen(request, timeout=120) as response, open(partial, "wb") as target:
            shutil.copyfileobj(response, target)
        partial.rename(archive)
    actual = sha256(archive)
    if actual != expected:
        raise SystemExit(f"{archive} is not the expected file (sha256 {actual}). Delete it and try again, "
                         "or check whether the publisher has released a new version.")
    if folder.exists() and any(folder.iterdir()):
        return f"{filename}: checked, already unpacked"
    return f"{filename}: checked, unpacked {extract(archive, folder)} files"


if __name__ == "__main__":
    for source in SOURCES:
        print(fetch(*source))
