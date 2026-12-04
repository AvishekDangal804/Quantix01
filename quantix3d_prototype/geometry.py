"""
QUANTIX 3D PROTOTYPE - geometry.py
Procedural meshes (no model files needed): UV sphere, torus, a single quad.
Every mesh has positions, normals and UVs so the GLSL shaders can light it.
"""

import math

import numpy as np
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData,
                          GeomVertexFormat, GeomVertexWriter)


def _build(name, pos, nrm, uv, tris):
    fmt = GeomVertexFormat.getV3n3t2()
    vdata = GeomVertexData(name, fmt, Geom.UH_static)
    vdata.setNumRows(len(pos))
    vw, nw, tw = (GeomVertexWriter(vdata, "vertex"), GeomVertexWriter(vdata, "normal"),
                  GeomVertexWriter(vdata, "texcoord"))
    for p, n, t in zip(pos.tolist(), nrm.tolist(), uv.tolist()):
        vw.addData3(*p)
        nw.addData3(*n)
        tw.addData2(*t)
    prim = GeomTriangles(Geom.UH_static)
    for a, b, c in tris.tolist():
        prim.addVertices(a, b, c)
    geom = Geom(vdata)
    geom.addPrimitive(prim)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def sphere(name="sphere", rings=48, segs=96, radius=1.0):
    th = np.linspace(0, math.pi, rings + 1)            # from the top pole down
    ph = np.linspace(0, 2 * math.pi, segs + 1)
    T, P = np.meshgrid(th, ph, indexing="ij")
    n = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1).reshape(-1, 3)
    uv = np.stack([P / (2 * math.pi), 1 - T / math.pi], -1).reshape(-1, 2)
    idx = []
    for i in range(rings):
        for j in range(segs):
            a = i * (segs + 1) + j
            b = a + segs + 1
            idx.append((a, b, a + 1))
            idx.append((a + 1, b, b + 1))
    return _build(name, n * radius, n, uv, np.array(idx))


def torus(name="torus", major=1.6, minor=0.06, segs=160, sides=24):
    u = np.linspace(0, 2 * math.pi, segs + 1)
    v = np.linspace(0, 2 * math.pi, sides + 1)
    U, V = np.meshgrid(u, v, indexing="ij")
    cx, cy = np.cos(U), np.sin(U)
    pos = np.stack([(major + minor * np.cos(V)) * cx, (major + minor * np.cos(V)) * cy,
                    minor * np.sin(V)], -1).reshape(-1, 3)
    nrm = np.stack([np.cos(V) * cx, np.cos(V) * cy, np.sin(V)], -1).reshape(-1, 3)
    uv = np.stack([U / (2 * math.pi), V / (2 * math.pi)], -1).reshape(-1, 2)
    idx = []
    for i in range(segs):
        for j in range(sides):
            a = i * (sides + 1) + j
            b = a + sides + 1
            idx.append((a, b, a + 1))
            idx.append((a + 1, b, b + 1))
    return _build(name, pos, nrm, uv, np.array(idx))


def quad(name="quad"):
    pos = np.array([[-1, 0, -1], [1, 0, -1], [1, 0, 1], [-1, 0, 1]], float)
    nrm = np.tile([0, -1, 0], (4, 1)).astype(float)
    uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    return _build(name, pos, nrm, uv, np.array([(0, 1, 2), (0, 2, 3)]))
