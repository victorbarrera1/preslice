"""Small meshes and files written on the fly for the tests."""

from __future__ import annotations

import math
import struct
import zipfile
from pathlib import Path


def box(sx: float, sy: float, sz: float, origin=(0.0, 0.0, 0.0)):
    """12 outward-facing triangles of an axis-aligned box."""
    ox, oy, oz = origin
    p = [(ox + x * sx, oy + y * sy, oz + z * sz) for z in (0, 1) for y in (0, 1) for x in (0, 1)]
    faces = [
        (0, 2, 1), (1, 2, 3),  # bottom
        (4, 5, 6), (5, 7, 6),  # top
        (0, 1, 4), (1, 5, 4),  # front
        (2, 6, 3), (3, 6, 7),  # back
        (0, 4, 2), (2, 4, 6),  # left
        (1, 3, 5), (3, 7, 5),  # right
    ]  # fmt: skip
    return [(p[a], p[b], p[c]) for a, b, c in faces]


def normal(a, b, c):
    """Unit normal of a triangle. Some readers (PrusaSlicer) reject STLs with zero normals."""
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    length = math.sqrt(sum(x * x for x in n)) or 1.0
    return tuple(x / length for x in n)


def binary_stl(triangles) -> bytes:
    out = bytearray(b"preslice test".ljust(80, b" "))
    out += struct.pack("<I", len(triangles))
    for a, b, c in triangles:
        out += struct.pack("<12fH", *normal(a, b, c), *a, *b, *c, 0)
    return bytes(out)


def ascii_stl(triangles) -> str:
    lines = ["solid test"]
    for tri in triangles:
        lines += ["facet normal 0 0 0", " outer loop"]
        lines += [f"  vertex {x} {y} {z}" for x, y, z in tri]
        lines += [" endloop", "endfacet"]
    lines.append("endsolid test")
    return "\n".join(lines)


def _mesh_xml(triangles) -> str:
    verts, index, tris = [], {}, []
    for tri in triangles:
        ids = []
        for v in tri:
            if v not in index:
                index[v] = len(verts)
                verts.append(v)
            ids.append(index[v])
        tris.append(ids)
    vx = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in verts)
    tx = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tris)
    return f"<mesh><vertices>{vx}</vertices><triangles>{tx}</triangles></mesh>"


CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"


def write_3mf(path: Path, triangles, *, transform: str = "", split: bool = False, extra=None) -> Path:
    """A 3MF with one object; with ``split`` the mesh lives in a separate model part
    referenced through a component, as Bambu Studio and OrcaSlicer write it."""
    item_t = f' transform="{transform}"' if transform else ""
    with zipfile.ZipFile(path, "w") as z:
        if split:
            z.writestr(
                "3D/Objects/object_1.model",
                f'<model xmlns="{CORE}" unit="millimeter"><resources>'
                f'<object id="1" type="model">{_mesh_xml(triangles)}</object>'
                "</resources><build/></model>",
            )
            z.writestr(
                "3D/3dmodel.model",
                f'<model xmlns="{CORE}" xmlns:p="{PROD}" unit="millimeter"><resources>'
                '<object id="2" type="model"><components>'
                '<component p:path="/3D/Objects/object_1.model" objectid="1" '
                'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
                "</components></object></resources>"
                f'<build><item objectid="2"{item_t}/></build></model>',
            )
        else:
            z.writestr(
                "3D/3dmodel.model",
                f'<model xmlns="{CORE}" unit="millimeter"><resources>'
                f'<object id="1" type="model">{_mesh_xml(triangles)}</object>'
                f'</resources><build><item objectid="1"{item_t}/></build></model>',
            )
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return path
