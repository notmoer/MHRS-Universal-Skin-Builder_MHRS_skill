#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 UV 求顶点切线 + 手性（bitangent 符号），供 .mesh 的 usage1 流使用。

背景：
    RE Engine 的顶点流 1 是 8 字节：法线 s8x4 + 切线 s8x4。
    第 4 字节是法线 w（原版恒 0），第 8 字节是**切线 w = 副切线手性 ±1**，
    原版是 ±127；我们的写盘器以前只写 0:3 与 4:7，第 8 字节恒 0 →
    着色器里 bitangent = cross(N, T) * w 直接变成零向量 → 光照全废、整件惨白。

算法（标准 MikkTSpace 简化版，不做 LOD/合并）：
    逐三角形由 dP/du、dP/dv 求切线与副切线，累加到顶点；
    与顶点法线正交化后归一化；w = sign(dot(cross(N, T), B))。

用法：
    from tangent import compute_tangents
    tan, tanw = compute_tangents(pos, nrm, uv, tris)
    # tan: (n,3) 单位向量；tanw: (n,) ∈ {+1, -1}
"""
import numpy as np


def compute_tangents(pos, nrm, uv, tris):
    """pos (n,3), nrm (n,3), uv (n,2), tris (m,3) → (tangent (n,3), tanw (n,))"""
    pos = np.asarray(pos, np.float64)
    nrm = np.asarray(nrm, np.float64)
    uv = np.asarray(uv, np.float64)
    tris = np.asarray(tris, np.int64).reshape(-1, 3)
    n = len(pos)

    tan = np.zeros((n, 3))
    bit = np.zeros((n, 3))
    if len(tris) == 0:
        # 没有三角形：随便取一个与法线正交的方向
        tmp = np.tile(np.array([1.0, 0.0, 0.0]), (n, 1))
        tan = np.cross(nrm, tmp)
        bad = np.linalg.norm(tan, axis=1) < 1e-8
        tan[bad] = np.cross(nrm[bad], np.array([0.0, 1.0, 0.0]))
        tan /= np.maximum(np.linalg.norm(tan, axis=1, keepdims=True), 1e-9)
        return tan, np.ones(n)

    i0, i1, i2 = tris[:, 0], tris[:, 1], tris[:, 2]
    e1 = pos[i1] - pos[i0]
    e2 = pos[i2] - pos[i0]
    d1 = uv[i1] - uv[i0]
    d2 = uv[i2] - uv[i0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    # 退化三角形（UV 重合/面积 0）跳过
    good = np.abs(det) > 1e-12
    r = np.zeros(len(tris))
    r[good] = 1.0 / det[good]
    t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r[:, None]
    b = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r[:, None]

    for idx, arr in ((i0, t), (i1, t), (i2, t)):
        np.add.at(tan, idx, arr)
    for idx, arr in ((i0, b), (i1, b), (i2, b)):
        np.add.at(bit, idx, arr)

    # 正交化：T = normalize(T - N * dot(N,T))
    dot = np.sum(nrm * tan, axis=1, keepdims=True)
    tan = tan - nrm * dot
    ln = np.linalg.norm(tan, axis=1)
    bad = ln < 1e-8
    if bad.any():
        # 退化顶点：任取与法线不平行的向量再正交化
        tmp = np.tile(np.array([0.0, 1.0, 0.0]), (int(bad.sum()), 1))
        alt = np.cross(nrm[bad], tmp)
        alt_l = np.linalg.norm(alt, axis=1)
        alt2 = np.cross(nrm[bad], np.array([1.0, 0.0, 0.0]))
        alt[alt_l < 1e-8] = alt2[alt_l < 1e-8]
        tan[bad] = alt
        ln = np.linalg.norm(tan, axis=1)
    tan = tan / np.maximum(ln[:, None], 1e-12)

    # 手性
    cross = np.cross(nrm, tan)
    s = np.sum(cross * bit, axis=1)
    tanw = np.where(s < 0.0, -1.0, 1.0)
    return tan, tanw


if __name__ == "__main__":
    # 自测：球面上取 UV=经纬，验证切线正交、手性一致
    th = np.linspace(0.01, np.pi - 0.01, 8)
    ph = np.linspace(0, 2 * np.pi, 12)[:-1]
    TT, PP = np.meshgrid(th, ph, indexing="ij")
    P = np.stack([np.sin(TT) * np.cos(PP), np.cos(TT),
                  np.sin(TT) * np.sin(PP)], -1).reshape(-1, 3)
    U = np.stack([TT, PP], -1).reshape(-1, 2) / np.array([np.pi, 2 * np.pi])
    N = P / np.linalg.norm(P, axis=1, keepdims=True)
    tris = []
    for i in range(7):
        for j in range(10):
            a = i * 11 + j
            tris += [(a, a + 11, a + 1), (a + 1, a + 11, a + 12)]
    tan, w = compute_tangents(P, N, U, np.array(tris))
    print("正交性 max|dot(N,T)| = %.2e" % np.abs(np.sum(N * tan, 1)).max())
    print("手性分布:", np.unique(w, return_counts=True))
