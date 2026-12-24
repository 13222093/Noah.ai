"""HAND (Height Above Nearest Drainage) untuk DAS Ciliwung hilir dan sekitarnya.

HAND = selisih elevasi sebuah titik dengan titik sungai tempat airnya mengalir.
Nilai kecil berarti hampir sejajar sungai, sehingga lebih mudah tergenang.
Langkah: isi cekungan (priority-flood), arah aliran D8, akumulasi aliran,
tentukan sungai, lalu rambatkan elevasi sungai ke hulu.
"""

from __future__ import annotations

import heapq

import numpy as np

try:  # numba opsional: tanpa numba hasilnya sama, hanya lebih lambat
    from numba import njit
except ImportError:  # pragma: no cover
    def njit(f):
        return f

# 8 tetangga: (baris, kolom)
NB = np.array([(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)])


@njit
def _flood(filled, recv, order, done, nb):
    rows, cols = filled.shape
    heap = [(0.0, 0, 0)]
    heap.pop()
    tick = 0
    for r in range(rows):
        for c in range(cols):
            if r == 0 or c == 0 or r == rows - 1 or c == cols - 1:
                heap.append((filled[r, c], tick, r * cols + c))
                done[r, c] = True
                tick += 1
    heapq.heapify(heap)
    n = 0
    while heap:
        h, _, i = heapq.heappop(heap)
        order[n] = i
        n += 1
        r, c = i // cols, i % cols
        for k in range(8):
            a, b = r + nb[k, 0], c + nb[k, 1]
            if 0 <= a < rows and 0 <= b < cols and not done[a, b]:
                done[a, b] = True
                if filled[a, b] < h:
                    filled[a, b] = h
                recv[a * cols + b] = i
                heapq.heappush(heap, (filled[a, b], tick, a * cols + b))
                tick += 1


def fill_and_route(z: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Priority-flood (Barnes dkk. 2014). Mengembalikan elevasi terisi, sel
    penerima aliran tiap sel, dan urutan proses dari hilir ke hulu. Karena tiap
    sel dibuka dari sel yang lebih rendah atau sama, penerimanya selalu sah,
    termasuk di dataran rata dan di dalam cekungan."""
    rows, cols = z.shape
    filled = z.astype("float64").copy()
    recv = np.full(rows * cols, -1, dtype=np.int64)
    done = np.zeros(z.shape, dtype=bool)
    order = np.empty(rows * cols, dtype=np.int64)
    _flood(filled, recv, order, done, NB)
    return filled, recv, order


def steepest(filled: np.ndarray, recv: np.ndarray, order: np.ndarray) -> np.ndarray:
    """Ganti penerima dengan tetangga paling curam (D8) bila memang lebih rendah;
    sel datar tetap memakai penerima dari priority-flood."""
    rows, cols = filled.shape
    rank = np.empty(rows * cols, dtype=np.int64)
    rank[order] = np.arange(rows * cols)
    best = np.zeros(filled.shape)
    out = recv.copy().reshape(filled.shape)
    idx = np.arange(rows * cols).reshape(filled.shape)
    for dr, dc in NB:
        d = np.hypot(dr, dc)
        r0, r1 = max(0, -dr), rows - max(0, dr)
        c0, c1 = max(0, -dc), cols - max(0, dc)
        me = (slice(r0, r1), slice(c0, c1))
        nb = (slice(r0 + dr, r1 + dr), slice(c0 + dc, c1 + dc))
        s = (filled[me] - filled[nb]) / d
        better = s > best[me] + 1e-9
        b, o = best[me], out[me]
        b[better], o[better] = s[better], idx[nb][better]
        best[me], out[me] = b, o
    flat = out.ravel()
    flat[recv < 0] = -1  # tepi tetap menjadi titik keluar
    # penerima harus diproses lebih dulu; bila tidak, kembali ke priority-flood
    bad = (flat >= 0) & (rank[np.maximum(flat, 0)] >= rank)
    flat[bad] = recv[bad]
    return flat


@njit
def accumulate(recv: np.ndarray, order: np.ndarray) -> np.ndarray:
    acc = np.ones(len(recv), dtype=np.int64)
    for i in order[::-1]:
        j = recv[i]
        if j >= 0:
            acc[j] += acc[i]
    return acc


@njit
def _base(filled, drain, recv, order):
    """Elevasi sungai yang menjadi tujuan aliran tiap sel."""
    base = np.empty(len(filled))
    for i in order:
        base[i] = filled[i] if drain[i] or recv[i] < 0 else base[recv[i]]
    return base


def hand(z: np.ndarray, drain_cells: int, extra_drain: np.ndarray | None = None) -> dict:
    filled, recv0, order = fill_and_route(z)
    recv = steepest(filled, recv0, order)
    acc = accumulate(recv, order)
    drain = acc >= drain_cells
    if extra_drain is not None:
        drain |= extra_drain.ravel()
    f = filled.ravel()
    base = _base(f, drain, recv, order)
    return {
        "hand": np.maximum(f - base, 0).reshape(z.shape).astype("float32"),
        "drain": drain.reshape(z.shape), "acc": acc.reshape(z.shape), "filled": filled.astype("float32"),
    }
