"""Read STL and 3MF meshes and measure what a quote needs: volume, surface and size."""

from __future__ import annotations

import math
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

Vec = tuple[float, float, float]
Triangle = tuple[Vec, Vec, Vec]
Matrix = tuple[tuple[float, float, float, float], ...]

CORE = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
PROD = "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}"
FLAT = math.cos(math.radians(45))
IDENTITY: Matrix = ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))


class MeshError(ValueError):
    """The file is not a mesh preslice can read."""


@dataclass(frozen=True)
class MeshStats:
    """Geometry of a model, in millimetres."""

    volume_mm3: float
    area_mm2: float
    size_mm: Vec
    triangles: int
    flat_area_mm2: float = 0.0

    @property
    def side_area_mm2(self) -> float:
        """Surface that faces sideways (walls), the rest of ``area_mm2``."""
        return self.area_mm2 - self.flat_area_mm2

    @property
    def volume_cm3(self) -> float:
        return self.volume_mm3 / 1000

    @property
    def area_cm2(self) -> float:
        return self.area_mm2 / 100

    @property
    def height_mm(self) -> float:
        return self.size_mm[2]


def measure(triangles: list[Triangle]) -> MeshStats:
    """Volume (divergence theorem), surface area and bounding box of a closed mesh.

    The surface is split in two: faces within 45 degrees of horizontal (printed as solid
    top and bottom layers) and the rest (printed as perimeters).
    """
    if not triangles:
        raise MeshError("the mesh has no triangles")
    volume = 0.0
    area = 0.0
    flat = 0.0
    lo = [math.inf, math.inf, math.inf]
    hi = [-math.inf, -math.inf, -math.inf]
    for a, b, c in triangles:
        volume += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        )
        u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        cx = u[1] * v[2] - u[2] * v[1]
        cy = u[2] * v[0] - u[0] * v[2]
        cz = u[0] * v[1] - u[1] * v[0]
        double = math.sqrt(cx * cx + cy * cy + cz * cz)
        area += double / 2
        if double and abs(cz) / double > FLAT:
            flat += double / 2
        for p in (a, b, c):
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
    size = (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])
    return MeshStats(abs(volume) / 6, area, size, len(triangles), flat)


def load(path: str | Path) -> MeshStats:
    """Measure an STL or 3MF file (a sliced ``.gcode.3mf`` works too)."""
    path = Path(path)
    name = path.name.lower()
    if name.endswith(".stl"):
        return measure(read_stl(path.read_bytes()))
    if name.endswith(".3mf"):
        return measure(read_3mf(path))
    raise MeshError(f"{path.name}: preslice reads .stl and .3mf files")


def read_stl(data: bytes) -> list[Triangle]:
    """Triangles of a binary or ASCII STL."""
    if len(data) >= 84:
        (count,) = struct.unpack_from("<I", data, 80)
        if 84 + 50 * count == len(data):
            return _binary_stl(data, count)
    if data.lstrip()[:5].lower() == b"solid":
        return _ascii_stl(data.decode("utf-8", errors="replace"))
    raise MeshError("not a valid STL file")


def _binary_stl(data: bytes, count: int) -> list[Triangle]:
    triangles: list[Triangle] = []
    for i in range(count):
        values = struct.unpack_from("<12f", data, 84 + 50 * i)
        triangles.append((values[3:6], values[6:9], values[9:12]))
    return triangles


def _ascii_stl(text: str) -> list[Triangle]:
    vertices: list[Vec] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0].lower() == "vertex":
            vertices.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if not vertices or len(vertices) % 3:
        raise MeshError("the ASCII STL has no complete facets")
    return [(vertices[i], vertices[i + 1], vertices[i + 2]) for i in range(0, len(vertices), 3)]


def parse_transform(text: str | None) -> Matrix:
    """A 3MF transform ("m00 m01 m02 m10 ... m32") as a 4x4 row-vector matrix."""
    if not text:
        return IDENTITY
    m = [float(x) for x in text.split()]
    if len(m) != 12:
        raise MeshError(f"invalid 3MF transform: {text!r}")
    return (
        (m[0], m[1], m[2], 0.0),
        (m[3], m[4], m[5], 0.0),
        (m[6], m[7], m[8], 0.0),
        (m[9], m[10], m[11], 1.0),
    )


def compose(first: Matrix, then: Matrix) -> Matrix:
    """The transform that applies ``first`` and then ``then`` (row vectors)."""
    return tuple(tuple(sum(first[i][k] * then[k][j] for k in range(4)) for j in range(4)) for i in range(4))


def apply(m: Matrix, p: Vec) -> Vec:
    x, y, z = p
    return (
        x * m[0][0] + y * m[1][0] + z * m[2][0] + m[3][0],
        x * m[0][1] + y * m[1][1] + z * m[2][1] + m[3][1],
        x * m[0][2] + y * m[1][2] + z * m[2][2] + m[3][2],
    )


def read_3mf(path: str | Path) -> list[Triangle]:
    """Triangles of every object on the build plate of a 3MF, with its transforms."""
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise MeshError(f"{Path(path).name}: not a valid 3MF (zip) file") from exc
    with archive:
        models = {
            "/" + n.lstrip("/"): ElementTree.fromstring(archive.read(n))
            for n in archive.namelist()
            if n.lower().endswith(".model")
        }
    root_name = "/3D/3dmodel.model"
    if root_name not in models:
        candidates = [n for n in models if n.lower() == root_name.lower()]
        if not candidates:
            raise MeshError(f"{Path(path).name}: the 3MF has no 3D/3dmodel.model")
        root_name = candidates[0]
    objects = {}
    for name, tree in models.items():
        for obj in tree.iter(f"{CORE}object"):
            objects[(name, obj.get("id"))] = obj

    def collect(model: str, object_id: str, transform: Matrix, depth: int = 0) -> list[Triangle]:
        if depth > 16:
            raise MeshError("3MF components nest too deep")
        obj = objects.get((model, object_id))
        if obj is None:
            raise MeshError(f"3MF object {object_id} not found in {model}")
        out: list[Triangle] = []
        mesh = obj.find(f"{CORE}mesh")
        if mesh is not None:
            verts = [
                apply(transform, (float(v.get("x")), float(v.get("y")), float(v.get("z"))))
                for v in mesh.iter(f"{CORE}vertex")
            ]
            for t in mesh.iter(f"{CORE}triangle"):
                out.append((verts[int(t.get("v1"))], verts[int(t.get("v2"))], verts[int(t.get("v3"))]))
        components = obj.find(f"{CORE}components")
        if components is not None:
            for comp in components.iter(f"{CORE}component"):
                target = comp.get(f"{PROD}path") or model
                target = "/" + target.lstrip("/")
                inner = compose(parse_transform(comp.get("transform")), transform)
                out.extend(collect(target, comp.get("objectid"), inner, depth + 1))
        return out

    triangles: list[Triangle] = []
    build = models[root_name].find(f"{CORE}build")
    items = build.iter(f"{CORE}item") if build is not None else []
    for item in items:
        if item.get("printable", "1") == "0":
            continue
        triangles.extend(collect(root_name, item.get("objectid"), parse_transform(item.get("transform"))))
    if not triangles:
        raise MeshError(f"{Path(path).name}: the 3MF has no printable mesh on its build plate")
    return triangles
