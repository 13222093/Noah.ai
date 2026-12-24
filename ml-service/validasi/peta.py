"""Peta kerentanan genangan HAND untuk daratan DKI Jakarta dan ujinya terhadap
RW yang tercatat tergenang 1-3 Januari 2020 (BPBD DKI Jakarta).

Butuh rasterio dan Pillow. Masukan:
  --dem  berkas .npz berisi `z` (elevasi, m) dan `t` (affine GDAL), dari Copernicus GLO-30
  --rw   GeoJSON poligon RW dengan atribut `kota`, `reported_jan2020`, `flooded_1_3_jan`

RW ditandai tergenang bila sebagian saja wilayahnya kena, jadi yang dinilai
adalah bagian terendah RW: persentil ke-10 HAND.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import Affine
from scipy.ndimage import percentile_filter
from sklearn.metrics import roc_auc_score

from . import hand

CELLS_PER_KM2 = 1050  # sel 1 detik busur di lintang -6
RIVER_KM2 = 10
EDGES = [1, 2, 5, 10]
LABELS = ["sampai 1 m", "1–2 m", "2–5 m", "5–10 m", "di atas 10 m"]
COLORS = ["#7dd3fc", "#38a5dc", "#2a74b0", "#264b78", "#1f2c44"]


def ground(z: np.ndarray) -> np.ndarray:
    """GLO-30 ikut merekam atap. Persentil ke-20 di jendela 5x5 sel (150 m)
    mendekatkan permukaan ke jalan dan halaman di antara bangunan."""
    return percentile_filter(z, 20, size=5)


def per_zone(values: np.ndarray, zone: np.ndarray, n: int, q: float) -> np.ndarray:
    order = np.argsort(zone.ravel(), kind="stable")
    z, v = zone.ravel()[order], values.ravel()[order]
    ids = np.arange(1, n + 1)
    a, b = np.searchsorted(z, ids), np.searchsorted(z, ids, side="right")
    return np.array([np.percentile(v[i:j], q) if j - i >= 5 else np.nan for i, j in zip(a, b)])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dem", required=True)
    ap.add_argument("--rw", required=True)
    ap.add_argument("--png", default="public/validasi/hand.png")
    ap.add_argument("--out", default="ml-service/validasi/hasil/hand.json")
    a = ap.parse_args()
    f = np.load(a.dem)
    z, t = f["z"].astype("float64"), Affine(*f["t"])
    gj = json.loads(Path(a.rw).read_text(encoding="utf8"))
    rw = [x for x in gj["features"] if x["geometry"] and "SERIBU" not in x["properties"]["kota"].upper()]
    zone = rasterize([(x["geometry"], i + 1) for i, x in enumerate(rw)], out_shape=z.shape, transform=t, dtype="int32")
    land = zone > 0

    filled, r0, order = hand.fill_and_route(ground(z))
    recv = hand.steepest(filled, r0, order)
    acc = hand.accumulate(recv, order)

    prop = lambda k: np.array([x["properties"][k] for x in rw])
    flooded, reported, kota = prop("flooded_1_3_jan"), prop("reported_jan2020"), prop("kota")
    auc_by_river, final = {}, None
    for km2 in (1, 5, 10, 30):
        drain = acc >= km2 * CELLS_PER_KM2
        h = np.maximum(filled.ravel() - hand._base(filled.ravel(), drain, recv, order), 0).reshape(z.shape)
        s = per_zone(h, zone, len(rw), 10)
        ok = np.isfinite(s)
        auc_by_river[km2] = round(float(roc_auc_score(flooded[ok], -s[ok])), 3)
        if km2 == RIVER_KM2:
            final = (h, drain.reshape(z.shape), s, ok)
    h, drain, s, ok = final
    # peringkat pembanding: elevasi saja
    e = per_zone(ground(z), zone, len(rw), 10)
    cls = np.digitize(h, EDGES, right=True)
    zcls = np.where(ok, np.digitize(np.nan_to_num(s), EDGES, right=True), -1)
    rng = np.random.default_rng(0)
    ids = np.flatnonzero(ok)
    kec = prop("kecamatan")
    groups = [ids[kec[ids] == k] for k in np.unique(kec)]
    boot = []
    for _ in range(1000):  # bootstrap per kecamatan karena RW bertetangga tidak independen
        i = np.concatenate([groups[g] for g in rng.integers(0, len(groups), len(groups))])
        if 0 < flooded[i].sum() < len(i):
            boot.append(roc_auc_score(flooded[i], -s[i]))
    res = {
        "rw": int(ok.sum()), "rw_flooded": int(flooded[ok].sum()), "base_rate": round(float(flooded[ok].mean()), 3),
        "auc": auc_by_river[RIVER_KM2], "auc_ci95": [round(float(x), 3) for x in np.percentile(boot, [2.5, 97.5])],
        "auc_elevation": round(float(roc_auc_score(flooded[ok], -e[ok])), 3), "auc_by_river_km2": auc_by_river,
        "auc_by_city": {k.title(): round(float(roc_auc_score(flooded[ok & (kota == k)], -s[ok & (kota == k)])), 3) for k in np.unique(kota)},
        "classes": [{"label": LABELS[k], "area_share": round(float((cls[land] == k).mean()), 3), "rw": int((zcls == k).sum()),
                     "flooded_share": round(float(flooded[zcls == k].mean()), 3) if (zcls == k).any() else None} for k in range(5)],
    }
    rgba = np.zeros((*z.shape, 4), dtype="uint8")
    for k, c in enumerate(COLORS):
        rgba[land & (cls == k)] = [int(c[i:i + 2], 16) for i in (1, 3, 5)] + [255]
    rgba[land & drain] = [240, 249, 255, 255]
    rows, cols = np.flatnonzero(land.any(1)), np.flatnonzero(land.any(0))
    y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    Path(a.png).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba[y0:y1, x0:x1]).save(a.png, optimize=True)
    west, north = t * (int(x0), int(y0))
    east, south = t * (int(x1), int(y1))
    top = res["classes"][0]
    hi = max(res["auc_by_city"], key=res["auc_by_city"].get)
    lo = min(res["auc_by_city"], key=res["auc_by_city"].get)
    koma = lambda x, d=2: f"{x:.{d}f}".replace(".", ",")
    doc = {
        "image": "/validasi/hand.png", "bounds": [[round(south, 5), round(west, 5)], [round(north, 5), round(east, 5)]],
        "classes": [{"id": f"k{k}", "color": COLORS[k], **{x: c[x] for x in ("label", "area_share", "flooded_share")}}
                    for k, c in enumerate(res["classes"])],
        "validation": [
            {"label": f"RW di kelas paling rendah tercatat tergenang 1–3 Januari 2020", "value": f"{top['flooded_share'] * 100:.0f}%",
             "detail": f"Rata-rata semua RW {res['base_rate'] * 100:.0f}%."},
            {"label": "AUC terhadap catatan RW tergenang BPBD", "value": koma(res["auc"]),
             "detail": f"0,5 setara tebakan acak. Tertinggi di {hi} ({koma(res['auc_by_city'][hi])}), terendah di {lo} ({koma(res['auc_by_city'][lo])})."},
        ],
        "notes": ["Elevasi Copernicus GLO-30 (30 m), termasuk tinggi bangunan. Peta ini tidak memuat pompa, tanggul, dan saluran, jadi "
                  "dipakai untuk memilih lokasi yang perlu dicek, bukan untuk peringatan."],
        "result": res,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
