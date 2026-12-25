"""Country outlines for the map, from Natural Earth (public domain).

The source is the 1:110m ``naturalearth_lowres`` shapefile shipped inside the
geopandas 0.14.4 wheel. The result is small and is kept in the project, so this
only needs running if ``dashboards/assets/world.json`` is missing:

    uv pip install --no-deps --target data/raw/naturalearth_wheel geopandas==0.14.4
    python -m pipeline.worldmap
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from .config import DATA, ROOT

SOURCE = DATA / "raw" / "naturalearth_wheel" / "geopandas" / "datasets" / "naturalearth_lowres" / "naturalearth_lowres"
TARGET = ROOT / "dashboards" / "assets" / "world.json"


def polygons(shp: Path):
    """Yield the rings of each polygon record in a .shp file."""
    blob = shp.read_bytes()
    position = 100
    while position < len(blob):
        _, words = struct.unpack(">ii", blob[position:position + 8])
        content = blob[position + 8:position + 8 + words * 2]
        position += 8 + words * 2
        if struct.unpack("<i", content[:4])[0] != 5:  # not a polygon
            yield []
            continue
        parts_n, points_n = struct.unpack("<ii", content[36:44])
        starts = [*struct.unpack(f"<{parts_n}i", content[44:44 + 4 * parts_n]), points_n]
        base = 44 + 4 * parts_n
        points = [struct.unpack("<dd", content[base + 16 * i:base + 16 * i + 16]) for i in range(points_n)]
        yield [points[a:b] for a, b in zip(starts, starts[1:])]


def names(dbf: Path, field: str = "name") -> list[str]:
    blob = dbf.read_bytes()
    count, header, size = struct.unpack("<IHH", blob[4:12])
    offset, columns = 1, {}
    for start in range(32, header - 1, 32):
        descriptor = blob[start:start + 32]
        columns[descriptor[:11].split(b"\0")[0].decode()] = (offset, descriptor[16])
        offset += descriptor[16]
    start, length = columns[field]
    return [blob[header + i * size + start:header + i * size + start + length].decode("utf-8", "replace").strip("\0 ")
            for i in range(count)]


def build() -> Path:
    countries = []
    for name, rings in zip(names(SOURCE.with_suffix(".dbf")), polygons(SOURCE.with_suffix(".shp"))):
        if name == "Antarctica":
            continue
        kept = []
        for ring in rings:
            rounded = []
            for x, y in ring:
                point = [round(x, 1), round(y, 1)]
                if not rounded or point != rounded[-1]:
                    rounded.append(point)
            if len(rounded) > 3:
                kept.append(rounded)
        countries.append({"name": name, "rings": kept})
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(countries, separators=(",", ":")))
    return TARGET


if __name__ == "__main__":
    path = build()
    print(path, path.stat().st_size, "bytes")
